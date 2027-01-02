"""Recompute coast_km and ski_km for every listing from global data.

Earlier scrapers set coast_km from regional coastlines (some countries ended up
with nonsense, e.g. US mountain land "3,270 km" from the sea) and ski_km from
hand-made resort lists. This replaces both, for all countries:

  coast_km  distance to the ocean coastline (Natural Earth 10m), None beyond 50 km
  ski_km    distance to the nearest operating ski lift (OpenSkiMap / OpenStreetMap)
            at a ski area with 3+ real lifts (chairs, gondolas, T-bars, platters...),
            None beyond 30 km; ski_r = that ski area's name, ski_lifts = its lift count

Usage: python3 scripts/global_distances.py [files...]   (defaults to listings + saved plots)
Downloads are cached in $GEO_CACHE (default /tmp/geo_cache). A caller with a deadline sets $GEO_DEADLINE
(a time.time()): no download runs past it.
"""
import shutil
import signal
import subprocess
import tempfile
import json, math, os, sys, time
from collections import Counter, defaultdict
import numpy as np
from scipy.spatial import cKDTree
if __package__:
    from . import shards
else:
    import shards

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CACHE = os.environ.get("GEO_CACHE", "/tmp/geo_cache")
DOWNLOAD_TIMEOUT = 180
SCRATCH_DIR = ".global_distances-scratch"   # this script's own subdirectory of $GEO_CACHE: downloads in
                                            # progress; one left by a killed run is swept by the next
COAST_URL = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_coastline.geojson"
LIFTS_URL = "https://tiles.openskimap.org/geojson/lifts.geojson"
SKI_LIFTS = {"chair_lift", "gondola", "t-bar", "platter", "drag_lift", "j-bar", "mixed_lift", "cable_car"}
R = 6371.0

def download_timeout():
    """DOWNLOAD_TIMEOUT, cut to what is left of the caller's $GEO_DEADLINE (which must leave a second)."""
    t = DOWNLOAD_TIMEOUT
    if os.environ.get("GEO_DEADLINE"):
        left = float(os.environ["GEO_DEADLINE"]) - time.time()
        if left < 1:
            raise TimeoutError("GEO_DEADLINE leaves no time to download")
        t = min(t, left)
    return t

def scratch_root():
    """SCRATCH_DIR under $GEO_CACHE, created on first use. Only its entries are ever swept: anything else
    in a shared cache (another tool's partial-* directories included) is left alone."""
    root = os.path.join(CACHE, SCRATCH_DIR)
    os.makedirs(root, exist_ok=True)
    if os.path.islink(root) or not os.path.isdir(root):
        raise OSError(f"{root} is not a scratch directory")
    return root

def sweep_scratch():
    """Remove scratch directories that a killed run left behind (older than any live download)."""
    for e in os.scandir(scratch_root()):
        try:
            if (e.is_dir(follow_symlinks=False)
                    and time.time() - e.stat(follow_symlinks=False).st_mtime > DOWNLOAD_TIMEOUT + 60):
                shutil.rmtree(e.path, ignore_errors=True)
        except OSError:
            pass

def fetch(url, name):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, name)
    if not os.path.exists(p):
        sweep_scratch()
        t = download_timeout()
        print("downloading", url, file=sys.stderr)
        # A failed transfer must never turn the next run into a cache hit.
        with tempfile.TemporaryDirectory(dir=scratch_root()) as scratch:
            partial = os.path.join(scratch, name)
            subprocess.run(["curl", "-sSL", "--fail", "--connect-timeout", "15",
                            "--max-time", str(round(t, 3)), "-A", "Mozilla/5.0 (land-app)",
                            "-o", partial, url], check=True, timeout=t + 5)
            os.replace(partial, p)
    return p

def xyz(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])

def chord_to_km(c):
    return 2 * R * np.arcsin(np.clip(c / 2, 0, 1))

def densify(coords, step_km, keep=None):
    """[(lon,lat),...] -> (lat,lon) points every ~step_km; segments outside keep(lat,lon) are skipped."""
    out = []
    coords = [c[:2] for c in coords]          # some sources carry elevation as a 3rd value
    for (x1, y1), (x2, y2) in zip(coords, coords[1:]):
        if keep and not (keep(y1, x1) or keep(y2, x2)): continue
        d = math.hypot((y2 - y1) * 111, (x2 - x1) * 111 * math.cos(math.radians(y1)))
        n = max(1, int(d / step_km))
        for i in range(n + 1):
            t = i / n
            out.append((y1 + (y2 - y1) * t, x1 + (x2 - x1) * t))
    return out

def coast_distance(row, natural_earth_km):
    # Natural Earth omits the Jadrija inlet. The nearest point on OpenStreetMap
    # coastline way 447019134 is 29 m from this pin. Never carry it to a new pin.
    if (row["lat"], row.get("lon")) == (43.7404, 15.8731):
        return 0.03
    return round(float(natural_earth_km), 2) if natural_earth_km <= 50 else None


