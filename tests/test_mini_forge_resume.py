"""Mini Forge RESUME, and starting up in apps without objc_util.

Role: check · Part of: tests
"""

import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

source = Path(__file__).resolve().parents[1] / "mini_forge.py"
spec = importlib.util.spec_from_file_location("mini_forge_resume_candidate", source)
mf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mf)

SAVED = mf.BUNDLE_FILE

# These tests also run inside Pythonista, so hide its real objc_util.
NO_OBJC = mock.patch.dict(sys.modules, {"objc_util": None})


def write(path, body, pin=""):
    return "WRITE %s\n%sBEGIN_BODY\n%s\nEND_BODY" % (path, pin, body)


def fix(old, new, path=SAVED):
    return ("REPLACE %s\nBEGIN_OLD\n%s\nEND_OLD\nBEGIN_NEW\n%s\nEND_NEW"
            % (path, old, new))


def bundle(*ops):
    return "\n\n".join(ops)


COUNT = ("from pathlib import Path\np = Path('count.txt')\n"
         "p.write_text((p.read_text() if p.exists() else '') + 'x')")


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()

    def tearDown(self):
        mf.evict_project_modules(self.root)
        self._tmp.cleanup()

    def go(self, *ops):
        return mf.run_bundle(bundle(*ops), root=self.root)

    def read(self, name):
        return (self.root / name).read_text(encoding="utf-8")

    def assertForgotten(self):
        self.assertFalse((self.root / SAVED).exists())
        self.assertFalse((self.root / mf.RESUME_FILE).exists())


