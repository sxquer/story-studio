#!/usr/bin/env python3
"""Лаборатория историй. Детерминированный расчёт по карте и явной разметке."""
import argparse
import base64
import hashlib
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "skills/audio-story-ru/scripts"))
import continuity
import story

need = continuity.require
digest = continuity.digest
read = story.read
VERSION = "story-lab/1"
SCALES = {"tension": (1, 5), "arousal": (1, 5), "valence": (-2, 2)}


def source(project, draft=False):
    """Снимок до или после приёмки. Никогда не меняет редакторские файлы."""
    project = Path(project)
    pack = story.load_pack(project)
    rev = story.revision(pack)
    base = project / ("reviews" if draft else "ready") / rev
    m = read(base / "structure.json")
    accepted = continuity.validate(m, pack["draft"]["scenes"], rev)
    ending = None
    if draft:
        need(story.revision(story.load_pack(base)) == rev, "Устаревший снимок")
        signature = digest(m)
    else:
        d = read(base / "director.json")
        cuts = read(base / "cuts.json")
        signature = digest([m, cuts])
        need(accepted and d["revision"] == rev and d["structure"] == signature,
             "Версия карты не совпадает с director.json")
        need(d["scenes"] == pack["draft"]["scenes"] and d["layers"] == pack["brief"]["layers"],
             "Изменены текст или режиссура")
        need((base / "voice.txt").read_text(encoding="utf8") == "\n\n".join(story.spoken(pack)),
             "Изменена речь")
        if "ending" in d:
            ending = read(base / "ending.json")
            need(digest(ending) == d["ending"] and ending["revision"] == rev
                 and ending["map"] == digest(m), "Устарел финал")
    return pack, m, rev, signature, ending


def template(project, draft=False):
    _, m, rev, signature, ending = source(project, draft)
    scenes = {s["id"]: dict(title="", emotion="", reason="", evidence="", tension=None,
                            valence=None, arousal=None) for s in m["beats"]}
    loops = [dict(index=i+1, label="", implicit=None, open="",
                  returns=["" for _ in q["returns"]], end=ending["loops"][i]["row"] if ending else "")
             for i, q in enumerate(m["loops"])]
    return dict(revision=rev, structure=signature, author="", scenes=scenes, loops=loops)


def timing(folder, rev, rows, audio):
    if audio is None:
        return None
    need(audio["revision"] == rev, "Аудио другой редакции")
    recording = audio["recording"]
    runtime = recording["duration_s"]
    need(math.isfinite(runtime) and runtime > 0, "Проверьте длительность")
    checksum = recording["sha256"]["audio.mp3"]
    need(hashlib.sha256((folder / "audio.mp3").read_bytes()).hexdigest() == checksum,
         "Изменён монтаж. Нужны новые временные метки")
    anchors = read(folder / "anchors.json")
    need(set(anchors) == {x["id"] for x in rows}, "Нужны все метки записи")
    starts = [anchors[x["id"]] for x in rows]
    need(all(type(t) in (int, float) and math.isfinite(t) for t in starts)
         and starts[0] == 0 and starts == sorted(set(starts)) and starts[-1] < runtime,
         "Время должно возрастать от нуля до конца аудио")
    for row, start, stop in zip(rows, starts, starts[1:] + [runtime]):
        row.update(start_s=start, next_s=stop)
    return dict(duration_s=runtime, sha256=checksum, anchors=digest(anchors))


def attention_notes(extra, rev, signature):
    """Показать решение редактора на той реплике, к которой оно относится."""
    hook, audit, layers = extra["hook"], extra["audit"], extra["layers"]
    def note(agent, key, text):
        return dict(agent=agent, revision=rev, structure=signature, line_id=key,
                    kind="check", text=text)
    measure = hook["measurement"]
    opening = f'Количество слов — {measure["words"]} · ориентир 10–14. ' + hook["decision"]
    if hook.get("alternative"):
        opening += " Для сравнения — «" + hook["alternative"] + "»"
    yield note("Редактор хука", measure["line_id"], opening)
    for item in audit["edits"]:
        before = ("Было «" + item["before"] + "» " if item["before"] != item["after"]
                  else "Изменилась только подача. ")
        yield note("Редактор удержания", item["line_id"], before + item["risk"] + " " + item["test"])
    for review in audit.get("line_reviews", []):
        for item in review["edits"]:
            yield note("Редактор речи", item["line_id"],
                       "Было «" + item["before"] + "» " + item["reason"] + " " + item["context"])
    for key, text in layers["checked"].items():
        yield note("Проверка слоёв", key, text)


