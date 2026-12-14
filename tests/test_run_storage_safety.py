"""Interrupted run storage must preserve useful recovery information.

Role: check · Part of: forge/tests · Entry
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from forge_case import ForgeCase, bundle
from forge.core import recovery, run_storage


class AtomicArtifactTests(unittest.TestCase):
    def test_encoding_failure_preserves_previous_artifact(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'packet.txt'
            path.write_bytes(b'previous')

            with self.assertRaises(UnicodeEncodeError):
                run_storage._write(str(path), chr(0xD800))

            self.assertEqual(path.read_bytes(), b'previous')
            self.assertEqual(list(Path(folder).iterdir()), [path])

    def test_replace_failure_cleans_staging_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'manifest.json'
            path.write_bytes(b'previous')

            with patch.object(
                os, 'replace', side_effect=OSError('simulated failure')
            ):
                with self.assertRaises(OSError):
                    run_storage._write(str(path), 'replacement')

            self.assertEqual(path.read_bytes(), b'previous')
            self.assertEqual(list(Path(folder).iterdir()), [path])

    def test_successful_artifact_replacement(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'packet.txt'
            path.write_bytes(b'previous')
            run_storage._write(str(path), 'new text\n')
            self.assertEqual(path.read_bytes(), b'new text\n')
            self.assertEqual(list(Path(folder).iterdir()), [path])


class EarlyManifestTests(ForgeCase):
    def test_bundle_storage_failure_leaves_recoverable_manifest(self):
        self.put('notes.txt', 'original\n')
        run = self.run_bundle(bundle(
            'REPLACE notes.txt',
            'BEGIN_OLD',
            'original',
            'END_OLD',
            'BEGIN_NEW',
            'edited',
            'END_NEW',
        ))
        self.assertEqual(run['status'], 'APPLIED')
        self.assertEqual(self.get('notes.txt'), 'edited\n')

        original_write = run_storage._write
        directories = []

        def interrupted_write(path, text):
            if os.path.basename(path) == 'bundle.txt':
                directories.append(os.path.dirname(path))
                raise OSError('simulated bundle storage interruption')
            original_write(path, text)

        with patch.object(run_storage, '_write', interrupted_write):
            with self.assertRaisesRegex(OSError, 'simulated bundle'):
                run_storage.write_run(run)

        self.assertEqual(len(directories), 1)
        directory = directories[0]
        manifest_path = Path(directory) / 'manifest.json'
        self.assertTrue(manifest_path.is_file())

        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        ok, message = recovery.restore_manifest(
            self.project_root,
            directory,
            manifest,
        )
        self.assertTrue(ok, message)
        self.assertEqual(self.get('notes.txt'), 'original\n')


if __name__ == '__main__':
    unittest.main(verbosity=2)