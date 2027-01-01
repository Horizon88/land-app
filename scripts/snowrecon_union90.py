"""Geometry-only S2-P preparation. No candidate generation."""

from pathlib import Path
import json, subprocess, requests, sys, hashlib, time, threading
import shapely as sh, numpy as np
from concurrent.futures import ThreadPoolExecutor

W = Path("/tmp/sr90a")
W.mkdir(exist_ok=True)
OUT = Path("data/snowrecon_us_union90")
OUT.mkdir(exist_ok=True)
URL = {
    "WY": "https://services3.arcgis.com/r0iJ85SKZ4zAzz3P/arcgis/rest/services/Wyoming_Parcels_for_2026/FeatureServer/0",
    "41063": "https://services8.arcgis.com/IMdJDKFYUN1k5T2P/arcgis/rest/services/Taxlots_Public/FeatureServer/0",
    "41001": "https://services3.arcgis.com/QNL6ESLaMOiSE2DQ/arcgis/rest/services/Baker_County_Oregon_Taxlot_Shapefile/FeatureServer/0",
    "41061": "https://services2.arcgis.com/V8IPEyZH8kw6EljL/arcgis/rest/services/694_82_Taxlots/FeatureServer/1",
    "41023": "https://services6.arcgis.com/J5UstI05FoSIiaxY/arcgis/rest/services/Taxlots7_13_26/FeatureServer/0",
    "41059": "https://services3.arcgis.com/tNPgIZWOB0Efvm0g/arcgis/rest/services/Tax_Lots/FeatureServer/0",
    "41025": "https://services3.arcgis.com/e3KSI9Py4B7m3xu6/arcgis/rest/services/02_arcgis_online_Address_and_Tax_Lots_1/FeatureServer/1",
}
SMA = "https://gis.blm.gov/arcgis/rest/services/lands/BLM_Natl_SMA_Cached_with_PriUnk/MapServer/1"
lock = threading.Lock()


def guard():
    line = subprocess.check_output(["df", "-h", "/"], text=True).splitlines()[-1]
    free = int(subprocess.check_output(["df", "-k", "/"], text=True).splitlines()[-1].split()[3]) * 1024
    if free < 6 * 2**30:
        raise RuntimeError(line)
    return free


def read(p):
    return json.loads(p.read_bytes())


def save(p, d):
    p.write_text(json.dumps(d, sort_keys=True) + "\n")


def fetch(key, url, **params):
    for i in range(3):
        free = guard()
        with lock:
            log = W / (key + ".log")
            used = sum(json.loads(r)[0] for p in W.glob("*.log") for r in p.read_text().splitlines())
            if used > 2**31 - 200000000:
                raise RuntimeError("meter")
        try:
            r = requests.get(url, params={"f": "json", **params}, timeout=100)
            with lock, log.open("a") as f:
                print(json.dumps([len(r.content), free]), file=f)
            data = r.json()
            if "error" in data:
                raise ValueError(data["error"])
            return data
        except Exception as exc:
            if i == 2:
                raise
            time.sleep(2)


def meta(k):
    u = URL[k]
    m = fetch(k, u)
    n = fetch(k, u + "/query", where="1=1", returnCountOnly="true")["count"]
    d = dict(n=n, oid=m["objectIdField"], limit=m["maxRecordCount"], extent=m["extent"])
    print(k, d, flush=True)
    save(W / (k + ".meta"), d)


def pages(k):
    d = read(W / (k + ".meta"))

    def page(i):
        p = W / f"{k}-{i}.json"
        if p.exists():
            return
        r = fetch(
            k,
            URL[k] + "/query",
            where="1=1",
            outFields=d["oid"],
            orderByFields=d["oid"],
            resultOffset=i,
            resultRecordCount=min(2000, d["limit"]),
            outSR=5070,
            returnZ="false",
            returnM="false",
            geometryPrecision=2,
            f="geojson",
        )
        rows = r["features"]
        assert len(rows) == min(2000, d["limit"], d["n"] - i), (k, i, len(rows))
        save(p, [[x["properties"][d["oid"]], x["geometry"]] for x in rows])

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(page, range(0, d["n"], min(2000, d["limit"]))))
    print(k, "done", flush=True)


if __name__ == "__main__" and sys.argv[1] == "get":
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(meta, URL))
    for k in URL:
        pages(k)

CACHE = Path.home() / ".cache/snowrecon/us"


