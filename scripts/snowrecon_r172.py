"""Offline lift-top ascent and Hokkaido evidence builder."""

import json, hashlib, math, re, io
from functools import lru_cache
from pathlib import Path
import snowrecon_inputs as inp
from pyproj import Geod
from snowrecon_aerial import tile_xy
from snowrecon_dem import decode_gsi
from PIL import Image
import numpy as np

DOC = Path("docs")
CACHE = Path.home() / ".cache/snowrecon"
OSM = CACHE / "hok-b71-r5/hokkaido.osm.pbf"
PIN = "22298a262208d08ef33dcc3db88101d0239202f3df9e1c89ffe0160e935bde03"
G = Geod(ellps="WGS84")


def data(key):
    return json.loads((DOC / f"snowrecon_{key}.json").read_text())


def sites():
    rows = {r["id"]: r for r in data("r171")["rows"]}
    out = {}

    def add(key, line):
        r = rows[key]
        out[key] = {
            k: r[k]
            for k in (
                "town",
                "road",
                "median",
                "status",
                "travel",
                "rule10",
                "penalty",
                "config",
            )
            if k in r
        }
        out[key]["top"] = line[-1]

    for x in data("otaru_r142")["rows"][:3]:
        add(x["id"], x["paths"]["lift"])
    for x in data("otaru_r143")["backup"]["rows"]:
        if x["town"] == "伊達市" and x["id"] in rows:
            add(x["id"], x["paths"]["lift"])
    a = data("r149")
    add(a["id"], a["choices"]["c"]["paths"]["lift"])
    for n, table, p in [(4, "covers", "6721e09"), (5, "cards", "0e8be75")]:
        (x,) = [r for r in data(f"hok_b71_r{n}")[table] if r["id"].startswith(p)]
        add(x["id"], x["lift"]["line"])
    assert len(out) == 12
    return out


def peaks():
    import osmium

    assert hashlib.sha256(OSM.read_bytes()).hexdigest() == PIN
    result = []
    for n in osmium.FileProcessor(OSM, osmium.osm.NODE).with_filter(
        osmium.filter.TagFilter(("natural", "peak"))
    ):
        name = n.tags.get("name")
        h = n.tags.get("ele", "").strip()
        if name and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?\s*m?", h):
            result.append(
                dict(
                    name=name,
                    elevation=float(h.rstrip("m")),
                    point=[n.location.lon, n.location.lat],
                    node=n.id,
                )
            )

    return result


def pixel(pt, z):
    return tuple(math.floor(v * 256) for v in tile_xy(pt[1], pt[0], z))


def centre(x, y, z):
    n = 256 * 2**z
    return [
        (x + 0.5) * 360 / n - 180,
        math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 0.5) / n)))),
    ]


def vector(p, q):
    az, _, d = G.inv(*p, *q)
    return az, d


@lru_cache(None)
def tile(z, x, y):
    key = f"{z}-{x}-{y}.png"
    prefix = "dem1a_png-" if z == 17 else "dem_png-"
    for root in [
        Path("/tmp/bst125/dem"),
        *sorted(CACHE.glob("hok-b71*")),
        *sorted(CACHE.glob("r1*")),
    ]:
        for name in [prefix + key, key]:
            f = root / name
            if f.is_file() and f.stat().st_size:
                raw = f.read_bytes()
                with Image.open(io.BytesIO(raw)) as im:
                    assert im.size == (256, 256)
                    return (
                        decode_gsi(np.asarray(im.convert("RGB"))),
                        hashlib.sha256(raw).hexdigest(),
                    )
    return None, None


