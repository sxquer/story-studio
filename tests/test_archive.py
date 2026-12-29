"""Целостность архива и возможность продолжить работу на новой машине."""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "episodes/znakomy-golos"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


class PackageTests(unittest.TestCase):
    def cli(self, name, *args):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", ROOT / "tools" / name, *args],
                              capture_output=True, text=True, timeout=30)

    def test_version_manifest(self):
        data = read(PROJECT / "index.json")
        versions = data["versions"]
        ids = [v["id"] for v in versions]
        self.assertEqual(ids[:7], ["v%02d" % i for i in range(1, 8)])
        self.assertEqual(ids[7:10], ["v08", "v08-1", "v08-2"])
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn(data["script"], ids)
        self.assertEqual((PROJECT / "voice.txt").read_bytes(),
                         (PROJECT / data["script"] / "voice.txt").read_bytes())
        self.assertEqual(data["last_recording"], [v["id"] for v in versions if v["recording"]][-1])
        for entry in versions:
            with self.subTest(version=entry["id"]):
                path = PROJECT / entry["id"]
                ready = path / "ready" / entry["revision"]
                voice = path / "voice.txt"
                self.assertEqual(sha(voice), entry["text_sha256"])
                self.assertEqual(sha(ready / "voice.txt"), sha(voice))
                director = read(ready / "director.json")
                self.assertEqual(len(director["scenes"]), entry["rows"])
                self.assertEqual(len(voice.read_text(encoding="utf8").split()), entry["words"])
                self.assertEqual(entry["revision"], director["revision"])
                self.assertEqual(bool(entry["recording"]), (path / "audio.mp3").exists())
                if entry["recording"]:
                    for name, expected in entry["recording"]["sha256"].items():
                        self.assertEqual(sha(path / name), expected)
                    mp3 = next(f for f in read(path / "audio-check.json")["files"]
                               if f["file"] == "audio.mp3")
                    self.assertEqual(entry["recording"]["duration_s"], mp3["duration_s"])

    def test_links_in_local_documents(self):
        paths = [ROOT / "README.md", ROOT / "AGENTS.md"]
        for folder in ("docs", "episodes", "skills", "production"):
            paths.extend((ROOT / folder).rglob("*.md"))
        for path in paths:
            for target in re.findall(r'\]\(([^)\n]*)\)', path.read_text(encoding="utf8")):
                parsed = urlsplit(target)
                if not parsed.scheme and parsed.path:
                    local = (path.parent / unquote(parsed.path)).resolve()
                    self.assertTrue(local.is_relative_to(ROOT) and local.exists(),
                                    f"{path.relative_to(ROOT)} -> {target}")

    def test_new_revision_copies_only_inputs_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "new"
            parent = PROJECT / "v07"
            created = self.cli("new_revision.py", parent, copy)
            self.assertEqual(created.returncode, 0, created.stderr)
            files = {p.name for p in copy.iterdir()}
            self.assertEqual(files, {x + ".json" for x in
                                     ("brief", "research", "pitch-a", "pitch-b", "choice", "draft")})
            for name in files:
                self.assertEqual(sha(parent / name), sha(copy / name))
            (copy / "draft.json").write_text("{}", encoding="utf8")
            self.assertNotEqual(self.cli("new_revision.py", parent, copy).returncode, 0)
            self.assertEqual(read(copy / "draft.json"), {})

    def test_reader_preserves_words_and_directions(self):
        with tempfile.TemporaryDirectory() as temp:
            source = PROJECT / "v07"
            dest = Path(temp) / "read.html"
            outcome = self.cli("reader.py", source, dest, "--label", "Выпуск <7>",
                               "--breaks", "R6", "R8", "R19", "R11", "R39", "R55", "R70")
            self.assertEqual(outcome.returncode, 0, outcome.stderr)
            text = dest.read_text(encoding="utf8")
            self.assertIn("Выпуск &lt;7&gt;", text)
            self.assertEqual(text.split("</header>")[1],
                             (source / "read.html").read_text(encoding="utf8").split("</header>")[1])
            self.assertEqual(text.count("<aside>"), 60)
            bad = self.cli("reader.py", source, Path(temp) / "bad.html", "--breaks", "R999")
            self.assertNotEqual(bad.returncode, 0)

    def test_v08_handoffs_match_archived_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            for version in ("v08", "v08-1", "v08-2"):
                with self.subTest(version=version):
                    source = PROJECT / version
                    dest = Path(tmp) / (version + ".json")
                    outcome = self.cli("handoff.py", source, dest)
                    self.assertEqual(outcome.returncode, 0, outcome.stderr)
                    self.assertEqual(sha(dest), sha(source / "handoff.json"))
                    data = read(dest)
                    self.assertEqual((len(data["scenes"]), len(data["lines"])), (15, 60))
                    self.assertEqual("\n\n".join(r["text"] for r in data["lines"]),
                                     (source / "voice.txt").read_text(encoding="utf8"))
                    self.assertTrue(all(r["start_s"] is r["end_s"] is None for r in data["lines"]))
                    self.assertEqual([r["scene_id"] for r in data["lines"]
                                      if r["text"] == "— Спрашивай."], ["B3", "B13"])
                    self.assertEqual([r["line_id"] for r in data["lines"][-3:]], ["R72", "R73", "R74"])
                    self.assertEqual(len(data["loops"]), 12)

    def test_handoff_matches_approved_text(self):
        source = PROJECT / "v07"
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "handoff.json"
            outcome = self.cli("handoff.py", source, dest)
            self.assertEqual(outcome.returncode, 0, outcome.stderr)
            self.assertEqual(sha(dest), sha(source / "handoff.json"))
            data = read(dest)
            self.assertEqual((len(data["scenes"]), len(data["lines"])), (14, 60))
            self.assertEqual(data["revision"], "7c3e08bff16d4534")
            self.assertEqual("\n\n".join(line["text"] for line in data["lines"]),
                             (source / "voice.txt").read_text(encoding="utf8"))
            self.assertTrue(all(line["start_s"] is line["end_s"] is None for line in data["lines"]))
            self.assertEqual(sum(loop["status"] == "open" for loop in data["loops"]), 2)
            self.assertEqual([(r["scene_id"], r["line_id"]) for r in data["lines"]
                              if r["text"] == "— Спрашивай."], [("B3", "R26"), ("B12", "R61")])
            wrong = self.cli("handoff.py", PROJECT / "v05", dest)
            self.assertNotEqual(wrong.returncode, 0)
            self.assertEqual(sha(dest), sha(source / "handoff.json"))


if __name__ == "__main__":
    unittest.main()
