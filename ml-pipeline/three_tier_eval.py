import argparse
import sys
from pathlib import Path
 
import numpy as np
import pandas as pd
from sklearn.metrics import classification_report
from sklearn.model_selection import StratifiedGroupKFold
 
sys.path.insert(0, str(Path(__file__).parent))
import evaluate_honest_v2 as E
 
 
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--max_depth", type=int, default=5)
    ap.add_argument("--balanced", action="store_true")
    args = ap.parse_args()
    E.CFG["max_depth"], E.CFG["balanced"] = args.max_depth, args.balanced
 
    fp = pd.read_csv(E.FINGERPRINT_DATA_DIR / "fingerprint_vectors.csv")
    feature_cols = [c for c in fp.columns
                    if c not in E.NON_FEATURE_COLS and pd.api.types.is_numeric_dtype(fp[c])]
    X_all = fp[feature_cols].fillna(0).reset_index(drop=True)
    y = fp["pollution_source"].reset_index(drop=True)
    groups = fp["station_id"].reset_index(drop=True)
    keys = fp["station_id"].astype(str) + "|" + fp["year"].astype(str)
    cols_sensor = [c for c in feature_cols if E.params_in(c) and E.params_in(c) <= E.SENSOR_PARAMS]
    X_sensor = X_all[cols_sensor]
 
    aligned = pd.read_csv(E.PROCESSED_DATA_DIR / "cleaned_aligned.csv")
    assert keys.is_unique, "station_id|year keys are not unique"
    alt1 = (E.build_alt_features(aligned, feature_cols, 1)
            .reindex(keys.values).fillna(0).reset_index(drop=True))
    hist = E.history_mask(aligned, keys, 1)
    n = len(y)
    print(f"Settings: max_depth={E.CFG['max_depth']} balanced={E.CFG['balanced']}")
    print(f"Records: {n} | with lab history: {hist.sum()} ({hist.mean():.1%}) | "
          f"without: {(~hist).sum()} ({(~hist).mean():.1%})")
 
    obj = lambda: np.empty(n, dtype=object)
    fresh, alg1, sens = obj(), obj(), obj()
    conf_sens, conf_stale = np.zeros(n), np.zeros(n)
 
    cv = StratifiedGroupKFold(n_splits=args.folds, shuffle=True, random_state=E.SEED)
    for k, (tr, te) in enumerate(cv.split(X_all, y, groups), 1):
        print(f"  fold {k}/{args.folds}")
        m = len(te)
        Xte = pd.concat([X_all.iloc[te], alt1.iloc[te]])
        pr, cf = E.fit_predict(X_all.iloc[tr], y.iloc[tr], Xte, return_conf=True)
        fresh[te], alg1[te], conf_stale[te] = pr[:m], pr[m:], cf[m:]
        sp, sc = E.fit_predict(X_sensor.iloc[tr], y.iloc[tr], X_sensor.iloc[te], return_conf=True)
        sens[te], conf_sens[te] = sp, sc
 
    tier3 = np.where(hist, alg1, sens)
    yv = y.values
    strategies = {"fresh_lab_full_model": fresh, "sensor_only": sens,
                  "algorithm1_as_written": alg1, "three_tier": tier3}
 
    rows = []
    for name, p in strategies.items():
        s = E.score(yv, p)
        rows.append({"strategy": name, "subset": "all records", "n": n, **s})
    for name in ["sensor_only", "algorithm1_as_written", "three_tier"]:
        for sub, mask in [("records with history", hist), ("records without history", ~hist)]:
            s = E.score(yv[mask], strategies[name][mask])
            rows.append({"strategy": name, "subset": sub, "n": int(mask.sum()), **s})
    res = pd.DataFrame(rows)
 
    # mixture curve (exact expectation, see module docstring)
    corr = {k: (v == yv).astype(float) for k, v in strategies.items()}
    mix = []
    for p in np.linspace(0, 1, 11):
        r = {"share_with_fresh_lab": round(p, 1)}
        for name in ["sensor_only", "algorithm1_as_written", "three_tier"]:
            r[name] = p * corr["fresh_lab_full_model"].mean() + (1 - p) * corr[name].mean()
        mix.append(r)
    mix = pd.DataFrame(mix).round(3)
 
    # abstain on the sensor-only tier of the three-tier design
    ab = []
    for th in [0.0, 0.5, 0.6, 0.7, 0.8, 0.9]:
        answered = hist | (conf_sens >= th)
        ab.append({"threshold_on_sensor_tier": th, "coverage_all_records": answered.mean(),
                   "accuracy_answered": (tier3[answered] == yv[answered]).mean(),
                   "sensor_tier_coverage": (conf_sens[~hist] >= th).mean() if (~hist).any() else np.nan})
    ab = pd.DataFrame(ab).round(3)
 
    # calibration of the sensor-only confidence (all records)
    bins = [0, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0001]
    b = pd.cut(conf_sens, bins, right=False)
    ok = (sens == yv).astype(float)
    cal = (pd.DataFrame({"bin": b, "conf": conf_sens, "ok": ok})
           .groupby("bin", observed=True).agg(n=("ok", "size"), mean_confidence=("conf", "mean"),
                                              accuracy=("ok", "mean")))
    ece = float((cal["n"] / cal["n"].sum() * (cal["accuracy"] - cal["mean_confidence"]).abs()).sum())
 
    out = Path(__file__).parent / "results"
    out.mkdir(exist_ok=True)
    res.to_csv(out / "three_tier_results.csv", index=False)
    mix.to_csv(out / "three_tier_mixture.csv", index=False)
    ab.to_csv(out / "three_tier_abstain.csv", index=False)
    cal.round(3).to_csv(out / "calibration_sensor_only.csv")
 
    pd.set_option("display.width", 200)
    print("\n=== STRATEGIES (no fresh lab value for the record) ===")
    print(res.round(3).to_string(index=False))
    print("\n=== PER-CLASS RECALL ===")
    pcs = {}
    for name in ["sensor_only", "algorithm1_as_written", "three_tier"]:
        rep = classification_report(yv, strategies[name], output_dict=True, zero_division=0)
        pcs[name] = {c: v["recall"] for c, v in rep.items()
                     if c not in ("accuracy", "macro avg", "weighted avg")}
    print(pd.DataFrame(pcs).round(3).to_string())
    print("\n=== MIXTURE: expected accuracy vs share of records with a fresh lab value ===")
    print(mix.to_string(index=False))
    print("\n=== ABSTAIN on the sensor-only tier ===")
    print(ab.to_string(index=False))
    print(f"\n=== CALIBRATION of sensor-only confidence (ECE = {ece:.3f}) ===")
    print(cal.round(3).to_string())
    print(f"\nSaved to {out}")
 
 
if __name__ == "__main__":
    main()