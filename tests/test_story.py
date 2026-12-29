"""Офлайн-проверки story.py. Каждый тест работает в отдельной временной папке."""

import json
import math
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STORY = ROOT / "skills" / "audio-story-ru" / "scripts" / "story.py"
EPISODES = ROOT / "episodes" / "znakomy-golos"
INPUTS = ("brief", "research", "pitch-a", "pitch-b", "choice", "draft")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def copy_episode(version, dest, *, include_ready=False):
    """Берём только входные данные и текстовые документы принятой редакции."""
    source = EPISODES / version
    director, = (source / "ready").glob("*/director.json")
    revision = director.parent.name
    dest.mkdir()
    for name in INPUTS:
        shutil.copyfile(source / (name + ".json"), dest / (name + ".json"))
    for section in (("reviews", "ready") if include_ready else ("reviews",)):
        folder = source / section / revision
        for path in folder.rglob("*"):
            if "takes" in path.relative_to(folder).parts:
                continue
            if path.suffix in {".json", ".txt", ".md"} or path.name == "map.html":
                target = dest / path.relative_to(source)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
    return dest / "reviews" / revision


class StoryCLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name).resolve()

    def story(self, command, *args, error=None):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", STORY, command, self.episode, *args],
            cwd=self.temp, capture_output=True, encoding="utf-8", timeout=30,
        )
        detail = f"{command} {self.episode}\n{result.stdout}{result.stderr}"
        self.assertEqual(result.returncode, 0 if error is None else 1, detail)
        if error is not None:
            self.assertIn("Выпуск остановлен", result.stderr, detail)
            self.assertIn(error, result.stderr, detail)
        return result.stdout.splitlines()[0] if result.stdout else ""


class ArchiveTests(StoryCLI):
    def test_repeat_release_of_accepted_versions(self):
        # Для старых редакций наличие ready определяет прежний формат проверки.
        for n in range(1, 8):
            version = f"v{n:02d}"
            with self.subTest(version=version):
                self.episode = self.temp / version
                review = copy_episode(version, self.episode, include_ready=True)
                ready = self.episode / "ready" / review.name
                self.assertEqual(Path(self.story("freeze")), review)
                self.assertEqual(Path(self.story("release")), ready)
                self.assertEqual(read(ready / "director.json")["revision"], review.name)


