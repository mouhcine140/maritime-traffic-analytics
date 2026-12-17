
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import polars as pl
import psycopg


DATA_DIR = Path("data/processed")

POSITION_COLUMNS = [
    "mmsi",
    "base_date_time",
    "longitude",
    "latitude",
    "sog",
    "status",
    "vessel_name"
]

STATISTICS_COLUMNS = [
    "mmsi",
    "vessel_name",
    "point_count",
    "moored_seconds",
    "moving_seconds",
    "anchored_seconds",
    "unknown_seconds",
    "observed_seconds",
    "distance_nm",
    "distance_km",
    "excluded_gap_seconds",
    "rejected_segments"
]


def copy_parquet(cursor, source, table, columns):
    print(f"Loading {table}...")

    with TemporaryDirectory() as directory:
        csv_path = Path(directory) / "import.csv"

        pl.scan_parquet(source).select(columns).sink_csv(
            csv_path,
            datetime_format="%Y-%m-%d %H:%M:%S%:z"
        )

        column_names = ", ".join(columns)

        query = (
            f"COPY {table} ({column_names}) "
            "FROM STDIN WITH (FORMAT CSV, HEADER TRUE)"
        )

        with cursor.copy(query) as copy:
            with csv_path.open("rb") as file:
                while chunk := file.read(1024 * 1024):
                    copy.write(chunk)

    print(f"{table}: loaded")


def load_data(dataset_date=None):
    quality = json.loads(
        (DATA_DIR / "quality_report.json").read_text()
    )

    if dataset_date is None:
        dataset_date = quality["dataset_date"]

    if dataset_date != quality["dataset_date"]:
        raise ValueError("Dataset date mismatch")

    with psycopg.connect(
        host=os.getenv("DB_HOST", "db"),
        port=5432,
        dbname=os.getenv("POSTGRES_DB", "maritime"),
        user=os.getenv("POSTGRES_USER", "maritime"),
        password=os.environ["POSTGRES_PASSWORD"]
    ) as connection:

        with connection.cursor() as cursor:

            cursor.execute("""
                TRUNCATE TABLE
                    ais_positions,
                    vessel_statistics,
                    data_quality
            """)

            copy_parquet(
                cursor,
                DATA_DIR / "ais_cleaned.parquet",
                "ais_positions",
                POSITION_COLUMNS
            )

            copy_parquet(
                cursor,
                DATA_DIR / "vessel_statistics.parquet",
                "vessel_statistics",
                STATISTICS_COLUMNS
            )

            cursor.execute("""
                INSERT INTO data_quality (
                    dataset_date,
                    total_rows,
                    invalid_core_rows,
                    duplicate_key_rows,
                    valid_rows,
                    valid_percentage,
                    unique_vessels,
                    missing_sog,
                    missing_status
                )
                VALUES (
                    %(dataset_date)s,
                    %(total_rows)s,
                    %(invalid_core_rows)s,
                    %(duplicate_key_rows)s,
                    %(valid_rows)s,
                    %(valid_percentage)s,
                    %(unique_vessels)s,
                    %(missing_sog)s,
                    %(missing_status)s
                )
            """, {"dataset_date": dataset_date, **quality})

            cursor.execute(
                "SELECT COUNT(*) FROM ais_positions"
            )
            positions = cursor.fetchone()[0]

            cursor.execute("""
                SELECT COUNT(*), SUM(point_count)
                FROM vessel_statistics
            """)
            vessels, points = cursor.fetchone()

            if (
                positions != quality["valid_rows"]
                or vessels != quality["unique_vessels"]
                or points != positions
            ):
                raise ValueError("Database count mismatch")

    print("\n=== DATABASE IMPORT ===")
    print(f"Positions loaded: {positions:,}")
    print(f"Vessels loaded: {vessels:,}")
    print("Quality report loaded")
    print("Database validation: OK")


if __name__ == "__main__":
    load_data()
