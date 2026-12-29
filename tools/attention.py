#!/usr/bin/env python3
"""Проверка вступления и перенос правок удержания на отдельный снимок."""
import argparse
import copy
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "skills/audio-story-ru/scripts"))
import story
import engagement
from continuity import digest, require, check_fields


def catalog():
    items = json.loads((ROOT / "skills/attention-editor/triggers.json").read_text(encoding="utf8"))
    require([t["id"] for t in items] == list(range(1, 56)), "Проверьте номера приёмов")
    for item in items:
        check_fields(item, "name when action guard", "Приём")
        require(item["source"] == ("guide" if item["id"] <= 50 else "studio"), "Проверьте происхождение")
        expected = "text" if item["id"] <= 41 or item["id"] > 50 else "sfx" if item["id"] in (48,49) else "delivery"
        require(item["layer"] == expected, "Не совпадает слой приёма")
    return {t["id"]: t for t in items}


def base(folder):
    pack = story.load_pack(folder)
    rev, freeze = story.packet(folder, pack)
    require(story.revision(story.load_pack(freeze)) == rev, "Изменён исходный снимок")
    m, cuts = story.structure(folder, pack, "release")
    story.ending_review(folder, pack, m)
    story.reviews(freeze, rev, pack)
    return pack, dict(base_revision=rev, base_map=digest(m), base_cuts=digest(cuts))


def prepare(folder):
    pack, meta = base(folder)
    return dict(**meta, opening=engagement.measure(pack), edits=[], kept=[])


def apply(folder, proposal, dest):
    pack, meta = base(folder)
    require(all(proposal.get(k) == v for k, v in meta.items()),
            "Предложение относится к другой редакции или карте")
    require(not dest.exists(), "Выберите новую папку редакции")
    require(folder.resolve() not in dest.resolve().parents, "Создайте редакцию вне принятой папки")
    data = copy.deepcopy(pack)
    briefing = data["brief"]
    rows = {row["id"]: row for row in data["draft"]["scenes"]}
    locked = briefing.get("opening", []) + briefing.get("locked", [])
    edits, kept, items = proposal["edits"], proposal["kept"], catalog()
    require(isinstance(edits, list) and isinstance(kept, list) and kept, "Укажите, что решили сохранить")
    visited = set()
    for edit in edits:
        check_fields(edit, "line_id before after direction risk test payoff", "Правка")
        key, methods = edit["line_id"], edit.get("triggers")
        require(key in rows and key not in visited, "Нет реплики или повтор " + key)
        visited.add(key)
        row = rows[key]
        require(row["text"] == edit["before"], "Цитата не совпала " + key)
        require(edit["payoff"] in rows and list(rows).index(edit["payoff"]) >= list(rows).index(key),
                "Проверьте место отдачи " + key)
        require(isinstance(methods, list) and methods and all(type(n) is int and n in items for n in methods)
                and len(set(methods)) == len(methods), "Проверьте приёмы " + key)
        layers = {items[n]["layer"] for n in methods}
        require("sfx" not in layers, "Звуковое оформление не входит в текстовый проход")
        if row["text"] != edit["after"]:
            require(row["text"] not in locked, "Защищённая реплика " + key)
            require("text" in layers, "Для изменения слов нужен текстовый приём")
        else:
            require(row["direction"] != edit["direction"] and "delivery" in layers,
                    "Нет изменения или не указан приём подачи")
        row.update(text=edit["after"], direction=edit["direction"])
    for item in kept:
        check_fields(item, "line_id reason", "Сохранённое место")
        require(item["line_id"] in rows and item["line_id"] not in visited, "Проверьте решение сохранить")
    briefing["attention_pass"] = dict(**meta, edits=edits, kept=kept,
                                     line_edit_required=True, fresh_review_required=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        new = Path(tmp) / "pass"
        for name, obj in data.items():
            story.save(new / (name+".json"), story.dump(obj))
        story.save(new / "attention-base.json", story.dump(engagement.baseline(pack, meta["base_revision"])))
        story.load_pack(new)
        engagement.check_changes(data, new)
        require(not dest.exists(), "Папка назначения уже занята")
        new.rename(dest)
    story.freeze(dest, data)
    return story.revision(data)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="task", required=True)
    for task in ("hook", "plan", "apply"):
        sub = subs.add_parser(task)
        sub.add_argument("source", type=Path)
        if task == "apply":
            sub.add_argument("proposal", type=Path)
            sub.add_argument("destination", type=Path)
        else:
            sub.add_argument("-o", "--output", type=Path)
        if task == "hook":
            sub.add_argument("--review", type=Path, help="Заключение редактора первой фразы")
    args = cli.parse_args()
    p = args.source.resolve()
    try:
        if args.task == "apply":
            rev = apply(p, story.read(args.proposal), args.destination.resolve())
            print("Новый снимок", rev)
            return
        if args.task == "plan":
            result = prepare(p)
        elif p.is_file():
            require(not args.review, "Заключение привязывается к папке выпуска")
            result = engagement.first_phrase(p.read_text(encoding="utf8"))
        else:
            pack = story.load_pack(p)
            rev = story.revision(pack)
            result = dict(revision=rev, measurement=engagement.measure(pack))
            if args.review:
                review = story.read(args.review)
                require(review.get("revision") == rev and review.get("measurement") == result["measurement"],
                        "Редактору нужен свежий шаблон hook")
                engagement.check_hook(review, pack, rev)
                result = review
        if args.output:
            story.save(args.output, story.dump(result))
        else:
            print(story.dump(result), end="")
    except (OSError, ValueError, TypeError, KeyError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
