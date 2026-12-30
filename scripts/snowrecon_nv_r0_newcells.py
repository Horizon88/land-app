"""Replay northern Elko using only #288's already accepted R0 floors."""

import hashlib
import json
import re
import shutil
import tempfile
from collections import Counter
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import numpy as np
import rasterio
import requests
import shapely as sh
from pyproj import Geod

import snowrecon_mtidwy_assemblies as asm
import snowrecon_nv_sweep as nv

ROOT = Path(__file__).resolve().parents[1]
REFIT = ROOT / "data/snowrecon_us_awdb_manual.json"
CELLS = (331, 346)
GIB = 2**30


def selected():
    evidence = json.loads(REFIT.read_bytes())
    if not evidence["accepted"] or evidence["rule"] != "R0":
        raise ValueError("Western R0 controls required")
    rows = {}
    for c in evidence["nevada"]["cells"]:
        key = c["cell"]
        if key not in CELLS:
            continue
        if key not in evidence["nevada"]["newly_qualified"]:
            raise ValueError("Unqualified cell")
        rows[key] = dict(cell=key, lat=c["lat"], lon=c["lon"], **c["after"])
    if set(rows) != set(CELLS):
        raise ValueError("Missing Nevada evidence")
    return rows


def disk():
    return shutil.disk_usage(ROOT).free


def measure(r, z, grid):
    if not np.isfinite(z).all():
        raise ValueError("Incomplete DEM")
    threshold = r["floor_m"] + nv.us.CFG["minimum_vertical_m"]
    counts = (z.astype("float64") >= threshold).sum(axis=1)
    geod = Geod(ellps="WGS84")
    area = 0
    for y in np.flatnonzero(counts):
        l, t = grid * (0, y)
        x, b = grid * (1, y + 1)
        area += counts[y] * abs(
            geod.polygon_area_perimeter([l, x, x, l], [t, t, b, b])[0]
        )
    return dict(
        cell=r["cell"],
        bounds=nv.sweep.bounds(r),
        floor_m=r["floor_m"],
        se_m=r["se_m"],
        threshold_m=threshold,
        dem_max_m=float(z.max()),
        high_pixels=int(counts.sum()),
        high_area_m2=area,
    )


def classify(features, public, tribes, land, stats):
    """Measure whole-lot conflicts, including all parts of multipart records."""
    audit = []
    keys = Counter(str(f["properties"]["APN"] or "") for f in features)
    for f in features:
        if set(f["properties"]) != set(nv.FIELDS.split(",")):
            raise ValueError("Unexpected parcel fields")
        key = str(f["properties"]["APN"] or "")
        stats["records"] += 1
        if (
            not re.fullmatch(r"[A-Z0-9-]{4,20}", key)
            or keys[key] != 1
            or not f["geometry"]
        ):
            raise ValueError("Ambiguous parcel")
        g = sh.geometry.shape(f["geometry"])
        # As in #233, swan.project makes the projected polygon valid.
        p = nv.swan.project(g)
        if p.is_empty or p.area <= 0 or not land.covers(sh.make_valid(g)):
            raise ValueError("Incomplete cadastral geometry")
        stats["screened"] += 1
        occupied = sh.union_all(public.geometries[public.query(p)])
        overlap = p.intersection(occupied).area
        if len(tribes.query(p, predicate="intersects")):
            reason = "tribal"
        elif overlap > 0:
            reason = "public"
        else:
            reason = "private"
            stats["in_mask"] += 1
        stats[reason] += 1
        audit.append(
            dict(
                apn=key,
                geometry_type=g.geom_type,
                repaired=not g.is_valid,
                area_m2=p.area,
                public_overlap_m2=overlap,
                exclusion=reason,
            )
        )
    return sorted(audit, key=lambda r: r["apn"])


