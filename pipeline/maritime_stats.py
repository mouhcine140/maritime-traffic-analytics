
import json
import os
from datetime import date
from pathlib import Path
import polars as pl

DATA_DIR = Path("data/processed")
EARTH_RADIUS_KM = 6371.0
KM_PER_NM = 1.852
# Seuil choisi pour distinguer les faibles déplacements.
MOVING_THRESHOLD = 0.5
# Au-delà de 5 minutes, on ne suppose pas une activité continue.
MAX_GAP_SECONDS = 300
# Filtre heuristique des déplacements GPS peu plausibles.
MAX_SPEED_KNOTS = 60


def navigation_state():
    """Classe un segment selon le statut AIS et les vitesses."""
    # Un navire immobile ne se trouve pas forcément à quai.
    low_speed = (
        pl.col("sog").is_null()
        | (pl.col("sog") <= MOVING_THRESHOLD)
    )

    # La vitesse GPS permet de confirmer un faible déplacement.
    stationary = (
        low_speed
        & (pl.col("calculated_speed") <= MOVING_THRESHOLD)
    )

    return (
        pl.when(pl.col("status") == 5)
        .then(
            pl.when(stationary)
            .then(pl.lit("moored"))
            .otherwise(pl.lit("unknown"))
        )
        .when(pl.col("status") == 1)
        .then(
            pl.when(stationary)
            .then(pl.lit("anchored"))
            .otherwise(pl.lit("unknown"))
        )
        # Un navire échoué ne doit pas être considéré à quai.
        .when(pl.col("status") == 6)
        .then(pl.lit("unknown"))
        .when(pl.col("sog") > MOVING_THRESHOLD)
        .then(pl.lit("moving"))
        .otherwise(pl.lit("unknown"))
    )


def calculate_statistics(input_path):
    """Calcule les statistiques par navire sur une journée."""
    output_dir = Path(input_path).parent
    quality = json.loads(
        (output_dir / "quality_report.json").read_text()
    )

    data = pl.scan_parquet(input_path).sort(
        ["mmsi", "base_date_time"]
    )

    data = data.with_columns(
        pl.col("base_date_time")
        .shift(-1).over("mmsi").alias("next_time"),

        pl.col("latitude")
        .shift(-1).over("mmsi").alias("next_lat"),

        pl.col("longitude")
        .shift(-1).over("mmsi").alias("next_lon")
    )

    data = data.with_columns(
        (pl.col("next_time") - pl.col("base_date_time"))
        .dt.total_seconds().alias("seconds")
    )

    # Haversine estime la distance entre deux positions GPS.
    lat1 = pl.col("latitude").radians()
    lat2 = pl.col("next_lat").radians()

    dlat = lat2 - lat1

    dlon = (
        pl.col("next_lon") - pl.col("longitude")
    ).radians()

    a = (
        (dlat / 2).sin().pow(2)
        + lat1.cos() * lat2.cos()
        * (dlon / 2).sin().pow(2)
    ).clip(0.0, 1.0)

    data = data.with_columns(
        (
            2 * EARTH_RADIUS_KM * a.sqrt().arcsin()
            / KM_PER_NM
        ).alias("distance_nm")
    )

    short_interval = (
        pl.col("seconds")
        .is_between(1, MAX_GAP_SECONDS)
        .fill_null(False)
    )

    plausible_distance = (
        pl.col("distance_nm") * 3600
        <= MAX_SPEED_KNOTS * pl.col("seconds")
    ).fill_null(False)

    # Seuls les segments courts et plausibles alimentent les KPI.
    usable = short_interval & plausible_distance

    data = data.with_columns(
        (
            pl.col("distance_nm") * 3600
            / pl.col("seconds")
        ).alias("calculated_speed")
    )

    data = data.with_columns(
        navigation_state().alias("state")
    )

    def duration(state):
        return (
            pl.when(usable & (pl.col("state") == state))
            .then(pl.col("seconds"))
            .otherwise(0)
            .sum()
            .alias(f"{state}_seconds")
        )

    vessels = data.group_by("mmsi").agg(
        pl.col("vessel_name").drop_nulls().first(),
        pl.len().alias("point_count"),

        duration("moored"),
        duration("moving"),
        duration("anchored"),
        duration("unknown"),

        pl.when(usable)
        .then(pl.col("seconds"))
        .otherwise(0)
        .sum()
        .alias("observed_seconds"),

        pl.when(usable)
        .then(pl.col("distance_nm"))
        .otherwise(0.0)
        .sum()
        .alias("distance_nm"),

        pl.when(pl.col("seconds") > MAX_GAP_SECONDS)
        .then(pl.col("seconds"))
        .otherwise(0)
        .sum()
        .alias("excluded_gap_seconds"),

        (short_interval & ~plausible_distance)
        .sum()
        .alias("rejected_segments")
    ).collect(engine="streaming")

    vessels = vessels.with_columns(
        (pl.col("distance_nm") * KM_PER_NM)
        .alias("distance_km")
    )

    vessels = vessels.sort("mmsi")


    total_points = vessels["point_count"].sum()

    if total_points != quality["valid_rows"]:
        raise ValueError("Point count mismatch")

    vessels = vessels.with_columns(
        pl.lit(date.fromisoformat(quality["dataset_date"])).alias("dataset_date")
    )
    vessels.write_parquet(output_dir / "vessel_statistics.parquet")

    top5 = vessels.sort(
        ["distance_nm", "mmsi"],
        descending=[True, False]
    ).head(5)

    summary = {
        "dataset_date": quality["dataset_date"],
        "total_points": total_points,
        "total_vessels": vessels.height,
        "valid_percentage": quality["valid_percentage"],
        "moored_hours": round(
            vessels["moored_seconds"].sum() / 3600, 2
        ),
        "moving_hours": round(
            vessels["moving_seconds"].sum() / 3600, 2
        ),
        "anchored_hours": round(
            vessels["anchored_seconds"].sum() / 3600, 2
        ),
        "unknown_hours": round(
            vessels["unknown_seconds"].sum() / 3600, 2
        ),
        "excluded_gap_hours": round(
            vessels["excluded_gap_seconds"].sum() / 3600, 2
        ),
        "rejected_segments": vessels[
            "rejected_segments"
        ].sum(),
        "total_distance_nm": round(
            vessels["distance_nm"].sum(), 2
        ),
        "top5_distance": top5.select(
            "mmsi",
            "vessel_name",
            "point_count",
            pl.col("distance_nm").round(2),
            pl.col("distance_km").round(2)
        ).to_dicts()
    }

    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8"
    )

    print("=== MARITIME STATISTICS ===")
    print(json.dumps(summary, indent=2))

    print("\n=== TOP 5 VESSELS ===")
    print(top5.select(
        "mmsi",
        "vessel_name",
        "distance_nm",
        "point_count"
    ))

    return vessels


if __name__ == "__main__":
    dataset_date = os.getenv("AIS_DATE", "2025-01-08")
    calculate_statistics(DATA_DIR / dataset_date / "ais_cleaned.parquet")