def counties():
    import fiona, pyproj

    project = pyproj.Transformer.from_crs(4269, 5070, always_xy=True)
    with fiona.open("zip://" + str(CACHE / "tl_2025_us_county.zip")) as src:
        for f in src:
            k = f.properties["GEOID"]
            if k.startswith("56") or k in URL:
                g = sh.geometry.shape(f.geometry)
                yield k, f.properties["NAME"], g, sh.transform(
                    g, lambda a: np.column_stack(project.transform(*a.T))
                )


def sma():
    ids = set()
    for state in ["WY", "OR"]:
        g = sh.total_bounds(
            [g for k, _, g, _ in counties() if k.startswith("56" if state == "WY" else "41")]
        )
        d = fetch(
            "sma",
            SMA + "/query",
            where="ADMIN_AGENCY_CODE NOT IN ('PVT','UNK','UND')",
            geometry=",".join(map(str, g)),
            geometryType="esriGeometryEnvelope",
            inSR=4269,
            returnIdsOnly="true",
        )
        ids.update(d["objectIds"])
        save(W / (state + ".sma"), d)

    def item(i):
        p = W / f"public{i}"
        if p.exists():
            return
        d = fetch(
            "sma",
            SMA + "/query",
            f="geojson",
            where=f"OBJECTID={i}",
            outFields="ADMIN_AGENCY_CODE",
            outSR=4326,
            returnZ="false",
            returnM="false",
        )
        (f,) = d["features"]
        code = f["properties"]["ADMIN_AGENCY_CODE"]
        assert code not in (None, "PVT", "UNK", "UND")
        g = sh.from_geojson(json.dumps(f["geometry"]))
        p.write_bytes(g.wkb)
        print(i, code, len(g.wkb), flush=True)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(item, sorted(ids)))


if __name__ == "__main__" and sys.argv[1] == "sma":
    sma()


def polygons(gs):
    parts = sh.get_parts(gs)
    return parts[sh.get_type_id(parts) == 3]


def index(gs):
    parts = polygons(gs)
    bad = ~sh.is_valid(parts)
    return sh.STRtree(np.concatenate([parts[~bad], polygons(sh.get_parts(sh.make_valid(parts[bad])))]))


def parcels(k):
    meta = read(W / (k + ".meta"))
    seen = set()
    chunks = []
    for i in range(0, meta["n"], min(2000, meta["limit"])):
        rows = read(W / f"{k}-{i}.json")
        seen.update(x for x, _ in rows)
        chunks.append(sh.from_geojson([json.dumps(g) if g else None for _, g in rows]))
    assert len(seen) == meta["n"]
    gs = np.concatenate(chunks)
    ok = (sh.get_dimensions(gs) == 2) & ~sh.is_empty(gs)
    return index(gs[ok]), dict(
        records=len(gs), missing=int(sum(~ok)), invalid=int(sum(~sh.is_valid(gs[ok])))
    )


def masks(state):
    import pyogrio, pyproj

    p = CACHE / ("wy-ranch/PADUS4_0_State_WY_GDB.zip" if state == "WY" else "wa-west/OR.zip")
    m, _, g, c = pyogrio.raw.read(
        f"/vsizip/{p}/PADUS4_0_State{state}.gdb",
        layer=f"PADUS4_0Fee_State_{state}",
        columns=["Own_Type", "Mang_Name"],
    )
    d = dict(zip(m["fields"], c))
    fees = sh.from_wkb(g)
    trust = np.isin(d["Mang_Name"], ["SLB", "SDOL"])
    project = pyproj.Transformer.from_crs(4326, 5070, always_xy=True)
    public = []
    for i in sorted(read(W / (state + ".sma"))["objectIds"]):
        g = sh.from_wkb((W / f"public{i}").read_bytes())
        public.append(sh.transform(g, lambda a: np.column_stack(project.transform(*a.T))))
    return index(fees[(d["Own_Type"] != "PVT") & ~trust]), index(fees[trust]), index(public)


def clipped(tree, boundary):
    gs = tree.geometries[tree.query(boundary)]
    sh.prepare(boundary)
    gs = gs[sh.intersects(boundary, gs)]
    inside = sh.contains(boundary, gs)
    edges = sh.intersection(gs[~inside], boundary)
    selected = np.concatenate([gs[inside], polygons(edges)])
    return sh.union_all(selected), len(selected)


def digest(g):
    return hashlib.sha256(sh.to_wkb(sh.normalize(g), byte_order=1, output_dimension=2)).hexdigest()


