import argparse
import json
import shutil
import sys
from pathlib import Path
 
import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import LabelEncoder
from sklearn.utils.class_weight import compute_sample_weight
 
sys.path.insert(0, str(Path(__file__).parent))
import evaluate_honest_v2 as E
from src.utils.config import FINGERPRINT_DATA_DIR, MODEL_REGISTRY_DIR
 
TIER_CONFIG = {
    "lab_params": E.LAB_PARAMS,
    "sensor_params": sorted(E.SENSOR_PARAMS),
    "abstain_threshold": 0.8,
    "notes": ("tier 1: all lab params present -> full model; tier 2: lab values copied from the "
              "station's most recent earlier record -> full model; tier 3: no lab history -> "
              "sensor-only model, flag needs_lab_sample when confidence < abstain_threshold"),
}
 
 
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max_depth", type=int, default=5)
    ap.add_argument("--balanced", action="store_true")
    ap.add_argument("--skip_cv", action="store_true")
    ap.add_argument("--backend_dir", default=None,
                    help="optional: copy the new files into this folder (e.g. ..\\backend\\ml_artifacts)")
    args = ap.parse_args()
    E.CFG["max_depth"], E.CFG["balanced"] = args.max_depth, args.balanced
 
    fp = pd.read_csv(FINGERPRINT_DATA_DIR / "fingerprint_vectors.csv")
    fc_path = Path(MODEL_REGISTRY_DIR) / "feature_columns.pkl"
    if fc_path.exists():
        feature_cols = joblib.load(fc_path)
    else:
        feature_cols = [c for c in fp.columns
                        if c not in E.NON_FEATURE_COLS and pd.api.types.is_numeric_dtype(fp[c])]
        print("NOTE: feature_columns.pkl not found; derived the feature list from the CSV")
    sensor_cols = [c for c in feature_cols if E.params_in(c) and E.params_in(c) <= E.SENSOR_PARAMS]
    assert sensor_cols, "no sensor-only columns found"
    X = fp[feature_cols].fillna(0)[sensor_cols]
    y = fp["pollution_source"]
    print(f"Training sensor-only model on {len(X)} records, {len(sensor_cols)} features "
          f"(max_depth={args.max_depth}, balanced={args.balanced})")
 
    enc = LabelEncoder()
    y_enc = enc.fit_transform(y)
    model = E.make_model()
    sw = compute_sample_weight("balanced", y_enc) if args.balanced else None
    model.fit(X, y_enc, sample_weight=sw)
    train_acc = float((model.predict(X) == y_enc).mean())
    print(f"Training-set accuracy: {train_acc:.3f} (not a performance estimate)")
 
    if not args.skip_cv:
        scores, _, _, _ = E.run_grouped(y, fp["station_id"].reset_index(drop=True),
                                        X.reset_index(drop=True))
        accs = [s["accuracy"] for s in scores]
        print(f"Sanity check, station-grouped 5-fold CV accuracy: {np.mean(accs):.3f} "
              f"(+/- {np.std(accs):.3f})  -- should be close to 0.778")
 
    out = Path(MODEL_REGISTRY_DIR)
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "xgb_sensor_model.pkl": model,
        "sensor_feature_columns.pkl": sensor_cols,
        "label_encoder_sensor.pkl": enc,
    }
    for name, obj in files.items():
        joblib.dump(obj, out / name)
    with open(out / "tier_config.json", "w", encoding="utf-8") as f:
        json.dump(TIER_CONFIG, f, indent=2)
    print(f"Saved to {out}: {', '.join(list(files) + ['tier_config.json'])}")
 
    if args.backend_dir:
        dest = Path(args.backend_dir)
        if not dest.exists():
            print(f"[skip copy] {dest} does not exist")
        else:
            for name in list(files) + ["tier_config.json"]:
                shutil.copy2(out / name, dest / name)
            print(f"Copied the four files to {dest}")
    print("Classes:", list(enc.classes_))
 
 
if __name__ == "__main__":
    main()
 