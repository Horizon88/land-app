"""AK-5t. Public geometry, parcel identifiers and class codes only."""

import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import shapely as sh
import snowrecon_ak_matsu_land as land
from snowrecon_ak_matsu_land import ak

FNSB = "https://services.arcgis.com/f4rR7WnIfGBdVYFd/arcgis/rest/services/FNSB_Parcels_with_Taxroll_Information/FeatureServer/0"
MOA = "https://services2.arcgis.com/Ce3DhLRthdwbHlfF/arcgis/rest/services/PropertyInformation_Hosted/FeatureServer/0"
FIELDS = {
    FNSB: "PAN,Tax_Status",
    MOA: "Parcel_ID,Property_Type,Class,Land_Use",
    land.SMA: "ADMIN_AGENCY_CODE",
}
KINDS = (
    "private",
    "private_proxy",
    "native_corporation",
    "unknown",
    "allotment",
    "public",
)


def classify(tax, codes, covered, borough):
    if "NTVALL" in codes:
        return "allotment"
    if codes - {"PVT", "NTVPIC", "UND", None, ""}:
        return "public"
    if borough == "fairbanks" and tax != "TAXABLE":
        return (
            "unknown" if not tax or tax in ("NO DATA", "UND", "UNKNOWN") else "public"
        )
    if codes & {"UND", None, ""}:
        return "unknown"
    if "NTVPIC" in codes:
        return "native_corporation"
    if covered and "PVT" in codes:
        return "private"
    return "private_proxy" if borough == "fairbanks" else "unknown"


def management(records):
    buckets = defaultdict(list)
    for _, p in records:
        if not p.is_empty:
            buckets[int(p.centroid.x // 10000), int(p.centroid.y // 10000)].append(p)

    def query(polys):
        bounds = ",".join(map(str, sh.total_bounds(polys)))
        path = ak.WORK / (ak.sha(bounds.encode()) + ".sma")
        if not path.exists():
            ak.save(path, sorted(land.ids(land.SMA, bounds, "esriGeometryEnvelope")))
        return ak.read(path)

    with ThreadPoolExecutor(3) as pool:
        keys = set().union(*pool.map(query, buckets.values()))
    print("Management units", len(keys), ak.guard(), flush=True)
    areas = list(land.get(land.SMA, keys))
    return sh.STRtree([p for a, p in areas]), [a["ADMIN_AGENCY_CODE"] for a, p in areas]


def codes_for(p, tree, labels):
    hits = [
        i
        for i in tree.query(p, predicate="intersects")
        if sh.relate_pattern(p, tree.geometries[i], "T********")
    ]
    codes = {labels[i] for i in hits}
    return codes, codes == {"PVT"} and sh.union_all(tree.geometries[hits]).covers(p)


def acquire(name, cells):
    url = FNSB if name == "fairbanks" else MOA
    land.MSB = url
    land.FIELDS = FIELDS.copy()
    path = ak.WORK / "schemas.json"
    if not path.exists():
        ak.save(path, [land.metadata(u) for u in [url, land.SMA]])
    schemas = ak.read(path)
    rows = [r for r in cells["rows"] if r["blocks"]]
    with ThreadPoolExecutor(3) as pool:
        ids = list(pool.map(land.selected, rows))
    keys = set().union(*ids)
    print("Masked features", len(keys), ak.guard(), flush=True)
    records = list(land.get(url, keys))
    tree, labels = management(records)
    column = FIELDS[url].split(",")[0]

    def parcel(a):
        return str(a[column] or "").strip()

    freq = Counter(parcel(a) for a, p in records)
    kinds = Counter(dict.fromkeys(KINDS, 0))
    disagreements = Counter()
    skipped = Counter()
    polys = {}
    classes = {}
    for a, p in records:
        key = parcel(a)
        tax = a.get("Tax_Status")
        codes, covered = codes_for(p, tree, labels)
        kind = classify(tax, codes, covered, name)
        if name == "fairbanks" and ((tax == "TAXABLE") != covered):
            disagreements[kind if tax == "TAXABLE" else "pvt_without_taxable"] += 1
        kinds[kind] += 1
        if kind not in ("private", "native_corporation", "private_proxy"):
            continue
        if not re.fullmatch(r"[0-9A-Za-z.-]+", key) or freq[key] != 1:
            skipped["missing_or_ambiguous_id"] += 1
        elif p.is_empty or p.geom_type != "Polygon" or not p.is_valid:
            skipped["geometry"] += 1
        else:
            polys[key] = p
            classes[key] = kind
    print(kinds, skipped, disagreements, len(polys), ak.guard(), flush=True)
    sources = {
        "layers": schemas,
        "ownership": kinds,
        "disagreements": disagreements,
        "skipped": skipped,
        "features": len(records),
        "management_units": len(labels),
        "eligible": len(polys),
        "masked_by_cell": {r["cell"]: len(k) for r, k in zip(rows, ids)},
    }
    ak.save(
        ak.WORK / "inventory.json",
        {
            "sources": sources,
            "parcels": {k: [classes[k], p.wkb_hex] for k, p in polys.items()},
            "context": [p.wkb_hex for _, p in records if p.geom_type == "Polygon"],
        },
    )
