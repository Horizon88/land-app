"""Calibrate coarse terrain before triaging the AMX DEM1A gaps. No live export."""

from collections import Counter
from pathlib import Path
from functools import lru_cache
import json, time, math, argparse
import numpy as np
import shapely as sh
import requests, threading
from concurrent.futures import ThreadPoolExecutor
import snowrecon_honshu_amx as a
from snowrecon_honshu_amx import s
from snowrecon_honshu_swarm_b import hachimantai_seed

WORK = a.WORK.parent / "honshu-dem5a"
OUT = "docs/snowrecon_honshu_dem5a.json"
PINS = "scripts/snowrecon_honshu_dem5a_tiles.json"
SWARM = "docs/snowrecon_honshu_swarm_b.json"
GRIDS = [(5, 0, 0), (5, 0.25, 0.25), (5, 0.25, 0.75), (5, 0.75, 0.25), (5, 0.75, 0.75), (10, 0, 0)]


def start():
    WORK.mkdir(exist_ok=True)
    if a.disk() < 5.5 * 2**20:
        raise RuntimeError("disk")
    a.offline()


def town(code):
    t, d = a.restore(code)
    t.usable = lru_cache(None)(t.usable)
    return t, d["assemblies"], s.read(a.WORK / (code + ".measured"))


def geom(t, ids):
    return sh.union_all([t.usable(i) for i in ids])


def sample():
    # #474 hashes the district and number, independently of the screen verdict.
    options = []
    for c in a.ordered():
        t, groups, rows = town(c)
        for i, (ids, r) in enumerate(zip(groups, rows)):
            if "relief_m" in r:
                options.append((s.ledger.fingerprint(c, [t.labels[j] for j in ids]), c, i))
    return sorted(options)


def controls():
    # Keep the first 20 regardless of missing data, then take the first 20 valid pairs in hash order.
    edge = s.read(s.EDGE)["card"]
    t, groups = a.resume.town("06322")
    (ids,) = [
        g for g in groups if s.ledger.fingerprint("06322", [t.labels[j] for j in g]) == edge["key"]
    ]
    yield "月岡", geom(t, ids), edge["cut"]
    (old,) = [r for r in s.read(SWARM)["rows"] if hachimantai_seed(r)]
    yield "古屋敷", sh.union_all([sh.geometry.shape(p["geometry"]) for p in old["parcels"]]), old
    comparable = 0
    cached = lru_cache(6)(town)
    for rank, (key, c, i) in enumerate(sample()):
        t, groups, rows = cached(c)
        g = geom(t, groups[i])
        five = metrics(g, GRIDS[:5])
        if five["median_m"] is not None:
            comparable += 1
        yield key, g, dict(rows[i], code=c, index=i, rank=rank, paired=five["median_m"] is not None)
        if comparable == 20:
            break


def ref_cross(ref):
    return ref.get("paired", True) or ref["rank"] < 20


def prepare():
    start()
    needed = set()
    for k, g, r in controls():
        for z in (14, 15, 17):
            if z == 14 and not ref_cross(r):
                continue
            needed.update(s.keys(g, z))

    missing = sorted(k for k in needed if not path(k).exists())
    print("missing", Counter(k[0] for k in missing), flush=True)
    s.write(WORK / "need.json", missing)
    s.write(WORK / "controls.json", sorted(needed))


WORLD = 2 * math.pi * 6378137


def transform(k):
    z, x, y = k
    side = WORLD / (2**z)
    return s.lidar.from_origin(
        WORLD * (x / 2**z - 0.5), WORLD * (0.5 - y / 2**z), side / 256, side / 256
    )


def footprint(k):
    tr = transform(k)
    return sh.box(*(tr * (0, 256)), *(tr * (256, 0)))


def gaps():
    for c in a.ordered():
        t, groups, rows = town(c)
        selected = [(i, groups[i]) for i, r in enumerate(rows) if r["first_stop"] == "no_dem"]
        if selected:
            yield c, t, selected


def under(g):
    m = sh.make_valid(s.core.to_metres(g, 3857))
    return {k for k in s.keys(g, 17) if footprint(k).intersection(m).area}


