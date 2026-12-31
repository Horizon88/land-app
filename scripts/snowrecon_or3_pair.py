"""Read Deschutes DIAL transiently. Never cache responses, identifiers derived from names or redirects."""

import os, re, shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from bs4 import BeautifulSoup
import requests
import snowrecon_or3_lidar as o
from snowrecon_or3_lidar import e, n, read, save, sh, transform, ROOT, PUBLIC
import snowrecon_or3_wa_native as prev

W = Path(os.getenv("PAIR_WORK", "/tmp/or44"))
OUT = ROOT / "data/snowrecon_us_or3_pair"
P, Q = o.LOTS[2:4]
PAIR = P + "+" + Q
DIAL = "https://dial.deschutes.org/results/taxlot?value="
SOURCE = read(prev.OUT / "results.json")


def init():
    W.mkdir(exist_ok=True, parents=True)
    e.WORK = W
    e.guard()


def dial(pid):
    try:
        url = DIAL + pid
        for _ in range(5):
            e.guard()
            with requests.get(url, stream=True, allow_redirects=False, timeout=35) as r:
                data = bytearray()
                for part in r.iter_content(65536):
                    e.charge(len(part))
                    data.extend(part)
                    if len(data) > 4000000:
                        return None
                if r.is_redirect:
                    url = requests.compat.urljoin(url, r.headers["Location"])
                    if not url.startswith("https://dial.deschutes.org/"):
                        return None
                    continue
                if r.status_code != 200:
                    return None
                doc = BeautifulSoup(bytes(data), "html.parser")
                if doc.select_one("#uxResults"):
                    matches = [tr.select("td") for tr in doc.select("#uxResults tbody tr")]
                    vals = {
                        r[3].get_text(strip=True)
                        for r in matches
                        if len(r) > 7
                        and r[1].get_text(strip=True) == pid
                        and r[7].get_text(strip=True) in ("Real", "R")
                    }
                    if len(vals) != 1:
                        return None
                    raw = vals.pop()
                else:
                    if pid not in doc.get_text():
                        return None
                    h = next(
                        p
                        for p in doc.select("p.uxReportSectionHeader")
                        if p.get_text(strip=True) == "Ownership"
                    )
                    p = h.find_next_sibling()
                    for child in p.select("span,a,strong,img"):
                        child.decompose()
                    raw = next(p.stripped_strings)
                return " ".join(raw.upper().split()) or None
    except (requests.RequestException, StopIteration, AttributeError, ValueError):
        return None


def category(raw):
    if not raw:
        return "unverified"
    if re.search(
        r"\b(USA|UNITED STATES|USDA|US FOREST|FOREST SERVICE|STATE OF OREGON|DESCHUTES COUNTY)\b", raw
    ):
        return "public"
    if re.search(r"\b(LLC|LP|INC|CORP|CO|COMPANY|LTD|LLP|CORPORATION)\b", raw):
        return "entity"
    if re.search(r"\b(TRUST|TRUSTEE)\b", raw):
        return "trust"
    return "other"


def compare(ids):
    with ThreadPoolExecutor(3) as pool:
        values = dict(zip(ids, pool.map(dial, ids)))
    return {
        key: dict(
            owner_class=category(value),
            same_owner=(value == values[P] if value and values[P] else "unverified"),
        )
        for key, value in values.items()
    }


def roster():
    return sorted(set(SOURCE["adjacent"][P] + SOURCE["adjacent"][Q]))


def ownership():
    init()
    res = compare(roster())
    save(W / "comparison", res)


def load_geo(k):
    d = e.load(k)
    assert not d.get("exceededTransferLimit") and not d.get("properties", {}).get(
        "exceededTransferLimit"
    )
    return [(a["properties"], sh.make_valid(sh.geometry.shape(a["geometry"]))) for a in d["features"]]


def geo():
    init()
    q = dict(f="geojson", outSR=4326, outFields="TAXLOT", returnGeometry="true")
    e.get("lots", o.TAX + "/query", dict(q, where="TAXLOT IN ('" + "','".join(roster()) + "')"))
    lots = {a["TAXLOT"]: g for a, g in load_geo("lots")}
    assert sorted(lots) == roster()
    box = ",".join(map(str, sh.union_all([lots[P], lots[Q]]).buffer(0.001).bounds))
    opts = dict(
        geometry=box,
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
    )
    e.get("ring", o.TAX + "/query", dict(q, **opts, where="1=1"), limit=30000000)
    e.get(
        "pad",
        n.ob.mt.west.PAD + "/query",
        dict(
            q,
            **opts,
            outFields="Mang_Name,Des_Tp,Unit_Nm",
            where="Own_Type <> 'PVT' OR Own_Type IS NULL",
        ),
        limit=30000000,
    )
    print(
        len(load_geo("ring")),
        set(
            (a["Mang_Name"], a["Des_Tp"], a["Unit_Nm"])
            for a, g in load_geo("pad")
            if a["Mang_Name"] == "USFS"
        ),
    )


