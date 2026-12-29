"""Offline Pacific Northwest deck checks. No local source cache required."""

import json
import math
import re
import zlib
from collections import Counter

import numpy as np
import shapely as sh
import snowrecon_pnw_sweep as pnw
from pyproj import Transformer
from snowrecon_core import to_metres


def require(ok, label):
    if not ok:
        raise ValueError("PNW " + str(label))


def check_geometry(rows):
    prior, orid = pnw.existing()
    seen = set()
    for r in rows:
        g = sh.geometry.shape(r["geometry"])
        lines = sh.geometry.shape(r["neighbors"])
        crs = 32610 if r["lon"] < -120 else 32611
        projected = to_metres(g, crs)
        lon, lat = Transformer.from_crs(crs, 4326, always_xy=True).transform(
            *projected.centroid.coords[0]
        )
        require(
            g.is_valid
            and g.geom_type == "Polygon"
            and lines.is_valid
            and not lines.is_empty
            and lines.geom_type == "MultiLineString"
            and abs(projected.area - r["m2"]) < 0.01
            and abs(lat - r["lat"]) < 1e-8
            and abs(lon - r["lon"]) < 1e-8,
            r["snowrecon_id"],
        )
        require(
            r["snowrecon_id"] not in seen
            and not any(
                prior[r["county"], pnw.canonical(pid)] for pid in r["parcel"].split("+")
            )
            and not any(
                g.intersects(h) and g.intersection(h).area > 0.01 * min(g.area, h.area)
                for h in orid.values()
            ),
            "overlap",
        )
        seen.add(r["snowrecon_id"])
    print("Checked Pacific Northwest polygons", len(rows))


COUNTIES = {
    "41001": "Baker",
    "41005": "Clackamas",
    "41017": "Deschutes",
    "41019": "Douglas",
    "41023": "Grant",
    "41025": "Harney",
    "41027": "Hood River",
    "41029": "Jackson",
    "41031": "Jefferson",
    "41033": "Josephine",
    "41035": "Klamath",
    "41037": "Lake",
    "41039": "Lane",
    "41043": "Linn",
    "41047": "Marion",
    "41051": "Multnomah",
    "41059": "Umatilla",
    "41061": "Union",
    "41063": "Wallowa",
    "41065": "Wasco",
    "53001": "Adams",
    "53003": "Asotin",
    "53005": "Benton",
    "53007": "Chelan",
    "53009": "Clallam",
    "53011": "Clark",
    "53013": "Columbia",
    "53015": "Cowlitz",
    "53017": "Douglas",
    "53019": "Ferry",
    "53021": "Franklin",
    "53023": "Garfield",
    "53025": "Grant",
    "53027": "Grays Harbor",
    "53029": "Island",
    "53031": "Jefferson",
    "53033": "King",
    "53035": "Kitsap",
    "53037": "Kittitas",
    "53039": "Klickitat",
    "53041": "Lewis",
    "53043": "Lincoln",
    "53045": "Mason",
    "53047": "Okanogan",
    "53049": "Pacific",
    "53051": "Pend Oreille",
    "53053": "Pierce",
    "53055": "San Juan",
    "53057": "Skagit",
    "53059": "Skamania",
    "53061": "Snohomish",
    "53063": "Spokane",
    "53065": "Stevens",
    "53067": "Thurston",
    "53069": "Wahkiakum",
    "53071": "Walla Walla",
    "53073": "Whatcom",
    "53075": "Whitman",
    "53077": "Yakima",
}
ROW = {
    "deck",
    "zone",
    "area",
    "parcel",
    "snowrecon_id",
    "lat",
    "lon",
    "m2",
    "road_m",
    "public_adjacent",
    "usfs_adjacent",
    "station",
    "pilot_storm_days",
    "view_rays",
    "low",
    "high",
    "drop",
    "intermediate",
    "return_15_25_m",
    "steep_sustained",
    "steep_max_run_m",
    "lift",
    "calibration",
    "cat",
    "tracked",
    "gates",
    "passed",
    "floor_verdict",
    "floor_m",
    "se_m",
    "floor_stations",
    "vert_above_snowline_m",
    "pilot_capacity_days",
    "score",
    "tier",
    "binding_gate",
    "winter_status",
    "geometry",
    "neighbors",
    "county",
}
COUNTS = {
    "received",
    "duplicate",
    "extra_parts",
    "records",
    "invalid_id",
    "bad_geometry",
    "ambiguous",
    "outside",
    "screened",
    "prior",
    "tribal",
    "public",
    "private",
    "in_mask",
    "singles",
    "assemblies",
    "invalid",
    "road_reject",
    "relief_reject",
    "routed",
    "pass",
    "fail",
    "near",
    "unverified",
    "discretion",
    "high",
    "query_cells",
    "source_gap_pixels",
    "binding_steep",
    "binding_capacity",
    "binding_vertical",
    "binding_floor",
    "binding_intermediate",
    "binding_transport",
    "binding_road",
}