def analyze(project, annotations, draft=False, audio=None, notes=()):
    """Построить модель в порядке звучания. audio — запись версии из index.json."""
    project = Path(project)
    pack, m, rev, signature, ending = source(project, draft)
    a = annotations
    need(a.get("revision") == rev and a.get("structure") == signature,
         "Устарела разметка. Проверьте revision и structure")
    continuity.check_fields(a, "author", "Разметка")
    need(isinstance(a.get("scenes"), dict) and set(a["scenes"]) == {b["id"] for b in m["beats"]},
         "Проверьте состав сцен")
    need(isinstance(a.get("loops"), list) and len(a["loops"]) == len(m["loops"]),
         "Разметьте все петли")
    need(not draft or audio is None, "Черновику нельзя присвоить старый звук")
    words, rows = 0, []
    parent = {key: b["id"] for b in m["beats"] for key in b["rows"]}
    for pos, r in enumerate(pack["draft"]["scenes"]):
        n = len(r["text"].split())
        rows.append(dict(**r, pos=pos, scene_id=parent[r["id"]], words=n, offset=words,
                         start_s=None, next_s=None, opened=[], returned=[], closed=[],
                         left_open=[], lost=[], active=[]))
        words += n
    by_id = {r["id"]: r for r in rows}
    recording = timing(project, rev, rows, audio)
    loops = []
    for i, (q, points) in enumerate(zip(m["loops"], a["loops"]), 1):
        continuity.check_fields(points, "open end label", f"Петля {i}")
        need(type(points.get("index")) is int and points["index"] == i and
             type(points.get("implicit")) is bool, f"Проверьте номер и тип завязки {i}")
        path = [points["open"], *continuity.array(points, "returns", True), points["end"]]
        beats = [q["open"], *q["returns"], q["end"]]
        need(all(isinstance(k, str) and k in parent for k in path)
             and [parent[k] for k in path] == beats, f"Точки петли {i} не совпали с картой")
        ticks = [by_id[k] for k in path]
        need(all(x["pos"] <= y["pos"] for x, y in zip(ticks, ticks[1:])), "Неверный порядок петли")
        if ending:
            need(points["end"] == ending["loops"][i-1]["row"], f"Петля {i} расходится с финалом")
        ticks[0]["opened"].append(i)
        for row in ticks[1:-1]:
            row["returned"].append(i)
        key = {"closed": "closed", "open": "left_open", "lost": "lost"}[q["status"]]
        ticks[-1][key].append(i)
        gaps = [dict(first=x["id"], last=y["id"], lines=max(0, y["pos"]-x["pos"]-1),
                     words=max(0, y["offset"]-x["offset"]-x["words"]),
                     seconds=round(y["start_s"]-x["start_s"], 3) if recording else None)
                for x, y in zip(ticks, ticks[1:])]
        loops.append(dict(index=i, label=points["label"], implicit=points["implicit"], path=path,
                          question=q["question"], status=q["status"], result=q["result"],
                          gap=max(gaps, key=lambda g: g["words"]), gaps=gaps))
    active = set()
    for row in rows:
        row["before"] = len(active)
        active.update(row["opened"])
        active.difference_update(row["closed"])
        row["active"] = sorted(active)
        row["count"] = len(active)
    scenes, threads = [], []
    for beat in m["beats"]:
        key = beat["id"]
        x = a["scenes"][key]
        continuity.check_fields(x, "title emotion reason evidence", key)
        need(x["evidence"] in beat["rows"], "Укажите цитату из сцены " + key)
        for k, (lo, hi) in SCALES.items():
            need(type(x.get(k)) is int and lo <= x[k] <= hi, f"{key} · {k} вне шкалы")
        part = [by_id[k] for k in beat["rows"]]
        first, last = part[0], part[-1]
        for name in beat["lines"]:
            if name not in threads:
                threads.append(name)
        facts = list(dict.fromkeys(f for row in part for f in row["facts"]))
        scenes.append(dict(**beat, rating=x, offset=first["offset"], words=sum(r["words"] for r in part),
                           facts=facts, before=first["before"], after=last["count"],
                           peak=max(r["count"] for r in part), start_s=first["start_s"], next_s=last["next_s"],
                           joins=[j for j in m["joins"] if j["at"] == key],
                           opened=sum(len(r["opened"]) for r in part),
                           closed=sum(len(r["closed"]) for r in part),
                           returned=sum(len(r["returned"]) for r in part)))
    seen = set()
    for scene in scenes:
        seconds = scene["next_s"] - scene["start_s"] if recording else None
        scene["duration_s"] = round(seconds, 3) if recording else None
        scene["words_per_minute"] = round(scene["words"]*60/seconds, 1) if recording else None
        scene["new_facts"] = [f for f in scene["facts"] if f not in seen]
        seen.update(scene["facts"])
    notes = list(notes)
    extra = None
    if not draft and (pack["brief"].get("attention_pass") or pack["brief"].get("attention_required")):
        ready = project / "ready" / rev
        extra = read(ready / "attention.json")
        need(digest(extra) == read(ready / "director.json").get("attention")
             and extra["hook"]["revision"] == extra["layers"]["revision"] == rev
             and extra["layers"]["map"] == digest(m) and extra["audit"] == pack["brief"]["attention_pass"],
             "Проверка внимания относится к другой редакции или карте")
        notes.extend(attention_notes(extra, rev, signature))
        if extra["audit"].get("line_edit_required"):
            last = read(ready / "line-edit.json")
            need(digest(last) == read(ready / "director.json").get("line_edit")
                 and not story.line_edit.check(last, pack, rev, digest(m)),
                 "Проверьте итоговую вычитку")
            for item in last["kept"]:
                notes.append(dict(agent="Редактор речи", revision=rev, structure=signature,
                                  line_id=item["line_id"], kind="observation",
                                  text="Оставили «" + item["fragment"] + "». " + item["reason"]))
            if extra["audit"].get("fresh_review_required"):
                review = read(ready / "final-reader.json")
                need(digest(review) == read(ready / "director.json").get("final_reader")
                     and story.fresh_reading.check(review, pack, rev, digest(m), last),
                     "Проверьте независимое чтение готового текста")
                for item in story.fresh_reading.proposals(review, pack):
                    option = item["after"] or "Убрать реплику."
                    if item["protected"]:
                        option = "Только по решению автора. " + option
                    notes.append(dict(agent="Независимый читатель", revision=rev, structure=signature,
                                      line_id=item["line_id"], kind="proposal",
                                      text=f'Вариант — {option} {item["reason"]} Риск — {item["cost"]}'))
    for note in notes:
        continuity.check_fields(note, "revision structure agent line_id kind text", "Наблюдение")
        need(note["revision"] == rev and note["structure"] == signature
             and note["line_id"] in by_id and note["kind"] in ("check", "proposal", "observation", "listener"),
             "Проверьте версию, тип и реплику наблюдения")
    peak = max(row["count"] for row in rows)
    summary = dict(words=words, peak=peak, peak_at=[r["id"] for r in rows if r["count"] == peak],
                   opened=len(loops), returns=sum(len(r["returned"]) for r in rows),
                   joins=len(m["joins"]), facts=len(seen), scenes=len(scenes), lines=len(rows),
                   implicit=sum(q["implicit"] for q in loops),
                   **{s: sum(q["status"] == s for q in loops) for s in ("open", "closed", "lost")})
    summary["returns_per_100_words"] = round(100*summary["returns"]/words, 2)
    summary["peak_first"] = summary["peak_at"][0]
    summary["gap_words"] = max(q["gap"]["words"] for q in loops)
    return dict(api=VERSION, title=pack["draft"]["title"], revision=rev, structure=signature,
                map_id=digest(m), annotation_id=digest(a), author=a["author"], draft=draft,
                layers=pack["brief"]["layers"], summary=summary, lines=rows, scenes=scenes, loops=loops,
                threads=threads, setups=m["setups"], audio=recording, ending=ending,
                facts=[f for f in pack["research"]["facts"] if f["id"] in seen],
                sources=pack["research"]["sources"], notes=notes, **({"attention": extra} if extra else {}))


