import pandas as pd, pathlib

hits = list(pathlib.Path(".").rglob("fingerprint_vectors.csv"))
print("found:", hits)
df = pd.read_csv(hits[0])

id_cols = [c for c in df.columns
           if not any(k in c.lower() for k in ["roll", "mean", "std", "ratio", "min", "max", "range", "mid"])]
print("\nnon-feature columns:", id_cols)

for c in id_cols:
    print(f"\n--- {c}: {df[c].nunique()} unique, {df[c].isna().sum()} missing")
    print(df[c].astype(str).head(5).tolist())

name_col = next((c for c in id_cols if "station" in c.lower() and "name" in c.lower()), None)
if name_col:
    print("\nstations per state:")
    st = next((c for c in id_cols if "state" in c.lower()), None)
    if st:
        print(df.groupby(st)[name_col].nunique().sort_values(ascending=False).head(15))
    print("\nsample names:")
    print(df[name_col].drop_duplicates().sample(25, random_state=1).tolist())