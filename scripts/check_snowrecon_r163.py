"""Offline reconciliation against the post-trim lot graph and pinned native sources."""

from collections import Counter, defaultdict
from datetime import datetime
from check_snowrecon_r162 import inp, read, changes, LEDGER
from check_snowrecon_privacy import check_r163

DETAIL = "docs/snowrecon_r163_ledger.json"


def keys(d, c, a):
    inv = d["keys"]
    assert inv == c["keys"] and Counter(x["status"] for x in inv.values()) == d[
        "classes"
    ] == dict(complete=184, partial=55, empty=135)
    assert d["requests"] == c["requests"] and len(d["requests"]) == 41
    checked = {x["key"] for x in c["requests"]}
    assert len(checked) == 41 and all(
        not x["changed"] and x["complete"] == 0 for x in c["requests"]
    )
    assert not checked.intersection(a["holds"]["plan"]["retry"])
    fresh = read(inp.R159)["tiles"]
    for k, x in inv.items():
        n = x["pixels"]
        assert x["status"] == (
            "complete" if n == 65536 else "partial" if n else "empty"
        )
        assert k.startswith("17/") and len(x["digest"]) == 64
        if k in a["holds"]["pins"]:
            assert x["digest"] == a["holds"]["pins"][k]
        if x["prior"] == "Run 159":
            assert fresh[k]["new"] == x["digest"]
        old = datetime.fromisoformat(x["cacheUTC"]).timestamp() < 1798781722
        assert (
            (k in checked)
            == x["eligibleRetry"]
            == (old and n < 65536 and x["prior"] == "prior cache")
        )
        if k in checked:
            assert all(x["recheck"][i] == x[i] for i in ("digest", "pixels", "status"))
    assert (
        not c["remainingNeverRequested"] and not d["roadRequests"] and not d["passes"]
    )


def groups(c, a):
    seen = set()
    required = set()
    for name, b in a["subsets"].items():
        prefix = name.replace("/", "-")
        assert c["members"][prefix] == b["ids"]
        adj = defaultdict(set)
        for i, j in b["edges"]:
            adj[i].add(j)
            adj[j].add(i)
        layer = {(i,) for i in range(len(b["ids"]))}
        for n in range(1, 6):
            for g in layer:
                if all("lo" in b["samples"][j] for j in g):
                    continue
                k = prefix + "-" + "-".join(map(str, g))
                seen.add(k)
                index, status = c["subsets"][k]
                w = c["windows"][index]
                assert status == "unresolved (no DEM1A)"
                lots = [c["lots"][b["ids"][j]] for j in g]
                assert w["void"] and set(w["void"]) == set().union(
                    *(x["void"] for x in lots)
                )
                assert all(c["keys"][t]["status"] == "partial" for t in w["void"])
                xs, ys = zip(
                    *(map(int, t.split("/")[1:]) for x in lots for t in x["keys"])
                )
                assert set(w["keys"]) == {
                    f"17/{i}/{j}"
                    for i in range(min(xs), max(xs) + 1)
                    for j in range(min(ys), max(ys) + 1)
                }
                required.update(w["keys"])
            if n < 5:
                layer = {
                    tuple(sorted(g + (j,)))
                    for g in layer
                    for i in g
                    for j in adj[i]
                    if j not in g
                }
    assert seen == set(c["subsets"]) and len(seen) == c["noDEM1A"] == 28180
    for tag, n in [("endpoints", 3), ("gaps", 11), ("groups", 55)]:
        assert len(c[tag]) == n
        for k, x in c[tag].items():
            required.update(x["keys"])
            assert x["outcome"] == "unresolved (no DEM1A)"
            if tag == "endpoints":
                assert any(cell["void"] for cell in x["cells"])
            else:
                assert x["members"] == a["scope"][tag][k] and x["void"]
                assert sum(x["void"].values()) == a["holds"][tag][k]["void"]
    assert required == set(c["keys"])


def verify(d, c, a):
    keys(d, c, a)
    groups(c, a)
    p = read(inp.R162)
    assert all(
        d[k] == p[k]
        for k in (
            "controls",
            "cards",
            "roadReviews",
            "atlas",
            "vertical",
            "blocks",
            "log",
        )
    )
    assert all(d["legacy"][k] == c[k] for k in ("endpoints", "groups", "gaps"))
    assert all(x["town"].startswith("01") for x in a["evidence"].values())
    assert not c["intersection"] and set(c["lanes"]) == {"12", "13", "14", "15"}
    assert d["screen"] == c["screen"]
    assert len(c["screen"]) == 310
    for tag, v in p["atlas"].items():
        for k, h, area in v["unproven"]:
            x = c["screen"][tag + "/" + k]
            assert (
                x["ha"] == area
                and x["relief"] == h
                and x["gap"] == 140 - h
                and (not area or h < 140)
            )
            assert x["road"] == "unproven" and x["missing"] == a["rows"][k]["missing"]
    assert abs(sum(x["ha"] for x in c["screen"].values()) - 121.68592523768164) < 1e-9
    assert len(c["replay"]) == 11
    r = c["replay"]["20-42-55-65-71-94"]["return"]
    assert (r["median"], r["p25"]) == (131.8811949543267, 131.59810954623418) and r[
        "medianGap"
    ] > 5
    for v in d["cards"][:10]:
        y = c["replay"][v["key"]]
        assert (
            y["status"] == "cross"
            and y["actual"] == v["trial"]["actual"] > 8
            and y["road"] <= 1000
        )
    assert d["cards"][0]["trial"]["actual"] == 8.020969094375129


if __name__ == "__main__":
    verify(read(inp.R163), read(DETAIL), read(LEDGER))
    check_r163()
    assert not changes(inp.R163)
    print("Run 163 · 28,180 sets, 3 endpoints, 11 gaps, 55 groups, zero pass")
