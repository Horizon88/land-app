"""Offline checks of Run 161 growth, prior holds and measured frontier."""

from collections import Counter
from check_snowrecon_r147 import inp, read, changes
from check_snowrecon_privacy import check_r161


def verify(d):
    c = read("docs/snowrecon_r161_census.json")
    old = read(inp.R160)
    g = d["growth"]
    land = read("docs/snowrecon_r161_land.json")
    screen = read("docs/snowrecon_r161_screen.json")
    assert (
        len(land["rows"]) == 7869
        and len(land["ids"])
        == len(screen["samples"])
        == len(screen["neighbours"])
        == 843
    )
    assert len(land["blocks"]) == 57 and sorted(sum(land["blocks"], [])) == list(
        range(843)
    )
    assert all(x["town"].startswith("01") for x in land["rows"].values())
    assert set(land["ids"]) == {
        k
        for k, x in land["rows"].items()
        if not x["missing"] and x["observed"] <= 1000 and x["reason"] == "eligible"
    }
    assert all(
        not x["stops"] and (not x["lost"] or "remainder" in x)
        for x in land["overlay"].values()
    )
    assert sum(land["sizes"].values()) == 2696841 and max(map(int, land["sizes"])) == 5
    totals = Counter()
    for reason, n in screen["runs"]:
        assert n > 0
        totals[reason] += n
    assert (
        totals
        == screen["counts"]
        == d["added"]["counts"]
        == dict(duplicate=5282, snow=2500398, relief=191106, unresolved=55)
    )
    assert (
        len(land["history"]["duplicates"]) + len(screen["extraDuplicates"])
        == totals["duplicate"]
    )
    assert not screen["keys"] and len(screen["shapeBatches"]) == 270
    assert len(screen["pins"]) == 241
    assert sum("lo" in x for x in screen["samples"]) == 471
    assert screen["peak"] == d["added"]["peak"] and screen["peak"]["bound"] < 140
    for tag, row in d["added"]["atlas"].items():
        assert row == dict(land["atlas"][tag], **screen["atlas"][tag])
        assert 0 <= row["measuredHa"] <= row["snowHa"] + 1e-6 <= row["ha"] + 2e-6
    review = d["discretion"]["cases"]
    assert set(review) == {
        "growth/" + str(i)
        for i, x in enumerate(g["rows"])
        if 140 <= x.get("bound", 0) < 145
    }
    assert (
        len(review) == 74 and sum(x["relief"] == 144.69 for x in review.values()) == 19
    )
    for x in g["rows"] + d["rows"]:
        t = x.get("trial", {})
        assert not (t.get("status") == "gain" and 75 <= t["actual"] < 80)
    for key, x in review.items():
        row = g["rows"][int(key.split("/")[1])]
        assert row["review"] == x["label"] == "discretion candidate"
        assert row["bound"] == x["relief"] and 0 < x["gap"] == 145 - x["relief"] <= 5
        assert x["members"] == row["members"] and len(x["travel"]) == 7
        assert (
            x["point"] == x["snow"]["point"]
            and x["road"] <= 1000
            and x["area"] >= 30000
        )
        assert x["snow"]["mesh"]["G02-12"] >= 159.41
        assert set(x["neighbours"]) == set().union(
            *(g["contacts"][k] for k in x["members"])
        ) - set(x["members"])
        assert set(x["neighbours"]) <= d["discretion"]["strips"].keys()
        assert len(x["checks"]) == 12 and not x["checks"][x["status"]]
        assert (
            len(x["return"]["drops"]) == 16
            and x["return"]["median"] < 145
            and x["return"]["p25"] < 130
        )
        assert not x["operatingKm15"] and all(
            x["rule10"][k]["on"] == 0 for k in ("lift", "piste", "winter", "building")
        )
    for x in d["cards"]:
        if x["key"] in review:
            y = review[x["key"]]
            assert all(x[k] == y[k] for k in ("travel", "point", "snow", "view"))
    assert g["controls"] == c["controls"]
    for key in old["replay"]:
        x = old["trials"][key]
        assert (
            abs(g["controls"][key][0] - x["road"]) < 1e-6
            and g["controls"][key][1] == x["actual"]
        )
    for key in ("date", "otaru", "otaruRoad", "hb"):
        assert g["controls"][key] == old["controls"][key]
    assert len(g["origins"]) == 146 and len(g["rows"]) == 1238
    assert len({tuple(x["members"]) for x in g["rows"]}) == 1238
    focus = [v for v in g["rows"] if "O1-4-1474" in v["parents"]]
    assert len(focus) == 6 and max(x["bound"] for x in focus) == 139.38
    assert Counter(x["status"] for x in g["rows"]) == {
        "native relief ceiling": 1123,
        "gain": 70,
        "length": 23,
        "clearance": 20,
        "pitch": 1,
        "unresolved (no DEM1A)": 1,
    }
    for x in g["rows"]:
        members = set(x["members"])
        assert len(members) == len(x["members"]) <= 5
        for parent in x["parents"]:
            reached = set(g["origins"][parent])
            assert reached < members
            while reached != members:
                more = {
                    v
                    for k in reached
                    for v, t in g["contacts"][k].items()
                    if v in members - reached and t["eligible"] and t["joined"]
                }
                assert more
                reached.update(more)
        if "resolution" in x:
            assert d["rows"][x["resolution"]]["status"] == x["status"]
    assert len(c["cases"]) == len(d["rows"]) == 2447
    assert len(c["blocks"]) == len(d["blockBounds"]) == 80
    assert set(d["sourceOutcomes"]) == {
        k
        for k, v in old["results"].items()
        if v["status"] in ("snow hold", "native coverage unresolved")
    }
    assert Counter(x["before"] for x in d["sourceOutcomes"].values()) == {
        "snow hold": 359,
        "native coverage unresolved": 1857,
    }
    assert (
        sum(
            x["area"] < 30000 and x["before"] == "native coverage unresolved"
            for x in d["sourceOutcomes"].values()
        )
        == 59
    )
    for x, y in zip(c["cases"], d["rows"]):
        assert (
            x["members"] == y["members"]
            and len(x["members"]) <= 5
            and x["town"].startswith("01")
        )
        assert y["status"] not in ("pass", "lead", "inside")
        if "cells" in y:
            assert y["baseRoad"] <= 1000 and not y["missing"]
            assert sum(y["cells"].values()) == y["bases"]
            assert y["snowPassBases"] == sum(
                n for k, n in y["cells"].items() if (y["depths"][k] or 0) >= 159.41
            )
    assert (
        len(d["cards"]) == 21
        and len(d["replay"]) == 10
        and d["order"][:10] == d["replay"]
    )
    for x in d["cards"]:
        t = d["trials"][x["key"]]
        assert (
            x["count"] <= 5
            and len(x["travel"]) == 7
            and x["point"] == t["point"]
            and t["road"] <= 1000
        )
        assert abs(t["actual"] - t["limit"]) == t["margin"] > 0
    assert len(d["roadReviews"]) == 246
    for k, v in d["roadReviews"].items():
        assert (
            v["road"] == old["reviews"][k]["road"]
            and v["penalty"] == v["road"] - 1000 > 0
        )
    assert len(c["newRoad"]) <= 200 and len(d["newDEM"]) <= 1200
    assert (
        set(c["newRoad"]) <= c["pins"].keys() and set(d["newDEM"]) <= d["pins"].keys()
    )
    assert all(float(x.split()[-1].removesuffix("Gi")) >= 6 for x in d["disk"])
    for v in d["atlas"].values():
        assert 0 <= v["measuredM2"] <= v["snowM2"] + 1e-6 <= v["m2"] + 1e-5


