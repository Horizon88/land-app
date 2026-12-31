"""Metered follow-up to #416. No new inventory, floors or tier changes."""

from pathlib import Path
import json, subprocess, threading, os
from collections import defaultdict, Counter
import numpy as np
import shapely as sh
from shapely.ops import transform
import snowrecon_neighbour_evidence as n
from snowrecon_neighbour_evidence import read, save, audit as a
import snowrecon_fs_edge_mt_lidar as edge

ROOT = n.ROOT
WORK = Path(os.getenv("LIDAR_COMPLETE_WORK", "/tmp/lc38"))
OUT = ROOT / "data/snowrecon_us_lidar_complete"
PIN = "225f6e25c0370447c92b7e7c2af2784304c8c9aa"
TOP = [
    "FSE-28-MT-BC5A753D7453A623",
    "FSE-32-MT-4143A39BE946148E",
    "FSE-12-MT-E0EBF246D0D6F66C",
    "FSE-41-MT-8D1F445629539F15",
]


def pinned(name):
    return json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":data/snowrecon_us_block_meagher/" + name + ".json"], cwd=ROOT
        )
    )


def guard():
    return n.guard()


lock = threading.Lock()


def reserve(count):
    with lock:
        free = guard()
        path = n.WORK / "bytes"
        total = int(path.read_text()) + count
        if total > 2**31:
            raise RuntimeError("download limit")
        path.write_text(str(total))
        with (n.WORK / "log").open("a") as f:
            f.write(f"{count} {free}\n")


class Meter:
    charge = staticmethod(reserve)


def start(name):
    guard()
    read(n.CLAIMS)
    n.WORK = a.WORK = WORK / name
    n.WORK.mkdir(exist_ok=True, parents=True)
    if not (n.WORK / "bytes").exists():
        (n.WORK / "bytes").write_text("0")
    n.locked_reserve = a.reserve = reserve
    a.guard = guard
    a.LIMIT = 2**31


def top():
    start("top")
    rows = {r["snowrecon_id"]: r for r in read(ROOT / "docs/snowrecon_us/fs-edge/mt.json")["rows"]}
    for uid in TOP:
        r = rows[uid]
        _, p, inv = a.route.project(r)
        path = n.WORK / (uid + ".catalog")
        if not path.exists():
            save(
                path,
                dict(
                    primary=edge.query(
                        edge.PRIMARY, transform(inv, p.buffer(500).envelope).bounds, Meter()
                    ),
                    seamless=edge.query(edge.SEAMLESS, sh.geometry.shape(r["geometry"]).bounds, Meter()),
                ),
            )
        catalog = read(path)
        print(uid, [v["total"] for v in catalog.values()], flush=True)
        urls = catalog["primary"]["products"]
        if urls and not (n.WORK / (uid + ".npy")).exists():
            save(n.WORK / (uid + ".json"), sorted(urls))
            n.download((uid, r))


def scope():
    parents = {(x["lots"], x["floor_m"]): x["sites"] for x in pinned("plan") if x["retry"]}
    req = pinned("pending")
    for row in pinned("retries"):
        if row["result"]["status"] == "measured":
            continue
        k, f = row["lots"], row["floor_m"]
        ids = parents[k, f]
        main = min(i for i in ids if i in req)
        yield dict(lots=k, floor_m=f, sites=ids, parent=main, previous=row["result"]["reason"])


def shapes():
    from unittest.mock import patch

    start("geometry")
    urls = {lot: url for url, lots in n.targets().items() for lot in lots}
    targets = defaultdict(list)
    for lot in sorted({k for x in scope() for k in x["lots"].split("+")}):
        targets[urls[lot]].append(lot)
    with patch.object(n, "targets", return_value=targets):
        n.footprints()
    geo = n.geometries()
    assert set(geo) == {k for batch in targets.values() for k in batch}


def groups():
    d = defaultdict(list)
    for x in scope():
        d[x["parent"]].append(x)
    return d


