"""Run 103. Offline envelope sensitivity, never plot admission.

Run with the local MOJ environment and SNOWRECON_MODEL, SNOWRECON_V2_PYTHON
and (if needed) SNOWRECON_RANK_PYTHONPATH for the trusted V2 installation.
"""

from collections import defaultdict
from contextlib import contextmanager, ExitStack
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
from unittest.mock import patch

import numpy as np
import shapely as sh

import snowrecon_capacity_frontier as cap
from snowrecon_capacity_frontier import b, bst, inputs, rank, digest
import snowrecon_resorts as views

LIMIT = 3 * 2**29
MOJ = "scripts/snowrecon_moj2026.json"
SOURCES = (inputs.RESUME, inputs.WHOLELOT, inputs.CURRENT_CARDS, inputs.NISEKO_SEARCH, inputs.FRINGE)


def require(test, reason):
    if not test:
        raise ValueError(reason)


def guard(size=0):
    require(shutil.disk_usage("/").free >= 2**31, "less than 2 GiB free")
    require(size <= LIMIT, "scratch exceeds 1.5 GiB")


@contextmanager
def offline():
    def deny(*args, **kwargs):
        raise RuntimeError("Run 103 is offline")

    with ExitStack() as stack:
        for obj, key in [
            (socket.socket, "connect"),
            (socket.socket, "connect_ex"),
            (socket.socket, "sendto"),
            (socket, "getaddrinfo"),
            (socket, "create_connection"),
            (subprocess, "Popen"),
            (os, "system"),
        ]:
            stack.enter_context(patch.object(obj, key, deny))
        yield


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def sources():
    rows = {}
    for path in SOURCES:
        d = inputs.cached_payload(path)
        if path == inputs.WHOLELOT:
            (r,) = [
                r
                for r in d["records"]
                if r.get("source") == "Run 78 base 33" and r["tier"] == "discretion"
            ]
            items = [
                dict(
                    r,
                    id=r["fingerprint"],
                    lane="base",
                    low=r["point"],
                    natural=True,
                    map=dict(parcels=[dict(geometry=d["map_lots"][p["fingerprint"]]) for p in r["lots"]]),
                )
            ]
        elif path == inputs.CURRENT_CARDS:
            items = [
                dict(r, town=r["municipality"], lane="base") for r in d["cards"] if r["id"] == "HB-035"
            ]
        else:
            items = d["sites"]
        for r in items:
            require(r["id"] not in rows, "duplicate site")
            rows[r["id"]] = dict(r, product=path)
    require(len(rows) == 13, "site census changed")
    return rows


def archive_path(pin):
    folder = os.getenv("SNOWRECON_MOJ_CACHE")
    if not folder:
        return None
    p = Path(folder) / Path(pin["url"]).name
    return p if p.is_file() and sha(p.read_bytes()) == pin["sha256"] else None


