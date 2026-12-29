"""Scope, road-source and whole-MOJ checks for the standalone Run 98 preview."""

from collections import Counter
import hashlib
import json
import shapely as sh

import snowrecon_rankoshi_resume as run
from snowrecon_rankoshi_resume import A, B, C, require, inputs, resume, old, prior, b, bst, c
from check_snowrecon_niseko_g02_22 import privacy


def signature(row):
    return row["town"], row["stage"], row["outline"], row.get("parent")


def scope(groups):
    cells, trim, belt, roads = run.source_rows()
    require(tuple(groups) == run.GROUPS, "missing group")
    a = groups[A]["rows"]
    require([r.get("code") for r in a[:-1]] == [r["code"] for r in cells] and len(a) == 171, "A cells")
    require(signature(a[-1]) == signature(trim), "A trim")
    for row, source in zip(a, cells):
        require(
            row["town"] == run.NAME
            and row["stage"] == "survey"
            and all(row[k] == source[k] for k in ("niseko_km", "cm22", "relief_5a")),
            "survey source",
        )
        if row["gate"] == "limit":
            continue
        require(
            row["gate"] == "observed" and 0 < row["coverage_ratio"] <= 1 and row["sha256"],
            "survey measurement",
        )
        if b.lidar.MIN_COVERAGE <= row["coverage_ratio"] < 1:
            require("bounds" in row["gaps"], "cell bounds")
    require(all(r["gate"] == "observed" for r in a[:60]), "Rankoshi priority")
    expected = Counter(
        (r["town"], "trim", t["outline"], r["outline"]) if t else signature(r) for _, r, t in belt
    )
    rows = groups[B]["rows"]
    require(Counter(signature(r) for r in rows if r["stage"] != "expansion") == expected, "belt limits")
    corridors = {
        (r["town"], r["outline"]) for r in rows if r["stage"] == "component" and r["gate"] == "corridor"
    }
    for row in rows:
        if row["stage"] == "expansion":
            require((row["town"], row["parent"]) in corridors, "new seed")
        if row["gate"] == "coverage" and row["coverage_ratio"] >= b.lidar.MIN_COVERAGE:
            require("bounds" in row["gaps"], "missing bounds")
    prior_rows = {r["outline"]: r for r in roads}
    require(Counter(r["outline"] for r in groups[C]["rows"]) == Counter(prior_rows.keys()), "road scope")
    for row in groups[C]["rows"]:
        prev = prior_rows[row["outline"]]
        require(
            all(
                row[k] == prev[k]
                for k in (
                    "parent",
                    "base_cell",
                    "town",
                    "median",
                    "p25",
                    "dem1a_sha256",
                    "relief_1a",
                    "graded_3m",
                    "graded_5m",
                    "steep",
                )
            ),
            "Run 96 terrain",
        )
        require(
            not inputs.natural_pass(prev)
            and row["station"] == "ineligible: natural return"
            and row["votes"] is None,
            "station",
        )
        require(round(row["osm"]["distance_m"], 2) == prev["road_m"], "original access")
        best = min(row["osm"], row["gsi"], key=lambda x: x["distance_m"])
        require(
            row["road_m"] == best["distance_m"]
            and row["road_src"] == best["road_src"]
            and (row["gate"] == "road") == (not run.road_pass(row["road_m"])),
            "road threshold",
        )
    for name, group in groups.items():
        slots, tiles = run.CAPS[name]
        require(0 <= group["slots"] <= slots and 0 <= group["tiles"] <= tiles, "budget")
        require(group["funnel"] == run.funnel(group["rows"]), "funnel")
        for r in group["rows"]:
            if r["gate"] in ("passed", "discretion"):
                require(
                    r["coverage_ratio"] == 1
                    and r["cat"]
                    and r["floor"] == "pass"
                    and run.road_pass(r["road_m"]),
                    "gate",
                )
    return {
        r["outline"]: (k, r)
        for k, v in groups.items()
        for r in v["rows"]
        if r["gate"] in ("passed", "discretion")
    }


