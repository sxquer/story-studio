#!/usr/bin/env python3
"""Финальная вычитка после согласования всех слоёв. Работает локально."""
import argparse
import copy
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
import attention
from attention import engagement, story, digest, require

line_edit = story.line_edit


def context(folder):
    pack, meta = attention.base(folder)
    rev, review = story.packet(folder, pack)
    m = story.read(review / "structure.json")
    require(engagement.validate(pack, review, rev, m),
            "Сначала выполните проход удержания и проверку хука")
    return pack, review / "maps" / meta["base_map"], rev


def plan(folder):
    _, dest, rev = context(folder)
    return line_edit.template(rev, dest.name)


def finish(folder, report, dest=None):
    pack, review, rev = context(folder)
    changes = line_edit.check(report, pack, rev, review.name)
    if not changes:
        require(dest is None, "Вычёркиваний нет. Используйте accept без новой папки")
        require(pack["brief"]["attention_pass"].get("line_edit_required"),
                "В этой архивной версии вычитка необязательна. Сохраните отзыв отдельно")
        story.save(review / "line-edit.json", story.dump(report))
        return review / "line-edit.json"
    require(dest is not None, "Есть предложения. Нужна отдельная редакция через apply")
    require(not dest.exists() and folder.resolve() not in dest.resolve().parents,
            "Укажите новую отдельную папку")
    data = copy.deepcopy(pack)
    audit = data["brief"]["attention_pass"]
    audit["line_edit_required"] = True
    audit["fresh_review_required"] = True
    audit.setdefault("line_reviews", []).append(report)
    for row in data["draft"]["scenes"]:
        if row["id"] in changes:
            row["text"] = changes[row["id"]]
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        new = Path(tmp) / "edited"
        for name, doc in data.items():
            story.save(new / (name + ".json"), story.dump(doc))
        story.save(new / "attention-base.json", story.dump(story.read(folder / "attention-base.json")))
        story.load_pack(new)
        engagement.check_changes(data, new)
        story.save(new / "changes.md", line_edit.render(report))
        require(not dest.exists(), "Папка назначения занята")
        new.rename(dest)
    story.freeze(dest, data)
    return story.packet(dest, data)[1] / "queue.json"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    tasks = cli.add_subparsers(dest="task", required=True)
    for name in ("plan", "apply", "accept"):
        cmd = tasks.add_parser(name)
        cmd.add_argument("project", type=Path)
        if name == "plan":
            cmd.add_argument("-o", "--output", type=Path)
        else:
            cmd.add_argument("report", type=Path)
        if name == "apply":
            cmd.add_argument("destination", type=Path)
    args = cli.parse_args()
    try:
        if args.task == "plan":
            data = story.dump(plan(args.project))
            if args.output:
                story.save(args.output, data)
            else:
                print(data, end="")
        else:
            print(finish(args.project, story.read(args.report), getattr(args, "destination", None)))
    except (KeyError, ValueError, TypeError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
