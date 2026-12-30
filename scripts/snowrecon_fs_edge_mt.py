"""Montana configuration for the shared forest-edge search."""

import os
import json
from contextvars import ContextVar
from unittest.mock import patch
from functools import lru_cache
from pathlib import Path
import fiona
import shapely as sh
from shapely.ops import transform
import snowrecon_fs_edge_corners as edge
from snowrecon_fs_edge_corners import read, save, mt, OUT, xy
from snowrecon_clearwater_mt import bounds, belt

W = Path(os.getenv("FSE_MT_WORK", edge.ROOT / ".west/fs-edge-mt"))
DOC = OUT.parent


@lru_cache(None)
def counties():
    with fiona.open("zip://" + str(mt.CACHE / "tl_2025_us_county.zip")) as src:
        return {
            f.properties["NAME"]: (
                f.properties["GEOID"],
                transform(xy, sh.geometry.shape(f.geometry)),
            )
            for f in src
            if f.properties["STATEFP"] == "30"
        }


@lru_cache(None)
def cells(st="mt"):
    priority = sh.union_all(
        [
            counties()[k][1]
            for k in (
                "Madison",
                "Gallatin",
                "Park",
                "Broadwater",
                "Meagher",
                "Sweet Grass",
            )
        ]
    )
    rows = []

    def add(layer, key, v, b):
        if v["floor_m"] is None:
            return
        p = (
            sh.box(*b)
            if len(b) == 4 and isinstance(b[0], (int, float))
            else sh.Polygon(b)
        )
        r = dict(
            cell=len(rows) + int(len(rows) >= 96),
            source=layer,
            key=key,
            floor_m=v["floor_m"],
            se_m=v["se_m"],
            ring=list(p.exterior.coords),
        )
        rows.append(dict(r, priority=box(r).intersects(priority)))

    for name, path in [
        ("clearwater", "clearwater/mt-fits"),
        ("red-lodge", "mtid-gaps/fits"),
    ]:
        for v in read(DOC / (path + ".json"))["rows"]:
            if v["inside"]:
                add(name, v["cell"], v, bounds(v))
    for layer in ("bigbelt-seam", "garnet"):
        for k, v in read(DOC / layer / "fits.json").items():
            if v.get("ring") or v.get("bounds"):
                add(layer, k, v, v.get("ring") or v["bounds"])
    for k, c in mt.WINDOWS.items():
        add("swmt", k, read(DOC / "swmt" / (k + ".json"))["fit"], mt.bounds(*c))
    # Reserve index 96 for the county-wide Ravalli audit before adding outer grid cells.
    for v in read(DOC / "clearwater/mt-fits.json")["rows"]:
        if not v["inside"]:
            add("clearwater", v["cell"], v, bounds(v))
    rows.sort(key=lambda a: (not a["priority"], a["se_m"]))
    rows.append(
        dict(
            cell=96,
            source="Ravalli",
            key="Ravalli",
            floor_m=None,
            se_m=None,
            priority=False,
        )
    )
    return rows


def box(r):
    if r["source"] == "Ravalli":
        return counties()["Ravalli"][1]
    return transform(xy, sh.segmentize(sh.Polygon(r["ring"]), 0.005))


rejected = ContextVar("rejected")
query = edge.query
source_parcel = edge.parcel


def dnrc(st, **kwargs):
    result = query(st, **kwargs)
    if kwargs.get("f") == "geojson":
        for f in result["features"]:
            a = f["properties"]
            if a["PropType"] not in ("Vacant Land", "Improved Property"):
                rejected.get().add(str(a["PARCELID"] or "").strip())
    return result


def parcel(st, ids, compare=False):
    token = rejected.set(set())
    try:
        for v, t in source_parcel(st, ids, compare):
            if v["pid"] in rejected.get():
                v["public"] = True
                t = None
            yield v, t
    finally:
        rejected.reset(token)


