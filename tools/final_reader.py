#!/usr/bin/env python3
"""Поэтапная передача чистой речи новому читателю. Сценарий не меняется."""
import argparse
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import line_editor
from attention import ROOT, digest, require, story
from story import fresh_reading as fresh

INSTRUCTIONS = ROOT / "skills/final-reader"


def run(task, project, workspace):
    project, workspace = project.resolve(), workspace.resolve()
    require(project != workspace and project not in workspace.parents,
            "Используйте нейтральную папку вне каталога выпуска")
    pack, dest, rev = line_editor.context(project)
    _, folder = story.packet(project, pack)
    last = story.line_edit.final(pack, folder, rev, story.read(folder / "structure.json"))
    require(last, "Сначала завершите вычитку")
    # Служебная привязка и полученные ответы остаются у координатора.
    log = dest / "reader-runs" / digest(str(workspace))
    stamp = dict(revision=rev, map=dest.name, line_edit=digest(last))
    parts = story.reading(pack)

    def handout(name):
        story.save(workspace / name, (INSTRUCTIONS / name).read_text(encoding="utf8"))

    if task == "prepare":
        require(not workspace.exists() and not log.exists(), "Нужна новая папка для нового читателя")
        workspace.mkdir(parents=True, mode=0o700)
        story.save(log / "stamp.json", story.dump(stamp))
        story.save(workspace / "first.txt", parts["first.txt"])
        handout("READ.md")
        return workspace / "READ.md"

    require((log / "stamp.json").is_file() and story.read(log / "stamp.json") == stamp,
            "Сменились папка, текст, карта или финальная вычитка. Нужен новый читатель")
    require((workspace / "first.txt").read_text(encoding="utf8") == parts["first.txt"],
            "Вступление изменилось")
    reaction = (workspace / "first-reaction.txt").read_text(encoding="utf8").strip()
    require(reaction, "Сначала зафиксируйте первую реакцию")
    if task == "next":
        require(not any((workspace / n).exists() for n in ("listener.json", "critic.json")),
                "Продолжение открывается до пересказа и оценки")
        story.save(log / "first-reaction.txt", reaction)
        story.save(workspace / "rest.txt", parts["rest.txt"])
        handout("CONTINUE.md")
        return workspace / "CONTINUE.md"

    require((log / "first-reaction.txt").read_text(encoding="utf8") == reaction,
            "Первая реакция изменилась после открытия продолжения")
    require((workspace / "rest.txt").read_text(encoding="utf8") == parts["rest.txt"],
            "Продолжение изменилось")
    listener = story.read(workspace / "listener.json")
    story.fields(listener, "retelling payoff meaning", "Первое чтение")
    lines = [dict(position=i, text=r["text"]) for i, r in enumerate(pack["draft"]["scenes"], 1)]
    if task == "criteria":
        require(not (workspace / "critic.json").exists(), "Сначала зафиксируйте чтение до критериев")
        story.save(log / "listener.json", story.dump(listener))
        story.save(workspace / "lines.json", story.dump(lines))
        story.save(workspace / "template.json", story.dump(fresh.template()))
        handout("CRITERIA.md")
        return workspace / "CRITERIA.md"

    require(task == "report" and story.read(log / "listener.json") == listener,
            "После выдачи критериев нельзя менять первое чтение")
    require((workspace / "lines.json").read_text(encoding="utf8") == story.dump(lines),
            "Проверьте список реплик")
    data = dict(stamp, first_reaction=reaction, listener=listener, critic=story.read(workspace / "critic.json"))
    fresh.check(data, pack, rev, dest.name, last)
    story.save(dest / "final-reader.json", story.dump(data))
    story.save(dest / "final-reader.md", fresh.render(data, pack))
    return dest / "final-reader.md"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("task", choices=("prepare", "next", "criteria", "report"))
    cli.add_argument("project", type=Path)
    cli.add_argument("workspace", type=Path)
    args = cli.parse_args()
    try:
        path = run(args.task, args.project, args.workspace)
        if args.task == "report":
            print(path.read_text(encoding="utf8"))
            print("Покажите автору предложения и риски. Речь не изменена.")
        print(path)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()

