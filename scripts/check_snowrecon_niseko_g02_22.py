"""Run 96 census, exact MOJ replay and publication checks."""

import json
import re
import math
import shapely as sh

import snowrecon_niseko_g02_22 as run
from snowrecon_niseko_g02_22 import b, bst, c, inputs, old, resume


def require(value, reason):
    if not value:
        raise ValueError(reason)


def privacy(text):
    require(
        not re.search("所有者|氏名|登記名義|住所|owner|proprietor|name_of|address", text, re.I),
        "private field",
    )


def check_lane(site):
    require(site["lane"] == "verify-doyu" and site["tier"] == "conditional", "registry hold")
    require(
        site["audit"]["lane"] == site["lane"] and site["audit"]["status"] in inputs.PASSING, "lot audit"
    )
    require(site["snow"][old.SOURCE]["verdict"] == "pass", "current floor")
    require(
        site["needs"] == resume.needs(site["natural"], not site["flag"], site["miss"], True),
        "minimal switches",
    )
    require(
        site["steep"] < inputs.STEEP_LIMIT
        and site["relief"] >= inputs.RETURN_MIN
        and site["road_m"] <= 1000,
        "gates",
    )
    natural = inputs.natural_pass(site)
    require(
        natural == site["natural"]
        and (natural or all(v is not None and v >= inputs.RETURN_MIN for v in site["graded"])),
        "return",
    )


def check_scope(report):
    require(set(report) == {"_inputs", "book_commit", "book_sha256", "towns", "sites"}, "schema")
    require(report["_inputs"] == inputs.stamp(inputs.dependencies(inputs.NISEKO_SEARCH), product=inputs.NISEKO_SEARCH), "stale inputs")
    require((report["book_commit"], report["book_sha256"]) == (run.BOOK, run.BOOK_SHA), "book pin")
    previous = inputs.cached_payload(inputs.CURRENT_SEARCH)["groups"]
    known = {name for group in previous.values() for name in group["towns"]}
    require(tuple(report["towns"]) == run.TOWNS and not known.intersection(run.TOWNS), "old search overlap")
    census = run.census()
    passed = {}
    for name, town in report["towns"].items():
        wanted = census[name]
        cells = {r["code"]: r for r in town["cells"]}
        require(
            town["census"] == wanted["census"]
            and town["threshold_cm"] == wanted["threshold_cm"]
            and town["lift"] == wanted["lift"],
            "census",
        )
        require(len(cells) == len(town["cells"]) == len(wanted["cells"]), "cell count")
        for r in wanted["cells"]:
            require(cells[r["code"]].items() >= r.items() and r["margin_cm"] >= 0, "nonpassing cell")
        require(town["cells"] == sorted(town["cells"], key=run.priority), "cell order")
        if name == run.TOWNS[0]:
            require(
                all(
                    r["native"]["gate"] == "observed" for r in town["cells"][: math.ceil(0.6 * len(cells))]
                ),
                "Niseko minimum",
            )
        slots, tiles = run.CAPS[name]
        require(
            town["slots"] <= slots
            and town["assembly_tiles"] + town["view_tiles"] <= town["tiles"] <= tiles,
            "budget",
        )
        require(town["funnel"] == run.summarize(town), "funnel")
        require(
            town["paths"] == town["funnel"]["stages"]["bst"]["records"]
            and town["inventory"].get("relief", 0) == town["funnel"]["stages"]["component"]["records"],
            "skipped input",
        )
        require(town["archive_sha256"] == run.window(name, town)[1]["sha256"], "MOJ pin")
        for x, y in town["missing_z17"]:
            require(b.lidar.load(x, y, 17) is None, "missing tile changed")
        for r in town["trials"]:
            require(r["town"] == name and r["cells"] and set(r["cells"]) <= cells.keys(), "outside search")
            if r["gate"] == "coverage":
                require(
                    "gaps" in r
                    and (("bounds" in r["gaps"]) == (r["coverage_ratio"] >= b.lidar.MIN_COVERAGE)),
                    "coverage backup",
                )
            if r["gate"] == "passed":
                require(
                    r["outline"] not in passed and r["coverage_ratio"] == 1 and r["base_cell"] in cells,
                    "base evidence",
                )
                passed[r["outline"]] = r
        print(name, town["funnel"]["all"], flush=True)
    return passed


def replay(report, passed):
    used = run.reserved()
    checked = []
    for site in report["sites"]:
        check_lane(site)
        name = site["town"]
        trial = passed.pop(site["fingerprint"])
        require(trial["town"] == name and site["cell"] == trial["base_cell"], "station")
        w = run.window(name, report["towns"][name])
        rows, _ = old.load(w)
        parcels = site["map"]["parcels"]
        require(all(set(p) == {"所在", "地番", "geometry", "area_m2"} for p in parcels), "lot schema")
        keys = bst.parcel_keys(name, parcels)
        hashes = run.book_hashes([site])
        require(
            len(keys) == len(hashes) == len(parcels) > 0 and not used.intersection(hashes), "shared lot"
        )
        used.update(hashes)
        candidates = [lot for lot in rows if bst.parcel_keys(name, [lot[1]]) & keys]
        by_key = {resume.preview.audit.key(x[1]): x for x in candidates}
        require(len(candidates) == len(by_key) == len(keys), "incomplete MOJ evidence")
        base = [by_key[resume.preview.audit.key(p)] for p in parcels]
        g = sh.union_all([x[0] for x in base])
        require(c.digest(g) == site["fingerprint"], "outline")
        mask = w[2].envelope.buffer(0.05)
        sh.prepare(mask)
        indices = b.layers(mask)
        clear, _ = b.filter_lots([x[0] for x in base], *indices[:2])
        require(len(clear) == len(base), "A13 or farmland")
        runner = run.Search(name)
        result = runner.test_base(name, base, indices, b.ski_index())
        require(result["gate"] == "passed" and result.items() <= trial.items(), "replay")
        run.sight_lines(runner.sites[0], runner.budget)
        checked.extend(runner.sites)
    run.enrich(checked)
    require(not passed and json.loads(run.bounds.serialize(checked)) == report["sites"], "card evidence")
    require(run.PACKET.read_text() == run.packet(checked), "packet")


def main():
    text = run.REPORT.read_text()
    privacy(text + run.PACKET.read_text())
    report = json.loads(text)
    replay(report, check_scope(report))
    print("Whole-lot registry replay OK", len(report["sites"]), "verified 0")


if __name__ == "__main__":
    main()
