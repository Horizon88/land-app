"""Check every connected alternative, reservation and hill verdict offline."""

from snowrecon_b71_r7_scope import read, sha, seeds, fingerprint
from snowrecon_stale import changes
from check_snowrecon_privacy import check_b71_r8
import snowrecon_inputs as inp
from pathlib import Path
from collections import Counter
import shapely as sh
import hashlib, struct


def check():
    check_b71_r8()
    for name in [inp.B71_R8, inp.B71_R8_LEDGER]:
        assert not changes(name), changes(name)
    data = read(inp.B71_R8)
    ledger = read(inp.B71_R8_LEDGER)
    prefix = "docs/snowrecon_b71_r8_"
    census = read(prefix + "census.json")["rows"]
    window = Path(prefix + "windows.json")
    published = read(window)["rows"]
    s = read(prefix + "sets.json")
    scope = read("scripts/snowrecon_b71_r8_scope.json")
    for p, h in scope["pins"].items():
        assert sha(Path(p).read_bytes()) == h
    assert ledger["prior"]["count"] == 53523
    assert (
        ledger["prior"]["digest"] == "2ebeb9963212ed45c363389da7c838deb063b713529ebbe3584a2ac3920ce466"
    )
    held = ledger["run155"]
    assert held["catchments"] == sha(window.read_bytes())
    assert len(set(held["hashes"])) == 19117
    lots = read(inp.B71_R7_LEDGER)["cover"]["lots"]
    assert not set(lots) & set(held["hashes"])
    assert sorted(k for k, v in lots.items() if v["member"] and not v["stop"]) == s["ids"]
    blocks = read(prefix + "lots.json")
    assert len(blocks) == 3
    archives = read(inp.B71_R7_ARCHIVES)
    for name in [b["name"] for b in blocks.values()] + [read(inp.B71_R7_LEDGER)["cover"]["name"]]:
        assert any(
            row["matches"]
            and any(
                pin["sha256"] == row["sha256"] and pin["size"] == row["size"]
                for pin in archives["pins"][name]
            )
            for row in archives["files"][name]
        )
    for k, b in blocks.items():
        assert not set(held["hashes"]) & set(b["lots"])
        tests = ledger["alternatives"][k]["audit"]
        assert len(tests) == sum(b["counts"].values())
        assert len({tuple(t[0]) for t in tests}) == len(tests)
        for group, stage, value in tests:
            assert 1 <= len(group) <= 5 and value < {"length": 300, "relief": 145}[stage]
    assert len(s["ids"]) == 274 and len(lots) == 394
    adj = [set() for _ in s["ids"]]
    for a, b in s["edges"]:
        adj[a].add(b)
        adj[b].add(a)
    # Independent breadth-first enumeration.
    expected = {(i,) for i in range(len(adj))}
    level = expected.copy()
    for size in range(2, 6):
        level = {tuple(sorted((*row, j))) for row in level for i in row for j in adj[i] if j not in row}
        expected.update(level)
    assert len(expected) == 32288
    y = ledger["yuzawa"]
    assert y["ref"] == dict(
        median=166.8848729421398, p25=166.86163867312857, road=439.0838892584623, gap=436.62746193329804
    )
    digest = hashlib.sha256()
    for group, reason, length, z in y["audit"]:
        expected.remove(tuple(group))
        digest.update(struct.pack("<" + "H" * len(group), *group) + b"\xff\xff")
        heights = [y["heights"][j] for j in group]
        assert z == max(a[1] for a in heights) - min(a[0] for a in heights)
        assert (reason == "length" and length < 300) or (
            reason == "relief" and length >= 300 and z < 145
        )
    assert not expected and digest.hexdigest() == s["digest"]
    assert len(y["top"]) == 10 and y["top"][0]["relief"] == 134.76
    points = {x["id"]: x for x in seeds() if not x["lifts"]}
    assert len(census) == 153 and census.keys() == published.keys() == points.keys()
    for k, p in census.items():
        assert p["window"] == published[k]["window"] and len(points[k]["travel"]) == 7
        site = sh.geometry.shape(p["window"])
        land = p["land"]
        parts = [
            sh.geometry.shape(t["geometry"]) for t in [land, *land["layers"].values()] if t["geometry"]
        ]
        merged = sh.union_all(parts)
        assert merged.symmetric_difference(site).area < 1e-13, k
        assert abs(sum(g.area for g in parts) - merged.area) < 1e-13, k
    rows = data["rows"]
    assert [d["id"] for d in rows[1:]] == list(census)
    assert len(set(data["ranking"])) == len(rows) == 154
    assert Counter(d["verdict"] for d in rows) == data["counts"]
    assert len(ledger["replay"]) == 13
    assert sum(r["verdict"] == "unresolved (hill window limit)" for r in rows) == 86
    assert all(r["verdict"] != "fail" for r in rows if r.get("reason", "").startswith("10 m inset"))
    assert sum(r["verdict"].startswith("terrain-ready") for r in rows) == 3
    assert data["budget"]["dem"] <= 3000 and data["budget"]["road"] <= 300
    for d in rows:
        assert d["verdict"] not in ("pass", "road review", "road pending")
        if d["verdict"] == "fail":
            assert d["margin"] == abs(d["actual"] - d["limit"]) > 0
        if d["verdict"].startswith("terrain-ready"):
            assert d["id"] in ledger["replay"] and d["road"]["exact"]
            assert d["id"] in blocks and d["road"]["m"] <= 1000
            assert d["vote"]["p25"] >= 135 and d["vote"]["median"] >= 145
            assert d.get("discretion", 0) == max(0, 150 - d["vote"]["median"])
            assert d["vote"]["votes"] >= 12 and d["vote"]["base"]["live"] == "pass"
    print(data["counts"], len(y["audit"]), "connected sets, zero shared Run 155 lots")


if __name__ == "__main__":
    check()
