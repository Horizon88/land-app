import sys, re, json
from pathlib import Path

sys.path[:0] = [
    str(Path(__file__).parent),
    "data/ut71",
    "scripts",
    "data/snowrecon_us_ak64",
    "data/snowrecon_us_mask70",
]
from publish72 import decision, trigger, OUT, read, D
from copy import deepcopy

rows = read(OUT / "review.json")
cards = read(D / "cards.json")


def test_verdict():
    t = deepcopy(cards["Davis|040570001+040580022"]["terrain"])
    assert decision(t) == "Discretion only"
    assert decision(t, True).startswith("Not a lead")
    assert decision(None) == "Pending lidar"
    t["return_m"] = 145
    assert decision(t) == "Discretion only"
    t["return_m"] -= 1e-8
    assert decision(t) == "Terrain shortfall"
    t["return_m"] = 149
    t["gates"]["capacity"]["pass"] = False
    assert decision(t) == "Terrain shortfall"
    t["gates"]["capacity"]["pass"] = True
    t["routes"]["cat"]["clear"] = False
    assert decision(t) != "Discretion only"
    assert (
        decision(cards["Cache|16-021-0001+16-021-0002"]["terrain"])
        == "Terrain shortfall"
    )


def test_neighbours_and_identity():
    contacts = read(OUT / "contacts.json")
    a = read(OUT / "affiliation.json")
    assert a["controls"] == 77
    ids = a["lots"]
    assert len(contacts["Davis"]) == 10 and len(contacts["Cache"]) == 19
    assert {x["parcel"] for x in contacts["Cache"] if x["private"]} == set(ids) - {
        "16-021-0001",
        "16-021-0002",
    }
    assert len([x for x in contacts["Cache"] if x["county"] == "Weber"]) == 3
    common = [s for s, v in ids.items() if v["block"] == ids["16-021-0001"]["block"]]
    assert set(common) == {"16-021-0001", "16-021-0002", "16-022-0008"}
    assert all(ids[s]["shared_mail"] and not trigger(ids[s]) for s in common)
    assert trigger(dict(ids[common[0]], operator_trigger=True))
    assert not next(v for v in contacts["Cache"] if v["parcel"] == "16-022-0008")[
        "contacts"
    ]["16-021-0002"]["connected"]
    for k, v in rows["pairs"].items():
        assert v["rule10"] == "unresolved"
        t = cards[k]["terrain"]
        assert all(
            t["routes"][s]["clear"] and t["routes"][s]["line"]["polyline"]
            for s in ["cat", "return"]
        )
        assert v["verdict"] == decision(t)
        assert len(cards[k]["getting_there_km"]) == 7


def test_native():
    follow = rows["follow"]
    assert set(k for k in follow if "+" not in k) == {
        k for k, v in cards.items() if v["status"] == "pending_lidar"
    }
    assert sum(v["terrain"] is not None for k, v in follow.items() if "+" not in k) == 8
    for k, v in follow.items():
        t = v["terrain"]
        assert v["rule10"] == "unresolved" and len(v["getting_there_km"]) == 7
        assert v["verdict"] == decision(t)
        assert (t is None) == (v["grid"]["missing"] > 0)
        if t:
            assert t["fit"] == v["fit"] and t["assessment"] != "pass"
            if "source" in v["grid"]:
                continue
            assert all(
                w["identical"] and len(w["native_sha256"]) == 64
                for w in v["grid"]["windows"]
            )
    assert follow["Salt Lake|25153000030000"]["grid"]["native_missing"] == 6939
    assert (
        follow["Davis|040570001+040580021+040580022"]["terrain"]["return_m"]
        == 148.219970703125
    )


def test_checks():
    m = read(OUT / "mapped.json")["results"]
    assert m["Cache"]["building"]["intersection_m2"] > 0
    assert (
        m["Cache"]["plow1"]["intersection_m"]
        == m["Cache"]["plow2"]["intersection_m"]
        == 0
    )
    assert all(
        r["pad_pct"]
        == r["state"]["intersection_m2"]
        == r["nced"]["intersection_m2"]
        == 0
        for r in m.values()
    )
    assert len(read(OUT / "value.json")["16-021-0002"]) == 2
    assert read(OUT / "value.json")["040580022"][0]["high"] is False
    d = read(OUT / "meter.json")
    assert (
        0 < d["acquired_bytes"] < 2**31
        and min(d["free_before_requests_KiB"] + [d["after_KiB"]]) >= 5 * 2**20
    )
    for path in OUT.glob("*.json"):
        assert not re.search(
            r'(?i)"(?:name|owner|owner_name|mailing|address|street|phone|holder|grantee|subdiv_name)"\s*:|@|\bP\.?O\.? Box\b',
            path.read_text(),
        )


def test_source_gates():
    from calibrate72 import test_control as compare

    c = read(OUT / "control.json")
    assert not c["accepted"] and c["outside_half_m"] == 91 and c["max_abs_m"] > 0.5
    pairs = read(OUT / "calibration.json")
    assert len(pairs) == 2
    for k, r in pairs.items():
        assert r["accepted"] and r["same_steep"] and not any(r["delta"].values())
        ref = rows["follow"][k]["terrain"]
        other = deepcopy(ref)
        other["return_m"] += 0.5
        assert compare(ref, other)["accepted"]
        other["return_m"] += 0.001
        assert not compare(ref, other)["accepted"]
        other = deepcopy(ref)
        other["gates"]["steep"]["pass"] = not other["gates"]["steep"]["pass"]
        assert not compare(ref, other)["accepted"]
    for k, v in read(OUT / "coverage.json").items():
        assert v["missing"] == 0
        if not k.startswith("Salt Lake"):
            assert rows["follow"][k]["verdict"] == "Pending lidar"
