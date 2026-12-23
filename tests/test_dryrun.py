"""DRYRUN on top of a bundle, and FORGE confirm.

Role: check · Part of: forge/tests

The rule under test: with DRYRUN on top nothing changes, and what is confirmed
is exactly what was shown.
"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from forge_case import ForgeCase, bundle, forge


def write(name, text, *directives):
    return bundle('WRITE ' + name, *directives, 'BEGIN' + '_BODY', text, 'END' + '_BODY', '')


def dry(*operations, top='ENV: pythonista\nDRYRUN\n'):
    return top + '\n' + '\n'.join(operations)


class DryRunCase(ForgeCase):

    def setUp(self):
        super().setUp()
        self.put('a.py', 'a = 1\n')

    def send(self, text, **environment):
        environment = forge.make_environment(
            project_root=self.project_root, forge_home=self.forge_home, **environment)
        return forge.run_text(text, environment=environment)

    def confirm(self, run, **environment):
        return self.send('FORGE confirm ' + run['stamp'], **environment)

    def files(self):
        found = {}
        for folder, folders, names in os.walk(self.project_root):
            folders[:] = [name for name in folders if name != '.forge']
            for name in names:
                with open(os.path.join(folder, name), 'rb') as handle:
                    found[os.path.relpath(os.path.join(folder, name),
                                          self.project_root)] = handle.read()
        return found

    def dry_run(self, *operations, status='DRYRUN', **environment):
        before = self.files()
        run = self.send(dry(*operations), **environment)
        self.assertEqual(run['status'], status, run['packet'])
        self.assertEqual(self.files(), before)
        return run

    def review(self, run):
        return run['results'][0]['data']['dryrun']

    def assert_nothing_ran(self, text, reason=''):
        before = self.files()
        run = self.send(text)
        self.assertEqual(run['status'], 'FAILED_PARSE', run['packet'])
        self.assertEqual(run['results'], [])
        self.assertEqual(self.files(), before)
        self.assertIn(reason, run['packet'])
        return run


CHANGE = write('a.py', 'a = 2', 'CONFIRM: overwrite', 'WHY: Two is better')


class Showing(DryRunCase):

    def test_shows_then_confirms_then_reverts(self):
        run = self.dry_run(CHANGE, write('new/b.py', 'b = 1'))
        self.assertIn('Status: DRYRUN', run['packet'])
        self.assertIn('Dry run: nothing was changed', run['packet'])
        self.assertIn('Would change 2 files', run['packet'])
        for word in ('=== CHANGED ===', '=== FAILURE ===', 'APPLIED', 'Outcome:'):
            self.assertNotIn(word, run['packet'])
        self.assertEqual(self.review(run)['files'][0]['why'], 'Two is better')
        done = self.confirm(run)
        self.assertEqual(done['status'], 'APPLIED', done['packet'])
        self.assertEqual(self.get('a.py'), 'a = 2')
        self.assertIn('Confirms: dry run ' + run['stamp'], done['packet'])
        self.assertEqual(self.send('REVERT ' + done['stamp'])['status'], 'APPLIED')
        self.assertEqual(self.get('a.py'), 'a = 1\n')

    def test_the_marker_may_stand_in_a_few_places(self):
        for top in ('DRYRUN\n', 'dryrun\n', 'DRY RUN\n', '\n\nDRYRUN  \n',
                    'DRYRUN\nENV: pythonista\n', 'ENV: pythonista\n\nDRYRUN\n'):
            run = self.send(dry(CHANGE, top=top))
            self.assertEqual(run['status'], 'DRYRUN', top)
        for text in ('```\n' + dry(CHANGE) + '\n```',
                     'ENV: pythonista\n```forge\nDRYRUN\n' + CHANGE + '\n```'):
            run = self.send(text)
            self.assertEqual(run['status'], 'DRYRUN', run['packet'])
        self.assertEqual(self.get('a.py'), 'a = 1\n')
        self.assertEqual(self.confirm(run)['status'], 'APPLIED')

    def test_changes_shown_are_the_changes_made(self):
        run = self.dry_run(
            bundle('INSERT a.py', 'ANCHOR: a = 1', 'POSITION: after',
                   'BEGIN' + '_BODY', 'b = 2', 'END' + '_BODY', ''),
            bundle('REPLACE a.py', 'BEGIN' + '_OLD', 'b = 2', 'END' + '_OLD',
                   'BEGIN' + '_NEW', 'b = 3', 'END' + '_NEW', ''))
        shown = self.review(run)['changes'][0]['after']
        self.assertEqual(self.confirm(run)['status'], 'APPLIED')
        self.assertEqual(self.get('a.py'), shown)

    def test_only_edits_are_tried(self):
        self.put('go.py', "open('ran.txt', 'w').write('x')\n")
        run = self.dry_run(CHANGE, 'RUN go.py\n', 'COPY a.py\nTO: c.py\n',
                           'BRANCH create x\nBEGIN' + '_BODY\na.py\nEND' + '_BODY\n')
        words = [row['words'] for row in self.review(run)['actions']]
        self.assertIn('a script already on this device', words[0])
        self.assertFalse(os.path.exists(os.path.join(self.forge_home, 'artifacts/branches')))
        self.assertEqual(self.confirm(run)['status'], 'APPLIED')
        self.assertTrue(self.exists('ran.txt') and self.exists('c.py'))

    def test_risks_are_pointed_out(self):
        ops = os.path.join(self.project_root, 'mine', 'ops')
        os.makedirs(ops)
        os.makedirs(os.path.join(self.project_root, 'else'))
        run = self.dry_run(
            write('mine/ops/x/op.py', 'x = 1'), write('site-packages-3/m.py', 'x = 1'),
            write('.hidden/m.txt', 'x'), write('p/pythonista_startup.py', 'x = 1'),
            write('p/../launch.py', 'x = 1'), write('out:x.py', 'x = 1'),
            'URL https://example.com/?q=1\n', 'READ library/journal/x.md\n',
            ops_root=ops, roots={'out': os.path.join(self.project_root, 'else')})
        review = self.review(run)
        self.assertEqual([row['path'] for row in review['files'] if not row['protected']], [])
        self.assertIn('launch.py', [row['path'] for row in review['files']])
        self.assertTrue(all(row['attention'] for row in review['actions']))

    def test_one_warning_for_each_reason(self):
        run = self.dry_run(write('.x/a.txt', 'x'), write('.x/b.txt', 'x'), write('top.txt', 'x'))
        warnings = self.review(run)['warnings']
        self.assertEqual(len(warnings), 2, warnings)
        self.assertIn('2 files, such as .x/a.txt,', warnings[0])

    def test_ordinary_bundles_are_untouched(self):
        run = self.send(CHANGE)
        self.assertEqual(run['status'], 'APPLIED')
        self.assertNotIn('ry run', run['packet'])

    def test_alias_can_be_shown_and_must_not_change_before_confirming(self):
        def set_alias(text):
            os.makedirs(self.forge_home, exist_ok=True)
            with open(os.path.join(self.forge_home, 'aliases.json'), 'w') as handle:
                json.dump({'fix': {'expansion': text}}, handle)
        set_alias(CHANGE)
        run = self.send('DRYRUN\nfix')
        self.assertEqual(run['status'], 'DRYRUN', run['packet'])
        set_alias(CHANGE.replace('a = 2', 'a = 666'))
        self.assertIn('not the bundle', self.confirm(run)['packet'])
        self.assertEqual(self.get('a.py'), 'a = 1\n')


class Scripts(DryRunCase):
    """The code that would run can be read before it does."""

    def script(self, *operations):
        return {row['path']: row for row in self.review(
            self.dry_run(*operations))['scripts']}

    def test_code_is_as_it_would_run(self):
        self.put('old.py', 'x = 1\n')
        rows = self.script(write('new.py', 'print(1)'), 'RUN new.py\n', 'RUN ./old.py\n',
                           'RUN old.py\nARGS: twice\n')
        self.assertEqual(sorted(rows), ['new.py', 'old.py'])
        self.assertEqual((rows['new.py']['text'], rows['new.py']['written']), ('print(1)', True))
        self.assertEqual((rows['old.py']['text'], rows['old.py']['written']), ('x = 1\n', False))

    def test_code_is_after_the_edits(self):
        rows = self.script(bundle('REPLACE a.py', 'BEGIN' + '_OLD', 'a = 1', 'END' + '_OLD',
                                  'BEGIN' + '_NEW', 'a = 7', 'END' + '_NEW', ''), 'RUN a.py\n')
        self.assertEqual(rows['a.py']['text'], 'a = 7\n')

    def test_what_cannot_be_shown_is_said(self):
        with open(os.path.join(self.project_root, 'big.py'), 'w') as handle:
            handle.write('#' * 300000)
        run = self.dry_run('RUN big.py\n')
        self.assertIn('big.py cannot be shown: it is too large', run['packet'])
        # Code that is not there yet cannot be read by anyone, so it cannot be
        # confirmed either. Until 2026-12-23 it could.
        run = self.dry_run('RUN none.py\n', status='FAILED')
        self.assertIn('there is no such script when this step is reached', run['packet'])

    def test_hidden_characters_are_pointed_out(self):
        self.put('sly.py', 'x = 1  # \u202e\n')
        run = self.dry_run(write('b.py', 'x = 1  # \u200b'), 'RUN sly.py\n')
        self.assertIn('b.py holds hidden', run['packet'])
        self.assertIn('sly.py holds hidden', run['packet'])
        self.assertNotIn('holds hidden', self.dry_run(CHANGE)['packet'])


class NotMisled(DryRunCase):
    """A bundle that says DRYRUN near its top never really runs."""

    def test_disguises_are_refused(self):
        for text in (
                'ENV: pythonista DRYRUN\n' + CHANGE,
                'ENV: DRYRUN\n' + CHANGE,
                'ENV: pythonista dry-run\n' + CHANGE,
                'DRYRUN: yes\n' + CHANGE,
                'DRYRUN off\n' + CHANGE,
                'DRYRUN # not really\n' + CHANGE,
                '# DRYRUN\n' + CHANGE,
                'DRYRUN\u200b\n' + CHANGE,
                'DRYRU\u039d\n' + CHANGE,
                'READ a.py\nWHY: DRYRUN\n\n' + CHANGE,
                'READ DRYRUN\n\n' + CHANGE,
                'WHY: DRYRUN\n' + CHANGE,
                CHANGE + '\nDRYRUN\n',
                'READ a.py\n\nDRYRUN\n\n' + CHANGE,
                'ENV: pythonista\nENV: DRYRUN\n' + CHANGE):
            self.assert_nothing_ran(text)

    def test_the_word_is_free_elsewhere(self):
        run = self.send('READ a.py\n\nSEARCH a.py FOR "DRYRUN"\n\n'
                        + write('note.txt', 'DRYRUN'))
        self.assertEqual(run['status'], 'APPLIED', run['packet'])

    def test_a_dry_run_cannot_reach_another_run(self):
        failed = self.send('DELETE none.txt\n\n' + CHANGE)
        broken = self.send('NONSENSE\n')
        shown = self.dry_run(CHANGE)
        for line in ('FORGE resume ' + failed['stamp'], 'FORGE rerun ' + broken['stamp'],
                     'FORGE confirm ' + shown['stamp']):
            self.assert_nothing_ran('DRYRUN\n' + line)
            self.assert_nothing_ran('DRYRUN\nREAD a.py\n\n' + line)
        self.assert_nothing_ran('READ a.py\n\nFORGE confirm ' + shown['stamp'])

    def test_replaying_a_broken_dry_run_is_still_dry(self):
        broken = self.assert_nothing_ran(dry(CHANGE.replace('WRITE', 'WRTE')))
        self.assertIn('DRYRUN on top', broken['packet'])
        path = os.path.join(broken['artifact_dir'], 'bundle.txt')
        with open(path, 'w') as handle:
            handle.write(dry(CHANGE))
        run = self.send('FORGE rerun ' + broken['stamp'])
        self.assertEqual(run['status'], 'DRYRUN', run['packet'])
        self.assertEqual(self.get('a.py'), 'a = 1\n')


class WouldFail(DryRunCase):

    def test_an_edit_that_would_fail_cannot_be_confirmed(self):
        for text, reason in (
                (write('a.py', 'a = 2'), 'FAILED_CONFIRM'),
                (write('a.py', 'a = 2', 'CONFIRM: overwrite', 'IF_VERSION: 00000000'),
                 'SKIPPED_STALE_READ'),
                ('DELETE none.txt\n', 'FAILED_NOT_FOUND'),
                (write('../out.txt', 'x'), 'escapes')):
            run = self.dry_run(text, status='FAILED')
            self.assertIn(reason, run['packet'])
            self.assertNotIn('Resume:', run['packet'])
            self.assertIn('cannot be confirmed', self.confirm(run)['packet'])
            refused = self.send('FORGE resume ' + run['stamp'])
            self.assertEqual(refused['status'], 'FAILED_PARSE')
        self.assertEqual(self.get('a.py'), 'a = 1\n')

    def test_checks_a_real_run_makes_first_are_made(self):
        run = self.assert_nothing_ran(dry(write('b.py', 'def (')))
        self.assertIn('not compile', run['packet'])

    def test_a_path_through_a_link(self):
        os.makedirs(os.path.join(self.project_root, 'real'))
        os.symlink(os.path.join(self.project_root, 'real'),
                   os.path.join(self.project_root, 'link'))
        self.dry_run(write('link/x.txt', 'x'), status='FAILED')


class Confirming(DryRunCase):

    def test_only_a_stored_dry_run(self):
        real = self.send('READ a.py')
        self.assert_nothing_ran('FORGE confirm ' + real['stamp'], 'not a stored dry run')
        self.assert_nothing_ran('FORGE confirm 20200101_000000', 'not a stored dry run')
        self.assert_nothing_ran('FORGE confirm', 'needs the stamp')

    def test_only_once(self):
        run = self.dry_run('RUN a.py\n')
        self.assertEqual(self.confirm(run)['status'], 'APPLIED')
        self.assertIn('already confirmed', self.confirm(run)['packet'])

    def test_files_and_scripts_that_moved(self):
        self.put('go.py', 'x = 1\n')
        edit, script = self.dry_run(CHANGE), self.dry_run('RUN go.py\n')
        self.put('a.py', 'a = 9\n')
        self.put('go.py', "open('ran.txt', 'w')\n")
        self.assertIn('Changed since the dry run: a.py', self.confirm(edit)['packet'])
        self.assertIn('Changed since the dry run: go.py', self.confirm(script)['packet'])
        self.assertEqual(self.get('a.py'), 'a = 9\n')
        self.assertFalse(self.exists('ran.txt'))

    def test_a_stored_bundle_that_was_altered(self):
        for altered in (dry(CHANGE.replace('a = 2', 'a = 3')), CHANGE):
            run = self.dry_run(CHANGE)
            with open(os.path.join(run['artifact_dir'], 'bundle.txt'), 'w') as handle:
                handle.write(altered)
            self.assertEqual(self.confirm(run)['status'], 'FAILED_PARSE')
            self.assertEqual(self.get('a.py'), 'a = 1\n')

    def test_a_confirmed_run_that_fails_is_not_resumed(self):
        self.put('bad.py', 'raise SystemExit(3)\n')
        run = self.dry_run(CHANGE, 'RUN bad.py\nSTOP_ON_FAIL: yes\n', write('z.txt', 'z'))
        done = self.confirm(run)
        self.assertEqual(done['status'], 'FAILED')
        self.assertNotIn('Resume:', done['packet'])
        self.assertIn('Carry on: send what is left', done['packet'])
        self.assert_nothing_ran('FORGE resume ' + done['stamp'], 'skip being shown first')
        self.assertFalse(self.exists('z.txt'))

    def test_an_unstored_dry_run_offers_nothing(self):
        run = self.run_bundle(dry(CHANGE))
        self.assertFalse(self.review(run)['can_confirm'])


class Describing(DryRunCase):
    """An operation may speak for itself, and must not break the look."""

    def with_op(self, body):
        ops = os.path.join(self.project_root, 'ops')
        os.makedirs(os.path.join(ops, 'say'), exist_ok=True)
        self.put('ops/say/op.py', bundle(
            "SPEC = dict(name='SAY', target_kind='none', body_mode='forbidden',",
            "            allowed_directives={'ARGS'}, required_directives=set())",
            'def describe_dry_run(ctx, parsed_op, files):', '    ' + body,
            'def execute(ctx, parsed_op, result):', "    result['status'] = 'APPLIED'", ''))
        return ops

    def test_its_words_and_groups_are_used(self):
        ops = self.with_op("return {'words': 'Says hi', 'attention': False, 'goal': 'G',"
                           " 'groups': {'a.py': ('Strays', 'danger')}}")
        run = self.dry_run(CHANGE, 'SAY hi\n', ops_root=ops)
        self.assertIn('1 strays', run['packet'])
        self.assertIn('Says hi', run['packet'])

    def test_one_that_raises_is_a_problem(self):
        run = self.dry_run('SAY hi\n', status='FAILED', ops_root=self.with_op('1 / 0'))
        self.assertIn('could not say', run['packet'])

    def test_one_that_says_nothing_is_marked(self):
        run = self.dry_run('SAY hi\n', ops_root=self.with_op('return None'))
        self.assertIn('Does not say what it does', run['packet'])


if __name__ == '__main__':
    unittest.main()
