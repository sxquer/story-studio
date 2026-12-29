"""Лаборатория историй. Проверка разметки и состояния после каждой реплики."""

import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EPISODE = ROOT / "episodes" / "znakomy-golos"
ANNOTATIONS = ROOT / "lab" / "annotations"
sys.path.insert(0, str(ROOT / "tools"))
import lab


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def annotations(version="v07"):
    return read(ANNOTATIONS / (version + ".json"))


def analyze(version):
    return lab.analyze(EPISODE / version, annotations(version))


class LabMetricsTests(unittest.TestCase):
    def test_archive_versions_and_manual_counts(self):
        # Подсчёт по карте после всех событий одной реплики, включая скрытые завязки.
        # Версия, сцены, реплики, слова, пик, закрыто, оставлено открытым.
        for version, beats, rows, words, peak, closed, left in (
            ("v05", 11, 41, 622, 3, 5, 1),
            ("v06", 11, 48, 683, 5, 6, 1),
            ("v07", 14, 60, 862, 6, 8, 2),
            ("v08", 15, 60, 862, 7, 10, 2),
            ("v08-1", 15, 60, 860, 5, 10, 2),
            ("v08-2", 15, 60, 853, 5, 10, 2),
        ):
            with self.subTest(version=version):
                report = analyze(version)
                ready = EPISODE / version / "ready" / report["revision"]
                director = read(ready / "director.json")
                structure = read(ready / "structure.json")
                self.assertEqual(report["revision"], annotations(version)["revision"])
                self.assertEqual(len(report["scenes"]), beats)
                self.assertEqual(len(report["lines"]), rows)
                self.assertEqual(len(report["loops"]), closed + left)
                self.assertEqual([s["id"] for s in report["scenes"]],
                                 [s["id"] for s in structure["beats"]])
                self.assertEqual([r["id"] for r in report["lines"]],
                                 [r["id"] for r in director["scenes"]])
                summary = report["summary"]
                self.assertEqual((summary["words"], summary["peak"], summary["closed"],
                                  summary["open"]), (words, peak, closed, left))
                self.assertEqual(max(len(r["active"]) for r in report["lines"]), peak)
                self.assertEqual(sum(r["words"] for r in report["lines"]), words)
                for line, text in zip(report["lines"], director["scenes"]):
                    self.assertIs(type(line["words"]), int)
                    self.assertEqual(line["words"], len(text["text"].split()))
                    # Даже v05 с записью не должна получить время без привязки к файлу.
                    self.assertIsNone(line["start_s"])

    def test_all_events_match_editorial_marks(self):
        for version in ("v05", "v06", "v07", "v08", "v08-1", "v08-2"):
            report = analyze(version)
            ready = EPISODE / version / "ready" / report["revision"]
            loops = read(ready / "structure.json")["loops"]
            marks = annotations(version)["loops"]
            order = {r["id"]: i for i, r in enumerate(report["lines"])}
            for line in report["lines"]:
                row = line["id"]
                with self.subTest(version=version, row=row):
                    expected = {key: [] for key in ("opened", "returned", "closed", "left_open", "active")}
                    for index, (mark, loop) in enumerate(zip(marks, loops), 1):
                        if row == mark["open"]:
                            expected["opened"].append(index)
                        if row in mark["returns"]:
                            expected["returned"].append(index)
                        if row == mark["end"]:
                            field = "closed" if loop["status"] == "closed" else "left_open"
                            expected[field].append(index)
                        # Независимый расчёт по интервалам в порядке чтения.
                        start, end = order[mark["open"]], order[mark["end"]]
                        if start <= order[row] and (order[row] < end or loop["status"] == "open"):
                            expected["active"].append(index)
                    for key, ids in expected.items():
                        self.assertCountEqual(line[key], ids, key)

    def test_open_and_close_in_the_same_line(self):
        # В R12 теряется смысл подсчёта, если снимать пик между двумя событиями.
        lines = {r["id"]: r for r in analyze("v05")["lines"]}
        self.assertCountEqual(lines["R11"]["active"], [1, 3, 5])
        self.assertEqual(lines["R12"]["opened"], [6])
        self.assertEqual(lines["R12"]["closed"], [3])
        self.assertEqual(lines["R12"]["returned"], [5])
        self.assertCountEqual(lines["R12"]["active"], [1, 5, 6])

    def test_peak_and_deliberately_unanswered_questions(self):
        report = analyze("v07")
        lines = {r["id"]: r for r in report["lines"]}
        self.assertEqual(list(lines)[5:10], ["R6", "R28", "R7", "R23", "R29"])
        first_peak = next(r for r in report["lines"] if len(r["active"]) == 6)
        self.assertEqual(first_peak["id"], "R35")
        self.assertCountEqual(first_peak["active"], [1, 3, 4, 5, 8, 10])
        self.assertEqual(lines["R42"]["closed"], [6])
        self.assertEqual(lines["R42"]["left_open"], [7])
        self.assertEqual(lines["R74"]["left_open"], [10])
        self.assertCountEqual(lines["R74"]["active"], [7, 10])

    def test_gap_excludes_both_marked_lines(self):
        # В пьесе v06 R24 и R52 стоят на позициях 11 и 46, между ними 34 реплики.
        report = analyze("v06")
        gap = report["loops"][2]["gap"]
        self.assertEqual((gap["first"], gap["last"]), ("R24", "R52"))
        self.assertEqual((gap["lines"], gap["words"]), (34, 518))
        self.assertIsNone(gap["seconds"])


