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
 
 
# ----------------------------------------------------------------- helpers
def params_in(col):
    """Which of the 8 base parameters a feature column is built from."""
    return {p for p in ALL_PARAMS if p in col}
 
 
def group_of(col):
    if col.endswith("_ratio"):
        return "ratio"
    if col.endswith("_rollmean") or col.endswith("_rollstd"):
        return "rolling"
    return "base"
 
 
def make_model():
    return xgb.XGBClassifier(
        n_estimators=200, max_depth=5, learning_rate=0.1,
        random_state=SEED, eval_metric="mlogloss", n_jobs=-1,
    )
 
 
def fit_predict(X_tr, y_tr, X_te):
    enc = LabelEncoder()
    y_enc = enc.fit_transform(y_tr)
    if len(enc.classes_) < 2:
        return np.array([enc.classes_[0]] * len(X_te))
    model = make_model()
    model.fit(X_tr, y_enc)
    return enc.inverse_transform(model.predict(X_te))
 
 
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
    return [score(y_te, pred)], list(y_te), list(pred)
 
 
def run_grouped(X, y, groups, X_test_alt=None, n_splits=5):
    cv = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=SEED)
    scores, yt, yp = [], [], []
    for tr, te in cv.split(X, y, groups):
        X_te = (X_test_alt if X_test_alt is not None else X).iloc[te]
        pred = fit_predict(X.iloc[tr], y.iloc[tr], X_te)
        scores.append(score(y.iloc[te], pred))
        yt.extend(y.iloc[te]); yp.extend(pred)
    return scores, yt, yp
 
 
def run_temporal(X, y, years, X_test_alt=None):
    last = years.max()
    tr = (years < last).values
    te = ~tr
    X_te = (X_test_alt if X_test_alt is not None else X)[te]
    pred = fit_predict(X[tr], y[tr], X_te)
    return [score(y[te], pred)], list(y[te]), list(pred)
 
 
def summarise(name, split, n_features, scores):
    row = {"scenario": name, "split": split, "n_features": n_features, "n_folds": len(scores)}
    for m in ("accuracy", "weighted_f1", "macro_f1"):
        vals = [s[m] for s in scores]
        row[f"{m}_mean"] = float(np.mean(vals))
        row[f"{m}_std"] = float(np.std(vals)) if len(vals) > 1 else np.nan
    return row
 
 
def per_class_rows(name, split, yt, yp):
    rep = classification_report(yt, yp, output_dict=True, zero_division=0)
    rows = []
    for cls, vals in rep.items():
        if cls in ("accuracy", "macro avg", "weighted avg"):
            continue
        rows.append({"scenario": name, "split": split, "class": cls,
                     "precision": vals["precision"], "recall": vals["recall"],
                     "f1": vals["f1-score"], "support": vals["support"]})
    return rows
 
 