def index_sites():
    sites = sources()
    towns = defaultdict(list)
    for pid, r in sites.items():
        towns[r["town"]].append(pid)
    areas = {
        t: sh.union_all([b.scan.zone(sh.Point(sites[k]["low"]), cap.REACH + 1100) for k in keys])
        for t, keys in towns.items()
    }
    mask = sh.union_all([a.envelope.buffer(0.005) for a in areas.values()])
    sh.prepare(mask)
    indices = b.layers(mask)
    public, pistes = bst.public_index(mask), b.ski_index()
    pins = {Path(p["url"]).name[:5]: p for p in b.read(MOJ)}
    features = b.scan.boundaries()
    result = {}
    for town, keys in towns.items():
        guard()
        fs = [ft for ft in features if ft["properties"]["N03_004"] == town]
        (code,) = {ft["properties"]["N03_007"] for ft in fs}
        pin = pins[code]
        boundary = sh.union_all([sh.make_valid(sh.geometry.shape(ft["geometry"])) for ft in fs])
        available = archive_path(pin)
        if available:
            lots = cap.read_lots((town, [], areas[town], boundary, [code]))
            clear, ski = bst.roles(lots, *indices[:2], public)
            _, state = b.filter_lots(lots, public, sh.STRtree([]))
            keep = {
                i: t
                for t, group in enumerate((clear, ski, state), 1)
                for i in group
                if not b.ski_overlap(lots[i], pistes) and b.status(lots[i], indices) in ("none", "notice")
            }
            gs = np.asarray([lots[i] for i in keep])
            roles = np.asarray(list(keep.values()))
            links = defaultdict(set)
            for i, j in b.graph(list(gs), indices[-1]):
                links[i].add(j)
                links[j].add(i)
        for pid in keys:
            r = sites[pid]
            parts = [sh.geometry.shape(p["geometry"]) for p in r["map"]["parcels"]]
            road = r.get("access", {}).get("point") or r.get("capacity", {}).get("road")
            if not road:
                distance, road = b.access(r["low"], indices[4])
                require(abs(distance - r["road_m"]) < 0.01, pid + " road drift")
            listed = any(name == town for _, name in b.japan.LISTED)
            require(listed == (r["lane"] == "verify-doyu"), "registry lane " + pid)
            if not available:
                gs, roles, links = np.asarray(parts), np.ones(len(parts), int), defaultdict(set)
            inv = gs, roles, links, {}, pin["sha256"]
            *_, base, potential = cap.candidates((pid, town, parts, road, None), inventory_data=inv)
            ids = sorted(potential)
            lut = {j: i for i, j in enumerate(ids)}
            result[pid] = dict(
                town=town,
                road=road,
                archive=Path(pin["url"]).name,
                sha256=pin["sha256"],
                archive_pending=not bool(available),
                base=sorted(lut[i] for i in base),
                lots=sh.to_wkb(gs[ids], hex=True).tolist(),
                roles=roles[ids].tolist(),
                links=[[lut[i], lut[j]] for i in ids for j in sorted(links[i]) if j in lut and i < j],
            )
            print(pid, town, len(base), len(ids), flush=True)
    return result


def ledger(data):
    links = defaultdict(set)
    for i, j in data["links"]:
        links[i].add(j)
        links[j].add(i)
    gs = sh.from_wkb(data["lots"])
    roles = np.asarray(data["roles"])
    return (
        gs,
        roles,
        links,
        {},
        sha(json.dumps([(digest(g), int(role)) for g, role in zip(gs, roles)]).encode()),
    )


def cached_tile(model, pins):
    """Read GSI in V2 layer order without populating any shared cache."""
    from PIL import Image

    @lru_cache(96)
    def read(x, y):
        z = np.full((256, 256), np.nan)
        for layer in ("dem5a_png", "dem5b_png", "dem5c_png", "dem_png"):
            a = 2 if layer == "dem_png" else 1
            zoom = 14 if a == 2 else 15
            key = f"{layer}/{zoom}/{x//a}/{y//a}.png"
            options = [
                base / "google-earth/build/cache/dem" / key
                for base in (model.parent.parent / "snowrecon", rank.snow.CACHE / "hb")
            ]
            if os.getenv("SNOWRECON_DEM_CACHE"):
                options.append(Path(os.environ["SNOWRECON_DEM_CACHE"]) / key.replace("/", "-"))
            if layer in ("dem5a_png", "dem_png"):
                options.append(views.CACHE / f"{zoom}-{x//a}-{y//a}.png")
            file = next((p for p in options if p.is_file() and p.stat().st_size >= 50), None)
            if not file:
                continue
            raw = file.read_bytes()
            require(pins.setdefault(key, sha(raw)) == sha(raw), "terrain drift")
            with Image.open(file) as im:
                tile = b.lidar.dem.decode_gsi(np.asarray(im.convert("RGB")))
            if a == 2:
                tile = (
                    tile[y % 2 * 128 : y % 2 * 128 + 128, x % 2 * 128 : x % 2 * 128 + 128]
                    .repeat(2, 0)
                    .repeat(2, 1)
                )
            z = np.where(~np.isfinite(z) & (tile > -100), tile, z)
            if np.isfinite(z).all():
                break
        return z

    return read


def weather(key, model, scratch, storms):
    src = model / "cache"
    fallback = rank.snow.CACHE

    def copy(name, raw):
        guard(sum(p.stat().st_size for p in scratch.iterdir()) + len(raw))
        (scratch / name).write_bytes(raw)

    meta = src / (key + ".meta")
    if meta.exists():
        copy(meta.name, meta.read_bytes())
    else:
        import re

        station = json.loads((src / "jma").read_bytes())[key]
        page = (fallback / ("pref" + key[:2])).read_text()
        block = re.search(r"viewPoint\('([as])','(\d+)','" + re.escape(station["kjName"]) + "'", page)
        require(block, "missing JMA station")
        copy(meta.name, json.dumps(list(block.groups())).encode())
    for winter in range(2016, 2027):
        for month in (12, 1, 2, 3):
            name = f"{key}-{winter-(month==12)}-{month}"
            path = next((p / name for p in (src, fallback) if (p / name).is_file()), None)
            if path:
                copy(name, path.read_bytes())
    digestor = hashlib.sha256()
    for p in sorted(scratch.glob(key + "*")):
        digestor.update(p.name.encode() + b"\0" + hashlib.sha256(p.read_bytes()).digest())
    return storms.measure(key), digestor.hexdigest()


