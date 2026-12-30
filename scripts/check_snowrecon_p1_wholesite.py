"""Offline checks for the Run 133 archive census and selected replays."""

from collections import Counter
import json
import snowrecon_p1_wholesite as run
from snowrecon_stale import changes
from snowrecon_p1_wholesite import require


def check():
    d = json.loads(run.REPORT.read_bytes())
    m = d["manifest"]
    require(changes(run.inputs.P1_WHOLESITE) == [], "stale survey")
    require(
        m["book"]
        == dict(
            commit=run.PIN,
            json="7f3aefe26feabea4f4a7b7246b23a8abbb158b0967ed13fab55fd975b9e659c6",
            csv="5e448da3d97e547a15a81863483ea5755a66f1cfc8d3582aaf0eff06c05ab93b",
        ),
        "worklist pin",
    )
    require(
        run.packet(d) == run.CSV.read_text() and d["proposal"] == run.NOTICE, "packet"
    )
    pins = {r["url"]: r["sha256"] for r in run.b.read(run.view.MOJ)}
    for r in m["archives"].values():
        require(pins[r["url"]] == r["sha256"], "archive")
    require(len(m["downloaded"]) <= 5000 and len(m["jma"]) <= 200, "budget")
    for k, h in m["downloaded"].items():
        require(h == "unavailable" or m["tiles"][k] == h, "tile")
    lots = d["lots"]
    sources = {r["sha256"] for r in m["archives"].values()}
    require(len(lots) == len(set(l["hash"] for l in lots)) == 7624, "lot inventory")
    for l in lots:
        require(
            l["pin"] in sources
            and set(l["ref"]) == {"所在", "地番"}
            and run.kind(l) == l["kind"],
            "lot",
        )
        for key, (area, pct, width) in l["overlaps"].items():
            require(abs(area / l["area"] * 100 - pct) < 1e-7 and width >= 0, "overlap")
            if key in l["review"]:
                require(width <= 5, "sliver width")
    require(len(d["sites"]) == 60 and "HB-035" not in d["sites"], "P1")
    totals = Counter()
    tested = set()
    all_rows = 0
    rings = Counter()
    for ident, s in d["sites"].items():
        require(s["id"] == ident and len(s["travel"]) == 7 and not s["pending"], "site")
        a = s["snow"]
        obs = a["stations"]
        require(len(obs) in (2, 3) and obs[0]["km"] <= obs[1]["km"], "nearest stations")
        for r in obs:
            require(
                r["source"] in m["jma"]
                and r["elevation"] - s["original"]["base_m"] == r["delta_m"],
                "station pin",
            )
        chosen = next(r for r in obs if abs(r["delta_m"]) <= 150)
        require(
            chosen["elevation_match"] and chosen["period"] == "1991–2020",
            "matching normal",
        )
        require(
            a["mesh_station_disagree"]
            == run.disagree(a["mesh"]["G02-22"], chosen["cm"]),
            "comparison",
        )
        ring = set()
        for i, n, gap, _ in s["ring"]:
            require(
                i not in ring and n == (0 if i in s["lots"] else 1 if gap <= 30 else 2),
                "adjacency",
            )
            ring.add(i)
            rings[n] += 1
        require(set(s["lots"]) <= ring, "source lots")
        seen = set()

        def block(ids):
            key = tuple(ids)
            require(
                1 <= len(ids) <= 5
                and sorted(set(ids)) == ids
                and set(ids) <= ring
                and key not in seen,
                "block",
            )
            seen.add(key)
            require(
                all(
                    lots[i]["kind"]
                    in ("clearable", "ski-through only", "sliver_review")
                    for i in ids
                ),
                "prohibited lot",
            )

        for ids in s["untested"]:
            block(ids)
            require(len(ids) > max(3, s["lot_count"] + 1), "missing preferred block")
        totals["untested"] += len(s["untested"])
        for key, r in s["blocks"].items():
            block(r["lots"])
            tested.add(tuple(r["lots"]))
            require(
                run.sha("+".join(lots[i]["hash"] for i in r["lots"]).encode())[:16]
                == key,
                "block hash",
            )
            totals[r["reason"]] += 1
            require(
                "error" not in r and r["reason"] != "measurement_pending",
                "incomplete replay",
            )
            require(r["delta"] == run.delta(r, s["original"]), "delta")
            expected = (
                set(s["lots"]) != set(r["lots"])
                and not r["stops"]
                and run.improvement(r, s)
            )
            require(
                expected == (key in s["improvements"]) == (r["reason"] == "proposed"),
                "proposal",
            )
            if not expected:
                continue
            require(
                r["audit"] == "ok"
                and len(r["travel"]) == 7
                and r["coverage_ratio"] == 1
                and r.get("cat_max_deg", 90) <= 25
                and r["road_m"] <= 1000
                and r["steep_test"]["verdict"] != "fail",
                "gates",
            )
            for i in r["lots"]:
                l = lots[i]
                require(
                    "kokuyu" not in l["overlaps"]
                    and ("hoan" in l["overlaps"]) == (l["hash"] in r["ski_only"]),
                    "base forest",
                )
        missing = {i for i, n, *_ in s["ring"] if n == 1} - {
            i for ids in seen for i in ids
        }
        require(set(map(int, s["not_combined"])) == missing, "first ring omission")
        for i, n, gap, _ in s["ring"]:
            if i in missing:
                entry = s["not_combined"][str(i)]
                require(
                    entry["reason"]
                    and entry["gap_m"] == gap
                    and set(map(int, entry["edges_m"])) == set(s["lots"])
                    and entry["shared_edge_m"] == max(entry["edges_m"].values()),
                    "missing edge evidence",
                )
        totals["neighbours_not_combined"] += len(missing)
        all_rows += len(seen)
        require(
            sorted(s["improvements"], key=lambda k: run.choice(k, s["blocks"]))
            == s["improvements"],
            "priority",
        )
    require(
        rings == {0: 166, 1: 1848, 2: 12192}
        and totals == d["totals"]
        and all_rows == 221651,
        "ledger",
    )
    require(
        Counter(map(len, tested)) == {1: 130, 2: 215, 3: 1409, 4: 335, 5: 245},
        "replay inventory",
    )
    print(
        "60 sites,",
        all_rows,
        "blocks,",
        len(tested),
        "unique replays,",
        totals["untested"],
        "untested,",
        totals["proposed"],
        "site/block proposals",
    )


if __name__ == "__main__":
    check()
