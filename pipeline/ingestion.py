import os
from pathlib import Path
from time import sleep

import requests


BASE_URL = "https://noaaocm.blob.core.windows.net/ais/csv2/csv2025"
DATA_DIR = Path("data/raw")
MAX_ATTEMPTS = 3
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


def download_ais(date="2025-01-08"):
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    filename = f"ais-{date}.csv.zst"
    url = f"{BASE_URL}/{filename}"
    destination = DATA_DIR / filename

    if destination.is_file() and destination.stat().st_size > 0:
        print(f"File already downloaded: {destination}")
        return destination

    temporary = destination.with_suffix(".part")

    for attempt in range(1, MAX_ATTEMPTS + 1):
        print(f"Downloading {filename} (attempt {attempt}/{MAX_ATTEMPTS})...")

        try:
            with requests.get(
                url, stream=True, timeout=(10, 60),
                headers={"Accept-Encoding": "identity"}
            ) as response:
                response.raise_for_status()

                with temporary.open("wb") as file:
                    for chunk in response.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            file.write(chunk)

                size = temporary.stat().st_size
                expected = response.headers.get("Content-Length")
                encoding = response.headers.get("Content-Encoding", "identity")

                if size == 0 or (
                    expected is not None
                    and encoding.lower() == "identity"
                    and size != int(expected)
                ):
                    raise requests.exceptions.ChunkedEncodingError(
                        "Empty or incomplete download"
                    )

            temporary.replace(destination)
            print(f"Download completed: {destination}")
            print(f"Size: {size / 1e6:.2f} MB")
            return destination

        except requests.exceptions.RequestException as error:
            retryable = isinstance(error, (
                requests.exceptions.ConnectionError,
                requests.exceptions.Timeout,
                requests.exceptions.ChunkedEncodingError,
            )) and not isinstance(error, requests.exceptions.SSLError)

            if isinstance(error, requests.exceptions.HTTPError):
                retryable = (
                    error.response is not None
                    and error.response.status_code in RETRYABLE_STATUS
                )

            if not retryable or attempt == MAX_ATTEMPTS:
                raise

            print(f"Download failed: {error}. Retrying...")

        finally:
            temporary.unlink(missing_ok=True)

        sleep(2 ** attempt)


if __name__ == "__main__":
    download_ais(os.getenv("AIS_DATE", "2025-01-08"))