def status():
    start()
    keys = set()
    for c, t, selected in gaps():
        for i in {i for _, ids in selected for i in ids}:
            g = t.usable(i)
            if not g.is_empty:
                keys.update(under(g))
    print("status", len(keys), flush=True)
    cache = WORK / "status.jsonl"
    seen = (
        {tuple(k): v for k, v in (json.loads(line) for line in cache.read_text().splitlines())}
        if cache.exists()
        else {}
    )
    lock = threading.Lock()
    local = threading.local()
    last = 0.0

    def probe(k):
        nonlocal last
        if not hasattr(local, "client"):
            local.client = requests.Session()
        z, x, y = k
        url = s.lidar.dem.GSI.format(layer=s.g.c.LAYERS[z], z=z, x=x, y=y)
        for n in range(4):
            if n:
                time.sleep(2**n)
            with lock:
                time.sleep(max(0, last + 0.254 - time.monotonic()))
                last = time.monotonic()
            try:
                v = local.client.head(url, timeout=15).status_code
            except requests.RequestException:
                v = 0
            if v in (200, 404):
                break
        return k, v

    with ThreadPoolExecutor(4) as pool, cache.open("a") as log:
        for k, v in pool.map(probe, [k for k in sorted(keys) if seen.get(k) not in (200, 404)]):
            print(json.dumps([k, v]), file=log, flush=True)
            expected = 200 if a.existing(k).stat().st_size else 404
            if v != expected:
                print("changed", k, v, expected, flush=True)


def path(k):
    p = a.existing(k)
    return p if p.exists() else WORK / "dem" / a.NAME(k)


def mosaic(g, z):
    left, top, right, bottom = s.lidar.tile_bounds(g, z)

    def raster(k):
        if a.existing(k).exists():
            return a.surface(k)[2]
        p = path(k)
        if not p.stat().st_size:
            return np.full((256, 256), np.nan)
        with a.Image.open(p) as im:
            return s.lidar.dem.decode_gsi(np.asarray(im.convert("RGB")))

    return np.block(
        [[raster((z, x, y)) for x in range(left, right + 1)] for y in range(top, bottom + 1)]
    ), transform((z, left, top))


def metrics(g, grids, fine=False):
    sources = {}
    readings = []
    for step, x, y in grids:
        z = 17 if fine else 15 if step == 5 else 14
        if z not in sources:
            sources[z] = mosaic(g, z)
        grid, dst, mask = s.lidar.resample(g, *sources[z], step, (x, y))
        m, value = s.lidar.diagnose(grid, mask, step)
        readings.append(value)
        if len(readings) == 1:
            relief = float(np.ptp(grid[mask])) if m else None
    median, p25 = map(float, np.percentile(readings, [50, 25])) if None not in readings else (None, None)
    return dict(relief_m=relief, return_m=readings[0], median_m=median, p25_m=p25, grids_m=readings)


FIELDS = ("relief_m", "return_m", "median_m", "p25_m")


def stats(rows):
    result = {}
    for field in FIELDS:
        values = [r["delta"][field] for r in rows if r["delta"][field] is not None]
        result[field] = dict(
            count=len(values),
            mean=float(np.mean(values)),
            maximum=max(values),
            mean_absolute=float(np.mean(np.abs(values))),
            max_absolute=max(map(abs, values)),
        )
    return result


def calibrate():
    start()
    rows = []
    for key, g, ref in controls():
        row = dict(key=key)
        if "rank" in ref:
            row.update(code=ref["code"], index=ref["index"], rank=ref["rank"])
        if not ref_cross(ref):
            rows.append(dict(row, status="incomplete_5m"))
            continue
        fine = metrics(
            g, [(3, 0, 0)] + [(step, *o) for step in (2, 3, 4, 5) for o in s.lidar.OFFSETS], True
        )
        fine["median_m"], fine["p25_m"] = map(float, np.percentile(fine["grids_m"][1:], [50, 25]))
        coarse = metrics(g, GRIDS)
        if key == "月岡":
            expected = {**ref, **ref["robustness"]}
            if any(abs(fine[f] - expected[f]) > 1e-6 for f in FIELDS):
                raise ValueError("月岡 mismatch")
            for f in FIELDS:
                fine[f] = expected[f]
        elif key == "古屋敷":
            if round(fine["return_m"]) != ref["return_15_25_m"]:
                raise ValueError("古屋敷 mismatch")
            row["published_return_m"] = ref["return_15_25_m"]
        else:
            for f in FIELDS:
                if f in ref and abs(fine[f] - ref[f]) > 1e-6:
                    raise ValueError((key, f))
        delta = {f: coarse[f] - fine[f] if coarse[f] is not None else None for f in FIELDS}
        paired = coarse["median_m"] is not None
        rows.append(
            dict(
                row, status="paired" if paired else "dem10b_only", fine=fine, coarse=coarse, delta=delta
            )
        )
    comparable = [r for r in rows[2:] if r["status"] == "paired"]
    if len(comparable) != 20:
        raise ValueError("incomplete comparison")
    cal = dict(
        rows=rows,
        summary=stats(comparable),
        first20=stats(rows[2:22]),
        all_paired=stats(rows[:2] + comparable),
    )
    ref = rows[0]["coarse"]
    cal["tsukioka_misses"] = s.rules.vertical(ref["relief_m"], ref["median_m"], ref["p25_m"])[1]
    cal["trusted"] = (
        not cal["tsukioka_misses"]
        and ref["return_m"] >= 150
        and cal["summary"]["return_m"]["mean_absolute"] <= 10
    )
    s.write(WORK / "cal.json", cal)
    print(cal["summary"], cal["trusted"])