def capacity(g, terrain, score, weather, read):
    measured = terrain.measure("JP", {}, g)
    if measured.get("coverage", 0) < 0.9:
        with patch.object(terrain, "tile", lambda x, y: read(x, y)[2::4, 2::4]):
            measured = terrain.measure("JP", {}, g)
    if measured.get("coverage", 0) >= 0.9 and weather.get("observed_pairs"):
        return score.capacity(measured, weather).get("days_without_refill")


def check_native(r, inv, rows, road):
    """Recheck only unions wholly inside hash-reproduced source tile sets."""
    if r["product"] == inputs.RESUME:
        stamps = {
            t["dem1a_sha256"]
            for group in inputs.cached_payload(inputs.RESUME)["groups"].values()
            for rec in group["rows"]
            for t in [rec, *rec.get("trims", [])]
            if t.get("outline") == r["fingerprint"] and t.get("dem1a_sha256")
        }
    else:
        stamps = {r.get("dem")} if isinstance(r.get("dem"), str) else set()
    pending = [t for g, t in rows if t["check"].startswith("return")]
    for t in pending:
        t["reason"] = "No matching cached DEM1A surface for the stamped plot"
    folder = os.getenv("SNOWRECON_DEM_CACHE")
    if not folder or not stamps:
        return
    base = rows[0][0]
    keys = cap.components.tiles(base)
    for g, t in rows:
        if t["check"].startswith("return") and not cap.components.tiles(g) <= keys:
            t["reason"] = "Expansion extends outside the stamped DEM1A tiles"
    if not any(
        t["check"].startswith("return") and not g.equals(base) and cap.components.tiles(g) <= keys
        for g, t in rows
    ):
        return
    paths = {k: Path(folder) / f"dem1a_png-17-{k[0]}-{k[1]}.png" for k in keys}
    if not all(p.exists() for p in paths.values()):
        return

    @lru_cache(64)
    def local(x, y, z, layer="dem1a_png"):
        require(z == 17 and layer == "dem1a_png", "native source")
        p = paths.get((x, y))
        return b.core.read_tile(p, japan=True) if p and p.stat().st_size else None

    gs, _, links, _, _ = inv
    by_hash = {digest(g): i for i, g in enumerate(gs)}
    seeds = {by_hash[d] for d, _, _ in rows[0][1]["lots"]}
    area = sh.area(b.core.to_metres(gs, b.core.local_crs(sh.Point(road)))) / 10000
    with patch.object(b.lidar, "load", local):
        stamp = b.lidar.surface(base)[4]
        if stamp not in stamps:
            return
        checked = {}
        for geom, t in rows[1:]:
            if geom.equals(base) or not cap.components.tiles(geom) <= keys:
                continue
            key = digest(geom)
            if key not in checked:
                ids = {by_hash[d] for d, _, _ in t["lots"]}
                grid, labels, distances, _ = cap.surface_for(gs, ids, road)
                reached, access, _ = cap.grow_tier(
                    seeds, seeds, ids, links, area, grid, labels, distances
                )
                stats = b.lidar.msr(geom) if reached == ids else None
                # As in #155, a graded track remains inside the fixed plot.
                # Never certify extra lots from the coarse descent alone.
                ok = (
                    stats
                    and stats["steep_msr"]["median"] < 100
                    and (not r["natural"] or b.lidar.natural_pass(stats["return_msr"]))
                )
                checked[key] = (stats if ok else None, access)
            stats, access = checked[key]
            if stats:
                del t["reason"]
                t.update(check="DEM1A replay", native_sha256=stamp, msr=stats)
                t["lots"] = [[d, role, access.get(by_hash[d])] for d, role, _ in t["lots"]]
            else:
                t["reason"] = "Stamped DEM1A did not confirm reach, descent and union terrain"


