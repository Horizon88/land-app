"""Read-only audit of published sites. Run with #291 available in local git."""

import hashlib
import importlib.util
import json
import math
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import numpy as np
import rasterio as rio
import requests
import shapely as sh
import snowrecon_r2_lever as lever
import snowrecon_terrain as terrain
import snowrecon_us_gates as us
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import breadth_first_order
from shapely.ops import transform

ROOT = us.ROOT
OUT = ROOT / "data/snowrecon_us_lidar_audit_idwanv.json"
PLAN = OUT.with_suffix(".plan.json")
CARDS = ROOT / "docs/snowrecon_us/lidar-idwanv.json"
PIN = "29a51be8b564b5f542be8024236e698ab375f2a8"
LIMIT = 2**30
CAP = 40


@lru_cache(None)
def routes():
    # Use the shared implementation even while PR 291 is outside main.
    name = "scripts/snowrecon_r2_route_detail.py"
    path = ROOT / name
    data = (
        path.read_bytes()
        if path.exists()
        else subprocess.check_output(["git", "show", PIN + ":" + name], cwd=ROOT)
    )
    if (
        hashlib.sha256(data).hexdigest()
        != "60998646904243b9b66d61279b781ad18b48d962f5c257b05b53756541fd0703"
    ):
        raise ValueError("Review route implementation change")
    with tempfile.TemporaryDirectory() as folder:
        src = Path(folder) / path.name
        src.write_bytes(data)
        spec = importlib.util.spec_from_file_location(path.stem, src)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


def lots(r):
    return sorted({x.strip() for x in r["parcel"].split("+")})


def selection(by_tier=False):
    groups = []
    for p in lever.deck_files():
        d = lever.load(p)
        for r in d.get("rows", []) if isinstance(d, dict) else []:
            state = r.get("area", "")[-2:]
            if state not in ("NV", "ID", "WA") or r.get("tier") not in (
                "pass",
                "discretion",
            ):
                continue
            r = dict(r, state=state, source=str(p.relative_to(ROOT)))
            related = [
                g
                for g in groups
                if g[0]["state"] == state
                and (not by_tier or g[0]["tier"] == r["tier"])
                and any(set(lots(x)).intersection(lots(r)) for x in g)
            ]
            for g in related:
                groups.remove(g)
            groups.append([r] + [x for g in related for x in g])

    def key(r):
        return (
            len(lots(r)),
            r["state"] == "ID",
            r["tier"] != "discretion",
            r["snowrecon_id"],
        )

    return sorted(
        [
            dict(min(g, key=key), members=sorted(x["snowrecon_id"] for x in g))
            for g in groups
        ],
        key=key,
    )


class Budget(Exception):
    pass


class Meter:
    def __init__(self):
        self.used = 0
        self.start = self.low = shutil.disk_usage(ROOT).free
        if self.start < 4.5 * 2**30:
            raise RuntimeError("preflight")

    def charge(self, n):
        self.low = min(self.low, shutil.disk_usage(ROOT).free)
        if self.low <= 4 * 2**30:
            raise RuntimeError("disk guard")
        if self.used + n > LIMIT:
            raise Budget
        self.used += n


def catalog(r, m):
    _epsg, p, inv = routes().project(r)
    bounds = transform(inv, p.buffer(500).envelope).bounds
    params = {
        "bbox": ",".join(map(str, bounds)),
        "datasets": "Digital Elevation Model (DEM) 1 meter",
        "max": 500,
        "outputFormat": "JSON",
    }
    m.charge(0)
    if LIMIT - m.used < 16384:
        raise Budget
    with requests.get(
        routes().TNM,
        params=params,
        timeout=40,
        stream=True,
        headers={"Accept-Encoding": "identity"},
    ) as res:
        res.raise_for_status()
        body = bytearray()
        for block in res.iter_content(16384):
            m.charge(len(block))
            body.extend(block)
            if LIMIT - m.used < 16384:
                raise Budget
    data = json.loads(body)
    if data["total"] != len(data["items"]):
        raise ValueError("incomplete catalog")
    return list(dict.fromkeys(a["downloadURL"] for a in data["items"]))


