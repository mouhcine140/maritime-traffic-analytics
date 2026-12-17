
import psycopg
from fastapi import FastAPI, HTTPException, Query, Path
from database import query


app = FastAPI(
    title="Maritime Traffic Analytics",
    description="REST API for maritime AIS statistics",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None
)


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


@app.get("/api/stats/summary")
def summary():
    result = query("""
        SELECT
            q.dataset_date,
            q.valid_rows AS total_points,
            q.unique_vessels AS total_vessels,
            q.valid_percentage,
            s.moored_hours,
            s.moving_hours,
            s.anchored_hours,
            s.unknown_hours,
            s.excluded_gap_hours,
            s.rejected_segments,
            s.total_distance_nm
        FROM data_quality q
        CROSS JOIN (
            SELECT
                ROUND(SUM(moored_seconds) / 3600.0, 2)
                    AS moored_hours,
                ROUND(SUM(moving_seconds) / 3600.0, 2)
                    AS moving_hours,
                ROUND(SUM(anchored_seconds) / 3600.0, 2)
                    AS anchored_hours,
                ROUND(SUM(unknown_seconds) / 3600.0, 2)
                    AS unknown_hours,
                ROUND(SUM(excluded_gap_seconds) / 3600.0, 2)
                    AS excluded_gap_hours,
                SUM(rejected_segments) AS rejected_segments,
                ROUND(SUM(distance_nm)::numeric, 2)
                    AS total_distance_nm
            FROM vessel_statistics
        ) s
    """, one=True)

    if result is None:
        raise HTTPException(503, "Dataset not loaded")

    return result


@app.get("/api/stats/top-distance")
def top_distance():
    return query("""
        SELECT
            mmsi,
            vessel_name,
            point_count,
            ROUND(distance_nm::numeric, 2) AS distance_nm,
            ROUND(distance_km::numeric, 2) AS distance_km
        FROM vessel_statistics
        ORDER BY distance_nm DESC, mmsi
        LIMIT 5
    """)


@app.get("/api/stats/quality")
def quality():
    result = query(
        "SELECT * FROM data_quality",
        one=True
    )

    if result is None:
        raise HTTPException(503, "Dataset not loaded")

    return result


@app.get("/api/vessels")
def vessels(
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0)
):
    return query("""
        SELECT mmsi, vessel_name, point_count, distance_nm
        FROM vessel_statistics
        ORDER BY mmsi
        LIMIT %s OFFSET %s
    """, (limit, offset))


@app.get("/api/vessels/{mmsi}")
def vessel(mmsi: str = Path(pattern=r"^[0-9]{9}$")):
    result = query("""
        SELECT *
        FROM vessel_statistics
        WHERE mmsi = %s
    """, (mmsi,), one=True)

    if result is None:
        raise HTTPException(404, "Vessel not found")

    return result


@app.get("/api/vessels/{mmsi}/positions")
def positions(
    mmsi: str = Path(pattern=r"^[0-9]{9}$"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0)
):
    return query("""
        SELECT
            base_date_time,
            latitude,
            longitude,
            sog,
            status
        FROM ais_positions
        WHERE mmsi = %s
        ORDER BY base_date_time
        LIMIT %s OFFSET %s
    """, (mmsi, limit, offset))