def tile_id(k):
    return "/".join(map(str, k))


@lru_cache(512)
def voids(k):
    from rasterio.features import shapes

    bad = ~np.isfinite(a.surface(k)[2])
    if bad.all():
        return footprint(k)
    if not bad.any():
        return sh.GeometryCollection()
    return sh.make_valid(
        sh.union_all(
            [
                sh.geometry.shape(g)
                for g, v in shapes(bad.astype("uint8"), mask=bad, transform=transform(k))
            ]
        )
    )


def area(m):
    return s.core.to_metres(m, 6933, source=3857).area if not m.is_empty else 0.0


def pieces(g):
    m = sh.make_valid(s.core.to_metres(g, 3857))
    parts = {}
    if not m.area:
        return parts
    for k in s.keys(g, 17):
        p = footprint(k).intersection(m)
        if p.area:
            parts[k] = p
    return parts


def breakdown(parts):
    """Clip at native Web Mercator pixel edges before measuring area in equal-area metres.
    Union lot fragments per tile so a seam shared by two lots is never counted twice.
    """
    sums = Counter()
    tiles = {}
    for k, polys in sorted(parts.items()):
        poly = polys[0] if len(polys) == 1 else sh.union_all(polys)
        size = area(poly)
        if not size:
            continue
        if not a.existing(k).stat().st_size:
            gap = size
            sums["absent"] += gap
        else:
            gap = min(size, area(poly.intersection(voids(k))))
            sums["nodata_pixels"] += gap
        sums["covered"] += size - gap
        tiles[tile_id(k)] = [size, gap]
    total = sum(sums.values())
    return dict(
        area_m2=total,
        share_pct={
            k: 100 * sums[k] / total for k in ("covered", "absent", "nodata_pixels", "fetch_error")
        },
        tiles=tiles,
    )


def classify():
    start()
    from collections import defaultdict

    for code, t, selected in gaps():

        @lru_cache(None)
        def parts(i):
            return pieces(t.usable(i))

        rows = {}
        for n, (index, ids) in enumerate(selected):
            cells = defaultdict(list)
            for i in ids:
                for k, p in parts(i).items():
                    cells[k].append(p)
            rows[str(index)] = breakdown(cells)
            if n % 2000 == 0:
                print(code, n, flush=True)
        s.write(WORK / (code + ".areas"), rows)
        print(code, len(rows), flush=True)


def manifest(towns):
    # #474 persisted 404 as a zero-byte sentinel, never HTTP errors.
    # Confirm that mapping against an independent HEAD for every intersected tile.
    probes = {
        tile_id(k): v for k, v in map(json.loads, (WORK / "status.jsonl").read_text().splitlines())
    }
    pins = s.read(a.PINS)["dem"]
    by_tile = {}
    for rows in towns.values():
        for row in rows.values():
            for name, (_, gap) in row["tiles"].items():
                by_tile[name] = by_tile.get(name, False) or gap > 0
    entries = {}
    for name, has_gap in by_tile.items():
        key = tuple(map(int, name.split("/")))
        p = path(key)
        code = probes[name]
        if code not in (200, 404) or (code == 404) != (p.stat().st_size == 0):
            raise ValueError(("recheck before using a changed or failed tile", name, code))
        pin = pins[a.NAME(key)]
        if pin != s.sha(p):
            raise ValueError(name)
        entries[name] = dict(
            http=code,
            sha256=pin,
            kind="absent" if code == 404 else "nodata_pixels" if has_gap else "covered",
        )
    controls = {}
    for k in s.read(WORK / "controls.json"):
        p = path(tuple(k))
        controls[tile_id(k)] = dict(
            sha256=s.sha(p), private=p.parent == WORK / "dem", bytes=p.stat().st_size
        )
    return dict(url=s.lidar.dem.GSI, tiles=entries, calibration=controls)


