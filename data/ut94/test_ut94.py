import json, sys
from pathlib import Path

D = Path(__file__).parent
sys.path[:0] = [str(D), "scripts"]
from rule94 import classify, block, record, building, EXCLUDED
from check_snowrecon_story import safe
import snowrecon_search_gate2 as gate

d = json.loads((D / "review.json").read_text())
old = json.loads((D.parent / "ut92/review.json").read_text())


def test_precedence():
    assert EXCLUDED == gate.EXCLUDED
    for entity, mail in [(True, True), (True, False), (False, True)]:
        state = classify([dict(entity=entity, mail=mail)])
        assert state == EXCLUDED
        assert "terrain" not in record(state, "conflicting", lambda: 1 / 0)
    assert classify([], agent=True) == "unresolved"
    assert classify([], agent=True, address=True) == "indirect control review"
    assert (
        block([1, 2]) == "multi_owner_assemblage"
        and block([None, None]) == "ownership_unverified"
    )
    for flag in ["present", "none", "conflicting"]:
        assert record("unresolved", flag, lambda: "review")["terrain"] == "review"


def test_cache():
    p = d["pair"]
    assert p["land"] == "unresolved" and not p["candidate"]
    assert p["block"] == 1 and p["kind"] == "ranch_entity"
    assert all(
        building(v) == v["built_on"] == "conflicting" and v["high"]
        for v in p["building"].values()
    )
    assert (
        not p["comparison"]["excluded_reference"]["entity"]
        and not p["comparison"]["excluded_reference"]["mail"]
    )
    refs = [r[c] for r in p["runs"].values() for c in ("Cache", "Weber") if c in r]
    assert (
        sum(r["records"] for r in refs) == 189
        and sum(r["complete"] for r in refs) == 169
    )
    assert all(not r["entity"] and not r["mail"] for r in refs)
    assert sum(a["requested"] - a["complete"] for a in p["alternate"]) == 23
    assert all(
        a["host"] and a["date"] and a["status"] == "not_checked" for a in p["alternate"]
    )
    assert len(d["ruby"]["ops"]["neighbours"]) == 5 and all(
        v["checked"] and not v["entity"]
        for v in d["ruby"]["ops"]["neighbours"].values()
    )


def test_near_and_slots():
    assert len(d["near"]) == 3 and len(d["slots"]) == 4
    for k, v in d["near"].items():
        assert (
            not v["candidate"]
            and not v["discretion"]
            and v["fit"] == old["options"][k]["fit"]
        )
        if v["gate"] == "r2":
            assert (
                v["shortfall"] == 0.4 - v["fit"]["r2"]
                and v["status"] == "floor_near_miss"
            )
        else:
            assert v["shortfall"] == 0.2901317389665135
    assert set(d["slots"]) == {
        k for k, v in old["options"].items() if "15-layout cap" in v["status"]
    }
    assert len(d["chosen"]) <= 15
    for k in d["chosen"]:
        v = d["options"][k]
        assert not v["candidate"] and v["status"] != "pass" and len(v["travel"]) == 7
        if v["basis"] == "ownership_unverified":
            assert len(v["parts"]) == 1
        for i in v["parts"]:
            assert d["lots"][i]["boundary_ok"]
            for layer in d["lots"][i]["boundaries"].values():
                assert (
                    not layer["area_m2"] or max(layer["depth_m"], layer["width_m"]) <= 5
                )
        l = v["lidar"]
        if k in d["slots"]:
            assert "inputs" in l and v["fit"] == old["options"][k]["fit"]
        if "inputs" in l:
            assert l["grid"]["missing"] == 0 and all(
                w["identical"] and "0.5m" not in w["url"] for w in l["grid"]["windows"]
            )
            assert (
                gate.decision(
                    l["inputs"],
                    v["fit"],
                    native_verified=True,
                    lots=[
                        {
                            j: {n: b.get(n, 0) for n in ("depth_m", "width_m")}
                            for j, b in d["lots"][i]["boundaries"].items()
                        }
                        for i in v["parts"]
                    ],
                    land=v["land"],
                    cat_clear=l["safe"]["cat"],
                    descent_clear=l["safe"]["return"],
                )
                == v["status"]
            )


def test_continuation():
    assert len(d["windows"]) == 777
    assert {w["index"]: w["source_sha256"] for w in d["windows"]} == {
        w["index"]: w["source_sha256"]
        for w in old["windows"]
        if w["status"].startswith("pending")
    }
    for g, v in d["ranges"].items():
        assert len(v["rows"]) == min(v["ends"], 40)
        hits = [gate.EXCLUDED in a["hits"].values() for a in v["rows"]]
        assert sorted(hits) == hits
        assert not set(v["anchors"]) & set(old["lots"])
        for a in v["rows"]:
            assert (
                a["triage_only"]
                and a["source_sha256"] == old["windows"][a["index"]]["source_sha256"]
            )
    assert all(d["excluded"][k] == v for k, v in old["excluded"].items())
    assert all(w["status"] == "screened" for w in d["windows"])
    assert list(d["options"])[-2:] == ["UT|Beaver|0100040010", "UT|Beaver|0100040011"]
    for k in list(d["options"])[-2:]:
        v = d["options"][k]
        assert v["status"] == EXCLUDED and "Eagle Point" in v["reason"]
        assert d["lots"][k]["operating"]["runs"]["length_m"] > 0
    assert all(len(v["travel"]) == 7 for v in d["options"].values())


def test_budget_and_privacy():
    safe(d)
    assert not d["claims"] and not d["candidates"]
    for log in json.loads((D / "disk.json").read_text()).values():
        assert log["acquired_bytes"] < 2**31
        assert len(log["root"]) == len(log["df"]) == len(log["before"]) + log["blocked"]
        assert min(map(int, log["before"])) >= 6 * 2**20