def configure():
    edge.guard()
    W.mkdir(exist_ok=True, parents=True)
    z = W / "PADUS4_0_State_MT_GDB.zip"
    archive = belt.CACHE / "mt.zip"
    if not archive.exists():
        mt.fetch((archive, belt.PAD_URL))
    if edge.us.file_digest(archive) != belt.PAD_SHA:
        raise ValueError("Montana PAD-US checksum")
    if not z.exists():
        z.symlink_to(archive)
    edge.SRC = {
        "mt": (
            str(W),
            edge.ob.co.DNRC,
            "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres",
            "OwnerName",
        )
    }
    edge.query = dnrc
    edge.parcel = parcel
    edge.W = W
    edge.cells = cells
    edge.box = box
    edge.counties = lambda: list(counties().values())
    edge.west.counties = lambda: [
        (code, transform(edge.ll, g)) for code, g in counties().values()
    ]


def prepare_land():
    for a in cells():
        p = W / "mt" / str(a["cell"])
        if not p.with_suffix(".land").exists():
            continue
        rows = read(p.with_suffix(".land"))
        for v in rows:
            if v["county"] == "13" or a["floor_m"] is None:
                v.pop("shape", None)
                v["outcome"] = (
                    "no_r0_floor" if v["county"] == "13" else "outside_ravalli"
                )
        save(p.with_suffix(".land"), rows)


def high():
    prepare_land()
    for a in cells():
        f = W / "mt" / str(a["cell"])
        target = f.with_suffix(".high")
        if target.exists():
            continue
        if a["floor_m"] is None:
            save(target, read(f.with_suffix(".land")))
            continue
        try:
            with patch.object(edge, "cells", lambda st: [a]):
                edge.heights()
            rows = read(target)
            for r in rows:
                if r["outcome"] == "high_corner" and r["contact_m"] < 10:
                    r["outcome"] = "contact_under_10m"
            save(target, rows)
        except (ValueError, IndexError) as err:
            raise ValueError(a["cell"]) from err


def routes(worker=0, workers=1):
    for a in cells()[worker::workers]:
        edge.route_cell("mt", a)


def known():
    import re

    hits = {}

    def scan(p):
        payload = p.read_bytes()
        if p == CLAIMS:
            payload = json.dumps(
                {k: v for k, v in read(p).items() if v["lane"] != LANE}
            ).encode()
        for lot in set(
            re.findall(
                rb"(?<![0-9A-Za-z])[0-9]{8}[0-9A-Za-z]{9}(?![0-9A-Za-z])", payload
            )
        ):
            hits.setdefault(lot.decode(), str(p.relative_to(edge.ROOT)))

    for p in sorted((edge.ROOT / "data").glob("snowrecon*lidar*.json")):
        scan(p)
    for p in sorted((edge.ROOT / "data").glob("snowrecon*owner*.json")):
        scan(p)
    for folder in [DOC, edge.ROOT / "docs/bitterroot", edge.ROOT / "docs/nevada"]:
        for p in sorted(folder.rglob("*.json")):
            if OUT not in p.parents and "masks" not in p.parts:
                scan(p)
    for p in (edge.ROOT / "docs").glob("snowrecon*.json"):
        scan(p)
    save(W / "known", hits)


def batch(name):
    path = W / (name + ".batch")
    if not path.exists():
        hits = read(W / "known")
        assigned = {k for f in W.glob("*.batch") for group in read(f) for k in group}
        items = {}
        for f in sorted(W.glob("mt/*.run")):
            if f.with_suffix(".expanded").exists():
                f = f.with_suffix(".expanded")
            for group in read(f):
                for uid in group:
                    row = read(W / "sites" / (uid + ".json"))
                    if row["tier"] in ("pass", "steep_review") and not any(
                        k.split(":")[1] in hits for k in row["lots"]
                    ):
                        items[uid] = row
        existing = {
            tuple(read(W / "sites" / (uid + ".json"))["lots"]) for uid in assigned
        }
        fresh = []
        for v in sorted(
            items.values(), key=lambda r: (len(r["lots"]), r["snowrecon_id"])
        ):
            k = tuple(v["lots"])
            if k not in existing:
                fresh.append(v)
                existing.add(k)
        with patch.object(edge, "catalog_rows", lambda: fresh):
            save(path, [[r["snowrecon_id"] for r in g] for g in edge.windows()])
    return [[read(W / "sites" / (k + ".json")) for k in group] for group in read(path)]