@contextmanager
def gateway(m):
    """Serialize GDAL range reads through a byte gate. Never forward an unbounded GET."""
    session = requests.Session()
    urls = {}
    errors = []
    sizes = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_HEAD(self):
            self.forward(True)

        def do_GET(self):
            self.forward(False)

        def forward(self, head):
            if self.path not in urls or errors:
                self.send_error(404)
                return
            url = urls[self.path]
            try:
                hdr = {"Accept-Encoding": "identity"}
                m.charge(0)
                if not head:
                    lo, hi = map(
                        int,
                        re.fullmatch(
                            r"bytes=(\d+)-(\d+)", self.headers["Range"]
                        ).groups(),
                    )
                    if not 0 <= lo <= hi < sizes[url] or hi - lo + 1 >= sizes[url]:
                        raise ValueError("Refusing a full or invalid range")
                    m.charge(hi - lo + 1)
                    hdr["Range"] = self.headers["Range"]
                with session.request(
                    self.command,
                    url,
                    headers=hdr,
                    stream=True,
                    timeout=45,
                    allow_redirects=False,
                ) as res:
                    if res.status_code != (200 if head else 206):
                        raise OSError((url, res.status_code))
                    if head:
                        sizes[url] = int(res.headers["Content-Length"])
                    else:
                        size = int(res.headers["Content-Range"].split("/")[-1])
                        if (
                            hi - lo + 1 >= size
                            or res.headers["Content-Range"] != f"bytes {lo}-{hi}/{size}"
                            or int(res.headers["Content-Length"]) != hi - lo + 1
                        ):
                            raise ValueError("invalid range " + url)
                    self.send_response(res.status_code)
                    for key in (
                        "Content-Length",
                        "Content-Range",
                        "Accept-Ranges",
                        "Last-Modified",
                    ):
                        if key in res.headers:
                            self.send_header(key, res.headers[key])
                    self.end_headers()
                    if not head:
                        self.wfile.write(res.content)
            except (
                OSError,
                KeyError,
                ValueError,
                AttributeError,
                TypeError,
                RuntimeError,
                Budget,
            ) as exc:
                errors.append(exc)
                self.send_error(503)

    def register(url):
        if not url.startswith(
            ("https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/",
             "https://rockyweb.usgs.gov/vdelivery/Datasets/Staged/Elevation/1m/")
        ) or not url.endswith(".tif"):
            raise ValueError(url)
        key = "/" + hashlib.sha256(url.encode()).hexdigest() + ".tif"
        urls[key] = url
        return "/vsicurl/http://127.0.0.1:" + str(server.server_port) + key

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with rio.Env(
                GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                GDAL_HTTP_MULTIRANGE="SERIAL",
                GDAL_HTTP_MAX_RETRY="0",
                GDAL_HTTP_TIMEOUT="60",
            ):
                yield register
        finally:
            session.close()
            server.shutdown()
            worker.join()
            if errors:
                raise errors[0]


def windowable(src):
    """Permit range reads of tiled GeoTIFFs even without a COG layout tag."""
    return src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG" or (
        src.driver == "GTiff" and src.is_tiled
    )


def _read_tiled(path, win):
    with rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MULTIRANGE="SERIAL",
                 GDAL_HTTP_TIMEOUT="60"), rio.open(path) as src:
        pixels = src.read(1, window=win, masked=True)
        return pixels.filled(np.nan), dict(overviews=src.overviews(1), valid_1m=int(pixels.count()),
                                          total_1m=int(pixels.size), nodata=src.nodata)


def read_window(src, win, evidence=None):
    if not windowable(src) or (win.width >= src.width and win.height >= src.height):
        raise ValueError("Expected a partial window on a tiled raster")
    if src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG":
        return src.read(1, window=win, masked=True).filled(np.nan)
    # GDAL may hold the GIL while scanning non-COG mask directories. Keep
    # the metered range server responsive in the parent during that scan.
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context

    with ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn")) as pool:
        raw, detail = pool.submit(_read_tiled, src.name, win).result()
    if evidence is not None:
        evidence.update(detail)
    return raw


