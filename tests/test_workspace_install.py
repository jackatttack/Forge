"""WORKSPACE as a public install brings it: one job, all the way round, in each app.

Role: check · Part of: forge/tests

Nothing here but Forge, the installed operation and a small project: no checkout, no
receiving tools, no guides. The app is pretended. Inside a real app the agent's side is
left out, because it starts other Python processes and belongs on another computer.
"""

import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from forge_under_test import forge_under_test

forge = forge_under_test()

from forge.core import app_identity  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
SHIPPED = REPO / 'adapters/ios/ops/workspace'
IN_AN_APP = app_identity.detect_app() != 'unknown'


def load_installer():
    spec = importlib.util.spec_from_file_location('installer_for_workspace',
                                                  str(REPO / 'install.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def block(text):
    return 'BEGIN' + '_BODY\n' + text + '\nEND' + '_BODY\n'


class Installed(unittest.TestCase):
    app = 'juno'

    def setUp(self):
        self.box = Path(tempfile.mkdtemp(prefix='forge-workspace-'))
        self.addCleanup(shutil.rmtree, str(self.box), ignore_errors=True)
        self.root = self.box / 'Documents'
        self.home = self.root / '.forge'
        (self.root / 'my_game').mkdir(parents=True)
        (self.root / 'my_game/main.py').write_text('score = 1\n')
        (self.root / 'notes.txt').write_text('private\n')
        self.installer = load_installer()
        self.installer.install_op(str(REPO), str(self.home), 'workspace')
        pretend = mock.patch.object(app_identity, 'detect_app', lambda: self.app)
        pretend.start()
        self.addCleanup(pretend.stop)

    def run_forge(self, text):
        return forge.run_text(text, project_root=str(self.root),
                              forge_home=str(self.home), store=True)

    def pack(self):
        run = self.run_forge('WORKSPACE pack\n' + block(
            'goal Raise the score\nown my_game'))
        self.assertEqual(run['status'], 'APPLIED', run['packet'])
        self.assignment = run['results'][0]['data']['assignment']
        return run

    def names(self):
        with zipfile.ZipFile(str(self.root / 'workspace.zip')) as archive:
            return archive.namelist()

    def test_the_pack_brings_all_an_agent_needs(self):
        packet = self.pack()['packet']
        self.assertIn("Juno's file list, beside forge_entry.py", packet)
        names = self.names()
        for wanted in ('my_game/main.py', 'tools/off_device/desk.py',
                       'dev/forge/repo/forge/standard.py',
                       'library/guides/off-device-workspace.md',
                       'assignment/START_HERE.txt'):
            self.assertIn(wanted, names)
        self.assertNotIn('notes.txt', names)
        self.assertFalse([name for name in names if '/adapters/' in name])

    def test_pythonide_is_told_where_it_went(self):
        self.app = 'pythonide'
        self.assertIn('your PythonIDE workspace', self.pack()['packet'])

    def test_a_delivery_is_held_to_its_assignment(self):
        self.pack()
        run = self.run_forge(
            'ENV: juno\nDRYRUN\n\nWORKSPACE deliver %s\n\nWRITE notes.txt\n'
            'CONFIRM: overwrite\n%s' % (self.assignment, block('mine')))
        self.assertIn('Outside the assignment: notes.txt', run['packet'])
        self.assertNotEqual(run['status'], 'DRYRUN')
        self.assertEqual((self.root / 'notes.txt').read_text(), 'private\n')

    @unittest.skipIf(IN_AN_APP, "the agent's side runs on another computer")
    def test_the_whole_way_round_in_every_app(self):
        for self.app in ('pythonista', 'juno', 'pythonide'):
            with self.subTest(app=self.app):
                (self.root / 'my_game/main.py').write_text('score = 1\n')
                self.whole_way_round()

    def whole_way_round(self):
        self.pack()
        kit, desk_folder = self.box / ('kit_' + self.app), self.box / ('desk_' + self.app)
        with zipfile.ZipFile(str(self.root / 'workspace.zip')) as archive:
            archive.extractall(str(kit), [name for name in archive.namelist()
                                          if name.startswith('tools/off_device/')])
        tools = kit / 'tools/off_device'

        def desk(*words, code=0):
            done = subprocess.run([sys.executable, '-B', str(tools / 'desk.py')]
                                  + [str(word) for word in words], text=True,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            self.assertEqual(done.returncode, code, done.stdout)
            return done.stdout

        desk('open', self.root / 'workspace.zip', desk_folder)
        self.assertIn('Raise the score', desk('brief', desk_folder))
        # Something else changes on the device, and a sync takes it there.
        (self.root / 'my_game/levels.txt').write_text('one\n')
        run = self.run_forge('WORKSPACE sync %s\n' % self.assignment)
        self.assertEqual(run['status'], 'APPLIED', run['packet'])
        self.assertIn('All of phone now matches', desk(
            'sync', desk_folder, self.root / 'workspace_sync.txt'))
        # The agent works and answers.
        (desk_folder / 'work/my_game/main.py').write_text('score = 2\n')
        sent, packet = self.box / (self.app + '.txt'), self.box / (self.app + '_packet.txt')
        desk('bundle', desk_folder, sent)
        text = sent.read_text()
        self.assertTrue(text.startswith('ENV: %s\nDRYRUN\n\nWORKSPACE deliver %s\n'
                                        % (self.app, self.assignment)), text[:120])
        shown = self.run_forge(text)
        self.assertEqual(shown['status'], 'DRYRUN', shown['packet'])
        self.assertIn('FORGE confirm ' + shown['stamp'], shown['packet'])
        self.assertEqual((self.root / 'my_game/main.py').read_text(), 'score = 1\n')
        done = self.run_forge('ENV: %s\nFORGE confirm %s\n' % (self.app, shown['stamp']))
        self.assertEqual(done['status'], 'APPLIED', done['packet'])
        self.assertEqual((self.root / 'my_game/main.py').read_text(), 'score = 2\n')
        packet.write_text(forge.render_standard(done))
        self.assertIn('PASS: the whole delivery was applied',
                      desk('landed', desk_folder, sent, packet))
        (self.root / 'my_game/levels.txt').unlink()

    def test_an_update_replaces_ours_and_leaves_yours(self):
        folder = self.home / 'ops/workspace'
        (folder / 'gone_in_this_release.py').write_text('x = 1\n')
        self.assertEqual(self.installer.install_op(str(REPO), str(self.home), 'workspace'),
                         'installed')
        self.assertFalse((folder / 'gone_in_this_release.py').exists())
        self.assertTrue((folder / 'kit/tools/off_device/desk.py').is_file())
        (folder / 'op.py').write_text('mine\n')
        self.assertEqual(self.installer.install_op(str(REPO), str(self.home), 'workspace'),
                         'kept your own')
        self.assertEqual((folder / 'op.py').read_text(), 'mine\n')

    def test_nothing_personal_ships(self):
        for path in SHIPPED.rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts:
                self.assertNotIn('Jack', path.read_text(encoding='utf-8'), str(path))


if __name__ == '__main__':
    unittest.main()
