"""Редакторские проверки. Все связи заданы порядком звучания, не номерами реплик."""
import hashlib
import json
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def nonempty(s):
    return isinstance(s, str) and bool(s.strip())


def check_fields(record, keys, what):
    require(isinstance(record, dict), "Нужен объект " + what)
    for k in keys.split():
        require(nonempty(record.get(k)), f"{what} — заполните {k}")


def array(obj, key, empty=False):
    value = obj.get(key)
    require(isinstance(value, list) and (empty or value), "Проверьте список " + key)
    return value


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def verdict(obj):
    issues = array(obj, "issues", True)
    require(all(nonempty(i) for i in issues), "Замечания должны быть пояснены")
    require(obj.get("verdict") == ("revise" if issues else "pass"), "Сверьте verdict и issues")
    return not issues


def validate(m, scenes, rev):
    require(m.get("revision") == rev, "Карта устарела. Драматург должен перечитать текущую версию")
    check_fields(m, "change", "Карта")
    passed = verdict(m)
    beats = array(m, "beats")
    rows, lines, order = [], {}, {}
    for i, b in enumerate(beats):
        check_fields(b, "id turn emotion next", "Сцена")
        key = b["id"]
        require(key not in order, "Дважды указана сцена "+key)
        order[key] = i
        rows.extend(array(b, "rows"))
        names = array(b, "lines")
        require(all(nonempty(n) for n in names) and len(names)==len(set(names)), "Проверьте линии "+key)
        lines[key] = set(names)
    require(rows == [s["id"] for s in scenes], "Проверьте полноту и порядок реплик карты")
    for loop in array(m,"loops"):
        check_fields(loop, "question open end status result", "Петля")
        path = [loop["open"], *array(loop,"returns",True), loop["end"]]
        require(all(k in order for k in path), "Неизвестная сцена в петле "+loop["question"])
        positions = [order[k] for k in path]
        require(positions==sorted(positions) and (len(set(path))==len(path) or len(path)==2),
                "Нарушен порядок открытия, возвратов или ответа")
        require(loop["status"] in ("closed","open","lost"),"Неизвестный исход петли")
        require(not passed or loop["status"]!="lost","Потерянное обещание требует правки")
    for item in array(m,"setups"):
        check_fields(item,"who first payoff work","Подготовка развязки")
        left,right=item["first"],item["payoff"]
        require(left in order and right in order and order[left]<=order[right],"Проверьте опору "+item["who"])
        require(not passed or len(beats)==1 or left!=right,
                "Опора развязки появляется в самой развязке — "+item["who"])
    joins = array(m,"joins",True)
    for j in joins:
        check_fields(j,"at effect","Схождение")
        names = array(j,"lines")
        require(j["at"] in order and len(names)>=2 and len(names)==len(set(names)) and
                set(names)<=lines[j["at"]], "Схождение указывает на отсутствующие или повторные линии")
    if passed and len(set.union(*lines.values()))>1:
        require(joins,"Проверьте, где сходятся линии рассказа")
    return passed


def render(m):
    out = ["# Карта сюжетных линий",m["change"],"## Ход рассказа"]
    prior=[]
    for b in m["beats"]:
        out += ["### "+b["id"]+" · "+", ".join(b["rows"])+" · "+" / ".join(b["lines"])]
        left = [n for n in prior if n not in b["lines"]]
        if left:
            out += ["*Оставляем на этом переходе* — "+", ".join(left)]
        out.extend([b["turn"],"**Переживание и подача**  \n"+b["emotion"],"**Что подхватывает следующая сцена**  \n"+b["next"]])
        prior=b["lines"]
    out.append("## Открытые вопросы и развязки")
    for l in m["loops"]:
        status={"open":"намеренно открыта","closed":"закрыта","lost":"потеряна"}[l["status"]]
        out+=["**"+l["question"]+"** · "+" → ".join([l["open"],*l["returns"],l["end"]])+" · "+status+"  \n"+l["result"]]
    out.append("## Подготовка финала")
    for p in m["setups"]:
        out+=["**"+p["who"]+"** · "+p["first"]+" → "+p["payoff"]+"  \n"+p["work"]]
    if m["joins"]:
        out.append("## Где истории сходятся")
        for j in m["joins"]:
            out+=["**"+j["at"]+"** · "+" / ".join(j["lines"])+"  \n"+j["effect"]]
    if m["issues"]:
        out+=["## Что вернуть автору",*m["issues"]]
    return "\n\n".join(out)+"\n"


def cut(draft, notes, map_id, protected):
    require(notes.get("map")==map_id, "Сокращения относятся к другой карте")
    by_id = {s["id"]:s for s in draft["scenes"]}
    require(notes.get("checked")==list(by_id),"Ассистент пропустил реплики или изменил их порядок")
    check_fields(notes,"kept","Ассистент")
    require(all(nonempty(v) for v in array(notes,"issues",True)), "Уточните замечание ассистента")
    edits={}
    for e in array(notes,"edits",True):
        check_fields(e, "id before why", "Правка")
        code=e["id"]
        require(code in by_id and code not in edits and by_id[code]["text"]==e["before"],
                "Не совпал исходный текст или повторилась правка "+code)
        require(isinstance(e.get("after"),str) and e["after"].strip()!=e["before"].strip() and
                len(e["after"].strip())<len(e["before"].strip()),"Требуется сокращение "+code)
        require(e["before"] not in protected,"Нельзя сокращать зафиксированный автором текст "+code)
        edits[code]=e["after"].strip()
    scenes=[dict(s,text=edits.get(code,s["text"])) for code,s in by_id.items() if edits.get(code,None)!=""]
    require(scenes,"Ассистент удалил весь текст")
    result=dict(draft, scenes=scenes)
    if draft.get("blind_after") not in [s["id"] for s in scenes[:-1]]:
        result.pop("blind_after",None)
    return result


def track_signature(audio):
    filehash=hashlib.sha256()
    with Path(audio).open("rb") as f:
        for chunk in iter(lambda:f.read(1048576),b""):
            filehash.update(chunk)
    return filehash.hexdigest()


def listen(m,review,source):
    require(review.get("take")==source["take"],"Другой монтаж или другая версия карты")
    require(verdict(review),"Монтаж требует доработки")
    heard=array(review,"beats")
    require([s["id"] for s in heard]==[s["id"] for s in m["beats"]],"Проверьте все сцены в порядке звучания")
    prev=-1
    for b in heard:
        check_fields(b,"heard","Прослушивание")
        t=b.get("at")
        require(type(t) in (float,int) and prev<t<source["duration_s"] and t>=0,"Проверьте время сцены "+b["id"])
        prev=t
    marks=array(review,"loops")
    require(len(marks)==len(m["loops"]) and all(nonempty(q) for q in marks),"На слух проверьте каждое обещание")


def interactive(m, pack):
    page=(Path(__file__).resolve().parents[1]/"assets"/"map.html").read_text(encoding="utf-8")
    # Keep the page local. No sources, external links or editorial instructions in the scene text.
    script=pack["draft"]
    payload={"m":m,"d":{"title":script["title"],"scenes":[
        {"id":s["id"],"text":s["text"]} for s in script["scenes"]]},
        "l":{"logic":{"question":pack["brief"].get("layers",{}).get("logic",{}).get("question","")}}}
    return page.replace("@@PAYLOAD@@",json.dumps(payload,ensure_ascii=False).replace("<","\\u003c"))
