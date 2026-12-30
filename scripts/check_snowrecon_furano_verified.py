"""Offline Run 123 archive, search and hand-off reconciliation."""

from collections import Counter
from pathlib import Path
import re
from functools import lru_cache
import shapely as sh
import snowrecon_furano_verified as run
from snowrecon_furano_verified import b, c, core, inputs, require, ROOT


def validate(d):
    with run.patch.object(core, "transformer", lru_cache(128)(core.transformer)):
        reconcile(d)


def reconcile(d):
    pins = {Path(p["url"]).name: p["sha256"] for p in b.read("scripts/snowrecon_moj2026.json")}
    require(set(d["archives"]) == set(run.TOWNS.values()), "archive coverage")
    for code, p in d["archives"].items():
        require(
            p["filename"].startswith(code + "-")
            and pins[p["filename"]] == p["sha256"]
            and p["match"] == (p["actual"] == p["sha256"]),
            "archive mismatch",
        )
    require(d["rules"] == run.RULES and d["listed"] == sorted(set(run.TOWNS) & run.listed()), "rules")
    require(len(d["downloaded"]) <= 6000 and set(d["downloaded"]) <= d["manifest"].keys(), "budget")
    require(
        all(
            run.native.KEY.fullmatch(k) and (v == "404" or re.fullmatch("[0-9a-f]{64}", v))
            for k, v in d["manifest"].items()
        ),
        "tile identity",
    )
    if d["preflight"]:
        require(
            all(d["manifest"][k] == h for k, h in b.read(inputs.FEWLOT_FURANO)["controls"].items()),
            "controls",
        )
        require(set(d["towns"]) == set(run.TOWNS), "scope")
    sources = b.read(inputs.FURANO_FOLLOWUP)["cards"]
    require([r["amx"] for r in d["audits"]] == [r["hash"] for r in sources], "AMX census")
    require(d["steep_replays"] == {"294": [], "306": [], "312": []}, "steep source drift")
    for a, r in zip(d["audits"], sources):
        if a.get("audit"):
            require(
                len(a["refs"]) == len(a["lots"]) == len(r["lots"]) == len(a["agreement"])
                and all(0.95 <= x <= 1 for x in a["agreement"])
                and "moj2026_audit" not in a["needs"],
                "AMX match",
            )
            if a.get("site"):
                for k, fraction in zip(a["lots"], a["agreement"]):
                    g = sh.geometry.shape(d["shapes"][k])
                    require(
                        max(run.agreement(sh.geometry.shape(src), g) for src in r["base"]) == fraction,
                        "area agreement",
                    )
        else:
            require("moj2026_audit" in a["needs"], "unverified")
    for key, path in d["lines"].items():
        require(run.hashlib.sha256(run.fringe.encode(path).encode()).hexdigest() == key, "route digest")
    currency = b.read(inputs.FLOOR_CURRENCY)
    selected = []
    for name, t in d["towns"].items():
        archive = d["archives"][run.TOWNS[name]]
        if not archive["match"]:
            require(t["status"] == "archive_unavailable" and not t.get("rows"), "unpinned archive")
            continue
        records = t["records"]
        for lot in records.values():
            require((lot["status"] == "sliver_review") == run.sliver_review(lot), "sliver")
            for k, (area, pct, width) in lot["overlaps"].items():
                require(width > 0 and (width <= 5) == (k in lot["slivers"]), "overlap width")
                require(area > 0 and pct == 100 * area / lot["area"], "intersection")
        rows = t["rows"]
        require(
            t["census"]
            == {
                str(n): dict(Counter(r["gate"] for r in rows if len(r["lots"]) == n))
                for n in range(1, 6)
            },
            "census",
        )
        groups = {tuple(r["lots"]) for r in rows}
        require(
            len(groups) == len(rows) and sum(sum(c.values()) for c in t["census"].values()) == len(rows),
            "groups",
        )
        for r in rows:
            if "floor" in r:
                require(r["snow"] == run.station_snow(r, currency), "station evidence")
            if r["status"] == "near_miss" or r["gate"] in ("return", "snow", "road"):
                require(r["shortfalls"] == run.shortfalls(r), "shortfall")
            if "line_keys" in r:
                require(set(r["line_keys"].values()) <= d["lines"].keys(), "missing route")
            require(r["gate"] != "native" and r["status"] == run.status(r), "unfinished")
            if r.get("proposal", {}).get("lots"):
                require(tuple(r["proposal"]["lots"]) in groups, "missing growth")
            if run.promising(r) or r.get("seed"):
                require(
                    "adjacent" in r
                    and set(r["adjacent"]).isdisjoint(r["lots"])
                    and r["adjacent"].keys() <= d["adjacent"].keys(),
                    "adjoining lots",
                )
            holds = {k: records[k]["slivers"] for k in r["lots"] if records[k]["blocks"]}
            require(
                holds == r.get("review", {}) and all(run.sliver_review(records[k]) for k in holds),
                "boundary evidence",
            )
            if r["gate"] not in ("eligible", "sliver_review"):
                continue
            require(
                (r["gate"] == "sliver_review") == bool(holds) == ("boundary_review" in r["needs"]),
                "review leak",
            )
            require(
                r["audit"]
                and archive["sha256"] == r["archive"]
                and len(r["refs"]) == len(r["lots"])
                and all(x["所在"] and x["地番"] for x in r["refs"]),
                "identity",
            )
            require(
                holds
                or all(
                    not records[k]["blocks"]
                    and not {"kokuyu", "hoan", "farm"} & records[k]["overlaps"].keys()
                    for k in r["lots"]
                ),
                "restricted",
            )
            require(
                r["floor"] == "pass"
                and r["road_m"] <= 1000
                and r["area"] >= 30000
                and r["cat"]
                and r["cat_grade"] <= 25
                and r["coverage_ratio"] == 1,
                "gates",
            )
            require(
                ("verify-doyu" in r["needs"]) == (name in d["listed"])
                and ("Kamikawa v2" in r["needs"]) == (r["version"] == "v2")
                and ("return_graded" in r["needs"]) == (r["mode"] == "graded")
                and ("mesh_src=G02-22" in r["needs"]) != r["both"]
                and ("tbar_flag" in r["needs"]) != r["tbar"],
                "decisions",
            )
            require(
                run.vertical(r) == (r["mode"], r["miss"])
                and (not r["miss"] or float(r["miss"]["shortfall_m"]) <= run.hb.MARGIN),
                "return",
            )
            parts = [sh.geometry.shape(d["shapes"][k]) for k in r["lots"]]
            g = sh.union_all(parts)
            require(
                c.digest(g)[:16] == r["id"]
                and g.covers(sh.Point(r["point"]))
                and all(c.digest(p) == k for k, p in zip(r["lots"], parts)),
                "geometry",
            )
            require(
                r["view"]["clear"]
                == sorted(
                    k
                    for k, v in r["view"]["margins"].items()
                    if v is not None and v >= inputs.MIN_VIEW_CLEARANCE_M
                ),
                "sight line",
            )
            require(
                r["tbar"] == bool(r.get("lift"))
                and (not r["tbar"] or g.covers(sh.geometry.shape(r["lift"]))),
                "lift",
            )
            if r["steep"] >= 100 or r.get("avoidance"):
                crs = core.local_crs(g)
                mask = core.to_metres(sh.geometry.shape(r["steep_mask"]), crs)
                routes = r.get("paths") or {k: d["lines"][v] for k, v in r["line_keys"].items()}
                paths = {k: core.to_metres(sh.geometry.shape(p), crs) for k, p in routes.items()}
                require(run.avoid(mask, paths)["verdict"] == "steep_warning", "steep")
            if r["selection"] == "shortlisted":
                selected.append(r)
            else:
                require(r["selection"] == "shared_lot" and r["shares"], "unexplained omission")
    for k, v in d["adjacent"].items():
        require(
            (v["status"] == "sliver_review") == run.sliver_review(v)
            and c.digest(sh.geometry.shape(d["shapes"][k])) == k,
            "adjoining lot",
        )
    selected.sort(key=run.rank)
    require([r["id"] for r in selected] == d["sites"] and len(set(d["sites"])) == len(selected), "rank")
    cards = b.read(inputs.FURANO_VERIFIED_CARDS)
    require(cards["cards"] == selected and cards["sites"] == d["sites"], "card drift")
    for name in ("adjacent", "shapes"):
        require(all(v == d[name][k] for k, v in cards[name].items()), "map drift")
    require((ROOT / inputs.FURANO_VERIFIED_PACKET).read_text() == run.packet(d), "packet")
    require((ROOT / inputs.FURANO_VERIFIED_LEDGER).read_text() == run.ledger(d), "ledger")


if __name__ == "__main__":
    data = inputs.cached_payload(inputs.FURANO_VERIFIED)
    validate(data)
    print("Run 123", len(data["audits"]), "audits", len(data["sites"]), "cards")
