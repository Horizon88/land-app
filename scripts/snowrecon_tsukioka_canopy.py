"""Cache-only Meta/WRI canopy overlay. No terrain or registry decisions."""

import json
import math
from pathlib import Path

import snowrecon_inputs as inputs

OUT = "docs/snowrecon_tsukioka_canopy.json"
PINS = "scripts/snowrecon_tsukioka_canopy_sources.json"
CACHE = Path.home() / ".cache/snowrecon/tsukioka-canopy"


def read(path):
    return json.loads((inputs.ROOT / path).read_bytes())


def options():
    site = read("docs/snowrecon_honshu_sweep.json")["site"]
    (selected,) = [o for o in site["options"] if o["key"] == site["selected"]]
    for o in [selected, *site["options"][:3]]:
        yield o, [site["lots"][str(i)]["地番"] for i in o["base"]]


def traces():
    import shapely as sh
    import snowrecon_honshu_sweep as sweep
    import snowrecon_tsukioka as ts

    sweep.configure()
    hashes = read(sweep.SOURCES)["sha256"]
    for name in ("06322.lots", "06322.cells", "06322.growth", "06.gis"):
        ts.verify(sweep.ROOT / name, hashes[name])
    town = sweep.Town("06322")
    growth = sweep.read(sweep.ROOT / "06322.growth")
    town.info = {int(i): v for i, v in growth["info"].items()}
    ts.belt.CACHE = sweep.ROOT
    ts.belt.OFFLINE_PINS = set()
    for option, names in options():
        (upper,) = set(option["lots"]) - set(option["base"])
        if town.labels[upper]["地番"] != "622-1":
            raise ValueError("Wrong ski-through lot")
        base = sh.union_all([town.usable(i) for i in option["base"]])
        through = town.usable(upper)
        use = sh.union_all([base, through])
        crs = sweep.core.local_crs(use)
        for x, y in ts.belt.tiles(use, 17):
            name = f"dem1a_png-17-{x}-{y}.png"
            ts.verify(sweep.ROOT / name, hashes[name])
            ts.belt.OFFLINE_PINS.add(name)
        clip = sweep.core.to_metres(through, crs)
        # Only the terrain diagram is used. No vegetation or cleared-route inference.
        result = ts.model(use, sweep.core.to_metres(base, crs), sh.Polygon(), clip)
        for k in ("relief_m", "return_m"):
            if result[k] != option[k]:
                raise ValueError(k)
        lines = {}
        for key, label in (("return", "return"), ("cat_terrain_only", "climb")):
            route = sweep.core.to_metres(sh.geometry.shape(result["diagram"][key]), crs)
            lines[label] = route.intersection(clip)
        yield option, names, crs, lines


def classify(share):
    return "open" if share >= 0.8 else "gladed_possible" if share >= 0.4 else "closed"


def crossings(line, raster, crs):
    """Split each short DEM edge at every raster grid crossing in traversal order."""
    from pyproj import Transformer

    convert = Transformer.from_crs(crs, raster.crs, always_xy=True)
    x, y = line.xy
    points = list(zip(*convert.transform(x, y)))
    for a, b, p, q in zip(line.coords, list(line.coords)[1:], points, points[1:]):
        start, end = ~raster.transform * p, ~raster.transform * q
        cuts = {0.0, 1.0}
        for u, v in zip(start, end):
            for boundary in range(math.floor(min(u, v)) + 1, math.ceil(max(u, v))):
                cuts.add((boundary - u) / (v - u))
        ordered = sorted(cuts)
        for i in range(1, len(ordered)):
            lo, hi = ordered[i - 1], ordered[i]
            mid = (lo + hi) / 2
            col, row = (math.floor(u + mid * (v - u)) for u, v in zip(start, end))
            if not (0 <= row < raster.height and 0 <= col < raster.width):
                raise ValueError("Trace outside raster")
            yield (row, col), math.dist(a, b) * (hi - lo)


def pixels(raster, cells):
    from rasterio.windows import Window

    rows, cols = zip(*cells)
    top, left = min(rows), min(cols)
    window = Window(left, top, max(cols) - left + 1, max(rows) - top + 1)
    block = raster.read(1, window=window, masked=True)
    values = {(r, c): float(block[r - top, c - left]) for r, c in cells}
    if not all(map(math.isfinite, values.values())):
        raise ValueError("Missing raster sample")
    return values