def split(county, lots, fee, trust, sma):
    public = sh.union_all([fee, trust, sma])
    if not public.is_valid:
        public = public.buffer(0)
    private = lots.difference(public)
    try:
        gaps = county.difference(public).difference(lots)
    except sh.errors.GEOSException:
        gaps = county.difference(lots).difference(public)
    assert abs(county.area - public.area - private.area - gaps.area) < 2
    return private, gaps, public


def county_job(row, trees):
    code, label, _, boundary = row
    dest = W / (code + ".result")
    if dest.exists():
        return
    print("start", code, flush=True)
    layers = {}

    def collect(key, tree):
        g, n = clipped(tree, boundary)
        layers[key] = dict(parts=n, m2=g.area)
        return g

    lots, fee, trust, sma = [collect(k, t) for k, t in zip(["parcels", "fee", "trust", "sma"], trees)]
    private, gaps, public = split(boundary, lots, fee, trust, sma)
    for k, g in [("private", private), ("trust", trust), ("gap", gaps)]:
        layers[k] = dict(parts=len(polygons([g])), m2=g.area, sha256=digest(g))
        if k != "gap":
            (W / (code + "." + k)).write_bytes(g.wkb)
    save(dest, dict(county=label, county_m2=boundary.area, excluded_m2=public.area, **layers))
    print("finish", code, private.area, gaps.area, flush=True)


def build(state):
    masks3 = masks(state)
    rows = [r for r in counties() if r[0].startswith("56" if state == "WY" else "41")]
    if state == "WY":
        tree, meta = parcels(state)
        save(W / "WY.stats", meta)

    def job(r):
        if state == "WY":
            t = tree
        else:
            t, d = parcels(r[0])
            save(W / (r[0] + ".stats"), d)
        county_job(r, [t, *masks3])

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(job, rows))


if __name__ == "__main__" and sys.argv[1] == "build":
    build(sys.argv[2])

DOC = Path("docs/snowrecon_us/union90")


def publish():
    DOC.mkdir(exist_ok=True)
    rows = {}
    for code, _, _, _ in counties():
        r = read(W / (code + ".result"))
        private, trust = [sh.from_wkb((W / (code + "." + k)).read_bytes()) for k in ("private", "trust")]
        assert private.is_valid and private.geom_type in ("Polygon", "MultiPolygon")
        assert digest(private) == r["private"]["sha256"] and digest(trust) == r["trust"]["sha256"]
        # Remove overlay slivers with a one-millimetre outward guard on the residual only.
        raw = private.area
        overlap = private.intersection(trust)
        for _ in range(3):
            if not overlap.area:
                break
            private = private.difference(sh.union_all(polygons([overlap])).buffer(0.001))
            overlap = private.intersection(trust)
        assert private.is_valid and not overlap.area, (code, overlap.area)
        r["trust_overlap_m2"] = overlap.area
        r["guard_m2"] = raw - private.area
        r["private"] = dict(parts=len(polygons([private])), m2=private.area, sha256=digest(private))
        (W / (code + ".union")).write_bytes(private.wkb)
        print(code, r["guard_m2"], flush=True)
        rows[code] = r
    groups = {}
    for group, prefix in [("Wyoming", "56"), ("Eastern Oregon", "41")]:
        selected = {k: r for k, r in sorted(rows.items()) if k.startswith(prefix)}
        hashes = "".join(k + " " + r["private"]["sha256"] + "\n" for k, r in selected.items())
        groups[group] = dict(
            counties=len(selected),
            manifest_sha256=hashlib.sha256(hashes.encode()).hexdigest(),
            **{
                field: sum(r[field]["m2"] for r in selected.values())
                for field in ["private", "trust", "gap"]
            },
        )
    logs = {}
    for p in W.glob("*.log"):
        transfers = list(map(json.loads, p.read_text().splitlines()))
        logs[p.stem] = dict(
            requests=len(transfers),
            bytes=sum(t[0] for t in transfers),
            minimum_free=min(t[1] for t in transfers),
        )
    assert (
        sum(r["bytes"] for r in logs.values()) <= 2**31
        and min(r["minimum_free"] for r in logs.values()) >= 6 * 2**30
    )
    save(
        DOC / "coverage.json",
        dict(
            groups=groups, counties=rows, sources={k: read(W / (k + ".stats")) for k in URL}, disk=logs
        ),
    )
    print(groups, logs)


if __name__ == "__main__" and sys.argv[1] == "publish":
    publish()
