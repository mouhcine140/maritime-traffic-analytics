
import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import polars as pl
from pipeline import transformation
from pipeline import maritime_stats
from pipeline import storage


class TestPipeline(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        temporary = TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)

        folder = Path(temporary.name)
        source = folder / "sample.csv"

        columns = [
            "mmsi", "base_date_time",
            "longitude", "latitude",
            "sog", "status", "vessel_name"
        ]

        rows = [
            ["111000111", "2025-01-08 00:00:00", 0, 0, 0, 5, "VESSEL A"],
            ["111000111", "2025-01-08 00:01:00", 0, 0, 6, 0, "VESSEL A"],
            ["111000111", "2025-01-08 00:02:00", 0.001, 0, 0, 1, "VESSEL A"],
            ["111000111", "2025-01-08 00:03:00", 0.001, 0, "", "", "VESSEL A"],
            ["111000111", "2025-01-08 00:04:00", 0.001, 0, 0, 0, "VESSEL A"],
            ["111000111", "2025-01-08 00:10:00", 0.001, 0, 10, 0, "VESSEL A"],
            ["111000111", "2025-01-08 00:11:00", 1, 0, 10, 0, "VESSEL A"],

            ["222000222", "2025-01-08 00:00:00", 100, 20, 103, 16, "VESSEL B"],

            # Duplicate observation
            ["111000111", "2025-01-08 00:00:00", 0, 0, 0, 5, "VESSEL A"],

            # Invalid coordinates
            ["333000333", "2025-01-08 00:00:00", 200, 0, 5, 0, "INVALID"],

            # Invalid MMSI
            ["123", "2025-01-08 00:00:00", 0, 0, 5, 0, "INVALID"],

            # Invalid timestamp
            ["444000444", "invalid-date", 0, 0, 5, 0, "INVALID"]
        ]

        with source.open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(columns)
            writer.writerows(reversed(rows))

        with patch.object(transformation, "OUTPUT_DIR", folder):
            cleaned_path = transformation.clean_data(
                source, "2025-01-08"
            )

        cls.cleaned = pl.read_parquet(cleaned_path)

        cls.quality = json.loads(
            (folder / "quality_report.json").read_text()
        )

        with patch.object(maritime_stats, "DATA_DIR", folder):
            cls.statistics = (
                maritime_stats.calculate_statistics(cleaned_path)
            )

        cls.vessel_a = cls.statistics.filter(
            pl.col("mmsi") == "111000111"
        ).row(0, named=True)

        cls.vessel_b = cls.statistics.filter(
            pl.col("mmsi") == "222000222"
        ).row(0, named=True)

    def test_invalid_rows_removed(self):
        self.assertEqual(self.quality["invalid_core_rows"], 3)

    def test_duplicates_removed(self):
        self.assertEqual(self.quality["duplicate_key_rows"], 1)
        self.assertEqual(self.cleaned.height, 8)

    def test_valid_percentage(self):
        self.assertEqual(
            self.quality["valid_percentage"], 66.67
        )

    def test_optional_invalid_values(self):
        vessel = self.cleaned.filter(
            pl.col("mmsi") == "222000222"
        ).row(0, named=True)

        self.assertIsNone(vessel["sog"])
        self.assertIsNone(vessel["status"])

    def test_point_count(self):
        self.assertEqual(self.vessel_a["point_count"], 7)
        self.assertEqual(self.vessel_b["point_count"], 1)
        self.assertEqual(self.statistics.height, 2)

    def test_moored_duration(self):
        self.assertEqual(self.vessel_a["moored_seconds"], 60)

    def test_moving_duration(self):
        self.assertEqual(self.vessel_a["moving_seconds"], 60)

    def test_anchored_duration(self):
        self.assertEqual(self.vessel_a["anchored_seconds"], 60)

    def test_unknown_duration(self):
        self.assertEqual(self.vessel_a["unknown_seconds"], 60)

    def test_duration_consistency(self):
        self.assertEqual(self.vessel_a["observed_seconds"], 240)

    def test_long_gap_excluded(self):
        self.assertEqual(
            self.vessel_a["excluded_gap_seconds"], 360
        )

    def test_impossible_speed_rejected(self):
        self.assertEqual(self.vessel_a["rejected_segments"], 1)

    def test_haversine_distance(self):
        self.assertAlmostEqual(
            self.vessel_a["distance_km"],
            0.111195,
            places=5
        )

    def test_single_position_vessel(self):
        self.assertEqual(self.vessel_b["distance_km"], 0)
        self.assertEqual(self.vessel_b["observed_seconds"], 0)


    def test_navigation_state_conflicts(self):
        data = pl.DataFrame({
            "status": [5, 5, 5, 1, 1, 6, None, None],
            "sog": [0.0, None, 5.0, 0.0, 0.0, 10.0, 8.0, 0.0],
            "calculated_speed": [
                0.0, 20.0, 5.0, 0.0,
                10.0, 10.0, 8.0, 0.0
            ]
        })

        states = data.select(
            maritime_stats.navigation_state().alias("state")
        )["state"].to_list()

        self.assertEqual(states, [
            "moored",
            "unknown",
            "unknown",
            "anchored",
            "unknown",
            "unknown",
            "moving",
            "unknown"
        ])

    def test_dataset_date_filter(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / "dates.csv"

            source.write_text(
                "mmsi,base_date_time,longitude,latitude,"
                "sog,status,vessel_name\n"
                "111000111,2025-01-08 12:00:00,0,0,0,5,VESSEL A\n"
                "111000111,2025-01-09 12:00:00,0,0,0,5,VESSEL A\n"
            )

            with patch.object(transformation, "OUTPUT_DIR", folder):
                cleaned_path = transformation.clean_data(
                    source, "2025-01-08"
                )

            cleaned = pl.read_parquet(cleaned_path)
            quality = json.loads(
                (folder / "quality_report.json").read_text()
            )

            self.assertEqual(cleaned.height, 1)
            self.assertEqual(quality["invalid_core_rows"], 1)
            self.assertEqual(quality["dataset_date"], "2025-01-08")
            self.assertEqual(quality["valid_percentage"], 50.0)

    def test_storage_date_mismatch(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)

            (folder / "quality_report.json").write_text(
                json.dumps({"dataset_date": "2025-01-08"})
            )

            with patch.object(storage, "DATA_DIR", folder):
                with patch.object(storage.psycopg, "connect") as connect:
                    with self.assertRaisesRegex(
                        ValueError, "Dataset date mismatch"
                    ):
                        storage.load_data("2025-01-09")

                    connect.assert_not_called()



if __name__ == "__main__":
    unittest.main()
