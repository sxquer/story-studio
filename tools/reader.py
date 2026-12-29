#!/usr/bin/env python3
"""Страница для чтения и печати с переключаемыми режиссёрскими ремарками."""
import argparse
from html import escape
from pathlib import Path

from handoff import export, story


STYLE = """
:root{color-scheme:light;--paper:#fcfaf4;--ink:#202c2a;--accent:#895034;--border:#d9d6ce}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font-family:Georgia,'Times New Roman',serif}
main{max-width:43em;width:calc(100% - 40px);margin:clamp(25px,6vw,78px) auto 13vh}
header{border-top:2px solid var(--ink);padding:1rem 0 1.65rem;margin-bottom:2.15rem;border-bottom:1px solid var(--border)}
header div,aside,summary{font:500 13px/1.45 system-ui,sans-serif}
header div{display:flex;flex-wrap:wrap;gap:.45rem 2rem;justify-content:space-between;color:var(--accent);letter-spacing:.09em;text-transform:uppercase}
h1{font-weight:normal;font-size:clamp(38px,7vw,64px);letter-spacing:-.038em;margin:1.2rem 0 0;line-height:1.06}
p{font-size:clamp(19px,3.6vw,23px);line-height:1.52;margin:.8em 0 0;orphans:2;widows:2}
.line{border-left:2px solid #bf9c84;padding-left:1rem;margin-top:.4em}
p:not(.line)+.line{margin-top:1.25em}
.line+p:not(.line){margin-top:1.25em}
hr{width:2.8em;border:0;border-bottom:1px solid #a37b61;margin:2.25em auto}
p:last-of-type{margin-top:1.7em;font-style:italic}
details{margin-top:1.1rem;color:var(--accent)}
summary{cursor:pointer}
aside{display:none;color:var(--accent);margin:.35em 0 .9em;max-width:40em}
body:has(details[open]) aside{display:block}
@media print{body{background:white;color:black}main{width:100%;margin:0 auto;max-width:none}h1{font-size:30pt}header{padding:6pt 0 12pt;margin-bottom:16pt}p{font-size:13pt;line-height:1.36;break-inside:avoid}hr{margin:16pt auto;break-after:avoid}details{display:none}aside{break-before:avoid}.line{break-before:avoid}p:last-of-type{break-before:avoid}}
"""


EDIT_STYLE = STYLE.replace("body:has(details[open]) aside{display:block}", """
body:has(header details:first-of-type[open]) aside{display:block}
.change{display:none;font:16px/1.48 system-ui,sans-serif;margin:.7rem 0 1.4rem;padding:.8rem 1rem;background:#f4eadb;border-left:3px solid #995630}
.change b,nav,nav a{color:var(--accent)}
.change div{margin-top:.65rem}
nav{font:15px/2.2 system-ui,sans-serif;margin-top:.5rem}
p[id]{scroll-margin-top:18vh}
@media screen{body:has(header details.proof[open]) .change{display:block}}
""")


def render(data, label, breaks, reviews=()):
    title = escape(data["title"])
    label = escape(label or data["revision"])
    rows = data["lines"]
    edits = {}
    for review in reviews:
        for edit in review["edits"]:
            edits.setdefault(edit["line_id"], []).append(edit)
    proof = ""
    if edits:
        links = " · ".join(f'<a href="#edit-{escape(k)}">{escape(k)}</a>' for k in edits)
        proof = (f'<details class="proof"><summary>Правки редактора · {len(edits)}</summary>'
                 f'<nav>К репликам · {links}</nav></details>')
    unknown = set(breaks) - {r["line_id"] for r in rows[1:]}
    if unknown:
        raise ValueError("Проверьте места разделителей " + ", ".join(sorted(unknown)))
    page = [
        '<!doctype html><html lang="ru"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{title} · {label}</title><style>{EDIT_STYLE if edits else STYLE}</style><main><header>'
        f'<div><span>Аудиоистория</span><span>{label}</span></div><h1>{title}</h1>'
        '<details><summary>Ремарки для чтения</summary></details>' + proof + '</header>'
    ]
    for row in rows:
        if row["line_id"] in breaks:
            page.append("<hr>")
        css = ' class="line"' if row["text"].startswith("— ") else ""
        key = row["line_id"]
        anchor = f' id="edit-{escape(key)}"' if key in edits else ""
        page.append(f'<p{css}{anchor}>{escape(row["text"])}</p><aside>{escape(row["direction"])}</aside>')
        for edit in edits.get(key, []):
            page.append(f'<section class="change"><b>{escape(key)} · Было</b> {escape(edit["before"])}'
                        f'<div>{escape(edit["reason"])}</div></section>')
    page.append("</main></html>")
    return "\n".join(page)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--label", help="Подпись редакции")
    parser.add_argument("--edits", action="store_true", help="Показать вычёркивания и решения редактора речи")
    parser.add_argument("--breaks", nargs="*", default=[], help="Перед какими репликами поставить разделитель")
    args = parser.parse_args()
    try:
        data = export(args.project.resolve())
        history = ()
        if args.edits:
            brief = story.read(args.project / "brief.json")
            history = brief.get("attention_pass", {}).get("line_reviews", [])
        story.save(args.output, render(data, args.label, args.breaks, history))
        print(args.output)
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