def measure():
    cal = s.read(WORK / "cal.json")
    if cal["trusted"]:
        raise ValueError("Calibration changed. Stop before applying the failed-calibration fallback.")
    if not cal["tsukioka_misses"] and cal["summary"]["return_m"]["mean_absolute"] <= 10:
        raise ValueError("Review calibration before triage")
    return cal


def queue(cal):
    if cal["trusted"]:
        raise ValueError("No trusted queue in this release")
    return []


def build():
    start()
    cal = measure()
    ledger = s.inputs.cached_payload(a.OUT)
    towns = {}
    iwate = {}
    for code, t in ledger["towns"].items():
        indices = {
            str(i) for i, (_, r) in enumerate(t.get("assemblies", [])) if r["first_stop"] == "no_dem"
        }
        if indices:
            rows = s.read(WORK / (code + ".areas"))
            if set(rows) != indices:
                raise ValueError(code)
            for r in rows.values():
                r.update(tier="untrusted", vintage=a.VINTAGE, needs_1m=True, needs_moj2026=code)
            towns[code] = rows
        if code.startswith("03") and "roots" in t:
            iwate[code] = {i: r["stop"] for i, r in t["roots"].items()}
    pins = manifest(towns)
    return (
        dict(
            towns=towns,
            iwate=iwate,
            calibration=cal,
            grids=GRIDS,
            queue=queue(cal),
            recovered=[],
            tile_counts=Counter(v["kind"] for v in pins["tiles"].values()),
        ),
        pins,
    )


def require(ok):
    if not ok:
        raise ValueError("Invalid DEM triage evidence")