def projection(pid, r, data, read):
    """Keep unconfirmed additions separate from the stamped base."""
    inv = ledger(data)
    gs, roles, links, _, pin = inv
    road = data["road"]
    base = set(data["base"])
    parts = list(gs[sorted(base)])
    geom = cap.footprint(gs, base)
    if pid == "HB-035" and not data["archive_pending"]:
        # Already independently checked on DEM1A by the current-card builder.
        known = r["capacity"]["tiers"]
        require(
            all({k[0] for k in t["lots"]} == {digest(g) for g in parts} for t in known), "HB-035 changed"
        )
        return [(geom, dict(t, check="stamped")) for t in known]
    area = sh.area(b.core.to_metres(gs, b.core.local_crs(sh.Point(road)))) / 10000
    possible = set(range(len(gs)))
    current = base
    rows = []
    access = {}
    if possible != base:
        # No route through an unobserved DEM1A pixel is certified. Use the same
        # graph, 3 m sampling and descent test on cached z15 for sensitivity only.
        window = b.scan.zone(cap.footprint(gs, possible).union(sh.Point(road)).envelope, 500)

        def load(x, y, z, layer):
            require(z == 15 and layer == "dem5a_png", "unexpected DEM request")
            return read(x, y)

        with patch.object(b.lidar, "load", load):
            raw, src, *_ = b.lidar.surface(window, layer="dem5a_png")
        grid, dst, _ = b.lidar.resample(window, raw, src, 3)
        crs = b.core.local_crs(window)
        xy = b.core.transformer(4326, crs)(*road)
        start = tuple(reversed(tuple(map(int, (~dst) * xy))))
        distances = cap.cat_distances(grid, start)
        labels = (
            cap.rasterize(
                [(g, i + 1) for i, g in enumerate(b.core.to_metres(gs, crs))],
                out_shape=grid.shape,
                transform=dst,
                dtype="int32",
            )
            - 1
        )
    for tier in range(1 if data["archive_pending"] else 4):
        prior = current
        overflow = 0
        if tier and possible != base:
            allowed = {
                i for i in possible if roles[i] <= tier and (r["lane"] != "verify-doyu" or tier == 3)
            }
            current, added, overflow = cap.grow_tier(
                base, prior, allowed, links, area, grid, labels, distances
            )
            access.update(added)
        entry = dict(
            ids=sorted(current), overflow=overflow, access={str(i): v for i, v in access.items()}
        )
        g, t = cap.evidence(r["town"], dict(inventory=pin), entry, tier, inventory_data=inv)
        t["check"] = (
            "stamped"
            if not tier or (current == base and r["lane"] != "verify-doyu")
            else (
                "registry hold"
                if tier < 3 and r["lane"] == "verify-doyu"
                else "return-check pending (DEM1A)"
            )
        )
        rows.append((g, t))
    check_native(r, inv, rows, road)
    return rows


def view(g, read, targets, anchors):
    center = g.centroid
    km, name = min(
        (views.to_m(a.boundary, center.y, center.x).distance(sh.Point(0, 0)) / 1000, k)
        for k, a in anchors.items()
        if k != "yotei"
    )

    def loader(z, x, y):
        return read(x, y) if z == 15 else None

    with patch.object(views, "tile", loader):
        observer = views.highest(g, set())

    def sample(x, y):
        return b.core.elev_at(x, y, zoom=15, loader=loader)

    margins = {}
    for k in (name, "yotei"):
        margin = views.clearance(observer, targets[k], sample) if observer and targets.get(k) else None
        margins[k] = round(margin, 4) if margin is not None else None
    return dict(
        observer=observer,
        resort=name,
        view_clear_m=margins,
        view_targets=inputs.view_flags(name, km, margins)["view_targets"],
    )


