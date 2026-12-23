"""What an iPhone or iPad install adds: the wrench menu, EDITOR, editorkit, one
starter script for every app, and Anvil after a run in Juno.

Role: check · Part of: forge/tests · Entry
"""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from forge.adapters import over_app  # noqa: E402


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
        self.assertEqual(installer.install_op(REPO_ROOT, self.home, 'editor'), 'installed')
        self.assertIn(installer.OP_MARKERS['editor'], self.read('ops', 'editor', 'op.py'))
        self.write('ops/editor/op.py', '# %s\nold\n' % installer.OP_MARKERS['editor'])
        self.assertEqual(installer.install_op(REPO_ROOT, self.home, 'editor'), 'installed')
        self.assertIn('def execute', self.read('ops', 'editor', 'op.py'))

    def test_your_own_is_kept(self):
        self.write('ops/editor/op.py', 'mine\n')
        self.assertEqual(installer.install_op(REPO_ROOT, self.home, 'editor'), 'kept your own')
        self.assertEqual(self.read('ops', 'editor', 'op.py'), 'mine\n')

    def test_configured_ops_folder_is_used(self):
        folder = os.path.join(self.home, 'elsewhere')
        self.write('forge.json', json.dumps({'config_version': 1, 'paths': {'ops_root': folder}}))
        installer.install_op(REPO_ROOT, self.home, 'editor')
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
        self.assertEqual(self.app('/a/Python IDE.app/Python IDE'), 'pythonide')
        self.assertIsNone(self.app('/usr/bin/python3', '/usr'))

    def test_every_app_gets_its_bootstrap(self):
        for executable, name in (('/a/Pythonista3.app/P', 'pythonista'),
                                 ('/a/Juno.app/Juno', 'juno'),
                                 ('/a/Python IDE.app/x', 'pythonide')):
            asked = []

            def fetch(url):
                asked.append(url)
                return io.BytesIO(b"def main(editorkit='yes'):\n    print('ran', editorkit)\n")
            with mock.patch.object(start, 'which_app', return_value=self.app(executable)), \
                    mock.patch.object(start.urllib.request, 'urlopen', side_effect=fetch), \
                    contextlib.redirect_stdout(io.StringIO()) as said:
                start.main()
            self.assertEqual(asked, [start.BOOTSTRAPS + name + '.py'])
            self.assertIn('ran yes', said.getvalue())

    def options(self, name, **choice):
        """The words a bootstrap hands to install.py."""
        module = load('bootstrap', name)
        with mock.patch.object(module.urllib.request, 'urlopen',
                               return_value=io.BytesIO(b'')), \
                mock.patch.object(module.runpy, 'run_path',
                                  side_effect=lambda *a, **k: words.extend(sys.argv)), \
                contextlib.redirect_stdout(io.StringIO()):
            words = []
            module.main(**choice)
        return words

    def test_editorkit_comes_unless_you_say_no(self):
        for name in ('pythonista.py', 'juno.py', 'pythonide.py'):
            self.assertNotIn('--without-editorkit', self.options(name))
            self.assertIn('--without-editorkit', self.options(name, editorkit='no'))


class WholeInstall(TempHome):
    """install.py from start to finish, into a pretend Juno and PythonIDE."""

    def install(self, *words):
        with mock.patch.object(installer, 'github_source',
                               lambda repository, ref, folder: REPO_ROOT), \
                mock.patch.object(installer, 'install_editorkit',
                                  return_value='installed') as editorkit, \
                mock.patch.object(installer, 'visible_namespace_conflicts',
                                  return_value=[]), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(installer.main(list(words) + ['--force']), 0)
        return said.getvalue(), editorkit.call_count

    def has(self, *parts):
        return os.path.exists(os.path.join(self.home, *parts))

    def test_juno_gets_everything(self):
        said, fetched = self.install('--github', 'a/b', '--juno-documents', self.home)
        self.assertEqual(fetched, 1)
        for wanted in ('forge_entry.py', 'site-packages/forge/adapters/pythonista/anvil/run_line.py',
                       '.forge/ops/editor/op.py', '.forge/ops/workspace/op.py',
                       '.forge/ops/workspace/kit/tools/off_device/desk.py'):
            self.assertTrue(self.has(wanted), wanted)
        self.assertIn('WORKSPACE op: installed', said)
        self.assertIn('editorkit: installed', said)

    def test_pythonide_gets_everything_too(self):
        said, fetched = self.install('--github', 'a/b', '--pythonide-workspace', self.home)
        self.assertEqual(fetched, 1)
        for wanted in ('forge-entry.py', 'forge/adapters/over_app.py',
                       '.forge/ops/workspace/op.py', '.forge/ops/editor/op.py'):
            self.assertTrue(self.has(wanted), wanted)

    def test_a_checkout_never_fetches_editorkit(self):
        self.assertEqual(self.install('--source', REPO_ROOT, '--juno-documents',
                                      self.home)[1], 0)
        self.assertEqual(self.install('--github', 'a/b', '--without-editorkit',
                                      '--juno-documents', self.home)[1], 0)

    def test_editorkit_failing_never_fails_forge(self):
        with mock.patch.object(installer.urllib.request, 'urlopen',
                               side_effect=OSError('no signal')), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertIn('no signal', installer.install_editorkit())


