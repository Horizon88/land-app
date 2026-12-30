"""County adapters for the empty Idaho forest-edge windows in #346."""

import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from itertools import groupby
from pathlib import Path
from unittest.mock import patch

import snowrecon_fs_edge_corners as e
import snowrecon_fs_edge_mt as shared
from snowrecon_id_sweep import ID_PATTERN, LOCAL, STATE
from snowrecon_idwy_newsites import LAYERS
from snowrecon_mtid_gaps import GAPS

W = Path(os.getenv("ID_EDGE_WORK", e.ROOT / ".west/id-counties"))
OUT = e.OUT
INFO = OUT / "id-counties"
SERVICES = {**LOCAL, **LAYERS, "Elmore": GAPS["Elmore"], "Bear Lake": STATE}
COMPARE = {
    "Clearwater": "Owner1",
    "Benewah": "DisplayNam",
    "Shoshone": "Owner_Full",
    "Boundary": "owner_1",
    "Blaine": "Owner1,Owner2",
    "Bonner": "owner1,owner2",
    "Bannock": "OwnerName",
    "Madison": "OWNER1,OWNER2",
    "Owyhee": "Owner1,Owner2,Owner3,Owner4,Owner5,Owner6",
    "Franklin": "Owner1,Owner2,Owner3,Owner4,Owner5,Owner6",
}
ORDER = [
    258,
    259,
    260,
    275,
    276,
    291,
    292,
    359,
    360,
    134,
    151,
    227,
    242,
    243,
    244,
    90,
    3,
    4,
    5,
    6,
    14,
    66,
]
read, save = e.read, e.save


def fits():
    src = OUT / "id.ledger.json.gz"
    assert (
        hashlib.sha256(src.read_bytes()).hexdigest()
        == "f19af5fbbf8edf2e2cec3ef0f4dc29e36be92171e449194f787b97dd97a2d768"
    )
    data = json.loads(gzip.decompress(src.read_bytes()))
    return sorted(
        [v["fit"] for v in data if not v["parcels"]],
        key=lambda a: ORDER.index(a["cell"]) if a["cell"] in ORDER else len(ORDER),
    )


def fields(c):
    return ",".join(filter(None, [SERVICES[c][1], COMPARE.get(c)]))


def call(c, **kw):
    if "outFields" in kw and kw["outFields"] != fields(c):
        raise ValueError("field mismatch")
    if c == "Bear Lake":
        kw["where"] = "County='Bear Lake'"
    return original(c, **kw)


original = e.query


def configure():
    e.guard()
    W.mkdir(exist_ok=True, parents=True)
    e.W = W
    e.valid_id = valid
    e.cells = lambda st: fits()
    e.SRC.update(
        {k: ("", url, f, COMPARE.get(k, "")) for k, (url, f) in SERVICES.items()}
    )


def inventory():
    e.prep("id")
    with e.fiona.open("zip://" + str(e.mt.CACHE / "tl_2025_us_county.zip")) as src:
        counties = {
            f.properties["NAME"]: e.transform(e.xy, e.sh.geometry.shape(f.geometry))
            for f in src
            if f.properties["STATEFP"] == "16"
        }
    jobs = []
    for a in fits():
        cell = a["cell"]
        line = e.sh.from_wkb((W / "id" / f"{cell}.wkb").read_bytes())
        for county, c in counties.items():
            if line.distance(c) <= 50:
                jobs.append((cell, county, line.intersection(c.buffer(50))))
    with ThreadPoolExecutor(7) as pool:
        list(pool.map(inventory_one, jobs))


