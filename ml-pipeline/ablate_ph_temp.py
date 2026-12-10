import sys
from pathlib import Path
 
import numpy as np
import pandas as pd
 
sys.path.insert(0, str(Path(__file__).parent))
import evaluate_honest_v2 as E
 
 
def main():
    fp = pd.read_csv(E.FINGERPRINT_DATA_DIR / "fingerprint_vectors.csv")
    feature_cols = [c for c in fp.columns
                    if c not in E.NON_FEATURE_COLS and pd.api.types.is_numeric_dtype(fp[c])]
    X_all = fp[feature_cols].fillna(0).reset_index(drop=True)
    y = fp["pollution_source"].reset_index(drop=True)
    groups = fp["station_id"].reset_index(drop=True)
 
    sensor = [c for c in feature_cols if E.params_in(c) and E.params_in(c) <= E.SENSOR_PARAMS]
    pt = {"ph", "temperature"}
    sets = {
        "sensor_only": sensor,
        "without_ph_temperature": [c for c in sensor if not (E.params_in(c) & pt)],
        "only_ph_temperature": [c for c in sensor if E.params_in(c) & pt],
    }
    rows = []
    for name, cols in sets.items():
        print(f"Running {name} ({len(cols)} features)...")
        s, _, _, _ = E.run_grouped(y, groups, X_all[cols])
        rows.append(E.summarise(name, "station_grouped_cv", len(cols), s, len(y)))
    rows.append(E.summarise("majority_class", "station_grouped_cv", 0,
                            E.baseline_majority(y, groups), len(y)))
    res = pd.DataFrame(rows)[["scenario", "n_features", "accuracy_mean", "accuracy_std",
                              "macro_f1_mean", "macro_f1_std"]].round(3)
    print("\n" + res.to_string(index=False))
    out = Path(__file__).parent / "results"
    out.mkdir(exist_ok=True)
    res.to_csv(out / "ablate_ph_temperature.csv", index=False)
 
 
if __name__ == "__main__":
    main()
 