def check(data, pins):
    require(set(data) == {"towns", "iwate", "calibration", "grids", "queue", "recovered", "tile_counts"})
    require(data["queue"] == data["recovered"] == [] and list(map(tuple, data["grids"])) == GRIDS)
    require(set(pins) == {"url", "tiles", "calibration"} and pins["url"] == s.lidar.dem.GSI)
    for tile, v in pins["tiles"].items():
        require(set(v) == {"kind", "http", "sha256"} and v["http"] in (200, 404))
        require(
            v["kind"] in ("absent", "nodata_pixels", "covered")
            and (v["kind"] == "absent") == (v["http"] == 404)
        )
        require(len(v["sha256"]) == 64)
    for v in pins["calibration"].values():
        require(set(v) == {"sha256", "private", "bytes"} and len(v["sha256"]) == 64)
    require(data["tile_counts"] == Counter(v["kind"] for v in pins["tiles"].values()))
    cal = data["calibration"]
    require(
        set(cal) == {"rows", "summary", "all_paired", "first20", "tsukioka_misses", "trusted"}
        and cal["trusted"] is False
    )
    rows = cal["rows"]
    require([r["key"] for r in rows[:2]] == ["月岡", "古屋敷"])
    require([r["rank"] for r in rows[2:]] == list(range(len(rows) - 2)))
    paired = [r for r in rows[2:] if r["status"] == "paired"]
    require(
        len(paired) == 20
        and cal["summary"] == stats(paired)
        and cal["all_paired"] == stats(rows[:2] + paired)
        and cal["first20"] == stats(rows[2:22])
    )
    ref = rows[0]["coarse"]
    require(
        cal["tsukioka_misses"] == s.rules.vertical(ref["relief_m"], ref["median_m"], ref["p25_m"])[1]
    )
    require(cal["tsukioka_misses"] or cal["summary"]["return_m"]["mean_absolute"] > 10)
    for r in rows:
        fields = {"key", "status"}
        if "rank" in r:
            fields.update(["rank", "code", "index"])
        if r["key"] == "古屋敷":
            fields.add("published_return_m")
        if r["status"] == "incomplete_5m":
            require(set(r) == fields and r["rank"] >= 20)
            continue
        require(set(r) == fields | {"fine", "coarse", "delta"} and set(r["delta"]) == set(FIELDS))
        for layer, n in [("fine", 17), ("coarse", 6)]:
            m = r[layer]
            require(set(m) == set(FIELDS) | {"grids_m"} and len(m["grids_m"]) == n)
            samples = m["grids_m"][1:] if layer == "fine" else m["grids_m"]
            if None not in samples:
                require(
                    np.allclose(
                        [m["median_m"], m["p25_m"]], np.percentile(samples, [50, 25]), rtol=0, atol=1e-6
                    )
                )
            else:
                require(layer == "coarse" and r["status"] == "dem10b_only")
        for k in FIELDS:
            require(r["delta"][k] == (None if r["coarse"][k] is None else r["coarse"][k] - r["fine"][k]))
    ledger = s.inputs.cached_payload(a.OUT)["towns"]
    require(
        data["iwate"]
        == {
            c: {i: r["stop"] for i, r in t["roots"].items()}
            for c, t in ledger.items()
            if c.startswith("03") and "roots" in t
        }
    )
    require(sum(map(len, data["iwate"].values())) == 90)
    expected = {
        c: {str(i) for i, (_, r) in enumerate(t.get("assemblies", [])) if r["first_stop"] == "no_dem"}
        for c, t in ledger.items()
    }
    require(
        {c: set(rows) for c, rows in data["towns"].items()}
        == {c: ids for c, ids in expected.items() if ids}
    )
    require(sum(map(len, expected.values())) == 36515)
    used = set()
    for code, rows in data["towns"].items():
        for idx, r in rows.items():
            require(
                set(r)
                == {"area_m2", "share_pct", "tiles", "tier", "vintage", "needs_1m", "needs_moj2026"}
            )
            require(
                r["tier"] == "untrusted"
                and r["vintage"] == a.VINTAGE
                and r["needs_1m"] is True
                and r["needs_moj2026"] == code
            )
            require(
                ledger[code]["assemblies"][int(idx)][1]["triage"]
                == f"snowrecon_honshu_dem5a.json#/towns/{code}/{idx}"
            )
            sums = Counter()
            for tile, (size, gap) in r["tiles"].items():
                used.add(tile)
                kind = pins["tiles"][tile]["kind"]
                require(0 <= gap <= size and size > 0)
                if kind == "absent":
                    require(gap == size)
                if kind == "covered":
                    require(gap == 0)
                sums[kind] += gap
                sums["covered"] += size - gap
            require(
                math.isclose(r["area_m2"], sum(sums.values()))
                and abs(sum(r["share_pct"].values()) - 100) <= 0.01
            )
            require(set(r["share_pct"]) == {"absent", "nodata_pixels", "fetch_error", "covered"})
            for k, pct in r["share_pct"].items():
                require(math.isclose(pct, 100 * sums[k] / r["area_m2"], abs_tol=1e-9))
    require(used == set(pins["tiles"]))


def publish():
    data, pins = build()
    check(data, pins)
    if Path(PINS).exists() and s.read(PINS) != pins:
        raise ValueError("tile manifest changed")
    s.write(Path(PINS), pins)
    s.write(Path(OUT), s.inputs.stamped(OUT, data))


def public_check():
    check(s.inputs.cached_payload(OUT), s.read(PINS))


def cleanup():
    public_check()
    private = []
    for tile, v in s.read(PINS)["calibration"].items():
        if v["private"]:
            p = path(tuple(map(int, tile.split("/"))))
            require(p.parent == WORK / "dem" and not p.is_symlink() and s.sha(p) == v["sha256"])
            private.append(p)
    size = sum(p.stat().st_size for p in private)
    for p in private:
        p.unlink()
    print("private tiles removed", len(private), size, "bytes; free KiB", a.disk())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage",
        choices=["status", "classify", "calibrate", "measure", "queue", "publish", "check", "cleanup"],
    )
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.stage == "calibrate":
        prepare()
        keys = s.read(WORK / "need.json")
        if keys:
            if not args.fetch or any(k[0] != 14 for k in keys):
                raise ValueError("missing calibration tiles")
            original = a.DEM
            try:
                a.DEM = WORK / "dem"
                a.fetch(keys, False)
            finally:
                a.DEM = original
        calibrate()
    elif args.stage == "status":
        status()
    elif args.stage == "classify":
        classify()
    elif args.stage == "measure":
        print("untrusted", measure()["summary"])
    elif args.stage == "queue":
        print(queue(measure()))
    elif args.stage == "publish":
        publish()
    elif args.stage == "check":
        public_check()
    else:
        cleanup()


if __name__ == "__main__":
    main()
