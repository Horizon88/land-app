"""Offline reconciliation of the Tomamu parcel audit and all connected alternatives."""

from collections import Counter
from math import isclose
import re
import snowrecon_hb035_tomamu as run
from snowrecon_hb035_tomamu import ROOT, b, book, c, core, inputs, require, sh, v


def validate(d):
    row = run.parent()
    anchor = row["map"]["parcels"][0]
    identity = d["identity"]
    require(
        identity["audit"] == "ok"
        and identity["sha256"] == row["audit"]["sha256"]
        and identity["archive"] == row["audit"]["archive"]
        and identity["hash"] == anchor["hash"]
        and round(identity["area_m2"], 2) == anchor["area_m2"]
        and d["municipality_absent"],
        "identity",
    )
    require(d["rules"] == run.RULES and d["access"] == row["access"], "gate drift")
    require(
        d["osm"]["source"] == b.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]
        and d["osm"]["way"] == run.SKI,
        "OSM",
    )
    require(
        d["view"]["dsm"] == {run.DSM: book.PIN[run.DSM]}
        and len(d["new_keys"]) <= 2500
        and set(d["new_keys"]) <= d["dem1a"].keys()
        and all(re.fullmatch("[a-f0-9]{64}|404", x) for x in d["dem1a"].values()),
        "tiles",
    )
    if d["register"]["available"]:
        require(d["register"]["sha256"] == inputs.MINYURIN_SOURCES["08"][1], "2014 source")
    lots = d["lots"]
    geoms = [sh.geometry.shape(p["geometry"]) for p in lots]
    crs = core.local_crs(geoms[0])
    base = core.to_metres(geoms[0], crs)
    ski = sh.geometry.shape(d["osm"]["geometry"])
    target = core.to_metres(ski, crs)
    require(
        lots[0]["hash"] == identity["hash"] and len({p["hash"] for p in lots}) == len(lots), "inventory"
    )
    require(Counter(p["ring"] for p in lots) == {0: 1, 1: 15, 2: 107}, "archive census")
    for i, (p, g) in enumerate(zip(lots, geoms)):
        local = core.to_metres(g, crs)
        gap = base.distance(local)
        require(
            i == p["key"]
            and c.digest(g) == p["hash"]
            and isclose(gap, p["gap_m"], abs_tol=1e-6)
            and p["ring"] == (0 if not i else 1 if gap <= 30 else 2)
            and gap <= 500,
            "ring",
        )
        require(
            isclose(local.distance(target), p["ski_m"], abs_tol=1e-6)
            and isclose(core.to_metres(g.intersection(ski), crs).area, p["ski_m2"], abs_tol=1e-6)
            and p["touches"] == g.touches(ski),
            "ski interface",
        )
        for k, t in run.distance_info(local, crs, d["osm"]).items():
            require(t["id"] == p[k]["id"] and isclose(t["m"], p[k]["m"], abs_tol=1e-6), "lift distance")
        require(all(i in lots[j]["links"] for j in p["links"]), "links")
        require(p["dem"] != "full" or p["coverage"] == 1 and p["added_relief_m"] >= 0, "lot terrain")
        if "kokuyu" in p["overlaps"] or p["ski_m2"]:
            require(not p["links"], "interface connected")
    blocks = d["blocks"]
    require(
        len(blocks) == len(set(run.enumerate_sets(lots)))
        and {tuple(r["lots"]) for r in blocks} == set(run.enumerate_sets(lots)),
        "connected sets",
    )
    require(
        blocks[0]["days"] == row["capacity"][0]["capacity_days"]
        and d["capacity"]["series_sha256"] == row["capacity"][0]["series_sha256"],
        "T0",
    )
    for n, r in enumerate(blocks):
        group = r["lots"]
        require(
            r["id"] == (run.ID if not n else f"{run.ID}-b{n}") and group[0] == 0 and len(group) <= 5,
            "block",
        )
        require(
            all(lots[i]["kind"] in ("clearable", "sliver_review", "ski-through only") for i in group),
            "ineligible member",
        )
        require(
            r["ski_only"] == [i for i in group if lots[i]["kind"] == "ski-through only"],
            "protected base",
        )
        require(
            r["coverage_ratio"] == 1
            and v.vertical(r) == ("natural", None)
            and r["steep_max_m"] < inputs.STEEP_LIMIT
            and r["cat_max_deg"] <= 25
            and r["road_m"] <= 1000
            and r["base_m2"] >= 30000,
            "physical gates",
        )
        require(
            r["lift"]["tbar_ok"]
            and r["path_length_m"] != r["lift"]["tbar_len_m"]
            and r["path_drop_m"] != r["lift"]["tbar_gain_m"],
            "return vs T-bar",
        )
        expected = ["mesh_src=G02-22", "Kamikawa v2"]
        require(
            [
                r["snow"][src][ver]["verdict"] == "pass"
                for src in ("G02-12", "G02-22")
                for ver in ("v1", "v2")
            ]
            == [False, False, False, True],
            "snow",
        )
        if r["ski_only"]:
            expected.append("allow_skithrough")
        if n:
            require(r["seams"] and all(t["width_m"] <= 5 for t in r["seams"]) and r["review"], "slivers")
            expected.append("sliver_review")
        require(
            r["needs"] == expected
            and r["status"]
            == ("not_uphill" if not r["uphill"] else "sliver_review" if n else "conditional"),
            "classification",
        )
        require(
            r["views"] == d["view"]["rays"]
            and len(r["views"]) == 3
            and r["days"] > 0
            and len(r["getting_there_km"]) == 7,
            "operating evidence",
        )
    for metric in ("median", "days", "path_length_m", "relief_1a"):
        require(d["best"][metric] == max(blocks, key=lambda r: r[metric])["id"], "objective")
    require((ROOT / inputs.HB035_BLOCKS).read_text() == run.packet(d), "CSV")
    print(len(lots), "lots", len(blocks), "blocks", Counter(r["status"] for r in blocks))


if __name__ == "__main__":
    validate(inputs.cached_payload(inputs.HB035_TOMAMU))
