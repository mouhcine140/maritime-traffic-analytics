
from dates import selected_dates
from time import perf_counter
from ingestion import download_ais
from transformation import clean_data
from maritime_stats import calculate_statistics
from storage import load_data


def run_day(dataset_date):
    start = perf_counter()

    print(f"== AIS PIPELINE: {dataset_date} ===")

    print("\n[1/4] INGESTION")
    stage_start = perf_counter()
    raw_path = download_ais(dataset_date)
    print(f"[TIMING] ingestion: {perf_counter() - stage_start:.2f} seconds")

    print("\n[2/4] TRANSFORMATION")
    stage_start = perf_counter()
    cleaned_path = clean_data(raw_path, dataset_date)
    print(f"[TIMING] transformation: {perf_counter() - stage_start:.2f} seconds")

    print("\n[3/4] STATISTICS")
    stage_start = perf_counter()
    calculate_statistics(cleaned_path)
    print(f"[TIMING] statistics: {perf_counter() - stage_start:.2f} seconds")

    print("\n[4/4] STORAGE")
    stage_start = perf_counter()
    load_data(dataset_date)
    print(f"[TIMING] storage: {perf_counter() - stage_start:.2f} seconds")

    elapsed = perf_counter() - start

    print("\n=== PIPELINE COMPLETED ===")
    print(f"Dataset: {dataset_date}")
    print(f"Execution time: {elapsed:.2f} seconds")


def run_pipeline():
    for dataset_date in selected_dates():
        run_day(dataset_date)


if __name__ == "__main__":
    run_pipeline()