def numbers(obj):
    if isinstance(obj, list):
        return all(map(numbers, obj))
    return obj is None or isinstance(obj, (float, int)) and math.isfinite(obj)


def check(folder, check_us_metrics):
    from snowrecon_inputs import payload

    def read(name):
        return json.loads((folder / (name + ".json")).read_bytes())

    require(
        {p.name for p in folder.iterdir()}
        == {
            "fits.json",
            "sources.json",
            "mask.json",
            "masks",
            "index.json",
            "report.json",
            "README.md",
        },
        "files",
    )
    for path in folder.glob("*.*"):
        require(
            not re.search(
                "SITUS_|SUB_ADDRESS|DATA_LINK|Owner|OWNER|Mail|Situs|Deed|LastSell",
                path.read_text(),
            ),
            path,
        )
    fits = read("fits")
    masks = read("mask")
    require(
        set(fits) == set(masks) == {"rows"}
        and [(v["lat"], v["lon"]) for v in fits["rows"]] == pnw.GRID,
        "grid",
    )
    for i, v in enumerate(fits["rows"]):
        require(
            set(v) == {"cell", "lat", "lon", "inside", "n", "r2", "floor_m", "se_m"}
            and v["cell"] == i
            and all(map(numbers, v.values())),
            "fit",
        )
    cells = {v["cell"] for v in pnw.active(fits["rows"])}
    require(
        {p.name for p in (folder / "masks").iterdir()} == {f"{i}.bin" for i in cells},
        "files",
    )
    report = read("report")
    require(
        set(report)
        == {
            "windows",
            "totals",
            "tiers",
            "sites",
            "also_in",
            "union_note",
            "screened",
            "passes",
            "distinct_pass_sites",
        }
        and report["union_note"] == pnw.UNION_NOTE,
        "report",
    )
    require(
        set(report["windows"]) == {"cell-" + str(i) for i in cells}
        and len(masks["rows"]) == len(cells),
        "cells",
    )
    totals = Counter()
    for v in masks["rows"]:
        i = v["cell"]
        require(
            i in cells
            and set(v) == {"cell", "shape", "affine", "high", "query_cells", "sha256"}
            and v["shape"] == [3456, 4320]
            and len(v["affine"]) == 6
            and numbers(v["affine"]),
            "mask",
        )
        path = folder / "masks" / f"{i}.bin"
        raw = zlib.decompress(path.read_bytes())
        require(
            pnw.us.file_digest(path) == v["sha256"]
            and len(raw) * 8 == np.prod(v["shape"])
            and np.unpackbits(np.frombuffer(raw, "uint8")).sum()
            == v["high"]
            >= v["query_cells"]
            >= 0,
            "bits",
        )
        w = report["windows"]["cell-" + str(i)]
        require(
            w["reason"] == pnw.reason(Counter(w))
            and w["passes"] == w["pass"]
            and type(w["distinct_pass_sites"]) == int,
            "reason",
        )
        counts = {
            k: n
            for k, n in w.items()
            if k not in ("passes", "distinct_pass_sites", "reason")
        }
        require(
            set(counts) <= COUNTS
            and all(type(n) == int and n >= 0 for n in counts.values())
            and all(counts[k] == v[k] for k in ["high", "query_cells"]),
            "counts",
        )
        totals.update(counts)
    require(
        dict(totals) == report["totals"]
        and report["tiers"] == {t: totals[t] for t in pnw.sweep.swan.TIERS},
        "totals",
    )
    for key, ids in report["also_in"].items():
        require(
            re.fullmatch("41[0-9]{3}:[0-9A-Z ]+", key)
            and all(
                re.fullmatch("(?:ORID|WEC|SC|EO|CC|WA)-[0-9A-Z-]+", x) for x in ids
            ),
            "prior",
        )
    sources = read("sources")
    require(set(sources) == set(COUNTIES), "counties")
    for code, s in sources.items():
        county = COUNTIES[code]
        state = pnw.STATES[code[:2]]
        require(
            s["county"] == county and s["state"] == state and set(s["cells"]) <= cells,
            "coverage",
        )
        if code == "41019":
            require(
                s
                == {
                    "county": county,
                    "state": state,
                    "cells": s["cells"],
                    "status": "access challenge",
                    "url": "https://gis.co.douglas.or.us/arcgis/rest/services",
                },
                "gap",
            )
            continue
        url, fields = pnw.SOURCES["WA" if state == "WA" else county]
        require(
            set(s)
            == {
                "county",
                "state",
                "cells",
                "status",
                "url",
                "fields",
                "oid",
                "probe_count",
            }
            and s["url"] == url
            and s["fields"] == fields
            and s["oid"] in ("FID", "OBJECTID")
            and type(s["probe_count"]) == int
            and s["status"] == ("queried" if s["cells"] else "no candidate pixels"),
            "source",
        )
    d = payload(pnw.PRODUCT, read("index"))
    rows = d["rows"]
    sites = pnw.sweep.swan.pass_sites(rows)
    require(
        report["sites"] == sites
        and set(d) == {"rows", "screened", "passes", "distinct_pass_sites"}
        and all(
            d[k] == report[k] == n
            for k, n in {
                "screened": totals["screened"],
                "passes": totals["pass"],
                "distinct_pass_sites": len(sites),
            }.items()
        ),
        "summary",
    )
    for r in rows:
        require(set(r) == ROW, "row")
        check_us_metrics(r)
        code = r["snowrecon_id"][4:9]
        require(
            r["county"] == COUNTIES[code]
            and r["area"] == r["county"] + ", " + sources[code]["state"]
            and r["zone"] in report["windows"]
            and r["deck"] == "west-us"
            and r["winter_status"] == "unknown"
            and r["floor_verdict"] in ("pass", "fail", "unverified"),
            "labels",
        )
        require(
            re.fullmatch(
                r"[A-Z0-9 -]*[0-9][A-Z0-9 -]*(?:\+[A-Z0-9 -]*[0-9][A-Z0-9 -]*){0,2}",
                r["parcel"],
            )
            and r["snowrecon_id"]
            == "PNW-" + code + "-" + r["parcel"].replace("+", "-").replace(" ", "")
            and re.fullmatch("USS[0-9A-Z]{8}", r["station"]),
            "id",
        )
        for k, t in [("geometry", "Polygon"), ("neighbors", "MultiLineString")]:
            require(
                set(r[k]) == {"coordinates", "type"}
                and r[k]["type"] == t
                and numbers(r[k]["coordinates"]),
                k,
            )
        for k in ["cat", "tracked", "gates"]:
            require(
                set(r[k])
                <= set(
                    (
                        "floor road steep intermediate capacity cat vertical"
                        if k == "gates"
                        else "feasible km round_trip_m_per_km"
                    ).split()
                )
                and all(map(numbers, r[k].values())),
                k,
            )
        require(
            all(
                numbers(r[k])
                for k in ROW
                - {
                    "deck",
                    "zone",
                    "area",
                    "parcel",
                    "snowrecon_id",
                    "station",
                    "calibration",
                    "cat",
                    "tracked",
                    "gates",
                    "floor_verdict",
                    "tier",
                    "binding_gate",
                    "winter_status",
                    "geometry",
                    "neighbors",
                    "county",
                }
            ),
            "metrics",
        )
        c = r["calibration"]
        measured = dict(
            c,
            road_m=r["road_m"],
            steep_sustained=r["steep_sustained"],
            return_15_25_m=r["return_15_25_m"],
            transport=r["cat"]["feasible"],
        )
        if r["drop"] < pnw.us.CFG["minimum_vertical_m"]:
            measured["drop"] = r["drop"]
        verdict = pnw.us.evaluate(measured)
        require(
            verdict["tier"] == r["tier"] == c["tier"]
            and verdict["binding_gate"] == c["binding_gate"] == r["binding_gate"]
            and verdict["gates"] == c["gates"]
            and verdict.get("shortfall") == c.get("shortfall")
            and c["vert_above_floor_m"] == r["vert_above_snowline_m"],
            "decision",
        )
    print("Checked Pacific Northwest masks and rows", len(rows))
