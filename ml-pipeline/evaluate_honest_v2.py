import argparse
import sys
import warnings
from pathlib import Path
 
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import StratifiedGroupKFold, train_test_split
from sklearn.preprocessing import LabelEncoder
from sklearn.utils.class_weight import compute_sample_weight
 
sys.path.insert(0, str(Path(__file__).parent))
from src.features.fingerprint_builder import add_ratio_features, add_statistical_features
from src.utils.config import FINGERPRINT_DATA_DIR, PROCESSED_DATA_DIR
 
warnings.filterwarnings("ignore")
 
NON_FEATURE_COLS = ["station_id", "State Name", "Type Water Body", "year", "pollution_source"]
ALL_PARAMS = ["ph", "dissolved_oxygen", "bod", "conductivity", "nitrate",
              "fecal_coliform", "total_coliform", "temperature"]
RULE_PARAMS = {"bod", "fecal_coliform", "dissolved_oxygen", "conductivity", "nitrate"}
LAB_PARAMS = ["bod", "fecal_coliform", "total_coliform"]
SENSOR_PARAMS = {"ph", "dissolved_oxygen", "conductivity", "nitrate", "temperature"}
SEED = 42
RESULTS_DIR = Path(__file__).parent / "results"
CFG = {"max_depth": 5, "balanced": False}
KEY_SCENARIOS = ["all_features", "no_rule_params", "sensor_only"]
 
 
# ----------------------------------------------------------------- helpers
def params_in(col):
    return {p for p in ALL_PARAMS if p in col}
 
 
def group_of(col):
    if col.endswith("_ratio"):
        return "ratio"
    if col.endswith("_rollmean") or col.endswith("_rollstd"):
        return "rolling"
    return "base"
 
 
def sub_of(col):
    """Within base features: midpoint vs min / max / range."""
    for suf in ("_min", "_max", "_range"):
        if col.endswith(suf):
            return suf[1:]
    return "mid"
 
 
def make_model():
    return xgb.XGBClassifier(
        n_estimators=200, max_depth=CFG["max_depth"], learning_rate=0.1,
        random_state=SEED, eval_metric="mlogloss", n_jobs=-1,
    )
 
 
def fit_predict(X_tr, y_tr, X_te, return_conf=False):
    enc = LabelEncoder()
    y_enc = enc.fit_transform(y_tr)
    if len(enc.classes_) < 2:
        pred = np.array([enc.classes_[0]] * len(X_te))
        conf = np.ones(len(X_te))
        return (pred, conf) if return_conf else pred
    model = make_model()
    sw = compute_sample_weight("balanced", y_enc) if CFG["balanced"] else None
    model.fit(X_tr, y_enc, sample_weight=sw)
    proba = model.predict_proba(X_te)
    pred = enc.inverse_transform(proba.argmax(axis=1))
    return (pred, proba.max(axis=1)) if return_conf else pred
 
 
def score(y_true, y_pred):
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "weighted_f1": f1_score(y_true, y_pred, average="weighted", zero_division=0),
        "macro_f1": f1_score(y_true, y_pred, average="macro", zero_division=0),
    }
 
 
def run_random(X, y):
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.2, random_state=SEED, stratify=y)
    pred = fit_predict(X_tr, y_tr, X_te)
    return [score(y_te, pred)], list(y_te), list(pred), None
 
 
def run_grouped(y, groups, X_fit, X_eval=None, eval_mask=None, n_splits=5, return_conf=False):
    """Train on X_fit rows of the training folds; score on X_eval rows of the test fold."""
    X_eval = X_fit if X_eval is None else X_eval
    cv = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=SEED)
    scores, yt, yp, conf = [], [], [], []
    for tr, te in cv.split(X_fit, y, groups):
        if eval_mask is not None:
            te = te[eval_mask[te]]
        if len(te) == 0:
            continue
        out = fit_predict(X_fit.iloc[tr], y.iloc[tr], X_eval.iloc[te], return_conf=return_conf)
        pred, c = out if return_conf else (out, None)
        scores.append(score(y.iloc[te], pred))
        yt.extend(y.iloc[te]); yp.extend(pred)
        if return_conf:
            conf.extend(c)
    return scores, yt, yp, (np.array(conf) if return_conf else None)
 
 
def run_temporal(y, years, X_fit, X_eval=None):
    X_eval = X_fit if X_eval is None else X_eval
    last = years.max()
    tr = (years < last).values
    te = ~tr
    pred = fit_predict(X_fit[tr], y[tr], X_eval[te])
    return [score(y[te], pred)], list(y[te]), list(pred), None
 
 
