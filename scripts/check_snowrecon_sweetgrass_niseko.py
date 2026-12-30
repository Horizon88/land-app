"""No network or MOJ downloads. Reconcile published evidence and packet."""

from collections import Counter
from pathlib import Path
import re
import shapely as sh
import snowrecon_sweetgrass_niseko as run
from snowrecon_sweetgrass_niseko import inputs, require, core, c, b, ROOT, terrain


def check(d):
    require(d["rules"] == run.RULES and terrain.SUSTAINED_M == 100 and run.hb.MARGIN == 5, "rule drift")
    require(d["pins"] == {k: list(v) for k, v in run.PINS.items()}, "input pin")
    require(
        len(d["controls"]) == 3 and d["controls"] == b.read(inputs.FEWLOT_FURANO)["controls"],
        "preflight",
    )
    require(len(d["downloaded"]) <= 5997 and set(d["downloaded"]) <= d["native"].keys(), "native cap")
    require(
        all(
            re.fullmatch(r"17/\d+/\d+", k) and (v == "404" or re.fullmatch("[a-f0-9]{64}", v))
            for k, v in d["native"].items()
        ),
        "manifest",
    )
    rows = d["rows"]
    require(len({(r["source"], r["path"]) for r in rows}) == len(rows) == 717, "source ledger")
    require(
        d["census"]
        == {t: dict(Counter(r["source"] for r in rows if r["town"] == t)) for t in run.view.TOWNS},
        "town census",
    )
    require(sum(sum(v.values()) for v in d["census"].values()) == len(rows), "town coverage")
    lots = d["parcels"]
    geo = {k: sh.geometry.shape(p["geometry"]) for k, p in lots.items()}
    stamps = b.read(inputs.VIEW_FIRST)["towns"]
    for k, p in lots.items():
        require(
            p["地番"]
            and p["所在"]
            and c.digest(geo[k]) == k
            and stamps[p["town"]]["sha256"] == p["archive_sha256"],
            "archive identity",
        )
        require(
            p["classes"] and p["area_m2"] > 0 and p["restricted_m2"] >= 0 and p["farm_m2"] >= 0,
            "parcel metrics",
        )
    for key, g in d["groups"].items():
        require(
            set(g["lots"]).isdisjoint(g["adjoining"])
            and g["adjoining"].keys() == g["additional_relief_m"].keys(),
            "adjacency",
        )
        for k, links in g["adjoining"].items():
            require(k in lots and links and links.keys() <= set(g["lots"]), "member")
            for v in links.values():
                require(
                    (0 < v["gap_m"] <= 30 and v["edge_m"] == 0) or (v["gap_m"] == 0 and v["edge_m"] > 0),
                    "edge",
                )
    for r in rows:
        if r["promising"] or r["live"] == "steep":
            require(d["groups"][r["group"]]["lots"] == r["lots"], "missing table")
        if r.get("miss"):
            require(run.vertical(r)[1] == r["miss"], "shortfall")
    winners = []
    replay = {r["outline"]: r for r in rows if r["live"] == "steep"}
    require(set(replay) == {r["replay"] for r in d["trials"] if r.get("replay")}, "steep census")
    excluded = [set(r["lots"]) for r in rows if r["source"] == "niseko_midlot" and r["live"] == "seed"]
    for r in d["trials"]:
        require(not any(seed.intersection(r["lots"]) for seed in excluded), "Run 120 overlap")
        if "replay" in r:
            old = replay[r["replay"]]
            require(
                all(
                    r[k] == old[k]
                    for k in (
                        "outline",
                        "steep",
                        "median",
                        "p25",
                        "graded_3m",
                        "graded_5m",
                        "dem1a_sha256",
                    )
                ),
                "steep replay",
            )
        if "avoidance" in r:
            crs = core.local_crs(sh.geometry.shape(r["steep_mask"]))
            mask = core.to_metres(sh.geometry.shape(r["steep_mask"]), crs)
            paths = {k: core.to_metres(sh.geometry.shape(v), crs) for k, v in r["paths"].items()}
            require(
                set(paths)
                == (
                    {"natural", "cat"}
                    if r["mode"] == "natural"
                    else {"cat", "return_track", "graded_5m_track"}
                ),
                "path coverage",
            )
            test = run.avoid(mask, paths)
            for k, v in test["paths"].items():
                actual = r["avoidance"]["paths"][k]
                # Round trip through geographic coordinates is for evidence only.
                require(
                    abs(v["distance_m"] - actual["distance_m"]) < 1e-6
                    and abs(v["crossing_m"] - actual["crossing_m"]) < 1e-6
                    and actual["touches"] == v["touches"] == (actual["distance_m"] == 0),
                    "steep cell contact",
                )
            require(
                "buffer" not in r
                and test["verdict"] == r["avoidance"]["verdict"]
                and (r["gate"] == "steep") == (test["verdict"] == "fail")
                and ("replay" not in r or replay[r["replay"]]["status"] == r["status"]),
                "crossing",
            )
        if r["gate"] == "seam":
            require(r["seam_m2"] >= 0.005, "overlap area")
        if r["gate"] != "eligible":
            continue
        require(
            len(r["lots"]) <= 5
            and r["audit"] == "ok"
            and r["coverage_ratio"] == 1
            and r["base_ha"] >= 3,
            "audit",
        )
        require(
            r["floor"] == "pass" and r["cat"] and r["cat_max_deg"] <= 25 and r["road_m"] <= 1000,
            "access",
        )
        require(r["both"] == ("mesh_src=G02-22" not in r["needs"]), "minimal snow decision")
        require(run.vertical(r) == (r["mode"], r["miss"]) and r["mode"], "vertical")
        require(not r["miss"] or float(r["miss"]["shortfall_m"]) <= run.hb.MARGIN, "discretion")
        require((r["steep"] < 100 or r["avoidance"]["verdict"] == "steep_warning"), "steep")
        require(
            r["tbar"] == ("tbar_flag" not in r["needs"])
            and stamps[r["town"]]["registry"] == ("verify-doyu" in r["needs"]),
            "decision labels",
        )
        require(
            r["lots"] == d["groups"][r["group"]]["lots"]
            and c.digest(sh.union_all([geo[k] for k in r["lots"]])) == r["outline"],
            "assembly",
        )
        require(
            set(r["lots"]) == set(r["base"] + r["ski"])
            and bool(r["ski"]) == ("allow_skithrough" in r["needs"]),
            "ski roles",
        )
        for k in r["lots"]:
            p = lots[k]
            require(
                p["national_m2"] == p["farm_m2"] == 0 and not set(p["classes"]) & {"land", "ski area"},
                "restricted",
            )
            require(
                (p["restricted_m2"] == 0) == (k in r["base"])
                and (k not in r["ski"] or "return" not in r["roles"][k]),
                "base",
            )
        winners.append(r)
    require(d["ranked"] == [r["outline"] for r in sorted(winners, key=run.rank)], "rank")
    reasons = run.selections(d["trials"], d["groups"], d["ranked"])
    require(all(r.get("selection") == reasons[r["outline"]] for r in winners), "selection reason")
    require(d["sites"] == [key for key in d["ranked"] if reasons[key] == "shortlisted"], "selection")
    for suffix in ("", "_all"):
        require(
            (ROOT / f"data/snowrecon_sweetgrass_niseko{suffix}.csv").read_text()
            == run.packet(d, bool(suffix)),
            "CSV drift",
        )


if __name__ == "__main__":
    report = inputs.cached_payload(inputs.SWEETGRASS_NISEKO)
    check(report)
    print(
        "Sweet Grass",
        len(report["rows"]),
        "records",
        len(report["groups"]),
        "tables",
        len(report["sites"]),
        "shortlisted",
    )
