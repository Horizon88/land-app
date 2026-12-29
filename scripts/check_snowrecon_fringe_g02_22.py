"""Check the committed Run 99 evidence without re-downloading field archives."""

from collections import Counter
import re

import shapely as sh
import snowrecon_fringe_g02_22 as r
from snowrecon_fringe_g02_22 import inputs, b, bst, c, resume, require


def public(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            require(
                not re.search(
                    r"owner|registry_name|address|email|phone|objective|^policy$|^mesh_src$|^regions$|^tbar_role$",
                    k,
                    re.I,
                ),
                "private or objective field",
            )
            public(v)
    elif isinstance(obj, list):
        for v in obj:
            public(v)


def check_site(s, t, row, used, hashes):
    name = s["town"]
    listed = any(n == name for _, n in b.japan.LISTED)
    require(listed == t["registry"] == (s["lane"] == "verify-doyu"), "registry")
    require(
        row["town"] == name and row["gate"] == ("discretion" if s["miss"] else "find"),
        "outcome",
    )
    require(
        row["coverage_ratio"] == 1 and row["dem1a_sha256"] == s["dem"],
        "terrain evidence",
    )
    require(
        s["ha"] >= 3
        and s["kokuyu_pct"] == s["hoan_pct"] == 0
        and s["permit"] in ("standard", "light"),
        "land",
    )
    require(
        s["road_m"] == s["access"]["distance_m"] <= 1000
        and s["road_src"] == s["access"]["road_src"],
        "access",
    )
    require(s["road_src"] == "osm" or b.scan.public_rdcl(s["access"]), "road class")
    require(
        s["cat_max_deg"] <= 25 and s["map"]["cat"] and s["steep"] < 100, "cat or steep"
    )
    require(
        s["snow"][r.SOURCE]["verdict"] == "pass"
        and s["cell"] == b.climate.mesh_code(*s["low"][::-1]),
        "snow",
    )
    require(
        s["needs"] == resume.needs(s["natural"], not s["flag"], s["miss"], listed),
        "needs",
    )
    require(
        s["flag"] == (s["reason"] != "fits") and (s["flag"] or s["map"]["tbar"]), "lift"
    )
    require(
        s["natural"] == bool(s["map"]["natural"])
        and s["natural"] != bool(s["map"]["track"]),
        "return evidence",
    )
    require(s["id"] == "R99-" + s["fingerprint"][:12], "fingerprint link")
    require(row["cat"] and row["tbar"] == (not s["flag"]), "construction")
    for src, observed in s["snow"].items():
        fit = b.read("data/snowrecon_snowline.json")[b.climate.region_key(src)][
            "Shiribeshi"
        ]
        require(
            observed["verdict"]
            == b.climate.verdict(
                observed["cm"], fit["mesh_cm_star"], fit["mesh_se_cm"]
            ),
            "v1 snow",
        )
    require(
        set(s["view_status"])
        == set(s["view_clear_m"])
        == {"rusutsu", "niseko", "yotei", "furano"},
        "targets",
    )
    require(
        all(
            (v == "measured") == (s["view_clear_m"][k] is not None)
            for k, v in s["view_status"].items()
        ),
        "view evidence",
    )
    require(
        set(s["view_targets"])
        == {
            k
            for k, v in s["view_clear_m"].items()
            if v is not None and v >= inputs.MIN_VIEW_CLEARANCE_M
        },
        "view margin",
    )
    metrics = dict(row, return_mode="natural" if s["natural"] else "graded")
    require(
        [
            row[k]
            for k in ("relief_1a", "median", "p25", "steep", "graded_3m", "graded_5m")
        ]
        == [s["relief"], s["median"], s["p25"], s["steep"], *s["graded"]],
        "measurements",
    )
    fields = resume.discretion.terrain(metrics)
    require(all(v is not None for v, _ in fields.values()), "missing measurement")
    decision = resume.discretion.review(
        fields, floor="pass", other_gates=not listed and not s["flag"]
    )
    if s["miss"]:
        require(
            decision == dict(tier="discretion", misses=[s["miss"]])
            and s["tier"] == "discretion",
            "margin",
        )
    else:
        require(not decision and s["tier"] == "conditional", "gate")
        require(s["natural"] == inputs.natural_pass(row), "unnecessary grading")
    audit = s["audit"]
    require(
        audit["status"] in inputs.PASSING
        and not audit["errors"]
        and not audit["fixes"]
        and audit["sha256"] == t["xml"],
        "audit",
    )
    parts = s["map"]["parcels"]
    require(
        all(
            set(p) == {"所在", "地番", "geometry", "area_m2"}
            and p["所在"]
            and p["地番"]
            for p in parts
        ),
        "lot keys",
    )
    refs = bst.parcel_keys(name, parts)
    shapes = [sh.geometry.shape(p["geometry"]) for p in parts]
    ids = {c.digest(g) for g in shapes}
    require(
        len(ids) == len(parts) == len(refs) == audit["parcels"]
        and not (refs & used or ids & hashes),
        "duplicate lot",
    )
    require(
        [resume.preview.audit.digest(g) for g in shapes] == audit["hashes"],
        "audit lots",
    )
    g = sh.union_all(shapes)
    require(
        c.digest(g) == s["fingerprint"] == row["outline"]
        and g.equals(sh.geometry.shape(s["map"]["base"])),
        "union",
    )
    require(
        abs(b.core.to_metres(g, b.core.local_crs(g)).area / 10000 - s["ha"]) < 1e-8,
        "area",
    )
    used.update(refs)
    hashes.update(ids)


def check():
    d = inputs.cached_payload(inputs.FRINGE)
    public(d)
    cells = r.census()
    require(
        d["census"]
        == {n: dict(Counter(x["source"] for x in rows)) for n, rows in cells.items()},
        "census",
    )
    require(
        d["deferred"] == r.deferred(cells[r.ASHI])
        and d["deferred"]["exclusive_lower_bound"] > r.CAPS[1],
        "deferral",
    )
    require(d["peak_bytes"] <= 400 * r.MB and d["cache_bytes"] <= 250 * r.MB, "cache")
    require(
        0 <= d["slots"] <= r.CAPS[0] and len(d["native"]) <= d["tiles"] <= r.CAPS[1],
        "caps",
    )
    pins = b.read(inputs.FRINGE_RDCL)
    for tab in (pins, d["native"], d["road_tiles"]):
        require(
            all(
                re.fullmatch(r"(16|17)/\d+/\d+", k)
                and re.fullmatch("404|[0-9a-f]{64}", v)
                for k, v in tab.items()
            ),
            "manifest",
        )
    require(
        set(d["roads"]) == {x["code"] for x in cells[r.DATE] if x["source"] == "road"},
        "road cohort",
    )
    for k, x in d["roads"].items():
        gate = r.road_gate(x["osm_m"], x["gsi_m"], x)
        require(
            x["admitted"] == bool(gate)
            and x["road"]
            == (gate or ("unknown" if x["absent"] == x["tiles"] else "beyond")),
            "road gate",
        )
        box = b.climate.mesh_cell(k)
        w, s, e, n = r.window(box).bounds
        left, top = map(int, b.core.tile_xy(n, w, 16))
        right, bottom = map(int, b.core.tile_xy(s, e, 16))
        tiles = [
            pins[f"16/{i}/{j}"]
            for i in range(left, right + 1)
            for j in range(top, bottom + 1)
        ]
        require(
            len(tiles) == x["tiles"] and tiles.count("404") == x["absent"],
            "road window",
        )
    trials = []
    require(set(d["towns"]) == set(r.TOWNS), "scope")
    for n, t in d["towns"].items():
        expected = {
            x["code"]: x
            for x in cells[n]
            if x["source"] in ("open", "snow", "doyu", "doyu_partial")
            or d["roads"].get(x["code"], {}).get("admitted")
        }
        require(
            len(t["cells"]) == len(expected) and set(t["codes"]) == set(expected),
            "cells",
        )
        require(
            t["funnel"] == r.summarize(t) and t["xml"] in resume.preview.audit.MANIFEST,
            "town",
        )
        for x in t["cells"]:
            require(expected[x["code"]].items() <= x.items(), "source row")
            native = x["native"]
            if native["gate"] == "limit":
                require(n != r.DATE and native["reason"], "survey limit")
            else:
                require(0 <= native["ratio"] <= 1 and native["sha256"], "survey")
                require(
                    all(
                        f"17/{i}/{j}" in d["native"]
                        for i, j in c.tiles(b.cell(x["code"]))
                    ),
                    "native pins",
                )
        trials.extend(t["trials"])
    require(d["funnel"] == r.funnel(trials), "funnel")
    require(
        d["tiles"] == d["view_tiles"] + sum(t["tiles"] for t in d["towns"].values()),
        "tile accounting",
    )
    require(
        d["slots"] == sum(t["slots"] for t in d["towns"].values()), "MSR accounting"
    )
    require(
        all(
            d["native"][key] == "404"
            for t in d["towns"].values()
            for key in t["missing_z17"]
        ),
        "missing tiles",
    )
    require(
        d["sites"]
        == sorted(
            d["sites"],
            key=lambda s: (
                *resume.rank_key(s)[:5],
                s["road_src"],
                *resume.rank_key(s)[5:],
            ),
        ),
        "rank",
    )
    if d["sites"] and (b.japan.CACHE / bst.forest.ZIPS["Hokkaido"]).is_file():
        lots = [
            sh.geometry.shape(p["geometry"])
            for s in d["sites"]
            for p in s["map"]["parcels"]
        ]
        index = b.scan.forest_index(sh.union_all(lots).envelope.buffer(0.001))
        require(not b.filter_lots(lots, index, sh.STRtree([]))[1], "A13 overlap")
    found = {x["outline"]: x for x in trials if x["gate"] in ("find", "discretion")}
    used, hashes = r.claimed()
    for s in d["sites"]:
        check_site(s, d["towns"][s["town"]], found.pop(s["fingerprint"]), used, hashes)
    require(
        not found
        and r.packet(d["sites"]) == (r.ROOT / inputs.FRINGE_PACKET).read_text(),
        "packet",
    )
    print("Run 99", d["census"], d["funnel"], "verified evidence")


if __name__ == "__main__":
    check()
