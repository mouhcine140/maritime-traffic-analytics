import os
from datetime import date, timedelta


def selected_dates():
    start = os.getenv("AIS_START_DATE", "")
    end = os.getenv("AIS_END_DATE", "")

    if start or end:
        if not start or not end:
            raise ValueError("Both AIS_START_DATE and AIS_END_DATE are required")
        first = date.fromisoformat(start)
        last = date.fromisoformat(end)
    else:
        first = last = date.fromisoformat(
            os.getenv("AIS_DATE", "2025-01-08")
        )

    if first.year != 2025 or last.year != 2025:
        raise ValueError("Only 2025 AIS datasets are supported")
    if first > last:
        raise ValueError("Start date must not be after end date")

    return [
        (first + timedelta(days=offset)).isoformat()
        for offset in range((last - first).days + 1)
    ]
