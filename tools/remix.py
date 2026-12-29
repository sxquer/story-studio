#!/usr/bin/env python3
"""Повторить локальный монтаж «Знакомого голоса» и сравнить звук с архивом."""
import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "episodes" / "znakomy-golos"
# У старых программ свои рабочие пути. Воссоздаём их во временной папке.
RECIPES = {
    "v01": ([["finish.py"]], "outputs/two-voices.wav"),
    "v02": ([["mix.py", "render"]], "outputs/znakomy-golos-v2.wav"),
    "v03": ([["audio.py", "work/v3/rough"], ["finish.py"]], "work/v3/slow.wav"),
    "v04": ([["remaster.py"]], "work/v4/revised.wav"),
    "v05": ([["master.py"]], "work/v5/master.wav"),
}


def fingerprint(path):
    with wave.open(str(path), "rb") as audio:
        samples = audio.readframes(audio.getnframes())
        return audio.getparams()[:4], hashlib.sha256(samples).hexdigest()


def render(version, folder):
    source = ARCHIVE / version
    jobs, result = RECIPES[version]
    raw_dir = folder / "work"
    if version != "v01":
        raw_dir = raw_dir / ("v" + version[-1])
    raw_dir.mkdir(parents=True)
    (folder / "outputs").mkdir()
    shutil.copyfile(source / "original.mp3", raw_dir / "original.mp3")
    if version in ("v02", "v03"):
        shutil.copyfile(source / "mix.json", raw_dir / "mix.json")
    if version == "v03":
        shutil.copyfile(ARCHIVE / "v02/audio.wav", folder / "outputs/znakomy-golos-v2.wav")
    if version == "v05":
        director = source / "ready/d0a0fbe6514edb8c/director.json"
        dest = folder / "work/flow/episode" / director.relative_to(source)
        dest.parent.mkdir(parents=True)
        shutil.copyfile(director, dest)
    for script, *args in jobs:
        script_path = ROOT / "production" / version / script
        subprocess.run([sys.executable, "-B", str(script_path), *args],
                       cwd=folder, stdout=subprocess.DEVNULL, check=True)
    return folder / result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=[*RECIPES, "all"])
    parser.add_argument("--save", action="store_true", help="Сохранить копию WAV в build")
    args = parser.parse_args()
    if not shutil.which("ffmpeg") or sys.byteorder != "little":
        parser.error("Для архивного монтажа нужны FFmpeg с libmp3lame и little-endian CPU")
    failed = []
    for version in (RECIPES if args.version == "all" else [args.version]):
        with tempfile.TemporaryDirectory() as name:
            path = render(version, Path(name))
            same = fingerprint(path) == fingerprint(ARCHIVE / version / "audio.wav")
            if args.save:
                dest = ROOT / "build" / (version + "-preview.wav")
                dest.parent.mkdir(exist_ok=True)
                shutil.copyfile(path, dest)
            print(version, "PCM совпадает" if same else "PCM отличается")
            if not same:
                failed.append(version)
    if failed:
        sys.exit("Различается звук " + ", ".join(failed) + ". Проверьте сборку FFmpeg.")


if __name__ == "__main__":
    main()
