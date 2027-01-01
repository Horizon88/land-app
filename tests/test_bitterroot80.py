import gzip
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_west79 as west
    from check_snowrecon_story import safe

gate = west.gate
doc = west.DOC.parent / "bitterroot80"


def get(name):
    return west.read(doc / (name + ".json"))


rows = get("report")
ledger = get("neighbours")
run = get("run")
observed = {k: v for k, v in rows.items() if "lidar" in v}


def test_calibration_and_m1():
    assert (
        hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest()
        == run["sha256"]
        == "4a43c524c78620d51cc8414bf0ec661dbf03be91efbd8b054ed8cd4e394cf658"
    )
    d = get("calibration")
    first, last = d["ranking"]
    assert set(first["lots"]) == {
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    }
    assert last["land"] == gate.EXCLUDED and last["lots"] == [
        "25033610101010000",
        "25033611101010000",
        "25033614101010000",
    ]
    c = d["corridor"]
    assert c["keep"] and c["bottom_m"] < c["fit"]["floor_m"] == 2236.420707153126
    l = d["lidar"]
    assert l["inputs"]["return_15_25_m"] == 482.558837890625
    assert l["inputs"]["vert_above_floor_m"] == 804.4054647218741
    args = {
        "native_verified": True,
        "cat_clear": True,
        "descent_clear": True,
        "lots": l["parts"],
        "land": "clear",
    }
    assert (
        gate.decision(l["inputs"], c["fit"], **args)
        == first["result"]
        == "steep terrain review"
    )
    test_row = {**l["inputs"], "return_15_25_m": 147}
    assert gate.decision(test_row, c["fit"], **args) == "discretion_with_steep_review"
    assert gate.decision(l["inputs"], {**c["fit"], "n": 5}, **args) == "floor_near_miss"


def test_privacy_scope():
    for p in doc.glob("*.json"):
        safe(west.read(p))
    assert len(get("windows")) == 244
    assert sum(v["cells"] for v in get("windows").values()) == 351360000
    for st, total, lookups, roots in [("MT", 11846, 185, 74), ("ID", 28261, 562, 81)]:
        with gzip.open(doc / (st + ".json.gz")) as f:
            paths = json.load(f)
        safe(paths)
        assert len(paths) == total
        assert sum("hits" in v for v in paths.values()) == lookups
        assert all(v["triage_only"] for v in paths.values())
        assert sum(v["reason"] == "#579" for v in paths.values()) == (
            2260 if st == "MT" else 0
        )
        audit = get(st + "-parcels")
        assert len(audit["ranked"]) == roots
        for i in audit["ranked"]:
            v = audit["records"][i]
            assert len(v["getting_there_km"]) == 7
            if v["presort"]["status"] in ["qualified", "floor_near_miss"]:
                assert i in ledger
    assert len(ledger) == 74 and sum(v["anchor"] for v in ledger.values()) == 64
    assert sum(len(v["neighbours"]) - 1 for v in ledger.values()) == 305


def test_exact_sets():
    blocked = set(get("excluded"))
    assert blocked == set(west.read(doc.parent / "id79/review.json")["rows"])
    assert len(blocked) == 519
    assert len(rows) == 85 and len(observed) == 13
    assert set(observed) == set(get("handoff"))
    for k, v in rows.items():
        ids = v["objects"]
        assert 1 <= len(ids) <= 3
        assert sorted(ledger[i]["pid"] for i in ids) == v["lots"]
        assert "+".join(v["lots"]) not in blocked
        assert len(v["getting_there_km"]) == 7
        assert len({ledger[i]["block"] for i in ids}) == 1
        graph = {
            i: {
                j
                for j, z in ledger[i]["neighbours"].items()
                if j in ids
                and z["reason"] == "same block"
                and z["boundary"]["connected"]
            }
            for i in ids
        }
        assert tuple(sorted(ids)) in gate.same_owner(
            graph, {i: ledger[i]["block"] for i in ids}, set(ids)
        )
        if k in observed:
            layers = [ledger[i]["sources"] for i in ids]
            assert all(west.a.m.permitted(s) for s in layers)
            assert v["outcome"] == west.adjudicate(v, v["land"], layers)
            assert v["fit"]["floor_m"] == v["lidar"]["fit"]["floor_m"]
            assert not v["lidar"]["missing"] and v["fit"]["status"] == "qualified"
            assert all(t["map"]["trigger"] is False for t in v["rule10"])
    assert Counter(v["outcome"] for v in observed.values()) == {
        "discretion": 1,
        "fail": 12,
    }
    assert len(run["grids"]) == 10
    for g in run["grids"].values():
        assert g["missing"] == 0 and g["identity"]
        assert all(
            c["different"] == 0 and c["resolution_m"] == 1 for c in g["identity"]
        )
    assert (
        "MT_RavalliGraniteCusterPowder_2019"
        in run["grids"]["MTW6"]["windows"][0]["url"]
    )
    assert all(
        r["meter"] <= 2**31 and r["free_min"] >= 5 * 2**30 for r in run["runs"].values()
    )


def test_near_and_gaps():
    key = "ID-FF7261B1E60DF8E8"
    l = rows[key]["lidar"]
    assert l["margin_m"] == -2.030029296875 and l["return_m"] == 147.969970703125
    assert rows[key]["land"] == "unresolved"
    assert l["routes"]["return"]["clear"] and l["routes"]["cat"]["clear"]
    assert all(
        v["same"] and v["shared_m"] == v["area_m2"] == 0
        for v in get("verify")[key]["within_5m"]
    )
    assert get("near")["MT-847C2E2DD83EEFA5"]["status"] == "floor_near_miss"
    assert not get("initial")["remaining"] and len(get("initial")["partial"]) == 12
    assert len(get("border")) == 12 and all(
        v["new_missing"] == v["missing_cells"] and not v["inside_id_missing"]
        for v in get("border")
    )
    assert all(v["attempts"] == 1 for v in get("retry").values())
    ak = get("kenai")["rows"]
    assert len(ak) == 1281
    assert all(
        v["status"] == "AK-0 unverified"
        and v["usgs"] == v["dggs"] == 0
        and gate.floor_status(v) == "qualified"
        for v in ak.values()
    )
