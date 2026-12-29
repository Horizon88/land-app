"""Field-limited, mask-only acquisition and whole-lot management checks."""

import time
from collections import Counter

import numpy as np
import requests
import shapely as sh
import snowrecon_ak_matsu as ak
import snowrecon_clearwater_mt as sweep
from rasterio.transform import from_origin

MSB = "https://services.arcgis.com/fX5IGselyy1TirdY/arcgis/rest/services/Parcels_OptOut/FeatureServer/2"
LIVE = "https://maps.matsugov.us/map/rest/services/OpenData/Cadastral_Parcels/FeatureServer/0"
SMA = "https://gis.blm.gov/akarcgis/rest/services/lands/BLM_AK_Administered_Lands_SMA/FeatureServer/0"


def query(layer, **params):
    for attempt in range(5):
        ak.guard()
        try:
            r = requests.post(
                layer + "/query", data=dict(f="json", **params), timeout=85
            )
            r.raise_for_status()
            data = r.json()
            if "error" in data:
                raise ValueError(str(data["error"])[:220])
            return data
        except (requests.RequestException, ValueError):
            if attempt == 4:
                raise
            time.sleep(2**attempt)


def mask(row):
    # The 1 km squares contain only eligible road-buffer pixels.
    i, j = map(int, row["cell"].split("_"))
    grid = from_origin(i * 25000, (j + 1) * 25000, 10, 10)
    with np.load(ak.WORK / (row["cell"] + ".npz")) as ds:
        near = np.unpackbits(ds["near"]).reshape((2500, 2500)).astype(bool)
        valid = near & np.isfinite(ds["z"])
    keep = np.zeros(valid.shape, bool)
    for x, y, low, high in row["blocks"]:
        if high - low < 150:
            raise ValueError(row["cell"])
        a, b = (24 - y % 25) * 100, (x % 25) * 100
        keep[a : a + 100, b : b + 100] = True
    return valid & keep, grid


def ids(layer, geom, typ="esriGeometryPolygon"):
    result = query(
        layer,
        geometry=geom,
        geometryType=typ,
        inSR=3338,
        spatialRel="esriSpatialRelIntersects",
        returnIdsOnly="true",
        where="1=1",
    )
    if result.get("exceededTransferLimit"):
        raise ValueError("truncated ids")
    return set(result["objectIds"] or [])


def selected(row):
    dest = ak.WORK / (row["cell"] + ".ids")
    if not dest.exists():
        a, grid = mask(row)
        result = set()
        for g in sweep.batches(a, grid):
            result.update(ids(MSB, g))
        ak.save(dest, sorted(result))
    return ak.read(dest)


def geometry(obj):
    rings = [sh.LineString(r) for r in obj["rings"] if len(r) >= 4]
    return sh.build_area(sh.node(sh.MultiLineString(rings)))


def ownership(gen, poly, land):
    """Explicit public and trust designations veto a lot, even with a private label."""
    if gen not in ("PRIVATE", "NATIVE CORP", "NO DATA", "NA", None, "UND", ""):
        return "public"
    hits = land[0].query(poly, predicate="intersects")
    codes = {
        land[1][i]
        for i in hits
        if sh.relate_pattern(poly, land[0].geometries[i], "T********")
    }
    if "NTVALL" in codes:
        return "allotment"
    if codes - {"PVT", "NTVPIC", "UND", None, ""}:
        return "public"
    if gen not in ("PRIVATE", "NATIVE CORP") or codes & {"UND", None, ""}:
        pvt = sh.union_all([land[0].geometries[i] for i in hits if land[1][i] == "PVT"])
        if not pvt.covers(poly):
            return "unknown"
    if gen == "NATIVE CORP" or "NTVPIC" in codes:
        return "native_corporation"
    return "private"


FIELDS = {MSB: "P_ID,GENOWN", SMA: "ADMIN_AGENCY_CODE"}


def metadata(layer):
    meta = ak.request(layer, {"f": "json"}).json()
    cols = {f["name"]: f["type"] for f in meta["fields"]}
    return {
        "url": layer,
        "fields": {key: cols[key] for key in FIELDS[layer].split(",")},
        "edit_ms": meta.get("editingInfo", {}).get("lastEditDate"),
    }


