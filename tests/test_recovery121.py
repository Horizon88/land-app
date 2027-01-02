"""Offline release checks for the 33 positions and 275 observations."""

import sys

sys.path.insert(0, "scripts")
from snowrecon_blocks121 import (
    D,
    read,
    inputs,
    checked,
    fit,
    sh,
    transform,
    fs,
    signature,
    replay,
    role,
    classify,
    status,
    ROOT,
)
from check_snowrecon_privacy import check_dossiers
from check_snowrecon_story import safe
from collections import Counter


def load(k):
    return read(D / (k + ".json"))


def test_scope():
    p = load("prior")
    assert (p["measured"], p["short"], p["terrain_clear"]) == (15, 13, 0)
    assert sum(x["endpoints"] for a in p["capacity_short"].values() for x in a) == 1004
    a, b = inputs()
    rows = load("observations")
    assert len(a) == 33 and len(b) == 275
    assert [v["id"] for v in rows] == [v["id"] for v in a + b]
    assert len(set(v["key"] for v in rows)) == 308
    assert sum(v.get("cell", {}).get("match", False) for v in rows) == 235
    for v in rows[33:]:
        f = v["archive_fit"]
        assert (
            signature(f) == v["original"]
            and f["n"] == 5
            and f["stations"][5]["km"] > 60
        )
        assert signature(replay(f["lat"], f["lon"])) == v["original"]
        if v["source"] == "id105/blocks":
            assert v["hold"] == "ownership_unverified"
    assert Counter(v["result"] for v in rows[:33]) == dict(
        still_n5=21, excluded=9, **{"empty after cuts": 3}
    )
    assert all(
        v["county"] in ["41001", "41063"] for v in rows if v["result"] == "excluded"
    )


def test_retained_union():
    # Use real retained geometry and a disjoint third piece that must be ignored.
    p = next(v for v in load("locations").values() if "outlines" in v)
    g = sh.geometry.shape(next(iter(p["outlines"].values())))
    x, y, X, Y = g.bounds
    parts = {
        "a": sh.box(x, y, x + 0.1 * (X - x), Y),
        "b": sh.box(x + 0.1 * (X - x), y, X, Y),
        "unused": sh.box(X, y, X + (X - x), Y),
    }
    area = checked(parts, ["a", "b"])
    assert area.equals(g.envelope)
    f = fit(transform(fs.xy, area))
    assert abs(f["lon"] - g.envelope.centroid.x) < 1e-8
    assert abs(f["lon"] - (parts["a"].centroid.x + parts["b"].centroid.x) / 2) > 1e-6


def test_blocks():
    rows = {v["key"]: v for v in load("observations")}
    layouts = load("layouts")
    assert len(layouts) == 316
    ext = [x for x in layouts if x["added"]]
    assert len(ext) == 213
    for x in layouts:
        parent = rows[x["parent"]]
        assert not parent["hold"] and 1 <= len(x["lots"]) <= 5
        assert status(x["fit"]) == x["result"]
        reached = set(x["lots"][:1])
        for _ in x["lots"]:
            for e in parent["edges"]:
                if (
                    e["shared_m"] > 0
                    and reached.intersection(e["pair"])
                    and set(e["pair"]) <= set(x["lots"])
                ):
                    reached.update(e["pair"])
        assert reached == set(x["lots"])
        if x["added"]:
            assert x["estimate"]["status"] == "estimate"
            assert len(x["roles"]) == len(x["added"])
            assert classify(x["fit"], x["roles"]) == x["classification"]
            if x["fit"]["n"] == 5:
                assert x["classification"] != "floor_via_extension"
    (best,) = [x for x in ext if x["classification"] == "floor_via_extension"]
    assert best["parent"] == "A021" and best["upper_deficit_m"] > 148
    assert best["roles"][0]["return_gain_m"] > 27
    assert classify(best["fit"], []) == "centroid_only"
    assert all(
        x.get("upper_deficit_m", 0) > 5
        for x in list(rows.values()) + layouts
        if x["result"] == "recovered_floor"
    )
    assert load("summary")["native"] == load("summary")["leads"] == 0


def test_release():
    check_dossiers()
    for p in D.glob("*.json"):
        safe(read(p))
    log = load("disk")
    assert sum(x["bytes"] for x in log["requests"]) == log["total_bytes"] < 2**30
    assert (
        min(x["free"] for x in log["requests"]) >= 6 * 2**30
        and log["after_cleanup"]["free"] > 5 * 2**30
    )
    assert all(x["status"] in (200, 206) for x in log["requests"])
    deck = read(ROOT / "docs/dossiers/us-recovery121.json")
    targets = read(ROOT / "docs/dossiers/targets.json")["parcels"]
    assert len(deck) == len(load("locations")) == len(load("travel")) == 624
    assert all(len(x) == 7 for x in load("travel").values())
    for r in deck:
        key = "D-us-recovery121-" + r["id"]
        assert targets[key] == ["dossier-us-recovery121", key]