def compute(index, folder):
    model = Path(os.environ["SNOWRECON_MODEL"]).resolve()
    for name, pin in b.read(inputs.CAPACITY_SOURCES)["model"].items():
        require(sha((model / name).read_bytes()) == pin, "V2 drift " + name)
    targets = {}
    for s in inputs.cached_payload(inputs.FRONTIER)["sites"].values():
        targets.update(s["tiers"][0]["targets"])
    for row in inputs.cached_payload(inputs.NISEKO_SEARCH)["sites"]:
        targets.update({k: line[1] for k, line in row["map"]["rays"].items()})
    refs = dict(views.ANCHORS, kiroro=("way", 1081650641))
    anchors = {
        name: views.anchor(json.loads((views.CACHE / f"{ref}.json").read_bytes())["elements"], kind, ref)
        for name, (kind, ref) in refs.items()
    }
    sites = sources()
    result = {}
    pins = {}
    read = cached_tile(model, pins)
    with rank.model_directory(model), patch.dict(rank.AREAS, {"16": rank.AREAS["16"] + " 京極町 余市町"}):
        import terrain, score, storms

        require(
            rank.benchmark(terrain, model)["passed"]
            and all(score.cfg[k] == v for k, v in rank.ASSUMPTIONS.items()),
            "V2 benchmark",
        )
        stations = json.loads((model / "cache/jma").read_bytes())
        storms.C = folder
        series = {}
        for pid, data in index.items():
            guard()
            r = sites[pid]
            rows = projection(pid, r, data, read)
            base = rows[0][0]
            key = r.get("station_id") or rank.nearest(r["town"], base.centroid, stations)[1]
            require(key, pid + " station")
            if key not in series:
                series[key] = weather(key, model, folder, storms)
            w, pin = series[key]
            interval = w["mean_days"]
            tiers = []
            for g, t in rows:
                days = capacity(g, terrain, score, w, read)
                if pid == "HB-035" and not data["archive_pending"]:
                    require(days == t["capacity_days"], "HB-035 tier drift")
                if not t["tier"] and "capacity_days" in r:
                    require(
                        (days, interval, pin)
                        == (r["capacity_days"], r["storm_days"], r["series_sha256"]),
                        pid + " replay",
                    )
                info = view(g, read, targets, anchors)
                if not t["tier"] and r.get("observer") is not None:
                    info.update(
                        {
                            k: r[k]
                            for k in ("observer", "view_clear_m", "view_targets", "resort")
                            if k in r
                        }
                    )
                    info["view_source"] = "stamped"
                if not t["tier"] and "view" in r:
                    info.update(
                        view_clear_m=r["view"]["margins"],
                        view_targets=r["view"]["targets"],
                        view_source="stamped rays",
                    )
                if g.equals(base) and tiers:
                    info = {
                        k: tiers[0][k]
                        for k in ("observer", "view_clear_m", "view_targets", "view_source", "resort")
                    }
                info.setdefault("view_source", "cached z15")
                if days is None:
                    t["capacity_pending"] = "V2 returned no capacity estimate"
                t.update(
                    info,
                    capacity_days=days,
                    storm_days=interval,
                    **cap.estimates(t["ha"], days, interval),
                )
                tiers.append(t)
            result[pid] = dict(
                **{k: data[k] for k in ("town", "archive", "sha256", "road", "archive_pending")},
                source=r["product"],
                fingerprint=r["fingerprint"],
                lane=r["lane"],
                needs=r["needs"],
                miss=r.get("miss") or r.get("misses", [None])[0],
                station=key,
                series_sha256=pin,
                winters=w["winters"],
                tiers=tiers,
            )
            print(pid, key, interval, [(len(t["lots"]), t["capacity_days"]) for t in tiers], flush=True)
    return dict(
        sites=result, assumptions=rank.ASSUMPTIONS, dem=dict(sorted(pins.items())), targets=targets
    )


def main():
    # The XML reader and V2 can require incompatible Shapely releases.
    # Pipe the inventory in memory. Both phases deny all host access.
    if sys.argv[1:] != ["--score"]:
        with offline():
            guard()
            raw = json.dumps(index_sites()).encode()
        env = dict(os.environ)
        if "SNOWRECON_RANK_PYTHONPATH" in env:
            env["PYTHONPATH"] = env["SNOWRECON_RANK_PYTHONPATH"]
        subprocess.run(
            [env.get("SNOWRECON_V2_PYTHON", sys.executable), __file__, "--score"],
            input=raw,
            env=env,
            check=True,
        )
        return
    with offline(), tempfile.TemporaryDirectory() as scratch:
        report = compute(json.load(sys.stdin), Path(scratch))
        require(report["sites"].keys() == sources().keys(), "partial inventory")
        product = inputs.CAPACITY_NEW_SITES
        raw = json.dumps(
            inputs.stamped(product, report), ensure_ascii=False, allow_nan=False, separators=(",", ":")
        )
        (inputs.ROOT / product).write_text(raw + "\n")


if __name__ == "__main__":
    main()
