"""Offline validation for the Douglas status page and the isolated evidence file."""

import json
import math
import re
from collections import Counter

import snowrecon_or_gaps as g
from snowrecon_inputs import payload

COUNTIES = {
    "Adams",
    "Asotin",
    "Baker",
    "Benton",
    "Chelan",
    "Clackamas",
    "Clallam",
    "Clark",
    "Clatsop",
    "Columbia",
    "Cowlitz",
    "Crook",
    "Deschutes",
    "Douglas",
    "Ferry",
    "Franklin",
    "Garfield",
    "Gilliam",
    "Grant",
    "Harney",
    "Island",
    "Jackson",
    "Jefferson",
    "Josephine",
    "King",
    "Kitsap",
    "Kittitas",
    "Klamath",
    "Klickitat",
    "Lake",
    "Lane",
    "Lewis",
    "Lincoln",
    "Linn",
    "Malheur",
    "Marion",
    "Mason",
    "Morrow",
    "Multnomah",
    "Okanogan",
    "Pacific",
    "Pierce",
    "Polk",
    "Sherman",
    "Skagit",
    "Skamania",
    "Snohomish",
    "Spokane",
    "Stevens",
    "Thurston",
    "Tillamook",
    "Umatilla",
    "Union",
    "Wahkiakum",
    "Wallowa",
    "Wasco",
    "Washington",
    "Whatcom",
    "Wheeler",
    "Whitman",
    "Yakima",
    "Yamhill",
} | {"Grays Harbor", "Hood River", "Pend Oreille", "San Juan", "Walla Walla"}
COUNTS = {
    "received",
    "duplicate",
    "records",
    "extra_parts",
    "ambiguous",
    "invalid_id",
    "bad_geometry",
    "outside",
    "screened",
    "public",
    "private",
    "tribal",
    "prior",
    "in_mask",
    "singles",
    "assemblies",
    "invalid",
    "road_reject",
    "relief_reject",
    "routed",
    "query_cells",
    "fee_overlaps",
    "reservation_overlaps",
    "new_ids",
    "pass",
    "fail",
    "discretion",
    "near",
    "unverified",
}


def require(value, context):
    if not value:
        raise ValueError("Oregon gap scan " + context)


def number(v):
    return type(v) in (int, float) and math.isfinite(v)


def counts(v, allowed):
    require(
        set(v) <= allowed and all(type(n) == int and n >= 0 for n in v.values()),
        "counts",
    )


def fit(v):
    require(
        set(v) == {"n", "r2", "floor_m", "se_m"}
        and all(x is None or number(x) for x in v.values()),
        "fit",
    )


def review(v, rung, r):
    fit(v["fit"])
    vertical = v["vert_above_floor_m"]
    ac = v["ski_ac_above_floor"]
    require(
        all(n is None or number(n) for n in (vertical, ac))
        and (vertical is None) == (ac is None) == (v["fit"]["floor_m"] is None),
        "snow band",
    )
    models = g.us.capacity(ac, vertical)
    verdict = g.us.evaluate(
        {
            "vert_above_floor_m": vertical,
            "ski_ac_above_floor": ac,
            "models": models,
            "drop": r["drop"],
            "road_m": r["road_m"],
            "return_15_25_m": r["return_15_25_m"],
            "steep_sustained": r["steep_sustained"],
            "transport": r["transport"],
        }
    )
    require(
        v
        == {
            "diagnostic": True,
            "rung": rung,
            "fit": v["fit"],
            "shadow_tier": verdict["tier"],
            "binding_gate": verdict["binding_gate"],
            "vert_above_floor_m": vertical,
            "ski_ac_above_floor": ac,
            "capacity_days": models[g.us.CFG["active"]]["days_without_refill"],
            "shortfall": verdict.get("shortfall"),
        },
        "decision",
    )


