"""Montana: start from land that is FOR SALE, find its real cadastral parcel, then measure the vertical.

For every Montana listing with 10+ acres (land, or a house on acreage):
  1. Montana DNRC cadastral (gis.dnrc.mt.gov, statewide tax parcels): the parcel under the listing's
     map point. If that parcel is much smaller than the listed acreage, neighbouring parcels with the
     same owner of record are added (owner names are only compared, never stored).
  2. Elevation inside the real parcel outline (~13 m terrarium grid, scripts/terrain.py): vertical drop,
     share at 20-40 degrees (skiable), share of that steep ground facing north, plus the relief within 3 km.
  3. A score (0-100) for "own mountain on this parcel" (vertical, ski share, north share, the
     mountain around it). Results are cached per listing in data/mt_parcels.json.

  python3 scripts/mt_parcels.py            measure new listings, then write the fields into listings.json
  python3 scripts/mt_parcels.py --apply    only write the cached results into listings.json
Rows get mt_parcel {id, acres, parcels, card, match}, mt_vert, mt_ski, mt_north, mt_relief3, mt_score, and a perk.
Parcel outlines for the top 150 go to docs/mt_parcels.geojson.
"""
import json, math, os, subprocess, sys, time, urllib.parse
if __package__:
    from . import shards
else:
    import shards
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import terrain
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH = os.path.join(ROOT, "docs", "listings.json")
OUT = os.path.join(ROOT, "data", "mt_parcels.json")
GEO = os.path.join(ROOT, "docs", "mt_parcels.geojson")
API = "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0/query"
FIELDS = "PARCELID,GISAcres,TotalAcres,PropType,PropertyCardLink,OwnerName,ForestAcres,GrazingAcres"

def in_mt(r):
    return r.get("cf") == "USA" and 44.3 < (r.get("lat") or 0) < 49.05 and -116.1 < (r.get("lon") or 0) < -104.0 \
        and "MT" in f"{r.get('rg')} {r.get('u')} {r.get('name')} {r.get('a')}".upper().replace("MONTANA", "MT")

def query(params):
    p = dict(params, f="geojson", outFields=FIELDS, returnGeometry="true", outSR="4326", inSR="4326")
    for i in range(3):
        out = subprocess.run(["curl", "-s", "-m", "60", API + "?" + urllib.parse.urlencode(p)], capture_output=True, text=True).stdout
        try: return json.loads(out).get("features", [])
        except Exception: time.sleep(4 * (i + 1))
    return None