def expand(a):
    """Extend failed short layouts without repeating known-site variants."""
    p = W / "mt" / str(a["cell"])
    if not p.with_suffix(".run").exists() or p.with_suffix(".expanded").exists():
        return
    hits = read(W / "known")
    completed = {
        path.stem
        for path in W.glob("*.result")
        if read(path)["tier"] in ("pass", "steep_review")
    }
    completed.update(
        k
        for src in W.glob("*.source")
        if read(src).get("reason") == "empty TNM index"
        for k in read(src)["layouts"]
    )
    extend = {
        tuple(b["roots"])
        for b, ids in zip(read(p.with_suffix(".blocks")), read(p.with_suffix(".run")))
        if not completed.intersection(ids)
        and any(
            read(W / "sites" / (uid + ".json"))["tier"] in ("pass", "steep_review")
            for uid in ids
        )
    }
    if not extend:
        return
    original = edge.active_groups

    def groups(b):
        for group in original(b):
            if len(group) > 3:
                if tuple(b["roots"]) not in extend:
                    if any(
                        read(W / "sites" / (k + ".json"))["tier"]
                        in ("pass", "steep_review")
                        for k in current[tuple(b["roots"])]
                    ):
                        break
                elif any(k.split(":")[1] in hits for k in group):
                    continue
            yield group

    current = {
        tuple(b["roots"]): ids
        for b, ids in zip(read(p.with_suffix(".blocks")), read(p.with_suffix(".run")))
    }
    with patch.object(edge, "active_groups", groups):
        edge.route_cell("mt", a, True)


def reconcile():
    """Keep the complete 1–3 pass and add only fresh larger options."""
    for p in W.glob("mt/*.expanded"):
        save(
            p,
            [
                sorted(
                    set(old + extra),
                    key=lambda u: (len(read(W / "sites" / (u + ".json"))["lots"]), u),
                )
                for old, extra in zip(read(p.with_suffix(".run")), read(p))
            ],
        )


def replay():
    """Re-use each measured surface for the same lots in overlapping R0 windows."""
    sources = {}
    for f in W.glob("*.source"):
        for uid in read(f)["layouts"]:
            sources[tuple(read(W / "sites" / (uid + ".json"))["lots"])] = f
    for row in edge.catalog_rows(True):
        if row["tier"] not in ("pass", "steep_review"):
            continue
        f = sources.get(tuple(row["lots"]))
        if f is None:
            continue
        d = read(f)
        uid = row["snowrecon_id"]
        if uid not in d["layouts"]:
            d["layouts"].append(uid)
            save(f, d)

    def batches():
        for f in sorted(W.glob("*.source")):
            yield [read(W / "sites" / (k + ".json")) for k in read(f)["layouts"]]

    edge.process(batches)


def steep_replay():
    """Audit every provisional steep exception against the shared touched-cell rule."""
    import numpy as np

    for p in sorted(W.glob("sites/*.json")):
        r = read(p)
        if r.get("check", {}).get("steep_review") and "metrics" in r:
            q = transform(xy, sh.geometry.shape(r["geometry"]))
            z, t, *_ = edge.window(q, r)
            r.update(edge.verdict(r, r["metrics"], z, t))
            save(p, r)
    for f in W.glob("*.source"):
        d = read(f)
        if d.get("reason"):
            continue
        with np.load(f.with_suffix(".npz")) as g:
            z, t = g["z"], edge.Affine(*g["t"])
        for uid in d["layouts"]:
            dest = W / (uid + ".result")
            if not dest.exists():
                continue
            result = read(dest)
            if not result.get("check", {}).get("steep_review"):
                continue
            row = read(W / "sites" / (uid + ".json"))
            _, poly, _ = edge.west.rt.project(row)
            win = (
                edge.rio.windows.from_bounds(*poly.buffer(10).bounds, t)
                .round_offsets()
                .round_lengths()
            )
            result.update(
                edge.verdict(
                    row,
                    result["metrics"],
                    z[win.toslices()].astype(float),
                    edge.rio.windows.transform(win, t),
                )
            )
            save(dest, result)