def verify_graph():
    """Rebuild every connected subset without the private source geometry."""
    from itertools import chain, repeat
    from hashlib import sha256

    land = read("docs/snowrecon_r161_land.json")
    screen = read("docs/snowrecon_r161_screen.json")
    for name, expected in land["history"]["sources"].items():
        path = inp.ROOT / "docs" / name
        if name.startswith("snowrecon_b71_r12") and not path.exists():
            continue
        assert sha256(path.read_bytes()).hexdigest() == expected, name
    adjacency = [set() for _ in land["ids"]]
    for i, j in land["edges"]:
        adjacency[i].add(j)
        adjacency[j].add(i)
    dup = {
        tuple(v["group"])
        for v in land["history"]["duplicates"] + screen["extraDuplicates"]
    }
    samples = screen["samples"]
    snowy = {i for i, v in enumerate(samples) if max(v["snow"].values()) >= 159.41}
    complete = {i for i, v in enumerate(samples) if "lo" in v}
    ledger = chain.from_iterable(repeat(k, n) for k, n in screen["runs"])
    sizes = Counter()
    best = 0
    for block in land["blocks"]:
        layer = {(i,) for i in block}
        for n in range(1, 6):
            sizes[str(n)] += len(layer)
            for g in sorted(layer):
                if g in dup:
                    reason = "duplicate"
                elif snowy.isdisjoint(g):
                    reason = "snow"
                elif not complete.issuperset(g):
                    reason = "unresolved"
                else:
                    best = max(
                        best,
                        max(samples[i]["hi"] for i in g)
                        - min(samples[i]["lo"] for i in g),
                    )
                    reason = "relief"
                assert next(ledger) == reason, g
            if n < 5:
                layer = {
                    tuple(sorted(g + (j,)))
                    for g in layer
                    for i in g
                    for j in adjacency[i]
                    if j not in g
                }
    assert (
        next(ledger, None) is None
        and sizes == land["sizes"]
        and best == screen["peak"]["bound"]
    )
    print("Verified", sum(sizes.values()), "connected groups and their outcomes")


if __name__ == "__main__":
    import sys

    if "--graph" in sys.argv:
        verify_graph()
    verify(read(inp.R161))
    assert not changes(inp.R161)
    check_r161()
    print("Run 161 · 146 seeds, 1238 growth sets, 2216 original holds, 21 diagnostics")