def surface(r, urls, register, info, *, buffer_m=500, private_only=False):
    epsg, p, _inv = routes().project(r)
    x, y, X, Y = [
        (math.floor if i < 2 else math.ceil)(v / 3) * 3
        for i, v in enumerate(p.buffer(buffer_m).bounds)
    ]
    t = rio.transform.from_origin(x, Y, 3, 3)
    z = np.full(((Y - y) // 3, (X - x) // 3), np.nan, dtype="float32")
    info.update(epsg=epsg, bounds=[x, y, X, Y], tiles=[])
    crop = (
        rio.windows.from_bounds(*p.buffer(15).bounds, t).round_offsets().round_lengths()
    )
    for url in urls:
        with rio.open(register(url)) as src:
            bounds = rio.warp.transform_bounds(epsg, src.crs, x, y, X, Y)
            if not sh.box(*bounds).intersects(sh.box(*src.bounds)):
                continue
            win = src.window(*bounds).intersection(
                rio.windows.Window(0, 0, src.width, src.height)
            )
            win = win.round_lengths()
            tile = {
                "url": url,
                "bounds": list(src.window_bounds(win)),
                "crs": str(src.crs),
                "cog": src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG",
            }
            info["tiles"].append(tile)
            if not windowable(src):
                if private_only:
                    info.setdefault("skipped_non_cog", []).append(info["tiles"].pop())
                    continue
                return "non-COG"
            if any(abs(v - 1) > 0.01 for v in src.res):
                raise ValueError("resolution")
            raw = read_window(src, win)
            tmp = np.full_like(z, np.nan)
            reproject(
                raw,
                tmp,
                src_transform=src.window_transform(win),
                src_crs=src.crs,
                dst_transform=t,
                dst_crs=epsg,
                src_nodata=np.nan,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
            np.copyto(z, tmp, where=np.isnan(z))
            if np.isfinite(z[crop.toslices()]).all():
                break
    z = z[crop.toslices()].copy()
    if not np.isfinite(z).all():
        if not private_only:
            return "incomplete coverage"
        # The private route calculation needs each in-polygon cell and its
        # gradient neighbours. Do not fill holes or extrapolate any heights.
        needed = geometry_mask([p.buffer(5)], z.shape, rio.windows.transform(crop, t), invert=True)
        if not np.isfinite(z[needed]).all():
            return "incomplete coverage" if info["tiles"] else "no usable COG"
        info["outside_nodata"] = True
    info["sha256"] = hashlib.sha256(z.astype("<f4").tobytes()).hexdigest()
    return z.astype(float), rio.windows.transform(crop, t)


def measure(r, z, t):
    rt = routes()
    _epsg, p, inv = rt.project(r)
    mask = geometry_mask([p], z.shape, t, invert=True)
    lo = int(np.where(mask, z, np.inf).argmin())
    hi = int(np.where(mask, z, -np.inf).argmax())
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    steep = mask & (slope > 35)
    run, sustained = terrain.steep_runs(z, steep, t.a)
    edges = rt.links(z, mask, p, t)
    line = rt.descent(edges, z, slope, r["floor_m"])
    ret = rt.describe(line, z, t, p, inv)
    base = line[-1] if line else lo
    crossed = (
        geometry_mask(
            [sh.LineString(rt.coords(t, line, z.shape))],
            z.shape,
            t,
            invert=True,
            all_touched=True,
        )
        & mask
        if line
        else np.zeros_like(mask)
    )

    def share(area):
        return 100 * float(steep[area].mean()) if area.any() else None

    def route(limit):
        path = rt.ascent(edges, z, base, hi, limit)
        return rt.describe(path, z, t, p, inv)

    cat, tracked = route(25), route(15)
    a, b, _, grade = edges
    ok = np.abs(grade) <= 25
    graph = csr_matrix(
        (np.ones(ok.sum(), dtype=np.uint8), (a[ok], b[ok])), shape=(z.size, z.size)
    )
    reach = np.zeros_like(mask)
    reach.flat[
        breadth_first_order(graph, base, directed=False, return_predecessors=False)
    ] = True
    above = us.above_floor((z, mask, slope, t.a**2), r)
    reachable = us.above_floor((z, reach, slope, t.a**2), r)
    drop = float(z.flat[hi] - z.flat[lo])
    vertical = ret["vertical_m"] if ret else 0.0

    gates = us.evaluate(
        dict(
            drop=drop,
            road_m=r["road_m"],
            steep_sustained=run >= terrain.SUSTAINED_M,
            return_15_25_m=vertical,
            transport=cat is not None,
            **above,
            models=us.capacity(
                reachable["ski_ac_above_floor"], above["vert_above_floor_m"]
            ),
        )
    )["gates"]
    return dict(
        relief_m=drop,
        return_m=vertical,
        steep_max_run_m=float(run),
        pct_35p_on=share(crossed),
        pct_35p_off=share(mask & ~crossed),
        sustained_on_return=bool(sustained[crossed].any()),
        return_line=ret,
        cat=cat,
        tracked=tracked,
        **above,
        reachable_ski_ac=reachable["ski_ac_above_floor"],
        days=gates["capacity"]["value"],
        gates=gates,
    )


def shared_replay(r, z, t, metrics):
    """Replay #291 on this exact window. Its R2-only verdict is discarded."""
    from unittest.mock import patch

    rt = routes()
    key = r["snowrecon_id"]
    # Adapt only the input schema expected by analyse(). No shadow decision is published.
    fixture = dict(
        r,
        parcels=lots(r),
        shadow_only=True,
        would_pass_if_R2="yes",
        profile_data={"terrain": {"steep_max_run_m": r["steep_max_run_m"]}},
        return_m=r["return_15_25_m"],
    )
    with (
        tempfile.TemporaryDirectory() as folder,
        patch.object(rt, "WORK", Path(folder)),
    ):
        (rt.WORK / (key + ".meta")).write_text("{}")
        np.savez(rt.WORK / (key + ".npz"), z=z, t=list(t)[:6], info="{}")
        out = rt.analyse(fixture)
    fields = [
        "return_line",
        "cat",
        "tracked",
        "steep_max_run_m",
        "relief_m",
        "vert_above_floor_m",
        "ski_ac_above_floor",
    ]
    reference = {k: out[k] for k in fields}
    if json.dumps(reference) != json.dumps({k: metrics[k] for k in fields}):
        raise ValueError("Route replay disagreement")
    return {
        "id": key,
        "fields": fields,
        "sha256": hashlib.sha256(json.dumps(reference).encode()).hexdigest(),
    }


def audit():
    sites = selection()
    m = Meter()
    rows = []
    replay = None
    try:
        with gateway(m) as reg:
            for r in sites[:CAP]:
                info = {}
                surface_data = surface(r, catalog(r, m), reg, info)
                row = (
                    {"reason": surface_data}
                    if isinstance(surface_data, str)
                    else measure(r, *surface_data)
                )
                m.charge(0)
                if replay is None and "reason" not in row:
                    replay = shared_replay(r, *surface_data, row)
                rows.append({"id": r["snowrecon_id"], "dem": info, "metrics": row})
                print(
                    r["snowrecon_id"],
                    row.get("reason", row.get("return_m")),
                    m.used,
                    flush=True,
                )
    except Budget:
        print("Budget reached. Interrupted site deferred.")
    publish({"rows": rows, "meter": vars(m), "replay": replay})


def sierra(sites):
    from unittest.mock import patch

    import snowrecon_carson as carson

    snow = carson.snow
    with patch.object(snow, "fetch", lambda name, url: (snow.CACHE / name).read_text()):
        observations = carson.weather()
    anchor = snow.fit(
        lever.load(ROOT / "data/snowrecon_snowline.json")["regions"]["McCall"][
            "stations"
        ]
    )
    checks = {}
    for r in sites:
        if r["source"] == "docs/snowrecon_us/carson/index.json":
            fit = carson.floor_for((r["lat"], r["lon"]), observations, anchor)
            if fit["floor_m"] != r["floor_m"]:
                raise ValueError("Sierra calibration drift")
            checks[r["snowrecon_id"]] = {
                "floor_m": fit["floor_m"],
                "stations": fit["floor_stations"],
                "method": "carson.floor_for",
            }
    return checks


def classify(r, v):
    if "reason" in v:
        return "no_lidar"
    verdict = us.evaluate(
        {
            "drop": v["relief_m"],
            "road_m": r["road_m"],
            "steep_sustained": v["steep_max_run_m"] >= terrain.SUSTAINED_M,
            "return_15_25_m": v["return_m"],
            "transport": v["cat"] is not None,
            "vert_above_floor_m": v["vert_above_floor_m"],
            "ski_ac_above_floor": v["ski_ac_above_floor"],
            "models": us.capacity(v["reachable_ski_ac"], v["vert_above_floor_m"]),
        }
    )
    if verdict["gates"] != v["gates"]:
        raise ValueError("gate mismatch")
    return {"pass": "confirmed", "discretion": "weakened"}.get(
        verdict["tier"], "fails_on_lidar"
    )


def evidence(r, x):
    v = x["metrics"]
    if r["snowrecon_id"] != x["id"]:
        raise ValueError("site order changed")
    baseline = {
        "return_m": r["return_15_25_m"],
        "steep_max_run_m": r["steep_max_run_m"],
        "relief_m": r["drop"],
        "vert_above_floor_m": r["vert_above_snowline_m"],
        "days": r["calibration"]["models"]["private_tracked"]["days_without_refill"],
    }
    check = {"status": classify(r, v)}
    if "reason" in v:
        check["reason"] = v["reason"]
    else:
        check.update(
            return_margin_m=v["gates"]["intermediate"]["margin"],
            misses={k: g["margin"] for k, g in v["gates"].items() if not g["pass"]},
            delta={k: v[k] - old for k, old in baseline.items()},
        )
        if "steep" in check["misses"]:
            check["steep_margin_m"] = terrain.SUSTAINED_M - v["steep_max_run_m"]
    return dict(
        **x,
        baseline=baseline,
        lidar_check=check,
        road_m=r["road_m"],
        floor_m=r["floor_m"],
    )


def line(row):
    check = row["lidar_check"]
    if check["status"] == "no_lidar":
        return f"Lidar unavailable ({check['reason']}) · published terrain retained"
    v = row["metrics"]
    misses = []
    for k, margin in check["misses"].items():
        if k == "steep":
            misses.append(f"steep run {v['steep_max_run_m']:.1f} m")
        elif k == "transport":
            misses.append("no cat route")
        elif k == "capacity":
            misses.append(f"{-margin:.2f} days short")
        else:
            misses.append(f"{'return' if k == 'intermediate' else k} {-margin} m short")
    label = {
        "confirmed": "confirmed",
        "weakened": "within discretion",
        "fails_on_lidar": "fails on lidar",
    }[check["status"]]
    return " · ".join(
        [
            f"Lidar check (3 m grid) — {label}",
            f"return {v['return_m']} m",
            f"above floor {v['vert_above_floor_m']} m",
            *misses,
            "R0 unchanged",
        ]
    )


def manifest(sites):
    return [
        {
            "id": r["snowrecon_id"],
            "state": r["state"],
            "source": r["source"],
            "parcels": lots(r),
            "members": r["members"],
            "published": r["tier"],
            "passed_at_source": r["passed"],
        }
        for r in sites
    ]


def publish(data):
    sites = selection()
    rows = [evidence(r, x) for r, x in zip(sites, data["rows"])]
    measured = [r for r in rows if r["lidar_check"]["status"] != "no_lidar"]
    ranking = sorted(measured, key=lambda r: -r["lidar_check"]["return_margin_m"])
    report = {
        "diagnostic": True,
        "route_commit": PIN,
        "replay": data["replay"],
        "grid_m": 3,
        "buffer_m": 500,
        "meter": data["meter"],
        "counts": {
            status: sum(r["lidar_check"]["status"] == status for r in rows)
            for status in ("confirmed", "weakened", "fails_on_lidar", "no_lidar")
        },
        "ranked_by_return_margin": [
            {"id": r["id"], "margin_m": r["lidar_check"]["return_margin_m"]}
            for r in ranking
        ],
        "rows": rows,
    }
    plan = {
        "order": "Fewest lots, non-Idaho before Idaho, discretion before pass, then ID string",
        "per_tier_inventory": manifest(selection(by_tier=True)),
        "cap": CAP,
        "limit_bytes": LIMIT,
        "sites": manifest(sites),
        "deferred": [r["snowrecon_id"] for r in sites[len(rows) :]],
        "sierra_replay": sierra(sites),
    }
    for p, d in [
        (OUT, report),
        (PLAN, plan),
        (CARDS, {r["id"]: line(r) for r in rows}),
    ]:
        p.write_text(
            json.dumps(d, allow_nan=False, indent=None if p == OUT else 2) + "\n"
        )


if __name__ == "__main__":
    audit()