def connected(keys, mode, lots):
    cap = {"single": 1, "high_point": asm.MAX_PARTS, "return_directed": 8}[mode]
    return (
        0 < len(keys) <= cap
        and set(keys) <= lots.keys()
        and asm.connected(keys, asm.connections(keys, lots))
    )


LIMIT = 500 * 2**20


class Meter:
    def __init__(self):
        self.used = 0
        self.scratch = 2**20
        self.log = []
        self.tiles = {}
        self.check("preflight")

    def check(self, step, scratch=None):
        if scratch is None:
            scratch = self.scratch
        free = disk()
        if free < 5 * GIB or self.used + scratch > LIMIT:
            raise SystemExit("Disk or download guard")
        self.log.append(
            dict(step=step, free=free, downloads=self.used, scratch=scratch)
        )

    def charge(self, n):
        if disk() < 5 * GIB or self.used + n + self.scratch > LIMIT:
            raise RuntimeError("Disk or download guard")
        self.used += n


# Adapted from the 1 m lidar gateway. Only public 1/3 arcsecond COGs are allowed.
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
                    entry = m.tiles[url]
                    entry["bytes"] += hi - lo + 1
                    entry["requests"] += 1
                    if entry["bytes"] >= sizes[url]:
                        raise ValueError("Cumulative tile limit")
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
                        m.tiles.setdefault(
                            url, dict(size=sizes[url], bytes=0, requests=0)
                        )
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
            ) as exc:
                errors.append(exc)
                self.send_error(503)

    def register(url):
        if not url.startswith(
            "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/current/"
        ) or not url.endswith(".tif"):
            raise ValueError(url)
        key = "/" + hashlib.sha256(url.encode()).hexdigest() + ".tif"
        urls[key] = url
        return "/vsicurl/http://127.0.0.1:" + str(server.server_port) + key

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with rasterio.Env(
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


def window(row, meter):
    x, y, X, Y = nv.sweep.bounds(row)
    z = np.full((round((Y - y) * 10800), round((X - x) * 10800)), np.nan, "float32")
    grid = rasterio.transform.from_bounds(x, y, X, Y, z.shape[1], z.shape[0])
    for key in nv.sweep.sources(row):
        url = f"{nv.TNM}/{key}/USGS_13_{key}.tif"
        north, west = map(int, key[1:].split("w"))
        l, b, r, t = max(x, -west), max(y, north - 1), min(X, 1 - west), min(Y, north)
        with gateway(meter) as register, rasterio.open(register(url)) as src:
            info = meter.tiles[url]
            info["cog"] = src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG"
            if not info["cog"]:
                raise ValueError("non_cog_tile")
            if src.crs.to_epsg() not in (4269, 4326) or not np.allclose(
                src.res, [1 / 10800] * 2
            ):
                raise ValueError("Unexpected 3DEP grid")
            w = src.window(l, b, r, t).round_lengths()
            tile = src.read(1, window=w, masked=True).filled(np.nan)
            col, top = round((l - x) * 10800), round((Y - t) * 10800)
            z[top : top + tile.shape[0], col : col + tile.shape[1]] = tile
        meter.check(f"{row['cell']} {key}")
    return z, grid


def query(params, meter):
    """Meter parcel responses, including count and ID lookups."""
    if params.get("outFields", nv.FIELDS) != "APN,Acres,County,PIN":
        raise ValueError("Unexpected fields")
    meter.check("parcel request", meter.scratch)
    body = bytearray()
    with requests.post(
        nv.SERVICE + "/query",
        data=params,
        timeout=90,
        stream=True,
        allow_redirects=False,
        headers={"Accept-Encoding": "identity"},
    ) as response:
        response.raise_for_status()
        if (
            int(response.headers.get("Content-Length", 0))
            > LIMIT - meter.used - meter.scratch
        ):
            raise RuntimeError("Parcel payload exceeds budget")
        blocks = response.iter_content(16384)
        while True:
            if LIMIT - meter.used - meter.scratch < 16384:
                raise RuntimeError("Parcel read exceeds budget")
            block = next(blocks, None)
            if block is None:
                break
            meter.charge(len(block))
            body.extend(block)
    data = json.loads(body)
    if "error" in data or data.get("exceededTransferLimit"):
        raise ValueError("Parcel query failed or truncated")
    return data


def parcels(mask, info, meter):
    from zlib import decompress
    from affine import Affine

    pixels = (
        np.unpackbits(
            np.frombuffer(decompress(mask), dtype=np.uint8),
            count=int(np.prod(info["shape"])),
        )
        .reshape(info["shape"])
        .astype(bool)
    )
    features = {}
    counts = []
    for geom in nv.sweep.batches(pixels, Affine(*info["affine"])):
        args = dict(
            geometryType="esriGeometryPolygon",
            geometry=geom,
            inSR=4326,
            outSR=4326,
            where="1=1",
            f="json",
        )
        n = query(dict(args, returnCountOnly="true"), meter)["count"]
        keys = sorted(query(dict(args, returnIdsOnly="true"), meter)["objectIds"] or [])
        if len(keys) != n or len(set(keys)) != n:
            raise ValueError("Count mismatch")
        counts.append(n)
        for j in range(0, n, 500):
            chunk = keys[j : j + 500]
            page = query(
                dict(
                    objectIds=",".join(map(str, chunk)),
                    outSR=4326,
                    f="geojson",
                    outFields=nv.FIELDS,
                    geometryPrecision=8,
                ),
                meter,
            )
            if len(page["features"]) != len(chunk):
                raise ValueError("Incomplete batch")
            for f in page["features"]:
                if set(f["properties"]) != set(nv.FIELDS.split(",")):
                    raise ValueError("Unexpected parcel fields")
                item = dict(properties=f["properties"], geometry=f["geometry"])
                features[json.dumps(item, sort_keys=True)] = item
    return counts, list(features.values())


OUT = nv.OUT / "r0-newcells"
NOTE = "R0 floor from #288 manual NRCS validation"


def previous():
    prior, ruby = nv.existing()
    for name in ("nv-sweep", "nvca-assemblies"):
        for r in json.loads((nv.OUT.parent / name / "index.json").read_bytes())["rows"]:
            for k in r["parcel"].split("+"):
                prior[k.strip()].add(r["snowrecon_id"])
    for r in json.loads((ROOT / "data/snowrecon_us_nv_shadow.json").read_bytes())[
        "rows"
    ]:
        if r["county"].lower() == "elko":
            for k in r["parcels"]:
                prior[k].add("nv-shadow/" + "+".join(r["parcels"]))
    return prior, ruby


def inspect_cell(row, meter):
    i = row["cell"]
    counts = nv.c.counts()
    z, grid = window(row, meter)
    result = dict(
        **measure(row, z, grid),
        counts=counts,
        passes=0,
        distinct_pass_sites=0,
        new_sites=0,
        max_vertical_above_floor_m=None,
        batches=[],
        parcels=[],
        also_in={},
    )
    if not result["high_pixels"]:
        result.update(status="no_high_ground", binding_gates={"high_ground": 1})
        return result
    for local in ("truckee/NV.zip", nv.swan.TRIBES, "tl_2025_us_county.zip"):
        if not (nv.mt.CACHE / local).is_file():
            raise FileNotFoundError(local)
    public, _, tribes = nv.exclusions()
    land = nv.state()
    # Reserve the maximum packed mask size before #233 writes a temporary file.
    meter.check("before mask", z.size // 8 + 65536)
    with tempfile.TemporaryDirectory(dir=ROOT) as folder, patch.object(
        nv, "OUT", Path(folder)
    ):
        info = nv.mask(row, z.astype("float64"), grid, land, public, tribes)
        path = Path(folder) / "masks" / f"{i}.bin"
        meter.check("mask", path.stat().st_size)
        mask = path.read_bytes()
    del z
    if info["high"] != result["high_pixels"]:
        raise ValueError("Mask coverage mismatch")
    result["mask"] = info
    batches, features = parcels(mask, info, meter)
    meter.check("parcel batches")
    result["batches"] = batches
    result["parcels"] = classify(features, public, tribes, land, counts)
    prior, ruby = previous()
    for f in features:
        key = f["properties"]["APN"]
        g = sh.make_valid(sh.geometry.shape(f["geometry"]))
        matches = prior.get(key, set()) | {
            k for k, p in ruby.items() if p.intersection(g).area > g.area * 0.01
        }
        if matches:
            result["also_in"][key] = sorted(matches)
    if counts["private"]:
        # This replay ends at the last observed gate. Never silently drop new inventory.
        raise ValueError(
            "Changed inventory requires private-lot assembly and route evaluation"
        )
    result.update(
        status="no_private_lots",
        binding_gates={k: counts[k] for k in ("public", "tribal") if counts[k]},
    )
    return result


def run(meter=None):
    m = meter or Meter()
    cells = []
    for row in selected().values():
        result = inspect_cell(row, m)
        m.check(str(row["cell"]) + " complete")
        cells.append(result)
        print(result["cell"], result["status"], m.used, flush=True)
    publish(cells, m)


def publish(cells, m):
    if [row["cell"] for row in cells] != list(CELLS) or any(
        row["counts"]["private"] for row in cells
    ):
        raise ValueError("Review changed coverage before publication")
    OUT.mkdir(exist_ok=True)

    def save(path, value):
        path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")

    for row in cells:
        row["counts"].pop("above_floor", None)
        row["terrain_ceiling_above_floor_m"] = max(0, row["dem_max_m"] - row["floor_m"])
    m.check("publish")
    summary = (
        "Northern Elko · R0 floor from #288 manual NRCS validation. Two additional cells add no plots. "
        + " ".join(
            f"Cell {c['cell']} "
            + (
                "has no terrain 150 m above the floor."
                if not c["high_pixels"]
                else f"has {c['counts']['records']} parcel records and no eligible private lots."
            )
            for c in cells
        )
    )
    save(
        OUT / "plan.json",
        dict(cells=CELLS, rule="R0", status="complete", pending=[], floor_source=NOTE),
    )
    save(
        OUT / "sources.json",
        dict(
            floor="data/snowrecon_us_awdb_manual.json",
            sha256=nv.us.file_digest(REFIT),
            service=nv.SERVICE,
            fields=nv.FIELDS.split(","),
            geometry=True,
            terrain="USGS 3DEP 1/3 arcsecond COG windows only",
            land="PAD-US 4.0 Nevada fee, all non-PVT classes",
            tribal="TIGER 2025 AIANNH",
            area_crs=nv.mt.CRS,
            land_sha256=nv.us.file_digest(nv.mt.CACHE / "truckee/NV.zip"),
            tribal_sha256=nv.us.file_digest(nv.mt.CACHE / nv.swan.TRIBES),
        ),
    )
    save(
        OUT / "report.json",
        dict(
            summary=summary,
            rule="R0",
            floor_source=NOTE,
            cells=cells,
            method="Area uses WGS84 pixel footprints. Parcel conflicts use whole projected lots after geometry repair. Any positive public overlap excludes a lot. Null route vertical means no route was evaluated.",
            meter=dict(
                limit=LIMIT,
                checkpoints=m.log,
                tiles=m.tiles,
                peak_bytes=max(r["downloads"] + r["scratch"] for r in m.log),
                note="Cumulative range bytes include preliminary measurement and mask reads. Scratch is reserved conservatively for temporary files.",
            ),
        ),
    )
    save(
        OUT.with_suffix(".json"),
        dict(
            rows=[],
            rejected=[],
            notice=summary,
            report="snowrecon_us/nv-sweep/r0-newcells/report.json",
        ),
    )


if __name__ == "__main__":
    run()
