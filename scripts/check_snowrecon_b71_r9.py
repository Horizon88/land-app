"""Reconcile every hill, reservation, growth combination and native search stop offline."""

from pathlib import Path
from collections import Counter
import numpy as np
import shapely as sh
from snowrecon_b71_r7_scope import read, sha, seeds
from snowrecon_stale import changes
from check_snowrecon_privacy import check_b71_r9
import snowrecon_inputs as inp


def digest(g):
    rounded = sh.transform(g, lambda xy: np.round(xy, 6))
    return sha(sh.to_wkb(sh.normalize(rounded), byte_order=1))


def connected(a, lots, held):
    assert set(a["lots"]) == set(lots) and held.isdisjoint(lots)
    assert a["ids"] == sorted(k for k, v in lots.items() if not v["stop"])
    assert all(v["gap"] <= 5 for v in lots.values())
    geos = [sh.geometry.shape(lots[h]["geometry"]) for h in a["ids"]]
    adj = [set() for _ in geos]
    for i, j in a["edges"]:
        adj[i].add(j)
        adj[j].add(i)
    # Independent breadth-first enumeration includes every one- and two-lot growth step.
    level = {(i,) for i in range(len(adj))}
    expected = level.copy()
    for size in range(2, 6):
        level = {tuple(sorted((*s, j))) for s in level for i in s for j in adj[i] if j not in s}
        expected.update(level)
    stops = Counter()
    for i, (group, length, drop) in enumerate(a.get("tests", [])):
        expected.remove(tuple(group))
        assert digest(sh.union_all([geos[j] for j in group])) not in held
        z = [a["heights"][j] for j in group]
        assert drop == (max(p[1] for p in z) - min(p[0] for p in z) if all(z) else None)
        if length < 300:
            stops["length"] += 1
        elif drop is not None and drop < 145:
            stops["relief"] += 1
        else:
            t = a["fits"][str(i)]
            assert t["reason"] == "cross" and t["actual"] > 8 and t["valid"] == t["pixels"]
            assert not t["fit"]["capped"] and not t["fit"]["fit_count"]
            stops["cross"] += 1
    assert not expected
    return stops


def check():
    check_b71_r9()
    for p in (inp.B71_R9, inp.B71_R9_LEDGER):
        assert not changes(p), changes(p)
    data = read(inp.B71_R9)
    ledger = read(inp.B71_R9_LEDGER)
    scope = read("scripts/snowrecon_b71_r9_scope.json")
    for name, pin in scope["pins"].items():
        assert sha(Path(name).read_bytes()) == pin, name
    held = set(scope["reserved"])
    assert len(held) == 5102
    parent = read(inp.B71_R8_LEDGER)
    prior = {d["id"]: d for d in read(inp.B71_R8)["rows"]}
    rows = {d["id"]: d for d in data["rows"]}
    assert len(rows) == len(data["rows"]) == len(data["ranking"]) == 154
    assert rows.keys() == prior.keys() == set(data["ranking"])
    assert data["counts"] == Counter(t["verdict"] for t in rows.values())
    assert list(data["counts"].values()) and not {"pass", "road review", "lead"} & set(data["counts"])
    assert all(len(x["travel"]) == 7 for x in seeds() if x["id"] in rows)
    assert data["budget"]["minimumFreeBytes"] >= 6 * 2**30
    for key, prefix, limit in [("dem", "dem1a", 3000), ("road", "16-", 300)]:
        assert data["budget"][key] == sum(k.startswith(prefix) for k in ledger["new"]) <= limit
    windows = read("docs/snowrecon_b71_r9_windows.json")["rows"]
    assert len(windows) == 86 and windows.keys() == scope["windows"].keys() == {
        k for k, d in prior.items() if d["verdict"] == "unresolved (hill window limit)"
    }
    for k, h in windows.items():
        land = h["land"]
        parts = [
            sh.geometry.shape(t["geometry"]) for t in [land, *land["layers"].values()] if t["geometry"]
        ]
        merged = sh.union_all(parts)
        assert merged.symmetric_difference(sh.geometry.shape(h["window"])).area < 1e-13, k
        assert abs(sum(g.area for g in parts) - merged.area) < 1e-13
    gaps = [k for k, d in prior.items() if d["verdict"] == "unresolved (void)"]
    assert Counter(rows[k]["gap"]["kind"] for k in gaps) == dict(
        empty=12, partial=6, **{"route void": 1, "snow unknown": 1}
    )
    for k, d in rows.items():
        if "gap" in d:
            assert d["gap"]["pixels"] == d["pixels"] - d["valid"]
            assert d["gap"]["bytes"] == sum(ledger["pins"][t][1] for t in d["keys"])
        if "subset" in d:
            assert d["verdict"].startswith("closed") and d["actual"] == 134.76
        if "blocks" in d:
            assert d["blocks"] == [200] * 6 + [167] and not d["fit"]["capped"]
            trials = parent["trials"][k] + ledger["trials"][k]
            assert [t["metrics"]["index"] for t in trials] == list(range(2367))
            assert all(t["metrics"]["status"] == "return" for t in trials)
            assert d["vote"]["median"] == 118.40752191327772
    assert ledger["parentReplay"] == parent["replay"]
    ax = "B71-R6-3c8ed6f366d6"
    top = sorted(
        (k for k in windows if rows[k]["verdict"] == "fail"), key=lambda k: rows[k]["relative"]
    )[:10]
    assert set(ledger["replay"]) == set(top + [ax])
    assert len(ledger["roads"][ax]) == 978 and all(r["exact"] for r in ledger["roads"][ax])
    assert ledger["otari"]["matchingFiles"] == {"任意座標系": 13}
    lots = read("docs/snowrecon_b71_r8_lots.json")
    lots[ax] = ledger["axiom"]
    assert (
        set(lots)
        == set(ledger["bounds"])
        == {k for k, d in rows.items() if d["verdict"].startswith("terrain-ready")}
    )
    archives = read(inp.B71_R7_ARCHIVES)
    assert held.isdisjoint(read(inp.B71_R7_LEDGER)["cover"]["lots"])
    for k, a in ledger["bounds"].items():
        d = rows[k]
        assert (
            d["vote"]["votes"] == 16 and d["vote"]["base"]["live"] == "pass" and d["vote"]["p25"] >= 135
        )
        assert d["road"]["exact"] and d["road"]["m"] <= 1000
        assert d.get("discretion", 0) == max(0, 150 - d["vote"]["median"]) <= 5
        if k != ax:
            assert d["road"] == prior[k]["road"] and d["vote"] == prior[k]["vote"]
        name = a["name"]
        assert any(
            r["matches"]
            and any(
                r["sha256"] == p["sha256"] and r["size"] == p["size"] for p in archives["pins"][name]
            )
            for r in archives["files"][name]
        )
        assert connected(a, lots[k]["lots"], held) == d["parcel"]["stops"]
    assert rows["B71-R6-105acc07b5fd"]["discretion"] == 2.162231764907176
    assert rows["B71-R6-571aa8673811"]["parcel"]["span"] == 179.39308562138586
    assert sum(len(a.get("tests", [])) for a in ledger["bounds"].values()) == 124749
    print(data["counts"], "124749 connected sets, zero Run 156 overlap")


if __name__ == "__main__":
    check()
