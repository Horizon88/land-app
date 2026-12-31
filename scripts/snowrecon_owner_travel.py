"""Class-only owner evidence and #322 distances. No raw responses written."""

import json, re, shutil, subprocess, tempfile
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

import requests
import shapely as sh
import snowrecon_access as access
import snowrecon_owner_blocks_west as west
from snowrecon_dd_mt import DNRC
from snowrecon_neighbour_evidence import travel

RULE = "cfb42d464bf3ba1a6468a6fbf7bc45dc3fa878d9"
BLOCK = "dd66b13ce2449df83da13926fba08d7982c24f1d"
OUT = Path("data/snowrecon_us_owner_travel")
DOC = Path("docs/snowrecon_us/owner-travel.json")
SWEET = "MT-4794AFC2C63919B1"
EXTRA = set(
    """FSE-12-MT-60E3C205A81184DA FSE-13-MT-40F05849CEF88824 FSE-13-MT-E35FD609B5C6C5D3 FSE-19-MT-5C0A3CA49977601A FSE-359-ID-5670D8949325050E FSE-40-MT-9E932E6F128AC778 FSE-MonteCristo-UT-17B604A7DF525E36""".split()
)
FIELDS = {
    "MT": "OwnerName",
    "ID-Bonner": "owner1",
    "ID-Boundary": "owner_1",
    "ID-Shoshone": "Owner_Full,OWNER",
    "UT-Rich": "OWN_TYPE",
    "UT-Morgan": "OWN_TYPE",
}
PATTERNS = [
    ("government", "UNITED STATES|STATE OF (MONTANA|IDAHO|UTAH)|USDA|USFS|GOVERNMENT"),
    ("nonprofit", "LAND TRUST|FOUNDATION|CONSERVANCY|NONPROFIT"),
    ("trust", "TRUST|TRUSTEE|TRUSTEES|TRST"),
    ("ranch or agricultural entity", "RANCH(ES|ING)?|FARMS?|AGRICULTURAL|CATTLE"),
    (
        "LLC or company",
        "LLC|INC|LP|LLP|CORP|CORPORATION|LTD|COMPANY|TIMBER|LUMBER|MINING|CO",
    ),
    ("individual", "INDIVIDUAL"),
]


def classify(s):
    for name, pattern in PATTERNS:
        if re.search(r"\b(" + pattern + r")\b", s.replace(".", "")):
            return name
    return "unknown"


def pinned(rev, path):
    return json.loads(subprocess.check_output(["git", "show", rev + ":" + path]))


def scope():
    sites = {}
    layouts = {}
    parents = defaultdict(list)
    for r in pinned(RULE, "data/snowrecon_us_rule6.json")["sites"]:
        k = r["id"]
        audit = r["aligned"] == "reportable_with_stated_unknowns"
        if (
            audit
            or k in EXTRA
            or (
                k.startswith("MB-")
                and r["county"] in ("Gallatin", "Park", "Gallatin / Park")
            )
        ):
            sites[k] = (
                r["lots"],
                "MT" if r["state"] == "MT" else r["state"] + "-" + r["county"],
                audit,
            )
    folder = "data/snowrecon_us_block_meagher/"
    for parent, r in pinned(BLOCK, folder + "pending.json").items():
        if r["outcome"] == "block_improvement":
            key = r["best_measured"]
            parents[key].append(parent)
            layouts[key] = r["best_result"]
    for key in (
        "47169617101010000+47169618101010000",
        "43N07E010200+44N07E250200+44N07E360200",
    ):
        r = pinned(BLOCK, folder + key + "_0.json")
        parents[key].append(r["parent"])
        layouts[key] = r
    for k in layouts:
        sites[k] = (
            k.split("+"),
            (
                "UT-Morgan"
                if k.startswith("00-")
                else "ID-Shoshone" if "N07E" in k else "MT"
            ),
            True,
        )
    return sites, layouts, parents


def guard():
    free = shutil.disk_usage(".").free
    if free < 5 * 2**30:
        raise RuntimeError("5 GiB guard")
    return free


