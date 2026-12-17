import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

import requests
from pipeline import ingestion


class TestIngestion(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.destination = self.folder / "ais-2025-01-08.csv.zst"
        self.temporary = self.destination.with_suffix(".part")

        for name, value in [("DATA_DIR", self.folder), ("sleep", MagicMock())]:
            patcher = patch.object(ingestion, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

        patcher = patch.object(ingestion.requests, "get")
        self.get = patcher.start()
        self.addCleanup(patcher.stop)

    def response(self, chunks, length):
        response = MagicMock()
        response.__enter__.return_value = response
        response.headers = {"Content-Length": str(length)}
        response.iter_content.return_value = chunks
        return response

    def test_download_success(self):
        self.get.return_value = self.response([b"abc", b"def"], 6)
        self.assertEqual(ingestion.download_ais(), self.destination)
        self.assertEqual(self.destination.read_bytes(), b"abcdef")
        self.assertFalse(self.temporary.exists())

    def test_existing_file_reused(self):
        self.destination.write_bytes(b"cached")
        self.assertEqual(ingestion.download_ais(), self.destination)
        self.get.assert_not_called()

    def test_empty_cached_file_replaced(self):
        self.destination.touch()
        self.get.return_value = self.response([b"abc"], 3)
        ingestion.download_ais()
        self.assertEqual(self.destination.read_bytes(), b"abc")

    def test_interrupted_download_retried(self):
        def interrupted():
            yield b"abc"
            raise requests.exceptions.ConnectionError("network lost")

        self.get.side_effect = [
            self.response(interrupted(), 6),
            self.response([b"abcdef"], 6),
        ]
        ingestion.download_ais()
        self.assertEqual(self.get.call_count, 2)
        self.assertEqual(self.destination.read_bytes(), b"abcdef")
        self.assertFalse(self.temporary.exists())

    def test_incomplete_download_rejected(self):
        self.get.return_value = self.response([b"abc"], 6)
        with self.assertRaises(requests.exceptions.ChunkedEncodingError):
            ingestion.download_ais()
        self.assertEqual(self.get.call_count, 3)
        self.assertFalse(self.destination.exists())
        self.assertFalse(self.temporary.exists())

    def test_not_found_not_retried(self):
        response = self.response([], 0)
        http_response = requests.Response()
        http_response.status_code = 404
        response.raise_for_status.side_effect = requests.exceptions.HTTPError(
            "not found", response=http_response
        )
        self.get.return_value = response
        with self.assertRaises(requests.exceptions.HTTPError):
            ingestion.download_ais()
        self.get.assert_called_once()
        self.assertFalse(self.destination.exists())


if __name__ == "__main__":
    unittest.main()
