from datetime import date, datetime, time, timedelta, timezone

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Path
from database import query


app = FastAPI(
    title="Maritime Traffic Analytics",
    description="REST API for maritime AIS statistics",
    version="1.1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None
)


def selected_period(start_date: date | None = None, end_date: date | None = None):
    if start_date is None:
        if end_date is not None:
            raise HTTPException(422, "start_date is required with end_date")
        latest = query("SELECT MAX(dataset_date) AS day FROM data_quality", one=True)
        start_date = latest["day"]
        if start_date is None:
            raise HTTPException(503, "Dataset not loaded")

    end_date = end_date or start_date
    if start_date.year != 2025 or end_date.year != 2025 or start_date > end_date:
        raise HTTPException(422, "Invalid period: select dates in 2025")

    result = query(
        "SELECT COUNT(*) AS loaded_days FROM data_quality WHERE dataset_date BETWEEN %s AND %s",
        (start_date, end_date), one=True
    )
    if result["loaded_days"] == 0:
        raise HTTPException(404, "No dataset loaded for this period")
    return start_date, end_date


def period_info(period):
    start, end = period
    return {
        "dataset_date": start if start == end else None,
        "start_date": start,
        "end_date": end,
        "requested_days": (end - start).days + 1
    }


# stat d'agregation journaliere par MMSI, pas par ranger ou jour .
VESSEL_AGGREGATION = """
    SELECT mmsi,
        (array_agg(vessel_name ORDER BY dataset_date DESC)
            FILTER (WHERE vessel_name IS NOT NULL))[1] AS vessel_name,
        SUM(point_count) AS point_count,
        SUM(moored_seconds) AS moored_seconds,
        SUM(moving_seconds) AS moving_seconds,
        SUM(anchored_seconds) AS anchored_seconds,
        SUM(unknown_seconds) AS unknown_seconds,
        SUM(observed_seconds) AS observed_seconds,
        SUM(excluded_gap_seconds) AS excluded_gap_seconds,
        SUM(rejected_segments) AS rejected_segments,
        SUM(distance_nm) AS distance_nm,
        SUM(distance_km) AS distance_km
    FROM vessel_statistics
    WHERE dataset_date BETWEEN %s AND %s
    GROUP BY mmsi
"""


@app.get("/api/health")
def health():
    try:
        result = query(
            "SELECT EXISTS (SELECT 1 FROM data_quality) AS ready",
            one=True
        )
    except psycopg.Error:
        raise HTTPException(503, "Database unavailable")

    if not result["ready"]:
        raise HTTPException(503, "Dataset not loaded")
    return {"status": "ok", "database": "ready"}


@app.get("/api/datasets")
def datasets():
    return query("""
        SELECT dataset_date, valid_rows, unique_vessels
        FROM data_quality ORDER BY dataset_date
    """)


@app.get("/api/stats/summary")
def summary(period=Depends(selected_period)):
    result = query("""
        SELECT
            q.loaded_days,
            q.total_points,
            s.total_vessels,
            q.valid_percentage,
            s.moored_hours,
            s.moving_hours,
            s.anchored_hours,
            s.unknown_hours,
            s.excluded_gap_hours,
            s.rejected_segments,
            s.total_distance_nm
        FROM (
            SELECT COUNT(*) AS loaded_days,
                SUM(valid_rows) AS total_points,
                COALESCE(ROUND(SUM(valid_rows) * 100.0 /
                    NULLIF(SUM(total_rows), 0), 2), 0) AS valid_percentage
            FROM data_quality
            WHERE dataset_date BETWEEN %s AND %s
        ) q
        CROSS JOIN (
            SELECT COUNT(DISTINCT mmsi) AS total_vessels,
                ROUND(COALESCE(SUM(moored_seconds), 0) / 3600.0, 2) AS moored_hours,
                ROUND(COALESCE(SUM(moving_seconds), 0) / 3600.0, 2) AS moving_hours,
                ROUND(COALESCE(SUM(anchored_seconds), 0) / 3600.0, 2) AS anchored_hours,
                ROUND(COALESCE(SUM(unknown_seconds), 0) / 3600.0, 2) AS unknown_hours,
                ROUND(COALESCE(SUM(excluded_gap_seconds), 0) / 3600.0, 2) AS excluded_gap_hours,
                COALESCE(SUM(rejected_segments), 0) AS rejected_segments,
                ROUND(COALESCE(SUM(distance_nm), 0)::numeric, 2) AS total_distance_nm
            FROM vessel_statistics
            WHERE dataset_date BETWEEN %s AND %s
        ) s
    """, (*period, *period), one=True)
    return {**period_info(period), **result}


@app.get("/api/stats/top-distance")
def top_distance(period=Depends(selected_period)):
    return query(f"""
        SELECT mmsi, vessel_name, point_count,
            ROUND(distance_nm::numeric, 2) AS distance_nm,
            ROUND(distance_km::numeric, 2) AS distance_km
        FROM ({VESSEL_AGGREGATION}) v
        ORDER BY v.distance_nm DESC, mmsi
        LIMIT 5
    """, period)


@app.get("/api/stats/quality")
def quality(period=Depends(selected_period)):
    result = query("""
        SELECT COUNT(*) AS loaded_days,
            SUM(total_rows) AS total_rows,
            SUM(invalid_core_rows) AS invalid_core_rows,
            SUM(duplicate_key_rows) AS duplicate_key_rows,
            SUM(valid_rows) AS valid_rows,
            COALESCE(ROUND(SUM(valid_rows) * 100.0 /
                NULLIF(SUM(total_rows), 0), 2), 0) AS valid_percentage,
            (SELECT COUNT(DISTINCT mmsi) FROM vessel_statistics
                WHERE dataset_date BETWEEN %s AND %s) AS unique_vessels,
            SUM(missing_sog) AS missing_sog,
            SUM(missing_status) AS missing_status
        FROM data_quality WHERE dataset_date BETWEEN %s AND %s
    """, (*period, *period), one=True)
    return {**period_info(period), **result}


@app.get("/api/vessels")
def vessels(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    period=Depends(selected_period)
):
    return query(f"""
        SELECT mmsi, vessel_name, point_count, distance_nm
        FROM ({VESSEL_AGGREGATION}) v
        ORDER BY mmsi LIMIT %s OFFSET %s
    """, (*period, limit, offset))


@app.get("/api/vessels/{mmsi}")
def vessel(mmsi: str = Path(pattern=r"^[0-9]{9}$"), period=Depends(selected_period)):
    result = query(f"""
        SELECT * FROM ({VESSEL_AGGREGATION}) v WHERE mmsi = %s
    """, (*period, mmsi), one=True)
    if result is None:
        raise HTTPException(404, "Vessel not found")
    return result


@app.get("/api/vessels/{mmsi}/positions")
def positions(
    mmsi: str = Path(pattern=r"^[0-9]{9}$"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    period=Depends(selected_period)
):
    first, last = period
    start = datetime.combine(first, time.min, tzinfo=timezone.utc)
    end = datetime.combine(last + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return query("""
        SELECT base_date_time, latitude, longitude, sog, status
        FROM ais_positions
        WHERE mmsi = %s AND base_date_time >= %s AND base_date_time < %s
        ORDER BY base_date_time LIMIT %s OFFSET %s
    """, (mmsi, start, end, limit, offset))
