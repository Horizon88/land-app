"""Diagnostic only. Reuse #291's route methods without modifying published tiers."""

import json, math, shutil, threading, re
from collections import Counter
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import rasterio as rio
from rasterio.warp import reproject, Resampling, transform_bounds
from rasterio.features import geometry_mask
from affine import Affine
import numpy as np
import requests
import time
from urllib3.exceptions import HTTPError
import snowrecon_r2_route_detail as route
from snowrecon_r2_lever import deck_files, sites
from snowrecon_us_gates import ROOT
from shapely.ops import transform
import shapely as sh

PIN = "29a51be8b564b5f542be8024236e698ab375f2a8"


WORK = Path("/tmp/sr210a")
OUT = ROOT / "data/snowrecon_us_lidar_audit_mtwy.json"
LIMIT = 2**30
LOCK = threading.Lock()


def guard():
    free = shutil.disk_usage(ROOT).free
    if free <= 4 * 2**30:
        raise RuntimeError("disk guard")
    return free


def selection():
    rows = []
    for path in deck_files():
        data = json.loads(path.read_bytes())
        if not isinstance(data, dict):
            continue
        for r in data.get("rows", []):
            if not isinstance(r, dict) or r.get("area", "")[-2:] not in ("MT", "WY"):
                continue
            if r.get("tier") not in ("pass", "discretion"):
                continue
            rows.append(
                dict(
                    r,
                    parcels=sorted(x.strip() for x in r["parcel"].split("+")),
                    source_file=str(path.relative_to(ROOT)),
                    rule="R0",
                )
            )
    result = []
    for tier in ("pass", "discretion"):
        pool = [r for r in rows if r["tier"] == tier]
        for component in sites([r["parcels"] for r in pool]):
            options = [r for r in pool if not set(component).isdisjoint(r["parcels"])]
            result.append(
                min(options, key=lambda r: (len(r["parcels"]), -r["return_15_25_m"], r["snowrecon_id"]))
            )
    held = {
        r["id"]: r
        for r in route.read(ROOT / "data/snowrecon_us_r2_route_detail.json")["rows"]
        if r["state"] == "MT" and r["shadow_verdict"] == "pass"
    }
    for r in route.read(ROOT / "docs/snowrecon_us/r2-shadow/mt.json")["rows"]:
        if r["snowrecon_id"] in held:
            result.append(
                dict(
                    r,
                    rule="R2",
                    tier="shadow_only",
                    source_file=PIN + ":docs/snowrecon_us/r2-shadow/mt.json",
                    return_15_25_m=r["return_m"],
                    steep_max_run_m=r["profile_data"]["terrain"]["steep_max_run_m"],
                    vert_above_snowline_m=r["vertical_m"],
                )
            )
    return sorted(result, key=lambda r: (len(r["parcels"]), r["snowrecon_id"]))


def reserve(n):
    with LOCK:
        meter = WORK / "bytes"
        count = int(meter.read_text()) if meter.exists() else 0
        if count + n > LIMIT:
            raise RuntimeError("download limit")
        meter.write_text(str(count + n))


def metadata(r):
    guard()
    file = WORK / (r["snowrecon_id"] + ".json")
    if file.exists():
        return
    epsg, p, inv = route.project(r)
    b = transform(inv, p.buffer(500).envelope).bounds
    with requests.get(
        route.TNM,
        params=dict(
            bbox=",".join(map(str, b)),
            datasets="Digital Elevation Model (DEM) 1 meter",
            max=500,
            outputFormat="JSON",
        ),
        timeout=60,
        stream=True,
        headers={"Accept-Encoding": "identity"},
    ) as resp:
        resp.raise_for_status()
        payload = bytearray()
        while True:
            reserve(16384)
            block = resp.raw.read(16384)
            payload.extend(block)
            if len(block) < 16384:
                break
        a = json.loads(payload)
    assert a["total"] == len(a["items"])
    urls = sorted({f["downloadURL"] for f in a["items"]})
    file.write_text(json.dumps(urls))
    print(file.stem, len(urls), flush=True)


class HostFailure(IOError):
    pass


def fetch_range(method, url, headers, count, expected):
    for attempt in range(4):
        guard()
        if count:
            reserve(count)
        try:
            with requests.request(
                method, url, headers=headers, stream=True, timeout=45, allow_redirects=False
            ) as response:
                if response.status_code != (206 if count else 200) or (
                    count and response.headers.get("Content-Range") != expected
                ):
                    raise IOError(f"unexpected HTTP response {response.status_code}")
                data = response.raw.read(count) if count else b""
                if len(data) != count:
                    raise IOError("short range")
                return response.headers, data
        except (OSError, HTTPError, requests.RequestException) as exc:
            if attempt == 3:
                raise HostFailure(url) from exc
            print("Retry", attempt + 1, url, type(exc).__name__, flush=True)
            time.sleep(2**attempt)


