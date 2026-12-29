"""Связь рецензии на развязку с конкретной картой, текстом и монтажом."""
from continuity import array, check_fields, digest, nonempty, require, verdict

def template(m, pack):
    last=pack["draft"]["scenes"][-1]
    return dict(revision=m["revision"], map=digest(m), verdict="revise",
        thought="", discovery="", bridge="", setup="", return_at="", change="",
        loops=[dict(question=q["question"],status=q["status"],end=q["end"],
                    row="",effect="",why_open="") for q in m["loops"]],
        lines=[dict(id=last["id"],text=last["text"],job="")],
        cut_test="", stop="", issues=["Нужна независимая работа редактора финала."])

def check(review, m, pack):
    require(review.get("revision")==m["revision"] and review.get("map")==digest(m),
            "Финал проверен по другой карте или версии")
    ok=verdict(review)
    if not ok:
        return False
    check_fields(review,"thought discovery bridge setup return_at change cut_test stop","Развязка")
    rows=pack["draft"]["scenes"]
    pos={r["id"]:i for i,r in enumerate(rows)}
    beats={b["id"]:b["rows"] for b in m["beats"]}
    a,b=review["setup"],review["return_at"]
    require(a in pos and b in pos and (pos[a]<pos[b] or len(rows)==1 and a==b),
            "Укажите подготовку и последующую развязку в порядке рассказа")
    loops=array(review,"loops")
    require(len(loops)==len(m["loops"]),"Редактор финала должен разобрать все вопросы карты")
    for q,item in zip(m["loops"],loops):
        check_fields(item,"question status end row effect","Вопрос финала")
        require(all(item[key]==q[key] for key in ("question","status","end")),
                "Решение о петле расходится с картой. Верните её драматургу")
        require(item["row"] in beats[q["end"]],"Ответ должен звучать в указанной на карте сцене")
        require(q["status"] in ("closed","open"),"Обещание потеряно")
        if q["status"]=="open":
            require(nonempty(item.get("why_open")),"Объясните, почему вопрос остаётся открытым")
    lines=array(review,"lines")
    require(len(lines)<=len(rows),"Слишком много реплик в заключении")
    for line,row in zip(lines,rows[-len(lines):]):
        check_fields(line,"id text job","Последние реплики")
        require(line["id"]==row["id"] and line["text"]==row["text"],
                "Дайте непрерывный финал до последней реплики включительно, дословно")
    return True

def report(review):
    result=["## Финал",review["thought"],review["discovery"],review["bridge"],
        f'**{review["setup"]} → {review["return_at"]}**  '+review["change"],"### Что получил слушатель"]
    for q in review["loops"]:
        result.append(f'**{q["question"]}** · {q["row"]}  \n'+q["effect"]+
                      (' '+q["why_open"] if q["status"]=="open" else ''))
    result.append("### Работа последних реплик")
    result.extend(f'**{v["id"]}** {v["text"]}  \n*{v["job"]}*' for v in review["lines"])
    result+=["### Где остановиться",review["cut_test"],review["stop"]]
    return "\n\n".join(result)+"\n"

def listen(review,take):
    require(review.get("take")==take["take"],"Нужна проверка финала именно этого монтажа")
    require(verdict(review),"Финал на слух требует доработки")
    check_fields(review,"heard inference stop","Как слышна развязка")
