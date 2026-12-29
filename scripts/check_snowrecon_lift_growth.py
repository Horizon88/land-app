"""Offline Run 106 audit. Replay fits from the original GSI PNG bytes."""

import base64
import hashlib
import io
import math
from collections import Counter
from unittest.mock import patch

import shapely as sh
import snowrecon_lift_growth as g
from snowrecon_lift_growth import b, c, inputs, require


def replay(data, source):
    tiles = {}
    for key, value in source["replay"].items():
        raw = base64.b64decode(value, validate=True) if value else None
        require(
            data["coarse"][key]
            == (hashlib.sha256(raw).hexdigest() if raw else "missing"),
            "tile hash",
        )
        tiles[key] = None if not raw else b.core.read_tile(io.BytesIO(raw), japan=True)
    return lambda z, x, y: tiles[f"{z}-{x}-{y}.png"]


def reproduce(geom, point, expected):
    # Only tolerate sub-millimetre differences in cross-platform inverse projection.
    actual = g.lift_test(geom, point)
    line = actual.pop("line", None)
    require(
        actual == {k: v for k, v in expected.items() if k != "line"}
        and sh.equals_exact(
            sh.LineString(line), sh.LineString(expected["line"]), 1e-10
        ),
        "lift replay",
    )


def geometry(parts, crs):
    geoms = []
    for part in parts:
        geom = sh.geometry.shape(part["geometry"])
        require(
            geom.is_valid
            and c.digest(geom) == part["fingerprint"]
            and part["所在"]
            and part["地番"],
            "lot",
        )
        require(
            math.isclose(b.core.to_metres(geom, crs).area, part["area_m2"]), "lot area"
        )
        geoms.append(geom)
    return sh.union_all(geoms)


def check():
    data = inputs.cached_payload(inputs.LIFT_GROWTH)
    source = b.read(g.SOURCES)
    require(
        not data["sites"]
        and (g.ROOT / inputs.LIFT_GROWTH_PACKET).read_text() == g.fringe.packet([]),
        "survey only",
    )
    require(
        data["cache_bytes"] <= g.MAX_CACHE and data["peak_bytes"] <= g.LIMIT, "disk"
    )
    require(len(source["native"]) == data["verified"], "native census")
    require(len(source["seeds"]) == len(data["seeds"]), "seed count")
    _, used = g.claimed()
    archive = {p["sha256"] for p in b.read(g.MOJ)}
    gates = Counter()
    seen = set()
    fits = 0
    surface = g.Terrain(None)
    surface.tile = replay(data, source)
    with g.guard(), patch.object(b.scan, "mosaic", surface.stitch):
        originals = {s["id"]: s for s in source["seeds"]}
        for s in data["seeds"]:
            original = originals.pop(s["id"])
            require(
                all(s[k] == v for k, v in original.items())
                and "tbar_flag" in s["needs"]
                and s["sha256"] in archive,
                "seed",
            )
            require(s["lots"] == [p["fingerprint"] for p in s["base"]], "base")
            crs = b.core.local_crs(
                sh.union_all([sh.geometry.shape(p["geometry"]) for p in s["base"]])
            )
            base = geometry(s["base"], crs)
            require(
                math.isclose(b.core.to_metres(base, crs).area, s["area_m2"]),
                "base area",
            )
            if s["control"]["fits"]:
                reproduce(base, s["low"], s["control"])
            require(
                len(s["variants"]) <= 40 and g.best(s["variants"]) == s["best"],
                "priority",
            )
            for v in s["variants"]:
                added = v["added"]
                require(
                    1 <= len(added) <= 3
                    and not used.intersection(p["fingerprint"] for p in added),
                    "addition",
                )
                geometry(added, crs)
                require(
                    math.isclose(
                        sum(p["area_m2"] for p in added) / s["area_m2"], v["growth"]
                    )
                    and 0 < v["growth"] <= 0.5,
                    "growth",
                )
                full = sh.union_all(
                    [sh.geometry.shape(p["geometry"]) for p in s["base"] + added]
                )
                fp = c.digest(full)
                require(
                    fp == v["fingerprint"]
                    and fp not in seen
                    and g.keys(full) == v["keys"],
                    "footprint",
                )
                seen.add(fp)
                review = v["review"]
                gate = review["gate"]
                gates[gate] += 1
                missing = set(v["missing"])
                outside = set(v["keys"]) - source["native"].keys()
                require(
                    missing.isdisjoint(source["native"])
                    and (missing == outside if outside else review["outline"] == fp),
                    "missing keys",
                )
                require(
                    (gate == "dem1a_pending") == bool(missing)
                    and gate in ("dem1a_pending", "return"),
                    "gate",
                )
                if gate == "return":
                    require(
                        not inputs.natural_pass(review)
                        and min(review["graded_3m"] or 0, review["graded_5m"] or 0)
                        < 150,
                        "return",
                    )
                if v["lift"]["fits"]:
                    reproduce(full, s["low"], v["lift"])
                    fits += 1
    print(
        len(data["seeds"]),
        "seeds",
        len(seen),
        "variants",
        fits,
        "fits replayed",
        dict(gates),
        "0 finds",
    )


if __name__ == "__main__":
    check()