class LabApiTests(unittest.TestCase):
    def test_only_anchored_recording_has_time(self):
        audio = next(v for v in read(EPISODE / "index.json")["versions"] if v["id"] == "v05")
        episode = EPISODE / "v05"
        anchors = read(episode / "anchors.json")
        report = lab.analyze(episode, annotations("v05"), audio=audio)
        rows = report["lines"]
        self.assertEqual([r["start_s"] for r in rows], [anchors[r["id"]] for r in rows])
        self.assertEqual([r["next_s"] for r in rows[:-1]], [r["start_s"] for r in rows[1:]])
        self.assertEqual(rows[-1]["next_s"], audio["recording"]["duration_s"])
        with self.assertRaises(ValueError):
            lab.analyze(EPISODE / "v07", annotations(), audio=audio)
        audio["recording"]["sha256"]["audio.mp3"] = "0" * 64
        with self.assertRaises(ValueError):
            lab.analyze(episode, annotations("v05"), audio=audio)

    def test_draft_and_approved_map_are_distinct(self):
        folder = EPISODE / "v07"
        marks = annotations()
        draft = lab.template(folder, draft=True)
        ready = lab.template(folder)
        self.assertEqual(draft["revision"], ready["revision"])
        self.assertNotEqual(draft["structure"], ready["structure"])
        self.assertEqual(ready["structure"], marks["structure"])
        self.assertEqual(ready["loops"][0]["end"], "R58")
        with self.assertRaises(ValueError):
            lab.analyze(folder, marks, draft=True)
        marks["structure"] = draft["structure"]
        self.assertTrue(lab.analyze(folder, marks, draft=True)["draft"])
        with self.assertRaises(ValueError):
            lab.analyze(folder, marks)

    def test_at_resolves_only_matching_notes_and_questions(self):
        marks = annotations()
        project = EPISODE / "v07"
        note = dict(revision=marks["revision"], structure=marks["structure"],
                    agent="Драматург", line_id="R35", kind="check", text="Проверить переход к семье.")
        report = lab.analyze(project, marks, notes=[note])
        cursor = lab.at(report, "R35")
        self.assertEqual(cursor["scene"]["id"], "B5")
        self.assertEqual(cursor["line"]["id"], "R35")
        self.assertCountEqual([q["index"] for q in cursor["active"]], [1, 3, 4, 5, 8, 10])
        self.assertEqual(cursor["notes"], [note])
        self.assertEqual(lab.at(report, "R34")["notes"], [])
        with self.assertRaises(ValueError):
            lab.at(report, "R999")
        for field in ("revision", "structure", "line_id", "kind"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                lab.analyze(project, marks, notes=[{**note, field: "invalid"}])


class LabValidationTests(unittest.TestCase):
    def reject(self, marks):
        with self.assertRaises(ValueError):
            lab.analyze(EPISODE / "v07", marks)

    def test_stale_revision_or_structure(self):
        for key in ("revision", "structure"):
            with self.subTest(field=key):
                marks = annotations()
                marks[key] = annotations("v06")[key]
                self.reject(marks)

    def test_ending_cannot_move_inside_same_scene(self):
        # В B11 обе строки допустимы по карте сцен, но редактор финала закрепил R58.
        marks = annotations()
        self.assertEqual(marks["loops"][0]["end"], "R58")
        marks["loops"][0]["end"] = "R57"
        self.reject(marks)

    def test_out_of_range_scores(self):
        for name, value in (("valence", -3), ("valence", 3), ("arousal", 0),
                            ("arousal", 6), ("tension", 0), ("tension", 6),
                            ("valence", True), ("arousal", 2.5), ("tension", None)):
            with self.subTest(score=name, value=value):
                marks = annotations()
                marks["scenes"]["B1"][name] = value
                self.reject(marks)

    def test_evidence_must_be_in_the_same_scene(self):
        marks = annotations()
        marks["scenes"]["B1"]["evidence"] = "R6"
        self.reject(marks)

    def test_returns_must_match_the_map_in_count_and_order(self):
        for returns in (["R31", "R12"], ["R31", "R12", "R21", "R57"],
                        ["R12", "R31", "R21"], ["R31", "R12", "R57"]):
            with self.subTest(returns=returns):
                marks = annotations()
                marks["loops"][0]["returns"] = returns
                self.reject(marks)


class LabDeliveryTests(unittest.TestCase):
    def test_page_rebuild_and_audio_binding(self):
        models, tracks = lab.demo()
        self.assertEqual(set(tracks), {"v05"})
        self.assertEqual(next(iter(models)), read(EPISODE / "index.json")["script"])
        self.assertEqual(set(models), {p.stem for p in ANNOTATIONS.glob("v*.json")})
        page = lab.build_page(models, tracks)
        self.assertEqual(page, (ROOT / "lab/story-lab.html").read_text(encoding="utf8"))
        with self.assertRaises(ValueError):
            lab.build_page(models, {"v05": "YQ=="})

    def test_notes_are_text_and_cannot_break_embedded_data(self):
        note = dict(revision=annotations()["revision"], structure=annotations()["structure"],
                    agent="Драматург", line_id="R65", kind="check", text="Читать тише </script>")
        model = lab.analyze(EPISODE / "v07", annotations(), notes=iter([note]))
        self.assertEqual(lab.at(model, "R65")["notes"], [note])
        html = lab.build_page({"v07": model})
        self.assertNotIn(note["text"], html)
        self.assertIn("Читать тише "+chr(92)+"u003c/script>", html)

    def test_archive_final_reader_suggestions(self):
        folder = EPISODE / "v08-2"
        pack, m, rev, _, _ = lab.source(folder)
        report = read(folder / "independent/final-reader.json")
        final = lab.story.fresh_reading
        self.assertTrue(final.check(report, pack, rev, lab.digest(m),
                                    read(folder / "ready" / rev / "line-edit.json")))
        self.assertEqual(final.render(report, pack),
                         (folder / "independent/final-reader.md").read_text(encoding="utf8"))
        model = lab.demo()[0]["v08-2"]
        proposals = list(final.proposals(report, pack))
        self.assertEqual([item["line_id"] for item in proposals], ["R40", "R55", "R74"])
        self.assertTrue(proposals[-1]["protected"])
        for item in proposals:
            current = lab.at(model, item["line_id"])
            self.assertEqual(current["line"]["text"], item["before"])
            notes = [n for n in current["notes"] if n["kind"] == "proposal"]
            self.assertEqual(len(notes), 1)
            self.assertIn(item["reason"], notes[0]["text"])

    def test_local_metrics(self):
        s = analyze("v07")["summary"]
        self.assertEqual((s["peak_first"], s["gap_words"], s["returns"]), ("R35", 500, 21))
        self.assertEqual(s["returns_per_100_words"], round(2100/862, 2))
        self.assertEqual(s["implicit"], 3)
        models, _ = lab.demo()
        audio = models["v05"]
        self.assertAlmostEqual(sum(b["duration_s"] for b in audio["scenes"]),
                               audio["audio"]["duration_s"], places=2)
        self.assertTrue(all(b["words_per_minute"] is None for b in models["v07"]["scenes"]))


if __name__ == "__main__":
    unittest.main()
