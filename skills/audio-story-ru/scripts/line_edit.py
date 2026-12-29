"""Последняя вычитка. Выбор слов за редактором, сверка и копия за программой."""
import copy
import json
import re
from continuity import array, check_fields, digest, require
from engagement import TOKEN

# При риске изменить отрицание, модальность или цитату нужен автор.
CAUTION = set("не ни нет едва почти около примерно если возможно мог могла могли могло "
              "может якобы вероятно предположительно показалось будто бы".split())
QUOTES = re.compile(r'«[^»]*»|“[^”]*”|„[^“]*“|"[^"]*"')
PART = re.compile(TOKEN.pattern + r"|[^\s]", re.UNICODE)


def removed(before, after):
    """Вычёркивание целых слов. Запятые у вводного оборота можно снять."""
    old, new = PART.findall(before), PART.findall(after)
    require(TOKEN.search(after) and after == after.strip(), "Сохраните непустую реплику")
    require(QUOTES.findall(before) == QUOTES.findall(after), "Менять цитату может только автор")
    words, j = [], 0
    for part in old:
        if j < len(new) and (new[j] == part or
                             (j == 0 and words and new[j] == part.capitalize())):
            j += 1
        elif TOKEN.fullmatch(part):
            require(part.casefold() not in CAUTION, f"Проверьте с автором оговорку или отрицание «{part}»")
            words.append(part)
        else:
            require(part == ",", "Сохраните пунктуацию и границы фраз")
    require(j == len(new) and words, "Допустимо только удаление слов без перестановки или подмены")
    return words


def template(rev, key):
    return dict(revision=rev, map=key, checked=[], edits=[], kept=[], issues=[])


def check(report, pack, rev, key):
    require(report.get("revision") == rev and report.get("map") == key,
            "Вычитка относится к другой редакции или карте")
    rows = {x["id"]: x for x in pack["draft"]["scenes"]}
    require(report.get("checked") == list(rows), "Прочитайте все реплики в порядке звучания")
    require(not array(report, "issues", empty=True), "Сначала разберите замечания редактора речи")
    brief = pack["brief"]
    protected = brief.get("opening", []) + brief.get("locked", [])
    changed = {}
    for e in array(report, "edits", empty=True):
        check_fields(e, "line_id before after reason context", "Сокращение")
        k = e["line_id"]
        require(k in rows and k not in changed and rows[k]["text"] == e["before"],
                "Нет дословного совпадения или повтор правки " + k)
        require(e["before"] not in protected, "Защищённая реплика " + k)
        removed(e["before"], e["after"])
        changed[k] = e["after"]
    for item in array(report, "kept"):
        check_fields(item, "line_id fragment reason", "Решение оставить")
        k, fragment = item["line_id"], item["fragment"]
        require(k in rows and fragment in rows[k]["text"] and fragment in changed.get(k, rows[k]["text"]),
                "Не найден сохранённый фрагмент " + k)
    return changed


def original_rows(pack, history):
    """Для сверки с проходом удержания восстановить текст до вычитки."""
    rows = copy.deepcopy(pack["draft"]["scenes"])
    by_id = {row["id"]: row for row in rows}
    for report in reversed(history):
        check_fields(report, "revision map", "Журнал вычитки")
        for e in array(report, "edits"):
            check_fields(e, "line_id before after", "Вычёркивание")
            row = by_id.get(e["line_id"])
            require(row and row["text"] == e["after"], "Изменена вычитанная реплика " + e["line_id"])
            row["text"] = e["before"]
        # Коллеги могли вручную исправить одновременно текст и поле after.
        prior = dict(pack, draft=dict(pack["draft"], scenes=rows))
        check(report, prior, report["revision"], report["map"])
    return rows


def final(pack, folder, rev, m):
    audit = pack["brief"].get("attention_pass", {})
    if not audit.get("line_edit_required"):
        return None
    key = digest(m)
    path = folder / "maps" / key / "line-edit.json"
    require(path.is_file(), "Нужна финальная вычитка редактора речи " + str(path))
    report = json.loads(path.read_text(encoding="utf8"))
    require(not check(report, pack, rev, key), "Остались предложения. Подготовьте новую редакцию")
    return report


def render(report, history=()):
    out = ["# Финальная вычитка", f'Проверено реплик · {len(report["checked"])}']
    for review in [*history, report]:
        out += ["## Редакция " + review["revision"]]
        if review["edits"]:
            for e in review["edits"]:
                words = " ".join(removed(e["before"], e["after"]))
                out += [f'### {e["line_id"]} · убрать «{words}»', "**Было** " + e["before"],
                        "**Стало** " + e["after"], e["reason"], e["context"]]
        else:
            out += ["Дополнительных сокращений нет."]
        out += ["### Что оставили и почему"]
        for item in review["kept"]:
            out.append(f'**{item["line_id"]} · «{item["fragment"]}»** {item["reason"]}')
    return "\n\n".join(out) + "\n"