CLAIMS = edge.ROOT / "data/snowrecon_us_lidar_claims.json"
INFO = OUT / "mt"
LANE = "FS-EDGE-MT"
original_resolve = edge.resolve
original_card = edge.card


def resolve(uid, b, refs, prior):
    """A previously published lot is a reference only, never a new approval."""
    if uid not in refs:
        r = read(W / "sites" / (uid + ".json"))
        if r["tier"] in ("pass", "steep_review"):
            assert any(k.split(":")[1] in prior for k in r["lots"]), uid
            refs = {
                uid: (
                    None,
                    dict(reason="Previously reported lot. No repeat measurement."),
                )
            }
    row = original_resolve(uid, b, refs, prior)
    if row["lidar_class"] == "no_lidar" and row["tier"] == "pass":
        row.update(tier="pending_lidar", check=dict(row["check"], status="pending_lidar"))
        if not row["known_lots"]:
            row["outcome"] = "pending_lidar"
    if "regression" in row:
        # #291 hashes its original route before #315 can reroute the cat.
        import numpy as np
        from hashlib import sha256

        proof = row["regression"]
        if sha256(json.dumps(proof["metrics"]).encode()).hexdigest() != proof["sha256"]:
            assert read(W / (uid + ".result"))["metrics"]["cat_rerouted"]
            r = read(W / "sites" / (uid + ".json"))
            _, poly, _ = edge.west.rt.project(r)
            with np.load(W / (row["window"] + ".npz")) as grid:
                t = edge.Affine(*grid["t"])
                win = (
                    edge.rio.windows.from_bounds(*poly.buffer(10).bounds, t)
                    .round_offsets()
                    .round_lengths()
                )
                original = edge.west.prior.measure(
                    r,
                    grid["z"][win.toslices()].astype(float),
                    edge.rio.windows.transform(win, t),
                )
            proof["metrics"] = {k: original[k] for k in proof["fields"]}
            proof["before_cat_reroute"] = True
            assert (
                sha256(json.dumps(proof["metrics"]).encode()).hexdigest()
                == proof["sha256"]
            )

    if (
        row.get("window") is None
        and row["known_lots"]
        and row["tier"] == "pending_lidar"
    ):
        row.update(tier="known_site_variant", lidar_class="prior lot excluded")
        row.pop("window", None)
    return row


def card(st, row, b):
    r = original_card(st, row, b)
    r["area"] = (
        ", ".join(
            sorted(
                {
                    max(
                        counties(),
                        key=lambda k: (
                            counties()[k][1]
                            .intersection(sh.from_wkb(b["lots"][lot]["shape"]))
                            .area
                        ),
                    )
                    for lot in row["lots"]
                }
            )
        )
        + ", MT"
    )
    return r


def claims(sources):
    """One claim per connected set of measured lots, even across cell seams."""
    existing = {k: v for k, v in read(CLAIMS).items() if v["lane"] != LANE}
    used = {lot for k in existing for lot in k.split("+")}
    groups = []
    for d in sources.values():
        for uid in d["layouts"]:
            if not (W / (uid + ".result")).exists():
                continue
            lots = {
                i.split(":")[1] for i in read(W / "sites" / (uid + ".json"))["lots"]
            }
            assert lots.isdisjoint(used)
            members = [uid]
            for g in groups.copy():
                if lots.intersection(g[0]):
                    lots.update(g[0])
                    members.extend(g[1])
                    groups.remove(g)
            groups.append((lots, members))
    for lots, ids in sorted(groups, key=lambda x: sorted(x[0])):
        uid = min(
            ids,
            key=lambda k: (
                edge.RANK.index(read(W / (k + ".result"))["tier"]),
                len(read(W / "sites" / (k + ".json"))["lots"]),
                k,
            ),
        )
        status = (
            read(W / (uid + ".result")).get("check", {}).get("status", "fails_on_lidar")
        )
        existing["+".join(sorted(lots))] = dict(
            lane=LANE,
            id=uid,
            source=str((INFO / "report.json").relative_to(edge.ROOT)),
            status=status,
        )
    CLAIMS.write_text(json.dumps(existing, indent=2) + "\n")