# ------------------------------------------------------- stale-lab builder
def build_alt_features(aligned, feature_cols, lag):
    """
    Rebuild features with lab parameters replaced by an older reading from the
    same station (lag = number of earlier records), or zeros if lag is None.
    Missing history is filled with 0, matching Algorithm 1's last fallback.
    """
    df = aligned.copy().sort_values(["station_id", "year"]).reset_index(drop=True)
    # every base column of a lab parameter (midpoint, _min, _max, range, ...)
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
 
 
# -------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="diagnostics only")
    ap.add_argument("--folds", type=int, default=5)
    args = ap.parse_args()
 
    fp_path = FINGERPRINT_DATA_DIR / "fingerprint_vectors.csv"
    fp = pd.read_csv(fp_path)
    feature_cols = [c for c in fp.columns
                    if c not in NON_FEATURE_COLS and pd.api.types.is_numeric_dtype(fp[c])]
    X_all = fp[feature_cols].fillna(0)
    y = fp["pollution_source"].reset_index(drop=True)
    groups = fp["station_id"]
    years = fp["year"].reset_index(drop=True)
    X_all = X_all.reset_index(drop=True)
 
    # ---- diagnostics
    print(f"Rows: {len(fp)} | stations: {groups.nunique()} | years: {[int(v) for v in sorted(years.unique())]}")
    print("\nClass counts and number of distinct stations per class:")
    diag = pd.DataFrame({"records": y.value_counts(),
                         "stations": fp.groupby("pollution_source")["station_id"].nunique()})
    print(diag.to_string())
    print(f"\nFeature count: {len(feature_cols)}")
    print("By group:", pd.Series([group_of(c) for c in feature_cols]).value_counts().to_dict())
    leaking = [c for c in feature_cols if params_in(c) & RULE_PARAMS]
    print(f"Features built from label-defining parameters: {len(leaking)} of {len(feature_cols)}")
    print("  examples:", leaking[:6])
    unknown = [c for c in feature_cols if not params_in(c)]
    print(f"Numeric columns not recognised as parameter-derived ({len(unknown)}): {unknown[:10]}")
    if "unclassified" in set(y):
        print(f"Unclassified share: {(y == 'unclassified').mean():.1%}")
    if args.dry:
        return
 
    # ---- scenarios
    base = [c for c in feature_cols if group_of(c) == "base"]
    ratio = [c for c in feature_cols if group_of(c) == "ratio"]
    roll = [c for c in feature_cols if group_of(c) == "rolling"]
    scenarios = {
        "all_features": feature_cols,
        "no_rule_params": [c for c in feature_cols if not (params_in(c) & RULE_PARAMS)],
        "sensor_only": [c for c in feature_cols
                        if params_in(c) and params_in(c) <= SENSOR_PARAMS],
        "ablation_base_only": base,
        "ablation_base+ratios": base + ratio,
        "ablation_base+rolling": base + roll,
    }
 
    summary, per_class = [], []
    for name, cols in scenarios.items():
        if not cols:
            print(f"[skip] {name}: no columns")
            continue
        X = X_all[cols]
        print(f"Running {name} ({len(cols)} features)...")
        s, _, _ = run_random(X, y)
        summary.append(summarise(name, "random_80_20", len(cols), s))
        s, yt, yp = run_grouped(X, y, groups, n_splits=args.folds)
        summary.append(summarise(name, "station_grouped_cv", len(cols), s))
        per_class += per_class_rows(name, "station_grouped_cv", yt, yp)
        s, _, _ = run_temporal(X, y, years)
        summary.append(summarise(name, "temporal_last_year", len(cols), s))
 
    # ---- stale-lab experiment
    aligned_path = PROCESSED_DATA_DIR / "cleaned_aligned.csv"
    if aligned_path.exists():
        aligned = pd.read_csv(aligned_path)
        needed = {"station_id", "year", *ALL_PARAMS}
        if needed <= set(aligned.columns):
            keys = fp["station_id"].astype(str) + "|" + fp["year"].astype(str)
            if keys.is_unique:
                for label, lag in [("stale_lab_lag0_control", 0), ("stale_lab_lag1", 1),
                                   ("stale_lab_lag2", 2), ("lab_missing_zero", None)]:
                    print(f"Running {label}...")
                    alt = build_alt_features(aligned, feature_cols, lag)
                    alt = alt.reindex(keys.values).fillna(0).reset_index(drop=True)
                    s, yt, yp = run_grouped(X_all, y, groups, X_test_alt=alt, n_splits=args.folds)
                    summary.append(summarise(label, "station_grouped_cv", len(feature_cols), s))
                    per_class += per_class_rows(label, "station_grouped_cv", yt, yp)
                    s, _, _ = run_temporal(X_all, y, years, X_test_alt=alt)
                    summary.append(summarise(label, "temporal_last_year", len(feature_cols), s))
            else:
                print("[skip] stale-lab: (station_id, year) keys are not unique")
        else:
            print("[skip] stale-lab: cleaned_aligned.csv is missing columns:",
                  sorted(needed - set(aligned.columns)))
    else:
        print("[skip] stale-lab: cleaned_aligned.csv not found")
 
    # ---- save and print
    RESULTS_DIR.mkdir(exist_ok=True)
    res = pd.DataFrame(summary)
    res.to_csv(RESULTS_DIR / "results_summary.csv", index=False)
    pd.DataFrame(per_class).to_csv(RESULTS_DIR / "per_class_report.csv", index=False)
    show = res[["scenario", "split", "n_features", "accuracy_mean", "accuracy_std",
                "weighted_f1_mean", "macro_f1_mean"]].round(3)
    print("\n=== RESULTS ===")
    print(show.to_string(index=False))
    print(f"\nSaved to {RESULTS_DIR}")
 
 
if __name__ == "__main__":
    main()