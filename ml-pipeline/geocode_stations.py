import pandas as pd, requests, time, re, pathlib

SRC = pathlib.Path("data/fingerprints/fingerprint_vectors.csv")
OUT = pathlib.Path("results/geocoded_stations.csv")
OUT.parent.mkdir(exist_ok=True)

df = pd.read_csv(SRC)
print(df["Type Water Body"].value_counts(dropna=False), "\n")
stations = (df[["station_id", "State Name"]].dropna().drop_duplicates()
            .rename(columns={"station_id": "station_name", "State Name": "state"}))
print(len(stations), "station/state pairs (rows with missing state dropped)")

def base_clean(n):
    n = str(n).upper()
    n = re.sub(r"\(\s*[A-Z]\s*\)", " ", n)                 # "(M)" style tags
    n = re.sub(r"\b(D/S|U/S|DS|US)\b", " ", n)
    n = re.sub(r"\bMID\s*POINT\b|\bMIDPOINT\b", " ", n)
    n = re.sub(r"(LAKE|TANK|RIVER|POND|DAM)AT\b", r"\1 AT", n)   # LAKEAT typo
    n = re.sub(r"[()\[\],.;:_/\\]", " ", n)
    return re.sub(r"\s+", " ", n).strip()

def candidates(raw):
    n = base_clean(raw)
    out = [n]
    parts = re.split(r"\b(?:AT|NEAR)\b", n)
    if len(parts) > 1:
        out += [parts[0].strip(), parts[-1].strip()]
    seen, res = set(), []
    for c in out:
        c = c.title()
        if len(c) >= 3 and c not in seen:
            seen.add(c); res.append(c)
    return res

def norm(s):
    return re.sub(r"[^a-z]", "", str(s).lower().replace("&", "and"))

def state_ok(want, got):
    a, b = norm(want), norm(got)
    return bool(b) and (a in b or b in a)

cache = {}
def lookup(q, state):
    if q in cache:
        return cache[q]
    r = requests.get("https://nominatim.openstreetmap.org/search",
        params={"q": q, "format": "json", "limit": 1, "countrycodes": "in", "addressdetails": 1},
        headers={"User-Agent": "wqf-psa-student-research (tvk220605@gmail.com)"}, timeout=20)
    time.sleep(1.1)
    j = r.json()
    hit = None
    if j and state_ok(state, j[0].get("address", {}).get("state", "")):
        hit = (float(j[0]["lat"]), float(j[0]["lon"]), j[0]["display_name"], q)
    cache[q] = hit
    return hit

done = pd.read_csv(OUT) if OUT.exists() else pd.DataFrame(
    columns=["station_name", "state", "lat", "lon", "display_name", "matched_query", "status"])
seen = set(zip(done.station_name, done.state))
rows = done.to_dict("records")

for i, s in enumerate(stations.itertuples(index=False), 1):
    if (s.station_name, s.state) in seen:
        continue
    hit = None
    try:
        for c in candidates(s.station_name):
            hit = lookup(f"{c}, {s.state.title()}, India", s.state)
            if hit: break
    except Exception as e:
        print("error", s.station_name, e); continue
    rows.append(dict(station_name=s.station_name, state=s.state,
        lat=hit[0] if hit else None, lon=hit[1] if hit else None,
        display_name=hit[2] if hit else None, matched_query=hit[3] if hit else None,
        status="ok" if hit else "no_match"))
    if i % 25 == 0:
        pd.DataFrame(rows).to_csv(OUT, index=False); print(i, "/", len(stations))

res = pd.DataFrame(rows); res.to_csv(OUT, index=False)
ok = res[res.status == "ok"]
print(f"placed {len(ok)} of {len(res)} stations")

sc = ok.sample(min(40, len(ok)), random_state=1).copy()
sc["maps_link"] = "https://www.google.com/maps?q=" + sc.lat.astype(str) + "," + sc.lon.astype(str)
sc["correct_y_n"] = ""
sc.to_csv("results/spotcheck_40.csv", index=False)
print("fill results/spotcheck_40.csv by hand (correct_y_n)")