"""Independently reconcile Run 93 inputs, parcels, map evidence and packet."""
import json
import re

import shapely as sh

import snowrecon_g02_22_resume as r
from snowrecon_g02_22_resume import b, bst, c, grid, inputs, old


def require(value, label):
    if not value:
        raise ValueError(label)


def source_rows(rows, towns):
    expected = {(name, index) for name, town in towns.items()
                for index, trial in enumerate(town["trials"]) if trial["gate"] == "limit"}
    for row in rows:
        item = row["town"], row["index"]
        require(item in expected, "duplicate or out-of-scope trial")
        expected.remove(item)
        trial = towns[item[0]]["trials"][item[1]]
        require(all(trial[k] == row[k] for k in ("stage", "outline", "km")), "Run 90 outline mismatch")
    require(not expected, "missing limit records")


def check_group(group, data, published):
    rows = data["rows"]
    towns = r.scope(group)
    source_rows(rows, towns)
    require(rows == sorted(rows, key=r.priority), "priority")
    cm = grid.depths({row["priority_cell"] for row in rows if row["priority_cell"]}, True, source=old.SOURCE)
    require(all(row["priority_cm"] == cm.get(row["priority_cell"]) for row in rows), "priority snow")
    require(r.totals(rows, towns) == data["towns"], "town totals")
    slots, tiles = r.CAPS[group]
    require(0 < data["slots"] <= slots and 0 < data["tiles"] <= tiles, "budget")
    if group == "otaru":
        for t in data["towns"].values():
            x = t["inputs"]
            require(x["measured"]*5 >= x["records"]*3, "Otaru group below 60% coverage")
    # One restoration MSR for each interrupted Run 90 corridor. Each station
    # consumes two extra slots. A post-measurement limit can still have a DEM.
    count = sum(row["stage"] == "component_trim" for row in rows)
    for row in rows:
        for trial in [row, *row.get("trims", [])]:
            require(re.fullmatch("[a-f0-9]{64}", trial["outline"]), "outline digest")
            if "coverage_ratio" in trial:
                count += 1
                require(0 <= trial["coverage_ratio"] <= 1 and trial["dem1a_sha256"], "coverage evidence")
            elif trial["gate"] in {"geometry", "blocked"}:
                count += 1
            else:
                require(trial["gate"] in {"limit", "repeat"}, "missing measurement")
            if "station" in trial:
                count += 2
            if trial["gate"] in ("passed", "discretion"):
                require((trial["gate"] == "discretion") == bool(trial.get("miss")), "miscounted exception")
                if trial["gate"] == "discretion":
                    require(trial["tbar"] is True and not towns[row["town"]]["registry"], "exception hold")
                key = trial["outline"]
                require(key not in published and trial["floor"] == "pass" and trial["cat"] and
                        trial["coverage_ratio"] == 1 and trial["steep"] < inputs.STEEP_LIMIT and
                        trial["road_m"] <= 1000, "failed gate")
                published[key] = group, row["town"], trial
    require(count == data["slots"], "MSR accounting")


def check_sites(sites, published):
    require(sites == sorted(sites, key=r.rank_key), "rank")
    recomputed = []
    used = old.Search({}).used | r.exclusions()
    inventory = {}
    if sites:
        mask = sh.union_all([sh.geometry.shape(s["map"]["base"]).envelope.buffer(.05) for s in sites])
        sh.prepare(mask)
        indices, pistes = b.layers(mask), b.ski_index()
    for site in sites:
        group, name, row = published.pop(site["fingerprint"])
        require(site["tier"] == ("discretion" if row["gate"] == "discretion" else "conditional"),
                "gate and card disagree")
        if site["tier"] == "discretion":
            require(site["needs"] == ["mesh_src=G02-22", "discretion"] and site["natural"] and
                    not site["flag"] and site["miss"] == row["miss"], "exception cannot stack")
        towns = r.scope(group)
        require(site["town"] == name and (site["lane"] == "verify-doyu") == towns[name]["registry"],
                "wrong municipality lane")
        parts = site["map"]["parcels"]
        require(all(set(p) == {"所在", "地番", "area_m2", "geometry"} for p in parts), "parcel attributes")
        keys = bst.parcel_keys(name, parts)
        require(len(keys) == len(parts) and keys and not keys & used, "duplicate lots")
        used.update(keys)
        # Match unrounded whole XML lots, in recorded order, before calling
        # the terrain pipeline again. Never use the published polygon as input.
        if name not in inventory:
            inventory[name] = [lot for w in old.windows({name:towns[name]}) for lot in old.load(w)[0]]
        candidates = [lot for lot in inventory[name] if bst.parcel_keys(name, [lot[1]]) & keys]
        by_key = {r.preview.audit.key(p): (g, p, sha) for g,p,sha in candidates}
        require(len(candidates) == len(by_key) == len(keys), "unresolved XML")
        base = [by_key[r.preview.audit.key(p)] for p in parts]
        g = sh.union_all([x[0] for x in base])
        require(c.digest(g) == row["outline"], "misplaced XML")
        clear, _ = b.filter_lots([x[0] for x in base], *indices[:2])
        require(len(clear) == len(keys), "A13 or farm overlap")
        replay = r.Resume(towns, group)
        result = replay.test_base(name, base, indices, pistes)
        require(result["gate"] == row["gate"] and all(row[k] == v for k,v in result.items()), "gate drift")
        recomputed.extend(replay.sites)
    r.rank(recomputed)
    r.context(recomputed)
    require(not published and json.loads(json.dumps(recomputed, allow_nan=False)) == sites, "site evidence")


def main():
    data = json.loads(r.REPORT.read_bytes())
    require(set(data) == {"_inputs","discretion_sha256","groups","sites"} and
            data["_inputs"] == inputs.stamp(r.DEPS, product=inputs.RESUME)
            and data["discretion_sha256"] == r.DISC_SHA, "stale resume")
    require(list(data["groups"]) == list(r.GROUPS), "group coverage")
    published = {}
    for group, result in data["groups"].items():
        check_group(group, result, published)
    check_sites(data["sites"], published)
    require(r.packet(data["sites"]).encode() == r.PACKET.read_bytes(), "packet changed")
    for path in (r.REPORT, r.PACKET):
        require(not re.search("所有者|氏名|登記名義|住所|owner|proprietor", path.read_text(), re.I), "private field")
    print("Run 93 checked", sum(len(g["rows"]) for g in data["groups"].values()),
          "deferred inputs and", len(data["sites"]), "audited sites")


if __name__ == "__main__":
    main()
