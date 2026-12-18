
import csv
import io
import os
from collections import Counter
from pathlib import Path

import zstandard as zstd


FILE_PATH = Path("data/raw") / f"ais-{os.getenv('AIS_DATE', '2025-01-08')}.csv.zst"


def explore_data(path):
    total_rows = 0
    malformed_rows = 0
    missing_values = Counter()
    statuses = Counter()

    with path.open("rb") as compressed:
        decompressor = zstd.ZstdDecompressor()

        with decompressor.stream_reader(compressed) as reader:
            with io.TextIOWrapper(
                reader, encoding="utf-8-sig", newline=""
            ) as text:
                rows = csv.reader(text)
                columns = next(rows)

                print("=== COLUMNS ===")
                print(columns)

                status_index = next(
                    (i for i, name in enumerate(columns)
                     if name.strip().lower() == "status"),
                    None
                )

                print("\n=== SAMPLE ===")

                for row in rows:
                    total_rows += 1

                    if len(row) != len(columns):
                        malformed_rows += 1
                        continue

                    if total_rows <= 3:
                        print(dict(zip(columns, row)))

                    missing_values.update(
                        name
                        for name, value in zip(columns, row)
                        if not value.strip()
                    )

                    if status_index is not None:
                        statuses[row[status_index]] += 1

    print("\n=== DATA SUMMARY ===")
    print(f"Total rows: {total_rows:,}")
    print(f"Malformed rows: {malformed_rows:,}")
    print(f"Number of columns: {len(columns)}")

    print("\n=== EMPTY VALUES ===")
    for column in columns:
        print(f"{column}: {missing_values[column]:,}")

    print("\n=== NAVIGATION STATUS ===")
    for status, count in statuses.most_common():
        print(f"{status}: {count:,}")


if __name__ == "__main__":
    explore_data(FILE_PATH)