def at(model, line_id):
    row = next((r for r in model["lines"] if r["id"] == line_id), None)
    need(row, "Нет реплики " + line_id)
    return dict(api=VERSION, revision=model["revision"], structure=model["structure"],
                audio=model["audio"],
                annotation_id=model["annotation_id"], line=row,
                scene=next(s for s in model["scenes"] if s["id"] == row["scene_id"]),
                active=[q for q in model["loops"] if q["index"] in row["active"]],
                notes=[n for n in model["notes"] if n["line_id"] == line_id])


def build_page(models, tracks=None):
    """Собрать автономный HTML. Всё, включая MP3, остаётся локальным."""
    need(models, "Нет данных для лаборатории")
    for key, model in models.items():
        need(re.fullmatch(r"[a-zA-Z0-9_-]+", key), "Проверьте ключ редакции")
        if model["audio"]:
            need(tracks and key in tracks, "Укажите MP3 для " + key)
            actual = hashlib.sha256(base64.b64decode(tracks[key], validate=True)).hexdigest()
            need(actual == model["audio"]["sha256"], "Разметка относится к другому монтажу")
    assets = ROOT / "lab/ui"
    shell = (assets / "index.html").read_text(encoding="utf8")
    js = (assets / "lab.js").read_text(encoding="utf8")
    css = (assets / "lab.css").read_text(encoding="utf8")
    encoded = json.dumps(dict(models=models, tracks=tracks or {}), ensure_ascii=False,
                         separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    return shell.replace("/*STYLE*/", css).replace("/*APP*/", js).replace("/*DATA*/", encoded)


def demo():
    models, tracks = {}, {}
    folder = ROOT / "episodes/znakomy-golos"
    index = read(folder / "index.json")
    versions = list(reversed(index["versions"]))
    # Имена файлов v08.json и v08-2.json сортируются не в порядке выхода.
    versions.sort(key=lambda entry: entry["id"] != index["script"])
    for entry in versions:
        v = entry["id"]
        file = ROOT / "lab/annotations" / (v + ".json")
        if not file.is_file():
            continue
        notes = [read(p) for p in sorted((ROOT / "lab/notes" / v).glob("*.json"))]
        models[v] = analyze(folder / v, read(file), audio=entry if entry["recording"] else None, notes=notes)
        if models[v]["audio"]:
            tracks[v] = base64.b64encode((folder / v / "audio.mp3").read_bytes()).decode("ascii")
    return models, tracks


def serve(models, tracks, port):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlsplit
    page = build_page(models, tracks).encode()
    index = {v: {k: model[k] for k in ("revision", "structure", "annotation_id", "title", "summary")}
             for v, model in models.items()}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            if self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
                self.send_error(403)
                return
            mime = "application/json"
            if path == "/":
                mime, data = "text/html", page
            elif path == "/api/v1/versions":
                data = story.dump(index).encode()
            else:
                match = re.fullmatch(r"/api/v1/versions/([a-zA-Z0-9_-]+)(?:/lines/([a-zA-Z0-9_-]+))?", path)
                if not match or match[1] not in models:
                    self.send_error(404)
                    return
                model = models[match[1]]
                try:
                    data = story.dump(at(model, match[2]) if match[2] else model).encode()
                except ValueError:
                    self.send_error(404)
                    return
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"http://127.0.0.1:{port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=("template", "analyze", "build", "serve"))
    ap.add_argument("--project", type=Path, help="Папка с шестью входами. Без неё — демонстрация по архиву")
    ap.add_argument("--annotations", type=Path)
    ap.add_argument("--draft", action="store_true", help="Работать по уже созданной карте до выпуска")
    ap.add_argument("--note", type=Path, action="append", default=[], help="Файл замечания или массив")
    ap.add_argument("--audio-entry", type=Path, help="Одна запись из индекса. Нужны audio.mp3 и anchors.json")
    ap.add_argument("--at", help="ID реплики")
    ap.add_argument("--version", help="Версия примера. По умолчанию текущая размеченная редакция")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args()
    try:
        if args.command == "template":
            need(args.project, "Укажите --project")
            output = story.dump(template(args.project, args.draft))
        else:
            if args.project:
                need(args.annotations, "Укажите --annotations")
                notes = []
                for p in args.note:
                    obj = json.loads(p.read_text(encoding="utf8"))
                    notes.extend(obj if isinstance(obj, list) else [obj])
                meta = read(args.audio_entry) if args.audio_entry else None
                model = analyze(args.project, read(args.annotations), args.draft, meta, notes)
                key = model["revision"]
                models, tracks = {key: model}, {}
                if meta:
                    tracks[key] = base64.b64encode((args.project / "audio.mp3").read_bytes()).decode("ascii")
            else:
                need(not (args.annotations or args.draft or args.note or args.audio_entry),
                     "Для пользовательских данных укажите --project")
                models, tracks = demo()
                key = args.version or next(iter(models))
            if args.command == "serve":
                need(1 <= args.port <= 65535, "Проверьте порт")
                return serve(models, tracks, args.port)
            if args.command == "analyze":
                need(key in models, "Нет этой редакции")
                output = story.dump(at(models[key], args.at) if args.at else models[key])
            if args.command == "build":
                need(args.output and args.output.suffix.lower() == ".html", "Укажите файл вывода -o ...html")
                output = build_page(models, tracks)
        if args.output:
            args.output.parent.mkdir(exist_ok=True, parents=True)
            with args.output.open("x", encoding="utf8") as f:
                f.write(output)
            print(args.output)
        else:
            sys.stdout.write(output)
    except (KeyError, OSError, ValueError, TypeError, IndexError) as exc:
        ap.error(str(exc))


if __name__ == "__main__":
    main()
