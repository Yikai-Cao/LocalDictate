"""Exercise model installation without network access or large files."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import model_download as m


class ModelTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.path = self.folder / 'sample'
        self.part = self.folder / 'sample.part'
        self.data = b'valid-data'
        files = {'sample': [len(self.data), hashlib.sha256(self.data).hexdigest()]}
        manifest = patch.object(m, 'FILES', files)
        manifest.start()
        self.addCleanup(manifest.stop)
        self.worker = m.Download(self.folder)

    def test_reuse(self):
        self.path.write_bytes(self.data)
        with patch.object(self.worker, 'transfer') as transfer:
            self.worker.run()
            transfer.assert_not_called()
        self.assertEqual(self.worker.done, len(self.data))

    def test_resume(self):
        self.part.write_bytes(self.data[:2])
        with patch('model_download.subprocess.Popen') as curl:
            def start(args, **kwargs):
                self.assertIn('-C', args)
                self.assertGreaterEqual(int(args[args.index('--max-filesize') + 1]), 1024 * 1024)
                with self.part.open('ab') as f:
                    f.write(self.data[2:])
                return curl.return_value
            curl.side_effect = start
            curl.return_value.__enter__.return_value.returncode = 0
            self.worker.run()
        self.assertIsNone(self.worker.error)
        self.assertEqual(self.path.read_bytes(), self.data)
        self.assertFalse(self.part.exists())

    def test_checksum_rejects_corruption(self):
        with patch.object(self.worker, 'transfer', side_effect=lambda *a: self.part.write_bytes(b'wrong-data')):
            self.worker.run()
        self.assertIsInstance(self.worker.error, ValueError)
        self.assertFalse(self.path.exists())
        self.assertFalse(self.part.exists())

    def test_cancel_keeps_partial(self):
        self.part.write_bytes(self.data[:2])
        self.worker.cancel.set()
        self.worker.run()
        self.assertFalse(self.path.exists())
        self.assertTrue(self.part.exists())


if __name__ == '__main__':
    unittest.main()