def inventory_one(job):
    cell, c, line = job
    path = W / "county" / f"{cell}-{c}.json"
    if path.exists():
        return
    report = {
        "cell": cell,
        "county": c,
        "edge_m": line.length,
        "url": SERVICES.get(c, STATE)[0],
    }
    if c not in SERVICES:
        report.update(
            status="restricted"
            if c in ("Custer", "Lemhi", "Adams")
            else "no_open_layer",
            source="id-sweep/sources.json",
        )
    else:
        report.update(
            outFields=fields(c),
            basis="same_owner" if c in COMPARE else "contiguity",
            counts=[],
        )
        try:
            for paths in e.batches(line, 400 if cell == 151 else 2500):
                args = {
                    "geometry": json.dumps(
                        {"paths": paths, "spatialReference": {"wkid": 5070}},
                        separators=(",", ":"),
                    ),
                    "geometryType": "esriGeometryPolyline",
                    "inSR": 5070,
                    "distance": 50,
                    "units": "esriSRUnit_Meter",
                    "spatialRel": "esriSpatialRelIntersects",
                }
                if cell == 151:
                    buffered = e.sh.MultiLineString(paths).buffer(50)
                    rings = [
                        list(r.coords)
                        for g in e.sh.get_parts(buffered)
                        for r in [g.exterior, *g.interiors]
                    ]
                    args = {
                        "geometry": json.dumps(
                            {"rings": rings, "spatialReference": {"wkid": 5070}}
                        ),
                        "geometryType": "esriGeometryPolygon",
                        "inSR": 5070,
                        "spatialRel": "esriSpatialRelIntersects",
                    }
                n = call(c, **args, returnCountOnly="true")["count"]
                ids = sorted(call(c, **args, returnIdsOnly="true")["objectIds"] or [])
                if len(set(ids)) != n:
                    raise ValueError("count mismatch")
                report["counts"].append({"count": n, "ids": ids})
            report.update(status="screened")
        except (KeyError, RuntimeError, ValueError) as exc:
            report.update(status="adapter_failed", error=type(exc).__name__)
    save(path, report)
    print(
        cell,
        c,
        report["status"],
        sum(k["count"] for k in report.get("counts", [])),
        flush=True,
    )


PUBLIC = re.compile(
    r"\b(united states|usda|forest service|bureau of land management|state of|tribes?|tribal|national forest|department of|city of|county of|public lands|state land|usfs|blm|idaho state|u s a|school district|bureau of reclamation|idaho department|idaho dept)\b"
)
original_id = e.valid_id


def valid(pid):
    return original_id(pid) or bool(
        re.fullmatch(ID_PATTERN, pid) and len(re.findall("[0-9]", pid)) >= 4
    )


def sanitize(c, f):
    a = f["properties"]
    if set(a) != set(fields(c).split(",")):
        raise ValueError("unexpected attributes")
    pid = str(a.get(fields(c).split(",")[0]) or a.get("pin") or "").strip()
    if not valid(pid):
        pid = ""
    token = (
        tuple(
            v for k in COMPARE.get(c, "").split(",") if (v := e.ob.normalize(a.get(k)))
        )
        or None
    )
    public = bool(a.get("PUBLIC_STD") or token and PUBLIC.search(" ".join(token)))
    if c not in COMPARE:
        token = ("contiguity",)
    if "ClassCd" in a and (not a["ClassCd"] or str(a["ClassCd"]).startswith("6")):
        token = None
    if public:
        token = None
    return {
        "pid": pid,
        "county": c,
        "geometry": f["geometry"],
        "public": public,
        "basis": "same_owner" if c in COMPARE else "contiguity",
        "comparable": bool(token),
    }, token


def parcel(c, ids, compare=True):
    for i in range(0, len(ids), 120):
        part = ids[i : i + 120]
        records = call(
            c,
            f="geojson",
            objectIds=",".join(map(str, part)),
            outFields=fields(c),
            outSR=4326,
            geometryPrecision=9,
        )["features"]
        if len(records) != len(part):
            raise ValueError("partial page")
        for f in records:
            yield sanitize(c, f)


def download(path):
    d = read(path)
    if d["status"] != "screened" or path.with_suffix(".safe").exists():
        return
    ids = sorted({oid for b in d["counts"] for oid in b["ids"]})
    try:
        rows = [r for r, _ in parcel(d["county"], ids)]
        assert len(rows) == len(ids)
        save(path.with_suffix(".safe"), rows)
        print(
            path.stem,
            len(rows),
            sum(v["comparable"] for v in rows),
            sum(not v["pid"] for v in rows),
            flush=True,
        )
    except (RuntimeError, ValueError, KeyError) as ex:
        print(path.stem, type(ex).__name__, flush=True)
        d.update(status="adapter_failed", error=type(ex).__name__)
        save(path, d)


