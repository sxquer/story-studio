"""Первая фраза, границы правки и новый независимый проход."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import attention
import lab
import new_revision
from attention import engagement as checks, story

SOURCE = ROOT / "episodes/znakomy-golos/v07"


class OpeningTests(unittest.TestCase):
    def test_edges(self):
        for n, expected in [(9, "short"), (10, "within"), (14, "within"), (15, "long")]:
            line = " ".join(["слово"] * n) + "?"
            metric = checks.first_phrase(line+" Ещё одна фраза.")
            self.assertEqual((metric["words"], metric["length"], metric["phrase"]), (n, expected, line))

    def test_punctuation(self):
        for line, words in [("— «Кто-то позвонил?!» Затем тихо.", 2),
                            ("Кто‑нибудь здесь… Ещё кто-то?", 2),
                            ("А. С. Пушкин писал. Он…", 4),
                            ("Только я\n\nДальше другой абзац.", 2)]:
            self.assertEqual(checks.first_phrase(line)["words"], words)
        with self.assertRaises(ValueError):
            checks.first_phrase("…")

    def test_strength_and_length_are_distinct(self):
        pack = story.load_pack(SOURCE)
        measurement = checks.measure(pack)
        self.assertEqual(measurement["words"], 9)
        self.assertTrue(measurement["locked"])
        record = dict.fromkeys("expectation specificity stakes curiosity speakability honesty decision".split(),
                               "Тест формата, не редакторское заключение")
        record.update(revision="test", measurement=measurement, strength="strong",
                      payoff=pack["draft"]["scenes"][-1]["text"])
        with self.assertRaises(ValueError):
            checks.check_hook(record, pack, "test")
        record["alternative"] = "Легко ли вспомнить голос, который вы узнали бы из тысячи?"
        self.assertTrue(checks.check_hook(record, pack, "test"))
        record["strength"] = "revise"
        self.assertFalse(checks.check_hook(record, pack, "test"))
        with self.assertRaises(ValueError):
            checks.check_hook(record, pack, "stale")
        record["payoff"] = "несуществующая цитата"
        with self.assertRaises(ValueError):
            checks.check_hook(record, pack, "test")

    def test_promise_cannot_be_its_own_payoff(self):
        pack = story.load_pack(SOURCE)
        first = pack["draft"]["scenes"][0]
        first["text"] = "Слышите, как шумит вода? Это море."
        pack["draft"]["scenes"] = [first]
        record = dict.fromkeys("expectation specificity stakes curiosity speakability honesty decision".split(),
                              "Тест формата")
        record.update(revision="test", measurement=checks.measure(pack), strength="strong",
                      alternative="Слышите, как за стеной шумит вода, хотя в доме сухо?",
                      payoff="Слышите, как шумит вода?")
        with self.assertRaisesRegex(ValueError, "подтверждение"):
            checks.check_hook(record, pack, "test")
        record.update(payoff="Это море.")
        self.assertTrue(checks.check_hook(record, pack, "test"))


class AttentionPassTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / "another"
        self.proposal = attention.prepare(SOURCE)
        self.proposal["kept"] = [dict(line_id="R1", reason="Начало задано автором.")]
        self.old = story.load_pack(SOURCE)
        self.rows = {r["id"]: r for r in self.old["draft"]["scenes"]}
        self.change = dict(line_id="R40", before=self.rows["R40"]["text"],
                           after="На листе с пьесой Скотт поправил порядок двух слов.",
                           direction="Дать время на догадку.", triggers=[13, 42], risk="Два разных листа",
                           test="Где стоит пометка?", payoff="R41")
        self.proposal["edits"] = [self.change]

    def test_catalog(self):
        items = attention.catalog()
        self.assertEqual(len(items), 55)
        self.assertEqual(sum(t["source"] == "guide" for t in items.values()), 50)

    def test_new_init_requires_attention(self):
        subprocess.run([sys.executable, "-B", str(Path(story.__file__)), "init", str(self.dest),
                        "Проверка", "--mode", "script"], check=True, capture_output=True)
        brief = story.read(self.dest / "brief.json")
        self.assertTrue(brief["attention_required"])
        with self.assertRaises(ValueError):
            checks.validate({"brief": brief}, self.dest, "test", {})

    def apply(self):
        with contextlib.redirect_stdout(io.StringIO()):
            rev = attention.apply(SOURCE, self.proposal, self.dest)
        return rev, self.dest / "reviews" / rev

    def test_only_six_inputs_are_inherited(self):
        rev, snapshot = self.apply()
        self.assertNotEqual(rev, story.revision(self.old))
        self.assertEqual(story.read(snapshot / "queue.json")["changed"], ["R40"])
        self.assertTrue((snapshot / "blind" / "rest.txt").is_file())
        for name in ("structure.json", "checker.json", "blind/listener.json", "hook.json"):
            self.assertFalse((snapshot / name).exists())
        self.assertFalse((self.dest / "ready").exists())
        self.assertEqual(story.load_pack(SOURCE), self.old)
        with self.assertRaises(ValueError):
            self.apply()

    def test_forbid_stale_and_unjustified_edits(self):
        for update in [dict(line_id="R1", before=self.rows["R1"]["text"]),
                       dict(line_id="R73", before=self.rows["R73"]["text"], payoff="R74"),
                       dict(before="Не эта фраза"), dict(payoff="R2"), dict(triggers=[48]),
                       dict(triggers=[47]), dict(triggers=[80]), dict(test="")]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                self.proposal["edits"] = [dict(self.change, **update)]
                self.apply()
            self.assertFalse(self.dest.exists())
        self.proposal.update(base_map="stale", edits=[self.change])
        with self.assertRaises(ValueError):
            self.apply()

    def test_no_extra_trick_needed(self):
        self.proposal["edits"] = []
        rev, _ = self.apply()
        pack = story.load_pack(self.dest)
        self.assertEqual(story.spoken(pack), story.spoken(self.old))
        self.assertNotEqual(rev, story.revision(self.old))

    def test_branch_after_attention_starts_fresh(self):
        self.apply()
        fresh = self.dest.parent / "fresh"
        new_revision.branch(self.dest, fresh)
        pack = story.load_pack(fresh)
        self.assertNotIn("attention_pass", pack["brief"])
        self.assertTrue(pack["brief"]["attention_required"])
        self.assertEqual(story.spoken(pack), story.spoken(story.load_pack(self.dest)))

    def test_manual_edits_after_review_must_be_declared(self):
        self.apply()
        data = story.load_pack(self.dest)
        rows = data["draft"]["scenes"]
        row = next(r for r in rows if r["id"] == "R70")
        old = row.copy()
        for field in ("text", "direction"):
            row[field] += " Правка"
            with self.assertRaisesRegex(ValueError, "R70"):
                story.freeze(self.dest, data)
            row.update(old)
        row.update(kind="fact", facts=["F1"])
        with self.assertRaisesRegex(ValueError, "fact_links"):
            story.freeze(self.dest, data)
        data["brief"]["attention_pass"]["fact_links"] = {"R70": ["F1"]}
        with contextlib.redirect_stdout(io.StringIO()):
            story.freeze(self.dest, data)
        rev, snapshot = story.packet(self.dest, data)
        self.assertEqual(story.read(snapshot / "queue.json")["changed"], ["R40", "R70"])
        rows.reverse()
        with self.assertRaisesRegex(ValueError, "порядок"):
            story.freeze(self.dest, data)

    def test_direction_alone_requires_new_reviews(self):
        self.change.update(after=self.change["before"], triggers=[42])
        rev, snapshot = self.apply()
        pack = story.load_pack(self.dest)
        self.assertEqual(story.spoken(pack), story.spoken(self.old))
        with self.assertRaisesRegex(ValueError, "hook.json"):
            checks.validate(pack, snapshot, rev, {})

    def test_layer_signature_coverage_and_verdict(self):
        rev, snapshot = self.apply()
        pack = story.load_pack(self.dest)
        short = dict.fromkeys("expectation specificity stakes curiosity speakability honesty decision".split(),
                              "Проверка полей")
        short.update(revision=rev, measurement=checks.measure(pack), strength="strong",
                     payoff=self.rows["R74"]["text"],
                     alternative="Легко ли вспомнить голос, который вы узнали бы из тысячи?")
        (snapshot / "hook.json").write_text(story.dump(short), encoding="utf-8")
        m = {"revision": rev}
        dest = snapshot / "maps" / attention.digest(m)
        dest.mkdir(parents=True)
        base = dict(revision=rev, map=dest.name, verdict="pass", issues=[], emotion="Мотив", logic="Факты",
                    delivery="Пауза", connections="Связи", checked={"R40":"Проверено"})
        for update in [dict(map="old"), dict(revision="old"), dict(checked={}),
                       dict(verdict="revise", issues=["Исправить"]), dict(delivery="")]:
            (dest / "layers.json").write_text(story.dump(dict(base, **update)), encoding="utf-8")
            with self.assertRaises(ValueError):
                checks.validate(pack, snapshot, rev, m)
        (dest / "layers.json").write_text(story.dump(base), encoding="utf-8")
        extra = checks.validate(pack, snapshot, rev, m)
        self.assertEqual(extra["layers"], base)
        notes = list(lab.attention_notes(extra, rev, "structure"))
        self.assertEqual([n["line_id"] for n in notes], ["R1", "R40", "R40"])
        self.assertIn(self.change["before"], notes[1]["text"])
        self.assertIn(self.change["after"], checks.report(extra))


if __name__ == "__main__":
    unittest.main()
