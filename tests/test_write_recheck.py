"""A host callback must not invalidate the final disk check.

Role: check · Part of: forge/tests · Entry
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from forge.core import file_safety, host_hooks, recovery


class WriteRecheckTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        self.path = Path(self.root) / 'notes.txt'
        self.path.write_bytes(b'original')

    def change_disk(self, path):
        Path(path).write_bytes(b'external')

    def check_disk(self):
        self.assertEqual(self.path.read_bytes(), b'external')
        self.assertEqual(
            list(self.path.parent.iterdir()),
            [self.path],
        )

    def test_edit_preserves_intervening_write(self):
        source = file_safety.load_for_edit(str(self.path))
        with patch.object(host_hooks, 'before_write', self.change_disk):
            with self.assertRaisesRegex(OSError, 'File changed'):
                file_safety.commit_edit(source, 'replacement')
        self.check_disk()

    def test_recovery_preserves_intervening_write(self):
        entry = {
            'relative': self.path.name,
            'current': recovery._state(self.root, self.path.name),
            'restore_exists': True,
            'restore_text': 'older',
        }
        with patch.object(host_hooks, 'before_write', self.change_disk):
            with self.assertRaises(recovery.RecoveryRefused):
                recovery._install(self.root, entry)
        self.check_disk()


if __name__ == '__main__':
    unittest.main(verbosity=2)