"""What an iPhone or iPad install adds: the wrench menu, EDITOR, one starter
script for both apps, and Anvil after a run in Juno.

Role: check · Part of: forge/tests · Entry
"""

import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from forge.adapters.juno import run_view  # noqa: E402


def load(*parts):
    path = os.path.join(REPO_ROOT, *parts)
    name = 'under_test_' + os.path.basename(path)[:-3]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


installer = load('install.py')
start = load('bootstrap', 'start.py')


class TempHome(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix='forge-ios-test-')
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)

    def write(self, name, text):
        path = os.path.join(self.home, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write(text)
        return path

    def read(self, *parts):
        with open(os.path.join(self.home, *parts), encoding='utf-8') as handle:
            return handle.read()


class WrenchMenu(unittest.TestCase):

    def test_forge_goes_last_and_others_stay(self):
        mine = [{'scriptName': 'tool.py', 'title': 'Mine', 'iconName': 'x', 'iconColor': 'FFF'}]
        planned = installer.plan_wrench_menu(mine)
        self.assertEqual(planned[0], mine[0])
        self.assertEqual(planned[1]['scriptName'], 'forge_entry.py')

    def test_your_own_forge_entry_is_kept(self):
        for script in ('forge_entry.py', '/forge_entry.py'):
            mine = [{'scriptName': script, 'title': 'My Forge', 'iconName': 'power'}]
            self.assertEqual(installer.plan_wrench_menu(mine), mine)

    def test_twice_changes_nothing(self):
        once = installer.plan_wrench_menu([])
        self.assertEqual(installer.plan_wrench_menu(once), once)

    def test_a_failure_is_words_not_an_error(self):
        with mock.patch.dict(sys.modules, {'objc_util': None}):
            self.assertIn('not added', installer.add_to_wrench_menu())


class EditorOp(TempHome):

    def test_installed_and_updated(self):
        self.assertEqual(installer.install_editor_op(REPO_ROOT, self.home), 'installed')
        self.assertIn(installer.EDITOR_OP_MARKER, self.read('ops', 'editor', 'op.py'))
        self.write('ops/editor/op.py', '# %s\nold\n' % installer.EDITOR_OP_MARKER)
        self.assertEqual(installer.install_editor_op(REPO_ROOT, self.home), 'installed')
        self.assertIn('def execute', self.read('ops', 'editor', 'op.py'))

    def test_your_own_is_kept(self):
        self.write('ops/editor/op.py', 'mine\n')
        self.assertEqual(installer.install_editor_op(REPO_ROOT, self.home), 'kept your own')
        self.assertEqual(self.read('ops', 'editor', 'op.py'), 'mine\n')

    def test_configured_ops_folder_is_used(self):
        folder = os.path.join(self.home, 'elsewhere')
        self.write('forge.json', json.dumps({'config_version': 1, 'paths': {'ops_root': folder}}))
        installer.install_editor_op(REPO_ROOT, self.home)
        self.assertTrue(os.path.isfile(os.path.join(folder, 'editor', 'op.py')))
        self.assertFalse(os.path.exists(os.path.join(self.home, 'ops')))

    def test_nothing_personal_ships(self):
        folder = os.path.join(REPO_ROOT, 'adapters', 'ios', 'ops', 'editor')
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            if os.path.isfile(path):
                with open(path, encoding='utf-8') as handle:
                    self.assertNotIn('Jack', handle.read(), name)


class Starter(unittest.TestCase):

    def app(self, executable, prefix='/x'):
        with mock.patch.object(sys, 'executable', executable), \
                mock.patch.object(sys, 'prefix', prefix), \
                mock.patch.object(os, '__file__', '/lib/os.py'):
            return start.which_app()

    def test_which_app(self):
        self.assertEqual(self.app('/a/Pythonista3.app/Pythonista3'), 'pythonista')
        self.assertEqual(self.app('/a/Juno.app/Juno'), 'juno')
        self.assertEqual(self.app('', '/a/Juno.app/python-home'), 'juno')
        self.assertIsNone(self.app('/usr/bin/python3', '/usr'))

    def test_both_bootstraps_take_the_editorkit_choice(self):
        for name in ('pythonista.py', 'juno.py'):
            module = load('bootstrap', name)
            module.main.__call__          # exists
            self.assertIn('editorkit', module.main.__code__.co_varnames)
            self.assertTrue(callable(module.offer_editorkit))


class JunoRunView(TempHome):

    def test_builtin_means_no_window(self):
        self.write('forge.json', json.dumps({'config_version': 1, 'presenter': 'builtin'}))
        self.assertIsNone(run_view.view_package(self.home))

    def test_the_anvil_inside_forge_by_default(self):
        self.assertEqual(run_view.view_package(self.home), run_view.BUNDLED)

    def test_a_presenter_of_your_own(self):
        self.write('forge.json', json.dumps({'config_version': 1,
                                             'presenter': 'anvil.forge_presenter'}))
        self.assertEqual(run_view.view_package(self.home), 'anvil')

    def test_without_editorkit_nothing_is_shown(self):
        with mock.patch.object(run_view, 'available', return_value=False):
            self.assertFalse(run_view.show({'status': 'APPLIED'}, self.home, self.home))


if __name__ == '__main__':
    unittest.main()
