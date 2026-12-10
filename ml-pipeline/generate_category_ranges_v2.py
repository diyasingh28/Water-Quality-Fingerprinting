"""
Regenerates category_ranges.json from MEASURED station-year midpoints instead of the
IQR-clipped, median-imputed values that the old script read from fingerprint_vectors.csv.

Why: cleaning.py clips every midpoint to [Q1 - 1.5*IQR, Q3 + 1.5*IQR] over the whole dataset
(coliform counts end up capped at 6185 / 19740, BOD at 21.6, conductivity at 2348) and fills
missing values with medians. Ranges computed from that data collapse (e.g. sewage fecal
coliform 6185.25-6185.25) and understate real values. The labels in fingerprint_vectors.csv
are kept; only the reference ranges change. The JSON structure is identical to the old file.

Run from ml-pipeline/ with the venv active:
    python generate_category_ranges_v2.py
    python generate_category_ranges_v2.py --backend_dir ..\\backend\\ml_artifacts   # also copy it

The old data/category_ranges.json is saved as category_ranges.json.bak first.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
sys.path.append(str(Path(__file__).parent / "src"))
from src.features.feature_config import POLLUTION_SOURCE_RULES
from src.ingestion.nwmp_lake_loader import NWMPLakeSource
from src.utils.config import FINGERPRINT_DATA_DIR, RAW_DATA_DIR

BASE_PARAMS = ["ph", "dissolved_oxygen", "bod", "conductivity",
               "nitrate", "fecal_coliform", "total_coliform", "temperature"]
RULE_PARAMS = ["bod", "fecal_coliform", "dissolved_oxygen", "conductivity", "nitrate"]
RAW_FILE = Path(RAW_DATA_DIR) / "nwmp_lakes_2017_2022_combined.csv"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend_dir", default=None)
    args = ap.parse_args()

    raw = NWMPLakeSource(str(RAW_FILE)).fetch()  # midpoints from raw min/max, BDL -> 0, no clipping/imputation
    # mirror align_by_station_year: one row per station-year, last one kept
    raw = raw.dropna(subset=["station_id", "year"]).drop_duplicates(["station_id", "year"], keep="last")
    labels = pd.read_csv(FINGERPRINT_DATA_DIR / "fingerprint_vectors.csv",
                         usecols=["station_id", "year", "pollution_source"])
    df = raw.merge(labels, on=["station_id", "year"], how="inner")
    print(f"Records with a label and raw values: {len(df)} (label file has {len(labels)})")

    ranges = {}
    counts = {}
    for category, subset in df.groupby("pollution_source"):
        ranges[category] = {}
        counts[category] = {"records": len(subset)}
        for p in BASE_PARAMS:
            if p not in subset.columns:
                continue
            v = pd.to_numeric(subset[p], errors="coerce").dropna()
            counts[category][p] = len(v)
            if len(v) == 0:
                continue
            # "observed" bounds use the 1st and 99th percentile, not the raw min/max: a few raw
            # coliform values are physically implausible (billions of MPN/100ml) and would stretch
            # every chart that uses these bounds. The true extremes are listed by the printout below.
            ranges[category][p] = {
                "typical_low": round(float(v.quantile(0.25)), 2),
                "typical_high": round(float(v.quantile(0.75)), 2),
                "observed_min": round(float(v.quantile(0.01)), 2),
                "observed_max": round(float(v.quantile(0.99)), 2),
            }
    ranges["_rule_thresholds"] = POLLUTION_SOURCE_RULES

    out = Path(__file__).parent / "data" / "category_ranges.json"
    if out.exists():
        shutil.copy2(out, out.with_suffix(".json.bak"))
    with open(out, "w") as f:
        json.dump(ranges, f, indent=2)
    print(f"Saved {out}")

    # how many labels rest on imputed rule parameters (useful for the paper)
    imputed = df[RULE_PARAMS].isna().any(axis=1)
    print(f"\nRecords where at least one rule parameter was missing and therefore median-imputed "
          f"before labelling: {imputed.sum()} of {len(df)} ({imputed.mean():.1%})")
    print(df.assign(imputed=imputed).groupby("pollution_source")["imputed"].agg(["sum", "mean"]).round(3).to_string())
    print("\nMeasured (non-missing) values per category and parameter:")
    print(pd.DataFrame(counts).T.to_string())
    print("\nLargest raw coliform midpoints (check these for data-entry errors):")
    for p in ("fecal_coliform", "total_coliform"):
        top = df[["station_id", "year", "pollution_source", p]].dropna().sort_values(p, ascending=False).head(6)
        print(top.to_string(index=False))
    print("\nSewage / industrial ranges now:")
    for c in ("sewage_domestic", "industrial"):
        for p in ("fecal_coliform", "total_coliform", "bod", "conductivity"):
            print(c, p, ranges.get(c, {}).get(p))

    if args.backend_dir:
        dest = Path(args.backend_dir)
        if dest.exists():
            shutil.copy2(out, dest / "category_ranges.json")
            print(f"Copied to {dest / 'category_ranges.json'}")
        else:
            print(f"[skip copy] {dest} not found")


if __name__ == "__main__":
    main()