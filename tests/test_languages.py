"""
Headless tests for language adapters (core/languages.py).

Role: check · Part of: forge/tests

A language adapter teaches Forge a file type beyond Python: a syntax gate
before writes and path::name targets. These tests use a fake language, so
they need no JavaScript engine. With no adapter, Forge must behave exactly
as before, and a broken adapter must never break an edit.
"""

import os
import shutil
import tempfile
import types
import unittest

from forge.core import languages
from forge.core.ast_tools import resolve_ast_target
from forge.core.config import normalise_config
from forge.core.file_safety import (
    CompileBlocked,
    checked_write,
    commit_edit,
    load_for_edit,
)


SOURCE = 'fn alpha\nclass Box\n  fn draw\nfn window.go\nfn dup\nfn dup\n'


def _item(name, kind, parent, number, start, end):
    return {'name': name, 'kind': kind, 'parent': parent,
            'start_line': number, 'end_line': number, 'start': start, 'end': end}


def fake_language(check_raises=False):
    """A tiny language: 'BROKEN' does not parse; 'fn x' and 'class X' lines
    are items, indented fn lines are members of the class above."""
    def check(text, path):
        if check_raises:
            raise RuntimeError('adapter broke')
        if 'BROKEN' in text:
            line = text[:text.index('BROKEN')].count('\n') + 1
            return {'line': line, 'column': 1, 'message': 'broken here'}
        return None

    def outline(text, path):
        items, offset, parent = [], 0, None
        for number, line in enumerate(text.split('\n'), 1):
            stripped = line.strip()
            indent = len(line) - len(line.lstrip())
            if stripped.startswith('class '):
                parent = stripped.split()[1]
                items.append(_item(parent, 'class', None, number, offset + indent, offset + len(line)))
            elif stripped.startswith('fn '):
                member = indent > 0
                items.append(_item(stripped.split()[1], 'method' if member else 'function',
                                   parent if member else None, number,
                                   offset + indent, offset + len(line)))
            offset += len(line) + 1
        return items

    return types.SimpleNamespace(
        NAME='Fake', EXTENSIONS=('.fake',), check=check, outline=outline)


class LanguageConfigTests(unittest.TestCase):

    def test_config_without_languages_still_normalises(self):
        """Existing configs predate this setting and must keep working."""
        self.assertEqual(normalise_config({'config_version': 1})['languages'], [])

    def test_dotted_names_are_accepted(self):
        merged = normalise_config({'config_version': 1,
                                   'languages': ['forge_local.languages.javascript']})
        self.assertEqual(merged['languages'], ['forge_local.languages.javascript'])

    def test_bad_settings_fail_clearly(self):
        for bad in ('forge_local.languages.javascript', ['not a module'], [3]):
            with self.assertRaises(ValueError):
                normalise_config({'config_version': 1, 'languages': bad})


class LanguageRunConfigTests(unittest.TestCase):

    def tearDown(self):
        languages.reset()

    def test_each_run_takes_its_languages_from_forge_json(self):
        import json

        from forge.standard import standard_environment

        home = tempfile.mkdtemp()
        try:
            with open(os.path.join(home, 'forge.json'), 'w', encoding='utf-8') as handle:
                json.dump({'config_version': 1, 'languages': ['no_such_language_module_xyz']}, handle)
            standard_environment(project_root=home, forge_home=home)
            self.assertIsNone(languages.for_path('a.js'))
            self.assertTrue(any('no_such_language_module_xyz' in line
                                for line in languages.problems()))
        finally:
            shutil.rmtree(home, ignore_errors=True)
