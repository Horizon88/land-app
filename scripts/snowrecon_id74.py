"""Northern Idaho SEARCH-GATE-2. No promotion from provisional terrain."""

import os
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import numpy as np
import rasterio as rio
import shapely as sh
import snowrecon_cal74 as cal
import snowrecon_search_gate2 as gate
import snowrecon_us70 as m
from rasterio.warp import Resampling, reproject
from scipy.spatial import cKDTree
from snowrecon_us70 import W, n, read, save, transform

OUT = m.a.D / "id74"
DATA = n.ROOT / "data"
PIN = "4b4a85e5bd7bef01148417313d1a97dce9e0ba1e"
PRIOR = "9b082f4482a8a85833738295768d18afb62c2f78"


def controls():
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/test_search_gate2.py"], check=True
    )
    cal.init()
    r = read(cal.DOC / "calibration.json")
    save(cal.W / "ratios", r["corridor"]["ratios"])
    grid = read(cal.prev.OUT / "MT.json")
    area, halo = gate.search_hint(grid, m.edge.xy)
    assert area.covers(
        transform(m.edge.xy, sh.geometry.shape(read(cal.sg.OUT)["card"]["geometry"]))
    )
    save(cal.W / "hint", {"area_km2": area.area / 1e6, "halo_km2": halo.area / 1e6})
    (cal.W / "coarse").mkdir(exist_ok=True)
    (cal.W / "coarse/bytes").write_text("0")
    (cal.W / "coarse/disk").touch()
    cal.surface()
    cal.replay()
    report()


def report():
    cal.init()
    OUT.mkdir(exist_ok=True)
    with patch.object(cal, "DOC", OUT):
        cal.report()
    r = read(OUT / "calibration.json")
    assert r["ranking"][-1]["land"] == gate.EXCLUDED
    assert r["lidar"]["inputs"]["return_15_25_m"] == 482.558837890625
    assert r["lidar"]["inputs"]["vert_above_floor_m"] == 804.4054647218741
    m.init()
    if not int((W / "bytes").read_text()):
        (W / "bytes").write_text(str(r["meter"]))


def sources():
    out = {}
    for lane in [
        "inland",
        "floor57",
        "rank59",
        "rank61",
        "rank63",
        "rank64",
        "rank66",
        "rank68",
    ]:
        p = DATA / ("snowrecon_us_" + lane) / "sites.json"
        for k, v in read(p).items():
            if "-ID-" not in k:
                continue
            f = v.get("fit") or v.get("centroid")
            if f and gate.floor_status(f) == "floor_near_miss":
                out.setdefault(
                    k,
                    {
                        "source": [],
                        "travel": v.get("getting_there_km"),
                        "rank": v.get("rank"),
                        "prior": f,
                    },
                )["source"].append(str(p.relative_to(n.ROOT)))
    for folder in ["weber-blocks", "west67"]:
        for p in sorted((m.a.D / folder).glob("NW-ID-*.json")):
            v = read(p)
            if gate.floor_status(v["fit"]) == "floor_near_miss":
                out[v["id"]] = {
                    "source": [str(p.relative_to(n.ROOT))],
                    "travel": v["travel_km"],
                    "rank": v["rank"],
                    "prior": {i: v["fit"][i] for i in ["n", "r2", "floor_m"]},
                }
    return out


def parent_rows():
    rows = sources()
    for deck in ["panhandle", "mtidwy-assemblies"]:
        for r in read(m.a.D / deck / "index.json")["rows"]:
            k = r["snowrecon_id"]
            if k not in rows:
                continue
            v = rows[k]
            p = sh.make_valid(sh.geometry.shape(r["geometry"]))
            f = gate.site_fit(p)
            v.update(
                fit=f,
                county=r["area"].split(",")[0],
                lots=r["parcel"].replace(" ", "").split("+"),
                historical_return_m=r["return_15_25_m"],
            )
            if deck == "mtidwy-assemblies":
                diag = read(DATA / "snowrecon_us_rank21_30/21.diagnostic.json")[
                    "result"
                ]
                v.update(
                    county="Kootenai",
                    rank=21,
                    comparison={
                        "return_m": diag["return_m"],
                        "shortfall_m": 150 - diag["return_m"],
                        "scope": "published seed floor only, multiple records",
                    },
                )
            save(W / (k + ".parent"), sh.geometry.mapping(p))
    for k, v in rows.items():
        assert "fit" in v, k
    save(W / "parents", rows)


