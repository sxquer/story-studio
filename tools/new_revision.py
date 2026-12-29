#!/usr/bin/env python3
"""Скопировать рабочие входы редакции без приёмки, аудио и производных файлов."""
import argparse
import json
from pathlib import Path

INPUTS = ("brief", "research", "pitch-a", "pitch-b", "choice", "draft")


def branch(source, destination):
    files = [source / (base + ".json") for base in INPUTS]
    data = {path.name: path.read_bytes() for path in files}
    for raw in data.values():
        json.loads(raw)
    brief = json.loads(data["brief.json"])
    if "attention_pass" in brief:
        del brief["attention_pass"]
        brief["attention_required"] = True
        data["brief.json"] = (json.dumps(brief, ensure_ascii=False, indent=2) + "\n").encode("utf8")
    # Создавать новую папку только после проверки всех входов.
    destination.mkdir(parents=True, exist_ok=False)
    for name, raw in data.items():
        (destination / name).write_bytes(raw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        branch(args.source, args.destination)
    except FileExistsError:
        parser.error("Папка назначения уже есть. Выберите новое имя.")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(args.destination)
