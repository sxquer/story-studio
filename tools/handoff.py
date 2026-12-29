#!/usr/bin/env python3
"""Связать принятые реплики с картой сцен. Время добавляется только по звуку."""
import argparse
import contextlib
import io
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/audio-story-ru/scripts"))
import story


def export(root):
    pack = story.load_pack(root)
    revision = story.revision(pack)
    ready = root / "ready" / revision
    for name in ("voice.txt", "director.json", "structure.json", "cuts.json", "ending.json"):
        story.need((ready / name).is_file(), "Нужна уже принятая редакция с картой и разбором финала")
    with contextlib.redirect_stdout(io.StringIO()):
        story.release(root, pack)
    director = story.read(ready / "director.json")
    structure = story.read(ready / "structure.json")
    beats = structure["beats"]
    scenes = [dict(scene_id=b["id"], line_ids=b["rows"], threads=b["lines"],
                   turn=b["turn"], emotion=b["emotion"], transition=b["next"]) for b in beats]
    scene_by_row = {row: b["id"] for b in beats for row in b["rows"]}
    lines = [dict(scene_id=scene_by_row[r["id"]], line_id=r["id"], kind=r["kind"],
                  text=r["text"], facts=r["facts"], direction=r["direction"],
                  start_s=None, end_s=None) for r in director["scenes"]]
    story.need([row for b in beats for row in b["rows"]] == [r["line_id"] for r in lines],
               "Карта и порядок реплик расходятся")
    return dict(format_version=1, revision=revision, structure=director["structure"],
                ending=director["ending"], title=pack["draft"]["title"],
                layers=director["layers"], timing="unmeasured", scenes=scenes,
                lines=lines, loops=structure["loops"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        result = export(args.project.resolve())
        story.save(args.output, story.dump(result))
        print(args.output, result["revision"], len(result["scenes"]), len(result["lines"]))
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
