"""Replay Run 119 lineage, gate decisions and post-shutdown queue offline."""

from collections import Counter
from pathlib import Path

import shapely as sh

import snowrecon_furano_midlot as run
from snowrecon_furano_midlot import inputs, m, b, c, f, require, fringe
from check_snowrecon_cache_complete import view_check
from check_snowrecon_fewlot_furano import digest


def check_sources(d, source):
    for k in ("controls", "amx", "header", "roads", "identity"):
        require(d[k] == source[k], k)
    require(d["reused"] == {**source["cached"], **source["native"]}, "source tiles")
    require(len(d["controls"]) == 3 and len(d["native"]) <= 3497, "native budget")
    require(d["peak_bytes"] <= 400 * run.MB, "scratch")
    ledger = d["downloads"]
    require(all(digest(i["sha256"]) and i["size"] > 0 for i in ledger), "download hashes")
    require(sum(i["size"] for i in ledger) == d["download_bytes"] <= 300 * run.MB, "download budget")
    ranges = [i for i in ledger if i["key"].startswith("bytes=")]
    require(0 < sum(i["size"] for i in ranges) <= 60 * run.MB, "AMX budget")
    require(all(digest(h) or h == "404" for h in d["native"].values()), "DEM1A pins")
    require(d["tbar"] == f.limits() and d["lane"] == "pending_moj", "policy")
    require(
        d["targets"] == {k: v["point"] for k, v in b.read(inputs.VIEW_FIRST)["targets"].items()},
        "targets",
    )


def check_growth(seed):
    a = seed["growth"]
    stages = ("intermediate", "added_area", "seam", "total_area", "capped", "selected")
    require(
        all(type(a[k]) is int and a[k] >= 0 for k in stages)
        and a["generated"] == sum(a[k] for k in stages),
        "growth accounting",
    )
    require(
        a["selected"] == len(seed["variants"]) <= run.CAP
        and (not a["capped"] or a["selected"] == run.CAP),
        "trial limit",
    )
    require(a["seam"] == len(a["seam_rejections"]), "overlap count")
    require(
        all(p["area_m2"] >= 0.005 and len(set(p["pair"])) == 2 for p in a["overlaps"]), "overlap area"
    )
    seen = set()
    for extra, indices in a["seam_rejections"]:
        require(all(0 <= i < len(a["seam_lots"]) for i in extra), "overlap lot index")
        group = frozenset(seed["lots"] + [a["seam_lots"][i] for i in extra])
        require(4 <= len(group) <= 6 and group not in seen, "overlap group")
        seen.add(group)
        require(
            indices
            and all(
                0 <= i < len(a["overlaps"]) and set(a["overlaps"][i]["pair"]) <= group for i in indices
            ),
            "overlap evidence",
        )


def check_seeds(d, source, rows):
    original = sorted((r for r in source["rows"] if run.eligible(r)), key=run.priority)
    require(len(d["seeds"]) == len(original), "seed census")
    references = {}
    for seed, ref in zip(d["seeds"], original):
        require(all(seed[k] == v for k, v in ref.items() if k != "gate"), "seed measurement")
        if seed["gate"] != "eligible":
            require(
                "variants" not in seed
                and seed["gate"] in {ref["gate"], "excluded", "station", "steep", "cat", "coverage"},
                "seed stop",
            )
            continue
        require(
            ref["gate"] == "return"
            and seed["floor"] == "pass"
            and seed["road_m"] <= 1000
            and seed["cat_max_deg"] <= 25
            and seed["steep"] < inputs.STEEP_LIMIT,
            "seed gates",
        )
        ids = seed["variants"]
        check_growth(seed)
        require(len(set(ids)) == len(ids), "duplicate selection")
        for key in ids:
            r = rows[key]
            references.setdefault(key, seed["fingerprint"])
            require(
                set(seed["lots"]) < set(r["lots"])
                and r["lot_count"] - seed["lot_count"] <= 3
                and r["town"] == seed["town"],
                "parent",
            )
            require(3 <= r["ha"] <= 3 * seed["ha"], "area")
        best = min(
            (rows[k] for k in ids if "median" in rows[k]),
            key=lambda r: (-m.best(r), r["lot_count"], r["fingerprint"]),
            default=None,
        )
        require(seed["best"] == (best and best["fingerprint"]), "best trial")
    require(
        list(references) == list(rows) and all(rows[k]["parent"] == p for k, p in references.items()),
        "trial order",
    )


def check_site(r, g, targets):
    mode, miss = run.classify(r)
    require(mode and (mode, miss) == (r["mode"], r["miss"]), "vertical")
    require(
        r["tier"] == ("discretion" if miss else "conditional") and r["lane"] == "pending_moj", "tier"
    )
    registry = ("上川", r["town"]) in b.japan.LISTED
    needs = fringe.resume.needs(mode == "natural", r["tbar"], None, registry)
    if r["version"] == "v2":
        needs.append("Kamikawa v2")
    if miss:
        needs.append("discretion")
    require(r["needs"] == needs + ["moj2026_audit"] and registry == r["registry"], "decisions")
    require(
        r["floor"] == "pass"
        and r["version"] in ("v1", "v2")
        and r["road_m"] <= 1000
        and g.covers(sh.Point(r["low"])),
        "access",
    )
    require(
        r["steep"] < inputs.STEEP_LIMIT and r["coverage_ratio"] == 1 and digest(r["dem1a_sha256"]),
        "terrain",
    )
    require(
        r["cat"] and r["cat_max_deg"] <= 25 and r["paths"]["cat"] and r["paths"]["descent"], "routes"
    )
    lift = r["paths"]["lift"]
    require(bool(lift) == r["tbar"] and (not lift or g.covers(sh.LineString(lift))), "lift")
    if mode == "graded":
        require(g.covers(sh.LineString(r["paths"]["descent"])), "graded line")
    view_check(r["view"], targets)