class Meter(BaseHTTPRequestHandler):
    """Loopback adapter. Only pinned TNM URLs and bounded, verified byte ranges."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.serve(False)

    def do_GET(self):
        self.serve(True)

    def serve(self, body):
        url = self.server.urls.get(self.path)
        if not url or self.server.failure:
            self.send_error(403)
            return
        try:
            guard()
            headers = {"Accept-Encoding": "identity"}
            if body:
                lo, hi = map(int, re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers["Range"]).groups())
                size = self.server.sizes[url]
                if not (0 <= lo <= hi < size and hi - lo + 1 < min(size, 16 * 2**20)):
                    raise ValueError("Unbounded or whole-tile read")
                headers["Range"] = self.headers["Range"]
            size_requested = hi - lo + 1 if body else 0
            response_headers, data = fetch_range(
                self.command, url, headers, size_requested, f"bytes {lo}-{hi}/{size}" if body else None
            )
            if not body:
                self.server.sizes[url] = int(response_headers["Content-Length"])
            self.send_response(206 if body else 200)
            for key in (
                "Content-Length",
                "Content-Range",
                "Accept-Ranges",
                "Last-Modified",
                "Content-Type",
            ):
                if key in response_headers:
                    self.send_header(key, response_headers[key])
            self.end_headers()
            if body:
                self.wfile.write(data)
        except Exception as exc:
            self.server.failure = exc
            print(self.server.failure, flush=True)
            self.send_error(502)


def window(r, server):
    epsg, p, inv = route.project(r)
    x, y, X, Y = [
        (math.floor(v / 3) if i < 2 else math.ceil(v / 3)) * 3
        for i, v in enumerate(p.buffer(500).bounds)
    ]
    grid = Affine(3, 0, x, 0, -3, Y)
    z = np.full(((Y - y) // 3, (X - x) // 3), np.nan, np.float32)
    needed = geometry_mask([p.buffer(6)], z.shape, grid, invert=True)
    urls = json.loads((WORK / (r["snowrecon_id"] + ".json")).read_text())
    info = dict(epsg=epsg, bounds=[x, y, X, Y], grid_m=3, source_m=1, products=urls, windows=[])
    server.info = info
    for url in reversed(urls):
        assert url.startswith("https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/")
        path = "/" + url.split("amazonaws.com/")[1]
        server.urls[path] = url
        with rio.open(f"/vsicurl/http://127.0.0.1:{server.server_port}" + path) as src:
            rec = dict(url=url, cog=src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG")
            info["windows"].append(rec)
            if not rec["cog"]:
                info["reason"] = "non-COG"
                return info, None
            bounds = transform_bounds(epsg, src.crs, x, y, X, Y)
            if not sh.box(*bounds).intersects(sh.box(*src.bounds)):
                continue
            w = src.window(*bounds)
            a, b = max(0, math.floor(w.col_off)), max(0, math.floor(w.row_off))
            c, d = min(src.width, math.ceil(w.col_off + w.width)), min(
                src.height, math.ceil(w.row_off + w.height)
            )
            if c <= a or d <= b:
                continue
            win = rio.windows.Window(a, b, c - a, d - b)
            assert win.width * win.height < src.width * src.height
            rec.update(window=[a, b, c - a, d - b], crs=str(src.crs))
            raw = src.read(1, window=win, masked=True).filled(np.nan)
            layer = np.full_like(z, np.nan)
            reproject(
                raw,
                layer,
                src_transform=src.window_transform(win),
                src_crs=src.crs,
                src_nodata=np.nan,
                dst_transform=grid,
                dst_crs=epsg,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
            np.copyto(z, layer, where=np.isnan(z))
        if np.isfinite(z[needed]).all():
            return info, (z.astype(float), grid)
    info["reason"] = "incomplete coverage" if urls else "no TNM products"
    return info, None


def process(rows):
    with ThreadingHTTPServer(("127.0.0.1", 0), Meter) as server, rio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_MULTIRANGE="YES",
        GDAL_HTTP_MAX_RETRY="0",
        GDAL_HTTP_MULTIPLEX="NO",
        GDAL_CACHEMAX=64000000,
    ):
        server.urls, server.sizes, server.failure = {}, {}, None
        threading.Thread(target=server.serve_forever, daemon=True).start()

        def job(r):
            file = WORK / (r["snowrecon_id"] + ".result")
            if file.exists():
                return
            print(r["snowrecon_id"], guard(), (WORK / "bytes").read_text(), flush=True)
            server.failure = None
            try:
                info, grid = window(r, server)
            except rio.errors.RasterioIOError:
                if not server.failure:
                    raise
            if server.failure:
                if not isinstance(server.failure, HostFailure):
                    raise server.failure
                info, grid = server.info, None
                info.update(reason="host failed", failed_url=str(server.failure), attempts=4)
            guard()
            result = analyse(r, grid) if grid else dict(status="no_lidar")
            if grid and r["snowrecon_id"] == "R2-MT-43159405101010000":
                result["same_grid_regression"] = regression(r, grid, result)
            print(file.stem, result["status"], flush=True)
            route.save(file, dict(source=info, **result))

        for row in rows:
            job(row)


def regression(r, grid, result):
    """Feed the identical window to #291 without persisting rasters."""
    from unittest.mock import patch
    from contextlib import nullcontext

    z, t = grid
    arrays = dict(z=np.nan_to_num(z), t=t, info="{}")
    with patch.object(route, "guard"), patch.object(route, "read", return_value={}), patch.object(
        route.np, "load", return_value=nullcontext(arrays)
    ):
        old = route.analyse(r)
    for key in ("return_line", "cat", "tracked", "steep_max_run_m", "pct_35p"):
        assert old[key] == result[key], key
    assert old["vert_above_floor_m"] == result["vertical_m"]
    return dict(
        commit=PIN,
        return_m=old["return_line"]["vertical_m"],
        steep_m=old["steep_max_run_m"],
        vertical_m=old["vert_above_floor_m"],
    )