class OverTheApp(TempHome):

    def test_builtin_means_no_window(self):
        self.write('forge.json', json.dumps({'config_version': 1, 'presenter': 'builtin'}))
        self.assertIsNone(over_app.view_package(self.home))

    def test_the_anvil_inside_forge_by_default(self):
        self.assertEqual(over_app.view_package(self.home), over_app.BUNDLED)

    def test_a_presenter_of_your_own(self):
        self.write('forge.json', json.dumps({'config_version': 1,
                                             'presenter': 'anvil.forge_presenter'}))
        self.assertEqual(over_app.view_package(self.home), 'anvil')

    def test_copied_bundles_are_addressed_to_juno(self):
        for given, wanted in (('ENV: pythonista\nREVERT x\n', 'ENV: juno\nREVERT x\n'),
                              ('FORGE confirm x\n', 'ENV: juno\nFORGE confirm x\n'),
                              ('=== FORGE RUN ===\n', '=== FORGE RUN ===\n'), ('', '')):
            self.assertEqual(over_app.addressed(given, 'juno'), wanted)

    def test_without_editorkit_it_says_what_is_missing(self):
        with contextlib.redirect_stdout(io.StringIO()) as said, \
                mock.patch.object(over_app, 'missing', return_value=['editorkit']):
            self.assertFalse(over_app.show({'status': 'APPLIED'}, self.home, self.home))
        self.assertIn('editorkit is not installed', said.getvalue())
        self.assertIn('site-packages', said.getvalue())

    def test_a_button_that_runs_a_bundle_ends_the_window_and_says_so(self):
        """What the launcher loops on, with Anvil and editorkit both pretended."""
        for tapped in (True, False):
            closed, buttons = [], []
            kit = types.SimpleNamespace(
                close_windows=lambda: closed.append(True),
                _app=types.SimpleNamespace(on_main=lambda function: function))

            @contextlib.contextmanager
            def windows(log):
                yield kit

            def fit(package, home, app, run_again):
                def show_after_run(run):
                    if tapped:
                        run_again()
                return types.SimpleNamespace(show_after_run=show_after_run)
            with mock.patch.dict(sys.modules, editorkit_juno=types.SimpleNamespace(
                    windows=windows)), mock.patch.object(over_app, 'missing', return_value=[]), \
                    mock.patch.object(over_app, 'fit', side_effect=fit):
                again = over_app.show({'status': 'DRYRUN'}, self.home, self.home, 'pythonide')
            self.assertEqual((again, bool(closed)), (tapped, tapped))


class Launchers(TempHome):
    """The two launchers go on to the next bundle when Anvil asks for it."""

    def goes_round(self, *parts):
        import forge
        waiting = ['WRITE a.txt\nBEGIN' + '_BODY\none\nEND' + '_BODY\n', 'READ a.txt\n']
        copied, again = [], iter([True, False])
        clip = types.SimpleNamespace(get=lambda: waiting.pop(0), set=copied.append)
        before = os.getcwd()
        os.chdir(self.home)
        self.addCleanup(os.chdir, before)
        with mock.patch.dict(sys.modules, clipboard=clip, juno_clipboard=clip, forge=forge), \
                contextlib.redirect_stdout(io.StringIO()):
            launcher = load(*parts)
            launcher.PROJECT_ROOT = self.home
            launcher.FORGE_HOME = os.path.join(self.home, '.forge')
            launcher.show_in_anvil = lambda run: next(again)
            launcher.main()
        self.assertEqual(waiting, [])
        self.assertEqual(len(copied), 2)
        self.assertIn('one', copied[1])

    def test_juno(self):
        self.goes_round('adapters', 'juno', 'forge_entry.py')

    def test_pythonide(self):
        self.goes_round('adapters', 'pythonide', 'forge-entry.py')


if __name__ == '__main__':
    unittest.main()
