"""WHY: is accepted on every operation and kept to one short line.

Role: check · Part of: forge/tests · Entry
"""

import shutil
import unittest

from forge_case import ForgeCase, bundle


class WhyDirective(ForgeCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(shutil.rmtree, self.project_root)

    def test_why_is_accepted_on_edits_reads_and_runs(self):
        self.put('a.txt', 'one\n')
        self.put('hello.py', 'print("hi")\n')
        run = self.run_bundle(
            bundle(
                'REPLACE a.txt',
                'WHY: one becomes two for the test',
                'BEGIN_OLD',
                'one',
                'END_OLD',
                'BEGIN_NEW',
                'two',
                'END_NEW',
            )
            + '\n\n'
            + bundle('READ a.txt', 'WHY: check the edit landed')
            + '\n\n'
            + bundle('RUN hello.py', 'WHY: the script still runs')
        )
        self.assertEqual(run['status'], 'APPLIED', msg=repr(run.get('errors')))
        self.assertEqual(self.get('a.txt'), 'two\n')

    def test_an_empty_why_is_refused_before_anything_runs(self):
        self.put('a.txt', 'one\n')
        run = self.run_bundle(
            bundle('WRITE a.txt', 'WHY:   ', 'CONFIRM: overwrite',
                   'BEGIN_BODY', 'two', 'END_BODY')
        )
        self.assertNotEqual(run['status'], 'APPLIED')
        self.assertEqual(self.get('a.txt'), 'one\n')

    def test_a_long_why_is_refused(self):
        run = self.run_bundle(bundle('READ a.txt', 'WHY: ' + 'x' * 200))
        self.assertNotEqual(run['status'], 'APPLIED')

    def test_why_twice_is_refused(self):
        run = self.run_bundle(
            bundle('READ a.txt', 'WHY: first', 'WHY: second')
        )
        self.assertNotEqual(run['status'], 'APPLIED')


if __name__ == '__main__':
    unittest.main()