def footprints():
    n.WORK = WORK / "geometry"
    return n.geometries()


def wide(index):
    geo = footprints()
    parent, jobs = list(groups().items())[index]
    start("wide" + str(index))
    k = "union"
    p = sh.union_all([geo[x] for x in {i for j in jobs for i in j["lots"].split("+")}])
    job = n.row(k, p)
    if not (n.WORK / "union.npy").exists():
        n.download((k, job))


def clip(index):
    import snowrecon_sale_title as t

    geo = footprints()
    parent, jobs = list(groups().items())[index]
    start("land" + str(index))
    lots = sorted({i for j in jobs for i in j["lots"].split("+")})
    area = sh.union_all([geo[k] for k in lots])
    sources = [(n.ob.mt.west.PAD, "Own_Type <> 'PVT' OR Own_Type IS NULL")]
    if parent.startswith(("ASM", "MB")):
        sources.append((n.ob.mt.MT + "2", "1=1"))
    public = []
    for url, where in sources:
        guard()
        resp = t.query(n.WORK, url, "OBJECTID", area.bounds, where)
        assert not resp.get("error"), resp.get("error")
        public.extend(g.intersection(area.envelope) for g, _ in t.features(resp))
    mask = sh.union_all(public)
    fwd = n.w.projector(area.centroid.x)[0]
    result = {}
    for k in lots:
        g = geo[k]
        cut = g.intersection(mask)
        result[k] = dict(
            geometry=sh.geometry.mapping(g.difference(mask)),
            overlap=n.ob.overlap(transform(fwd, g), transform(fwd, cut)) if cut.area else None,
        )
    save(n.WORK / "private", dict(sources=sources, lots=result))
    print(index, len(lots), sum(bool(v["overlap"]) for v in result.values()), flush=True)


def pending(reason, host="prd-tnm.s3.amazonaws.com"):
    return dict(status="pending", reason=reason, host=host)