def block():
    init()
    comparison = e.load("comparison")
    ring = {a["TAXLOT"]: p for a, p in load_geo("ring")}
    graph = n.ob.edges(ring)
    for k in [P, Q]:
        assert graph[k] == set(SOURCE["adjacent"][k])
    all_lots = {a["TAXLOT"]: p for a, p in load_geo("lots")}
    if comparison[Q]["same_owner"] is not True:
        raise RuntimeError("DIAL pair changed or unavailable; review grouping before replay")
    g = {k: v for k, v in all_lots.items() if comparison[k]["same_owner"] is True}
    box = ",".join(map(str, sh.union_all(list(g.values())).buffer(0.01).bounds))
    e.get(
        "fullpad",
        n.ob.mt.west.PAD + "/query",
        dict(
            f="geojson",
            geometry=box,
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            outSR=4326,
            spatialRel="esriSpatialRelIntersects",
            outFields="Mang_Name,Des_Tp,Unit_Nm",
            returnGeometry="true",
            where="Own_Type <> 'PVT' OR Own_Type IS NULL",
        ),
        limit=30000000,
    )
    pad = load_geo("fullpad")
    forest = sh.union_all(
        [
            p
            for a, p in pad
            if a["Mang_Name"] == "USFS"
            and a["Des_Tp"] == "NF"
            and a["Unit_Nm"] == "Deschutes National Forest"
        ]
    )
    assert not forest.is_empty
    mask = sh.union_all([p for a, p in pad])
    fwd = n.w.projector(g[P].centroid.x)[0]
    private = {}
    for k, p in g.items():
        lot = transform(fwd, p.segmentize(0.0001))
        cut = lot.intersection(
            transform(fwd, mask.intersection(p.envelope.buffer(0.0001)).segmentize(0.0001))
        )
        overlap = n.ob.overlap(lot, cut)
        if overlap:
            overlap["bounds_utm10"] = overlap.pop("bounds_utm12")
        private[k] = dict(geometry=sh.geometry.mapping(p.difference(mask)), overlap=overlap)
    save(W / "private", private)
    print({k: (v["overlap"] or {}).get("max_depth_m") for k, v in private.items()})


def terrain():
    import math

    init()
    assert e.accepted(read(prev.OUT / "sources.json")["controls"])
    prev.W = W
    data = e.load("private")
    g = sh.union_all([sh.geometry.shape(v["geometry"]) for v in data.values()])
    a, b, c, d = read(o.OUT / "results.json")["oregon"]["grid"]["bounds"]
    end = math.ceil(n.audit.route.project(n.row(P, g))[1].buffer(150).bounds[2] / 3) * 3
    save(W / "grid", [a, b, end, d])
    job = []
    for start, stop, geom in [
        (a, c, sh.union_all([sh.geometry.shape(data[k]["geometry"]) for k in o.LOTS])),
        (c, end, g),
    ]:
        poly = n.audit.route.project(n.row(P, geom))[1].buffer(150)
        for x in range(start, stop, 1800):
            for y in range(b, d, 1800):
                box = (x, y, min(x + 1800, stop), min(y + 1800, d))
                if sh.box(*box).intersects(poly):
                    job.append(box)

    def fetch(box):
        x, y, X, Y = box
        name = f"dog{x}_{y}"
        dst = W / (name + ".npy")
        if dst.exists():
            return
        for attempt in range(3):
            key = name + "_" + str(attempt)
            try:
                z, t = prev.export(key, dict(epsg=32610, bounds=[x - 9, y - 9, X + 9, Y + 9]))
            except o.rio.errors.RasterioIOError:
                continue
            o.np.save(dst, z[3:-3, 3:-3])
            (W / key).unlink()
            return
        raise RuntimeError(name)

    print(len(job), "windows", flush=True)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(fetch, job))