def trace(start, points, pins):
    def sample(x, y, z):
        a, h = tile(z, x // 256, y // 256)
        pins[f"{z}/{x//256}/{y//256}"] = h
        if a is not None and math.isfinite(v := float(a[y % 256, x % 256])):
            return v

    path = [start]
    levels = [17]
    length = 0
    for z in [17, 14]:
        x, y = pixel(path[-1], z)
        reason = "coverage gap"
        while (h := sample(x, y, z)) is not None:
            p = centre(x, y, z)
            slopes = []
            for i in (-1, 0, 1):
                for j in (-1, 0, 1):
                    if i == j == 0:
                        continue
                    v = sample(x + i, y + j, z)
                    if v is None:
                        continue
                    q = centre(x + i, y + j, z)
                    dist = vector(p, q)[1]
                    slopes.append(((v - h) / dist, dist, x + i, y + j, q))
            if len(slopes) < 8:
                break
            grade, dist, x, y, q = max(slopes)
            if grade <= 0:
                reason = "local maximum"
                break
            if length + dist > 5000:
                reason = "5 km limit"
                break
            length += dist
            path.append(q)
            levels.append(z)
        if reason != "coverage gap":
            break
    az, net = vector(start, path[-1])
    candidates = []
    for pt in points:
        b, d = vector(start, pt["point"])
        if d > 5000:
            continue
        hit = any(
            vector(t, pt["point"])[1]
            <= 40075017 * math.cos(math.radians(t[1])) / (256 * 2**zoom)
            for t, zoom in zip(path, levels)
        )
        if hit or (net and abs((az - b + 180) % 360 - 180) <= 45):
            candidates.append((hit, pt["elevation"], -d, pt["node"], pt))
    result = dict(
        end=path[-1],
        steps=len(path) - 1,
        length=length,
        bearing=az if net else None,
        stop=reason,
        level=z,
        peak=None,
    )
    if candidates:
        hit, _, neg, _, pt = max(candidates)
        dem = None
        for level in [17, 14]:
            dem = sample(*pixel(pt["point"], level), level)
            if dem is not None:
                break
        result["peak"] = dict(
            **pt,
            distance=-neg,
            dem=dem,
            method="on ascent" if hit else "highest in 45° sector",
        )
    return result


def offline():
    rows = sites()
    points = peaks()
    pins = {}
    for key, x in rows.items():
        x.update(trace(x["top"], points, pins))
    return dict(rows=rows, osm=PIN, tiles=pins)


def archive_controls():
    towns = data("r167_census")["towns"]
    pins = data("r159")["pins"]
    expected = {}
    for name, entries in pins.items():
        town = towns.get(name[:5], {})
        if town.get("status") == "verified":
            for size, digest in entries:
                if digest == town["pin"]:
                    expected[name] = dict(size=size, sha256=digest)
    assert len(expected) == 9
    return expected


def preflight(paths):
    pins = archive_controls()
    sizes = {p["size"] for p in pins.values()}
    hits = set()
    for path in paths:
        if path.is_file() and path.stat().st_size in sizes:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            hits.update(name for name, p in pins.items() if p["sha256"] == digest)
    return sorted(hits)


def assemble(receipts, photos):
    report = offline()
    report["requests"] = receipts
    report["rehearsal"] = dict(
        expected=archive_controls(),
        matched=[],
        stage="archive verification",
        ready=False,
    )
    earlier = data("r171")
    report["cells"] = dict(
        rusutsu=earlier["targets"][0]["liveHa"], total=earlier["totalHa"]
    )
    cards = {}
    for key, row in report["rows"].items():
        peak = row["peak"]
        matched = photos if peak and peak["node"] == 12666147819 else []
        cards[key] = dict(
            peak=peak,
            photos=matched,
            status="verified photos" if matched else "unknown",
            reason=(
                None
                if matched
                else "No named summit matched the ascent or direction rule."
            ),
        )
    return report, cards


def save(report, cards):
    for name, values in [("peaks_hokkaido", cards), ("r172", report)]:
        if name == "r172":
            values = inp.stamped(inp.R172, values)
        (DOC / f"snowrecon_{name}.json").write_text(
            json.dumps(values, indent=2, ensure_ascii=False) + "\n"
        )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--check-cache", type=Path)
    args = parser.parse_args()
    if args.check_cache:
        print(preflight(args.check_cache.rglob("*")))
    elif args.rebuild:
        prior = data("r172")
        report, cards = assemble(
            prior["requests"],
            next(c["photos"] for c in data("peaks_hokkaido").values() if c["photos"]),
        )
        assert report["tiles"] == prior["tiles"], "cached terrain differs"
        save(report, cards)