def fetch(layer, batch):
    path = ak.WORK / (ak.sha((layer + str(batch)).encode()) + ".features")
    if not path.exists():
        data = query(
            layer,
            objectIds=",".join(map(str, batch)),
            outFields=FIELDS[layer],
            outSR=3338,
            returnGeometry="true",
        )
        if data.get("exceededTransferLimit") or len(data["features"]) != len(batch):
            raise ValueError("Incomplete source")
        for f in data["features"]:
            if set(f["attributes"]) != set(FIELDS[layer].split(",")):
                raise ValueError("Unexpected fields")
        ak.save(path, data["features"])
    return [(f["attributes"], geometry(f["geometry"])) for f in ak.read(path)]


def get(layer, oids):
    from concurrent.futures import ThreadPoolExecutor

    step = 150 if layer == MSB else 75
    keys = sorted(oids)
    with ThreadPoolExecutor(3) as pool:
        for group in pool.map(
            lambda b: fetch(layer, b),
            [keys[i : i + step] for i in range(0, len(keys), step)],
        ):
            yield from group


def acquire():
    from concurrent.futures import ThreadPoolExecutor

    cached = ak.WORK / "layers.json"
    if not cached.exists():
        ak.save(cached, [metadata(layer) for layer in FIELDS])
    meta = ak.read(cached)
    if meta[0]["edit_ms"] != 1663375105623:
        raise ValueError("Review changed MSB release before labeling this snapshot")
    rows = [r for r in ak.read(ak.OUT / "matsu_cells.json")["rows"] if r["blocks"]]
    ids_by_cell = [selected(r) for r in rows]
    records = list(get(MSB, set().union(*ids_by_cell)))
    print(
        len(records),
        Counter(a["GENOWN"] for a, p in records),
        len({a["P_ID"] for a, p in records}),
        flush=True,
    )
    candidates = [
        p
        for a, p in records
        if a["GENOWN"] in ("PRIVATE", "NATIVE CORP", "NO DATA", "NA", None, "", "UND")
        and not p.is_empty
    ]

    def overlap(polys):
        # Envelopes are only used for management boundaries, never for parcels.
        bounds = ",".join(map(str, sh.total_bounds(polys)))
        path = ak.WORK / (ak.sha(bounds.encode()) + ".sma")
        if not path.exists():
            ak.save(path, sorted(ids(SMA, bounds, "esriGeometryEnvelope")))
        return ak.read(path)

    buckets = {}
    for p in candidates:
        buckets.setdefault(
            (int(p.centroid.x // 15000), int(p.centroid.y // 15000)), []
        ).append(p)
    with ThreadPoolExecutor(3) as pool:
        oids = set().union(*pool.map(overlap, buckets.values()))
    print("SMA", len(oids), ak.guard(), flush=True)
    units = list(get(SMA, oids))
    land = (
        sh.STRtree([p for _, p in units]),
        [a["ADMIN_AGENCY_CODE"] for a, _ in units],
    )
    classes = {}
    polys = {}
    counts = Counter()
    for a, p in records:
        k = str(a["P_ID"])
        kind = ownership(a["GENOWN"], p, land)
        if kind in ("private", "native_corporation") and not a["P_ID"]:
            kind = "missing_id"
        counts[kind] += 1
        if kind in ("private", "native_corporation"):
            if k in polys or not k.isdigit() or p.is_empty:
                raise ValueError(("invalid parcel", k))
            polys[k] = p
            classes[k] = kind
    print(counts, ak.guard(), flush=True)
    return (
        polys,
        classes,
        sh.STRtree([p for _, p in records]),
        {
            "layers": meta,
            "genown": Counter(a["GENOWN"] for a, _ in records),
            "ownership": counts,
            "features": len(records),
            "management_units": len(units),
            "by_cell": {r["cell"]: len(s) for r, s in zip(rows, ids_by_cell)},
        },
    )