def check_roads(report):
    # Rebuild the MOJ parent and all 76 trims. Check the GSI digest for every
    # tile, including empty tiles, and independently call the station screen.
    cap = run.budget(A)
    data = run.rankoshi(cap)
    bases, idx, pistes = data
    trial = report["groups"][A]["rows"][-1]
    trial_check = run.Search({run.NAME: dict(registry=True, region=prior.REGION)}, cap, run.exclusions())
    result = trial_check.test_base(run.NAME, bases[trial["outline"]], idx, pistes)
    require(result.items() <= trial.items(), "deferred trim")
    roads, manifest = run.roads(data)
    require(json.loads(prior.bounds.serialize(roads)) == report["groups"][C], "road replay")
    require(manifest == json.loads(run.MANIFEST.read_bytes()), "GSI tile change")
    strongest = max(roads["rows"], key=lambda r: r["median"])
    base = bases[strongest["outline"]]
    g = run.geom(base)
    failed, ev = resume.preview.station.screen_station(
        run.NAME, g, {"base": g}, base, idx, policy=trial_check.policy, region=prior.REGION
    )
    require(
        failed == ["return"] and ev["dem"] == strongest["dem1a_sha256"] and "votes" not in ev,
        "station precondition",
    )
    print("Run 98 road replay OK", len(roads["rows"]), "trims", len(manifest), "GSI keys")


def check_sites(sites, passed):
    require(len(passed) == len(sites) and sites == sorted(sites, key=run.rank), "lead count/order")
    used = run.exclusions()
    for site in sites:
        group, row = passed.pop(site["fingerprint"])
        name = site["town"]
        listed = any(n == name for _, n in b.japan.LISTED)
        require(row["town"] == name and site["lane"] == ("verify-doyu" if listed else "base"), "lane")
        require(site["tier"] == ("discretion" if row["gate"] == "discretion" else "conditional"), "tier")
        require(
            site["audit"]["status"] in inputs.PASSING
            and site["audit"]["lane"] == site["lane"]
            and not site["audit"]["fixes"],
            "audit",
        )
        require(
            site["needs"] == resume.needs(site["natural"], not site["flag"], site["miss"], listed),
            "minimal needs",
        )
        parts = site["map"]["parcels"]
        require(parts and all(set(p) == {"地番", "所在", "geometry", "area_m2"} for p in parts), "fields")
        if name == run.NAME:
            windows = [prior.window(name, run.pinned(run.R96)["towns"][name])]
        else:
            source = old.result_town(inputs.cached_payload(inputs.CURRENT_SEARCH)["groups"], name)
            windows = list(old.windows({name: source}))
        keys = bst.parcel_keys(name, parts)
        lots = [lot for w in windows for lot in old.load(w)[0] if bst.parcel_keys(name, [lot[1]]) & keys]
        by_key = {resume.preview.audit.key(lot[1]): lot for lot in lots}
        require(len(lots) == len(by_key) == len(keys) == len(parts), "unresolved lot")
        base = [by_key[resume.preview.audit.key(p)] for p in parts]
        g = run.geom(base)
        require(c.digest(g) == row["outline"], "whole lot")
        mask = g.envelope.buffer(0.05)
        sh.prepare(mask)
        idx = b.layers(mask)
        clear, _ = b.filter_lots([lot[0] for lot in base], *idx[:2])
        require(len(clear) == len(base), "A13/farm")
        runner = run.Search({name: dict(registry=listed, region=prior.REGION)}, run.budget(group), used)
        replay = runner.test_base(name, base, idx, b.ski_index())
        require(replay.items() <= row.items() and len(runner.sites) == 1, "gate replay")
        actual = runner.sites[0]
        for k in (
            "median",
            "p25",
            "graded",
            "relief",
            "steep",
            "low",
            "road_m",
            "access",
            "tier",
            "needs",
            "snow",
            "miss",
            "km",
        ):
            require(actual[k] == site[k], k)
        for k in ("base", "parcels", "cat", "natural", "track", "tbar"):
            require(json.loads(prior.bounds.serialize(actual["map"][k])) == site["map"][k], k)
    require(not passed, "missing handoff")


def main():
    report = json.loads(run.REPORT.read_bytes())
    require(
        set(report) == {"provenance", "pins", "packet_sha256", "manifest_sha256", "groups", "sites"},
        "schema",
    )
    require(
        report["pins"] == json.loads(json.dumps(run.PINS)) and report["provenance"] == run.stamp(), "inputs"
    )
    for label, path in [("packet", run.PACKET), ("manifest", run.MANIFEST)]:
        require(hashlib.sha256(path.read_bytes()).hexdigest() == report[label + "_sha256"], label)
    for path in (run.MANIFEST, run.PACKET, run.REPORT, run.REPORT.with_suffix(".html")):
        privacy(path.read_text())
    passed = scope(report["groups"])
    for name, group in report["groups"].items():
        print(name, group["funnel"]["total"])
        for key in group["missing_z17"]:
            require(b.lidar.load(*key, 17) is None, "changed missing tile")
    require(run.packet(report["sites"]) == run.PACKET.read_text(), "packet")
    check_roads(report)
    check_sites(report["sites"], passed)
    print("Run 98 verified", len(report["sites"]), "audited preview leads")


if __name__ == "__main__":
    main()
