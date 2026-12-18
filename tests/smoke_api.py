
import json
import os
from urllib.request import urlopen
from urllib.error import HTTPError


BASE_URL = os.getenv(
    "API_URL",
    "http://localhost:8080"
)


def get_json(path):
    with urlopen(BASE_URL + path, timeout=30) as response:
        assert response.status == 200
        return json.load(response)


def check_error(path, expected_status):
    try:
        get_json(path)
    except HTTPError as error:
        assert error.code == expected_status
    else:
        raise AssertionError(
            f"Expected HTTP {expected_status}: {path}"
        )


def run_tests():
    health = get_json("/api/health")
    assert health["status"] == "ok"
    print("PASS: Gateway and database health")

    summary = get_json("/api/stats/summary")
    quality = get_json("/api/stats/quality")

    assert summary["total_points"] > 0
    assert summary["total_vessels"] > 0
    assert summary["total_points"] == quality["valid_rows"]
    assert summary["total_vessels"] == quality["unique_vessels"]
    assert 0 <= summary["valid_percentage"] <= 100

    print("PASS: Summary and data quality")

    datasets = get_json("/api/datasets")
    assert datasets
    dates = [item["dataset_date"] for item in datasets]
    assert dates == sorted(set(dates))
    assert summary["dataset_date"] == dates[-1]

    period = f"?start_date={dates[0]}&end_date={dates[-1]}"
    combined = get_json("/api/stats/summary" + period)
    combined_quality = get_json("/api/stats/quality" + period)
    assert combined["loaded_days"] == len(dates)
    assert combined["total_points"] == sum(item["valid_rows"] for item in datasets)
    assert combined["total_vessels"] == combined_quality["unique_vessels"]
    assert combined["total_vessels"] <= sum(item["unique_vessels"] for item in datasets)
    assert combined["total_points"] == combined_quality["valid_rows"]
    check_error("/api/stats/summary?start_date=2026-01-01", 422)
    check_error("/api/stats/summary?start_date=2025-02-01&end_date=2025-01-01", 422)
    print("PASS: Dataset history and period filters")

    top = get_json("/api/stats/top-distance")

    assert len(top) == min(5, summary["total_vessels"])

    distances = [v["distance_nm"] for v in top]

    assert distances == sorted(distances, reverse=True)
    assert all(d >= 0 for d in distances)

    print("PASS: Top distance ranking")

    vessels = get_json("/api/vessels?limit=3")
    assert 0 < len(vessels) <= 3

    mmsi = top[0]["mmsi"]

    vessel = get_json(f"/api/vessels/{mmsi}")
    assert vessel["mmsi"] == mmsi
    assert vessel["point_count"] == top[0]["point_count"]

    positions = get_json(
        f"/api/vessels/{mmsi}/positions?limit=3"
    )

    assert 0 < len(positions) <= 3

    print("PASS: Vessel details and positions")

    check_error("/api/vessels/000000000", 404)
    check_error("/api/vessels/abc", 422)
    check_error("/api/vessels?limit=1001", 422)

    print("PASS: API error handling")

    print("\nALL SMOKE TESTS PASSED")


if __name__ == "__main__":
    run_tests()