def summarise(name, split, n_features, scores, n_eval=None):
    row = {"scenario": name, "split": split, "n_features": n_features,
           "n_folds": len(scores), "n_scored": n_eval}
    for m in ("accuracy", "weighted_f1", "macro_f1"):
        vals = [s[m] for s in scores]
        row[f"{m}_mean"] = float(np.mean(vals))
        row[f"{m}_std"] = float(np.std(vals)) if len(vals) > 1 else np.nan
    return row
 
 
def per_class_rows(name, split, yt, yp):
    rep = classification_report(yt, yp, output_dict=True, zero_division=0)
    return [{"scenario": name, "split": split, "class": c, "precision": v["precision"],
             "recall": v["recall"], "f1": v["f1-score"], "support": v["support"]}
            for c, v in rep.items() if c not in ("accuracy", "macro avg", "weighted avg")]
 
 
# --------------------------------------------------------- baselines
def baseline_majority(y, groups, n_splits=5):
    cv = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=SEED)
    scores = []
    for tr, te in cv.split(np.zeros(len(y)), y, groups):
        maj = y.iloc[tr].value_counts().idxmax()
        scores.append(score(y.iloc[te], [maj] * len(te)))
    return scores
 
 
def baseline_rules_sensor_only(fp):
    """Labelling rules restricted to sensor parameters (DO, conductivity, nitrate);
    BOD / coliform conditions cannot be checked so they are skipped."""
    do, cond, no3 = fp["dissolved_oxygen"], fp["conductivity"], fp["nitrate"]
    conds = [do <= 4, cond >= 1000, no3 >= 5, (do >= 4) & (no3 <= 3)]
    labels = ["sewage_domestic", "industrial", "agricultural_runoff", "natural_background"]
    return np.select(conds, labels, default="unclassified")
 
 
# ------------------------------------------------------- stale-lab builders
def build_alt_features(aligned, feature_cols, lag):
    """Rebuild features with every base column of the lab parameters (midpoint, min,
    max, range) replaced by the lag-th previous record of the same station, or by
    zeros if lag is None. Missing history is filled with 0 (Algorithm 1's fallback)."""
    df = aligned.copy().sort_values(["station_id", "year"]).reset_index(drop=True)
    lab_cols = [c for c in df.columns
                if (params_in(c) & set(LAB_PARAMS)) and group_of(c) == "base"
                and pd.api.types.is_numeric_dtype(df[c])]
    for c in lab_cols:
        if lag is None:
            df[c] = 0.0
        elif lag > 0:
            df[c] = df.groupby("station_id")[c].shift(lag).fillna(0.0)
    df = add_statistical_features(add_ratio_features(df))
    df["_key"] = df["station_id"].astype(str) + "|" + df["year"].astype(str)
    df = df.drop_duplicates("_key").set_index("_key")
    return df.reindex(columns=feature_cols)
 
 
def history_mask(aligned, keys, lag):
    df = aligned.sort_values(["station_id", "year"]).reset_index(drop=True)
    key = (df["station_id"].astype(str) + "|" + df["year"].astype(str)).values
    has = pd.Series((df.groupby("station_id").cumcount() >= lag).values, index=key)
    has = has[~has.index.duplicated()]
    return has.reindex(keys.values).fillna(False).values.astype(bool)
 
 
