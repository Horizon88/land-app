"""Audit published layouts using USGS COG windows. See the accompanying report for replay steps."""

import hashlib
import json
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from itertools import groupby
from pathlib import Path
from unittest.mock import patch

import fiona
import numpy as np
import rasterio as rio
import requests
import shapely as sh
from pyproj import Transformer
from rasterio.features import geometry_mask
from shapely.ops import transform

import snowrecon_lidar_idwanv as prior
import snowrecon_r2_route_detail as rt
from snowrecon_us_gates import evaluate, capacity, above_floor

ROOT = prior.ROOT
OUT = ROOT / "data/snowrecon_us_lidar_west.json"
PLAN = OUT.with_suffix(".plan.json")
CARDS = ROOT / "docs/snowrecon_us/lidar-west.json"
FIRST = [
    "IDW-ID-" + k for k in ("9C1BEF7D28973916", "1E28125EBA53F410", "10C478A264E1ADCC", "287DCFD62598D4E8")
]
LIMIT = 2**31


def read(p):
    return json.loads(p.read_bytes())


def selection():
    old = read(prior.PLAN)
    done = {r["id"] for r in read(ROOT / "data/snowrecon_us_lidar_audit_mtwy.json")["rows"]}
    rows = {}
    for path in prior.lever.deck_files():
        d = read(path)
        for r in d.get("rows", []) if isinstance(d, dict) else []:
            state = r.get("area", "")[-2:]
            if state in ("ID", "WY", "UT", "NV", "WA", "OR") and r.get("tier") in ("pass", "discretion"):
                rows[r["snowrecon_id"]] = dict(r, state=state, source=str(path.relative_to(ROOT)))
    order = FIRST.copy()
    for k in old["deferred"]:
        if k not in order and rows[k]["state"] != "NV":
            order.append(k)
    order.extend(
        ["NV-ELKO-7070007-7080091", "NV-CARSONCITY-702111--702112", "NV-WASHOE-12601060--13001009"]
    )
    for k, fit in old["sierra_replay"].items():
        if rows[k]["floor_m"] != fit["floor_m"]:
            raise ValueError("Sierra floor drift")
    for s in ("WY", "UT"):
        order.extend(
            sorted(
                (
                    k
                    for k, r in rows.items()
                    if r["state"] == s and k not in done and (s == "WY" or r["tier"] == "pass")
                ),
                key=lambda k: (len(prior.lots(rows[k])), k),
            )
        )
    return [rows[k] for k in order]


class Meter(prior.Meter):
    lock = threading.RLock()

    def charge(self, n):
        with self.lock:
            super().charge(n)


def collect(work, recheck=False):
    meter = Meter()
    log = work / "meter.json"
    failed = []
    if log.exists():
        previous = read(log)
        meter.used = previous["used"]
        meter.start = previous["start"]
        meter.low = min(previous["low"], meter.low)
        failed = previous["errors"]

    def save():
        with meter.lock:
            tmp = log.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(**vars(meter), limit=LIMIT, errors=failed)))
            tmp.replace(log)

    save()

    def fetch(pair):
        n, r = pair
        key = r["snowrecon_id"]
        source = work / (key + ".json")
        if recheck:
            if (
                not source.exists()
                or read(source).get("reviewed_all_products")
                or read(source).get("reason") not in ("non-COG", "incomplete coverage")
            ):
                return
        elif source.exists():
            return
        # Keep the original #304 windows for the initial batch. The same aligned
        # grid and 15 m crop require only a small interpolation halo thereafter.
        halo = 500 if n < 8 else 24
        info = {"buffer_m": halo}
        for attempt in range(3):
            try:
                urls = prior.catalog(r, meter)
                with prior.gateway(meter) as register:
                    grid = prior.surface(r, urls, register, info, buffer_m=halo, private_only=recheck)
                break
            except prior.Budget:
                failed.append(dict(id=key, reason="meter cap"))
                save()
                return
            except (OSError, requests.RequestException, ValueError) as exc:
                print(key, repr(exc), flush=True)
                if attempt == 2:
                    failed.append(
                        dict(
                            id=key,
                            reason=type(exc).__name__,
                            host=(
                                "prd-tnm.s3.amazonaws.com"
                                if info.get("tiles")
                                else "TNM catalog or COG metadata"
                            ),
                        )
                    )
                    grid = "read failed"
                else:
                    time.sleep(2)
            finally:
                save()
        if isinstance(grid, str):
            info["reason"] = grid
            if recheck:
                info["reviewed_all_products"] = grid != "read failed"
        else:
            z, t = grid
            np.savez(work / (key + ".npz"), z=z.astype("float32"), t=list(t)[:6])
        (work / (key + ".json")).write_text(json.dumps(info))
        print(n + 1, key, info.get("reason", "ok"), meter.used, flush=True)

    # Finish each priority group before moving to the next. Only equally
    # ranked Wyoming and Utah layouts share the initial range budget concurrently.
    def group(pair):
        i, r = pair
        if recheck:
            return ("coverage", r["state"])
        return (r["state"], len(prior.lots(r))) if r["state"] in ("WY", "UT") else ("ordered", i)

    with patch.object(prior, "LIMIT", LIMIT), ThreadPoolExecutor(max_workers=3) as pool:
        for _, batch in groupby(enumerate(selection()), key=group):
            items = list(batch)
            for i in range(0, len(items), 3):
                list(pool.map(fetch, items[i : i + 3]))
                if failed and items[i][0] >= 3:
                    return