def fetch():
    with ThreadPoolExecutor(7) as pool:
        list(
            pool.map(
                download,
                sorted(
                    (W / "county").glob("*.json"),
                    key=lambda x: -int(x.stem.split("-")[0]),
                ),
            )
        )


def files(a):
    return sorted((W / "county").glob(str(a["cell"]) + "-*.json"))


def base(a):
    return W / "id" / str(a["cell"])


def land():
    e.layers("id")
    for a in fits():
        p = base(a)
        assert files(a)
        if p.with_suffix(".land").exists():
            continue
        counts = []
        rows = []
        for file in files(a):
            d = read(file)
            if d["status"] != "screened":
                continue
            rows.extend(read(file.with_suffix(".safe")))
            for b in d["counts"]:
                counts.append(
                    {
                        "count": b["count"],
                        "ids": [d["county"] + ":" + str(x) for x in b["ids"]],
                    }
                )
        assert len(rows) == len({v for b in counts for v in b["ids"]})
        save(p.with_suffix(".counts"), counts)
        save(p.with_suffix(".class"), rows)
        e.screen(("id", a))


def ground():
    e.SRC = {"id": e.SRC["id"]}
    active = [a for a in fits() if base(a).with_suffix(".land").exists()]
    e.cells = lambda st: active
    e.ground()
    e.heights()


@lru_cache(None)
def borders():
    with e.fiona.open("zip://" + str(e.mt.CACHE / "tl_2025_us_county.zip")) as src:
        return {
            f.properties["NAME"]: e.sh.geometry.shape(f.geometry)
            for f in src
            if f.properties["STATEFP"] == "16"
        }


def neighbors(st, **kw):
    bounds = e.sh.box(*map(float, kw["geometry"].split(",")))
    keys = [c for c, g in borders().items() if c in SERVICES and g.intersects(bounds)]
    if "returnCountOnly" in kw:
        return {"count": sum(call(c, **kw)["count"] for c in keys)}
    return {
        "objectIds": [(c, i) for c in keys for i in call(c, **kw)["objectIds"] or []]
    }


def neighbors_by_id(st, ids, compare):
    for c, items in groupby(ids, key=lambda x: x[0]):
        yield from parcel(c, [v[1] for v in items], compare)


def rings():
    e.query = neighbors
    e.parcel = neighbors_by_id
    e.layers("id")
    borders()
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(e.rings, [("id", a) for a in fits()]))


def routes():
    e.SRC = {"id": e.SRC["id"]}
    e.routes(int(sys.argv[2]), int(sys.argv[3]))


INTEGRATION = "cca8b06bc48a2c8d5faa684447238b449c5a4c2d"


def known():
    e.SRC = {"id": e.SRC["id"]}
    e.known()
    hits = read(W / "known")
    ids = {
        k.split(":")[1]
        for a in fits()
        for b in read(base(a).with_suffix(".blocks"))
        for k in b.get("lots", {})
    }
    # Ignore our own measurements on replay. All earlier claims remain exclusions.
    for key, claim in read(shared.CLAIMS).items():
        if claim["lane"] == LANE:
            for pid in key.split("+"):
                if pid in hits:
                    hits[pid] = [
                        f
                        for f in hits[pid]
                        if f != "data/snowrecon_us_lidar_claims.json"
                    ]
                    if not hits[pid]:
                        del hits[pid]
    for path in [
        "docs/snowrecon_us/fs-edge/id.json",
        "data/snowrecon_us_lidar_claims.json",
    ]:
        data = subprocess.check_output(["git", "show", INTEGRATION + ":" + path])
        for k in ids:
            if k.encode() in data:
                hits.setdefault(k, []).append(INTEGRATION + ":" + path)
    save(W / "known", hits)
    print(
        Counter(
            r["tier"]
            for r in e.catalog_rows(True)
            if all(k.split(":")[1] not in hits for k in r["lots"])
        )
    )
    print(Counter(x for vs in hits.values() for x in vs).most_common(10))


