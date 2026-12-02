"""One operation of a stored run can be undone, and redone, on its own.

Role: check · Part of: forge/tests · Entry
"""

import shutil
import unittest

from forge_case import ForgeCase, bundle, forge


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


class RevertOneOp(ForgeCase):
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

    def applied_run(self, text):
        run = self.stored_run(text)
        self.assertEqual(run['status'], 'APPLIED', msg=repr(run.get('errors')))
        return run

    def undo(self, original, number):
        return self.stored_run(
            bundle('REVERT ' + original['stamp'], 'OP: %d' % number)
        )

    def test_undo_one_op_leaves_the_others_and_can_be_redone(self):
        self.put('a.txt', 'original a\n')
        self.put('b.txt', 'original b\n')
        original = self.applied_run(
            replace_text('a.txt', 'original a', 'edited a')
            + '\n\n'
            + replace_text('b.txt', 'original b', 'edited b')
        )
        undo = self.undo(original, 2)
        self.assertEqual(undo['status'], 'APPLIED', msg=repr(undo.get('errors')))
        self.assertIn('Undid op 2', undo['results'][0]['message'])
        self.assertEqual(self.get('a.txt'), 'edited a\n')
        self.assertEqual(self.get('b.txt'), 'original b\n')

        redo = self.stored_run('REVERT ' + undo['stamp'])
        self.assertEqual(redo['status'], 'APPLIED', msg=repr(redo.get('errors')))
        self.assertEqual(self.get('b.txt'), 'edited b\n')

    def test_same_file_undoes_the_latest_op_first(self):
        self.put('a.txt', 'one\n')
        original = self.applied_run(
            replace_text('a.txt', 'one', 'two')
            + '\n\n'
            + replace_text('a.txt', 'two', 'three')
        )
        early = self.undo(original, 1)
        self.assertNotEqual(early['status'], 'APPLIED')
        self.assertEqual(self.get('a.txt'), 'three\n')
        self.assertIn('OP: 2', early['results'][0]['message'])

        late = self.undo(original, 2)
        self.assertEqual(late['status'], 'APPLIED', msg=repr(late.get('errors')))
        self.assertEqual(self.get('a.txt'), 'two\n')

        early = self.undo(original, 1)
        self.assertEqual(early['status'], 'APPLIED', msg=repr(early.get('errors')))
        self.assertEqual(self.get('a.txt'), 'one\n')

    def test_a_refused_undo_points_at_the_undo_not_a_resume(self):
        self.put('a.txt', 'one\n')
        original = self.applied_run(
            replace_text('a.txt', 'one', 'two')
            + '\n\n'
            + replace_text('a.txt', 'two', 'three')
        )
        early = self.undo(original, 1)
        packet = early.get('packet') or ''
        self.assertIn('Cannot undo op 1', packet)
        self.assertIn('OP: 2', packet)
        self.assertNotIn('Resume:', packet)
        self.assertNotIn('locate the stamp', packet)

    def test_an_op_that_changed_nothing_is_refused(self):
        self.put('a.txt', 'original\n')
        original = self.applied_run(
            bundle('READ a.txt')
            + '\n\n'
            + replace_text('a.txt', 'original', 'edited')
        )
        result = self.undo(original, 1)
        self.assertNotEqual(result['status'], 'APPLIED')
        self.assertEqual(self.get('a.txt'), 'edited\n')

    def test_an_op_number_past_the_run_is_refused(self):
        self.put('a.txt', 'original\n')
        original = self.applied_run(replace_text('a.txt', 'original', 'edited'))
        result = self.undo(original, 5)
        self.assertNotEqual(result['status'], 'APPLIED')
        self.assertEqual(self.get('a.txt'), 'edited\n')

    def test_op_must_be_a_whole_number(self):
        result = self.stored_run(bundle('REVERT 20260101_000000', 'OP: two'))
        self.assertNotEqual(result['status'], 'APPLIED')


if __name__ == '__main__':
    unittest.main()