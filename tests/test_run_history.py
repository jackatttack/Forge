"""Stored runs stay slim, age through full -> light -> gone, and feed a ledger.

Role: check · Part of: forge/tests · Entry

Recovery is the thing that must not break: whole-run REVERT and
REVERT OP: N still work from the slimmer run.json, and a lightened run
refuses REVERT instead of restoring from missing data.
"""

import json
import os
import shutil
import tempfile
import time
import unittest

from forge_case import ForgeCase, bundle, forge

from forge.core import run_history
from forge.core.config import _validate_storage


def replace_text(path, old, new):
    return bundle(
        'REPLACE ' + path,
        'BEGIN_OLD',
        old,
        'END_OLD',
        'BEGIN_NEW',
        new,
        'END_NEW',
    )


class StoredRunCase(ForgeCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(shutil.rmtree, self.project_root)

    def stored_run(self, text):
        return forge.run_text(
            text,
            project_root=self.project_root,
            forge_home=self.forge_home,
            mode='dev',
            store=True,
        )

    def runs_folder(self):
        return os.path.join(self.forge_home, 'artifacts', 'runs')

    def run_folder(self, run):
        return os.path.join(self.runs_folder(), run['stamp'])

    def stored_json(self, run, name):
        with open(os.path.join(self.run_folder(run), name), encoding='utf-8') as handle:
            return json.load(handle)

    def ledger(self):
        path = os.path.join(self.forge_home, 'artifacts', 'runs_ledger.jsonl')
        with open(path, encoding='utf-8') as handle:
            return [json.loads(line) for line in handle if line.strip()]


class SlimRunJson(StoredRunCase):
    def edit_two_files(self):
        self.put('a.txt', 'original a\n')
        self.put('b.txt', 'original b\n')
        run = self.stored_run(
            replace_text('a.txt', 'original a', 'edited a')
            + '\n\n'
            + replace_text('b.txt', 'original b', 'edited b')
        )
        self.assertEqual(run['status'], 'APPLIED', msg=repr(run.get('errors')))
        return run

    def test_touched_files_are_references_and_manifest_keeps_content(self):
        run = self.edit_two_files()
        stored = self.stored_json(run, 'run.json')
        for item in stored['touched_files']:
            self.assertNotIn('before', item)
            self.assertNotIn('after_content', item)
            self.assertIn('after_sha', item)
        manifest = self.stored_json(run, 'manifest.json')
        self.assertEqual(
            sorted(item['before'] for item in manifest['touched']),
            ['original a\n', 'original b\n'],
        )

    def test_live_run_keeps_full_records(self):
        run = self.edit_two_files()
        self.assertIn('before', run['touched_files'][0])

    def test_op_records_keep_plain_text_without_repeated_content(self):
        run = self.edit_two_files()
        touched = self.stored_json(run, 'run.json')['results'][0]['touched'][0]
        self.assertEqual(touched['before'], 'original a\n')   # Anvil's op window reads these
        self.assertEqual(touched['after'], 'edited a\n')
        self.assertNotIn('before_content', touched)
        self.assertNotIn('after_content', touched)

    def test_whole_run_revert_still_works(self):
        run = self.edit_two_files()
        undo = self.stored_run('REVERT ' + run['stamp'])
        self.assertEqual(undo['status'], 'APPLIED', msg=repr(undo.get('errors')))
        self.assertEqual(self.get('a.txt'), 'original a\n')
        self.assertEqual(self.get('b.txt'), 'original b\n')

    def test_one_op_revert_still_works_and_redoes(self):
        run = self.edit_two_files()
        undo = self.stored_run(bundle('REVERT ' + run['stamp'], 'OP: 2'))
        self.assertEqual(undo['status'], 'APPLIED', msg=repr(undo.get('errors')))
        self.assertEqual(self.get('a.txt'), 'edited a\n')
        self.assertEqual(self.get('b.txt'), 'original b\n')
        redo = self.stored_run('REVERT ' + undo['stamp'])
        self.assertEqual(redo['status'], 'APPLIED', msg=repr(redo.get('errors')))
        self.assertEqual(self.get('b.txt'), 'edited b\n')

    def test_crlf_text_reverts_byte_exact(self):
        path = os.path.join(self.project_root, 'w.txt')
        with open(path, 'wb') as handle:
            handle.write(b'one\r\ntwo\r\n')
        run = self.stored_run(replace_text('w.txt', 'two', 'three'))
        self.assertEqual(run['status'], 'APPLIED', msg=repr(run.get('errors')))
        undo = self.stored_run(bundle('REVERT ' + run['stamp'], 'OP: 1'))
        self.assertEqual(undo['status'], 'APPLIED', msg=repr(undo.get('errors')))
        with open(path, 'rb') as handle:
            self.assertEqual(handle.read(), b'one\r\ntwo\r\n')


class LightRuns(StoredRunCase):
    def test_lightened_run_refuses_revert_and_keeps_history(self):
        self.put('a.txt', 'one\n')
        run = self.stored_run(replace_text('a.txt', 'one', 'two'))
        folder = self.run_folder(run)
        run_history.lighten_run(folder)

        for name in ('bundle.txt', 'packet.txt', 'run.json', run_history.LIGHT_MARKER):
            self.assertTrue(os.path.exists(os.path.join(folder, name)), name)
        self.assertFalse(os.path.exists(os.path.join(folder, 'manifest.json')))
        stored = self.stored_json(run, 'run.json')
        self.assertTrue(stored['light'])
        self.assertNotIn('before', stored['results'][0]['touched'][0])

        whole = self.stored_run('REVERT ' + run['stamp'])
        self.assertNotEqual(whole['status'], 'APPLIED')
        one = self.stored_run(bundle('REVERT ' + run['stamp'], 'OP: 1'))
        self.assertNotEqual(one['status'], 'APPLIED')
        self.assertEqual(self.get('a.txt'), 'two\n')


class Tiers(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='forge-tiers-')
        self.addCleanup(shutil.rmtree, self.root, True)
        self.now = time.mktime(time.strptime('20261203_120000', '%Y%m%d_%H%M%S'))

    def make(self, name):
        folder = os.path.join(self.root, name)
        os.makedirs(os.path.join(folder, 'snapshots'))
        for file_name in ('bundle.txt', 'packet.txt', 'manifest.json'):
            with open(os.path.join(folder, file_name), 'w') as handle:
                handle.write('{}')
        with open(os.path.join(folder, 'run.json'), 'w') as handle:
            json.dump({'results': [], 'touched_files': []}, handle)
        return folder

    def test_newest_full_then_light_then_gone(self):
        names = [
            '20261203_110000',   # newest: full
            '20261203_100000',   # full
            '20261202_090000',   # 1 day old: light
            '20261110_090000',   # 23 days: light
            '20261001_090000',   # 63 days: gone
            'not_a_stamp',       # not a run: left alone
        ]
        for name in names:
            self.make(name)
        outcome = run_history.apply_tiers(self.root, keep=2, days=30, now=self.now)
        self.assertEqual(sorted(outcome['lightened']), ['20261110_090000', '20261202_090000'])
        self.assertEqual(outcome['removed'], ['20261001_090000'])
        self.assertTrue(os.path.isdir(os.path.join(self.root, 'not_a_stamp')))
        for name in names[:2]:
            self.assertTrue(os.path.exists(os.path.join(self.root, name, 'manifest.json')))
        for name in names[2:4]:
            self.assertTrue(run_history.is_light(os.path.join(self.root, name)))
            self.assertFalse(os.path.exists(os.path.join(self.root, name, 'snapshots')))

    def test_lightening_happens_once(self):
        self.make('20261203_110000')
        self.make('20261202_090000')
        run_history.apply_tiers(self.root, keep=1, days=30, now=self.now)
        again = run_history.apply_tiers(self.root, keep=1, days=30, now=self.now)
        self.assertEqual(again, {'lightened': [], 'removed': []})

    def test_zero_days_keeps_old_count_only_behaviour(self):
        self.make('20261203_110000')
        self.make('20261202_090000')
        outcome = run_history.apply_tiers(self.root, keep=1, days=0, now=self.now)
        self.assertEqual(outcome['removed'], ['20261202_090000'])



    def test_retention_scan_failure_is_nonfatal(self):
        from unittest.mock import patch

        with patch.object(
            run_history.os, 'scandir',
            side_effect=PermissionError('blocked')
        ):
            outcome = run_history.apply_tiers(
                self.root, keep=1, days=30, now=self.now
            )

        self.assertEqual(
            outcome, {'lightened': [], 'removed': []}
        )

    def test_retention_parses_each_stamp_once(self):
        from unittest.mock import patch

        names = [
            '20261203_110000',
            '20261203_100000',
            '20261202_090000',
        ]

        for name in names:
            self.make(name)

        original = run_history.stamp_age_days

        with patch.object(
            run_history, 'stamp_age_days', wraps=original
        ) as age:
            run_history.apply_tiers(
                self.root, keep=1, days=30, now=self.now
            )

        self.assertEqual(age.call_count, len(names))

    def test_retention_exact_age_boundary(self):
        name = '20261202_120000'
        folder = self.make(name)
        started = time.mktime(
            time.strptime(name, run_history.STAMP_FORMAT)
        )

        outcome = run_history.apply_tiers(
            self.root, keep=0, days=1, now=started + 86400
        )

        self.assertEqual(outcome['lightened'], [name])
        self.assertTrue(run_history.is_light(folder))

        outcome = run_history.apply_tiers(
            self.root, keep=0, days=1, now=started + 86401
        )

        self.assertEqual(outcome['removed'], [name])
        self.assertFalse(os.path.exists(folder))

    def test_retention_ignores_linked_directories(self):
        from unittest.mock import MagicMock, patch

        entry = MagicMock()
        entry.name = '20200101_120000'
        entry.is_dir.return_value = False

        scan = MagicMock()
        scan.__enter__.return_value = iter([entry])

        with patch.object(
            run_history.os, 'scandir', return_value=scan
        ), patch.object(
            run_history.shutil, 'rmtree'
        ) as remove, patch.object(
            run_history, 'lighten_run'
        ) as lighten:
            outcome = run_history.apply_tiers(
                self.root, keep=0, days=0, now=self.now
            )

        entry.is_dir.assert_called_once_with(
            follow_symlinks=False
        )
        remove.assert_not_called()
        lighten.assert_not_called()
        self.assertEqual(
            outcome, {'lightened': [], 'removed': []}
        )

    def test_retention_ignores_regular_files(self):
        path = os.path.join(self.root, '20200101_120000')

        with open(path, 'w') as handle:
            handle.write('leave this alone')

        outcome = run_history.apply_tiers(
            self.root, keep=0, days=0, now=self.now
        )

        self.assertEqual(
            outcome, {'lightened': [], 'removed': []}
        )
        self.assertTrue(os.path.isfile(path))


class Ledger(StoredRunCase):
    def test_each_stored_run_adds_one_line(self):
        self.put('a.txt', 'one\n')
        first = self.stored_run(bundle(
            replace_text('a.txt', 'one', 'two'), '', 'FORGE help READ',
        ))
        self.stored_run(bundle('REVERT ' + first['stamp'], 'OP: 1'))
        lines = self.ledger()
        self.assertEqual([line['stamp'] for line in lines][0], first['stamp'])
        self.assertEqual(len(lines), 2)

        entry = lines[0]
        self.assertEqual(entry['status'], 'APPLIED')
        self.assertEqual([op[0] for op in entry['ops']], ['REPLACE', 'FORGE'])
        self.assertTrue(all(isinstance(op[2], (int, float)) for op in entry['ops']))
        self.assertEqual(entry['lookups'], ['help READ'])
        self.assertEqual(entry['changed_files'], 1)
        self.assertGreater(entry['bundle_bytes'], 0)
        self.assertEqual(lines[1]['recovery'], {'reverts': 1, 'op_reverts': 1})

    def test_failures_are_counted_by_kind(self):
        self.put('a.txt', 'one\n')
        self.stored_run(replace_text('a.txt', 'missing', 'two'))
        entry = self.ledger()[-1]
        self.assertTrue(entry['failures'])
        self.assertNotEqual(entry['status'], 'APPLIED')

    def test_ledger_survives_pruning(self):
        environment_note = 'max_runs is per lane; the ledger is never pruned'
        for _ in range(3):
            self.stored_run('FORGE help READ')
        self.assertEqual(len(self.ledger()), 3, environment_note)


class StorageConfig(unittest.TestCase):
    def test_history_days_defaults_and_validates(self):
        storage = {'max_runs': 100}
        _validate_storage(storage)
        self.assertEqual(storage['history_days'], 30)
        for bad in (-1, 'soon', True):
            with self.assertRaises(ValueError):
                _validate_storage({'max_runs': 100, 'history_days': bad})


class Timings(ForgeCase):
    def test_results_carry_elapsed_ms(self):
        run = self.run_bundle('FORGE help READ')
        self.assertIsInstance(run['results'][0].get('elapsed_ms'), float)


if __name__ == '__main__':
    unittest.main()