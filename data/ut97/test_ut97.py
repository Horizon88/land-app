import json, sys
from pathlib import Path
from collections import Counter
import pytest

D = Path(__file__).parent
sys.path[:0] = [str(D), "scripts"]
from rules97 import EXCLUDED, verdict, require_hold, built_out, same_entity
from tables97 import tables
from check_snowrecon_story import safe
import snowrecon_search_gate2 as gate

d = json.loads((D / "review.json").read_text())


def test_first():
    assert EXCLUDED == gate.EXCLUDED
    for a, b in [(True, False), (False, True), (False, False), (True, True)]:
        assert built_out(a, b) == (a and b)
        r = {
            "lots": {
                "target": dict(plat=False, plat_link=False, complete=True, same=True)
            },
            "references": {"area": {"hits": {"target": dict(entity=a, full_tuple=b)}}},
        }
        if a or b:
            with pytest.raises(ValueError, match=EXCLUDED):
                require_hold(r)
        else:
            require_hold(r)
    assert not same_entity(("a", 1), ("b", 1)) and not same_entity(("", 1), ("", 1))
    refs = d["rule10"]
    require_hold(refs)
    assert sum(a["records"] - a["complete"] for a in refs["references"].values()) == 72
    assert all(q["year"] == 2024 and not q["plat"] for q in refs["lots"].values())


def test_native():
    k = d["chosen"][0]
    assert k == "UT|Summit|CD-729" and len(d["lots"][k]["neighbours"]) == 8
    assert d["lots"][k]["flags"]["building"] == "conflicting"
    assert d["lots"]["UT|Summit|CD-739"]["flags"]["high_assessed_value"]
    assert len(d["options"]) == 27 and len(d["chosen"]) == 26
    assert Counter(d["options"][k]["status"] for k in d["chosen"]) == {
        "review": 11,
        "steep terrain review": 8,
        "fail": 7,
    }
    assert d["options"][k]["fit"]["r2"] == 0.40917029759698276
    assert d["options"][k]["lidar"]["inputs"]["return_15_25_m"] == 189.287109375
    for k in d["chosen"]:
        v = d["options"][k]
        assert (
            len(v["travel"]) == 7 and not v["candidate"] and v["land"] == "unresolved"
        )
        assert len(v["parts"]) <= 3 and all(
            d["lots"][j]["boundary_ok"] for j in v["parts"]
        )
        l = v["lidar"]
        assert not l["grid"]["missing"] and all(
            w["identical"] and "0.5m" not in w["url"] for w in l["grid"]["windows"]
        )
        assert all(v["routes"][t]["clear"] == l["safe"][t] for t in ["cat", "return"])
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
    assert (
        d["excluded"]
        == json.loads((D.parent / "ut94/review.json").read_text())["excluded"]
    )


def test_gaps():
    prior = json.loads((D.parent / "nv90/review.json").read_text())["windows"]
    rows = d["nv"]["windows"]
    assert [q["index"] for q in rows] == [
        i for i, q in enumerate(prior) if q["private_without_parcel_m2"] > 0
    ]
    assert len(rows) == 114 and sum(q["added_m2"] > 0 for q in rows) == 38
    for q in rows:
        assert q["missing_by_county_m2"] == prior[q["index"]]["missing_by_county_m2"]
        assert (
            abs(q["private_without_parcel_m2"] - q["added_m2"] - q["remaining_m2"])
            < 1e-6
        )
        for mode in ["isolated", "identified", "private_by_exclusion"]:
            a = q[mode]
            assert (
                a["status"] in ("screened", "empty")
                and not a["s3"]
                and not a["candidate"]
                and not a["blocks"]
            )
    assert [
        sum(q[k]["s2"] for q in rows) for k in ("identified", "private_by_exclusion")
    ] == [119, 173]
    assert not d["nv"]["east"]["added"]
    for name, body in tables(d):
        assert (D / name).read_text() == body


def test_privacy():
    safe(d)
    assert not d["claims"] and not d["candidates"]
    logs = json.loads((D / "disk.json").read_text())
    assert all(len(a) == d["meter"]["checks"] for a in logs.values())
    assert (
        min(map(int, logs["before"])) >= 6 * 2**20
        and d["meter"]["acquired_bytes"] < 2**31
    )


def test_manual():
    text = Path("docs/snowrecon_us/manual-batch/ut-nv.md").read_text()
    assert text.count("mapped-distance") == 1 and "already with Edmund" in text
    assert text.count("businessregistration.utah.gov") == 1
    for token in [
        "20 incomplete",
        "23 remaining",
        "CD-729",
        "6510019",
        "0.3969292035945447",
        "0.3957364623052029",
    ]:
        assert token in text
    assert len([q for q in d["nv"]["windows"] if q["remaining_m2"] > 0]) == 113