def main(files):
    rows_by_file = {f: shards.read_json(f) for f in files}
    pts = [(r["lat"], r.get("lon", r.get("lng"))) for d in rows_by_file.values() for r in d
           if r.get("lat") is not None and r.get("lon", r.get("lng")) is not None]
    cells = {(int(math.floor(a)) + di, int(math.floor(b)) + dj) for a, b in pts for di in (-1, 0, 1) for dj in (-1, 0, 1)}
    near = lambda la, lo: (int(math.floor(la)), int(math.floor(lo))) in cells

    # ---- coastline: densify only near listings
    coast = json.load(open(fetch(COAST_URL, "ne_10m_coastline.geojson")))
    cpts = []
    for ft in coast["features"]:
        g = ft["geometry"]
        lines = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
        for ln in lines: cpts += densify(ln, 0.2, near)
    # An empty regional selection is still an (n, 2) array. An empty
    # cKDTree returns infinite distances, outside both reporting cutoffs.
    ca = np.asarray(cpts).reshape(-1, 2)
    ctree = cKDTree(xyz(ca[:, 0], ca[:, 1]))
    print(f"coast points near listings: {len(ca):,}", file=sys.stderr)

    # ---- ski lifts at real ski areas
    lifts = json.load(open(fetch(LIFTS_URL, "lifts.geojson")))["features"]
    area_n = Counter(); keep = []
    for ft in lifts:
        p = ft["properties"]
        if p.get("status") != "operating" or p.get("liftType") not in SKI_LIFTS or not p.get("skiAreas"): continue
        a = p["skiAreas"][0]["properties"]
        if "downhill" not in (a.get("activities") or []): continue
        area_n[a["id"]] += 1
        keep.append((a["id"], a.get("name") or "ski area", ft["geometry"]))
    spts, sidx, names = [], [], {}
    for aid, name, g in keep:
        if area_n[aid] < 3: continue
        names[aid] = name
        lines = [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"] if g["type"] == "MultiLineString" else []
        for ln in lines:
            for la, lo in densify(ln, 0.1, near):
                spts.append((la, lo)); sidx.append(aid)
    sa = np.asarray(spts).reshape(-1, 2)
    stree = cKDTree(xyz(sa[:, 0], sa[:, 1]))
    print(f"ski lift points near listings: {len(sa):,} from {len(names):,} ski areas", file=sys.stderr)

    for f, d in rows_by_file.items():
        idx = [i for i, r in enumerate(d) if r.get("lat") is not None and r.get("lon", r.get("lng")) is not None]
        if not idx: continue
        P = xyz(np.array([d[i]["lat"] for i in idx]), np.array([d[i].get("lon", d[i].get("lng")) for i in idx]))
        cd, _ = ctree.query(P); sd, si = stree.query(P)
        ckm, skm = chord_to_km(cd), chord_to_km(sd)
        before = Counter(); after = Counter()
        for k, i in enumerate(idx):
            r = d[i]
            if (r.get("coast_km") or 99) <= 1: before[r.get("cf")] += 1
            r["coast_km"] = coast_distance(r, ckm[k])
            if skm[k] <= 30:
                aid = sidx[si[k]]
                r["ski_km"] = round(float(skm[k]), 2); r["ski_r"] = names[aid]; r["ski_lifts"] = area_n[aid]
            else:
                r["ski_km"] = None; r["ski_r"] = ""; r.pop("ski_lifts", None)
            if r["coast_km"] is not None and r["coast_km"] <= 1: after[r.get("cf")] += 1
        # docs/listings.json -> the shards; a staged *listings.json -> plain compact JSON
        shards.write_json(f, d, separators=(",", ":"), ensure_ascii=False) if f.endswith("listings.json") \
            else shards.write_json(f, d, ensure_ascii=False, indent=4)
        ski2 = Counter(d[i].get("cf") for i in idx if (d[i].get("ski_km") or 99) <= 2)
        print(f"{os.path.basename(f)}: {len(idx)} rows · within 1 km of the sea, before→after: "
              + ", ".join(f"{c} {before[c]}→{after[c]}" for c in sorted(set(before) | set(after), key=lambda c: -after[c])[:12])
              + f" · within 2 km of a lift: {dict(ski2.most_common(10))}", file=sys.stderr)

if __name__ == "__main__":
    # a caller's SIGTERM (its budget ran out) unwinds normally: subprocess.run kills a running download
    # and the scratch directory is removed
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(128 + signal.SIGTERM))
    main(sys.argv[1:] or [os.path.join(ROOT, "docs", "listings.json"), os.path.join(ROOT, "docs", "saved_plots.json")])