def road_link(r, p, t, z, mask, base, dist, parent, inv):
    import fiona
    from pyproj import Transformer

    epsg = route.project(r)[0]
    fwd = Transformer.from_crs(4326, epsg, always_xy=True).transform
    from snowrecon_mtid_gaps import counties

    lookup = counties("MT")
    keys = [lookup[county][0] for county in r["area"].split(", ")[:-1]]
    lines = []
    for key in keys:
        with fiona.open("zip://" + str(route.mt.CACHE / f"tl_2025_{key}_roads.zip")) as roads:
            lines.extend(
                transform(fwd, sh.geometry.shape(f.geometry))
                for f in roads.filter(bbox=transform(inv, p.envelope).bounds)
                if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
            )
    road = p.intersection(sh.union_all(lines))
    hit = (
        geometry_mask([road], z.shape, t, invert=True, all_touched=True)
        if not road.is_empty
        else np.zeros_like(mask)
    )
    candidates = np.flatnonzero(hit & mask & np.isfinite(dist.reshape(z.shape)))
    path = route.follow(parent, candidates[np.argmin(dist[candidates])])[::-1] if len(candidates) else []
    return dict(
        tiger_counties=keys,
        private_cat_connection=bool(path),
        distance_m=float(dist[path[-1]]) if path else None,
        route=route.describe(path, z, t, p, inv),
    )


def classify(result):
    return {
        "pass": "confirmed",
        "discretion": "weakened",
        "fail": "fails_on_lidar",
        "near": "fails_on_lidar",
    }[result["tier"]]