def query(source, lots, geom):
    guard()
    url = DNRC if source == "MT" else west.URLS[source] + "/query"
    pid = "PARCELID" if source == "MT" else west.KEYS.get(source, "PARCEL_ID")
    params = dict(
        where=pid + " IN (" + ",".join(map(repr, sorted(lots))) + ")",
        f="geojson" if geom else "json",
        outFields=pid if geom else pid + "," + FIELDS[source],
        returnGeometry=str(geom).lower(),
        outSR=4326,
        geometryPrecision=9,
    )
    found = defaultdict(list)
    try:
        with requests.get(url, params=params, timeout=35, stream=True) as resp:
            resp.raise_for_status()
            data = json.loads(resp.raw.read(4 * 2**20, decode_content=True))
        for f in data["features"]:
            a = f["properties" if geom else "attributes"]
            lot = str(a[pid]).strip()
            if lot not in lots:
                continue
            if geom:
                value = sh.make_valid(sh.geometry.shape(f["geometry"]))
            else:
                value = next(
                    (
                        " ".join(a[x].upper().split())
                        for x in FIELDS[source].split(",")
                        if a.get(x)
                    ),
                    "",
                )
                if value in (
                    "UNKNOWN",
                    "REDACTED",
                    "N/A",
                    "NONE",
                    "PRIVATE",
                    "WITHHELD",
                ):
                    value = ""
            found[lot].append(value)
    except (requests.RequestException, ValueError, KeyError):
        print(source, "pending_retry", urlparse(url).hostname)
        return {}
    return {k: v[0] for k, v in found.items() if len(v) == 1}


def owner(source, lots, values):
    names = {values.get(k) for k in lots}
    status = "matched"
    count = same = block = None
    label = "unknown"
    if source.startswith("UT-"):
        status = "category only" if all(k in values for k in lots) else "pending_retry"
    elif not all(names):
        status = "pending_retry"
    else:
        classes = {classify(s) for s in names}
        count = len(names)
        block = count == 1
        if "unknown" in classes:
            status = "inconclusive"
        else:
            same = len(classes) == 1
            label = next(iter(classes)) if same else "mixed"
    return dict(
        source=source,
        status=status,
        owner_type=label,
        owners_count=count,
        one_class=same,
        one_block=block,
    )


def save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n")


def main():
    start = guard()
    sites, layouts, parents = scope()
    evidence = {}
    geo = {}
    for source in sorted({v[1] for v in sites.values()}):
        group = {k: v[0] for k, v in sites.items() if v[1] == source and k != SWEET}
        lots = set().union(*group.values())
        values = query(source, lots, False)
        print(source, len(lots), len(values), flush=True)
        for k, ids in group.items():
            evidence[k] = owner(source, ids, values)
        needed = {x for k in group if k in layouts for x in group[k]}
        if needed:
            geo.update(query(source, needed, True))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "plots"
        subprocess.run(
            ["node", "scripts/snowrecon_access_inventory.cjs", str(path)], check=True
        )
        rows = json.loads(path.read_bytes())
    parent_points = access.centers(rows)
    rows = [(t, [x for x in d if x[0] in sites and sites[x[0]][2]]) for t, d in rows]
    rows.append(
        (
            "comparison",
            [
                [
                    k,
                    None,
                    None,
                    sh.geometry.mapping(sh.union_all([geo[x] for x in sites[k][0]])),
                ]
                for k in layouts
            ],
        )
    )
    cache = Path.home() / ".cache/snowrecon/story/access"
    access.sources(cache)
    points = access.centers(rows)
    result = access.build(cache, rows)
    existing = json.loads(Path("docs/snowrecon_access.json").read_bytes())
    ledger = json.loads(
        Path("data/snowrecon_us_neighbour_evidence/travel.json").read_bytes()
    )
    audit = {}
    for k, (_, _, required) in sites.items():
        if not required:
            continue
        km = travel(result, k)
        prior = (
            ledger.get(k)
            if k in layouts
            else travel(existing, k) if k in existing["plots"] else None
        )
        audit[k] = dict(
            origin_lon_lat=next(iter(points[k].values())),
            getting_there=km,
            prior="missing" if not prior else "current" if prior == km else "stale",
        )
        if k != SWEET:
            evidence[k]["getting_there"] = km
    handoff = {}
    for k, r in layouts.items():
        handoff[k] = dict(lots=sites[k][0], parents=parents[k])
        audit[k]["parents"] = {
            p: next(iter(parent_points[p].values())) for p in parents[k]
        }
        evidence[k].update(
            {
                f: r[f]
                for f in (
                    "assessment",
                    "return_m",
                    "vertical_m",
                    "cat_clear",
                    "return_clear",
                    "shortfall",
                )
            },
            resort="pending (owned elsewhere)",
        )
        for p in parents[k]:
            evidence.setdefault(p, {}).setdefault("comparisons", []).append(k)
    OUT.mkdir(exist_ok=True)
    save(OUT / "handoff.json", handoff)
    save(OUT / "audit.json", audit)
    save(DOC, evidence)
    print("Free before/after", start, guard())


if __name__ == "__main__":
    main()