class Resume(Base):
    def failing_run(self):
        """Step 1 writes, 2 counts, 3 fails, 4 writes."""
        return self.go(write("a.py", "A = 1"), write("count.py", COUNT),
                       "RUN count.py", write("test.py", "raise SystemExit(1)"),
                       "RUN test.py", write("b.py", "B = 1"))

    def test_failed_run_carries_on_without_repeating(self):
        packet = self.failing_run()
        self.assertIn("Resume: fix step 5", packet)
        self.assertIn("RESUME carries on at step 5.", packet)
        packet = self.go(fix("raise SystemExit(1)", "print('fine')", "test.py"), "RESUME")
        self.assertIn("Status: APPLIED\nResumed: step 5 of 6", packet)
        self.assertIn("F1. APPLIED | REPLACE | test.py", packet)
        self.assertIn("5. APPLIED | RUN | test.py", packet)
        self.assertIn("6. APPLIED | WRITE | b.py", packet)
        self.assertNotIn("\n1. APPLIED", packet)
        self.assertEqual(self.read("count.txt"), "x")
        self.assertForgotten()

    def test_undo_after_resume_covers_bundle_and_fix(self):
        (self.root / "a.py").write_text("OLD = 1\n")
        self.failing_run()
        self.go(fix("raise SystemExit(1)", "print('fine')", "test.py"), "RESUME")
        self.assertIn("Status: APPLIED", self.go("UNDO"))
        self.assertEqual(self.read("a.py"), "OLD = 1\n")
        for name in ("b.py", "test.py", "count.py"):
            self.assertFalse((self.root / name).exists(), name)

    def test_undo_does_not_reach_an_unrelated_bundle(self):
        self.go(write("before.py", "X = 1"))
        self.go("WRITE c.py\nBEGIN_BODY\nC = (\nEND_BODY")
        packet = self.go(fix("C = (", "C = 1"), "RESUME")
        self.assertIn("Status: APPLIED", packet)
        self.go("UNDO")
        self.assertFalse((self.root / "c.py").exists())
        self.assertTrue((self.root / "before.py").exists())

    def test_parse_failure_is_repaired_in_the_saved_bundle(self):
        packet = self.go(write("a.py", "A = 1"), "WRIET b.py\nBEGIN_BODY\nB = 1\nEND_BODY")
        self.assertIn("FAILED_PARSE", packet)
        self.assertIn("Resume: nothing ran.", packet)
        packet = self.go(fix("WRIET", "WRITE"), "RESUME")
        self.assertIn("Resumed: step 1 of 2", packet)
        self.assertEqual(self.read("b.py"), "B = 1\n")
        self.assertForgotten()

    def test_rolled_back_edits_start_again(self):
        packet = self.go(write("a.py", "A = 1"), write("b.py", "B = ("), write("c.py", "C = 1"))
        self.assertIn("fix step 2", packet)
        self.assertIn("at step 1 because earlier edits were rolled back", packet)
        packet = self.go(fix("B = (", "B = 1"), "RESUME")
        self.assertIn("Status: APPLIED", packet)
        self.assertEqual([self.read(n) for n in ("a.py", "b.py", "c.py")],
                         ["A = 1\n", "B = 1\n", "C = 1\n"])

    def test_resume_can_fail_again_further_on(self):
        self.go(write("one.py", "raise ValueError('one')"), "RUN one.py",
                write("two.py", "raise ValueError('two')"), "RUN two.py", write("z.py", "Z = 1"))
        packet = self.go(fix("raise ValueError('one')", "pass", "one.py"), "RESUME")
        self.assertIn("Status: FAILED", packet)
        self.assertIn("fix step 4", packet)
        packet = self.go(fix("raise ValueError('two')", "pass", "two.py"), "RESUME")
        self.assertIn("Status: APPLIED\nResumed: step 4 of 5", packet)
        self.go("UNDO")
        for name in ("one.py", "two.py", "z.py"):
            self.assertFalse((self.root / name).exists(), name)

    def test_failed_fix_changes_nothing_and_can_be_sent_again(self):
        self.failing_run()
        saved = self.read(SAVED)
        packet = self.go(fix("not there", "x", "test.py"), "RESUME")
        self.assertIn("SKIPPED | RESUME", packet)
        self.assertEqual(self.read(SAVED), saved)
        packet = self.go(fix("raise SystemExit(1)", "pass", "test.py"), "RESUME")
        self.assertIn("Status: APPLIED", packet)

    def test_a_bundle_that_edits_the_saved_one_never_replaces_it(self):
        self.failing_run()
        saved = self.read(SAVED)
        self.go(fix("not there", "x"))
        self.assertEqual(self.read(SAVED), saved)
        self.go(fix("not there", "x"), "RESUME", "MAP .")
        self.assertEqual(self.read(SAVED), saved)

    def test_a_good_bundle_in_between_keeps_the_saved_one(self):
        self.failing_run()
        self.go(write("test.py", "pass"))
        self.assertIn("Status: APPLIED\nResumed: step 5", self.go("RESUME"))

    def test_finished_steps_must_not_change(self):
        self.failing_run()
        packet = self.go(fix("A = 1", "A = 2"), "RESUME")
        self.assertIn("must stay unchanged", packet)
        self.assertEqual(self.read("a.py"), "A = 1\n")
        packet = self.go(fix("A = 2", "A = 1"), fix("raise SystemExit(1)", "pass", "test.py"), "RESUME")
        self.assertIn("Status: APPLIED", packet)

    def test_pins_still_mean_before_the_bundle(self):
        (self.root / "a.py").write_text("A = 1\n")
        pin = "IF_VERSION: %s\n" % mf.file_version(self.root / "a.py")
        ops = (write("a.py", "A = 2", pin), write("t.py", "raise SystemExit(1)"),
               "RUN t.py", write("a.py", "A = 3", pin))
        self.go(*ops)
        packet = self.go(fix("raise SystemExit(1)", "pass", "t.py"), "RESUME")
        self.assertIn("Status: APPLIED", packet)
        self.assertEqual(self.read("a.py"), "A = 3\n")

    def test_pin_refuses_a_hand_edit_made_in_between(self):
        (self.root / "a.py").write_text("A = 1\n")
        pin = "IF_VERSION: %s\n" % mf.file_version(self.root / "a.py")
        self.go(write("a.py", "A = 2", pin), write("t.py", "raise SystemExit(1)"),
                "RUN t.py", write("a.py", "A = 3", pin))
        (self.root / "a.py").write_text("A = 'by hand'\n")
        packet = self.go(fix("raise SystemExit(1)", "pass", "t.py"), "RESUME")
        self.assertIn("Stale version", packet)
        self.assertEqual(self.read("a.py"), "A = 'by hand'\n")

    def test_nothing_to_resume_runs_nothing(self):
        packet = self.go(write("a.py", "A = 1"), "RESUME")
        self.assertIn("Nothing to resume", packet)
        self.assertFalse((self.root / "a.py").exists())

    def test_failed_reads_and_stray_text_are_not_saved(self):
        self.assertNotIn("Resume:", self.go("READ missing.py", write("a.py", "A = 1")))
        self.assertNotIn("Resume:", self.go("Dear all, the lesson is at five."))
        self.assertForgotten()

    def test_state_is_protected_and_the_bundle_is_readable(self):
        self.assertIn("Protected file", self.go(write(mf.RESUME_FILE, "{}")))
        self.failing_run()
        self.assertIn("raise SystemExit(1)", self.go("READ " + SAVED))

    def test_resume_position(self):
        self.assertIn("RESUME must be the last", self.go("RESUME", "MAP ."))
        self.assertIn("takes no argument", self.go("RESUME now"))


class Hosts(Base):
    def test_ios_app_without_objc_util_uses_the_clipboard(self):
        board = ["MAP ."]
        shown = io.StringIO()
        with mock.patch.object(mf, "system_clipboard",
                               return_value=(lambda: board[0], lambda text: board.__setitem__(0, text))), \
                mock.patch.object(mf, "default_root", return_value=self.root), \
                mock.patch.object(mf.sys, "stdin", None), contextlib.redirect_stdout(shown):
            mf.main()
        self.assertIn("Status: APPLIED", board[0])
        self.assertIn(board[0], shown.getvalue())

    def test_root_is_documents_on_ios_even_from_a_subfolder(self):
        folder = self.root / "Documents" / "tools"
        folder.mkdir(parents=True)
        with NO_OBJC, mock.patch.dict(
                mf.__dict__, {"__file__": "/.nofollow" + str(folder / "mini_forge.py")}):
            self.assertEqual(mf.default_root(on_ios=True), self.root / "Documents")
            self.assertEqual(mf.default_root(), folder)

    def test_a_notebook_cell_has_no_file(self):
        with mock.patch.dict(mf.__dict__):
            del mf.__dict__["__file__"]
            self.assertEqual(mf.this_file().name, "mini_forge.py")

    def test_desktop_keeps_standard_input(self):
        with NO_OBJC, mock.patch.object(mf.sys, "platform", "linux"):
            self.assertIsNone(mf.system_clipboard())


if __name__ == "__main__":
    unittest.main()