def check(d):
    source = inputs.cached_payload(inputs.FEWLOT_FURANO)
    check_sources(d, source)
    check_rows(d, source)
    require(d["summary"] == run.summary(d), "growth summary")
    if not d["sites"]:
        backup = d["backup"]
        info = backup["inventory"]
        with run.patch.object(m, "TOWNS", run.BACKUP):
            require(backup["cells"] == m.scope(), "backup cells")
        require(
            info["header"] == d["header"] and all(not h or digest(h) for h in info["amx"].values()),
            "backup AMX",
        )
        require(
            len(backup["native"]) + len(d["native"]) + 6 <= 3500
            and backup["peak_bytes"] <= 400 * run.MB,
            "backup caps",
        )
        ledger = d["downloads"] + backup["downloads"]
        require(
            all(digest(i["sha256"]) and i["size"] > 0 for i in ledger)
            and sum(i["size"] for i in ledger)
            == backup["download_bytes"] + d["download_bytes"]
            <= 300 * run.MB,
            "combined cap",
        )
        require(
            sum(i["size"] for i in ledger if i["key"].startswith("bytes=")) <= 60 * run.MB, "AMX cap"
        )
        for name, stats in info["census"].items():
            for s in stats:
                subset = [
                    r
                    for r in backup["variants"]
                    if r["town"] == name and r["lot_count"] == s["lot_count"]
                ]
                require(
                    len(subset) == s["prefiltered"]
                    and sum("coverage_ratio" in r for r in subset) == s["measured"],
                    "backup census",
                )
        check_rows(backup, None)
    require((inputs.ROOT / inputs.FURANO_MIDLOT_PACKET).read_text() == run.packet(d), "queue CSV")


def check_rows(d, source):
    rows = {r["fingerprint"]: r for r in d["variants"]}
    require(len(rows) == len(d["variants"]), "duplicate geometry")
    if source:
        check_seeds(d, source, rows)
    else:
        require(
            d["variants"] == sorted(d["variants"], key=lambda r: (r["km"], r["lot_count"], r["lots"])),
            "backup order",
        )
    lots = {k: sh.geometry.shape(v) for k, v in d["parcels"].items()}
    require(
        all(g.is_valid and c.digest(g) == k for k, g in lots.items())
        and set(lots) == {k for r in rows.values() for k in r["lots"]},
        "parcel geometry",
    )
    prior = sh.union_all(
        [sh.geometry.shape(g) for r in b.read(inputs.FURANO_FOLLOWUP)["cards"] for g in r["base"]]
    )
    winners = []
    for key, r in rows.items():
        require(
            (4 if source else 1)
            <= r["lot_count"]
            == len(set(r["lots"]))
            == len(r["lots"])
            <= (6 if source else 3),
            "lot count",
        )
        g = run.union(r["lots"], lots)
        require(c.digest(g) == key, "footprint")
        if r["gate"] in ("pending_moj", "shared_lot"):
            require(g.relate_pattern(prior, "F********"), "known site")
            check_site(r, g, set(d["targets"]))
            winners.append(r)
        elif r["gate"] in ("return", "relief"):
            require(run.classify(r) == (None, None), "missed return")
        else:
            require(
                r["gate"]
                in {
                    "land",
                    "seam",
                    "road",
                    "floor",
                    "steep",
                    "station",
                    "cat",
                    "lift",
                    "track",
                    "pending",
                    "no_data",
                    "coverage",
                },
                "unknown stop",
            )
    used = set()
    sites = []
    for r in sorted(winners, key=m.ranking):
        require(bool(used.intersection(r["lots"])) == (r["gate"] == "shared_lot"), "overlap")
        if r["gate"] == "pending_moj":
            sites.append(r["fingerprint"])
            used.update(r["lots"])
    require(sites == d["sites"] and len(sites) == len(d["queue"]), "selection")
    archives = {Path(a["url"]).name: a["sha256"] for a in b.read("scripts/snowrecon_moj2026.json")}
    for key, q in zip(sites, d["queue"]):
        require(
            all(q[k] == rows[key][k] for k in ("town", "lots", "fingerprint", "lane"))
            and archives[q["archive"]] == q["sha256"],
            "MOJ queue",
        )


if __name__ == "__main__":
    report = inputs.cached_payload(inputs.FURANO_MIDLOT)
    check(report)
    for k in ("seeds", "variants"):
        print(k, Counter(r["gate"] for r in report[k]))
    print("Pending audit", len(report["sites"]))
