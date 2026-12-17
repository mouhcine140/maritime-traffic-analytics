
import os
from datetime import date
from time import perf_counter
from ingestion import download_ais
from transformation import clean_data
from maritime_stats import calculate_statistics
from storage import load_data


def run_pipeline():
    start = perf_counter()

    dataset_date = date.fromisoformat(
        os.getenv("AIS_DATE", "2025-01-08")
    )

    if dataset_date.year != 2025:
        raise ValueError("Only 2025 AIS datasets are supported")

    dataset_date = dataset_date.isoformat()

    print(f"== AIS PIPELINE: {dataset_date} ===")

    print("\n[1/4] INGESTION")
    raw_path = download_ais(dataset_date)

    print("\n[2/4] TRANSFORMATION")
    cleaned_path = clean_data(raw_path, dataset_date)

    print("\n[3/4] STATISTICS")
    calculate_statistics(cleaned_path)

    print("\n[4/4] STORAGE")
    load_data(dataset_date)

    elapsed = perf_counter() - start

    print("\n=== PIPELINE COMPLETED ===")
    print(f"Dataset: {dataset_date}")
    print(f"Execution time: {elapsed:.2f} seconds")


if __name__ == "__main__":
    run_pipeline()
