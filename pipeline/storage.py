
import json
import os
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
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
    "dataset_date",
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

        export_start = perf_counter()
        pl.scan_parquet(source).select(columns).sink_csv(
            csv_path,
            datetime_format="%Y-%m-%d %H:%M:%S%:z"
        )

        print(f"[TIMING] {table} CSV export: {perf_counter() - export_start:.2f} seconds")

        column_names = ", ".join(columns)

        query = (
            f"COPY {table} ({column_names}) "
            "FROM STDIN WITH (FORMAT CSV, HEADER TRUE)"
        )

        copy_start = perf_counter()
        with cursor.copy(query) as copy:
            with csv_path.open("rb") as file:
                while chunk := file.read(1024 * 1024):
                    copy.write(chunk)

        print(f"[TIMING] {table} COPY: {perf_counter() - copy_start:.2f} seconds")

    print(f"{table}: loaded")


def load_data(dataset_date=None):
    dataset_date = dataset_date or os.getenv("AIS_DATE", "2025-01-08")
    day = date.fromisoformat(dataset_date)
    if day.year != 2025:
        raise ValueError("Only 2025 AIS datasets are supported")
    output_dir = DATA_DIR / day.isoformat()
    quality = json.loads(
        (output_dir / "quality_report.json").read_text()
    )
    if dataset_date != quality["dataset_date"]:
        raise ValueError("Dataset date mismatch")

    start = datetime.combine(day, time.min, tzinfo=timezone.utc)
    end = start + timedelta(days=1)

    with psycopg.connect(
        host=os.getenv("DB_HOST", "db"),
        port=5432,
        dbname=os.getenv("POSTGRES_DB", "maritime"),
        user=os.getenv("POSTGRES_USER", "maritime"),
        password=os.environ["POSTGRES_PASSWORD"]
    ) as connection:

        with connection.cursor() as cursor:

            delete_start = perf_counter()
            # Replace only the selected day, within one transaction.
            cursor.execute("""
                DELETE FROM ais_positions
                WHERE base_date_time >= %s AND base_date_time < %s
            """, (start, end))
            cursor.execute(
                "DELETE FROM vessel_statistics WHERE dataset_date = %s",
                (day,)
            )
            cursor.execute(
                "DELETE FROM data_quality WHERE dataset_date = %s",
                (day,)
            )

            print(f"[TIMING] delete selected day: {perf_counter() - delete_start:.2f} seconds")

            copy_parquet(
                cursor,
                output_dir / "ais_cleaned.parquet",
                "ais_positions",
                POSITION_COLUMNS
            )

            copy_parquet(
                cursor,
                output_dir / "vessel_statistics.parquet",
                "vessel_statistics",
                STATISTICS_COLUMNS
            )

            validation_start = perf_counter()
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
                "SELECT COUNT(*) FROM ais_positions "
                "WHERE base_date_time >= %s AND base_date_time < %s",
                (start, end)
            )
            positions = cursor.fetchone()[0]

            cursor.execute("""
                SELECT COUNT(*), COALESCE(SUM(point_count), 0)
                FROM vessel_statistics
                WHERE dataset_date = %s
            """, (day,))
            vessels, points = cursor.fetchone()

            if (
                positions != quality["valid_rows"]
                or vessels != quality["unique_vessels"]
                or points != positions
            ):
                raise ValueError("Database count mismatch")

            print(f"[TIMING] quality insert and validation: {perf_counter() - validation_start:.2f} seconds")

        commit_start = perf_counter()

    print(f"[TIMING] commit and connection close: {perf_counter() - commit_start:.2f} seconds")

    print("\n=== DATABASE IMPORT ===")
    print(f"Positions loaded: {positions:,}")
    print(f"Vessels loaded: {vessels:,}")
    print("Quality report loaded")
    print("Database validation: OK")


if __name__ == "__main__":
    load_data()
