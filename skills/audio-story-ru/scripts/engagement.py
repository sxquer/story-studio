"""Измерение первой фразы и проверка рецензий после прохода на удержание."""
import json
import re

from continuity import check_fields, digest, require, verdict

# Не считаем тире, кавычки и многоточие. Дефисное слово остаётся одним.
TOKEN = re.compile(r"[^\W_]+(?:[-‐‑’'][^\W_]+)*", re.UNICODE)
SENTENCE = re.compile(r"""[.!?…]+[»”"')\]]*(?=\s|$)""")


def first_phrase(text):
    clean = text.lstrip("\ufeff \n\r\t")
    block = re.split(r"\n\s*\n", clean, maxsplit=1)[0].strip()
    for stop in SENTENCE.finditer(block):
        before = block[:stop.end()]
        if before.endswith(".") and stop.end() < len(block):
            if re.search(r"(?:\b[A-ZА-ЯЁ]|\bг|\bим|\bул|\bт|\bт\.\s*е|\bт\.\s*д)\.$", before):
                continue
        if TOKEN.search(before):
            block = before
            break
    count = len(TOKEN.findall(block))
    require(count > 0, "Нет произносимой фразы")
    return dict(phrase=block, words=count, target=[10, 14],
                length="short" if count < 10 else "long" if count > 14 else "within")


def measure(pack):
    first = pack["draft"]["scenes"][0]
    result = first_phrase(first["text"])
    protected = pack["brief"].get("opening", []) + pack["brief"].get("locked", [])
    result.update(line_id=first["id"], locked=first["text"] in protected)
    return result


def check_hook(report, pack, rev):
    require(report.get("revision") == rev and report.get("measurement") == measure(pack),
            "Заключение о первой фразе относится к другой версии")
    check_fields(report, "expectation specificity stakes curiosity speakability honesty payoff decision", "Хук")
    require(report.get("strength") in ("strong", "revise"), "Нужна содержательная оценка хука")
    rows = pack["draft"]["scenes"]
    tail = rows[0]["text"].split(report["measurement"]["phrase"], 1)[1]
    require(any(report["payoff"] in text for text in [tail] + [r["text"] for r in rows[1:]]),
            "Не найдено дословное подтверждение обещания вступления")
    alt = report.get("alternative", "").strip()
    if alt:
        measure_alt = first_phrase(alt)
        require(measure_alt["phrase"] == alt and measure_alt["length"] == "within"
                and alt != report["measurement"]["phrase"], "Нужна отдельная альтернатива в 10–14 слов")
    if report["measurement"]["length"] != "within" or report["strength"] == "revise":
        require(alt, "Дайте вариант из 10–14 слов для сравнения, даже если начало защищено")
    return report["strength"] == "strong"


def baseline(pack, rev):
    """Сверяем даже незаявленные изменения, не храним копию исходной речи."""
    return dict(revision=rev, rows=[
        dict(id=row["id"], text=digest(row["text"]), direction=digest(row["direction"]),
             links=digest([row["kind"], row["facts"]])) for row in pack["draft"]["scenes"]])


def check_changes(pack, root):
    audit = pack["brief"]["attention_pass"]
    base = json.loads((root / "attention-base.json").read_text(encoding="utf8"))
    if audit.get("line_reviews"):
        from line_edit import original_rows
        require(audit.get("line_edit_required"), "Финальная вычитка не завершена")
        pack = dict(pack, draft=dict(pack["draft"], scenes=original_rows(pack, audit["line_reviews"])))
    current = baseline(pack, audit["base_revision"])
    require(base["revision"] == current["revision"], "Изменилась исходная версия")
    require([r["id"] for r in current["rows"]] == [r["id"] for r in base["rows"]],
            "Изменился порядок или состав реплик. Верните редакцию автору и драматургу")
    edits = {e["line_id"]: e for e in audit["edits"]}
    links = audit.get("fact_links", {})
    changed, relinked = set(), set()
    for original, row in zip(base["rows"], current["rows"]):
        key = row["id"]
        if row["text"] != original["text"] or row["direction"] != original["direction"]:
            changed.add(key)
            edit = edits.get(key)
            require(edit and digest(edit["before"]) == original["text"]
                    and digest(edit["after"]) == row["text"] and digest(edit["direction"]) == row["direction"],
                    "Уточните запись о правке " + key)
        if row["links"] != original["links"]:
            relinked.add(key)
    require(changed == set(edits) and len(edits) == len(audit["edits"]), "Сверьте состав правок")
    require(relinked == set(links), "Сверьте fact_links для " + ", ".join(sorted(relinked ^ set(links))))
    for row in pack["draft"]["scenes"]:
        if row["id"] in links:
            require(row["facts"] == links[row["id"]], "Сверьте fact_links для " + row["id"])