def duplicate_ids():
    return {
        k
        for a in fits()
        for b in read(base(a).with_suffix(".blocks"))
        for k, v in b.get("lots", {}).items()
        if v.get("outcome") == "duplicate_id"
    }


def pending():
    prior = read(W / "known")
    invalid = duplicate_ids()
    e.SRC = {"id": e.SRC["id"]}
    return [
        r
        for r in e.catalog_rows(True)
        if r["tier"] in ("pass", "steep_review", "discretion")
        and not any(k in invalid or k.split(":")[1] in prior for k in r["lots"])
    ]


def lidar():
    done = {k for f in W.glob("*.source") for k in read(f)["layouts"]}
    items = [r for r in pending() if r["snowrecon_id"] not in done]
    # Present discretion to the batch planner only. Analysis uses the original metrics.
    # Use the same spatial buckets as provisionally eligible layouts.
    planning = [
        dict(r, tier="steep_review") if r["tier"] == "discretion" else r for r in items
    ]
    original_by_id = {r["snowrecon_id"]: r for r in items}
    with patch.object(e, "catalog_rows", return_value=planning):
        batches = [
            [original_by_id[v["snowrecon_id"]] for v in group] for group in e.windows()
        ]
    print(len(items), len(batches), flush=True)
    e.lidar(lambda: batches)


def process():
    def batches():
        for file in sorted(W.glob("*.source")):
            yield [read(W / "sites" / (uid + ".json")) for uid in read(file)["layouts"]]

    e.process(batches, int(sys.argv[2]), int(sys.argv[3]))


def expand():
    for a in fits()[int(sys.argv[2]) :: int(sys.argv[3])]:
        e.route_cell("id", a, True)


def gaps():
    e.retry_gaps()


LANE = "FS-EDGE-ID-COUNTIES"


def label_coarse(row):
    # evaluate_site also runs on 10 m grids. Its internal status names refer to lidar.
    if row["lidar_class"].startswith("not checked") and "check" in row:
        row["check"]["status"] = "not_checked_10m"