def evaluate(job, grid, top_lead=False):
    z, t = grid
    _, p, inv = a.route.project(job)
    needed = a.geometry_mask([p.buffer(5)], z.shape, t, invert=True)
    if (
        not sh.box(*a.rio.transform.array_bounds(*z.shape, t)).covers(p.buffer(5))
        or not np.isfinite(z[needed]).all()
    ):
        return pending("incomplete 1 m footprint + 5 m buffer")
    m = a.analyse(dict(job, rule="R0"), grid)
    mask = a.geometry_mask([p], z.shape, t, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    _, sus = a.route.terrain.steep_runs(z, mask & (slope > 35), t.a)
    fwd = n.w.projector(job["lon"])[0]

    def trace(line):
        if not line:
            return None
        g = transform(fwd, sh.LineString(line["polyline"]))
        touched = a.geometry_mask([g], z.shape, t, all_touched=True, invert=True)
        return dict(
            inside=bool(p.covers(g)),
            steep_hits=int((touched & (slope > 35)).sum()),
            sustained_hits=int((touched & sus).sum()),
            length_m=line["length_m"],
            max_deg=line["max_deg"],
        )

    cat, ret = m["cat"], m["return_line"]
    original = trace(cat)
    if cat and ret and (original["sustained_hits"] or (top_lead and original["steep_hits"])):

        def cell(point):
            return np.ravel_multi_index(a.rio.transform.rowcol(t, *fwd(*point)), z.shape)

        edges = a.route.links(z, mask & ~((slope > 35) if top_lead else sus), p, t)
        path = a.route.ascent(edges, z, cell(ret["polyline"][-1]), cell(cat["polyline"][-1]), 25)
        alt = a.route.describe(path, z, t, p, inv)
        if alt and trace(alt)["sustained_hits"] == 0:
            cat = alt
    c, r = trace(cat), trace(ret)
    clear = [bool(v and v["inside"] and not v["sustained_hits"]) for v in (c, r)]
    tier, short = n.ob.classify(m, *clear)
    record = dict(
        status="measured",
        assessment=tier,
        cat_clear=clear[0],
        return_clear=clear[1],
        both_clear=all(clear),
        cat=c,
        descent=r,
        road_m=job["road_m"],
        shortfall=short,
        required_cells=int(needed.sum()),
        **{k: m[k] for k in ["vertical_m", "return_m", "days", "steep_max_run_m", "gates"]},
    )
    if top_lead:
        record["original_cat"] = original
        for summary, line in ((c, cat), (r, ret)):
            if line:
                summary["polyline"] = line["polyline"]
    return record


def leads():
    start("top")
    rows = {r["snowrecon_id"]: r for r in read(ROOT / "docs/snowrecon_us/fs-edge/mt.json")["rows"]}
    for uid in TOP:
        path = n.WORK / (uid + ".catalog")
        if not path.exists():
            continue
        r = rows[uid]
        catalog = read(path)
        if not any(x["total"] for x in catalog.values()):
            d = dict(
                pending("no_lidar: no project or seamless 1 m product", "tnmaccess.nationalmap.gov"),
                lidar="no_lidar",
                cat_clear=None,
                return_clear=None,
                both_clear=None,
            )
        else:
            grid = n.window(r)
            if not grid:
                raise RuntimeError("missing top lead coverage: " + uid)
            d = evaluate(r, grid[0], True)
            d["lidar"] = {
                "pass": "confirmed",
                "steep terrain review": "confirmed_with_steep_review",
                "discretion": "weakened",
                "fail": "fails_on_lidar",
            }[d["assessment"]]
            d["source"] = read(path.with_suffix(".info"))
        d.update(
            id=uid,
            catalog=catalog,
            lots=r["lots"],
            floor_m=r["floor_m"],
            prior_cat_hits=r["cat_hits"],
            prior_return_hits=r["return_hits"],
        )
        save(path.with_suffix(".result"), d)
        print(uid, d["lidar"], d["both_clear"], d.get("return_m"), flush=True)


def measure(index, shard=0, count=1):
    parent, rows = list(groups().items())[index]
    land = read(WORK / ("land" + str(index)) / "private")["lots"]
    geo = {k: sh.geometry.shape(v["geometry"]) for k, v in land.items()}
    start("wide" + str(index))
    area = sh.union_all(list(geo.values()))
    roads = n.roads(area, area.centroid.x)
    assert roads is not None, "TIGER coverage"
    fwd = n.w.projector(area.centroid.x)[0]
    for i, x in enumerate(rows):
        if i % count != shard:
            continue
        path = n.WORK / (str(i) + ".result")
        if path.exists():
            continue
        guard()
        keys = x["lots"].split("+")
        p = sh.union_all([geo[k] for k in keys])
        job = dict(n.row(x["lots"], p), floor_m=x["floor_m"], road_m=transform(fwd, p).distance(roads))
        grid = n.window(job)
        if not grid:
            save(path, pending("incomplete 1 m footprint + 5 m buffer after mosaic"))
            continue
        r = evaluate(job, grid[0])
        r["windows"] = grid[1]
        r["boundary_review"] = any(
            land[k]["overlap"] and land[k]["overlap"]["status"] == "boundary_review" for k in keys
        )
        save(path, r)
        print(index, i, r.get("assessment"), r.get("return_m"), flush=True)


IMAGE = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage"


def image_grid(job):
    import requests

    epsg, p, _ = a.route.project(job)
    x, y, X, Y = [
        int((np.floor if i < 2 else np.ceil)(v / 3)) * 3 for i, v in enumerate(p.buffer(12).bounds)
    ]
    tr = a.Affine(3, 0, x, 0, -3, Y)
    z = np.full(((Y - y) // 3, (X - x) // 3), np.nan)
    for left in range(x, X, 1800):
        for bottom in range(y, Y, 1800):
            right, top = min(left + 1800, X), min(bottom + 1800, Y)
            box = (left, bottom, right, top)
            w, h = right - left, top - bottom
            params = dict(
                bbox=",".join(map(str, box)),
                bboxSR=epsg,
                imageSR=epsg,
                size=f"{w},{h}",
                format="tiff",
                pixelType="F32",
                interpolation="RSP_BilinearInterpolation",
                f="image",
            )
            guard()
            reserve(w * h * 6 + 65536)
            with requests.get(IMAGE, params=params, stream=True, timeout=80) as response:
                response.raise_for_status()
                data = response.raw.read(w * h * 6 + 65536)
            with a.rio.MemoryFile(data) as mem, mem.open() as ds:
                if (
                    ds.shape != (h, w)
                    or not np.allclose(ds.bounds, box, rtol=0, atol=1e-4)
                    or ds.crs.to_epsg() != epsg
                ):
                    raise ValueError("Unexpected image grid")
                part = z[(Y - top) // 3 : (Y - bottom) // 3, (left - x) // 3 : (right - x) // 3]
                a.reproject(
                    ds.read(1, masked=True).filled(np.nan),
                    part,
                    src_transform=ds.transform,
                    src_crs=epsg,
                    src_nodata=np.nan,
                    dst_transform=tr * a.Affine.translation((left - x) // 3, (Y - top) // 3),
                    dst_crs=epsg,
                    dst_nodata=np.nan,
                    resampling=a.Resampling.bilinear,
                )
    return z, tr


def equivalent(reference, value):
    return value is not None and abs(reference - value) <= 0.5


def control():
    import requests

    k = "00-0002-2168"
    geo = footprints()
    start("control")
    previous = next(x for x in pinned("retries") if x["lots"] == k)
    ref = previous["result"]
    job = dict(n.row(k, geo[k]), floor_m=previous["floor_m"], road_m=ref["road_m"])
    fixture = dict(url=IMAGE, lots=k, reference=ref["return_m"], tolerance_m=0.5, return_m=None)
    try:
        result = evaluate(job, image_grid(job))
        fixture.update(return_m=result.get("return_m"), reason=result.get("reason"))
    except (requests.RequestException, a.rio.errors.RasterioIOError, ValueError) as e:
        fixture["reason"] = type(e).__name__ + (
            " " + str(e.response.status_code) if getattr(e, "response", None) is not None else ""
        )
    fixture["accepted"] = equivalent(ref["return_m"], fixture["return_m"])
    save(n.WORK / "fixture", fixture)
    print(fixture)


def king(side):
    # Two independently metered, overlapping windows across x=600000. No budget carries over.
    geo = footprints()
    keys = {k for j in list(groups().values())[1] for k in j["lots"].split("+")}
    job = n.row(side, sh.union_all([geo[k] for k in keys]))
    _, p, inv = a.route.project(job)
    x, y, X, Y = p.bounds
    rect = sh.box(x, y, 600030, Y) if side == "west" else sh.box(599970, y, X, Y)
    start("king-" + side)
    job = n.row(side, transform(inv, rect))
    if side == "east":
        urls = pinned("windows")["windows"]["0221099002"]["products"]
    else:
        catalog = edge.query(edge.PRIMARY, transform(inv, rect.buffer(500).envelope).bounds, Meter())
        urls = catalog["products"]
    save(n.WORK / (side + ".json"), sorted(urls))
    n.download((side, job))


def join_king():
    start("wide1")
    sides = ("west", "east") if (WORK / "king-east/east.npy").exists() else ("west", "middle", "outer")
    for side in sides:
        for ext in ["info", "npy"]:
            name = side + "." + ext
            dest = n.WORK / name
            if not dest.exists():
                os.link(WORK / ("king-" + side) / name, dest)


def same_project(index):
    geo = footprints()
    old = pinned("windows")["windows"][{3: "12-21-000-0002", 4: "7070007"}[index]]
    rejected = next(w["url"] for w in old["windows"] if not w["cog"])
    project = rejected.split("/Projects/")[1].split("/")[0]
    jobs = list(groups().values())[index]
    p = sh.union_all([geo[k] for k in {i for j in jobs for i in j["lots"].split("+")}])
    _, q, inv = a.route.project(n.row("union", p))
    start("wide" + str(index))
    catalog = edge.query(edge.PRIMARY, transform(inv, q.buffer(500).envelope).bounds, Meter())
    candidates = [u for u in catalog["products"] if "/" + project + "/" in u and u != rejected]
    save(
        n.WORK / "search",
        dict(catalog=catalog, project=project, non_cog=rejected, candidates=candidates),
    )
    if candidates:
        save(n.WORK / "union.json", candidates)
        n.download(("union", n.row("union", p)))


CARD = ROOT / "docs/snowrecon_us/fs-edge/mt/lidar-complete.json"


def publish_leads():
    OUT.mkdir(exist_ok=True, parents=True)
    rows = {uid: read(WORK / "top" / (uid + ".result")) for uid in TOP}
    cards = {}
    for uid, x in rows.items():
        x["lots"] = [lot.split(":")[-1] for lot in x["lots"]]
        x["catalog_url"] = edge.TNM
        x["steep_run_m"] = x.get("steep_max_run_m")
        x["rule3"] = "both clear" if x["both_clear"] else "unknown"
        x["resort_or_club"] = "pending (owned elsewhere)"
        if x["status"] == "pending":
            x.update(cat=None, descent=None, vertical_m=None, return_m=None, days=None)
            cards[uid] = dict(
                line="USGS 1 m recheck · neither project nor seamless coverage indexed. Cat and descent remain unverified on lidar."
            )
            continue
        assert x["both_clear"] and x["cat"]["steep_hits"] == x["descent"]["steep_hits"] == 0
        cards[uid] = dict(
            line=f"USGS 1 m recheck · alternate cat {x['cat']['length_m']} m · descent {x['descent']['length_m']} m · return {x['return_m']} m vertical · zero cells above 35° on each route. Published tier unchanged.",
            cat=x["cat"]["polyline"],
            descent=x["descent"]["polyline"],
        )
    save(CARD, cards)
    save(OUT / "rule6.json", rows)


def ledger():
    runs = {}
    for file in sorted(WORK.glob("*/log")):
        charges = [list(map(int, row.split())) for row in file.read_text().splitlines()]
        used = int(file.with_name("bytes").read_text())
        assert sum(v[0] for v in charges) == used <= 2**31
        runs[file.parent.name] = dict(bytes=used, reservations=charges, low=min(v[1] for v in charges))
    return runs


def no_floor():
    return {
        k: dict(status="no_R0_floor", reason="R2 rung diagnostic only; Edmund decision")
        for k in pinned("pending")["R2-NV-8090013"]["layout_keys"]
    }


def publish():
    publish_leads()
    counts = Counter()
    control_result = read(WORK / "control/fixture")
    evidence = {}
    layouts = read(n.OUT / "layouts.json")
    travel = read(n.OUT / "travel.json")
    for index, (parent, jobs) in enumerate(groups().items()):
        work = WORK / ("wide" + str(index))
        sources = {p.stem: read(p) for p in work.glob("*.info")}
        land = WORK / ("land" + str(index)) / "private"
        boundaries = {}
        if land.exists():
            boundaries = {k: v["overlap"] for k, v in read(land)["lots"].items()}
        group = dict(
            windows=sources,
            public_overlaps=boundaries,
            alternatives=[],
            land_sources=read(land)["sources"] if land.exists() else [],
        )
        if (work / "search").exists():
            group["search"] = read(work / "search")
        if "search" in group:
            checked = {
                w["url"]
                for source in sources.values()
                for w in source.get("windows", [])
                if not w["cog"]
            }
            assert checked.issuperset(group["search"]["candidates"]), "Review changed COG availability"
        for i, x in enumerate(jobs):
            path = work / (str(i) + ".result")
            if path.exists():
                r = read(path)
                if r.get("boundary_review"):
                    r["terrain_class"] = r["assessment"]
                    r["assessment"] = "boundary review"
                if r["status"] == "measured" and r.get("descent") is None:
                    r.update(return_m=None, route_reason="no qualifying 15–25 degree descent")
            elif "non-COG" in x["previous"] and not control_result["accepted"] and "search" in group:
                r = pending(
                    "non_cog_no_equivalent", "prd-tnm.s3.amazonaws.com / elevation.nationalmap.gov"
                )
            else:
                raise ValueError("missing evidence " + x["lots"])
            counts[r["status"]] += 1
            group["alternatives"].append(
                dict(x, basis=layouts[x["lots"]]["basis"], travel_km=travel[x["lots"]], result=r)
            )
        evidence[parent] = group
    assert sum(counts.values()) == 591
    assert len(no_floor()) == 16
    save(
        OUT / "alternatives.json",
        dict(
            source=PIN,
            before_pending=591,
            after=counts,
            parents=evidence,
            no_R0_floor={"R2-NV-8090013": no_floor()},
            resort="pending (owned elsewhere)",
            equivalence=control_result,
        ),
    )
    attempts = {str(p.relative_to(WORK)): read(p) for p in WORK.glob("king-*/*.first")}
    for p in [WORK / "king-east/east.info", WORK / "catalog/index"]:
        if p.exists():
            attempts[str(p.relative_to(WORK))] = read(p)
    save(OUT / "meter.json", dict(runs=ledger(), end_free=guard(), attempts=attempts))
    print(counts)


def remaining_tiles(index):
    geo = footprints()
    jobs = list(groups().values())[index]
    p = sh.union_all([geo[k] for k in {i for j in jobs for i in j["lots"].split("+")}])
    start("wide" + str(index))
    search = read(n.WORK / "search")
    seen = {x["url"] for f in n.WORK.glob("*.info") for x in read(f).get("windows", [])}
    for i, url in enumerate(search["candidates"]):
        if url not in seen:
            k = "other" + str(i)
            save(n.WORK / (k + ".json"), [url])
            n.download((k, n.row(k, p)))


def king_catalog():
    from xml.etree import ElementTree as ET
    import requests

    start("catalog")
    url = "https://prd-tnm.s3.amazonaws.com/"
    prefix = "StagedProducts/Elevation/1m/Projects/WA_KingCounty_2021_B21/TIFF/USGS_1M_10_x59y525_"
    reserve(65536)
    with requests.get(url, params={"list-type": 2, "prefix": prefix}, stream=True, timeout=30) as resp:
        resp.raise_for_status()
        keys = ET.fromstring(resp.raw.read(65536)).findall(".//{*}Key")
    products = [url + k.text for k in keys if k.text.endswith(".tif")]
    print(products)
    save(n.WORK / "index", dict(url=url, prefix=prefix, products=products))


def east_part(side):
    geo = footprints()
    jobs = list(groups().values())[1]
    job = n.row(side, sh.union_all([geo[k] for k in {i for j in jobs for i in j["lots"].split("+")}]))
    _, p, inv = a.route.project(job)
    x, y, X, Y = p.bounds
    # West already includes the seam. Keep the east tile's required mask inside its six metre collar.
    rect = sh.box(600015, y, 603150, Y) if side == "middle" else sh.box(603120, y, X, Y)
    start("king-" + side)
    save(n.WORK / (side + ".json"), pinned("windows")["windows"]["0221099002"]["products"])
    n.download((side, n.row(side, transform(inv, rect))))


def rebuild():
    top()
    leads()
    shapes()
    for i in (6, 5, 2, 0):
        wide(i)
        clip(i)
        measure(i)
    for i in (3, 4):
        same_project(i)
        remaining_tiles(i)
    control()
    if read(WORK / "control/fixture")["accepted"]:
        raise RuntimeError("ImageServer result changed. Review before using the new source.")
    king_catalog()
    king("west")
    for side in ("middle", "outer"):
        east_part(side)
    clip(1)
    join_king()
    measure(1)
    publish()


if __name__ == "__main__":
    rebuild()
