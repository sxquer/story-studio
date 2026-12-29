#!/usr/bin/env python3
"""Подготовка и контроль выпусков. Только локальные файлы, Python 3.9+."""
import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import continuity
import ending
import engagement
import line_edit
import fresh_reading


def need(test, message):
    if not test:
        raise ValueError(message)

def read(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    need(isinstance(data, dict), f"{path.name} должен содержать объект")
    return data

def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"

def save(path, text):
    if path.exists():
        need(path.read_text(encoding="utf-8") == text, f"Уже существует другая версия {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        f.write(text)

def fields(obj, keys, place):
    for key in keys.split():
        need(isinstance(obj.get(key), str) and obj[key].strip(), f"{place} — нет {key}")

def index(rows, prefix, keys):
    need(isinstance(rows, list) and rows, f"Нет записей {prefix}")
    out = {}
    for item in rows:
        need(isinstance(item, dict), f"Ожидался объект {prefix}")
        fields(item, "id " + keys, prefix)
        code = item["id"]
        need(re.fullmatch(prefix+r'[1-9]\d*',code) and code not in out, f"Некорректный или повторный ID {code}")
        out[code] = item
    return out

def links(item, key, table):
    refs = item.get(key)
    need(isinstance(refs, list) and refs and all(ref in table for ref in refs), f"{item['id']} — проверьте {key}, получено {refs}")

def layer_template():
    return {"emotion":{"start":"","final_idea":""},
            "logic":{"question":"","answer":"","facts":[]},
            "delivery":""}

def check_layers(layers, scenes):
    need(isinstance(layers,dict),"В brief.layers нужны три слоя истории")
    for name,keys in (("emotion","start final_idea"),("logic","question answer")):
        need(isinstance(layers.get(name),dict),"Нет объекта brief.layers."+name)
        fields(layers[name],keys,"brief.layers."+name)
    fields(layers,"delivery","brief.layers")
    used = {ref for s in scenes.values() for ref in s["facts"]}
    anchors = layers["logic"].get("facts")
    need(isinstance(anchors,list) and anchors,"Укажите опорные факты в brief.layers.logic.facts")
    for ref in anchors:
        need(isinstance(ref,str) and ref in used,f"Опорный факт {ref} не использован в репликах. Сверьте layers.logic.facts и draft.json")

def load_pack(root):
    pack = {name: read(root/(name+".json")) for name in ("brief","research","choice","draft")}
    b, r, choice, d = pack.values()
    fields(b, "topic audience mode", "brief")
    need(b["mode"] in ("audio","script"), "mode = audio или script")
    need(b.get("minutes") is None or (type(b["minutes"]) in (int,float) and math.isfinite(b["minutes"]) and b["minutes"]>0), "Неверная длительность")
    src = index(r.get("sources"),"S","title url locator")
    facts = index(r.get("facts"),"F","claim status")
    for fact in facts.values():
        links(fact,"sources",src)
        need(fact["status"] in ("verified","uncertain","attributed"), "Недопустимый статус "+fact["id"])
        if fact["status"] != "verified":
            fields(fact,"note",fact["id"])
    fields(choice,"selected why promise limit","choice")
    need(choice["selected"] in ("pitch-a.json","pitch-b.json"), "Выберите вариант A или B")
    for name in ("pitch-a","pitch-b"):
        pitch = pack[name] = read(root/(name+".json"))
        if pitch.get("gap") and name+".json" != choice["selected"]:
            continue
        fields(pitch,"angle opening question answer risk",name)
        for beat in index(pitch.get("beats"),"B","before event after").values():
            links(beat,"facts",facts)
    fields(d,"title","draft")
    scenes = index(d.get("scenes"),"R","kind text direction")
    if "blind_after" in d:
        need(d["blind_after"] in list(scenes)[:-1],"blind_after должен указывать на реплику до развязки")
    for code,s in scenes.items():
        if s["kind"]=="fact":
            links(s,"facts",facts)
        else:
            need(s["kind"]=="bridge" and s.get("facts")==[], "Укажите факт или переход для "+code)
        need(not re.search(r'https?://|\[|\]|\d|[<>]|\{',s["text"]), f"Проверьте цифры или разметку в {code}")
    need(any(s["facts"] for s in scenes.values()),"Нет ни одной реплики с фактами")
    if "opening" in b or "locked" in b:
        words=spoken(pack)
        first=b.get("opening",[])
        locked=b.get("locked",[])
        need(isinstance(first,list) and words[:len(first)]==first,"Изменилось заданное вступление")
        need(isinstance(locked,list) and all(s in words for s in locked),"Потеряна защищённая реплика")
    # Не меняем старые снимки и их идентификаторы.
    if "layers" in b:
        check_layers(b["layers"],scenes)
    return pack

def revision(pack):
    canonical = json.dumps(pack,sort_keys=True,ensure_ascii=False).encode()
    return hashlib.sha256(canonical).hexdigest()[:16]

def packet(root, pack):
    rev = revision(pack)
    folder = root/"reviews"/rev
    return rev,folder

def spoken(pack):
    return [s["text"].strip() for s in pack["draft"]["scenes"]]

def reading(pack):
    parts = spoken(pack)
    if pack["draft"].get("blind_after"):
        ids=[s["id"] for s in pack["draft"]["scenes"]]
        cut=1+ids.index(pack["draft"]["blind_after"])
    else:
        cut = 1
        if len(parts)==1:
            parts = re.split(r'(?<=[.!?…])\s+|(?<=[.!?…]»)\s+',parts[0],maxsplit=1)
            need(len(parts)>1,"Разделите вступление и продолжение для слепой проверки")
        while cut<len(parts)-1 and len(" ".join(parts[:cut]).split())<22:
            if parts[cut-1].endswith(("?","?»")):
                break
            cut+=1
    return {"first.txt":"\n\n".join(parts[:cut])+"\n","rest.txt":"\n\n".join(parts[cut:])+"\n",
            "revision.txt":revision(pack)+"\n"}

def freeze(root, pack):
    rev,folder = packet(root,pack)
    audit = pack["brief"].get("attention_pass")
    if audit:
        engagement.check_changes(pack, root)
    blind = folder/"blind"
    files=reading(pack)
    for name,obj in pack.items():
        save(folder/(name+".json"),dump(obj))
    save(folder/"revision.txt",rev+"\n")
    for name,value in files.items():
        save(blind/name,value)
    if audit:
        save(folder/"queue.json",dump(engagement.queue(audit,rev)))
    print(folder)
    print("Сначала драматург строит structure.json, затем два помощника проверяют финал и сокращения.")
    if audit:
        print("Отдельно передайте первую фразу редактору хука и проверьте все слои по",folder/"queue.json")
    print("Слушатель получает только",blind)
    print("Фактчекер получает снимок в",folder)

def reviews(folder, rev, pack):
    need((folder/"revision.txt").read_text(encoding="utf-8").strip()==rev,"Изменилась версия проверки")
    for name,value in reading(pack).items():
        need((folder/"blind"/name).read_text(encoding="utf-8")==value,"Изменён файл проверки "+name)
    pending=[p for p in ("blind/first-reaction.txt","blind/listener.json","checker.json") if not (folder/p).is_file()]
    need(not pending,"Не завершено рецензирование. Отсутствуют файлы " + ", ".join(pending))
    reaction = (folder/"blind"/"first-reaction.txt").read_text(encoding="utf-8").strip()
    need(reaction,"Нет реакции на начало")
    ids = {s["id"] for s in pack["draft"]["scenes"]}
    reports=[]
    for role,base,required in (("listener",folder/"blind","retelling payoff"),("checker",folder,"evidence")):
        result=read(base/(role+".json"))
        if role=="listener" and "layers" in pack["brief"]:
            required+=" meaning"
        fields(result,required,role)
        need(result.get("revision")==rev,"Устарела рецензия "+role)
        if role=="checker":
            checked=result.get("checked",[])
            need(isinstance(checked,list) and len(checked)==len(ids) and set(checked)==ids,"Фактчекер проверил не все реплики или повторил ID")
        need(result.get("verdict")=="pass" and result.get("issues")==[],f"Нужна доработка по рецензии {role}")
        reports.append(result)
    return reaction,*reports

def structure(root, pack, mode):
    rev,folder=packet(root,pack)
    need(folder.is_dir(),"Создайте снимок командой freeze, затем перестройте карту")
    need(revision(load_pack(folder))==rev,"Снимок изменён")
    path=folder/"structure.json"
    need(path.is_file(),f"Драматургу нужна новая карта {path}")
    m=read(path)
    passed=continuity.validate(m,pack["draft"]["scenes"],rev)
    dest=folder/"maps"/continuity.digest(m)
    save(dest/"map.md",continuity.render(m))
    save(dest/"structure.json",dump(m))
    save(dest/"map.html",continuity.interactive(m,pack))
    if mode=="map":
        print(dest)
        print("Карта проверена по форме. Решение драматурга —",m["verdict"])
        return
    if mode=="ending":
        path=dest/"ending.json"
        if not path.exists():
            save(dest/"ending-template.json",dump(ending.template(m,pack)))
            print(dest/"ending-template.json")
            print("Редактор финала заполняет шаблон и сохраняет рядом ending.json. Повторите команду.")
            return
        decision=read(path)
        need(ending.check(decision,m,pack),"Финал требует правки. "+" ".join(str(s) for s in decision.get("issues",[])))
        need(passed,"Драматург ещё не принял карту")
        print("Проверена форма заключения по финалу",path)
        return
    need((dest/"cuts.json").is_file(),f"Ассистент должен проверить карту и создать {dest}/cuts.json")
    notes=read(dest/"cuts.json")
    b=pack["brief"]
    locked=b.get("locked",[])+b.get("opening",[])
    shorter=continuity.cut(pack["draft"],notes,dest.name,locked)
    if mode=="cuts":
        if notes["edits"]:
            target=dest/"proposals"/continuity.digest(notes)/"draft.json"
            save(target,dump(shorter))
            print(target)
            print("Предложение. Сверьте факты, верните автору и снова выполните freeze.")
        else:
            print("Сокращений нет.")
        for issue in m["issues"]+notes["issues"]:
            print(issue)
        return
    need(passed and not notes["issues"] and not notes["edits"], "Драматург или ассистент запросил правки. Проверьте cuts и пересоберите карту.")
    return m,notes


def ending_review(root,pack,m):
    rev,folder=packet(root,pack)
    path=folder/"maps"/continuity.digest(m)/"ending.json"
    old=root/"ready"/rev/"director.json"
    if old.is_file() and not path.exists():
        prior=read(old)
        if (prior.get("revision")==rev and prior.get("scenes")==pack["draft"]["scenes"]
                and "ending" not in prior):
            return None  # Ранее принятая редакция старого формата.
    need(path.is_file(),f"Редактор финала ещё не проверил развязку. Выполните ending. Нужен {path}")
    review=read(path)
    need(ending.check(review,m,pack),"Редактор финала запросил правки")
    return review

def recording(root,pack,audio,mode):
    from audio_check import measure
    rev,folder=packet(root,pack)
    ready=root/"ready"/rev
    need((ready/"director.json").is_file(),"Нужна принятая версия текста. Запустите release.")
    m,notes=structure(root,pack,"release")
    reviews(folder,rev,pack)
    extra = engagement.validate(pack,folder,rev,m)
    last = line_edit.final(pack,folder,rev,m)
    fresh = fresh_reading.final(pack,folder,rev,m,last)
    if fresh:
        need(read(ready/"director.json").get("final_reader") == continuity.digest(fresh)
             and read(ready/"final-reader.json") == fresh,
             "Проверьте итоговое независимое чтение и повторите release")
    if last:
        need(read(ready/"director.json").get("line_edit") == continuity.digest(last),
             "Повторите release после финальной вычитки")
    if extra:
        need(read(ready/"director.json").get("attention") == continuity.digest(extra),
             "Повторите release после проверки удержания и вступления")
    need(read(ready/"director.json").get("structure")==continuity.digest([m,notes]),"Повторите release после изменения карты")
    need((ready/"voice.txt").read_text(encoding="utf-8")=="\n\n".join(spoken(pack)),"Изменился текст записи")
    source={"revision":rev,"map":continuity.digest(m),"audio":continuity.track_signature(audio)}
    end=ending_review(root,pack,m)
    if end:
        source["ending"]=continuity.digest(end)
        need(read(ready/"director.json").get("ending")==source["ending"],"Повторите release после правок финала")
    source["take"]=continuity.digest(source)
    dest=folder/"takes"/source["take"]
    if mode=="take":
        source["duration_s"]=measure(Path(audio))["duration_s"]
        save(dest/"take.json",dump(source))
        save(dest/"map.md",continuity.render(m))
        print(dest)
        if end:
            save(dest/"ending.md",ending.report(end))
            print("Редактор финала слушает монтаж независимо и заполняет T/ending.json")
        print("Драматург должен прослушать этот монтаж и записать performance.json")
        return
    need((dest/"take.json").is_file(),"Монтаж ещё не проверялся. Выполните take и повторите прослушивание.")
    meta=read(dest/"take.json")
    need(all(meta.get(k)==v for k,v in source.items()),"Версия прослушивания изменилась")
    need((dest/"performance.json").is_file(),"Нет проверки звучания драматургом")
    review=read(dest/"performance.json")
    continuity.listen(m,review,meta)
    if end:
        need((dest/"ending.json").is_file(),"Редактор финала ещё не прослушал этот монтаж")
        closing=read(dest/"ending.json")
        ending.listen(closing,source)
        meta["ending_heard"]=continuity.digest(closing)
    save(dest/"accepted.json",dump(dict(meta,performance=continuity.digest(review))))
    print("Звучание этой версии проверено",dest)


def release(root,pack):
    rev,folder=packet(root,pack)
    need(folder.is_dir(),"Сначала заморозьте текущую версию командой freeze")
    need(revision(load_pack(folder))==rev,"Снимок изменён, проверьте версию")
    # Точный повтор старого принятого выпуска сохраняет его прежний формат.
    old=root/"ready"/rev/"director.json"
    prior=read(old) if old.is_file() else {}
    archive=(prior.get("revision")==rev and prior.get("scenes")==pack["draft"]["scenes"]
             and "structure" not in prior and not (folder/"structure.json").exists())
    if not archive:
        m,notes=structure(root,pack,"release")
    reaction,listener,checker=reviews(folder,rev,pack)
    extra = engagement.validate(pack,folder,rev,m if not archive else {})
    last = line_edit.final(pack,folder,rev,m if not archive else {})
    fresh = fresh_reading.final(pack,folder,rev,m if not archive else {},last)
    b,d=pack["brief"],pack["draft"]
    script="\n\n".join(spoken(pack))
    dest = root/"ready"/rev
    words=len(script.split())
    meta={"revision":rev,"words":words,"characters":len(script),"bytes_utf8":len(script.encode()),"target_seconds":round(b["minutes"]*60) if b.get("minutes") else None,"scenes":d["scenes"]}
    report=["# "+d["title"],b["topic"],"## Редакторское решение",pack["choice"]["why"],pack["choice"]["limit"]]
    if "layers" in b:
        layers=meta["layers"]=b["layers"]
        emotion,logic=layers["emotion"],layers["logic"]
        report+=["## Эмоциональная идея","**В начале**  \n"+emotion["start"],
                 "**Большая финальная идея**  \n"+emotion["final_idea"],
                 "## Логическая идея, история и факты",logic["question"],logic["answer"],
                 "**Опорные факты** · "+", ".join(logic["facts"]),
                 "## Подача и интонирование · замысел до записи",layers["delivery"]]
    report+=["## Проверка текста агентами","Первое впечатление до развязки",reaction,"Пересказ",listener["retelling"],listener["payoff"]]
    if "layers" in b:
        report+=["Что изменилось для слушателя при чтении",listener["meaning"]]
    report+=["Проверка фактов",checker["evidence"],"## Реплики и основания"]
    used=set()
    for s in d["scenes"]:
        used.update(s["facts"])
        report += ["### "+s["id"]+" · "+(", ".join(s["facts"]) or "переход"),s["text"],"*"+s["direction"]+"*"]
    report.append("## Проверенные формулировки и версии")
    sources=set()
    for f in pack["research"]["facts"]:
        if f["id"] in used:
            sources.update(f["sources"])
            kind={"verified":"факт","attributed":"с атрибуцией","uncertain":"предположение"}[f["status"]]
            report.append("**{} · {} · {}**  \n{} {}".format(f["id"],kind,", ".join(f["sources"]),f["claim"],f.get("note","")))
    report.append("## Источники")
    for s in pack["research"]["sources"]:
        if s["id"] in sources:
            name=s["title"]
            if s["url"].startswith(("https://","http://")):
                name="[{}]({})".format(name,s["url"])
            else:
                name+=" · "+s["url"]
            report.append("**"+s["id"]+"** "+name+"  \n"+s["locator"])
    if not archive:
        end=ending_review(root,pack,m)
        if end:
            meta["ending"]=continuity.digest(end)
            save(dest/"ending.json",dump(end))
            save(dest/"ending.md",ending.report(end))
            report.append(ending.report(end).strip())
        meta["structure"]=continuity.digest([m,notes])
        save(dest/"map.md",continuity.render(m))
        save(dest/"structure.json",dump(m))
        save(dest/"cuts.json",dump(notes))
        save(dest/"map.html",continuity.interactive(m,pack))
        report+=["## Связи сцен","[Карта сюжетных линий](map.md)",notes["kept"]]
    if extra:
        meta["attention"] = continuity.digest(extra)
        save(dest/"attention.json",dump(extra))
        save(dest/"attention.md",engagement.report(extra))
        hook = extra["hook"]
        report.extend(["## Первая фраза",hook["measurement"]["phrase"],
                       hook["decision"],"## Повторная проверка слоёв"])
        report.extend(extra["layers"][k] for k in ("emotion","logic","delivery","connections"))
    if last:
        meta["line_edit"] = continuity.digest(last)
        save(dest/"line-edit.json",dump(last))
        save(dest/"line-edit.md",line_edit.render(last,extra["audit"].get("line_reviews",[])))
        report.append("[Финальная вычитка](line-edit.md)")
    if fresh:
        meta["final_reader"] = continuity.digest(fresh)
        save(dest/"final-reader.json",dump(fresh))
        save(dest/"final-reader.md",fresh_reading.render(fresh,pack))
        report.append("[Независимое чтение и предлагаемые правки](final-reader.md)")
        print("Покажите автору результат и предложения из",dest/"final-reader.md")
    save(dest/"director.json",dump(meta))
    save(dest/"editor.md","\n\n".join(report)+"\n")
    save(dest/"voice.txt",script)
    print(dest)
    timing=f"Цель {meta['target_seconds']} с." if meta["target_seconds"] else "Свободный хронометраж."
    print(f"Объём в словах — {words}, знаков — {len(script)}, байт UTF-8 — {len(script.encode())}. {timing}")
    print("Текст подготовлен. Проверка записи выполняется отдельно.")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    init=sub.add_parser("init", help="Создать новый проект")
    init.add_argument("path",type=Path)
    init.add_argument("topic")
    init.add_argument("--minutes",type=float,help="Только если заказан конкретный хронометраж")
    init.add_argument("--audience",default="Взрослый без специальной подготовки")
    init.add_argument("--materials",default="Открытые источники")
    init.add_argument("--mode",choices=["audio","script"],default="audio")
    for name,desc in (("freeze","Сохранить версию для проверки"),("release","Подготовить проверенный текст к чтению")):
        sub.add_parser(name,help=desc).add_argument("path",type=Path)
    sub.add_parser("preview",help="Черновик без независимой приёмки").add_argument("path",type=Path)
    for name,desc in (("map","Проверить карту драматурга"),("ending","Создать шаблон или проверить заключение редактора финала"),("cuts","Собрать сокращения ассистента"),
                      ("take","Передать монтаж на проверку"),("finish","Проверить заключение по звуку")):
        cmd=sub.add_parser(name,help=desc)
        cmd.add_argument("path",type=Path)
        if name in ("take","finish"):
            cmd.add_argument("audio",type=Path)
    a=parser.parse_args()
    root=a.path.resolve()
    if a.cmd=="init":
        need(a.topic.strip() and (a.minutes is None or (a.minutes>0 and math.isfinite(a.minutes))),"Проверьте тему и длительность")
        need(not root.exists() or not any(root.iterdir()),"Для нового выпуска выберите пустую папку")
        brief={k:v for k,v in vars(a).items() if k not in ("path","cmd")}
        brief["layers"]=layer_template()
        if (Path(__file__).resolve().parents[3]/"tools/attention.py").is_file():
            brief["attention_required"]=True
        save(root/"brief.json",dump(brief))
        print(root/"brief.json")
    elif a.cmd in ("map","ending","cuts"):
        structure(root,load_pack(root),a.cmd)
    elif a.cmd in ("take","finish"):
        recording(root,load_pack(root),a.audio,a.cmd)
    elif a.cmd=="preview":
        pack=load_pack(root)
        path=root/"previews"/revision(pack)/"черновик.txt"
        save(path,"Черновик без независимой приёмки\n\n"+"\n\n".join(spoken(pack)))
        print(path)
    else:
        (freeze if a.cmd=="freeze" else release)(root,load_pack(root))

if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,TypeError,KeyError) as e:
        sys.exit("Выпуск остановлен. "+str(e))