def queue(audit, rev):
    changed = [edit["line_id"] for edit in audit["edits"]]
    changed.extend(audit.get("fact_links", {}))
    changed.extend(e["line_id"] for r in audit.get("line_reviews", []) for e in r["edits"])
    stages = [["continuity"], ["ending", "trimmer", "layers", "hook"], ["blind", "checker"]]
    if audit.get("line_edit_required"):
        stages.append(["line_editor"])
    if audit.get("fresh_review_required"):
        stages.append(["final_reader"])
    return dict(revision=rev, changed=list(dict.fromkeys(changed)),
                stages=stages + [["release", "story_lab"]])


def validate(pack, folder, rev, structure):
    """Только новые выпуски студии и редакции после attention apply."""
    audit = pack["brief"].get("attention_pass")
    require(not pack["brief"].get("attention_required") or audit, "Сначала завершите проход редактора удержания")
    if audit is None:
        return None
    require(isinstance(audit, dict) and audit.get("base_revision") and audit.get("base_map"),
            "Нет исходной редакции или карты")
    check_changes(pack, folder.parent.parent)
    expected = queue(audit, rev)["changed"]
    def load(path):
        require(path.is_file(), "Нет независимой проверки " + str(path))
        return json.loads(path.read_text(encoding="utf8"))
    hook = load(folder / "hook.json")
    require(check_hook(hook, pack, rev), "Редактор хука запросил доработку")
    key = digest(structure)
    layers = load(folder / "maps" / key / "layers.json")
    require(layers.get("revision") == rev and layers.get("map") == key,
            "Проверка слоёв относится к другой версии или карте")
    require(verdict(layers), "Верните текст на проверку взаимосвязи слоёв")
    check_fields(layers, "emotion logic delivery connections", "Проверка всех слоёв")
    checked = layers.get("checked")
    require(isinstance(checked, dict) and set(checked) == set(expected)
            and all(isinstance(s, str) and s.strip() for s in checked.values()),
            "Проверьте влияние каждой изменённой реплики")
    return {"hook": hook, "layers": layers, "audit": audit}


def report(extra):
    hook, audit, layers = extra["hook"], extra["audit"], extra["layers"]
    metric = hook["measurement"]
    out = ["# Удержание внимания и первая фраза",
           f'Редакция {audit["base_revision"]} → {hook["revision"]}. '
           'Оценка по тексту и ремаркам. Фактическое удержание слушателей не измерялось.',
           "## Первая фраза", "> " + metric["phrase"],
           f'**Количество слов — {metric["words"]}** · ориентир 10–14', hook["decision"],
           "**Что хочется узнать**", hook["curiosity"],
           "**Где рассказ отвечает на ожидание**", "> " + hook["payoff"]]
    if hook.get("alternative"):
        count = first_phrase(hook["alternative"])["words"]
        out += [f"**Вариант для сравнения · количество слов — {count}**", "> " + hook["alternative"]]
    if audit["edits"]:
        out.append("## Редакторские решения")
    for item in audit["edits"]:
        key = item["line_id"]
        out += [f'### {key} · проверка в {item["payoff"]}', item["risk"]]
        if item["before"] != item["after"]:
            out += ["**Было** " + item["before"], "**Стало** " + item["after"]]
        else:
            out.append("**Слова сохранены** " + item["after"])
        out += ["**Подача** " + item["direction"], "**Повторное чтение** " + layers["checked"][key],
                "**Вопрос слушателю** " + item["test"]]
    if audit.get("fact_links"):
        out.append("## Уточнённые основания реплик")
        for key, refs in audit["fact_links"].items():
            out.append(f'**{key} · {", ".join(refs)}** ' + layers["checked"][key])
    out.append("## Что оставили и почему")
    out.extend(f'**{k["line_id"]}** {k["reason"]}' for k in audit["kept"])
    out.append("## Проверка связи слоёв")
    for key, title in [("emotion","Эмоция"), ("logic","Факты и логика"),
                       ("delivery","Интонация"), ("connections","Связи между сценами")]:
        out.extend(["### " + title, layers[key]])
    return "\n\n".join(out) + "\n"