def publish():
    import hashlib

    sources = {p.stem: read(p) for p in sorted(W.glob("*.source"))}
    refs = {k: (src, d) for src, d in sources.items() for k in d["layouts"]}
    assert len(refs) == sum(len(d["layouts"]) for d in sources.values())
    with (
        patch.object(edge, "RANK", edge.RANK + ["known_site_variant"]),
        patch.object(edge, "resolve", resolve),
        patch.object(edge, "card", card),
    ):
        cards, stats = edge.assemble("mt", refs, read(W / "known"))
    meter = read(W / "meter")
    assert meter["used"] <= edge.LIMIT
    save(
        INFO / "report.json",
        dict(
            **stats,
            benchmark=edge.benchmark(),
            sources=sources,
            parcel_service=edge.SRC["mt"][1],
            basis="same_owner",
            module_sha256=hashlib.sha256(Path(edge.__file__).read_bytes()).hexdigest(),
            disk=dict(lidar_start=meter["start"], end=edge.guard()),
            lidar=dict(meter, limit=edge.LIMIT),
        ),
    )
    save(
        INFO / "plan.json",
        dict(
            remaining_cells=[],
            retry=[
                dict(
                    source=k,
                    host=d["host"],
                    reason=d["reason"],
                    layouts=[
                        i for i in d["layouts"] if not (W / (i + ".result")).exists()
                    ],
                )
                for k, d in sources.items()
                if d.get("reason") not in (None, "empty TNM index")
            ],
        ),
    )
    save(
        INFO / "handoff_dd.json",
        dict(
            sites=[
                dict(
                    id=r["snowrecon_id"],
                    lots=r["lots"],
                    owner_type="unknown",
                    land_swap="unknown",
                    deed_limits="unknown",
                    easement_map="unknown",
                    winter_road="unknown",
                    sale_status="unknown",
                )
                for r in cards
                if r["tier"] in ("pass", "steep_review")
            ]
        ),
    )
    for r in cards:
        print(
            r["snowrecon_id"],
            r["area"],
            r["tier"],
            r["lidar_class"],
            r["parcel"],
            r["return_m"],
            flush=True,
        )
    save(
        INFO / "access.json",
        edge.travel.build(
            edge.travel_inputs(),
            [
                (
                    "fs-edge",
                    [
                        (r["snowrecon_id"], r["lat"], r["lon"], r["geometry"])
                        for r in cards
                    ],
                )
            ],
        ),
    )
    claims(sources)
    if (INFO / "diligence.json").exists():
        from snowrecon_fs_edge_mt_dd import attach

        attach()


def measure(name):
    batches = batch(name)
    edge.lidar(lambda: batches)
    if not any(read(p).get("proof") for p in W.glob("*.result")):
        with patch.object(
            edge, "catalog_rows", lambda: [v for g in batches for v in g]
        ):
            edge.process()
    replay()
    edge.retry_gaps()


def run():
    configure()
    edge.prep("mt")
    edge.jobs(edge.inventory)
    edge.jobs(edge.classes)
    edge.layers("mt")
    edge.jobs(edge.screen)
    prepare_land()
    edge.ground()
    edge.mosaics.cache_clear()
    high()
    edge.build()
    edge.ground()
    edge.mosaics.cache_clear()
    routes()
    known()
    measure("compact")
    for a in cells():
        expand(a)
    reconcile()
    measure("extended")
    steep_replay()
    publish()


if __name__ == "__main__":
    run()