@lru_cache(None)
def counties():
    with fiona.open("zip://" + str(rt.mt.CACHE / "tl_2025_us_county.zip")) as src:
        return [
            (f.properties["GEOID"], sh.geometry.shape(f.geometry))
            for f in src
            if f.properties["STATEFP"] in ("16", "32", "41", "49", "53", "56")
        ]


def roads(p, inv, fwd, work):
    area = transform(inv, p)
    ids = [code for code, geom in counties() if geom.intersects(area)]
    lines = []
    unavailable = []
    for code in ids:
        filename = f"tl_2025_{code}_roads.zip"
        path = rt.mt.CACHE / filename
        if not path.exists():
            path = rt.mt.CACHE / "truckee" / filename
        if not path.exists():
            path = work / filename
        if not path.exists():
            unavailable.append(code)
            continue
        with fiona.open("zip://" + str(path)) as src:
            lines.extend(
                transform(fwd, sh.geometry.shape(f.geometry))
                for f in src.filter(bbox=area.bounds)
                if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
            )
    return p.intersection(sh.union_all(lines)), dict(tiger_2025=ids, missing=unavailable)


def road_route(p, t, z, mask, dist, parent, inv, fwd, work):
    road, info = roads(p, inv, fwd, work)
    if road.is_empty:
        return dict(**info, status="not_checked" if info["missing"] else "no intersecting road")
    hit = geometry_mask([road], z.shape, t, invert=True, all_touched=True)
    targets = np.flatnonzero(hit & mask & np.isfinite(dist.reshape(z.shape)))
    for node in targets[np.argsort(dist[targets])]:
        xy = rt.coords(t, node, z.shape)
        connector = sh.shortest_line(sh.Point(xy), road)
        if connector.length and not p.covers(connector):
            continue
        path = rt.follow(parent, node)[::-1]
        return dict(
            **info,
            status="road cell reached",
            route=rt.describe(path, z, t, p, inv),
            distance_m=float(dist[node]),
            last_gap_m=connector.length,
            endpoint=inv(*xy),
        )
    return dict(**info, status="no reachable road cell")


def evaluate_site(r, v):
    sustained = v["steep_max_run_m"] >= rt.terrain.SUSTAINED_M
    review = bool(
        sustained
        and v["cat"]
        and v["return_line"]
        and v["cat_steep_cells"] == 0
        and v["return_steep_cells"] == 0
    )
    inputs = dict(
        drop=v["relief_m"],
        road_m=r["road_m"],
        steep_sustained=sustained and not review,
        return_15_25_m=v["return_m"],
        transport=bool(v["cat"]),
        vert_above_floor_m=v["vert_above_floor_m"],
        ski_ac_above_floor=v["reachable_ski_ac"],
        models=capacity(v["reachable_ski_ac"], v["reachable_vertical_m"]),
    )
    verdict = evaluate(inputs)
    status = {
        "pass": "confirmed_with_steep_review" if review else "confirmed",
        "discretion": "weakened",
    }.get(verdict["tier"], "fails_on_lidar")
    v["days"] = verdict["gates"]["capacity"]["value"]
    v["gates"] = verdict["gates"]
    misses = {k: g["margin"] for k, g in v["gates"].items() if not g["pass"]}
    if "steep" in misses:
        misses["steep"] = rt.terrain.SUSTAINED_M - v["steep_max_run_m"]
    return dict(status=status, misses=misses, steep_review=review, shortfall=verdict.get("shortfall"))


