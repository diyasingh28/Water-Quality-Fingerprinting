import argparse
import sqlite3
import time

import pandas as pd
import pyproj
import requests
from shapely.geometry import Point, Polygon
from shapely.ops import transform
 
OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
HEADERS = {"User-Agent": "water-quality-fingerprinting-research/1.0 (student project)"}

 
CLASS_MAP = {
    # agricultural
    "farmland": "agricultural", "farmyard": "agricultural", "orchard": "agricultural",
    "vineyard": "agricultural", "meadow": "agricultural", "plant_nursery": "agricultural",
    "greenhouse_horticulture": "agricultural", "aquaculture": "agricultural",
    # urban / domestic
    "residential": "urban", "commercial": "urban", "retail": "urban",
    # industrial
    "industrial": "industrial", "quarry": "industrial", "landfill": "industrial",
    "railway": "industrial", "construction": "industrial",
    # natural
    "forest": "natural", "wood": "natural", "scrub": "natural",
    "grassland": "natural", "wetland": "natural", "heath": "natural",
    "grass": "natural", "village_green": "natural", "recreation_ground": "natural",
}
 
 
def load_stations(db_path):
    con = sqlite3.connect(db_path)
    df = pd.read_sql_query(
        """
        SELECT station_id,
               MAX(station_name) AS station_name,
               AVG(latitude)     AS latitude,
               AVG(longitude)    AS longitude
        FROM water_readings
        GROUP BY station_id
        """,
        con,
    )
    con.close()
    return df
 
 
def build_query(lat, lon, radius):
    return f"""
    [out:json][timeout:90];
    (
      way["landuse"](around:{radius},{lat},{lon});
      way["natural"~"wood|scrub|grassland|wetland|heath"](around:{radius},{lat},{lon});
    );
    out geom;
    """
 
 
def wastewater_query(lat, lon, radius=5000):
    return f"""
    [out:json][timeout:60];
    nwr["man_made"="wastewater_plant"](around:{radius},{lat},{lon});
    out count;
    """


def overpass(query, retries=3):
    for attempt in range(retries):
        for url in OVERPASS_URLS:
            try:
                r = requests.post(url, data={"data": query}, headers=HEADERS, timeout=120)
                if r.status_code == 200:
                    return r.json()
                print(f"  Overpass {url} -> HTTP {r.status_code}")
            except requests.RequestException as e:
                print(f"  Overpass {url} -> {type(e).__name__}: {e}")
        time.sleep(5 * (attempt + 1))
    return None
 
# def overpass(query, retries=3):
#     for attempt in range(retries):
#         try:
#             r = requests.post(OVERPASS_URL, data={"data": query}, timeout=120)
#             if r.status_code == 200:
#                 return r.json()
#         except requests.RequestException:
#             pass
#         time.sleep(5 * (attempt + 1))
#     return None
 
 
def landuse_shares(lat, lon, radius):
    data = overpass(build_query(lat, lon, radius))
    if data is None:
        return None
 
    aeqd = pyproj.CRS.from_proj4(f"+proj=aeqd +lat_0={lat} +lon_0={lon} +units=m")
    to_m = pyproj.Transformer.from_crs("EPSG:4326", aeqd, always_xy=True).transform
    buffer_poly = Point(0, 0).buffer(radius)
 
    areas = {}
    for el in data.get("elements", []):
        tags = el.get("tags", {})
        tag_value = tags.get("landuse") or tags.get("natural")
        cls = CLASS_MAP.get(tag_value)
        geom = el.get("geometry")
        if not cls or not geom or len(geom) < 4:
            continue
        try:
            poly = Polygon([(p["lon"], p["lat"]) for p in geom])
            if not poly.is_valid:
                poly = poly.buffer(0)
            poly = transform(to_m, poly)
            area = poly.intersection(buffer_poly).area
        except Exception:
            continue
        areas[cls] = areas.get(cls, 0.0) + area
 
    buffer_area = buffer_poly.area
    shares = {c: min(a / buffer_area, 1.0) for c, a in areas.items()}
    return shares
 
 
def wastewater_count(lat, lon):
    data = overpass(wastewater_query(lat, lon))
    try:
        return int(data["elements"][0]["tags"]["total"])
    except Exception:
        return None
 
 
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, help="path to the SQLite database file")
    ap.add_argument("--radius", type=int, default=2000, help="buffer radius in metres")
    ap.add_argument("--out", default="stations_landuse.csv")
    ap.add_argument("--limit", type=int, default=None, help="only process N stations (for a quick test)")
    args = ap.parse_args()
 
    stations = load_stations(args.db)
    total = len(stations)
    has_coords = stations.dropna(subset=["latitude", "longitude"])
    print(f"Stations in DB: {total}")
    print(f"Stations with coordinates: {len(has_coords)}  (missing: {total - len(has_coords)})")
 
    if args.limit:
        has_coords = has_coords.head(args.limit)
 
    rows = []
    classes = ["agricultural", "urban", "industrial", "natural"]
    for i, s in enumerate(has_coords.itertuples(index=False), 1):
        shares = landuse_shares(s.latitude, s.longitude, args.radius)
        ww = wastewater_count(s.latitude, s.longitude)
        row = {
            "station_id": s.station_id,
            "station_name": s.station_name,
            "latitude": s.latitude,
            "longitude": s.longitude,
            "wastewater_plants_5km": ww,
        }
        if shares is None:
            row.update({c: None for c in classes})
            row["mapped_fraction"] = None
            row["dominant"] = None
        else:
            for c in classes:
                row[c] = round(shares.get(c, 0.0), 4)
            row["mapped_fraction"] = round(sum(shares.values()), 4)
            row["dominant"] = max(shares, key=shares.get) if shares else None
        rows.append(row)
        print(f"[{i}/{len(has_coords)}] {s.station_name}: dominant={row['dominant']}")
        time.sleep(2)  # be polite to the public Overpass server
 
    out = pd.DataFrame(rows)
    out.to_csv(args.out, index=False)
 
    print("\n=== FEASIBILITY SUMMARY ===")
    print(f"Queried stations: {len(out)}")
    usable = out[out["mapped_fraction"].fillna(0) >= 0.10]
    print(f"Stations with >=10% of the buffer mapped in OSM: {len(usable)}")
    print("Dominant land-use distribution (usable stations):")
    print(usable["dominant"].value_counts(dropna=True).to_string())
    print("\nMean mapped fraction:", round(out["mapped_fraction"].mean(), 3))
    print(f"Saved: {args.out}")
 
 
if __name__ == "__main__":
    main()
 