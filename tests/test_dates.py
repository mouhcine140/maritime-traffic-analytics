import os
import unittest
from unittest.mock import patch
from pipeline.dates import selected_dates


class TestDates(unittest.TestCase):
    def test_default_day(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(selected_dates(), ["2025-01-08"])

    def test_single_day(self):
        with patch.dict(os.environ, {"AIS_DATE": "2025-08-15"}, clear=True):
            self.assertEqual(selected_dates(), ["2025-08-15"])

    def test_inclusive_period(self):
        with patch.dict(os.environ, {
            "AIS_START_DATE": "2025-01-30", "AIS_END_DATE": "2025-02-01"
        }, clear=True):
            self.assertEqual(selected_dates(), ["2025-01-30", "2025-01-31", "2025-02-01"])

    def test_full_year(self):
        with patch.dict(os.environ, {
            "AIS_START_DATE": "2025-01-01", "AIS_END_DATE": "2025-12-31"
        }, clear=True):
            days = selected_dates()
            self.assertEqual(len(days), 365)
            self.assertEqual(days[0], "2025-01-01")
            self.assertEqual(days[-1], "2025-12-31")

    def test_invalid_period(self):
        for start, end in [("2025-01-10", "2025-01-08"),
                           ("2025-12-31", "2026-01-01"),
                           ("2025-01-08", "")]:
            with self.subTest(start=start, end=end):
                with patch.dict(os.environ, {
                    "AIS_START_DATE": start, "AIS_END_DATE": end
                }, clear=True):
                    with self.assertRaises(ValueError):
                        selected_dates()