def measure(r, z, t, regression, work):
    v = prior.measure(r, z, t)
    replay = prior.shared_replay(r, z, t, v) if regression else None
    epsg, p, inv = rt.project(r)
    fwd = Transformer.from_crs(4326, epsg, always_xy=True).transform
    mask = geometry_mask([p], z.shape, t, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    steep = slope > 35

    def hits(route):
        if not route:
            return None
        poly = transform(fwd, sh.LineString(route["polyline"]))
        return int((geometry_mask([poly], z.shape, t, invert=True, all_touched=True) & steep).sum())

    line = v["return_line"]
    base = int(np.where(mask, z, np.inf).argmin())
    if line:
        base = np.ravel_multi_index(rio.transform.rowcol(t, *fwd(*line["polyline"][-1])), z.shape)
    edges = rt.links(z, mask, p, t)
    a, b, length, grade = edges
    ok = np.abs(grade) <= 25
    graph = rt.csr_matrix((length[ok], (a[ok], b[ok])), shape=(z.size, z.size))
    dist, parent = rt.dijkstra(graph, indices=base, directed=False, return_predecessors=True)
    reach = mask & np.isfinite(dist.reshape(z.shape))
    reachable = above_floor((z, reach, slope, t.a**2), r)
    assert reachable["ski_ac_above_floor"] == v["reachable_ski_ac"]
    v["reachable_vertical_m"] = reachable["vert_above_floor_m"]
    v["private_road"] = road_route(p, t, z, mask, dist, parent, inv, fwd, work)
    v["return_steep_cells"] = hits(line)
    v["cat_steep_cells"] = hits(v["cat"])
    if v["cat_steep_cells"] and v["steep_max_run_m"] >= rt.terrain.SUSTAINED_M:
        safe = rt.links(z, mask & ~steep, p, t)
        hi = int(np.where(mask, z, -np.inf).argmax())
        alt = rt.describe(rt.ascent(safe, z, base, hi, 25), z, t, p, inv)
        if alt and hits(alt) == 0:
            v.update(cat=alt, cat_steep_cells=0, cat_rerouted=True)
    return v, replay


def tiger(work):
    # Cache missing public county road geometry only in this run's scratch.
    for code, county in counties():
        if not code.startswith("49"):
            continue
        if not any(sh.geometry.shape(r["geometry"]).intersects(county) for r in utah_rows(work)):
            continue
        name = f"tl_2025_{code}_roads.zip"
        path = work / name
        if path.exists() or (rt.mt.CACHE / name).exists():
            continue
        try:
            url = "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + name
            with requests.get(url, stream=True, timeout=35) as res:
                res.raise_for_status()
                if int(res.headers.get("Content-Length", 0)) > 20 * 2**20:
                    continue
                payload = bytearray()
                for block in res.iter_content(16384):
                    payload.extend(block)
                    if len(payload) > 20 * 2**20:
                        raise ValueError("road size")
                if not payload.startswith(b"PK"):
                    raise ValueError("road format")
                path.write_bytes(payload)
        except (requests.RequestException, ValueError):
            print("Unavailable TIGER geometry", code, flush=True)


@lru_cache(None)
def utah_rows(work):
    return [r for r in selection() if r["state"] == "UT"]


def process(work):
    replay = None
    for r in selection():
        key = r["snowrecon_id"]
        dest = work / (key + ".measured")
        src = work / (key + ".json")
        if not src.exists():
            continue
        if dest.exists():
            replay = replay or read(dest)["replay"]
            continue
        info = read(src)
        if "reason" in info:
            continue
        with np.load(work / (key + ".npz")) as grid:
            original = grid["z"]
            if hashlib.sha256(original.astype("<f4").tobytes()).hexdigest() != info["sha256"]:
                raise ValueError("Scratch grid digest mismatch")
            z, t = original.astype(float), rio.Affine(*grid["t"])
        v, proof = measure(r, z, t, replay is None, work)
        replay = replay or proof
        check = evaluate_site(r, v)
        print(key, check["status"], v["return_m"], v["private_road"]["status"], flush=True)
        rt.save(dest, dict(metrics=v, replay=proof))


BASE = "f14b9d67ff5edaa69439cb160bcc8dbaecb0e9ff"
STATES = ("ID", "WA", "NV", "WY", "UT", "OR")
CLASSES = ("confirmed", "confirmed_with_steep_review", "weakened", "fails_on_lidar", "no_lidar")


def diligence(state):
    travel = {
        "WA": "https://wsdot.com/Travel/Real-time/Map/",
        "ID": "https://511.idaho.gov/",
        "NV": "https://www.nvroads.com/",
        "UT": "https://udottraffic.utah.gov/",
        "WY": "https://www.wyoroad.info/",
        "OR": "https://tripcheck.com/",
    }
    land = "https://www.blm.gov/services/land-records"
    return {
        k: dict(status="not_checked", source=url)
        for k, url in {
            "easements": "https://www.blm.gov/maps/frequently-requested/usa",
            "land_exchange": land,
            "title_restrictions": land,
            "winter_road": travel[state],
            "sale_status": "https://www.land.com/",
        }.items()
    }


def evidence(r, work):
    key = r["snowrecon_id"]
    dem = read(work / (key + ".json"))
    baseline = dict(
        return_m=r["return_15_25_m"],
        steep_max_run_m=r["steep_max_run_m"],
        relief_m=r["drop"],
        vert_above_floor_m=r["vert_above_snowline_m"],
        days=r["private_days"] if "private_days" in r else r["calibration"]["gates"]["capacity"]["value"],
    )
    row = dict(id=key, dem=dem, baseline=baseline, floor_m=r["floor_m"], road_m=r["road_m"])
    if "reason" in dem:
        return dict(
            **row,
            lidar_check=dict(status="no_lidar", reason=dem["reason"]),
            lidar_pass="pending",
            proposed_tier_under_standing_rules="unverified",
        )
    v = read(work / (key + ".measured"))["metrics"]
    check = evaluate_site(r, v)
    check["delta"] = {k: v[k] - old for k, old in baseline.items()}
    held = check["status"] in CLASSES[:2]
    row.update(
        metrics=v,
        lidar_check=check,
        lidar_pass=held,
        proposed_tier_under_standing_rules=(
            "pass" if held else "discretion" if check["status"] == "weakened" else "fail"
        ),
    )
    context_file = work / (key + ".context")
    if context_file.exists():
        row["lot_context"] = read(context_file)
    if held:
        row["public_strip_width_m"] = "not_recorded"
        row["due_diligence"] = diligence(r["state"])
        row["tenure_type"] = "unknown"
    return row


def card(row):
    check = row["lidar_check"]
    if check["status"] == "no_lidar":
        return "Lidar: unavailable (" + check["reason"] + ") · R0 unchanged"
    v = row["metrics"]
    parts = [
        "Lidar: "
        + {
            "confirmed": "confirmed",
            "confirmed_with_steep_review": "confirmed with steep terrain review",
            "weakened": "weakened (discretion only)",
            "fails_on_lidar": "fails",
        }[check["status"]],
        f"return {v['return_m']} m",
        f"above floor {v['vert_above_floor_m']} m",
    ]
    for k, m in check["misses"].items():
        if k == "steep":
            parts.append(f"steep run {v['steep_max_run_m']} m")
        elif k == "transport":
            parts.append("no cat route")
        else:
            parts.append(
                f"{'return' if k=='intermediate' else k} {-m} {'days' if k=='capacity' else 'm'} short"
            )
    if check["steep_review"] and not row["lidar_pass"]:
        parts.append("steep terrain review")
    if row.get("lot_context", {}).get("prior_assembly_note") == "private or county check":
        parts.append("earlier private or county check unresolved")
    if row["lidar_pass"]:
        if v["cat_steep_cells"]:
            parts.append(f"cat path touches {v['cat_steep_cells']} steep cells")
        parts.append(v["private_road"]["status"])
        parts.append("rights and winter access unverified")
    return " · ".join(parts + ["R0 unchanged"])


def context_check(r):
    """Count mapped adjoining lots only. Never screen new parcels or retrieve names."""
    from snowrecon_mtidwy_assemblies import service

    county = r["area"].split(" · ")[-1].split(",")[0]
    state = r["state"]
    where = "1=1"
    if state in ("WY", "ID"):
        url, fields = service(state, county)
        field = fields.split(",")[0]
        if "County" in fields:
            where = f"County='{county}'"
    elif state == "NV":
        from snowrecon_nevada import SOURCE

        url, field, where = SOURCE, "APN", f"County='{county}'"
    elif state == "UT":
        from snowrecon_utah import SOURCE

        url, field = SOURCE.format(county.replace(" ", "")), "PARCEL_ID"
    else:
        return dict(status="no approved layer")
    epsg, p, inv = rt.project(r)
    fwd = Transformer.from_crs(4326, epsg, always_xy=True).transform
    params = dict(
        where=where,
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        geometry=",".join(map(str, transform(inv, p.buffer(10)).bounds)),
    )

    def fetch(**kwargs):
        response = requests.get(url + "/query", params={**params, **kwargs}, timeout=35)
        response.raise_for_status()
        data = response.json()
        if "error" in data:
            raise ValueError("service error")
        return data

    ids = prior.lots(r)
    source = "scripts/snowrecon_mtidwy_assemblies.py:service" if state in ("WY", "ID") else url
    info = dict(source=source, field=field, common_control_check="not_allowed")
    try:
        count = fetch(f="json", returnCountOnly="true")["count"]
        features = fetch(f="geojson", outFields=field, returnGeometry="true", geometryPrecision=8)[
            "features"
        ]
        if len(features) != count:
            return dict(**info, status="incomplete response")
        neighbors = []
        members = []
        for ft in features:
            props = ft["properties"]
            if set(props) != {field}:
                raise ValueError("field mismatch")
            geom = sh.make_valid(transform(fwd, sh.geometry.shape(ft["geometry"])))
            if str(props[field]).strip() in ids:
                members.append(geom)
            else:
                neighbors.append(geom)
        if len(members) != len(ids):
            return dict(**info, status="member mismatch")
        union = sh.union_all(members)
        if union.symmetric_difference(p).area / p.area > 0.01:
            return dict(**info, status="geometry mismatch")
        return dict(
            **info,
            status="counted",
            queried=count,
            adjoining=sum(union.touches(g) for g in neighbors),
            overlaps=sum(union.intersects(g) and not union.touches(g) for g in neighbors),
        )
    except (requests.RequestException, KeyError, ValueError, TypeError):
        return dict(**info, status="service unavailable or unexpected schema")


def context(work):
    previous = read(ROOT / "docs/snowrecon_us/idwy-assemblies-2/report.json")["windows"]
    for r in selection():
        key = r["snowrecon_id"]
        dest = work / (key + ".context")
        src = work / (key + ".measured")
        if dest.exists() or not src.exists():
            continue
        check = evaluate_site(r, read(src)["metrics"])
        if key not in FIRST and check["status"] not in (*CLASSES[:2], "weakened"):
            continue
        item = context_check(r)
        if key in previous:
            item["prior_assembly_note"] = previous[key].get("reason")
        print(key, item["status"], item.get("adjoining"), flush=True)
        rt.save(dest, item)


def publish(work):
    meter = read(work / "meter.json")
    assert meter["used"] <= LIMIT
    queue = selection()
    sites = [
        dict(
            id=r["snowrecon_id"],
            state=r["state"],
            area=r["area"],
            source=r["source"],
            parcels=prior.lots(r),
            published=r["tier"],
            passed_at_source=r["passed"],
            lat=r["lat"],
            lon=r["lon"],
            scope="historical only: exceeds five lots" if len(prior.lots(r)) > 5 else "existing layout",
        )
        for r in queue
    ]
    rows = []
    proof = None
    for r in queue:
        key = r["snowrecon_id"]
        if not (work / (key + ".json")).exists():
            continue
        row = evidence(r, work)
        if not proof and "metrics" in row:
            proof = read(work / (key + ".measured"))["replay"]
        rows.append(row)
    completed = [s for s in sites if (work / (s["id"] + ".json")).exists()]
    counts = {}
    for state in STATES:
        matches = [(site, row) for site, row in zip(completed, rows) if site["state"] == state]
        totals = Counter(row["lidar_check"]["status"] for _, row in matches)
        counts[state] = dict(
            layouts=len(matches),
            distinct_sites=len(prior.lever.sites([s["parcels"] for s, _ in matches])),
            **{k: totals[k] for k in CLASSES},
        )
    plan = dict(
        commit=BASE,
        sites=sites,
        deferred=[s["id"] for s in sites if not (work / (s["id"] + ".json")).exists()],
        sierra_replay=read(prior.PLAN)["sierra_replay"],
    )
    report = dict(
        diagnostic=True,
        commit=BASE,
        grid_m=3,
        source_resolution_m=1,
        meter=meter,
        replay=proof,
        counts=counts,
        rows=rows,
    )
    rt.save(OUT, report)
    for p, d in [(PLAN, plan), (CARDS, {r["id"]: card(r) for r in rows})]:
        p.write_text(json.dumps(d, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print(counts)


if __name__ == "__main__":
    command, folder = sys.argv[1:]
    work = Path(folder)
    work.mkdir(exist_ok=True)
    if command in ("collect", "recheck"):
        collect(work, command == "recheck")
    elif command == "tiger":
        tiger(work)
    elif command == "replay":
        process(work)
        context(work)
        publish(work)
    else:
        raise ValueError(command)
