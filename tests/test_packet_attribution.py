"""Packet explanations must agree with execution decisions.

Role: check · Part of: forge/tests · Entry
"""

import unittest

from forge_case import ForgeCase, bundle
from forge.core.protocol.packet import _failure_lines, _outcome_line


class ExecutionAttribution(ForgeCase):
    def test_failed_read_does_not_steal_gate_attribution(self):
        self.put('fail.py', 'raise SystemExit(1)\n')

        run = self.run_bundle(bundle(
            'RUN fail.py',
            'STOP_ON_FAIL: yes',
            '',
            'READ missing_notes.txt',
            '',
            'WRITE release.txt',
            'BEGIN_BODY',
            'release',
            'END_BODY',
        ))

        results = run['results']
        self.assertEqual(len(results), 3)
        self.assertEqual(results[0]['status'], 'FAILED_RUNTIME')
        self.assertNotEqual(results[1]['status'], 'APPLIED')
        self.assertEqual(results[2]['status'], 'SKIPPED_AFTER_FAILURE')
        self.assertEqual(results[2]['blocked_by'], 1)

        explanation = '\n'.join(_failure_lines(results))
        self.assertIn('STOP_ON_FAIL gate', explanation)
        self.assertIn('op 3.', explanation)
        self.assertLess(
            explanation.index('Skipped because of it'),
            explanation.index('Op 2 '),
        )


class PacketAttribution(unittest.TestCase):
    def test_separate_blockers_keep_their_own_skips(self):
        results = [
            {'op': 'RUN', 'status': 'FAILED_RUNTIME'},
            {'op': 'WRITE', 'status': 'SKIPPED_AFTER_FAILURE',
             'blocked_by': 1},
            {'op': 'SEARCH', 'status': 'FAILED_EXPECTATION'},
            {'op': 'WRITE', 'status': 'SKIPPED_AFTER_FAILURE',
             'blocked_by': 3},
        ]
        text = '\n'.join(_failure_lines(results))
        self.assertIn('Skipped because of it: op 2.', text)
        self.assertIn('Skipped because of it: op 4.', text)
        self.assertLess(text.index('op 2.'), text.index('Op 3 '))

    def test_older_results_do_not_guess_a_cause(self):
        results = [
            {'op': 'RUN', 'status': 'FAILED_RUNTIME'},
            {'op': 'READ', 'status': 'FAILED_NOT_FOUND'},
            {'op': 'WRITE', 'status': 'SKIPPED_AFTER_FAILURE'},
        ]
        text = '\n'.join(_failure_lines(results))
        self.assertIn('Skipped after an earlier failure: op 3.', text)
        self.assertNotIn('Skipped because of it', text)

    def test_stale_only_outcome_does_not_claim_a_failure(self):
        line = _outcome_line([
            {'status': 'SKIPPED_STALE_READ'},
            {'status': 'SKIPPED_AFTER_FAILURE'},
        ])
        self.assertIn('0 failed', line)
        self.assertIn('2 skipped', line)
        self.assertIn('first skip at op 1', line)
        self.assertNotIn('first failure', line)

    def test_first_failure_ignores_earlier_skips(self):
        line = _outcome_line([
            {'status': 'SKIPPED_STALE_READ'},
            {'status': 'FAILED_NOT_FOUND'},
        ])
        self.assertIn('1 failed', line)
        self.assertIn('first failure at op 2', line)


if __name__ == '__main__':
    unittest.main(verbosity=2)