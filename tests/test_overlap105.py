"""Replay shared boundary controls and validate the pinned native evidence."""

from pathlib import Path
from collections import Counter
import sys

sys.path.insert(0, "scripts")
from snowrecon_overlap105 import (
    D,
    DOC,
    read,
    sh,
    gate,
    fixture,
    permitted_footprint,
    classification,
    elko,
    old,
    OR,
    last,
)


def test_source_independence():
    import subprocess
    import snowrecon_field102 as shared

    assert permitted_footprint is shared.permitted_footprint
    assert Path(shared.__file__).read_bytes() == subprocess.check_output(
        ["git", "show", "cba2544e:scripts/snowrecon_field102.py"]
    )
    assert fixture() == read(D / "fixture.json")
    lot = sh.box(0, 0, 20, 100)
    neighbor = sh.box(20, 0, 25, 100)
    for code in ["pad", "sma", "state", "county"]:
        for width in (4.9, 5, 5.1):
            part = sh.box(20 - width, 0, 30, 100)
            p, v = permitted_footprint(lot, {code: part, "other": sh.box(0, 0, 0.1, 100)})
            assert abs(v[code]["depth_m"] - width) < 1e-6
            assert p.equals(lot if width <= 5 else lot.difference(part))
            assert (p.boundary.intersection(neighbor.boundary).length > 0) == (width <= 5)
    # Width can exceed 5 when a narrow parcel overlaps. Both limits bind.
    narrow = sh.box(0, 0, 8, 100)
    p, v = permitted_footprint(narrow, {"pad": narrow})
    assert p.is_empty and v["pad"]["width_m"] > 5 > v["pad"]["depth_m"]


def test_diff():
    summary = read(DOC / "summary.json")
    for code, n in [("WY", 456), ("NV", 5286), ("OR", 582)]:
        d = read(D / (code + "-diff.json"))
        lots = read(D / (code + ".json"))
        assert len(d) == n
        assert dict(Counter(x["change"] for x in d.values())) == summary["stats"][code]
        for i, r in lots.items():
            assert r["over"] == [
                s for s, v in r["layers"].items() if max(v["depth_m"], v["width_m"]) > 5
            ]
            if not r["over"]:
                assert r["retained_m2"] == r["original_m2"]
        for k, x in d.items():
            assert x["width_m"] == {
                i: {s: a["width_m"] for s, a in lots[i]["layers"].items()} for i in x["lots"]
            }
            assert x["depth_m"] == {
                i: {s: a["depth_m"] for s, a in lots[i]["layers"].items()} for i in x["lots"]
            }
            assert bool(x["over"]) == (x["change"] == "still > 5 m")
            assert x["before"] and x["after"] not in ("pending lidar", "recheck", "deferred")
            if x["change"] == "newly eligible":
                assert "coarse" in x
        if code == "WY":
            assert {k[4:] for k in d if k.startswith("661:")} == set(read(old.OUT / "layouts.json"))
            assert (
                sum(k.startswith("661:") and x["change"] == "newly eligible" for k, x in d.items())
                == 259
            )
            assert sum(k.startswith("667-layouts:") for k in d) == 15
            assert sum(k.startswith("667-remnants:") for k in d) == 5
        if code == "NV":
            assert set(d) == {"671:" + k for k in read(last.OUT / "strip.json")}
        if code == "OR":
            assert all("662:" + "+".join(x["lots"]) in d for x in read(OR / "layouts.json"))
            assert (
                sum(x["before"] == "fragmented footprint" and x["part_gap_m"] > 0 for x in d.values())
                == 3
            )
            for key in ["09S36E00400", "09S35VE03CB04000", "09S35VE03CB04000+09S35VE04DA00401"]:
                x = d["662:" + key]
                assert x["after"] == "survey only" and x["over"] and "coarse" not in x


def test_terrain_and_no_promotion():
    rows = read(D / "native.json")
    assert set(k for k, x in rows.items() if x["region"] == "NV") == set(elko()) and len(rows) == 17
    for k, x in rows.items():
        m = x["measurement"]
        assert m["missing"] == 0 and m["required"] > 0 and len(x["getting_there_km"]) == 7
        assert x["proofs"] and all(y["native"] == y["verified"] for y in x["proofs"])
        assert not x["candidate"] and x["status"] == classification(m)
        assert x["fit"]["floor_m"] == m["fit"]["floor_m"]
        if x["region"] == "NV":
            assert x["status"] == "terrain_fails" and m["days"] == 0 and m["vertical_m"] == 0
            assert x["ownership"] == "ownership_unverified"
        else:
            assert x["fit"]["n"] == 5 and x["status"] == "floor_near_miss"
    assert rows["41171510003300"]["measurement"]["return_m"] == 159.459716796875
    assert rows["7290005"]["measurement"]["return_m"] == 169.3211669921875
    m = rows["7290005"]["measurement"]
    for g in m["gates"].values():
        g["pass"] = True
    for r in m["routes"].values():
        r["clear"] = True
    assert (
        classification(m) == "terrain_clears_ownership_unverified" and not rows["7290005"]["candidate"]
    )


def test_privacy_and_guards():
    from check_snowrecon_story import safe

    for p in [*D.glob("*.json"), DOC / "summary.json"]:
        safe(read(p))
        assert not any(
            k in p.read_text().lower()
            for k in ["mailcity", "mailaddres", "ownername", "grantee", "@", '"geometry"', "wkb_hex"]
        )
    d = read(DOC / "summary.json")
    assert list(d)[-1] == "excluded" and all(x["status"] == gate.EXCLUDED for x in d["excluded"])
    assert sum(x["id"].startswith("Clearwater") for x in d["excluded"]) == 48
    meter = read(D / "disk.json")
    assert sum(r["bytes"] for r in meter["runs"].values()) <= 2**30
    assert all(r["minimum_before"] >= 6 * 2**30 for r in meter["runs"].values())
    assert all(r["deleted"] for r in meter["cleanup"].values())
