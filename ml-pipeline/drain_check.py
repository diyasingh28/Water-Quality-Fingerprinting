import argparse
import sys
from pathlib import Path
 
import numpy as np
import pandas as pd
 
sys.path.insert(0, str(Path(__file__).parent))
import evaluate_honest_v2 as E
from src.features.fingerprint_builder import (add_ratio_features, add_statistical_features,
                                              rule_based_label)
 
COLMAP = {"temp": "temperature", "do": "dissolved_oxygen", "ph": "ph",
          "cond": "conductivity", "bod": "bod", "nitrate": "nitrate",
          "fecal": "fecal_coliform", "total": "total_coliform"}
ACCEPT = {"industrial": {"industrial"},
          "domestic": {"sewage_domestic"},
          "treated_domestic": {"sewage_domestic"},
          "mixed_urban": {"sewage_domestic", "industrial"}}
TRUE_VALUES = {"1", "y", "yes", "true", "x", "ok", "done"}
 
 
def build_base(d):
    base = pd.DataFrame({"station_id": d["stn_code"].astype(str), "year": 2023})
    for short, long in COLMAP.items():
        lo, hi = d[f"{short}_min"], d[f"{short}_max"]
        base[f"{long}_min"] = lo
        base[f"{long}_max"] = hi
        base[long] = (lo + hi) / 2
        base[f"{long}_range"] = hi - lo
    return base
 
 
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(Path(__file__).parent / "data" / "validation" / "drain_validation.csv"))
    ap.add_argument("--only_verified", action="store_true")
    ap.add_argument("--max_depth", type=int, default=5)
    ap.add_argument("--balanced", action="store_true")
    args = ap.parse_args()
    E.CFG["max_depth"], E.CFG["balanced"] = args.max_depth, args.balanced
 
    # ---- load drain table
    d = pd.read_csv(args.csv)
    need = [f"{s}_{m}" for s in COLMAP for m in ("min", "max")]
    miss = [c for c in need + ["stn_code", "name", "proposed_tag"] if c not in d.columns]
    if miss:
        raise SystemExit(f"Missing columns in {args.csv}: {miss}")
    if args.only_verified:
        d = d[d["verified"].astype(str).str.strip().str.lower().isin(TRUE_VALUES)]
    else:
        n_ver = d["verified"].astype(str).str.strip().str.lower().isin(TRUE_VALUES).sum()
        print(f"NOTE: {n_ver} of {len(d)} rows are marked verified. Use --only_verified to restrict.")
    d = d.copy()
    for c in need:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    bad = d[need].isna().any(axis=1)
    if bad.any():
        print("Dropping rows with missing numbers:", d.loc[bad, "name"].tolist())
        d = d[~bad]
    d = d[d["proposed_tag"].isin(ACCEPT)].reset_index(drop=True)
    print(f"Stations used: {len(d)}  ({d['proposed_tag'].value_counts().to_dict()})")
    if d.empty:
        raise SystemExit("No usable rows.")
 
    # ---- features for the drains
    base = build_base(d)
    feats = add_statistical_features(add_ratio_features(base))
    feats = feats.set_index("station_id").loc[base["station_id"]].reset_index()
    rule = base.apply(rule_based_label, axis=1).values
 
    # ---- train on all lake records
    fp = pd.read_csv(E.FINGERPRINT_DATA_DIR / "fingerprint_vectors.csv")
    feature_cols = [c for c in fp.columns
                    if c not in E.NON_FEATURE_COLS and pd.api.types.is_numeric_dtype(fp[c])]
    absent = [c for c in feature_cols if c not in feats.columns]
    if absent:
        print(f"WARNING: {len(absent)} lake features could not be built for the drains "
              f"(filled with 0). Examples: {absent[:6]}")
        base_absent = [c for c in absent if E.group_of(c) == "base"]
        if base_absent:
            print("  base columns missing -> check the min/max/range column naming:", base_absent[:8])
    Xd = feats.reindex(columns=feature_cols).fillna(0)
    X_all = fp[feature_cols].fillna(0)
    y = fp["pollution_source"]
    cols_sensor = [c for c in feature_cols if E.params_in(c) and E.params_in(c) <= E.SENSOR_PARAMS]
    print(f"Training on {len(fp)} lake records ({len(feature_cols)} features; "
          f"{len(cols_sensor)} for the sensor-only model)...")
    full_pred, full_conf = E.fit_predict(X_all, y, Xd, return_conf=True)
    sens_pred, sens_conf = E.fit_predict(X_all[cols_sensor], y, Xd[cols_sensor], return_conf=True)
 
    res = pd.DataFrame({
        "stn_code": d["stn_code"], "name": d["name"], "state": d["state"], "type": d["type"],
        "tag": d["proposed_tag"], "rule_label": rule,
        "full_model": full_pred, "full_conf": np.round(full_conf, 2),
        "sensor_model": sens_pred, "sensor_conf": np.round(sens_conf, 2),
    })
    for m in ("rule_label", "full_model", "sensor_model"):
        res[f"{m}_agrees"] = [p in ACCEPT[t] for p, t in zip(res[m], res["tag"])]
    out = Path(__file__).parent / "results"
    out.mkdir(exist_ok=True)
    res.to_csv(out / "drain_check_results.csv", index=False)
 
    # ---- report
    pd.set_option("display.width", 220)
    pd.set_option("display.max_colwidth", 55)
    print("\n=== AGREEMENT WITH NAME-DERIVED TAGS (k of n stations) ===")
    rows = []
    for tag, g in res.groupby("tag"):
        rows.append({"tag": tag, "n": len(g),
                     "rule_label": f"{g['rule_label_agrees'].sum()}/{len(g)}",
                     "full_model": f"{g['full_model_agrees'].sum()}/{len(g)}",
                     "sensor_model": f"{g['sensor_model_agrees'].sum()}/{len(g)}"})
    rows.append({"tag": "ALL", "n": len(res),
                 "rule_label": f"{res['rule_label_agrees'].sum()}/{len(res)}",
                 "full_model": f"{res['full_model_agrees'].sum()}/{len(res)}",
                 "sensor_model": f"{res['sensor_model_agrees'].sum()}/{len(res)}"})
    print(pd.DataFrame(rows).to_string(index=False))
    for m in ("rule_label", "full_model", "sensor_model"):
        print(f"\n--- {m}: tag x predicted label ---")
        print(pd.crosstab(res["tag"], res[m]).to_string())
    dis = res[~(res["rule_label_agrees"] & res["sensor_model_agrees"])]
    print("\n=== STATIONS WHERE THE RULE LABEL OR THE SENSOR MODEL DISAGREES WITH THE TAG ===")
    print(dis[["name", "tag", "rule_label", "full_model", "sensor_model", "sensor_conf"]].to_string(index=False))
    print(f"\nSaved to {out / 'drain_check_results.csv'}")
    print("Remember: tags come from station names, STP outlets carry treated effluent, and drains differ "
          "from lakes. Report this as a consistency check, not validation.")
 

if __name__ == "__main__":
    main()
 