def check_shadow(data):
    require(
        set(data) == {"diagnostic", "cells", "summary", "sites", "cards"}
        and data["diagnostic"] is True,
        "packet",
    )
    cells = data["cells"]
    require(len(cells) == len({r["cell"] for r in cells}) == 294, "unverified centers")
    active = {}
    for r in cells:
        key = r["cell"]
        require(
            type(key) == int
            and 0 <= key < 418
            and (r["lat"], r["lon"])
            == (round(42 + key // 19 * 0.32, 2), round(-123.6 + key % 19 * 0.40, 2)),
            "grid",
        )
        require(
            r["diagnostic"] is True
            and r["state"] in ("OR", "WA")
            and r["county"] in COUNTIES
            and r["crest"] == g.area(r["county"], r["state"], r["lat"], r["lon"]),
            "area",
        )
        keys = {"cell", "lat", "lon", "state", "county", "crest", "diagnostic", "fits"}
        require(
            set(r["fits"]) == {"R0", "R1", "R2"} and r["fits"]["R0"]["floor_m"] is None,
            "R0 coverage",
        )
        for v in r["fits"].values():
            fit(v)
        levels = {k for k in g.RUNGS if r["fits"][k]["floor_m"] is not None}
        if levels:
            keys.update(["query_pixels", "gaps", "counts"])
            counts(r["query_pixels"], levels)
            require(set(r["query_pixels"]) == levels, "mask")
            counts(r["gaps"], {"41045"})
            counts(r["counts"], COUNTS)
            active[key] = r["counts"].get("routed", 0)
        require(set(r) == keys, "cell fields")
    require(
        Counter(r["cell"] for r in data["sites"])
        == Counter({k: n for k, n in active.items() if n}),
        "route totals",
    )
    old = {
        r["snowrecon_id"]: r
        for r in json.loads((g.ledger.OUT / "index.json").read_bytes())["rows"]
    }
    fits = json.loads(g.ledger.LEDGER.read_bytes())["cards"]
    require(
        len(data["cards"]) == len(old) == 135
        and {r["snowrecon_id"] for r in data["cards"]} == set(old),
        "cards",
    )
    shared = {
        "diagnostic",
        "state",
        "county",
        "parcel",
        "lat",
        "lon",
        "m2",
        "crest",
        "drop",
        "return_15_25_m",
        "rungs",
    }
    for group in ("cards", "sites"):
        for r in data[group]:
            require(r["diagnostic"] is True and len(r["rungs"]) == 2, "diagnostic")
            if group == "cards":
                key = r["snowrecon_id"]
                src = old[key]
                require(
                    set(r) == shared | {"snowrecon_id"}
                    and r["state"] == "OR"
                    and r["crest"] == g.ledger.crest(src)
                    and all(
                        r[k] == src[k]
                        for k in shared - {"diagnostic", "state", "crest", "rungs"}
                    ),
                    "prior card",
                )
                for k, v in zip(g.RUNGS, r["rungs"]):
                    require(v["fit"] == g.ledger.diagnostic(fits[key][k]), "ledger")
                inputs = dict(src, transport=src["cat"]["feasible"])
            else:
                require(
                    set(r)
                    == shared | {"cell", "R0", "steep_sustained", "road_m", "transport"}
                    and r["county"] in COUNTIES
                    and r["state"] in ("OR", "WA")
                    and r["crest"]
                    == g.area(r["county"], r["state"], r["lat"], r["lon"]),
                    "site fields",
                )
                require(
                    re.fullmatch(
                        r"P?[0-9][0-9.\-]{2,28}(?:\+P?[0-9][0-9.\-]{2,28}){0,2}",
                        r["parcel"],
                    )
                    and all(
                        number(r[k])
                        for k in (
                            "lat",
                            "lon",
                            "m2",
                            "drop",
                            "road_m",
                            "return_15_25_m",
                        )
                    )
                    and all(
                        type(r[k]) == bool for k in ("steep_sustained", "transport")
                    ),
                    "site",
                )
                inputs = r
                review(r["R0"], "R0", r)
            for k, v in zip(g.RUNGS, r["rungs"]):
                review(v, k, inputs)
    require(
        data["summary"] == g.summary(cells, data["cards"], data["sites"]), "summary"
    )


def check(folder):
    def read(name):
        return json.loads((folder / (name + ".json")).read_bytes())

    require(
        {p.name for p in folder.iterdir()}
        == {
            "sources.json",
            "shadow.json",
            "report.json",
            "index.html",
            "index.json",
            "README.md",
        },
        "files",
    )
    for path in folder.iterdir():
        require(
            not re.search(
                "SITUS_|SUB_ADDRESS|DATA_LINK|Owner|OWNER|Mail|Situs|Deed|LastSell",
                path.read_text(),
            ),
            "forbidden text",
        )
    require(
        read("sources")
        == {
            "Douglas": {
                "state": "OR",
                "cells": list(g.DOUGLAS),
                "url": g.DOUGLAS_URL,
                "status": "queried",
                "fields": g.DOUGLAS_FIELDS.split(","),
                "probe_count": 71321,
            }
        },
        "service",
    )
    report = read("report")
    totals = Counter()
    require(set(report["windows"]) == {"cell-" + str(i) for i in g.DOUGLAS}, "windows")
    for i in g.DOUGLAS:
        v = report["windows"]["cell-" + str(i)].copy()
        fit(v.pop("fit"))
        require(
            v.pop("cell") == i
            and v.pop("reason") in ("non-private overlap", "duplicate hits only")
            and number(v.pop("lat"))
            and number(v.pop("lon")),
            "window",
        )
        require(v.pop("passes") == v.pop("distinct_pass_sites") == 0, "passes")
        counts(v, COUNTS)
        totals.update(v)
    require(
        report
        == {
            "windows": report["windows"],
            "totals": dict(totals),
            "binding_gates": {},
            "also_in": {},
            "sites": [],
            "tiers": {k: 0 for k in g.sweep.swan.TIERS},
            "passes": 0,
            "distinct_pass_sites": 0,
            "screened": totals["screened"],
        },
        "report",
    )
    require(
        payload(g.PRODUCT, read("index"))
        == {
            "rows": [],
            "passes": 0,
            "distinct_pass_sites": 0,
            "screened": totals["screened"],
        },
        "R0 separation",
    )
    check_shadow(payload(g.SHADOW, read("shadow")))
    print("Checked Douglas R0 and separate Oregon/Washington diagnostic evidence")
