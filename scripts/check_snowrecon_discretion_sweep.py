"""Offline reconciliation. --sources also checks the two pinned out-of-tree reports."""

import argparse
import json
import re
import snowrecon_discretion_sweep as s
from snowrecon_discretion_sweep import inputs, require, ROOT


def validate(d, external=False):
    require(
        d["margin"] == s.hb.MARGIN == 5 and d["pitch_max_lots"] == s.LOT == 9, "policy"
    )
    require(d["pins"] == s.PINS and d["refs"] == s.REFS, "pins")
    docs = s.sources() if external else {}
    for name, h in s.PINS.items():
        path = ROOT / f"docs/snowrecon_{name}.json"
        if name not in s.REFS or (path.exists() and s.view.digest(path) == h):
            require(s.view.digest(path) == h, "source drift")
            docs[name] = json.loads(path.read_bytes())
    counts, near = s.sweep(docs)
    for name, count in counts.items():
        count["discretion"] = sum(
            name in (r["source"], r.get("also")) for r in d["rows"]
        )
        require(count == d["counts"][name], "count drift " + name)
    manifest = d["manifest"]
    require(
        len(set(d["downloaded"])) == len(d["downloaded"]) <= 2000
        and d["peak_bytes"] <= 750000000,
        "limits",
    )
    for k, h in manifest.items():
        require(
            s.native.KEY.fullmatch(k)
            and (h == "404" or re.fullmatch("[0-9a-f]{64}", h)),
            "tile",
        )
        if external and h != "404":
            candidates = (
                s.view.native_path(k),
                s.previous.cached(k),
                s.native.CACHE / (h + ".png"),
            )
            require(
                any(f.is_file() and s.view.digest(f) == h for f in candidates),
                "cached DEM1A drift " + k,
            )
    ring = docs[s.RING]
    pending = [
        r
        for name in [s.RING, "backlog_105"]
        for r in docs[name]["rows"]
        if r["gate"] in ("pending", "dem1a_pending")
    ]
    allowed = (
        set(ring["controls"])
        .union(s.CAT_REPLAY)
        .union(*(r["missing"] for r in pending))
    )
    require(
        set(d["downloaded"]) <= allowed and len(d["pending"]) == len(pending),
        "network scope",
    )
    if d["preflight"] != "ok":
        require(
            not d["rows"] and all(r["gate"] == "dem1a_pending" for r in d["pending"]),
            "preflight hold",
        )
        return
    require(
        all(manifest[k] == ring["manifest"][k] for k in ring["controls"]), "controls"
    )
    require(
        d["cat_replay"] == s.CAT_REPLAY
        and all(manifest.get(k) == v for k, v in s.CAT_REPLAY.items()),
        "cat pin",
    )
    ids = {v["id"]: v for v in reversed(near)}
    rows = d["rows"] + d["frontier"]
    require(len(ids) == len(rows) and set(ids) == {r["id"] for r in rows}, "inventory")
    require(sorted(d["rows"], key=s.rank) == d["rows"], "rank")
    for r in rows:
        ref = ids[r["id"]]
        for key in ("source", "path", "lots", "lot_count", "town", "vertical"):
            require(r[key] == ref[key], "source mismatch " + key)
        members = [s.sh.geometry.shape(x) for x in r["members"]]
        shape = s.sh.geometry.shape(r["geometry"])
        require(
            [s.c.digest(x) for x in members] == r["lots"]
            and s.sh.union_all(members).equals(shape)
            and s.c.digest(shape) == r["outline"],
            "assembly identity",
        )
        original = ref["record"]
        require(
            [r["relief"], r["median"], r["p25"], *r["graded"]]
            == [
                original[k]
                for k in ("relief_1a", "median", "p25", "graded_3m", "graded_5m")
            ],
            "vertical evidence",
        )
        g = r["gates"]
        for k in ("steep", "road_m", "coverage_ratio", "floor", "tbar", "cat"):
            if k in ref["record"]:
                require(g[k] == ref["record"][k], "gate changed " + k)
        if r in d["frontier"]:
            require("tier" not in r and r["stop"], "hold")
            continue
        require(
            0 <= r["cat_max_grade"] <= 25
            and r["cat_km"] > 0
            and len(r["cat_path"]) > 1
            and all(k in manifest and manifest[k] != "404" for k in r["cat_keys"]),
            "cat evidence",
        )
        require(
            len(set(r["cat_keys"])) == len(r["cat_keys"]) > 0
            and len(r["lots"]) == len(set(r["lots"])) == r["lot_count"],
            "count",
        )
        if r["town"] == "倶知安町":
            require(set(s.CAT_REPLAY) <= set(r["cat_keys"]), "missing replay key")
        amx = r["source"] == s.RING
        require(
            g["station"]
            and g["cat"]
            and g["steep"] < inputs.STEEP_LIMIT
            and g["coverage_ratio"] == 1
            and g["road_m"] <= 1000
            and g["ski_clear"]
            and g["land"] in ("none", "notice")
            and g["forest_clear"],
            "gates",
        )
        require(g["audit"] == ("pending_moj" if amx else True), "audit")
        if amx:
            geom = s.sh.union_all([a[0] for a in s.amx(ring, r["lots"])])
            require(
                r["lane"] == "pending_moj"
                and "refs" not in r
                and geom.equals(s.sh.geometry.shape(r["geometry"])),
                "AMX",
            )
        elif r["town"] in s.b.VERIFY_TOWNS:
            require(r["lane"] == "verify-doyu" and "refs" not in r, "registry hold")
        expected = s.fringe.resume.needs(
            r["vertical"]["mode"] == "natural",
            g["tbar"],
            None,
            r["town"] in s.b.VERIFY_TOWNS,
        )
        require(
            r["needs"]
            == expected + (["moj2026_audit"] if amx else []) + ["discretion"],
            "needs",
        )
        result = s.classify(ref["record"], r["vertical"]["mode"], g["floor"], True)
        require(result["tier"] == r["tier"] == "discretion", "tier")
    by_id = {r.get("fingerprint") or "+".join(r["lots"]): r for r in pending}
    require(set(by_id) == {r["id"] for r in d["pending"]}, "pending inventory")
    for r in d["pending"]:
        orig = by_id[r["id"]]
        require(r["town"] == orig["town"] and "tier" not in r, "pending identity")
        if r["gate"] in ("pending", "dem1a_pending"):
            require(
                r["missing"] and all(s.native.KEY.fullmatch(k) for k in r["missing"]),
                "missing keys",
            )
        else:
            require(r.get("measurement", r).get("dem1a_sha256"), "measurement")
        if r["lot_count"] > s.LOT:
            require(r["pitch"] == "not pitched", "lot policy")
    for amx, suffix in [(False, ""), (True, "_pending_moj")]:
        path = ROOT / f"data/snowrecon_discretion_sweep{suffix}.csv"
        require(path.read_bytes() == s.packet(d["rows"], amx).encode(), "packet drift")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--sources", action="store_true")
    d = inputs.cached_payload(inputs.DISCRETION_SWEEP)
    validate(d, p.parse_args().sources)
    print(
        len(d["rows"]),
        "discretion,",
        len(d["frontier"]),
        "held,",
        len(d["pending"]),
        "queue records,",
        len(d["manifest"]),
        "tile outcomes",
    )