def publish():
    e.SRC = {"id": e.SRC["id"]}
    sources = {p.stem: read(p) for p in sorted(W.glob("*.source"))}
    refs = {uid: (name, d) for name, d in sources.items() for uid in d["layouts"]}
    assert all(
        d.get("reason") or (W / (uid + ".result")).exists()
        for uid, (_, d) in refs.items()
    )
    assert set(refs) == {r["snowrecon_id"] for r in pending()}
    prior = read(W / "known")
    invalid = duplicate_ids()
    original_resolve = e.resolve

    def resolve(uid, b, refs, prior):
        row = read(W / "sites" / (uid + ".json"))
        duplicates = sorted(invalid.intersection(row["lots"]))
        known_lots = {
            k: prior[k.split(":")[1]] for k in row["lots"] if k.split(":")[1] in prior
        }
        if duplicates or known_lots:
            # Keep the original 10 m gate figures, without promoting unmeasured terrain.
            out = dict(
                e.compact(row),
                block_id=b["block_id"],
                tier_10m=row["tier"],
                return_10m=row.get("return_m"),
                known_lots=known_lots,
                duplicate_ids=duplicates,
                lidar_class="not checked (10 m only)",
                outcome="known_site_variant" if known_lots else "duplicate_id",
            )
            if duplicates:
                out["tier"] = "fail"
            return out
        return original_resolve(uid, b, refs, prior)

    destination = W / "assembled"
    destination.mkdir(exist_ok=True)
    with patch.object(e, "OUT", destination), patch.object(e, "resolve", resolve):
        cards, report = e.assemble("id", refs, prior)
    ledger = json.loads(
        gzip.decompress((destination / "id.ledger.json.gz").read_bytes())
    )
    for entry in ledger:
        for row in entry["layouts"]:
            label_coarse(row)
            if row["outcome"] in ("known_site_variant", "duplicate_id"):
                row["tier"] = row["outcome"]
    report["totals"] = e.stats(ledger)
    report["cells"] = {v["fit"]["cell"]: e.stats([v]) for v in ledger}
    for v in cards:
        label_coarse(v)
        v["block_basis"] = (
            "same recorded name" if v["same_owner"] else "contiguity only"
        )
        print(
            v["tier"],
            v["snowrecon_id"],
            v["area"],
            v["parcel"],
            v["return_m"],
            flush=True,
        )
    INFO.mkdir(exist_ok=True, parents=True)
    save(OUT / "id-counties.json", {"rows": cards})
    (INFO / "ledger.json.gz").write_bytes(
        gzip.compress(
            json.dumps(ledger, separators=(",", ":"), allow_nan=False).encode(), mtime=0
        )
    )
    audit = []
    for a in fits():
        for f in files(a):
            d = read(f)
            batches = d.pop("counts", [])
            d.update(
                batches=[
                    {"count": b["count"], "unique": len(set(b["ids"]))} for b in batches
                ],
                records=len({x for b in batches for x in b["ids"]}),
            )
            audit.append(d)
    cells = {}
    for a in fits():
        statuses = {r["status"] for r in audit if r["cell"] == a["cell"]}
        cells[a["cell"]] = next(
            k
            for k in ("screened", "adapter_failed", "restricted", "no_open_layer")
            if k in statuses
        )
    meter = read(W / "meter")
    assert meter["used"] <= e.LIMIT
    save(
        INFO / "report.json",
        {
            "states": {"id": report},
            "distinct_parcel_ids": len(
                {
                    (r["county"], r["pid"])
                    for a in ledger
                    for r in a["parcels"]
                    if r["pid"]
                }
            ),
            "distinct_high_corner_ids": len(
                {
                    (r["county"], r["pid"])
                    for a in ledger
                    for r in a["parcels"]
                    if r["outcome"] == "high_corner"
                }
            ),
            "site_tiers": Counter(card["tier"] for card in cards),
            "site_lidar": Counter(card["lidar_class"] for card in cards),
            "base": "b504f01ab6e43d07bb5cca3908ade180171e973c",
            "date_utc": time.strftime("%Y-%m-%d", time.gmtime()),
            "module_sha256": hashlib.sha256(Path(e.__file__).read_bytes()).hexdigest(),
            "county_queries": audit,
            "cell_status": cells,
            "parcels_by_county": Counter(
                v["county"] for entry in ledger for v in entry["parcels"]
            ),
            "blocks_by_basis": Counter(
                next(iter(b["lots"].values()))["basis"] if b["lots"] else "unresolved"
                for entry in ledger
                for b in entry["blocks"]
            ),
            "benchmark": e.benchmark(),
            "sources": sources,
            "lidar": dict(meter, limit=e.LIMIT),
            "disk": {
                "end": e.guard(),
                "lidar_start": meter["start"],
                "lidar_low": meter["low"],
            },
        },
    )
    save(
        INFO / "plan.json",
        {
            "remaining_cells": [],
            "retry": [
                {
                    "source": name,
                    "host": d["host"],
                    "reason": d["reason"],
                    "layouts": [
                        u for u in d["layouts"] if not (W / (u + ".result")).exists()
                    ],
                }
                for name, d in sources.items()
                if d.get("reason") not in (None, "empty TNM index")
            ],
        },
    )
    save(
        INFO / "handoff_dd.json",
        {
            "sites": [
                {
                    "id": v["snowrecon_id"],
                    "lots": v["lots"],
                    "owner_type": "unknown",
                    "land_swap": "unknown",
                    "deed_limits": "unknown",
                    "easement_map": "unknown",
                    "winter_road": "unknown",
                    "sale_status": "unknown",
                }
                for v in cards
            ]
        },
    )
    save(
        INFO / "access.json",
        e.travel.build(
            e.travel_inputs(),
            [
                (
                    "fs-edge",
                    [
                        (v["snowrecon_id"], v["lat"], v["lon"], v["geometry"])
                        for v in cards
                    ],
                )
            ],
        ),
    )
    with patch.multiple(shared, W=W, INFO=INFO, LANE=LANE):
        shared.claims(sources)


if __name__ == "__main__":
    configure()
    actions = (
        inventory,
        fetch,
        land,
        ground,
        rings,
        routes,
        known,
        lidar,
        process,
        expand,
        gaps,
        publish,
    )
    {fn.__name__: fn for fn in actions}[sys.argv[1]]()
