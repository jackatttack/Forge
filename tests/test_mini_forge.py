import json
import sys
import tempfile
import unittest
from pathlib import Path
import importlib.util

source = Path(__file__).resolve().parents[1] / "mini_forge.py"
spec = importlib.util.spec_from_file_location("mini_forge_candidate", source)
mini_forge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mini_forge)


class TestMiniForge(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        mini_forge.evict_project_modules(self.root.resolve())
        self._tmp.cleanup()

    def run_b(self, text, root=None):
        return mini_forge.run_bundle(text, root=root or self.root)

    # --- Parsing & Validation ---
    def test_empty_bundle(self):
        p = self.run_b("# just a comment\nENV: pythonista\n\n")
        self.assertIn("Status: EMPTY", p)

    def test_unknown_op_rejected_before_run(self):
        p = self.run_b("REPALCE a.py\n\nWRITE b.py\nBEGIN_BODY\nx = 1\nEND_BODY")
        self.assertIn("Status: FAILED_PARSE", p)
        self.assertIn("Unknown op: REPALCE", p)
        self.assertFalse((self.root / "b.py").exists())

    def test_a_dry_run_is_refused_not_run(self):
        change = "WRITE b.py\nBEGIN_BODY\nx = 1\nEND_BODY"
        for top in ("DRYRUN\n", "ENV: pythonista\nDRYRUN\n", "ENV: pythonista DRYRUN\n",
                    "# DRYRUN\n", "ENV: dry-run\n"):
            self.assertIn("Status: FAILED_PARSE", self.run_b(top + change), top)
            self.assertFalse((self.root / "b.py").exists())

    def test_unknown_and_duplicate_directive(self):
        p1 = self.run_b("WRITE a.py\nIF_VERSOIN: 1234\nBEGIN_BODY\nx = 1\nEND_BODY")
        self.assertIn("Unknown directive IF_VERSOIN", p1)
        p2 = self.run_b("MAP .\nDEPTH: 1\nDEPTH: 2")
        self.assertIn("Duplicate directive DEPTH", p2)

    def test_unknown_and_duplicate_blocks(self):
        p1 = self.run_b("MAP .\nBEGIN_BODY\nhi\nEND_BODY")
        self.assertIn("Unknown block BEGIN_BODY", p1)
        p2 = self.run_b("WRITE a.py\nBEGIN_BODY\na\nEND_BODY\nBEGIN_BODY\nb\nEND_BODY")
        self.assertIn("Duplicate block BEGIN_BODY", p2)

    def test_missing_required_args_and_blocks(self):
        self.assertIn("WRITE requires a path", self.run_b("WRITE\nBEGIN_BODY\nx=1\nEND_BODY"))
        self.assertIn("WRITE needs BEGIN_BODY", self.run_b("WRITE a.py"))
        self.assertIn("REPLACE path::target needs only BEGIN_BODY", self.run_b("REPLACE a.py::f\nBEGIN_OLD\nx\nEND_OLD\nBEGIN_NEW\ny\nEND_NEW"))
        self.assertIn("REPLACE needs BEGIN_OLD and BEGIN_NEW", self.run_b("REPLACE a.py\nBEGIN_BODY\nx\nEND_BODY"))
        self.assertIn("INSERT needs path::target or ANCHOR:", self.run_b("INSERT a.py\nBEGIN_BODY\nx\nEND_BODY"))
        self.assertIn("SEARCH query cannot be empty", self.run_b('SEARCH . FOR ""'))
        self.assertIn("Unclosed BEGIN_BODY", self.run_b("WRITE a.py\nBEGIN_BODY\nx = 1"))

    # --- BOOT & Path Confinement ---
    def test_boot_returns_doc_runtime_and_map(self):
        (self.root / "hello.py").write_text("x = 1\n")
        p = self.run_b("BOOT")
        self.assertIn("Status: APPLIED", p)
        self.assertIn("## OPERATIONS (12)", p)
        self.assertIn("## RUNTIME", p)
        self.assertIn("hello.py", p)

    def test_path_confinement_and_undo_protection(self):
        self.assertIn("Path escapes root", self.run_b("WRITE ../bad.py\nBEGIN_BODY\nx=1\nEND_BODY"))
        self.assertIn("Path escapes root", self.run_b("READ ../bad.py"))
        self.assertIn("Protected file", self.run_b(f"WRITE {mini_forge.UNDO_FILE}\nBEGIN_BODY\n{{}}\nEND_BODY"))
        self.assertIn("Protected file", self.run_b(f"DELETE {mini_forge.UNDO_FILE}"))

    # --- AST Targeting, Auto-Indent, Literal Indent ---
    def test_ast_replace_insert_and_decorators(self):
        self.run_b("WRITE app.py\nBEGIN_BODY\nclass C:\n    @staticmethod\n    def f():\n        return 1\nEND_BODY")
        p = self.run_b(
            "INSERT app.py::C.f\nPOSITION: before\nBEGIN_BODY\nTAG = 7\n\nEND_BODY\n\n"
            "REPLACE app.py::C.f\nBEGIN_BODY\n@staticmethod\ndef f():\n    return C.TAG\nEND_BODY\n\n"
            "READ app.py::C.f"
        )
        self.assertIn("Status: APPLIED", p)
        src = (self.root / "app.py").read_text()
        self.assertIn("    TAG = 7\n\n    @staticmethod\n    def f():\n        return C.TAG", src)

    def test_duplicate_ast_target_rejected(self):
        (self.root / "dup.py").write_text("def f():\n    return 1\ndef f():\n    return 2\n")
        p = self.run_b("READ dup.py::f")
        self.assertIn("Ambiguous target f: 2 matches", p)

    def test_indent_literal_preserves_multiline_string(self):
        self.run_b("WRITE v.py\nBEGIN_BODY\nclass V:\n    def html(self):\n        return ''\nEND_BODY")
        p = self.run_b(
            "REPLACE v.py::V.html\nINDENT: literal\nBEGIN_BODY\n    def html(self):\n        return '''a\ncol0'''\nEND_BODY"
        )
        self.assertIn("Status: APPLIED", p)
        self.assertIn("'''a\ncol0'''", (self.root / "v.py").read_text())

    # --- Version Pinning, Rollback, Undo ---
    def test_if_version_multi_edit_and_stale_rejection(self):
        self.run_b("WRITE m.py\nIF_VERSION: missing\nBEGIN_BODY\ndef a(): return 1\ndef b(): return 2\nEND_BODY")
        v = mini_forge.file_version(self.root / "m.py")
        p_ok = self.run_b(
            f"REPLACE m.py::a\nIF_VERSION: {v}\nBEGIN_BODY\ndef a(): return 10\nEND_BODY\n\n"
            f"REPLACE m.py::b\nIF_VERSION: {v}\nBEGIN_BODY\ndef b(): return 20\nEND_BODY"
        )
        self.assertIn("Status: APPLIED", p_ok)
        p_stale = self.run_b(f"REPLACE m.py::a\nIF_VERSION: {v}\nBEGIN_BODY\ndef a(): return 0\nEND_BODY")
        self.assertIn("Stale version", p_stale)

    def test_mutation_rollback_and_undo_redo(self):
        self.run_b("WRITE x.py\nBEGIN_BODY\nv = 1\nEND_BODY")
        p_fail = self.run_b("WRITE x.py\nBEGIN_BODY\nv = 2\nEND_BODY\n\nDELETE missing.py")
        self.assertIn("Rollback: restored 1 file(s)", p_fail)
        self.assertEqual((self.root / "x.py").read_text(), "v = 1\n")

        self.run_b("WRITE x.py\nBEGIN_BODY\nv = 3\nEND_BODY")
        undo_data = json.loads((self.root / mini_forge.UNDO_FILE).read_text())
        self.assertTrue(all(not Path(k).is_absolute() for k in undo_data))
        self.run_b("UNDO")
        self.assertEqual((self.root / "x.py").read_text(), "v = 1\n")
        self.run_b("UNDO")
        self.assertEqual((self.root / "x.py").read_text(), "v = 3\n")

    def test_undo_save_failure_sets_failed_status(self):
        orig = mini_forge.atomic_write
        calls = {"n": 0}

        def flaky(path, text):
            calls["n"] += 1
            if path.name == mini_forge.UNDO_FILE:
                raise OSError("read-only")
            return orig(path, text)

        mini_forge.atomic_write = flaky
        try:
            p = self.run_b("WRITE ok.py\nBEGIN_BODY\nx = 1\nEND_BODY")
            self.assertIn("Status: FAILED", p)
            self.assertIn("Undo save FAILED: read-only", p)
        finally:
            mini_forge.atomic_write = orig

    # --- RUN Isolation, Failure Priority, Output Caps, SEARCH ---
    def test_run_sibling_import_and_reload(self):
        sys.modules.pop("h", None)
        self.run_b("WRITE p/h.py\nBEGIN_BODY\nV = 'v1'\nEND_BODY\n\nWRITE p/m.py\nBEGIN_BODY\nimport h\nprint(h.V)\nEND_BODY")
        self.assertIn("v1", self.run_b("RUN p/m.py"))
        self.run_b("WRITE p/h.py\nBEGIN_BODY\nV = 'v2'\nEND_BODY")
        self.assertIn("v2", self.run_b("RUN p/m.py"))

    def test_failed_run_prioritised_over_large_read_and_obeys_absolute_cap(self):
        (self.root / "big.py").write_text("\n".join(f"line_{i} = {i}" for i in range(200)) + "\n")
        (self.root / "boom.py").write_text("print('noise ' * 500)\nraise ValueError('key_failure')\n")
        old_pkt, old_run = mini_forge.MAX_PACKET_CHARS, mini_forge.MAX_RUN_CHARS
        mini_forge.MAX_PACKET_CHARS, mini_forge.MAX_RUN_CHARS = 700, 1000
        try:
            p = self.run_b("READ big.py\n\nRUN boom.py\n\nDELETE big.py")
            self.assertIn("Status: FAILED", p)
            self.assertIn("3. SKIPPED | DELETE | big.py", p)
            self.assertIn("ValueError: key_failure", p)
            self.assertLessEqual(len(p), 700)
        finally:
            mini_forge.MAX_PACKET_CHARS, mini_forge.MAX_RUN_CHARS = old_pkt, old_run

    def test_search_inside_dot_workspace(self):
        dot_root = self.root / ".dotspace"
        (dot_root / "pkg").mkdir(parents=True)
        (dot_root / "pkg/a.py").write_text("target = 99\n")
        p = self.run_b("SEARCH . FOR target", root=dot_root)
        self.assertIn("pkg/a.py:1: target = 99", p)

    def test_open_tab_sync_and_guards(self):
        f = self.root / "tabbed.py"
        f.write_text("x = '👋'\n", encoding="utf-8")
        tabs = {f.resolve(): "x = '👋'\n"}

        def fake_tab_action(path, mode, text=None):
            if not mini_forge.PYTHONISTA_EDITOR_SYNC:
                return None
            key = path.resolve()
            if key not in tabs:
                return None
            if mode == "read":
                return tabs[key]
            if mode == "sync":
                tabs[key] = text if text else "\n"
                return True
            return None

        orig = mini_forge._tab_action
        mini_forge._tab_action = fake_tab_action
        try:
            # Clean tab: edit succeeds and syncs open tab
            p_ok = self.run_b("WRITE tabbed.py\nBEGIN_BODY\nx = '🎛️'\nEND_BODY")
            self.assertIn("Status: APPLIED", p_ok)
            self.assertEqual(tabs[f.resolve()], "x = '🎛️'\n")

            # Write-then-delete in the same bundle cannot bypass open-tab delete guard
            p_wdel = self.run_b("WRITE tabbed.py\nBEGIN_BODY\nx = 'temp'\nEND_BODY\n\nDELETE tabbed.py")
            self.assertIn("Close open tab before deleting", p_wdel)
            self.assertIn("Rollback: restored 1 file(s)", p_wdel)
            self.assertEqual(f.read_text(encoding="utf-8"), "x = '🎛️'\n")

            # Empty file on disk ("") matches single newline ("\n") in editor buffer
            f.write_text("", encoding="utf-8")
            tabs[f.resolve()] = "\n"
            p_empty = self.run_b("WRITE tabbed.py\nBEGIN_BODY\nx = 'after_empty'\nEND_BODY")
            self.assertIn("Status: APPLIED", p_empty)
            self.assertEqual(tabs[f.resolve()], "x = 'after_empty'\n")

            # UNDO refuses to delete a newly created file that is open in a tab
            new_f = self.root / "created.py"
            self.assertIn("Status: APPLIED", self.run_b("WRITE created.py\nBEGIN_BODY\nv = 1\nEND_BODY"))
            tabs[new_f.resolve()] = "v = 1\n"
            p_undo = self.run_b("UNDO")
            self.assertIn("Close open tab before deleting: created.py", p_undo)
            self.assertTrue(new_f.exists())

            # Dirty tab (differs from disk) refuses WRITE
            tabs[f.resolve()] = "x = 'unsaved manual edit'\n"
            p_dirty = self.run_b("WRITE tabbed.py\nBEGIN_BODY\nx = 'overwrite'\nEND_BODY")
            self.assertIn("Open tab has unsaved changes", p_dirty)

            # Disabling PYTHONISTA_EDITOR_SYNC bypasses tab hooks cleanly
            mini_forge.PYTHONISTA_EDITOR_SYNC = False
            try:
                p_off = self.run_b("WRITE tabbed.py\nBEGIN_BODY\nx = 'sync_off'\nEND_BODY")
                self.assertIn("Status: APPLIED", p_off)
                self.assertEqual(f.read_text(encoding="utf-8"), "x = 'sync_off'\n")
            finally:
                mini_forge.PYTHONISTA_EDITOR_SYNC = True
        finally:
            mini_forge._tab_action = orig

    def test_rc2_boot_version_and_sync_status(self):
        p = self.run_b("BOOT")
        self.assertIn(f"Version: {mini_forge.VERSION}", p)
        self.assertIn("EditorSync: on", p)

    def test_rc2_undo_rejects_manual_edit_after_run(self):
        self.run_b("WRITE work.py\nBEGIN_BODY\nv = 1\nEND_BODY")
        self.run_b("WRITE work.py\nBEGIN_BODY\nv = 2\nEND_BODY")
        # Simulate manual edit after Mini Forge run
        (self.root / "work.py").write_text("v = 999  # manual work\n", encoding="utf-8")
        p = self.run_b("UNDO")
        self.assertIn("Status: FAILED", p)
        self.assertIn("Cannot undo work.py: file changed since last run", p)
        self.assertEqual((self.root / "work.py").read_text(encoding="utf-8"), "v = 999  # manual work\n")

    def test_rc2_run_restores_interpreter_state_if_eviction_fails(self):
        (self.root / "s.py").write_text("print('hi')\n", encoding="utf-8")
        orig_evict = mini_forge.evict_project_modules
        old_argv, old_path = list(sys.argv), list(sys.path)
        mini_forge.evict_project_modules = lambda r: (_ for _ in ()).throw(RuntimeError("evict boom"))
        try:
            p = self.run_b("RUN s.py\nARGS: --foo bar")
            self.assertIn("Status: FAILED", p)
            self.assertIn("evict boom", p)
            self.assertEqual(sys.argv, old_argv)
            self.assertEqual(sys.path, old_path)
        finally:
            mini_forge.evict_project_modules = orig_evict

    def test_rc2_rollback_respects_dirty_open_tab(self):
        f = self.root / "rb.py"
        f.write_text("v = 1\n", encoding="utf-8")
        tabs = {f.resolve(): "v = 1\n"}

        def fake_tab_action(path, mode, text=None):
            key = path.resolve()
            if key not in tabs:
                return None
            if mode == "read":
                return tabs[key]
            if mode == "sync":
                # Simulate a subsequent unsaved edit appearing before rollback
                tabs[key] = "v = 'unsaved_after_write'\n"
                return True
            return None

        orig = mini_forge._tab_action
        mini_forge._tab_action = fake_tab_action
        try:
            p = self.run_b("WRITE rb.py\nBEGIN_BODY\nv = 2\nEND_BODY\n\nDELETE missing.py")
            self.assertIn("Status: FAILED", p)
            self.assertIn("Rollback FAILED: Open tab has unsaved changes for rb.py", p)
        finally:
            mini_forge._tab_action = orig

    def test_rc3_parse_time_validation_and_col0_delimiters(self):
        self.assertIn("DEPTH must be a non-negative integer", self.run_b("MAP .\nDEPTH: banana"))
        self.assertIn("LIMIT must be a positive integer", self.run_b("SEARCH . FOR x\nLIMIT: 0"))
        self.assertIn("LINES must be start-end", self.run_b("READ a.py\nLINES: -1-5"))
        self.assertIn("LINES must be start-end", self.run_b("READ a.py\nLINES: 5-2"))
        self.assertIn("IF_VERSION must be", self.run_b("WRITE a.py\nIF_VERSION: nothex!\nBEGIN_BODY\nx=1\nEND_BODY"))
        self.assertIn("Invalid target syntax", self.run_b("READ a.py::123bad"))
        self.assertIn("READ cannot combine ::target with LINES:", self.run_b("READ a.py::f\nLINES: 1-2"))
        self.assertIn("INSERT body cannot be empty", self.run_b("INSERT a.py\nANCHOR: x\nBEGIN_BODY\nEND_BODY"))
        self.assertIn("SEARCH cannot specify both inline FOR and FOR:", self.run_b("SEARCH . FOR x\nFOR: y"))

        # Indented END_BODY inside body does not prematurely close block
        p = self.run_b("WRITE lit.txt\nBEGIN_BODY\n    END_BODY\nreal line\nEND_BODY")
        self.assertIn("Status: APPLIED", p)
        self.assertEqual((self.root / "lit.txt").read_text(encoding="utf-8"), "    END_BODY\nreal line\n")

    def test_rc3_site_packages_skipped_in_search_and_eviction(self):
        sp = self.root / "site-packages-3"
        sp.mkdir()
        mod_file = sp / "fake_installed_pkg.py"
        mod_file.write_text("SECRET_NEEDLE = 1\n", encoding="utf-8")

        # SEARCH skips site-packages-3
        p_search = self.run_b("SEARCH . FOR SECRET_NEEDLE")
        self.assertIn("(no hits)", p_search)

        # Module eviction does not evict modules inside site-packages-3
        fake_mod = type(sys)("fake_installed_pkg")
        fake_mod.__file__ = str(mod_file)
        sys.modules["fake_installed_pkg"] = fake_mod
        try:
            mini_forge.evict_project_modules(self.root.resolve())
            self.assertIn("fake_installed_pkg", sys.modules)
        finally:
            sys.modules.pop("fake_installed_pkg", None)

    def test_rc3_keyboard_interrupt_saves_undo_and_halts(self):
        (self.root / "ki.py").write_text("print('before interrupt')\nraise KeyboardInterrupt()\n", encoding="utf-8")
        p = self.run_b("WRITE kept.py\nBEGIN_BODY\nx = 1\nEND_BODY\n\nRUN ki.py\n\nWRITE skipped.py\nBEGIN_BODY\ny = 2\nEND_BODY")
        self.assertIn("Status: FAILED", p)
        self.assertIn("Interrupted by user", p)
        self.assertIn("before interrupt", p)
        self.assertIn("3. SKIPPED | WRITE | skipped.py", p)
        self.assertTrue((self.root / "kept.py").exists())
        self.assertTrue((self.root / mini_forge.UNDO_FILE).exists())

    def test_rc3_rolled_back_status_and_incompatible_undo_format(self):
        self.run_b("WRITE a.py\nBEGIN_BODY\nv = 1\nEND_BODY")
        p_rb = self.run_b("WRITE a.py\nBEGIN_BODY\nv = 2\nEND_BODY\n\nDELETE nope.py")
        self.assertIn("1. ROLLED_BACK | WRITE | a.py", p_rb)
        self.assertIn("Rollback: restored 1 file(s)", p_rb)

        # Old RC1 undo format is rejected cleanly
        (self.root / mini_forge.UNDO_FILE).write_text(json.dumps({"a.py": "v = 1\n"}), encoding="utf-8")
        p_old = self.run_b("UNDO")
        self.assertIn("Status: FAILED", p_old)
        self.assertIn("Incompatible undo entry for a.py", p_old)


if __name__ == "__main__":
    print("Testing:", source)
    print("Version:", mini_forge.VERSION)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestMiniForge)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)