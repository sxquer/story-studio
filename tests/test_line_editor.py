"""Вычитка речи. Все предложения и тестовые заключения остаются во временной папке."""
import contextlib
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import attention
import lab
import line_editor
import final_reader
import reader
from line_editor import digest, engagement, line_edit, story

SOURCE = ROOT / "episodes/znakomy-golos/v07"
ANNOTATIONS = ROOT / "lab/annotations/v07.json"


class WordTests(unittest.TestCase):
    def test_reader_offers_optional_escaped_comparison(self):
        data = dict(title="История", revision="v", lines=[
            dict(line_id="R1", text="Он пел.", direction="Тихо.")])
        reviews = [dict(edits=[dict(line_id="R1", before="Он тихо пел.",
                                    reason="Пример <b>тихо</b>")])]
        original = reader.render(data, None, [])
        self.assertNotIn("Он тихо пел.", original)
        page = reader.render(data, None, [], reviews)
        self.assertIn('href="#edit-R1"', page)
        self.assertIn('id="edit-R1">Он пел.</p>', page)
        self.assertIn("Он тихо пел.", page)
        self.assertIn("&lt;b&gt;тихо&lt;/b&gt;", page)
        self.assertNotIn("<b>тихо</b>", page)

    def test_delete_whole_words(self):
        for before, after, words in [
            ("Он записал таким способом песню.", "Он записал песню.", ["таким", "способом"]),
            ("В общем, это он.", "Это он.", ["В", "общем"]),
            ("Он, в общем, ответил.", "Он ответил.", ["в", "общем"]),
            ("Кто-то вдруг запел.", "Кто-то запел.", ["вдруг"]),
        ]:
            with self.subTest(before=before):
                self.assertEqual(line_edit.removed(before, after), words)

    def test_reject_substitutions_negatives_qualifiers_and_quotes(self):
        for before, after in [
            ("Он пел.", "Он пел."), ("Он пел.", "."),
            ("Он тихо пел.", "Он громко пел."), ("Он тихо пел.", "Пел он."),
            ("Кто-то запел.", "Кто запел."), ("Он тихо пел?", "Он пел."),
            ("Он не пел.", "Он пел."), ("Нет, это он.", "Это он."),
            ("Ни звука.", "Звука."), ("Он мог петь.", "Он петь."),
            ("Почти сто лет.", "Сто лет."), ("Если это он.", "Это он."),
            ("Он сказал «ещё раз».", "Он сказал «раз»."),
            ('Он сказал "ещё раз".', 'Он сказал "раз".'),
        ]:
            with self.subTest(before=before, after=after), self.assertRaises(ValueError):
                line_edit.removed(before, after)


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(story.dump(value), encoding="utf8")


def reviews(project):
    """Синтетические заключения по форме карты v07. Состав и порядок реплик прежние."""
    pack = story.load_pack(project)
    rev, folder = story.packet(project, pack)
    ids = [row["id"] for row in pack["draft"]["scenes"]]
    changed = story.read(folder / "queue.json")["changed"]
    _, archive = story.packet(SOURCE, story.load_pack(SOURCE))
    m = dict(story.read(archive / "structure.json"), revision=rev)
    write(folder / "structure.json", m)
    dest = folder / "maps" / digest(m)
    passed = dict(revision=rev, verdict="pass", issues=[])
    write(dest / "cuts.json", dict(map=dest.name, checked=ids, kept="Тест", edits=[], issues=[]))
    end = story.ending.template(m, pack)
    end.update(passed, setup=ids[0], return_at=ids[-1],
               **dict.fromkeys("thought discovery bridge change cut_test stop".split(), "Тест"))
    end["lines"][0]["job"] = "Тест"
    for loop, mark in zip(end["loops"], story.read(ANNOTATIONS)["loops"]):
        loop.update(row=mark["end"], effect="Тест", why_open="Тест")
    write(dest / "ending.json", end)
    (folder / "blind/first-reaction.txt").write_text("Тест", encoding="utf8")
    write(folder / "blind/listener.json", dict(passed, retelling="Тест", payoff="Тест", meaning="Тест"))
    write(folder / "checker.json", dict(passed, evidence="Тест", checked=ids))
    hook = dict.fromkeys("expectation specificity stakes curiosity speakability honesty decision".split(), "Тест")
    hook.update(revision=rev, measurement=engagement.measure(pack), strength="strong",
                payoff=story.spoken(pack)[-1], alternative="Легко ли вспомнить голос, который вы узнали бы из тысячи?")
    write(folder / "hook.json", hook)
    write(dest / "layers.json", dict(passed, map=dest.name, checked=dict.fromkeys(changed, "Тест"),
                                     emotion="Тест", logic="Тест", delivery="Тест", connections="Тест"))
    return dest


class LineEditorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / "attention"
        self.dest = self.root / "edited"
        self.archive = self.root / "archive"
        shutil.copytree(SOURCE, self.archive)
        proposal = attention.prepare(self.archive)
        proposal["kept"] = [dict(line_id="R1", reason="Авторское начало.")]
        with contextlib.redirect_stdout(io.StringIO()):
            self.rev = attention.apply(self.archive, proposal, self.project)
        self.pack = story.load_pack(self.project)
        self.rows = {row["id"]: row["text"] for row in self.pack["draft"]["scenes"]}
        self.folder = self.project / "reviews" / self.rev
        self.map = reviews(self.project)
        self.report = line_editor.plan(self.project)
        self.report.update(checked=list(self.rows), kept=[
            dict(line_id="R18", fragment="свой собственный", reason="Возвращает к чужим голосам.")])
        self.edit = dict(line_id="R34", before=self.rows["R34"],
                         after=self.rows["R34"].replace("таким способом ", ""),
                         reason="Способ уже показан.", context="После даты сразу слышно, что записал Скотт.")

    def cli(self, *args):
        result = subprocess.run([sys.executable, "-B", line_editor.__file__, *args], cwd=self.root,
                                capture_output=True, encoding="utf8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_plan_requires_all_previous_stages(self):
        for path in (self.folder / "structure.json", self.map / "cuts.json", self.map / "ending.json",
                     self.folder / "blind/listener.json", self.folder / "checker.json",
                     self.folder / "hook.json", self.map / "layers.json"):
            with self.subTest(missing=path.name):
                original = path.read_bytes()
                path.unlink()
                with self.assertRaises(ValueError):
                    line_editor.plan(self.project)
                path.write_bytes(original)
        self.assertEqual(line_editor.plan(self.project), line_edit.template(self.rev, self.map.name))

    def test_protected_lines_coverage_and_current_map(self):
        edit = self.edit
        for update in [
            dict(revision="old"), dict(map="old"), dict(checked=list(self.rows)[:-1]),
            dict(checked=list(reversed(self.rows))), dict(kept=[]), dict(issues=["К автору"]),
            dict(kept=[dict(line_id="R34", fragment="таким способом", reason="Тест")]),
            dict(edits=[edit, edit]), dict(edits=[dict(edit, before="Другая реплика.")]),
            dict(edits=[dict(edit, reason="")]), dict(edits=[dict(edit, context="")]),
            dict(edits=[dict(edit, line_id="R3", before=self.rows["R3"],
                             after=self.rows["R3"].replace("просто ", ""))]),
            dict(edits=[dict(edit, line_id="R73", before=self.rows["R73"],
                             after=self.rows["R73"].replace("ещё ", ""))]),
        ]:
            report = dict(self.report, edits=[edit])
            report.update(update)
            with self.subTest(update=update), self.assertRaises(ValueError):
                line_editor.finish(self.project, report, self.dest)
            self.assertFalse(self.dest.exists())

    def test_proposals_cannot_be_accepted_or_released(self):
        report = dict(self.report, edits=[self.edit])
        with self.assertRaises(ValueError):
            line_editor.finish(self.project, report)
        with self.assertRaises(ValueError):
            line_editor.finish(self.project, self.report, self.dest)
        with self.assertRaises(ValueError):
            line_editor.finish(self.project, report, self.archive)
        for invalid in [report, dict(self.report, map="old"), dict(self.report, revision="old")]:
            write(self.map / "line-edit.json", invalid)
            with self.assertRaises(ValueError):
                story.release(self.project, self.pack)
        self.assertFalse((self.project / "ready").exists())

    def test_apply_requires_fresh_reviews_and_final_acceptance(self):
        path = self.root / "plan.json"
        self.cli("plan", self.project, "-o", path)
        self.assertEqual(story.read(path), line_edit.template(self.rev, self.map.name))
        proposal = dict(self.report, edits=[self.edit])
        write(path, proposal)
        self.cli("apply", self.project, path, self.dest)
        pack = story.load_pack(self.dest)
        rev, folder = story.packet(self.dest, pack)
        self.assertNotEqual(self.rev, rev)
        self.assertEqual(story.load_pack(self.project), self.pack)
        self.assertEqual(pack["brief"]["attention_pass"]["line_reviews"], [proposal])
        expected = [dict(r, text=self.edit["after"]) if r["id"] == "R34" else r
                    for r in self.pack["draft"]["scenes"]]
        self.assertEqual(pack["draft"]["scenes"], expected)
        queue = story.read(folder / "queue.json")
        self.assertEqual(queue["changed"], ["R34"])
        self.assertEqual(queue["stages"][-3:-1], [["line_editor"], ["final_reader"]])
        for name in ("structure.json", "blind/listener.json", "checker.json", "hook.json", "maps"):
            self.assertFalse((folder / name).exists())
        with self.assertRaises(ValueError):
            line_editor.plan(self.dest)
        dest_map = reviews(self.dest)
        with self.assertRaises(ValueError):
            line_editor.finish(self.dest, self.report)
        with self.assertRaises(ValueError):
            story.release(self.dest, pack)
        final = dict(line_editor.plan(self.dest), checked=list(self.rows), kept=self.report["kept"])
        write(path, final)
        self.cli("accept", self.dest, path)
        self.assertEqual(story.read(dest_map / "line-edit.json"), final)
        self.assertEqual(line_editor.finish(self.dest, final), dest_map / "line-edit.json")
        with self.assertRaisesRegex(ValueError, "новому читателю"):
            story.release(self.dest, pack)
        directory = self.root / "session"
        reader_report = self.prepare_reading(self.dest, directory)
        write(directory / "critic.json", reader_report)
        md = final_reader.run("report", self.dest, directory)
        self.assertIn("авторская формулировка", md.read_text(encoding="utf8"))
        with contextlib.redirect_stdout(io.StringIO()):
            story.release(self.dest, pack)
        ready = self.dest / "ready" / rev
        self.assertEqual((ready / "final-reader.md").read_bytes(), md.read_bytes())
        self.assertEqual(story.read(ready / "final-reader.json")["critic"], reader_report)
        self.assertEqual(story.read(ready / "director.json")["line_edit"], digest(final))
        self.assertEqual(story.read(ready / "line-edit.json"), final)
        self.assertEqual((ready / "voice.txt").read_text(encoding="utf8"), "\n\n".join(story.spoken(pack)))
        report = (ready / "line-edit.md").read_text(encoding="utf8")
        for text in (self.edit["before"], self.edit["after"], self.edit["context"], "свой собственный"):
            self.assertIn(text, report)
        annotation = story.read(ANNOTATIONS)
        annotation.update(revision=rev, structure=story.read(ready / "director.json")["structure"])
        notes = lab.analyze(self.dest, annotation)["notes"]
        self.assertEqual([n["line_id"] for n in notes if n["agent"] == "Независимый читатель"], ["R1"])
        self.assertEqual([n["line_id"] for n in notes if n["agent"] == "Редактор речи"], ["R34", "R18"])
        write(ready / "line-edit.json", dict(final, revision="old"))
        with self.assertRaises(ValueError):
            lab.analyze(self.dest, annotation)
        write(ready / "line-edit.json", final)
        revised = dict(final, kept=[dict(final["kept"][0], reason="Другая оценка.")])
        write(dest_map / "line-edit.json", revised)
        # Проверка свежести должна сработать до попытки открыть аудиофайл.
        with self.assertRaises(ValueError):
            story.recording(self.dest, pack, self.root / "missing.mp3", "take")

    def prepare_reading(self, project, d):
        final_reader.run("prepare", project, d)
        self.assertEqual({p.name for p in d.iterdir()}, {"first.txt", "READ.md"})
        with self.assertRaises((ValueError, OSError)):
            final_reader.run("next", project, d)
        (d / "first-reaction.txt").write_text("Ожидание", encoding="utf8")
        final_reader.run("next", project, d)
        self.assertFalse((d / "CRITERIA.md").exists())
        self.assertFalse((d / "template.json").exists())
        first = dict(retelling="Пересказ", payoff="Ответ", meaning="Что изменилось")
        write(d / "listener.json", first)
        final_reader.run("criteria", project, d)
        report = story.read(d / "template.json")
        report.update(overall="Оценка", middle="Переход", ending_test="Остановиться раньше",
                      keep="Сохранить", decision="Оставить", verdict="pass")
        for item in report["criteria"]:
            item.update(score=8, quote=self.rows["R1"], evidence="Тест")
        report["proposals"] = [dict(position=1, before=self.rows["R1"], after="",
                                    reason="Проверка", cost="Потеря", priority="optional")]
        return report

    def test_fresh_reading_is_sequential_and_never_edits_speech(self):
        d = self.root / "session"
        with self.assertRaises(ValueError):
            final_reader.run("prepare", self.project, d)
        line_editor.finish(self.project, self.report)
        with self.assertRaises(ValueError):
            final_reader.run("prepare", self.project, self.project / "leak")
        report = self.prepare_reading(self.project, d)
        write(d / "critic.json", report)
        for name in ("first.txt", "first-reaction.txt", "rest.txt", "listener.json", "lines.json"):
            path = d / name
            original = path.read_bytes()
            path.write_bytes(b"{}")
            with self.assertRaises(ValueError):
                final_reader.run("report", self.project, d)
            path.write_bytes(original)
        edit = report["proposals"][0]
        for change in [dict(position=2), dict(before="Чужая речь"), dict(cost=""),
                       dict(priority="essential"), dict(after=edit["before"])]:
            write(d / "critic.json", dict(report, proposals=[dict(edit, **change)]))
            with self.assertRaises(ValueError):
                final_reader.run("report", self.project, d)
        self.assertFalse((self.map / "final-reader.json").exists())
        report.update(verdict="revise", proposals=[dict(edit, priority="essential")])
        write(d / "critic.json", report)
        result = final_reader.run("report", self.project, d)
        self.assertIn("Нужна доработка", result.read_text(encoding="utf8"))
        with self.assertRaisesRegex(ValueError, "запросил доработку"):
            story.release(self.project, self.pack)
        self.assertEqual(story.load_pack(self.project), self.pack)
        self.assertFalse((self.project / "ready").exists())

    def test_fresh_reading_without_proposals_and_stale_reports(self):
        d = self.root / "session"
        line_editor.finish(self.project, self.report)
        report = dict(self.prepare_reading(self.project, d), proposals=[])
        write(d / "critic.json", report)
        md = final_reader.run("report", self.project, d)
        self.assertIn("Правок нет", md.read_text(encoding="utf8"))
        data = story.read(md.with_suffix(".json"))
        for field in ("revision", "map", "line_edit"):
            write(md.with_suffix(".json"), dict(data, **{field: "old"}))
            with self.assertRaises(ValueError):
                story.release(self.project, self.pack)
        write(md.with_suffix(".json"), data)
        with contextlib.redirect_stdout(io.StringIO()):
            story.release(self.project, self.pack)
        write(self.project / "ready" / self.rev / "final-reader.json", {})
        with self.assertRaisesRegex(ValueError, "независимое чтение"):
            story.recording(self.project, self.pack, self.root / "missing.mp3", "take")

    def test_repeat_edits_in_reverse_order_and_check_layers_once(self):
        first = dict(self.report, edits=[self.edit])
        with contextlib.redirect_stdout(io.StringIO()):
            line_editor.finish(self.project, first, self.dest)
        reviews(self.dest)
        before = self.edit["after"]
        next_edit = dict(self.edit, before=before, after=before.replace("этот лист", "лист"))
        second = dict(line_editor.plan(self.dest), checked=list(self.rows), kept=self.report["kept"],
                      edits=[next_edit])
        shorter = self.root / "shorter"
        with contextlib.redirect_stdout(io.StringIO()):
            queue = line_editor.finish(self.dest, second, shorter)
        self.assertEqual(story.read(queue)["changed"], ["R34"])
        pack = story.load_pack(shorter)
        self.assertEqual(pack["brief"]["attention_pass"]["line_reviews"], [first, second])
        mapped = reviews(shorter)
        self.assertEqual(line_editor.plan(shorter)["revision"], story.revision(pack))
        layers = story.read(mapped / "layers.json")
        write(mapped / "layers.json", dict(layers, checked={}))
        with self.assertRaises(ValueError):
            line_editor.plan(shorter)

    def test_simultaneous_changes_to_text_and_history(self):
        with contextlib.redirect_stdout(io.StringIO()):
            line_editor.finish(self.project, dict(self.report, edits=[self.edit]), self.dest)
        pack = story.load_pack(self.dest)
        row = next(r for r in pack["draft"]["scenes"] if r["id"] == "R34")
        row["text"] = row["text"].replace("записал", "спел")
        pack["brief"]["attention_pass"]["line_reviews"][0]["edits"][0]["after"] = row["text"]
        with self.assertRaises(ValueError), contextlib.redirect_stdout(io.StringIO()):
            story.freeze(self.dest, pack)

    def test_archive_release_stays_unchanged(self):
        pack = story.load_pack(self.archive)
        ready = self.archive / "ready" / story.revision(pack)
        original = (ready / "director.json").read_bytes()
        with self.assertRaises(ValueError):
            line_editor.plan(self.archive)
        with contextlib.redirect_stdout(io.StringIO()):
            story.release(self.archive, pack)
        self.assertEqual((ready / "director.json").read_bytes(), original)
        self.assertFalse(list(self.archive.rglob("line-edit.*")))

    def test_older_attention_pass_without_line_editor(self):
        del self.pack["brief"]["attention_pass"]["fresh_review_required"]
        del self.pack["brief"]["attention_pass"]["line_edit_required"]
        write(self.project / "brief.json", self.pack["brief"])
        with contextlib.redirect_stdout(io.StringIO()):
            story.freeze(self.project, self.pack)
        reviews(self.project)
        prior = dict(line_editor.plan(self.project), checked=list(self.rows), kept=self.report["kept"])
        with self.assertRaises(ValueError):
            line_editor.finish(self.project, prior)
        with contextlib.redirect_stdout(io.StringIO()):
            story.release(self.project, self.pack)
        ready = self.project / "ready" / story.revision(self.pack)
        self.assertNotIn("line_edit", story.read(ready / "director.json"))
        self.assertFalse((ready / "line-edit.json").exists())

    def test_older_line_edit_before_final_reader(self):
        del self.pack["brief"]["attention_pass"]["fresh_review_required"]
        write(self.project / "brief.json", self.pack["brief"])
        with contextlib.redirect_stdout(io.StringIO()):
            story.freeze(self.project, self.pack)
        reviews(self.project)
        prior = dict(line_editor.plan(self.project), checked=list(self.rows), kept=self.report["kept"])
        line_editor.finish(self.project, prior)
        with contextlib.redirect_stdout(io.StringIO()):
            story.release(self.project, self.pack)
        ready = self.project / "ready" / story.revision(self.pack)
        self.assertNotIn("final_reader", story.read(ready / "director.json"))
        self.assertFalse((ready / "final-reader.json").exists())


if __name__ == "__main__":
    unittest.main()
