"""Чтение готового текста. Заключение и варианты существуют отдельно от речи."""
import json

from continuity import array, check_fields, digest, require

CRITERIA = (
    "Привязанность к героям", "Ожидание и его изменение",
    "Самостоятельная догадка", "Повтор с новым смыслом",
    "Трансформация исходного вопроса", "Хук", "Связность и внимание в середине",
    "Подготовка финала",
)


def template():
    return dict(overall="", middle="", ending_test="", keep="", decision="", verdict="",
                criteria=[dict(name=name, score=None, quote="", evidence="") for name in CRITERIA],
                proposals=[])


def check(report, pack, rev, key, last):
    check_fields(report, "revision map line_edit first_reaction", "Независимое чтение")
    require((report["revision"], report["map"], report["line_edit"]) == (rev, key, digest(last)),
            "Чтение относится к другой версии, карте или вычитке")
    check_fields(report.get("listener"), "retelling payoff meaning", "Первое чтение")
    critic = report.get("critic")
    check_fields(critic, "overall middle ending_test keep decision verdict", "Заключение")
    rows = pack["draft"]["scenes"]
    criteria = array(critic, "criteria")
    require(len(criteria) == len(CRITERIA), "Проверьте все восемь критериев")
    for name, item in zip(CRITERIA, criteria):
        check_fields(item, "name quote evidence", "Оценка")
        score = item.get("score")
        require(item["name"] == name and type(score) is int and 1 <= score <= 10,
                "Проверьте критерий и оценку «" + name + "»")
        require(any(item["quote"] in r["text"] for r in rows),
                "Нет точной цитаты для «" + name + "»")
    proposals = array(critic, "proposals", empty=True)
    essential = False
    for e in proposals:
        check_fields(e, "before reason cost priority", "Предложение")
        i = e.get("position")
        require(type(i) is int and 1 <= i <= len(rows) and rows[i-1]["text"] == e["before"],
                "Проверьте номер и полный текст исходной реплики")
        after = e.get("after")
        require(isinstance(after, str) and after == after.strip() and after != e["before"].strip(),
                "Укажите другой текст или пустую строку для удаления")
        require(e["priority"] in ("essential", "optional"), "Неясна важность правки")
        essential |= e["priority"] == "essential"
    require(critic["verdict"] == ("revise" if essential else "pass"),
            "Сверьте вердикт и существенные замечания")
    return not essential


def proposals(report, pack):
    brief = pack["brief"]
    locked = brief.get("opening", []) + brief.get("locked", [])
    for e in report["critic"]["proposals"]:
        row = pack["draft"]["scenes"][e["position"] - 1]
        yield dict(e, line_id=row["id"], protected=row["text"] in locked)


def render(report, pack):
    c, listener = report["critic"], report["listener"]
    lines = ["# Чтение готового текста", "Редакция " + report["revision"],
             "Один независимый ИИ-редактор. Оценён текст. Предложения не применены.",
             "## Решение", c["decision"], c["overall"], "## Что предлагается изменить"]
    for e in proposals(report, pack):
        label = "Нужна доработка" if e["priority"] == "essential" else "Вариант"
        if e["protected"]:
            label += " · авторская формулировка, менять только по решению автора"
        lines += [f"### {e['line_id']} · {label}", "**Сейчас**  \n" + e["before"],
                  "**Предложение**  \n" + (e["after"] or "Убрать реплику целиком."),
                  "**Зачем**  \n" + e["reason"], "**Что можно потерять**  \n" + e["cost"]]
    if not c["proposals"]:
        lines.append("Правок нет.")
    lines += ["## Что сохранить", c["keep"], "## Реакция до открытия продолжения",
              report["first_reaction"], "## После первого чтения",
              listener["retelling"], listener["payoff"], listener["meaning"],
              "## Повторное чтение", c["middle"], c["ending_test"]]
    for item in c["criteria"]:
        lines += [f"### {item['name']} · {item['score']}/10", "> " + item["quote"], item["evidence"]]
    return "\n\n".join(lines) + "\n"


def final(pack, folder, rev, m, last):
    if not pack["brief"].get("attention_pass", {}).get("fresh_review_required"):
        return None
    key = digest(m)
    path = folder / "maps" / key / "final-reader.json"
    require(last and path.is_file(), "После вычитки передайте текст новому читателю через tools/final_reader.py")
    report = json.loads(path.read_text(encoding="utf8"))
    require(check(report, pack, rev, key, last),
            "Независимый читатель запросил доработку. Покажите автору " + str(path.with_suffix(".md")))
    return report