def analyse(r, grid):
    z, t = grid
    epsg, p, inv = route.project(r)
    mask = geometry_mask([p], z.shape, t, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    steep = mask & (slope > 35)
    run, sustained = route.terrain.steep_runs(z, steep, t.a)
    edges = route.links(z, mask, p, t)
    line = route.descent(edges, z, slope, r["floor_m"])
    ret = route.describe(line, z, t, p, inv)
    hi = int(np.where(mask, z, -np.inf).argmax())
    lo = int(np.where(mask, z, np.inf).argmin())
    base = line[-1] if line else lo
    cat = route.describe(route.ascent(edges, z, base, hi, 25), z, t, p, inv)
    tracked = route.describe(route.ascent(edges, z, base, hi, 15), z, t, p, inv)
    crossed = (
        geometry_mask(
            [sh.LineString(route.coords(t, line, z.shape))], z.shape, t, invert=True, all_touched=True
        )
        if line
        else np.zeros_like(mask)
    )
    a, b, length, grade = edges
    ok = np.abs(grade) <= 25
    graph = route.csr_matrix((length[ok], (a[ok], b[ok])), shape=(z.size, z.size))
    dist, parent = route.dijkstra(graph, indices=base, directed=False, return_predecessors=True)
    reachable = mask & np.isfinite(dist.reshape(z.shape))
    floor = dict(floor_m=r["floor_m"])
    above = route.us.above_floor((z, mask, slope, t.a**2), floor)
    accessible = route.us.above_floor((z, reachable, slope, t.a**2), floor)
    vertical = ret["vertical_m"] if ret else 0.0
    inputs = dict(
        drop=float(z.flat[hi] - z.flat[lo]),
        road_m=r["road_m"],
        steep_sustained=run >= route.terrain.SUSTAINED_M,
        return_15_25_m=vertical,
        transport=bool(cat),
        **above,
    )
    inputs["ski_ac_above_floor"] = accessible["ski_ac_above_floor"]
    inputs["models"] = route.us.capacity(inputs["ski_ac_above_floor"], accessible["vert_above_floor_m"])
    result = route.us.evaluate(inputs)
    gates = result["gates"]

    def share(m):
        return float(100 * steep[m].mean()) if m.any() else None

    return dict(
        status=classify(result),
        gates=gates,
        failed={k: g["margin"] for k, g in gates.items() if not g["pass"]},
        shortfall=result.get("shortfall"),
        return_line=ret,
        cat=cat,
        tracked=tracked,
        steep_max_run_m=run,
        pct_35p=share(mask),
        pct_35p_on_return=share(crossed & mask),
        pct_35p_off_return=share(mask & ~crossed),
        reachable_ac=accessible["ski_ac_above_floor"],
        reachable_vertical_m=accessible["vert_above_floor_m"],
        road_link=road_link(r, p, t, z, mask, base, dist, parent, inv) if r["rule"] == "R2" else None,
        vertical_m=above["vert_above_floor_m"],
        return_m=vertical,
        days=gates["capacity"]["value"],
        return_margin_m=gates["intermediate"]["margin"],
    )


def report(rows, interrupted=None):
    checked = []
    pending = []
    cards = {}
    for r in rows:
        key = r["snowrecon_id"]
        capacity = (
            r["days_without_refill"]
            if r["rule"] == "R2"
            else r["calibration"]["gates"]["capacity"]["value"]
        )
        baseline = dict(
            vertical_m=r["vert_above_snowline_m"],
            return_m=r["return_15_25_m"],
            steep_max_run_m=r["steep_max_run_m"],
            days=capacity,
        )
        item = dict(
            id=key,
            parcels=r["parcels"],
            area=r["area"],
            rule=r["rule"],
            file=r["source_file"],
            floor_m=r["floor_m"],
            baseline_10m=baseline,
        )
        file = WORK / (key + ".result")
        if not file.exists():
            pending.append(dict(item, products=json.loads((WORK / (key + ".json")).read_text())))
            continue
        check = json.loads(file.read_bytes())
        if check["status"] != "no_lidar":
            check["delta"] = {k: check[k] - v for k, v in baseline.items() if v is not None}
        checked.append(dict(item, lidar_check=check))
        cards[key] = {
            k: check.get(k)
            for k in (
                "status",
                "vertical_m",
                "return_m",
                "return_margin_m",
                "days",
                "failed",
                "shortfall",
            )
        }
        cards[key]["reason"] = check["source"].get("reason")
        cards[key]["road"] = (
            check["road_link"]["private_cat_connection"] if check.get("road_link") else None
        )
    assert not pending or interrupted
    ranked = sorted(
        (
            dict(id=r["id"], margin_m=r["lidar_check"]["return_margin_m"])
            for r in checked
            if "return_margin_m" in r["lidar_check"]
        ),
        key=lambda v: -v["margin_m"],
    )
    counts = Counter(r["lidar_check"]["status"] for r in checked)
    audit = dict(
        diagnostic=True,
        method_commit=PIN,
        interrupted=interrupted,
        summary=dict(
            selected=len(rows),
            checked=len(checked),
            pending=len(pending),
            counts={k: counts[k] for k in ("confirmed", "weakened", "fails_on_lidar", "no_lidar")},
            ranked_by_return=ranked,
        ),
        download_bytes_reserved=int((WORK / "bytes").read_text()),
        limit_bytes=LIMIT,
        disk=dict(preflight_bytes=int((WORK / "preflight").read_text()), after_bytes=guard()),
        rows=checked,
        pending=pending,
    )
    route.save(OUT, audit)
    route.save(ROOT / "docs/snowrecon_us/lidar-mtwy.json", cards)
    print(audit["summary"]["counts"])


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True)
    if not (WORK / "preflight").exists():
        free = guard()
        if OUT.exists():
            free = json.loads(OUT.read_bytes())["disk"]["preflight_bytes"]
        if free < 5 * 2**30:
            raise RuntimeError("preflight below 5 GiB")
        (WORK / "preflight").write_text(str(free))
    # Preserve the meter and completed windows after scratch cleanup.
    if OUT.exists() and not (WORK / "bytes").exists():
        prior = json.loads(OUT.read_bytes())
        (WORK / "bytes").write_text(str(prior["download_bytes_reserved"]))
        for row in prior["rows"]:
            route.save(WORK / (row["id"] + ".result"), row["lidar_check"])
            route.save(WORK / (row["id"] + ".json"), row["lidar_check"]["source"]["products"])
        for row in prior["pending"]:
            route.save(WORK / (row["id"] + ".json"), row["products"])
    rows = selection()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(metadata, rows))
    try:
        process(rows)
    except Exception as exc:
        report(rows, str(exc))
        raise
    report(rows)
