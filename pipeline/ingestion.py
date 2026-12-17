
from pathlib import Path

import requests


BASE_URL = "https://noaaocm.blob.core.windows.net/ais/csv2/csv2025"
DATA_DIR = Path("data/raw")


def download_ais(date="2025-01-08"):
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    filename = f"ais-{date}.csv.zst"
    url = f"{BASE_URL}/{filename}"
    destination = DATA_DIR / filename

    if destination.exists():
        print(f"File already downloaded: {destination}")
        return destination

    temporary = destination.with_suffix(".part")

    print(f"Downloading {filename}...")

    with requests.get(
        url, stream=True, timeout=(10, 60)
    ) as response:
        response.raise_for_status()

        with temporary.open("wb") as file:
            for chunk in response.iter_content(
                chunk_size=1024 * 1024
            ):
                if chunk:
                    file.write(chunk)

    temporary.replace(destination)

    print(f"Download completed: {destination}")
    print(f"Size: {destination.stat().st_size / 1e6:.2f} MB")

    return destination


if __name__ == "__main__":
    download_ais()