def find_parcel(r):
    lat, lon, ac = r["lat"], r["lon"], r.get("ac") or 0
    f = query({"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "spatialRel": "esriSpatialRelIntersects"})
    if f is None: return None
    if not f: return {"match": "none"}
    main = f[0]; pr = main["properties"]; owner = pr.get("OwnerName")
    parts = [main]; got = pr.get("GISAcres") or 0
    if ac and got < 0.5 * ac and owner:
        # listing bigger than the parcel under the pin: add same-owner parcels within the listing's radius x2
        rad = min(5000, 2 * math.sqrt(ac * 4046.86 / math.pi))
        near = query({"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "spatialRel": "esriSpatialRelIntersects",
                      "distance": str(round(rad)), "units": "esriSRUnit_Meter"}) or []
        parts += [n for n in near if n["properties"].get("OwnerName") == owner and n["properties"].get("PARCELID") != pr.get("PARCELID")]
    geom = unary_union([shape(p["geometry"]) for p in parts if p.get("geometry")])
    acres = sum(p["properties"].get("GISAcres") or 0 for p in parts)
    ratio = acres / ac if ac else 1
    match = "good" if 0.6 <= ratio <= 1.6 else "partial" if ratio < 0.6 else "larger"
    return {"match": match, "id": pr.get("PARCELID"), "parcels": len(parts), "acres": round(acres, 1),
            "card": pr.get("PropertyCardLink"), "type": pr.get("PropType"), "geom": mapping(geom)}

def score(t, rel):
    return round(max(0, min(100, min(45, t["vert"] / 10) + min(20, t["ski"] * 50) + 10 * t["north"] * min(1, t["ski"] * 4)
                            + min(15, max(0, rel - t["vert"]) / 60) + min(10, t["slope"] / 2))))

def measure(r):
    p = find_parcel(r)
    if p is None: return None                      # API trouble: retry next run
    res = {"lat": r["lat"], "lon": r["lon"], "parcel": {k: v for k, v in p.items() if k != "geom"}}
    if p["match"] == "none": return res
    poly = shape(p["geom"])
    t = terrain.parcel_stats(poly)
    c = poly.centroid; rel = terrain.relief(c.y, c.x)
    res.update({"terrain": t, "relief3": rel, "score": score(t, rel), "geom": p["geom"]})
    return res

def apply(cache):
    d = shards.read_json(PATH); n = 0; feats = []
    for r in d:
        for k in ("mt_parcel", "mt_vert", "mt_ski", "mt_north", "mt_relief3", "mt_score"): r.pop(k, None)
        if r.get("perks"): r["perks"] = [p for p in r["perks"] if not p.startswith("⛰ parcel")]
        c = cache.get(r.get("u") or "")
        if not c or "terrain" not in c or c.get("lat") != r.get("lat"): continue
        t = c["terrain"]; pc = c["parcel"]
        r.update({"mt_parcel": pc, "mt_vert": t["vert"], "mt_ski": t["ski"], "mt_north": t["north"], "mt_relief3": c["relief3"], "mt_score": c["score"]})
        r["perks"] = (r.get("perks") or []) + [f"⛰ parcel {t['vert']} m vertical, {round(t['ski'] * 100)}% at 20-40°"
                                                + (f", {round(t['north'] * 100)}% of it north-facing" if t["ski"] else "")
                                                + ("" if pc["match"] == "good" else f" (cadastral {pc['acres']} ac vs listed {r.get('ac')} ac)")]
        n += 1
        feats.append((c["score"], {"type": "Feature", "geometry": c["geom"], "properties": {"code": r.get("code"), "name": r.get("name"), "usd": r.get("usd"),
                     "score": c["score"], "vert": t["vert"], "ski": t["ski"], "north": t["north"], "parcel": pc.get("id"), "match": pc["match"], "url": r.get("u")}}))
    shards.write_json(PATH, d, separators=(",", ":"), ensure_ascii=False)
    feats.sort(key=lambda x: -x[0])
    json.dump({"type": "FeatureCollection", "features": [f for _, f in feats[:150]]}, open(GEO, "w"), separators=(",", ":"))
    print(f"mt-parcels: wrote terrain for {n} listings; top 150 outlines in docs/mt_parcels.geojson", file=sys.stderr)

def main():
    cache = json.load(open(OUT)) if os.path.exists(OUT) else {}
    if "--apply" not in sys.argv:
        rows = [r for r in shards.read_json(PATH) if in_mt(r) and (r.get("ac") or 0) >= 10 and r.get("u")]
        todo = [r for r in rows if r["u"] not in cache or cache[r["u"]].get("lat") != r["lat"]]
        print(f"mt-parcels: {len(rows)} Montana listings with 10+ acres, {len(todo)} to measure", file=sys.stderr)
        with ThreadPoolExecutor(max_workers=6) as ex:
            for i, (r, res) in enumerate(zip(todo, ex.map(measure, todo)), 1):
                if res: cache[r["u"]] = res
                if i % 50 == 0:
                    json.dump(cache, open(OUT, "w"), separators=(",", ":")); print(f"  {i}/{len(todo)}", file=sys.stderr)
        json.dump(cache, open(OUT, "w"), separators=(",", ":"))
        from collections import Counter
        print("mt-parcels: matches", dict(Counter(c["parcel"]["match"] for c in cache.values())), file=sys.stderr)
    if "--measure-only" not in sys.argv: apply(cache)

if __name__ == "__main__":
    main()
