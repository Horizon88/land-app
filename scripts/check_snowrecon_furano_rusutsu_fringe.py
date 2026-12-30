"""Offline checks for the Phase A census and Phase B promotion boundary."""

import re
from collections import Counter

import shapely as sh
import snowrecon_furano_rusutsu_fringe as run
import snowrecon_stale as stale
from snowrecon_furano_rusutsu_fringe import ROOT, b, c, inputs, require, whole


def check():
    path = inputs.FURANO_RUSUTSU_FRINGE
    d = b.read(path)
    require(stale.changes(path) == [], "stale survey")
    require(d["rules"] == whole.RULES and d["codes"] == run.codes(), "source drift")
    require(set(d["towns"]) == set(run.TOWNS) == set(d["queue"]), "town coverage")
    require(d["bytes"] <= run.CAP and len(d["downloaded"]) <= 5000, "network limit")
    for manifest in ("amx", "ranges", "coarse", "manifest"):
        for v in d[manifest].values():
            if v is None and manifest == "amx":
                continue
            require(v == "404" or re.fullmatch("[a-f0-9]{64}", v), "digest")
    require(
        d["ranges"]["0:127"] == b.read(inputs.RING115)["ranges"]["0:127"], "AMX header"
    )
    require(
        {k: d["manifest"][k] for k in d["controls"]}
        == b.read(inputs.FEWLOT_FURANO)["controls"],
        "DEM controls",
    )
    if d["phase"] == "A":
        require(
            not d["archives"] and not any(r.get("audit") for r in d["cards"].values()),
            "premature verification",
        )
    else:
        require(
            d["phase"] == "B"
            and d["ckan"]["status"] == 200
            and set(d["archives"]) == set(run.TOWNS),
            "archive scope",
        )
        require(
            b.read("data/snowrecon_moj2026_r129_pins.json") == d["archives"],
            "local pins",
        )
        for n, p in d["archives"].items():
            require(
                p["sha256"] == p["repeat"] and p["code"] == d["codes"][n], "repeat hash"
            )
    for suffix, expected in run.packets(d).items():
        require(
            (ROOT / f"data/{run.PREFIX}{suffix}.csv").read_text() == expected,
            "ledger " + suffix,
        )
    shapes = {k: sh.geometry.shape(v) for k, v in d["shapes"].items()}
    require(all(c.digest(g) == k for k, g in shapes.items()), "outline fingerprint")
    checked = set()
    for n, t in d["towns"].items():
        q = d["queue"][n]
        require(
            t["cells"] == run.cells(n) and set(q["cells"]) == set(t["cells"]),
            "snow census",
        )
        if d["phase"] == "A":
            covered = {cell for v in t["records"].values() for cell in v["cells"]}
            require(
                sorted(q["amx_gap"]) == sorted(set(t["cells"]) - covered)
                and not t["partial"],
                "AMX coverage",
            )
            require(set(t["tiles"]) <= d["amx"].keys(), "tile trace")
        records = {**t["records"], **t.get("outside", {})}
        for k, v in records.items():
            for kind, (a, p, w) in v["overlaps"].items():
                require(a >= 0 and w >= 0 and p == 100 * a / v["area"], "overlap units")
                if kind in v["blocks"] + v["review"]:
                    require(
                        kind in v["review" if w <= whole.LIMIT else "blocks"],
                        "sliver classification",
                    )
            if v["edge"]:
                a, p, w = v["edge"]
                require(a > 0 and p == 100 * a / v["area"] and w >= 0, "box edge")
            if k in shapes:
                require("relief" in v or "relief_reason" in v, "adjoining relief")
                require(set(v.get("clips", {})) == set(v["review"]), "clips")
                if d["phase"] == "A":
                    require("ref" not in v, "AMX label")
        require(
            t["closest"] == [r["id"] for r in sorted(t["rows"], key=whole.closest)[:5]],
            "closest five",
        )
        if not t["rows"]:
            continue
        require(
            set(whole.candidates(t["records"], t["edges"]))
            == {tuple(r["lots"]) for r in t["rows"] if len(r["lots"]) <= 3},
            "connected census",
        )
        for size in range(1, 6):
            require(
                t["counts"][str(size)]
                == Counter(r["gate"] for r in t["rows"] if len(r["lots"]) == size),
                "lot count",
            )
        for r in t["rows"]:
            keys = r["lots"]
            require(
                1 <= len(keys) <= 5 and all(not records[k]["blocks"] for k in keys),
                "blocked assembly",
            )
            require(
                r["review"] == [k for k in keys if records[k]["review"]],
                "review missing",
            )
            if r["gate"] == "coarse_relief":
                require(
                    r["relief"] < 150 and r["gap_m"] == 150 - r["relief"], "coarse gap"
                )
            if r["id"] not in d["cards"]:
                require(
                    not (
                        r.get("seed")
                        or r.get("growth")
                        or r["review"]
                        or r["shortfalls"]
                        or r.get("keys")
                    ),
                    "unmapped",
                )
                continue
            require(
                r == d["cards"][r["id"]] and set(keys) <= t["adjacent"].keys(),
                "missing neighbour audit",
            )
            require(
                all(set(t["adjacent"][k]) <= shapes.keys() for k in keys),
                "missing neighbours",
            )
            g = sh.union_all([shapes[k] for k in keys])
            require(c.digest(g) == r["id"], "assembly")
            require(
                whole.getting_there(g, d["access"], r["id"]) == r["travel"]
                and len(r["travel"]) == 7,
                "access",
            )
            checked.add(r["id"])
    require(checked == d["cards"].keys(), "card mismatch")
    print(
        sum(len(t["rows"]) for t in d["towns"].values()),
        "sets,",
        len(checked),
        "mapped,",
        sum(len(t["amx_gap"]) for t in d["queue"].values()),
        "AMX gaps,",
        len(d["sites"]),
        "finds",
    )


if __name__ == "__main__":
    check()
