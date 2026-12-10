import sys
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
 
sys.path.insert(0, str(Path(__file__).parent))
import evaluate_honest_v2 as E
from src.utils.config import FINGERPRINT_DATA_DIR, MODEL_REGISTRY_DIR
 
RESULTS = Path(__file__).parent / "results"
 
 
def to_3d(sv):
    """Return SHAP values as an array (n_samples, n_features, n_classes) for any shap version."""
    if isinstance(sv, list):
        return np.stack(sv, axis=-1)
    sv = np.asarray(sv)
    if sv.ndim == 2:
        return sv[:, :, None]
    return sv
 
 
def main():
    reg = Path(MODEL_REGISTRY_DIR)
    model = joblib.load(reg / "xgb_sensor_model.pkl")
    cols = joblib.load(reg / "sensor_feature_columns.pkl")
    enc = joblib.load(reg / "label_encoder_sensor.pkl")
    classes = list(enc.classes_)
 
    fp = pd.read_csv(FINGERPRINT_DATA_DIR / "fingerprint_vectors.csv")
    X = fp[cols].fillna(0)
 
    explainer = shap.TreeExplainer(model)
    arr = to_3d(explainer.shap_values(X))
    assert arr.shape[1] == len(cols), f"unexpected SHAP shape {arr.shape}"
    assert arr.shape[2] == len(classes), f"unexpected SHAP shape {arr.shape}"
    joblib.dump(explainer, reg / "shap_explainer_sensor.pkl")
 
    abs_ = np.abs(arr)
    overall = abs_.mean(axis=(0, 2))
    feat = pd.DataFrame({"feature": cols, "mean_abs_shap": overall,
                         "parameter": [sorted(E.params_in(c))[0] for c in cols]})
    for k, c in enumerate(classes):
        feat[f"shap_{c}"] = abs_[:, :, k].mean(axis=0)
    feat = feat.sort_values("mean_abs_shap", ascending=False)
 
    by_param = feat.groupby("parameter")[["mean_abs_shap"] + [f"shap_{c}" for c in classes]].sum()
    by_param = by_param.sort_values("mean_abs_shap", ascending=False)
    by_param["share_of_total"] = by_param["mean_abs_shap"] / by_param["mean_abs_shap"].sum()
 
    RESULTS.mkdir(exist_ok=True)
    feat.to_csv(RESULTS / "sensor_shap_importance_by_feature.csv", index=False)
    by_param.to_csv(RESULTS / "sensor_shap_importance_by_parameter.csv")
 
    fig, ax = plt.subplots(figsize=(6, 3.2))
    by_param["mean_abs_shap"][::-1].plot.barh(ax=ax, color="#3b6ea5")
    ax.set_xlabel("sum of mean |SHAP| over the parameter's features")
    ax.set_ylabel("")
    fig.tight_layout()
    fig.savefig(RESULTS / "sensor_shap_parameters.png", dpi=200)
    plt.close(fig)
 
    top = feat.head(15)[::-1]
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    ax.barh(top["feature"], top["mean_abs_shap"], color="#3b6ea5")
    ax.set_xlabel("mean |SHAP| (all classes)")
    fig.tight_layout()
    fig.savefig(RESULTS / "sensor_shap_features_top15.png", dpi=200)
    plt.close(fig)
 
    cond = "conductivity" if "conductivity" in cols else None
    if cond and "industrial" in classes:
        k = classes.index("industrial")
        j = cols.index(cond)
        fig, ax = plt.subplots(figsize=(5.5, 3.6))
        ax.scatter(X[cond], arr[:, j, k], s=6, alpha=0.5, color="#3b6ea5")
        ax.axvline(1000, color="grey", ls="--", lw=1)
        ax.set_xscale("symlog", linthresh=100)
        ax.set_xlabel("conductivity midpoint (umho/cm)")
        ax.set_ylabel("SHAP value for class 'industrial'")
        fig.tight_layout()
        fig.savefig(RESULTS / "sensor_shap_conductivity_industrial.png", dpi=200)
        plt.close(fig)
 
    pd.set_option("display.width", 200)
    print("=== MEAN |SHAP| BY SENSOR PARAMETER ===")
    print(by_param.round(3).to_string())
    print("\n=== TOP 12 FEATURES ===")
    print(feat[["feature", "mean_abs_shap"]].head(12).round(3).to_string(index=False))
    print(f"\nSaved to {RESULTS} and {reg / 'shap_explainer_sensor.pkl'}")
 
 
if __name__ == "__main__":
    main()
 