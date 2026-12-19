
import json
import os
from pathlib import Path
import polars as pl
from datetime import date

OUTPUT_DIR = Path("data/processed")


def clean_data(input_path, dataset_date):
    """Nettoie les positions AIS et produit un rapport de qualité."""
    expected_date = date.fromisoformat(dataset_date)
    output_dir = OUTPUT_DIR / expected_date.isoformat()
    output_dir.mkdir(parents=True, exist_ok=True)

    # Lecture lazy pour éviter de charger tout le CSV en mémoire.
    raw = pl.scan_csv(input_path, infer_schema=False)

    data = raw.select(
        pl.col("mmsi").str.strip_chars(),
        pl.col("base_date_time")
        .str.strptime(
            pl.Datetime("us"),
            "%Y-%m-%d %H:%M:%S",
            strict=False
        )
        .dt.replace_time_zone("UTC"),
        pl.col("longitude").cast(pl.Float64, strict=False),
        pl.col("latitude").cast(pl.Float64, strict=False),
        pl.col("sog").cast(pl.Float64, strict=False),
        pl.col("status").cast(pl.Int16, strict=False),
        pl.col("vessel_name").str.strip_chars()
    )

    # La date, l'identifiant et les coordonnées sont indispensables.
    valid = (
        pl.col("mmsi").str.contains(r"^[0-9]{9}$")
        & (pl.col("mmsi") != "000000000")
        & pl.col("base_date_time").is_not_null()
        & (pl.col("base_date_time").dt.date() == expected_date)
        & pl.col("longitude").is_finite()
        & pl.col("longitude").is_between(-180, 180)
        & pl.col("latitude").is_finite()
        & pl.col("latitude").is_between(-90, 90)
    ).fill_null(False)

    counts = data.select(
        pl.len().alias("total"),
        valid.sum().alias("valid")
    ).collect(engine="streaming").row(0, named=True)

    # Une vitesse ou un statut invalide ne justifie pas la perte
    # d'une position GPS exploitable.
    # En AIS, 102.3 représente une vitesse indisponible.
    cleaned = data.filter(valid).with_columns(
        pl.when(
            pl.col("sog").is_finite()
            & pl.col("sog").is_between(0, 102.2)
        )
        .then(pl.col("sog"))
        .otherwise(None)
        .alias("sog"),

        pl.when(pl.col("status").is_between(0, 15))
        .then(pl.col("status"))
        .otherwise(None)
        .alias("status")
    )

    # Une seule position par navire et par horodatage.
    cleaned = cleaned.unique(
        subset=["mmsi", "base_date_time"],
        keep="first"
    )

    output_path = output_dir / "ais_cleaned.parquet"

    cleaned.sink_parquet(
        output_path,
        compression="zstd"
    )

    summary = pl.scan_parquet(output_path).select(
        pl.len().alias("rows"),
        pl.col("mmsi").n_unique().alias("vessels"),
        pl.col("sog").null_count().alias("missing_sog"),
        pl.col("status").null_count().alias("missing_status")
    ).collect(engine="streaming").row(0, named=True)

    total = counts["total"]
    valid_rows = summary["rows"]

    quality = {
        "dataset_date": expected_date.isoformat(),
        "total_rows": total,
        "invalid_core_rows": total - counts["valid"],
        "duplicate_key_rows": counts["valid"] - valid_rows,
        "valid_rows": valid_rows,
        "valid_percentage": round(
            valid_rows / total * 100, 2
        ) if total else 0,
        "unique_vessels": summary["vessels"],
        "missing_sog": summary["missing_sog"],
        "missing_status": summary["missing_status"]
    }

    quality_path = output_dir / "quality_report.json"

    quality_path.write_text(
        json.dumps(quality, indent=2),
        encoding="utf-8"
    )

    print("=== DATA QUALITY REPORT ===")
    print(json.dumps(quality, indent=2))

    print(f"\nCleaned data: {output_path}")
    print(f"Size: {output_path.stat().st_size / 1e6:.2f} MB")

    return output_path


if __name__ == "__main__":
    dataset_date = os.getenv("AIS_DATE", "2025-01-08")
    clean_data(Path("data/raw") / f"ais-{dataset_date}.csv.zst", dataset_date)