def mosaic():
    import numpy as np

    a, b, c, d = e.load("grid")
    z = np.full(((d - b) // 3, (c - a) // 3), np.nan, dtype="float32")
    for path in W.glob("dog*.npy"):
        x, y = map(int, path.stem[3:].split("_"))
        part = np.load(path)
        j = (x - a) // 3
        i = (d - y) // 3
        z[i - part.shape[0] : i, j : j + part.shape[1]] = part
    return z


def window(p, z):
    import math

    a, b, c, d = e.load("grid")
    l, s, r, u = p.buffer(12).bounds
    x, y, X, Y = math.floor(l / 3) * 3, math.floor(s / 3) * 3, math.ceil(r / 3) * 3, math.ceil(u / 3) * 3
    assert a <= x < X <= c and b <= y < Y <= d
    return z[(d - Y) // 3 : (d - y) // 3, (x - a) // 3 : (X - a) // 3].astype(
        float
    ), o.rio.transform.from_origin(x, Y, 3, 3)


def audit():
    import numpy as np

    init()
    g = {a["TAXLOT"]: p for a, p in load_geo("lots")}
    graph = n.ob.edges(g)
    private = e.load("private")
    comparison = e.load("comparison")
    fwd = n.w.projector(g[P].centroid.x)[0]
    pad = load_geo("fullpad")
    forest = sh.union_all(
        [
            p
            for a, p in pad
            if a["Mang_Name"] == "USFS"
            and a["Des_Tp"] == "NF"
            and a["Unit_Nm"] == "Deschutes National Forest"
        ]
    )
    region = sh.union_all([g[k] for k in private])
    nf = transform(fwd, forest.intersection(region.envelope.buffer(0.05)).segmentize(0.0001))
    road = n.roads(region, region.centroid.x)
    assert road is not None
    z = mosaic()
    result = {}
    for k, shape in g.items():
        raw = transform(fwd, shape)
        contact = {i: transform(fwd, shape.intersection(g[i])).length for i in [P, Q] if i in graph[k]}
        row = dict(comparison[k], area_m2=raw.area, shared_m=contact, adjacent=sorted(graph[k]))
        result[k] = row
        if k not in private:
            row["reason"] = "Public record outside the matched block"
            continue
        p = transform(fwd, sh.geometry.shape(private[k]["geometry"]))
        dist = p.distance(nf)
        grid, t = window(p, z)
        mask = n.audit.geometry_mask([p], grid.shape, t, invert=True)
        coverage = int((mask & ~np.isfinite(grid)).sum())
        row.update(
            nf_gap_m=dist, road_m=p.distance(road), strip=private[k]["overlap"], missing_cells=coverage
        )
        if coverage:
            row["reason"] = "Incomplete terrain"
            continue

        def high(area):
            i, j = np.unravel_index(np.where(area, grid, -np.inf).argmax(), grid.shape)
            x, y = t * (j + 0.5, i + 0.5)
            return dict(elevation_m=float(grid[i, j]), utm10=[x, y])

        row["high"] = high(mask)
        if dist <= 5:
            zone = nf.intersection(p.envelope.buffer(10)).buffer(5)
            edge = mask & n.audit.geometry_mask([zone], grid.shape, t, invert=True)
            row["edge_cells"] = int(edge.sum())
            if edge.any():
                row["corner"] = high(edge)
                row["corner"]["gap_m"] = sh.Point(*row["corner"]["utm10"]).distance(nf)
                assert row["corner"]["gap_m"] <= 5.000001
                row["reason"] = "Measured forest edge"
            else:
                row["reason"] = "No private grid centre within 5 m"
        else:
            row["reason"] = "Outside 5 m forest edge"
    save(W / "audit", result)
    return result


def washington():
    init()
    dnr = e.get("dnr", "https://lidarportal.dnr.wa.gov/query")
    pdal = shutil.which(os.environ.get("PDAL") or "pdal")
    if pdal:
        raise RuntimeError("PDAL is now available. Run the matching LPC controls before publication.")
    gaps = {}
    for k, v in SOURCE["washington"].items():
        gaps[k] = dict(
            status="pending_lidar",
            reason="PDAL unavailable. No ground-only DTM or same-project control. Native coverage incomplete.",
            native_required=v["required_cells"],
            native_missing=v["missing"],
            dnr_http=dnr.get("http"),
            outside_block=v["outside_block"],
            outside_layout=v["outside_layout"],
            basis=v["basis"],
        )
    save(W / "wa", gaps)


def usable_lpc(ground_classes, covered, needed, reference, observed, same_project):
    if (
        set(ground_classes) != {2}
        or not same_project
        or not (0 < needed and 0 <= covered <= needed and covered * 100 >= needed * 99)
    ):
        return False
    return bool(reference and observed and e.compare(reference, observed)["accepted"])


def measure(keys):
    import numpy as np

    init()
    assert e.accepted(read(prev.OUT / "sources.json")["controls"])
    data = e.load("private")
    g = {k: sh.geometry.shape(v["geometry"]) for k, v in data.items()}
    region = sh.union_all(list(g.values()))
    road = n.roads(region, region.centroid.x)
    assert road is not None
    z = mosaic()
    for key in keys:
        if (W / (key + ".layout")).exists():
            continue
        e.guard()
        parts = key.split("+")
        shape = sh.union_all([g[k] for k in parts])
        p = n.audit.route.project(n.row(key, shape))[1]
        grid, t = window(p, z)
        mask = n.audit.geometry_mask([p.buffer(5)], grid.shape, t, invert=True)
        missing = int((mask & ~np.isfinite(grid)).sum())
        job = dict(
            n.row(key, shape), floor_m=SOURCE["layouts"][PAIR]["floor_m"], road_m=p.distance(road)
        )
        print(key, missing, "missing", flush=True)
        result = o.f.evaluate(job, (grid, t))
        if missing:
            result.update(host="gis.dogami.oregon.gov", missing=missing, required_cells=int(mask.sum()))
        result.update(road_m=job["road_m"], floor_m=job["floor_m"])
        print(key, result.get("assessment"), result.get("return_m"), flush=True)
        save(W / (key + ".layout"), result)


def joined(lots):
    return "+".join(sorted(lots))


def combinations(rows):
    from itertools import combinations

    private = sorted(
        k
        for k, v in rows.items()
        if v["same_owner"] is True and (v.get("strip") or {}).get("status") != "boundary_review"
    )
    for size in range(1, 6):
        for group in combinations(private, size):
            seen = {group[0]}
            for _ in group:
                seen |= set(group) & set().union(*(rows[k]["adjacent"] for k in seen))
            if len(seen) == size:
                yield group


def corner(row):
    return row.get("corner", {}).get("elevation_m", float("-inf"))


def enumerate_layouts(rows):
    highest = max(map(corner, rows.values()))
    assert highest > 0
    result = {}
    for group in combinations(rows):
        key = joined(group)
        gap = min(rows[k]["road_m"] for k in group)
        edge = max(corner(rows[k]) for k in group)
        if key in SOURCE["layouts"]:
            reason = "Existing DOGAMI comparison"
        elif edge < highest:
            reason = "Does not reach highest forest corner"
        elif gap > SOURCE["layouts"][PAIR]["gates"]["road"]["threshold"]:
            reason = "Road gap exceeds gate"
        elif len(group) > 3:
            reason = "Reserve only if no one-to-three-lot layout clears the gates"
        else:
            reason = "Measure"
        result[key] = dict(road_m=gap, edge_high_m=edge if edge > 0 else None, reason=reason)
    return result


def rank(layouts, scope):
    # Credit a higher edge first. Preserve the smaller passing layout when the extra land adds nothing.
    eligible = [
        k
        for k, v in layouts.items()
        if v.get("assessment") == "pass" and v["both_clear"] and scope[k]["edge_high_m"] is not None
    ]
    return min(
        eligible,
        key=lambda k: (
            -scope[k]["edge_high_m"],
            k.count("+"),
            -layouts[k]["return_m"],
            layouts[k]["road_m"],
            k,
        ),
        default=None,
    )


def close():
    rows = audit()
    assert all(v.get("missing_cells", 0) == 0 for v in rows.values())
    scope = enumerate_layouts(rows)
    keys = [k for k, r in scope.items() if r["reason"] == "Measure"]
    measure(keys)
    results = {**SOURCE["layouts"], **{k: e.load(k + ".layout") for k in keys}}
    highest = max(map(corner, rows.values()))
    best = rank(results, scope)
    if not best or scope[best]["edge_high_m"] < highest or best.count("+") >= 3:
        reserves = [k for k, v in scope.items() if v["reason"].startswith("Reserve")]
        measure(reserves)
        results.update({k: e.load(k + ".layout") for k in reserves})
        best = rank(results, scope)
    for k, r in results.items():
        scope[k]["reason"] = "DOGAMI measurement"
        scope[k]["terrain"] = r
    save(W / "layouts", dict(best=best, highest_m=highest, layouts=scope))


def ring_exclusions():
    init()
    ring = {a["TAXLOT"]: p for a, p in load_geo("ring")}
    roots = ring[P].union(ring[Q])
    fwd = n.w.projector(roots.centroid.x)[0]
    result = {}
    for k, p in ring.items():
        if k in roster():
            continue
        gap = transform(fwd, p).distance(transform(fwd, roots))
        result[k] = dict(
            gap_m=gap,
            shared_m=transform(fwd, p.intersection(roots)).length,
            reason="Point contact only" if p.touches(roots) else "Not adjoining",
        )
    points = sorted(k for k, v in result.items() if not v["gap_m"])
    matched = compare([P] + points)
    for k in points:
        result[k].update(matched[k])
    save(W / "excluded", result)


def update_cards(result):
    path = PUBLIC / "lidar-ept.json"
    notes = read(path)
    base = read(o.OUT / "results.json")["oregon"]["cards"]
    pair = result["layouts"][PAIR]["terrain"]
    highest = result["highest_m"]
    assert result["best"] == PAIR and highest == corner(result["lots"][Q])
    for uid, key in base.items():
        lines = [
            v
            for v in notes[uid]
            if not v.startswith(
                (
                    "With adjoining",
                    "No lead decision",
                    "DIAL ·",
                    "Pair ·",
                    "Forest edge ·",
                    "Terrain only ·",
                )
            )
        ]
        lines.append(
            f"DIAL · Same recorded entity on 1710000000101 and 1710000000103. Nine adjoining lots also match. Checked {result['checked']}."
        )
        if key in [Q, P, PAIR]:
            lines.append(
                f"Pair · {pair['vertical_m']} m above floor, {pair['return_m']} m return, {pair['days']} days, mapped road gap {pair['road_m']} m. Longest run over 35° is {pair['steep_max_run_m']} m."
            )
            lines.append(
                f"Forest edge · The highest cell is at {highest} m elevation on {Q}, {result['lots'][Q]['corner']['gap_m']} m from Deschutes National Forest. The fewest lots that reach it and clear the terrain gates are {result['best'].replace('+',' + ')}."
            )
        lines.append(
            "Terrain only · No new lead. Title, easements, winter access, sale and resort checks are separate."
        )
        notes[uid] = lines
    for k, v in result["washington"].items():
        uid = prev.PNW if k == prev.WA[2] else k
        msg = f"Point cloud pending · PDAL unavailable. State lidar portal returned HTTP {v['dnr_http']}. No 10 m substitution."
        if msg not in notes[uid]:
            notes[uid].append(msg)
    save(path, notes)


def publish():
    import hashlib

    init()
    rows = e.load("audit")
    checked = datetime.now(timezone.utc).date().isoformat()
    primary = sorted(k for k, v in rows.items() if v["same_owner"] is True)
    block_id = hashlib.sha256(joined(primary).encode()).hexdigest()[:16]
    for k in primary:
        rows[k]["block_id"] = block_id
    data = dict(
        **e.load("layouts"),
        lots=rows,
        other_contacts=e.load("excluded"),
        washington=e.load("wa"),
        same_owner=rows[Q]["same_owner"],
        block_id=block_id,
        owner_class=rows[P]["owner_class"],
        checked=checked,
    )
    assert data["same_owner"] is True and data["owner_class"] == "entity" and len(primary) == 11
    receipts = {p.stem: e.proof(p.stem) for p in sorted(W.glob("*.meta"))}
    original = read(prev.OUT / "sources.json")["requests"]
    for k, v in original.items():
        if k.startswith("dog"):
            assert receipts[k]["sha256"] == v["sha256"]
    charges, free = zip(*(map(int, r.split()) for r in (W / "charges").read_text().splitlines()))
    assert sum(charges) == int((W / "meter").read_text()) <= 2**31
    OUT.mkdir(exist_ok=True)
    save(OUT / "results.json", data)
    save(
        OUT / "sources.json",
        dict(
            dial=DIAL + "{taxlot}",
            checked=checked,
            requests=receipts,
            bytes=sum(charges),
            free_bytes=dict(start=free[0], minimum_during_requests=min(free), after=e.guard()),
            grid=e.load("grid"),
            controls=read(prev.OUT / "sources.json")["controls"],
        ),
    )
    update_cards(data)


if __name__ == "__main__":
    geo()
    ownership()
    ring_exclusions()
    block()
    washington()
    terrain()
    close()
    publish()