class EpisodeTests(StoryCLI):
    def setUp(self):
        super().setUp()
        self.episode = self.temp / "v07"
        self.review = copy_episode("v07", self.episode)
        self.draft = self.episode / "draft.json"
        self.brief = self.episode / "brief.json"
        self.structure = self.review / "structure.json"
        self.blind = self.review / "blind"
        self.map = Path(self.story("map"))
        self.cuts = self.map / "cuts.json"
        self.ending = self.map / "ending.json"

    def reject_changes(self, path, commands, cases):
        """Каждая правка применяется отдельно, к тому же исходному JSON."""
        original = path.read_bytes()
        for keys, replacement, reason in cases:
            with self.subTest(file=path.name, keys=keys):
                data = json.loads(original)
                target = data
                for key in keys[:-1]:
                    target = target[key]
                target[keys[-1]] = replacement
                write(path, data)
                for command in commands:
                    self.story(command, error=reason)
        path.write_bytes(original)

    def test_release_from_reviews_without_ready(self):
        self.story("cuts")
        self.story("ending")
        ready = Path(self.story("release"))
        self.assertEqual(ready, self.episode / "ready" / self.review.name)
        rows = read(self.draft)["scenes"]
        expected = "\n\n".join(row["text"] for row in rows)
        self.assertEqual((ready / "voice.txt").read_text(encoding="utf-8"), expected)
        self.assertEqual(read(ready / "ending.json"), read(self.ending))
        self.assertTrue(read(ready / "director.json")["ending"])
        self.assertTrue((ready / "ending.md").is_file())
        self.assertEqual(Path(self.story("release")), ready)

    def test_changes_invalidate_snapshot_and_map(self):
        for keys in (("emotion", "final_idea"), ("logic", "question"), ("delivery",), ("direction",)):
            with self.subTest(keys=keys):
                direction = keys == ("direction",)
                path = self.draft if direction else self.brief
                original = path.read_bytes()
                data = json.loads(original)
                field = data["scenes"][-1] if direction else data["layers"]
                if len(keys) == 2:
                    field = field[keys[0]]
                field[keys[-1]] += " Правка."
                write(path, data)
                self.story("release", error="freeze")
                new_review = Path(self.story("freeze"))
                self.assertNotEqual(new_review, self.review)
                shutil.copyfile(self.structure, new_review / "structure.json")
                for command in ("map", "release"):
                    self.story(command, error="Карта устарела")
                path.write_bytes(original)

    def test_anchor_must_be_used(self):
        self.reject_changes(self.brief, ["freeze"], [
            (("layers", "logic", "facts"), ["F999"], "Опорный факт F999"),
        ])

    def test_blind_reading_and_first_reaction(self):
        opening = "\n\n".join(read(self.brief)["opening"]) + "\n"
        self.assertEqual((self.blind / "first.txt").read_text(encoding="utf-8"), opening)
        for name in ("first.txt", "rest.txt", "revision.txt"):
            with self.subTest(file=name):
                path = self.blind / name
                original = path.read_bytes()
                path.write_bytes(original + b"!")
                self.story("release", error="Изменён файл проверки " + name)
                path.write_bytes(original)
        reaction = self.blind / "first-reaction.txt"
        reaction.unlink()
        self.story("release", error=reaction.name)
        reaction.write_text(" \n", encoding="utf-8")
        self.story("release", error="Нет реакции")

    def test_listener_and_checker(self):
        self.reject_changes(self.blind / "listener.json", ["release"], [
            (("meaning",), "", "meaning"),
            (("revision",), "old", "Устарела рецензия listener"),
        ])
        checked = read(self.review / "checker.json")["checked"]
        self.reject_changes(self.review / "checker.json", ["release"], [
            (("checked",), checked[:-1], "Фактчекер"),
            (("checked", -1), checked[0], "Фактчекер"),
        ])

    def test_invalid_story_map(self):
        m = read(self.structure)
        self.reject_changes(self.structure, ["map", "release"], [
            (("beats", 0, "rows"), m["beats"][0]["rows"][::-1], "порядок реплик"),
            (("loops", 0, "end"), "B0", "Неизвестная сцена"),
            (("loops", 0, "status"), "lost", "Потерянное обещание"),
            (("setups", 0, "first"), m["setups"][0]["payoff"], "Опора развязки"),
            (("joins",), [], "сходятся линии"),
        ])

    def test_new_map_needs_new_cuts_and_ending(self):
        data = read(self.structure)
        data["change"] += " Правка."
        write(self.structure, data)
        updated = Path(self.story("map"))
        self.assertNotEqual(updated, self.map)
        self.story("release", error="Ассистент")
        shutil.copyfile(self.cuts, updated / "cuts.json")
        self.story("cuts", error="другой карте")
        shutil.copyfile(self.ending, updated / "ending.json")
        self.story("ending", error="другой карте")

    def test_protected_text_in_draft_and_cuts(self):
        rows = read(self.draft)["scenes"]
        for index, reason in ((0, "заданное вступление"), (-1, "защищённая реплика")):
            row = rows[index]
            self.reject_changes(self.draft, ["freeze"], [
                (("scenes", index, "text"), row["text"] + " Правка.", reason),
            ])
            edit = dict(id=row["id"], before=row["text"], after="", why="Тест")
            self.reject_changes(self.cuts, ["cuts", "release"], [
                (("edits",), [edit], "Нельзя сокращать"),
            ])

    def test_cut_proposal_preserves_draft_and_blocks_release(self):
        draft = read(self.draft)
        rows = draft["scenes"]
        row = rows[len(read(self.brief)["opening"])]
        edit = dict(id=row["id"], before=row["text"], after="", why="Тест")
        self.reject_changes(self.cuts, ["cuts", "release"], [
            (("checked",), read(self.cuts)["checked"][:-1], "пропустил реплики"),
            (("edits",), [dict(edit, before="Неточная цитата")], "исходный текст"),
        ])
        write(self.cuts, dict(read(self.cuts), edits=[edit]))
        proposal = Path(self.story("cuts"))
        self.assertEqual(read(proposal)["scenes"], [r for r in rows if r != row])
        self.assertEqual(read(self.draft), draft)
        self.story("release", error="запросил правки")

    def test_missing_ending_requires_review_even_with_template(self):
        self.ending.unlink()
        template = self.map / "ending-template.json"
        template.unlink(missing_ok=True)
        self.story("release", error="Редактор финала")
        self.assertEqual(Path(self.story("ending")), template)
        self.assertEqual(read(template)["verdict"], "revise")
        self.story("release", error="Редактор финала")

    def test_invalid_ending(self):
        data = read(self.ending)
        loops = data["loops"]
        open_index = next(i for i, q in enumerate(loops) if q["status"] == "open")
        self.reject_changes(self.ending, ["ending", "release"], [
            (("revision",), "old", "другой карте или версии"),
            (("map",), "old", "другой карте или версии"),
            (("loops", 0, "row"), "R999", "Ответ должен звучать"),
            (("loops",), loops[:-1], "все вопросы"),
            (("loops", open_index, "why_open"), "", "остаётся открытым"),
            (("lines", -1, "text"), "Другая реплика.", "дословно"),
            (("setup",), data["return_at"], "порядке рассказа"),
        ])
        write(self.ending, dict(data, verdict="revise", issues=["Правка."]))
        self.story("ending", error="требует правки")
        self.story("release", error="запросил правки")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "Для проверки аудио нужны ffmpeg и ffprobe")
    def test_replacing_audio_requires_both_reviews_again(self):
        self.story("release")
        audio = self.temp / "tone.wav"
        m = read(self.structure)
        previous = None
        for frequency in (200, 500):
            # Технические сигналы и фиктивные заключения остаются во временной папке.
            with wave.open(str(audio), "wb") as output:
                output.setparams((1, 2, 16000, 0, "NONE", "NONE"))
                samples = (1000 * math.sin(math.tau * frequency * i / 16000) for i in range(32000))
                output.writeframes(b"".join(struct.pack("<h", int(s)) for s in samples))
            self.story("finish", audio, error="Монтаж ещё не проверялся")
            take = Path(self.story("take", audio))
            meta = read(take / "take.json")
            self.assertEqual(meta["duration_s"], 2)
            self.assertEqual(meta["take"], take.name)
            self.story("finish", audio, error="Нет проверки звучания")
            if previous:
                self.assertNotEqual(take, previous)
                shutil.copyfile(previous / "performance.json", take / "performance.json")
                self.story("finish", audio, error="Другой монтаж")
            beats = [dict(id=b["id"], at=2 * i / len(m["beats"]), heard="Тест")
                     for i, b in enumerate(m["beats"])]
            verdict = dict(take=take.name, verdict="pass", issues=[])
            write(take / "performance.json", dict(verdict, beats=beats, loops=["Тест"] * len(m["loops"])))
            self.story("finish", audio, error="Редактор финала")
            if previous:
                shutil.copyfile(previous / "ending.json", take / "ending.json")
                self.story("finish", audio, error="именно этого монтажа")
            self.assertFalse((take / "accepted.json").exists())
            write(take / "ending.json", dict(verdict, heard="Тест", inference="Тест", stop="Тест"))
            self.story("finish", audio)
            accepted = read(take / "accepted.json")
            self.assertTrue(accepted["performance"])
            self.assertTrue(accepted["ending_heard"])
            previous = take