class LanguageSeamTests(unittest.TestCase):

    def setUp(self):
        self.root = tempfile.mkdtemp()
        languages.configure([])
        languages.register(fake_language())

    def tearDown(self):
        languages.reset()
        shutil.rmtree(self.root, ignore_errors=True)

    def put(self, name, text):
        path = os.path.join(self.root, name)
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(text)
        return path

    def read(self, path):
        with open(path, encoding='utf-8') as handle:
            return handle.read()

    # -- the gate --

    def test_python_files_never_reach_an_adapter(self):
        self.assertIsNone(languages.for_path('a.py'))
        self.assertIsNotNone(languages.for_path('a.FAKE'))

    def test_new_breakage_is_refused_and_the_file_untouched(self):
        path = self.put('f.fake', 'fn alpha\n')
        with self.assertRaises(CompileBlocked) as caught:
            commit_edit(load_for_edit(path), 'fn alpha\nBROKEN\n')
        self.assertEqual(caught.exception.lineno, 2)
        self.assertIn('checked as Fake', caught.exception.msg)
        self.assertEqual(self.read(path), 'fn alpha\n')

    def test_a_file_already_broken_can_still_be_edited(self):
        path = self.put('f.fake', 'BROKEN\n')
        commit_edit(load_for_edit(path), 'BROKEN still\n')
        self.assertEqual(self.read(path), 'BROKEN still\n')

    def test_allow_broken_skips_the_gate(self):
        path = self.put('f.fake', 'fn alpha\n')
        commit_edit(load_for_edit(path), 'BROKEN\n', compile_python=False)
        self.assertEqual(self.read(path), 'BROKEN\n')

    def test_checked_write_refuses_before_writing(self):
        path = os.path.join(self.root, 'new.fake')
        with self.assertRaises(CompileBlocked):
            checked_write(path, 'BROKEN')
        self.assertFalse(os.path.exists(path))

    def test_no_adapter_means_no_gate(self):
        languages.reset()
        languages.configure([])
        path = self.put('f.fake', 'fn alpha\n')
        commit_edit(load_for_edit(path), 'BROKEN\n')
        self.assertEqual(self.read(path), 'BROKEN\n')

    def test_an_adapter_that_raises_is_reported_not_fatal(self):
        languages.reset()
        languages.configure([])
        languages.register(fake_language(check_raises=True))
        path = self.put('f.fake', 'fn alpha\n')
        commit_edit(load_for_edit(path), 'BROKEN\n')
        self.assertTrue(any('adapter broke' in line for line in languages.problems()))

    def test_an_unimportable_adapter_is_reported(self):
        languages.reset()
        languages.configure(['no_such_language_module_xyz'])
        self.assertIsNone(languages.for_path('a.fake'))
        self.assertTrue(any('no_such_language_module_xyz' in line
                            for line in languages.problems()))

    def test_write_preflight_refuses_an_unparseable_body(self):
        from forge.packages.core_ops.write import op as write_op

        def preflight(body, **directives):
            return write_op._preflight_compile_error(
                {'target': 'a.fake', 'directives': directives, 'body': body})

        self.assertIn('would not parse', preflight('BROKEN'))
        self.assertEqual(preflight('BROKEN', ALLOW_BROKEN='yes'), '')
        self.assertEqual(preflight('fn alpha'), '')

    # -- targets --

    def resolve(self, name):
        self.put('f.fake', SOURCE)
        return resolve_ast_target(self.root, 'f.fake::' + name)

    def span(self, found):
        return SOURCE[found['start_offset']:found['end_offset']]

    def test_a_top_level_target(self):
        found = self.resolve('alpha')
        self.assertTrue(found['ok'], found)
        self.assertEqual(self.span(found), 'fn alpha')
        self.assertEqual((found['start'], found['end'], found['kind']), (1, 1, 'function'))

    def test_a_member_and_a_whole_class(self):
        found = self.resolve('Box.draw')
        self.assertTrue(found['ok'], found)
        self.assertEqual((self.span(found), found['kind']), ('fn draw', 'method'))
        self.assertEqual(self.span(self.resolve('Box')), 'class Box')
        self.assertEqual(self.span(self.resolve('Box.*')), 'class Box')

    def test_a_dotted_top_level_name(self):
        found = self.resolve('window.go')
        self.assertTrue(found['ok'], found)
        self.assertEqual(self.span(found), 'fn window.go')

    def test_not_found_names_what_is_there(self):
        found = self.resolve('nothing')
        self.assertFalse(found['ok'])
        self.assertIn('alpha', found['error'])

    def test_an_ambiguous_target(self):
        found = self.resolve('dup')
        self.assertEqual(found.get('code'), 'FAILED_AMBIGUOUS')
        self.assertIn('lines 5, 6', found['error'])