# -------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="diagnostics only")
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--max_depth", type=int, default=5)
    ap.add_argument("--balanced", action="store_true", help="use balanced sample weights")
    args = ap.parse_args()
    CFG["max_depth"], CFG["balanced"] = args.max_depth, args.balanced
 
    fp = pd.read_csv(FINGERPRINT_DATA_DIR / "fingerprint_vectors.csv")
    feature_cols = [c for c in fp.columns
                    if c not in NON_FEATURE_COLS and pd.api.types.is_numeric_dtype(fp[c])]
    X_all = fp[feature_cols].fillna(0).reset_index(drop=True)
    y = fp["pollution_source"].reset_index(drop=True)
    groups = fp["station_id"].reset_index(drop=True)
    years = fp["year"].reset_index(drop=True)
    keys = fp["station_id"].astype(str) + "|" + fp["year"].astype(str)
 
    print(f"Settings: max_depth={CFG['max_depth']} balanced={CFG['balanced']}")
    print(f"Rows: {len(fp)} | stations: {groups.nunique()} | "
          f"years: {[int(v) for v in sorted(years.unique())]}")
    print(pd.DataFrame({"records": y.value_counts(),
                        "stations": fp.groupby("pollution_source")["station_id"].nunique()}).to_string())
    first_time = (fp.groupby("station_id").cumcount() == 0).mean()
    print(f"Records that are a station's first record (no lab history): {first_time:.1%}")
    leaking = [c for c in feature_cols if params_in(c) & RULE_PARAMS]
    print(f"Features built from label-defining parameters: {len(leaking)} of {len(feature_cols)}")
    if args.dry:
        return
 
    cols_sensor = [c for c in feature_cols if params_in(c) and params_in(c) <= SENSOR_PARAMS]
    base = [c for c in feature_cols if group_of(c) == "base"]
    ratio = [c for c in feature_cols if group_of(c) == "ratio"]
    roll = [c for c in feature_cols if group_of(c) == "rolling"]
    sensor_mid = [c for c in cols_sensor if group_of(c) == "base" and sub_of(c) == "mid"]
    sensor_base = [c for c in cols_sensor if group_of(c) == "base"]
 
    # name -> (columns, list of splits)
    full_splits = ["random_80_20", "station_grouped_cv", "temporal_last_year"]
    scenarios = {
        "all_features": (feature_cols, full_splits),
        "no_rule_params": ([c for c in feature_cols if not (params_in(c) & RULE_PARAMS)], full_splits),
        "sensor_only": (cols_sensor, full_splits),
        "ablation_base_only": (base, ["station_grouped_cv"]),
        "ablation_base+ratios": (base + ratio, ["station_grouped_cv"]),
        "ablation_base+rolling": (base + roll, ["station_grouped_cv"]),
        "sensor_ablation_midpoints_only": (sensor_mid, ["station_grouped_cv"]),
        "sensor_ablation_base_(mid+min+max+range)": (sensor_base, ["station_grouped_cv"]),
    }
 
    summary, per_class = [], []
    store = {}
 
    for name, (cols, splits) in scenarios.items():
        if not cols:
            print(f"[skip] {name}: no columns")
            continue
        X = X_all[cols]
        print(f"Running {name} ({len(cols)} features)...")
        for sp in splits:
            if sp == "random_80_20":
                s, yt, yp, _ = run_random(X, y)
            elif sp == "station_grouped_cv":
                s, yt, yp, conf = run_grouped(y, groups, X, n_splits=args.folds,
                                              return_conf=(name == "sensor_only"))
                per_class += per_class_rows(name, sp, yt, yp)
                if name == "sensor_only":
                    store["sensor_conf"] = (np.array(yt), np.array(yp), conf)
            else:
                s, yt, yp, _ = run_temporal(y, years, X)
            summary.append(summarise(name, sp, len(cols), s, len(yt)))
 
    # ---- baselines
    print("Running baselines...")
    summary.append(summarise("baseline_majority_class", "station_grouped_cv", 0,
                             baseline_majority(y, groups, args.folds), len(y)))
    if {"dissolved_oxygen", "conductivity", "nitrate"} <= set(fp.columns):
        pred = baseline_rules_sensor_only(fp)
        summary.append(summarise("baseline_rules_on_sensor_params", "all_rows_no_training", 0,
                                 [score(y, pred)], len(y)))
        per_class += per_class_rows("baseline_rules_on_sensor_params", "all_rows_no_training",
                                    list(y), list(pred))
 
    # ---- stale-lab experiments
    aligned_path = PROCESSED_DATA_DIR / "cleaned_aligned.csv"
    acc = {}
    if aligned_path.exists():
        aligned = pd.read_csv(aligned_path)
        needed = {"station_id", "year", *ALL_PARAMS}
        if needed <= set(aligned.columns) and keys.is_unique:
            alt = {}
            for label, lag in [("lag1", 1), ("lag2", 2), ("zero", None)]:
                a = build_alt_features(aligned, feature_cols, lag)
                alt[label] = a.reindex(keys.values).fillna(0).reset_index(drop=True)
            X_sensor = X_all[cols_sensor]
            for lag, label in [(1, "lag1"), (2, "lag2")]:
                mask = history_mask(aligned, keys, lag)
                print(f"Stale-lab {label}: scoring {mask.sum()} of {len(mask)} records "
                      f"({1 - mask.mean():.1%} have no history and are excluded)")
                runs = {
                    f"hist_{label}: full_model_fresh_lab(control)":
                        dict(X_fit=X_all, X_eval=X_all),
                    f"hist_{label}: full_model_stale_lab":
                        dict(X_fit=X_all, X_eval=alt[label]),
                    f"hist_{label}: stale_aware_model":
                        dict(X_fit=alt[label], X_eval=alt[label]),
                    f"hist_{label}: sensor_only_model":
                        dict(X_fit=X_sensor, X_eval=X_sensor),
                }
                for nm, kw in runs.items():
                    s, yt, yp, _ = run_grouped(y, groups, eval_mask=mask, n_splits=args.folds, **kw)
                    summary.append(summarise(nm, "station_grouped_cv", kw["X_fit"].shape[1], s, len(yt)))
                    per_class += per_class_rows(nm, "station_grouped_cv", yt, yp)
                    if label == "lag1" and nm.endswith("full_model_stale_lab"):
                        acc["stale1"] = float(np.mean([v["accuracy"] for v in s]))
            for nm, kw in {
                "all_rows: full_model_lab_missing_zero": dict(X_fit=X_all, X_eval=alt["zero"]),
                "all_rows: zero_aware_model": dict(X_fit=alt["zero"], X_eval=alt["zero"]),
            }.items():
                print(f"Running {nm}...")
                s, yt, yp, _ = run_grouped(y, groups, n_splits=args.folds, **kw)
                summary.append(summarise(nm, "station_grouped_cv", kw["X_fit"].shape[1], s, len(yt)))
                if nm.endswith("missing_zero"):
                    acc["zero"] = float(np.mean([v["accuracy"] for v in s]))
        else:
            print("[skip] stale-lab: cleaned_aligned.csv lacks required columns or keys not unique")
    else:
        print("[skip] stale-lab: cleaned_aligned.csv not found")
 
    res = pd.DataFrame(summary)
    RESULTS_DIR.mkdir(exist_ok=True)
    res.to_csv(RESULTS_DIR / "results_summary_v2.csv", index=False)
    pc = pd.DataFrame(per_class)
    pc.to_csv(RESULTS_DIR / "per_class_report_v2.csv", index=False)
 
    # ---- mixture curve: two-model design vs Algorithm 1 fill-in
    g = res[res.split == "station_grouped_cv"].set_index("scenario")["accuracy_mean"]
    if "all_features" in g and "sensor_only" in g and "stale1" in acc:
        rows = []
        for p in np.linspace(0, 1, 11):
            rows.append({
                "share_with_fresh_lab": round(p, 1),
                "two_model_design": p * g["all_features"] + (1 - p) * g["sensor_only"],
                "algorithm1_stale_fill": p * g["all_features"] + (1 - p) * acc["stale1"],
                "algorithm1_zero_fill": p * g["all_features"] + (1 - p) * acc.get("zero", np.nan),
            })
        pd.DataFrame(rows).round(3).to_csv(RESULTS_DIR / "mixture_curve.csv", index=False)
 
    # ---- abstain curve for the sensor-only model
    if "sensor_conf" in store:
        yt, yp, conf = store["sensor_conf"]
        rows = []
        for th in [0.0, 0.5, 0.6, 0.7, 0.8, 0.9]:
            keep = conf >= th
            if keep.sum() == 0:
                continue
            rows.append({"confidence_threshold": th, "coverage": keep.mean(),
                         "accuracy_on_kept": accuracy_score(yt[keep], yp[keep]),
                         "macro_f1_on_kept": f1_score(yt[keep], yp[keep], average="macro", zero_division=0)})
        abst = pd.DataFrame(rows).round(3)
        abst.to_csv(RESULTS_DIR / "abstain_curve.csv", index=False)
    else:
        abst = None
 
    # ---- print
    show = res[["scenario", "split", "n_features", "n_scored", "accuracy_mean",
                "accuracy_std", "macro_f1_mean"]].round(3)
    pd.set_option("display.width", 200)
    print("\n=== RESULTS ===")
    print(show.to_string(index=False))
    print("\n=== PER-CLASS RECALL (station-grouped CV, key scenarios) ===")
    key = pc[(pc.scenario.isin(KEY_SCENARIOS + ["baseline_rules_on_sensor_params"]))]
    print(key.pivot_table(index="class", columns="scenario", values="recall").round(3).to_string())
    if (RESULTS_DIR / "mixture_curve.csv").exists():
        print("\n=== MIXTURE CURVE ===")
        print(pd.read_csv(RESULTS_DIR / "mixture_curve.csv").to_string(index=False))
    if abst is not None:
        print("\n=== ABSTAIN CURVE (sensor-only model) ===")
        print(abst.to_string(index=False))
    print(f"\nSaved to {RESULTS_DIR}")
 
 
if __name__ == "__main__":
    main()
 