def neighborhood(job):
    k, site = job
    path = W / (k + ".neighbors")
    if path.exists():
        return
    c = site["county"]
    ll = sh.geometry.shape(read(W / (k + ".parent")))
    roots = site["lots"]
    url = m.source(c)[0]
    try:
        ids = m.post(
            url,
            geometry=",".join(map(str, ll.buffer(0.00025).bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
            returnIdsOnly="true",
        )["objectIds"]
        pieces = defaultdict(list)
        for r, t in m.object_rows(c, sorted(ids or [])):
            if r["geometry"]:
                pieces[r["pid"]].append((r, t))
        geo = {
            i: sh.union_all(
                [sh.make_valid(sh.geometry.shape(r["geometry"])) for r, t in vals]
            )
            for i, vals in pieces.items()
        }
        base = sh.union_all([geo[i] for i in roots])
        group = {}
        ledger = {}
        foot = {}
        for i, p in sorted(geo.items()):
            if not base.intersects(p):
                continue
            parts = pieces[i]
            tokens = {t for r, t in parts}
            token = (
                next(iter(tokens))
                if len(tokens) == 1 and i and not any(r["public"] for r, t in parts)
                else None
            )
            ledger[i or "unkeyed"] = {
                "block": group.setdefault(token, len(group) + 1) if token else None,
                "kind": m.u.dd.classify(" ".join(token))
                if token
                else "unknown or public",
            }
            if token:
                foot[i] = transform(m.edge.xy, p)
        graph = {
            i: {
                j
                for j, q in foot.items()
                if i != j and m.prev.contact(p, q)["connected"]
            }
            for i, p in foot.items()
        }
        groups = gate.same_owner(
            graph, {i: ledger[i]["block"] for i in foot}, set(roots) & set(foot)
        )
        save(
            path,
            {
                "service": url,
                "ledger": ledger,
                "groups": groups,
                "geo": {i: p.wkb_hex for i, p in foot.items()},
            },
        )
        print(k, len(ledger), len(groups), flush=True)
    except m.SOURCE_ERRORS as e:
        save(path, {"service": url, "status": "pending_retry", "error": m.reason(e)})
        print(k, m.reason(e), flush=True)


def neighbors():
    with (
        patch.dict(m.adapter.COMPARE, {"Kootenai": "Name"}),
        ThreadPoolExecutor(4) as pool,
    ):
        list(pool.map(neighborhood, read(W / "parents").items()))


def prepare():
    if not (W / "shapes").exists():
        m.footprints()
    g, o, a = m.edge.pad("id")
    global fee, forest
    fee = sh.STRtree(sh.get_parts(g[o != "PVT"]))
    forest = sh.STRtree(sh.get_parts(g[np.isin(a, ["BLM", "USFS"])]))


def layer(p):
    ll = transform(m.edge.ll, p)
    box = p.envelope.buffer(50)
    cuts = {"pad": m.edge.clip(fee, box)}
    edges = {"pad": m.edge.clip(forest, box)}
    for name, url, field in [
        ("idl", m.u.IDL, "MGMT_AGNCY"),
        ("sma", m.u.dd.top.SMA, "ADMIN_AGENCY_CODE"),
    ]:
        cuts[name], edges[name] = m.boundary(url, field, ll)
    return cuts, edges


def check_lot(p, cuts, edges):
    stats = {s: m.u.stats(p, g) for s, g in cuts.items()}
    for v in stats.values():
        v.pop("bounds_5070", None)
    return {
        "cuts": stats,
        "forest_m": {
            s: p.distance(g) if not g.is_empty else None for s, g in edges.items()
        },
    }


def screening():
    parents = read(W / "parents")
    bycounty = defaultdict(dict)
    for k, v in parents.items():
        d = read(W / (k + ".neighbors"))
        for i, b in d.get("geo", {}).items():
            if any(i in j for j in d["groups"]):
                bycounty[v["county"]][i] = sh.from_wkb(bytes.fromhex(b))
    prepare()
    tasks = []
    for c, lots in bycounty.items():
        clusters = defaultdict(dict)
        for k, p in lots.items():
            clusters[(int(p.centroid.x // 15000), int(p.centroid.y // 15000))][k] = p
        for (x, y), pieces in clusters.items():
            path = W / f"{c}-{x}-{y}.cuts"
            if path.exists():
                old = read(path)
                pieces = {j: p for j, p in pieces.items() if j not in old}
                path = W / ("extra-" + path.name)
            if pieces:
                tasks.append((path, pieces))

    def one(pair):
        path, pieces = pair
        if path.exists():
            return
        try:
            cuts, edges = layer(sh.union_all(list(pieces.values())))
            out = {}
            public = sh.union_all(list(cuts.values()))
            for j, p in pieces.items():
                a = check_lot(p, cuts, edges)
                if all(v["depth_m"] <= 5 for v in a["cuts"].values()):
                    q = m.edge.polygon(p.difference(public))
                    if q.area:
                        a["geometry"] = q.wkb_hex
                out[j] = a
            save(path, out)
            print(path.name, len(out), (W / "bytes").read_text(), flush=True)
        except m.SOURCE_ERRORS as e:
            print(path.name, m.reason(e), flush=True)
            save(
                path,
                {i: {"status": "pending_retry", "error": m.reason(e)} for i in pieces},
            )

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, tasks))


def assemble():
    parents = read(W / "parents")
    cuts = {i: v for path in sorted(W.glob("*.cuts")) for i, v in read(path).items()}
    polygons = {
        j: sh.from_wkb(bytes.fromhex(r.pop("geometry")))
        for j, r in cuts.items()
        if r.get("geometry")
    }
    operating = m.operating({i: transform(m.edge.ll, p) for i, p in polygons.items()})
    for i, r in operating.items():
        cuts[i]["operating"] = r
    layouts = {}
    for k, v in parents.items():
        d = read(W / (k + ".neighbors"))
        v.update({i: t for i, t in d.items() if i not in {"geo", "groups"}})
        for ids in d.get("groups", []):
            j = "+".join(ids)
            if j in layouts:
                layouts[j]["parents"].append(k)
                continue
            b = layouts[j] = {
                "parents": [k],
                "block": d["ledger"][ids[0]]["block"],
                "kind": d["ledger"][ids[0]]["kind"],
            }
            if any(cuts[i].get("status") == "pending_retry" for i in ids):
                b["status"] = "pending_retry"
                continue
            if any(i not in polygons for i in ids):
                b["status"] = "boundary review"
                continue
            p = sh.union_all([polygons[i] for i in ids])
            f = gate.site_fit(transform(m.edge.ll, p))
            b.update(
                fit=f,
                edge=all(
                    any(
                        cuts[i]["forest_m"][s] is not None
                        and cuts[i]["forest_m"][s] <= 5
                        for i in ids
                    )
                    for s in ["pad", "sma", "idl"]
                ),
            )
            if any(operating[i]["trigger"] for i in ids):
                b["status"] = gate.EXCLUDED
            elif p.geom_type != "Polygon":
                b["status"] = "disconnected after clipping"
            elif len(ids) > 3:
                b["status"] = "reserve"
            else:
                b["status"] = f["status"]
    save(W / "assembled", {"sites": parents, "cuts": cuts, "layouts": layouts})
    save(W / "geo", {i: p.wkb_hex for i, p in polygons.items()})
    print(Counter(v["status"] for v in layouts.values()))
    print(
        [(j, v["edge"]) for j, v in layouts.items() if v["status"] == "qualified"][:20]
    )


def shortlist():
    data = read(W / "assembled")
    rows = data["layouts"]

    def key(j):
        r = rows[j]
        parents = [data["sites"][k] for k in r["parents"]]
        support = max(
            len(set(j.split("+")) & set(p["lots"])) / len(p["lots"]) for p in parents
        )
        return (
            r["status"] != "qualified",
            not r["edge"],
            -support,
            -max(p["historical_return_m"] for p in parents),
            len(j.split("+")),
            j,
        )

    ordered = sorted(
        [j for j, v in rows.items() if v["status"] in ["qualified", "floor_near_miss"]],
        key=key,
    )
    used = set()
    picks = {}
    for j in ordered:
        v = rows[j]
        if v["status"] != "qualified" and (
            used.intersection(j.split("+")) or used.intersection(v["parents"])
        ):
            continue
        used.update(v["parents"])
        used.update(j.split("+"))
        key = v["parents"][0] + "#" + str(v["block"])
        picks.setdefault(key, []).append(j)
        if sum(map(len, picks.values())) == 15:
            break
    picks = {f"UTID74{i:02}": js for i, js in enumerate(picks.values(), 1)}
    print(picks)
    save(W / "picks", picks)


def catalogs():
    data = read(W / "assembled")
    geo = read(W / "geo")

    def job(pair):
        key, js = pair
        lots = {i: geo[i] for j in js for i in j.split("+")}
        g = sh.union_all([sh.from_wkb(bytes.fromhex(h)) for h in lots.values()])
        save(W / (key + ".geo"), {"lots": lots})
        save(
            W / (key + ".plan"),
            {
                "layouts": {
                    j: {"fit": data["layouts"][j]["fit"], "status": "pending_lidar"}
                    for j in js
                }
            },
        )
        m.catalog(key, transform(m.edge.ll, g))

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(job, read(W / "picks").items()))


def lidar(key):
    m.init()
    m.gridjob(key)
    m.measurements([key])


def schedule():
    grid = read(m.OUT / "nodes.json")
    stations = {
        int(k): {"lat": r["latlon"][0], "lon": r["latlon"][1]}
        for k, r in grid["stations"].items()
    }
    fits = []
    nodes = []
    centres = []
    for x, y, num, r2, f, ls in grid["nodes"]:
        nodes.append((x // 2000, y // 2000, len(fits)))
        fits.append({"n": num, "r2": r2, "floor_m": f, "stations": ls})
        if f is not None and num >= 6 and r2 >= 0.4:
            centres.append([x, y, f])
    area, halo = gate.search_hint(
        {"spacing_m": 2000, "nodes": nodes, "fits": fits, "stations": stations},
        m.edge.xy,
    )
    save(OUT / "hint.geojson", sh.geometry.mapping(transform(m.edge.ll, area)))
    save(W / "centres", centres)
    # Use the full #551 study region as well, including cells with no qualifying grid fit.
    if not (W / "snake").exists():
        m.epa()
    region = transform(m.edge.xy, m.region())
    scope = region.buffer(1000)
    save(W / "region", sh.geometry.mapping(region))
    boxes = []
    x, y, X, Y = scope.bounds
    for a in range(int(x // 10000) * 10000, int(X), 10000):
        for b in range(int(y // 10000) * 10000, int(Y), 10000):
            box = sh.box(a, b, a + 10000, b + 10000)
            if not box.intersects(scope):
                continue
            g = transform(m.edge.ll, sh.segmentize(box.buffer(2000).envelope, 1000))
            tiles = [k for k in m.edge.terrain_files(g)]
            boxes.append({"x": a, "y": b, "hint": halo.intersects(box), "tiles": tiles})
    save(W / "boxes", boxes)
    save(
        W / "area",
        {
            "hint_m2": area.area,
            "halo_m2": halo.area,
            "study_m2": region.area,
            "study_inside_hint_m2": region.intersection(area).area,
        },
    )
    print(
        len(boxes),
        Counter(k for b in boxes for k in b["tiles"] if not tile(k).exists()),
    )


def tile(k):
    p = "USGS_13_" + k + ".tif"
    shared = m.CACHE / "dem" / p
    return shared if shared.exists() else W / p


def window(box):
    # Schedule by top only. No mask, jurisdiction, or floor clips the graph.
    x, y = box["x"], box["y"]
    t = rio.transform.from_origin(x - 2000, y + 12000, 10, 10)
    z = np.full((1400, 1400), np.nan)
    for k in box["tiles"]:
        m.u.disk_sample()
        with rio.open(tile(k)) as src:
            a = np.empty_like(z)
            reproject(
                rio.band(src, 1),
                a,
                dst_transform=t,
                dst_crs=5070,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
            np.copyto(z, a, where=~np.isfinite(z))
    return z, t


@lru_cache(None)
def study():
    p = sh.geometry.shape(read(W / "region"))
    sh.prepare(p)
    return p


def pathfile(box):
    return W / ("{}-{}.npz".format(box["x"], box["y"]))


def scan(box):
    path = pathfile(box)
    if path.exists():
        return
    z, t = window(box)
    ratios = read(OUT / "calibration.json")["corridor"]["calibration"]
    threshold = 150 / ratios["p90"]
    rows = []
    for v in gate.paths(z, t, min_drop=threshold):
        a = v["cells"][0]
        y, x = divmod(a, 1400)
        if 200 <= x < 1200 and 200 <= y < 1200:
            rows.append((v["drop_m"], a, v["cells"][-1]))
    a = np.array(rows).reshape(-1, 3)
    y, x = np.divmod(a[:, 1], 1400)
    keep = sh.contains_xy(study(), t.c + 10 * x + 5, t.f - 10 * y - 5)
    np.savez_compressed(path, rows=a[keep], finite=np.isfinite(z).sum())
    return keep.sum()


def sweep():
    jobs = [
        b
        for b in read(W / "boxes")
        if not pathfile(b).exists() and all(tile(k).exists() for k in b["tiles"])
    ]
    jobs.sort(key=lambda r: (-r["y"], r["x"]))
    print("scanning", len(jobs), flush=True)
    with ProcessPoolExecutor(3) as pool:
        for i, k in enumerate(pool.map(scan, jobs)):
            if i % 10 == 0:
                print(i, k, flush=True)


def supplement():
    import requests

    # Extend the contiguous coverage south from the shared Panhandle tiles.
    for k in ["n47w117", "n47w116", "n46w116"]:
        if tile(k).exists():
            continue
        m.u.disk_sample()
        dest = W / tile(k).name
        url = m.edge.mt.AWS + k + "/" + dest.name
        h = requests.head(url, timeout=30)
        h.raise_for_status()
        size = int(h.headers["Content-Length"])
        if size + int((W / "bytes").read_text()) > 2**31 - 128 * 2**20:
            break
        tmp = dest.with_suffix(".part")
        tmp.touch()

        def part(a, size=size, url=url, h=h, tmp=tmp):
            b = min(size, a + 8 * 2**20)
            n.guard()
            n.locked_reserve(b - a)
            with requests.get(
                url,
                headers={"Range": f"bytes={a}-{b - 1}", "If-Match": h.headers["ETag"]},
                stream=True,
                timeout=90,
            ) as r:
                r.raise_for_status()
                assert (
                    r.status_code == 206
                    and r.headers["Content-Range"] == f"bytes {a}-{b - 1}/{size}"
                )
                with tmp.open("r+b") as f:
                    f.seek(a)
                    for chunk in r.iter_content(65536):
                        f.write(chunk)
                    assert f.tell() == b

        with ThreadPoolExecutor(6) as pool:
            list(pool.map(part, range(0, size, 8 * 2**20)))
        with rio.open(tmp) as src:
            assert src.tags(ns="IMAGE_STRUCTURE")["LAYOUT"] == "COG"
        tmp.rename(dest)
        print(k, size, flush=True)


def affiliation():
    import re

    import snowrecon_us72 as old

    sites = read(W / "assembled")
    keys = read(W / "picks")
    jobs = defaultdict(set)
    for js in keys.values():
        for j in js:
            county = sites["sites"][sites["layouts"][j]["parents"][0]]["county"]
            jobs[county].update(j.split("+"))
    names = old.operating()
    records, stamp = old.extract("ID")
    lookup = old.exempt_index(records, names)
    out = {}
    for c, ids in jobs.items():
        url, pid = m.source(c)[:2]
        owner, value, legal = {
            "Kootenai": (["Name"], "Gross_Val", ["Legal"]),
            "Boundary": (["owner_1"], None, ["prop_description1", "prop_description2"]),
            "Bonner": (["owner1", "owner2"], "lastasmvalue", ["propclsdescr"]),
        }[c]
        expr = " IN (" + ",".join("'" + i + "'" for i in sorted(ids)) + ")"

        def rows(url, field, fields, expr=expr, c=c):
            try:
                return [
                    r["attributes"]
                    for r in m.post(
                        url,
                        where=field + expr,
                        outFields=",".join([field, *fields]),
                        returnGeometry="false",
                    )["features"]
                ]
            except m.SOURCE_ERRORS as e:
                print(c, m.reason(e))
                return []

        county = rows(url, pid, [*owner, *legal] + ([value] if value else []))
        state = rows(
            m.adapter.STATE[0],
            "PARCEL_ID",
            [
                "OWNER1",
                "OWNER2",
                "MAIL_ADD1",
                "MAIL_ADD2",
                "MAIL_CITY",
                "MAIL_STATE",
                "MAIL_ZIP",
                "VAL_IMPVTS",
                "VAL_TOTAL",
                "LGL_DESCR",
            ],
        )
        for i in sorted(ids):
            a = [v for v in county if v[pid] == i]
            b = [v for v in state if v["PARCEL_ID"] == i]
            people = {
                n.ob.normalize(v[f])
                for vs, fields in [(a, owner), (b, ["OWNER1", "OWNER2"])]
                for v in vs
                for f in fields
                if v[f]
            }
            units = [
                old.ut.tuple_key(
                    " ".join(filter(None, [v["MAIL_ADD1"], v["MAIL_ADD2"]])),
                    " ".join(filter(None, [v["MAIL_CITY"], v["MAIL_STATE"]])),
                    v["MAIL_ZIP"],
                )
                for v in b
            ]
            codes = [
                kind
                for kind, idx in lookup.items()
                if any(old.matches(idx, people, t) for t in units or [None])
            ]
            hits = bool(people & names)
            terms = " ".join(
                str(v.get(f) or "")
                for vs, fields in [(a, legal), (b, ["LGL_DESCR"])]
                for v in vs
                for f in fields
            )
            review = bool(
                re.search(
                    r"\b(?:SKI|RESORT|SCHWEITZER|TAMARACK|BRUNDAGE|SILVER MOUNTAIN|LOOKOUT PASS|BOGUS BASIN|SUN VALLEY)\b",
                    terms,
                    re.IGNORECASE,
                )
            )
            vals = [float(v[value]) for v in a if value and v[value] is not None] + [
                float(v["VAL_TOTAL"]) for v in b if v["VAL_TOTAL"] is not None
            ]
            op = sites["cuts"][i]["operating"]
            out[i] = {
                "county_records": len(a),
                "state_records": len(b),
                "mail_tuple_checked": any(units),
                "irs_categories": codes,
                "operating_name_match": hits,
                "legal_review": review,
                "zoning": "unknown",
                "built_on": "improvement value flagged"
                if any(v["VAL_IMPVTS"] for v in b)
                else "unknown",
                "value": max(vals, default=None),
                "high_value": max(vals) >= 1000000 if vals else None,
                "land": gate.land_status(
                    inside=op.get("overlap_m2", 0) > 0,
                    near=op["trigger"] or hits or review,
                    irs_category="ski_or_club" if "ski_or_club" in codes else None,
                ),
            }
    save(W / "affiliation", {"irs_modified": stamp, "lots": out})


def prior_sets():
    import json

    old = json.loads(
        subprocess.check_output(
            ["git", "show", PRIOR + ":docs/snowrecon_us/id73/index.json"]
        )
    )
    rows = {}
    for c, table in read(m.OUT / "triage.json").items():
        for j, v in table.items():
            t = v.get("triage", {})
            if t.get("status") == "no floor":
                rows[j] = {
                    "county": c,
                    "lots": [j],
                    "prior": t["fit"],
                    "source": "us70/triage.json",
                }
    for source, plans in [
        ("us70/index.json", read(m.OUT / "index.json")["idaho"]),
        ("id73/index.json", old["blocks"]),
    ]:
        for d in plans:
            for j, v in d["layouts"].items():
                if "return_m" in v:
                    rows[j] = {
                        "county": d["county"],
                        "lots": j.split("+"),
                        "prior": v["fit"],
                        "source": source,
                        "travel": v["travel_km"],
                        "measured_return_m": v["return_m"],
                        "prior_status": v["status"],
                        "clear": v["clear"],
                        "missing": v["missing"],
                    }
    return rows


def previous():
    rows = prior_sets()

    def job(pair):
        j, r = pair
        c = r["county"]
        field = m.source(c)[1].split(",")[0]
        try:
            ids = m.post(
                m.source(c)[0],
                where=field
                + " IN ("
                + ",".join("'" + k + "'" for k in r["lots"])
                + ")",
                returnIdsOnly="true",
            )["objectIds"]
            groups = defaultdict(list)
            for v, t in m.object_rows(c, sorted(ids or [])):
                if v["pid"] in r["lots"]:
                    groups[v["pid"]].append(
                        sh.make_valid(sh.geometry.shape(v["geometry"]))
                    )
            if set(groups) != set(r["lots"]):
                raise ValueError("missing")
            p = sh.union_all([g for group in groups.values() for g in group])
            save(W / (j + ".parent"), sh.geometry.mapping(p))
            neighborhood(pair)
            d = read(W / (j + ".neighbors"))
            r.update({k: v for k, v in d.items() if k != "geo"})
        except m.SOURCE_ERRORS as ex:
            r.update(status="pending_retry", error=m.reason(ex), service=m.source(c)[0])

    with (
        patch.dict(m.adapter.COMPARE, {"Kootenai": "Name"}),
        ThreadPoolExecutor(3) as pool,
    ):
        list(pool.map(job, rows.items()))
    travel = []
    for j, r in rows.items():
        if not (W / (j + ".parent")).exists():
            continue
        p = read(W / (j + ".parent"))
        r["fit"] = gate.site_fit(sh.geometry.shape(p))
        if not r.get("travel"):
            travel.append([j, None, None, p])
        print(j, r["fit"]["status"], r["fit"]["floor_m"], flush=True)
    if travel:
        a = n.access.build(
            Path.home() / ".cache/snowrecon/story/access", [("audit", travel)]
        )
        for j, *_ in travel:
            rows[j]["travel"] = n.travel(a, j)
    save(W / "previous", rows)


def reduce_paths(box):
    src = pathfile(box)
    dest = src.with_suffix(".max")
    if not src.exists() or dest.exists():
        return
    with np.load(src) as z:
        rows = z["rows"]
        # Paths are emitted in descending drop order. Keep the highest origin
        # for each exact bottom and re-unify shared halo bottoms at ranking.
        _, first = np.unique(rows[:, 2], return_index=True)
        save(
            dest,
            {
                "count": len(rows),
                "finite": int(z["finite"]),
                "maxima": rows[first].tolist(),
            },
        )


def point(box, index):
    y, x = divmod(int(index), 1400)
    return box["x"] - 2000 + 10 * x + 5, box["y"] + 12000 - 10 * y - 5


def leaders():
    boxes = read(W / "boxes")
    leaders = {}
    for box in boxes:
        reduce_paths(box)
        path = pathfile(box).with_suffix(".max")
        missing = [k for k in box["tiles"] if not tile(k).exists()]
        if not path.exists():
            box.update(
                reason="no_10m_window" if missing else "pending", missing=missing
            )
            continue
        data = read(path)
        box.update(count=data["count"], finite=data["finite"])
        for drop, a, b in data["maxima"]:
            key = point(box, b)
            if key not in leaders or drop > leaders[key][0]:
                leaders[key] = (drop, int(a), int(b), box)
    save(W / "coverage", boxes)
    return sorted(leaders.values(), key=lambda v: -v[0])


@lru_cache(2)
def terrain(x, y, tiles):
    return window({"x": x, "y": y, "tiles": tiles})


def upper_checks():
    candidates = leaders()
    print(len(candidates), "bottoms", flush=True)
    ratios = read(OUT / "calibration.json")["corridor"]["calibration"]
    nodes = np.array(read(W / "centres"))
    tree = cKDTree(nodes[:, :2])
    shortlist = []
    checks = []
    for drop, a, b, box in candidates:
        x, y = point(box, a)
        distance, idx = tree.query([x, y])
        dest = W / f"{x}_{y}.upper"
        if dest.exists():
            r = read(dest)
        else:
            z, t = terrain(box["x"], box["y"], tuple(box["tiles"]))
            f = float(nodes[idx, 2])
            upper = gate.upper(z, t, a, f)
            by, bx = divmod(b, 1400)
            r = dict(
                drop_m=drop,
                start=[x, y],
                bottom=point(box, b),
                edge_cells=min(by, bx, 1399 - by, 1399 - bx),
                top_m=float(z.flat[a]),
                bottom_m=float(z.flat[b]),
                node=nodes[idx, :2].tolist(),
                node_m=distance,
                provisional_m=f,
                upper=upper,
                **gate.shortlist(drop, ratios),
            )
            save(dest, r)
        assert r["keep"]
        checks.append(r)
        if r["upper"]["keep"]:
            r["rank"] = len(shortlist) + 1
            shortlist.append([box, a, b, r])
            if len(shortlist) == 40:
                break
    save(W / "shortlist", shortlist)
    save(W / "checks", {"bottoms": len(candidates), "checks": checks})
    print("reviewed", len(checks), "kept", len(shortlist), flush=True)


def traces():
    groups = defaultdict(dict)
    for box, a, b, r in read(W / "shortlist"):
        groups[box["x"], box["y"]][a] = (box, b, r)
    for wanted in groups.values():
        box = next(iter(wanted.values()))[0]
        p = pathfile(box).with_suffix(".lines")
        lines = read(p) if p.exists() else {}
        for cell in list(wanted):
            if str(cell) in lines:
                del wanted[cell]
        if not wanted:
            continue
        z, t = window(box)
        for v in gate.paths(
            z, t, min_drop=min(r["drop_m"] for _, _, r in wanted.values())
        ):
            a = v["cells"][0]
            if a not in wanted:
                continue
            _, b, r = wanted.pop(a)
            assert b == v["cells"][-1] and r["drop_m"] == v["drop_m"]
            lines[str(a)] = gate.rt.coords(t, v["cells"], z.shape).tolist()
            if not wanted:
                break
        assert not wanted
        save(p, lines)


def intersections():
    counties = {c: transform(m.edge.xy, g) for c, g in m.counties().items()}
    prepare()
    grid = read(m.OUT / "nodes.json")
    station_table = grid["stations"]
    station_nodes = {(r[0], r[1]): r for r in grid["nodes"]}

    def job(item):
        box, a, _b, r = item
        xy = read(pathfile(box).with_suffix(".lines"))[str(a)]
        line = sh.LineString(xy)
        base = sh.Point(xy[-1])
        node = station_nodes[tuple(r["node"])]
        r.update(
            n=node[2],
            r2=node[3],
            stations=[station_table[str(i)]["id"] for i in node[5]],
        )
        r["edge_review"] = r["edge_cells"] <= 1
        env = line.envelope.buffer(10)
        outside = line.difference(m.edge.clip(fee, env)).length
        info = {
            "length_m": line.length,
            "outside_public_m": outside,
            "services": {},
            "lots": [],
        }
        for c, p in counties.items():
            if not p.intersects(line):
                continue
            url = m.source(c)[0]
            rec = info["services"][c] = {"url": url}
            try:
                import json

                ids = m.post(
                    url,
                    geometry=json.dumps(
                        {"paths": [xy], "spatialReference": {"wkid": 5070}}
                    ),
                    geometryType="esriGeometryPolyline",
                    inSR=5070,
                    spatialRel="esriSpatialRelIntersects",
                    returnIdsOnly="true",
                )["objectIds"]
                rec["records"] = len(ids or [])
                pieces = defaultdict(list)
                for v, _ in m.object_rows(c, sorted(ids or [])):
                    if v["geometry"] and not v["public"]:
                        pieces[v["pid"]].append(
                            sh.make_valid(sh.geometry.shape(v["geometry"]))
                        )
                for j, geos in pieces.items():
                    g = transform(m.edge.xy, sh.union_all(geos))
                    length = line.intersection(g).length
                    pad = m.u.stats(g, m.edge.clip(fee, g.envelope.buffer(5)))
                    gap = g.distance(forest.geometries[forest.nearest(g)])
                    reason = (
                        "below half without base"
                        if length < line.length / 2 and not g.covers(base)
                        else "boundary review"
                        if pad["depth_m"] > 5
                        else "pending block review"
                        if j
                        else "unkeyed"
                    )
                    info["lots"].append(
                        {
                            "parcel": j,
                            "county": c,
                            "length_m": length,
                            "base": g.covers(base),
                            "pad": pad,
                            "gap_m": gap,
                            "reason": reason,
                        }
                    )
                    if reason == "pending block review":
                        save(
                            W / ("coarse" + j + ".parent"),
                            sh.geometry.mapping(sh.union_all(geos)),
                        )
            except m.SOURCE_ERRORS as ex:
                rec["error"] = m.reason(ex)
        info["status"] = (
            "pending_retry"
            if not info["services"]
            or any("error" in s for s in info["services"].values())
            else "private screen pending"
            if any(l["reason"] == "pending block review" for l in info["lots"])
            else "public_corridor"
            if not outside
            else "no eligible lot verified"
        )
        return {
            "type": "Feature",
            "properties": dict(r, land=info),
            "geometry": sh.geometry.mapping(transform(m.edge.ll, line)),
        }

    with (
        patch.dict(m.adapter.COMPARE, {"Kootenai": "Name"}),
        ThreadPoolExecutor(3) as pool,
    ):
        features = list(pool.map(job, read(W / "shortlist")))
    with patch.dict(m.adapter.COMPARE, {"Kootenai": "Name"}):
        for feature in features:
            for lot in feature["properties"]["land"]["lots"]:
                if lot["reason"] != "pending block review":
                    continue
                key = "coarse" + lot["parcel"]
                neighborhood((key, {"county": lot["county"], "lots": [lot["parcel"]]}))
                table = read(W / (key + ".neighbors"))
                table.pop("geo", None)
                lot["neighbours"] = table
                lot["reason"] = (
                    "pending_retry"
                    if table.get("status")
                    else "comparison queued, 15 lidar slots allocated to reported layouts"
                )
    save(OUT / "corridors.geojson", {"type": "FeatureCollection", "features": features})


def second_ring():
    data = read(W / "assembled")
    geo = read(W / "geo")
    extra = {}
    for js in read(W / "picks").values():
        for j in js:
            site = data["sites"][data["layouts"][j]["parents"][0]]
            for i in j.split("+"):
                if i in site["lots"] or i in extra:
                    continue
                task = {"county": site["county"], "lots": [i]}
                p = transform(m.edge.ll, sh.from_wkb(bytes.fromhex(geo[i])))
                save(W / ("ring" + i + ".parent"), sh.geometry.mapping(p))
                with patch.dict(m.adapter.COMPARE, {"Kootenai": "Name"}):
                    neighborhood(("ring" + i, task))
                r = read(W / ("ring" + i + ".neighbors"))
                r.pop("geo", None)
                extra[i] = r
    save(W / "rings", extra)


def inputs(result):
    g = result["gates"]
    v = {
        "drop": result["relief_m"],
        "road_m": result["road_m"],
        "steep_sustained": result["steep_max_run_m"] >= 100,
        "return_15_25_m": result["return_m"],
        "transport": bool(result["routes"]["cat"]["line"]),
        "vert_above_floor_m": result["vertical_m"],
        "ski_ac_above_floor": g["floor"]["ski_ac"],
        "models": {gate.us.CFG["active"]: {"days_without_refill": result["days"]}},
    }
    assert gate.us.evaluate(v)["gates"] == g
    return v


def measurements():
    data = read(W / "assembled")
    geo = read(W / "geo")
    aff = read(W / "affiliation")
    travel = read(W / "distances")
    widths = read(W / "widths")
    results = {}
    for key, js in read(W / "picks").items():
        w = W / (key + ".work")
        meta = read(w / (key + ".dem"))
        assert all("/Elevation/1m/" in t["url"] for t in meta["windows"])
        for j in js:
            d = read(w / (j + ".result"))
            ids = j.split("+")
            p = sh.union_all([sh.from_wkb(bytes.fromhex(geo[i])) for i in ids])
            f = gate.site_fit(transform(m.edge.ll, p))
            assert f == data["layouts"][j]["fit"] == d["fit"]
            assert d["missing"] == 0
            clear = {k: v["clear"] for k, v in d["routes"].items()}
            lots = [
                {
                    s: {"width_m": widths[i][s], "depth_m": v["depth_m"]}
                    for s, v in data["cuts"][i]["cuts"].items()
                }
                for i in ids
            ]
            flags = {aff["lots"][i]["land"] for i in ids}
            land = (
                gate.EXCLUDED
                if gate.EXCLUDED in flags
                else "operating land review"
                if "operating land review" in flags
                else "unresolved"
            )
            row = inputs(d) if f["status"] == "qualified" else {}
            decision = gate.decision(
                row,
                f,
                native_verified=True,
                lots=lots,
                cat_clear=clear["cat"],
                descent_clear=clear["return"],
                land=land,
            )
            assert decision != "pass"
            path = OUT / "routes" / (j + ".json")
            path.parent.mkdir(exist_ok=True)
            save(path, d.pop("routes"))
            d.update(
                clear=clear,
                decision=decision,
                native=meta,
                travel=travel[key + "/" + j],
                land=land,
                lines="routes/" + path.name,
            )
            results[j] = d
            print(j, decision, d["return_m"], flush=True)
    save(W / "measured", results)


def measure_widths():
    data = read(W / "assembled")
    widths = {}
    g = {}
    for i in read(W / "affiliation")["lots"]:
        if not any(v["area_m2"] for v in data["cuts"][i]["cuts"].values()):
            widths[i] = {s: 0 for s in data["cuts"][i]["cuts"]}
            continue
        parent = next(k for k, r in data["sites"].items() if i in r["lots"])
        g[i] = sh.from_wkb(bytes.fromhex(read(W / (parent + ".neighbors"))["geo"][i]))
    prepare()
    cuts, _ = layer(sh.union_all(list(g.values())))
    for i, p in g.items():
        widths[i] = {}
        for s, q in cuts.items():
            cut = p.intersection(q)
            assert abs(cut.area - data["cuts"][i]["cuts"][s]["area_m2"]) < 1
            widths[i][s] = cal.prev.m.width(cut) if cut.area else 0
    save(W / "widths", widths)


def publish_sites():
    data = read(W / "assembled")
    extra = read(W / "previous")
    for j, travel in read(W / "travel").items():
        data["layouts"][j]["travel"] = travel
    ranks = {
        r["id"]: r["rank"]
        for folder in ["inland", "floor57"]
        for r in read(DATA / ("snowrecon_us_" + folder) / "ranking.json")["sites"]
    }
    for k, v in data["sites"].items():
        if not v["rank"]:
            v["rank"] = ranks[k]
        v.pop("prior")
        v["same_record"] = len(
            {v["ledger"][j]["block"] for j in v["lots"]}
        ) == 1 and all(v["ledger"][j]["block"] for j in v["lots"])
        v["neighbors"] = len(set(v["ledger"]) - set(v["lots"]))
    for j, width in read(W / "widths").items():
        for s, w in width.items():
            data["cuts"][j]["cuts"][s]["width_m"] = w
    data.update(
        earlier=extra,
        measured=read(W / "measured"),
        rings=read(W / "rings"),
        affiliation=read(W / "affiliation"),
        operating_pins=read(W / "pins"),
        sources={
            "idl": m.u.IDL,
            "sma": m.u.dd.top.SMA,
            "pad": "PAD-US 4.0 Idaho fee",
            "module": PIN,
            "earlier_idaho": PRIOR,
        },
    )
    for j, v in data["measured"].items():
        v["county"] = data["sites"][data["layouts"][j]["parents"][0]]["county"]
        assert (
            gate.site_fit(
                transform(
                    m.edge.ll,
                    sh.union_all(
                        [
                            sh.from_wkb(bytes.fromhex(read(W / "geo")[i]))
                            for i in j.split("+")
                        ]
                    ),
                )
            )
            == v["fit"]
        )
    for d in data["sites"].values():
        assert d["travel"] and d["fit"]["status"] == "floor_near_miss"
    save(OUT / "sites.json", data)
    missed = {
        k: v["fit"]
        for k, v in {**data["sites"], **extra}.items()
        if v.get("fit", {}).get("status") == "floor_near_miss"
    }
    alternatives = {
        j: v["fit"]
        for j, v in data["layouts"].items()
        if v.get("fit", {}).get("status") == "floor_near_miss"
    }
    save(OUT / "floor_near_miss.json", {"sites": missed, "alternatives": alternatives})
    save(OUT / "handoff.json", {})
    print("near", len(missed), len(alternatives))


def publish():
    coverage = read(W / "coverage")
    missing = Counter(k for v in coverage for k in v.get("missing", []))
    assert not any(b.get("reason") == "pending" for b in coverage)
    info = read(W / "checks")
    land = read(OUT / "corridors.geojson")["features"]
    m.u.disk_sample()
    free = [
        int(line.split()[3]) * 1024
        for line in (W / "disk").read_text().splitlines()
        if line.startswith("/")
    ]
    free += read(OUT / "calibration.json")["free_bytes"]
    used = int((W / "bytes").read_text())
    assert min(free) >= 5 * 2**30 and used <= 2**31
    save(
        OUT / "meter.json",
        {"bytes": used, "minimum_free": min(free), "free_bytes": free},
    )
    save(
        OUT / "coverage.json",
        {"area": read(W / "area"), "windows": coverage, "missing_tiles": missing},
    )
    save(OUT / "screen.json", info)
    queue = read(OUT / "queue.json")["layouts"]
    near = read(OUT / "floor_near_miss.json")
    near["corridor_alternatives"] = {
        k: v["fit"]
        for k, v in queue.items()
        if v.get("fit", {}).get("status") == "floor_near_miss"
    }
    save(OUT / "floor_near_miss.json", near)
    summary = {
        "queue": Counter(v["status"] for v in queue.values()),
        "method": "SEARCH-GATE-2",
        "supersedes": ["#551 regional mask", "#563 pending_regate"],
        "regional_verdict": "partial coverage" if missing else "screened",
        "windows": len(coverage),
        "screened": sum("count" in b for b in coverage),
        "origins": sum(b.get("count", 0) for b in coverage),
        "bottoms": info["bottoms"],
        "upper_tested": len(info["checks"]),
        "shortlist": len(land),
        "land": Counter(f["properties"]["land"]["status"] for f in land),
    }
    save(OUT / "index.json", summary)
    print(summary)


def alternatives_travel():
    geo = read(W / "geo")
    groups = []
    for j, row in read(W / "assembled")["layouts"].items():
        if "fit" not in row:
            continue
        p = sh.union_all([sh.from_wkb(bytes.fromhex(geo[i])) for i in j.split("+")])
        groups.append([j, None, None, sh.geometry.mapping(transform(m.edge.ll, p))])
    a = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", groups)]
    )
    save(W / "travel", {j: n.travel(a, j) for j, *_ in groups})


def queued():
    """Complete S4 and every layer check on the coarse shortlist without new lidar slots."""
    features = read(OUT / "corridors.geojson")["features"]
    prepare()
    batches = defaultdict(dict)
    sites = {}
    for f in features:
        for lot in f["properties"]["land"]["lots"]:
            if "neighbours" not in lot:
                continue
            i = lot["parcel"]
            d = read(W / ("coarse" + i + ".neighbors"))
            sites[i] = d
            for j in {key for ids in d.get("groups", []) for key in ids}:
                batches[lot["county"]][j] = sh.from_wkb(bytes.fromhex(d["geo"][j]))
    table = {}
    polygons = {}
    for c, pieces in batches.items():
        path = W / (c + ".queue")
        if not path.exists():
            try:
                cuts, edges = layer(sh.union_all(list(pieces.values())))
                result = {}
                for i, p in pieces.items():
                    v = check_lot(p, cuts, edges)
                    if all(r["depth_m"] <= 5 for r in v["cuts"].values()):
                        for name, g in cuts.items():
                            cut = p.intersection(g)
                            v["cuts"][name]["width_m"] = (
                                cal.prev.m.width(cut) if cut.area else 0
                            )
                        if all(r["width_m"] <= 5 for r in v["cuts"].values()):
                            q = m.edge.polygon(
                                p.difference(sh.union_all(list(cuts.values())))
                            )
                            if q.area:
                                v["private"] = q.wkb_hex
                    result[i] = v
                save(path, result)
            except m.SOURCE_ERRORS as e:
                save(
                    path,
                    {
                        i: {"status": "pending_retry", "reason": m.reason(e)}
                        for i in pieces
                    },
                )
        print(c, len(pieces), (W / "bytes").read_text(), flush=True)
        for i, v in read(path).items():
            table[i] = v
            if "private" in v:
                polygons[i] = sh.from_wkb(bytes.fromhex(v.pop("private")))
    op = m.operating({i: transform(m.edge.ll, p) for i, p in polygons.items()})
    for i, r in op.items():
        table[i]["operating"] = r
    layouts = {}
    travel = []
    for root, d in sites.items():
        for ids in d.get("groups", []):
            j = "+".join(ids)
            if j in layouts:
                layouts[j]["roots"].append(root)
                continue
            v = layouts[j] = {"roots": [root]}
            if any(table[i].get("status") for i in ids):
                v["status"] = "pending_retry"
            elif any(i not in polygons for i in ids):
                v["status"] = "boundary review"
            else:
                p = sh.union_all([polygons[i] for i in ids])
                ll = transform(m.edge.ll, p)
                travel.append([j, None, None, sh.geometry.mapping(ll)])
                v["fit"] = gate.site_fit(ll)
                edge = all(
                    any(
                        table[i]["forest_m"][s] is not None
                        and table[i]["forest_m"][s] <= 5
                        for i in ids
                    )
                    for s in ("pad", "sma", "idl")
                )
                v["status"] = (
                    gate.EXCLUDED
                    if any(op[i]["trigger"] for i in ids)
                    else "disconnected after clipping"
                    if p.geom_type != "Polygon"
                    else "no edge confirmed, inholding unverified"
                    if not edge
                    else "reserve"
                    if len(ids) > 3
                    else "pending_lidar"
                    if v["fit"]["status"] == "qualified"
                    else v["fit"]["status"]
                )
    if travel:
        a = n.access.build(
            Path.home() / ".cache/snowrecon/story/access", [("audit", travel)]
        )
        for j, *_ in travel:
            layouts[j]["travel"] = n.travel(a, j)
    save(OUT / "queue.json", {"cuts": table, "layouts": layouts})
    print(Counter(v["status"] for v in layouts.values()))


def run():
    if not os.environ.get("SNOW_NEIGHBOUR_WORK") or W.exists() and any(W.iterdir()):
        raise ValueError("Choose an empty dedicated SNOW_NEIGHBOUR_WORK directory")
    W.mkdir(exist_ok=True, parents=True)
    controls()
    # Run the imported calibration in isolation from subsequent live gateway setup.
    subprocess.run([sys.executable, __file__, "idaho"], check=True)


def idaho():
    assert read(OUT / "calibration.json")["ranking"][-1]["land"] == gate.EXCLUDED
    m.init()
    parent_rows()
    neighbors()
    screening()
    assemble()
    shortlist()
    catalogs()
    m.distances()
    for key in read(W / "picks"):
        lidar(key)
    second_ring()
    affiliation()
    measure_widths()
    measurements()
    previous()
    alternatives_travel()
    publish_sites()
    schedule()
    supplement()
    sweep()
    upper_checks()
    traces()
    intersections()
    queued()
    publish()


if __name__ == "__main__":
    if sys.argv[1:] == ["idaho"]:
        idaho()
    else:
        run()