def measure(raster, crs, line):
    import numpy as np

    if line.geom_type != "LineString" or not line.length:
        raise ValueError("Review disconnected trace")
    steps = list(crossings(line, raster, crs))
    heights = pixels(raster, {rc for rc, _ in steps})
    longest = current = 0.0
    for rc, length in steps:
        current = current + length if heights[rc] < 2 else 0.0
        longest = max(longest, current)
    count = sum(h < 2 for h in heights.values())
    share = count / len(heights)
    return {
        "length_m": line.length,
        "pixels": len(heights),
        "under_2m_pixels": count,
        "under_2m_share": share,
        "longest_under_2m_m": longest,
        "height_percentiles_m": np.percentile(
            list(heights.values()), [10, 25, 50, 75, 90]
        ).tolist(),
        "ski_through_canopy": classify(share),
    }


def header():
    return {
        "id": "HON-EDGE-01",
        "lot": "622-1",
        "source": read(PINS)["source"],
        "advisory": "Model estimate only. Check spacing on site. No change to terrain tiers or holds.",
        "method": (
            "Distinct native pixels crossed for positive length on each clipped line. "
            "Linear height percentiles p10/p25/p50/p75/p90 in metres. "
            "Continuous runs use traversed UTM lengths split at pixel boundaries. "
            "The option takes the lower of the return and climb classes."
        ),
    }


def build():
    import rasterio
    import shapely as sh
    from snowrecon_honshu_sweep import core, sha

    pins = read(PINS)
    for key, expected in pins["sha256"].items():
        if sha(CACHE / Path(key).name) != expected:
            raise ValueError(key)
    day = pins["source"]["acquisition_start"]
    metadata = read(CACHE / "133000311.geojson")
    footprints = [
        sh.from_geojson(json.dumps(f["geometry"]))
        for f in metadata["features"]
        if f["properties"]["acq_date"] == day
    ]
    for footprint in footprints:
        sh.prepare(footprint)
    reference = read("docs/snowrecon_tsukioka.json")["canopy"]["lines"]
    rows = []
    with (
        rasterio.open(CACHE / "133000311.tif") as height,
        rasterio.open(CACHE / "CHM_acquisition_date.tif") as dates,
    ):
        for option, base, crs, lines in traces():
            metrics = {}
            for name, line in lines.items():
                # The 0.01 degree date grid supplies month precision. Verify the
                # full acquisition day against the tile's own imagery footprints.
                if not any(f.covers(core.from_metres(line, crs)) for f in footprints):
                    raise ValueError("Acquisition footprint changed")
                samples = pixels(dates, {rc for rc, _ in crossings(line, dates, crs)})
                if set(samples.values()) != {pins["date_grid_value"]}:
                    raise ValueError("Acquisition month changed")
                metrics[name] = measure(height, crs, line)
                if not rows:
                    # Preserve the source lengths before the diagram's WGS84 round trip.
                    key = "return" if name == "return" else "cat_terrain_only"
                    original = reference[key]["inside_m"]
                    if abs(original - line.length) > 1e-6:
                        raise ValueError("Selected trace changed")
                    metrics[name]["length_m"] = original
            rows.append(
                dict(
                    key=option["key"],
                    base=base,
                    **metrics,
                    ski_through_canopy=classify(min(m["under_2m_share"] for m in metrics.values())),
                )
            )
    return dict(**header(), options=rows)


def check(data):
    def require(ok):
        if not ok:
            raise ValueError("Invalid canopy evidence")

    rows = data["options"]
    require(data == dict(**header(), options=rows) and len(rows) == 4)
    reference = read("docs/snowrecon_tsukioka.json")["canopy"]["lines"]
    for index, (row, (option, base)) in enumerate(zip(rows, options())):
        require(set(row) == {"key", "base", "return", "climb", "ski_through_canopy"})
        require(row["key"] == option["key"] and row["base"] == base)
        for name, key in (("return", "return"), ("climb", "cat_terrain_only")):
            m = row[name]
            require(
                set(m)
                == {
                    "pixels",
                    "under_2m_pixels",
                    "under_2m_share",
                    "length_m",
                    "longest_under_2m_m",
                    "height_percentiles_m",
                    "ski_through_canopy",
                }
            )
            total, count = m["pixels"], m["under_2m_pixels"]
            require(type(total) is int and type(count) is int and 0 <= count <= total and total > 0)
            require(
                m["under_2m_share"] == count / total
                and m["ski_through_canopy"] == classify(count / total)
            )
            require(0 <= m["longest_under_2m_m"] <= m["length_m"] < math.inf)
            heights = m["height_percentiles_m"]
            require(
                len(heights) == 5
                and heights == sorted(heights)
                and 0 <= min(heights) <= max(heights) <= 255
            )
            if index == 0:
                require(abs(m["length_m"] - reference[key]["inside_m"]) < 1e-6)
        require(
            row["ski_through_canopy"]
            == classify(min(row[k]["under_2m_share"] for k in ("return", "climb")))
        )


if __name__ == "__main__":
    result = build()
    check(result)
    (inputs.ROOT / OUT).write_text(
        json.dumps(
            inputs.stamped(OUT, result),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )
        + "\n"
    )