class LanguageOutlineTests(unittest.TestCase):

    def setUp(self):
        self.root = tempfile.mkdtemp()
        languages.configure([])
        languages.register(fake_language())

    def tearDown(self):
        languages.reset()
        shutil.rmtree(self.root, ignore_errors=True)

    def put(self, name, text):
        path = os.path.join(self.root, name)
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(text)
        return path

    def test_read_targets_lists_language_items(self):
        from forge.core.ast_tools import list_targets

        self.put('f.fake', '// the first one\nfn alpha\nclass Box\n  fn draw\n')
        rows, error = list_targets(self.root, 'f.fake')
        self.assertIsNone(error)
        by_target = {row['target']: row for row in rows}
        self.assertIn('f.fake::alpha', by_target)
        self.assertEqual(by_target['f.fake::alpha']['doc'], 'the first one')
        self.assertEqual(by_target['f.fake::alpha']['range'], '[2]')
        self.assertIn('f.fake::Box.*', by_target)
        self.assertEqual(by_target['f.fake::Box.draw']['indent'], 1)

    def test_map_symbols_covers_language_files(self):
        from forge.core.symbol_index import render_symbol_index

        self.put('a.fake', 'fn alpha\nclass Box\n  fn draw\n')
        self.put('b.py', 'def beta():\n    pass\n')
        self.put('c.txt', 'not source\n')
        text = '\n'.join(render_symbol_index(self.root, 'here', set()))
        self.assertIn('python files: 1', text)
        self.assertIn('other source files: 1', text)
        self.assertIn('a.fake — classes: Box · functions: alpha', text)
        self.assertIn('b.py — functions: beta', text)
        self.assertNotIn('c.txt', text.split('Symbols:')[1])

    def test_map_qualified_symbols_are_opt_in(self):
        from forge.core.symbol_index import render_symbol_index

        adapter = fake_language()

        def embedded_outline(text, path):
            return [
                _item('run', 'function', 'script[1]', 1, 0, 3),
                _item('Board', 'class', 'script[1]', 1, 4, 9),
                _item('draw', 'method', 'script[1].Board', 1, 10, 14),
                _item('plain', 'function', None, 1, 15, 20),
            ]

        adapter.outline = embedded_outline
        languages.register(adapter)
        self.put('page.fake', 'run Board draw plain\n')

        normal = '\n'.join(render_symbol_index(self.root, 'here', set()))
        self.assertIn('plain', normal)
        self.assertNotIn('script[1]', normal)

        adapter.MAP_QUALIFIED_SYMBOLS = True
        qualified = '\n'.join(render_symbol_index(self.root, 'here', set()))
        self.assertIn('script[1].run', qualified)
        self.assertIn('script[1].Board', qualified)
        self.assertIn('plain', qualified)
        self.assertNotIn('Board.draw', qualified)
    def test_refusals_say_parse_for_languages_and_compile_for_python(self):
        path = self.put('f.fake', 'fn alpha\n')
        with self.assertRaises(CompileBlocked) as caught:
            commit_edit(load_for_edit(path), 'BROKEN\n')
        self.assertEqual(caught.exception.verb, 'parse')
        py_path = self.put('g.py', 'x = 1\n')
        with self.assertRaises(CompileBlocked) as caught:
            commit_edit(load_for_edit(py_path), 'x = (\n')
        self.assertEqual(caught.exception.verb, 'compile')
if __name__ == '__main__':
    unittest.main()