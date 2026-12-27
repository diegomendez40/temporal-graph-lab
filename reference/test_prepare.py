import gzip
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from data import prepare, read_events


class PreparationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.archive = Path(folder.name) / "cache/messages.gz"
        self.output = Path(folder.name) / "events.csv"

    def test_download_only_once_and_preserve_original_row_numbers(self):
        compressed = gzip.compress(b"3 4 120\n1 2 0\n1 2 0\n")
        digest = hashlib.sha256(compressed).hexdigest()
        with (
            patch.object(prepare, "SHA256", digest),
            patch.object(prepare, "EXPECTED", (3, 4)),
            patch("urllib.request.urlopen", return_value=io.BytesIO(compressed)) as urlopen,
        ):
            prepare.prepare(self.archive, self.output)
            prepare.prepare(self.archive, self.output)
        urlopen.assert_called_once()
        self.assertEqual(self.archive.read_bytes(), compressed)
        self.assertEqual(
            self.output.read_bytes(),
            b"event_id,src,dst,ts\n1,3,4,120\n2,1,2,0\n3,1,2,0\n",
        )
        self.assertEqual(read_events(self.output), [(1, 3, 4, 120), (2, 1, 2, 0), (3, 1, 2, 0)])

    def test_bad_download_never_becomes_a_cached_archive(self):
        with patch("urllib.request.urlopen", return_value=io.BytesIO(b"bad download")):
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                prepare.prepare(self.archive, self.output)
        self.assertFalse(self.archive.exists())
        self.assertFalse(self.output.exists())

    def test_invalid_cached_source_preserves_existing_output(self):
        self.archive.parent.mkdir()
        self.archive.write_bytes(b"bad cache")
        self.output.write_bytes(b"old result")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            prepare.prepare(self.archive, self.output)
        self.assertEqual(self.output.read_bytes(), b"old result")

    def test_unexpected_size_preserves_existing_output(self):
        self.archive.parent.mkdir()
        archive = gzip.compress(b"1 2 0\n")
        self.archive.write_bytes(archive)
        self.output.write_bytes(b"old result")
        with patch.object(prepare, "SHA256", hashlib.sha256(archive).hexdigest()):
            with self.assertRaisesRegex(ValueError, "unexpected CollegeMsg size"):
                prepare.prepare(self.archive, self.output)
        self.assertEqual(self.output.read_bytes(), b"old result")

    def test_bad_csv(self):
        for text, error in (
            ("foo,bar\n", "expected header"),
            ("event_id,src,dst,ts\n1,2,3\n", "expected four integers"),
            ("event_id,src,dst,ts\n1,2,3,4\n1,2,3,5\n", "duplicate event_id"),
        ):
            with self.subTest(text=text):
                self.output.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, error):
                    read_events(self.output)
