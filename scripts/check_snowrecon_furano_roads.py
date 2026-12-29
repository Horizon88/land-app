"""Offline checks plus a full reconstruction of Run 97 using pinned inputs."""

import hashlib
import json
import re

import shapely as sh

import snowrecon_furano_roads as run
from snowrecon_furano_roads import ROOT, b, bst, c, require, resume


def public(obj):
    if isinstance(obj, dict):
        for key, value in obj.items():
            require(
                not re.search(
                    r"owner|proprietor|address|氏名|所有者|住所|登記名義|mesh_src|policy",
                    key,
                    re.IGNORECASE,
                )
                or key.startswith(("scripts/", "docs/", "data/")),
                "personal or objective field",
            )
            public(value)
    elif isinstance(obj, list):
        for value in obj:
            public(value)


def check(doc, pins, body):
    public(doc)
    require(doc["_inputs"] == run.stamps(pins, body), "stale inputs")
    rows = run.scope()
    require(
        set(doc["cells"]) == {k for k, v in rows.items() if v["screen"] == "road"},
        "census",
    )
    for code, r in doc["cells"].items():
        for k, v in rows[code].items():
            require(r[k] == v, code + " source " + k)
        require(r["osm_m"] > 2000, code + " OSM")
        if r.get("tile"):
            require(
                pins[r["tile"]] == r["sha256"] and b.scan.public_rdcl(r),
                code + " road metadata",
            )
            box = b.climate.mesh_cell(code)
            crs = b.core.local_crs(box)
            dist = b.core.to_metres(box, crs).distance(
                b.core.to_metres(sh.geometry.shape(r["segment"]), crs)
            )
            require(abs(dist - r["gsi_m"]) < 1e-6, code + " GSI distance")
        eligible = run.road_gate(r["osm_m"], r["gsi_m"], r)
        require(
            r["admitted"] == (r["v1"] == "pass" and eligible == "gsi"),
            code + " admission",
        )
    for group, d in doc["groups"].items():
        slots, tiles = run.CAPS[group]
        require(d["slots"] <= slots and d["tiles"] <= tiles, group + " budget")
        for code in d["queue"]:
            r = rows[code]
            require(r["v1"] == "pass" and r["town"] in run.GROUPS[group], "queue")
            if d["backup"]:
                require(
                    group == "furano-core" and r["screen"] == "parcel_unknown",
                    "backup scope",
                )
            else:
                require(doc["cells"][code]["admitted"], "outside admission")
        if group == "furano-core" and not d["backup"]:
            measured = {k for t in d["towns"].values() for k in t["measured"]}
            require(len(measured) >= 0.6 * len(d["queue"]), "core coverage")
    require(body == run.packet(doc["sites"]), "packet mismatch")
    if not doc["sites"]:
        return
    used, hashes = run.claimed()
    for s in doc["sites"]:
        name = s["town"]
        registry = any(town == name for _, town in b.japan.LISTED)
        require((s["lane"] == "verify-doyu") == registry, "lane")
        require(
            s["needs"]
            == resume.needs(s["natural"], not s["flag"], s["miss"], registry),
            "needs",
        )
        require(
            s["snow"][run.SOURCE]["verdict"] == "pass" and s["road_m"] <= 1000,
            "base gate",
        )
        require(
            s["audit"]["status"] in run.inputs.PASSING and not s["audit"]["fixes"],
            "MOJ audit",
        )
        parts = s["map"]["parcels"]
        refs = bst.parcel_keys(name, parts)
        lots = [sh.geometry.shape(p["geometry"]) for p in parts]
        lot_ids = {c.digest(g) for g in lots}
        require(not (used & refs or hashes & lot_ids), "prior lot")
        used.update(refs)
        hashes.update(lot_ids)
        forest = b.scan.forest_index(sh.union_all(lots).envelope.buffer(0.001))
        require(not b.filter_lots(lots, forest, sh.STRtree([]))[1], "A13 veto")


if __name__ == "__main__":
    doc = json.loads((ROOT / run.REPORT).read_bytes())
    pins = json.loads((ROOT / run.MANIFEST).read_bytes())
    body = (ROOT / run.PACKET).read_text()
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="validate committed evidence without the field cache")
    check(doc, pins, body)
    if parser.parse_args().offline:
        print(len(pins), "pinned tiles,", len(doc["cells"]), "road cells, offline evidence OK")
        raise SystemExit(0)
    for key, pin in pins.items():
        raw = b.scan.road_tile(key)
        require(
            (hashlib.sha256(raw).hexdigest() if raw else "404") == pin,
            "tile drift " + key,
        )
    # The replay also repeats bst.evaluate on complete MOJ lots and compares
    # exact final access, terrain, station, audit, needs and trial order.
    replay, manifest, csv_text = run.build()
    require(run.encode(replay) == (ROOT / run.REPORT).read_text(), "report drift")
    require(pins == manifest and body == csv_text, "manifest or packet drift")
    print(
        len(pins), "pinned tiles,", len(doc["cells"]), "road cells, complete replay OK"
    )
