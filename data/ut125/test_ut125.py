from eval125 import *
from report125 import build, page, sites, targets, OUT
from check_snowrecon_story import safe
import json


def test_compare():
    assert (m.D / "calibration.json").read_bytes() == Path(
        "data/ut124/calibration.json"
    ).read_bytes()
    assert load("calibration")["hashes"] == 70
    controls = load("controls")["rows"]
    sg = controls["40111705101010000+40111707101010000+40111708101010000"]
    assert sg["role"] == "centroid_only" and sg["selected_west_m"] == [0, 0]
    assert (sg["floor_m"], sg["return_m"], sg["vertical_m"]) == (
        2236.420707153126,
        482.558837890625,
        804.4054647218741,
    )
    assert all(
        r["role"] == "centroid_only" and r["floor_m"] is None
        for k, r in controls.items()
        if k.startswith("180496")
    )


def test_native():
    assert set(load("results")) == {
        r["key"] for r in prior("layouts") if not r["shortlist"]
    }
    assert len(load("results")) == 6 and load("union") == prior("union")
    assert load("union")["missing"] == 0
    rows = load("evaluation")
    assert len(rows) == 14
    for k, v in rows.items():
        raw = {**prior("results"), **load("results")}[k]
        assert raw["grid"]["missing"] == 0 and v["days"] == raw["days"] >= 3
        assert v["label"] == v["evaluator"] == "discretion" and not v["lead"]
        assert v["credited"] == [ids[0]] and v["margin_m"] == 57.71066208164575
        assert v["fit"]["n"] == 13 and v["return_m"] == 149.173095703125
        assert {i for i, r in v["gates"].items() if not r["pass"]} == {"intermediate"}
        assert v["short_m"] == 0.826904296875 and len(v["travel"]) == 7
        assert v["clear"]["cat"] and v["clear"]["return"] and v["longest_m"] < 100
        assert v["exposure"]["area_m2"] == 6092 and v["land"] == "unresolved"
        assert all(
            load("roles")[k]["lengths"][i] == v["cat_m"][i] == 0 for i in v["lots"][1:]
        )


def test_guards():
    v = load("evaluation")["IR01"]
    base = dict(
        inputs=load("inputs")["IR01"]["inputs"],
        own=v["fit"],
        checks=[prior("cuts")[ids[0]]["checks"]],
        start=v["start_m"],
        verified=True,
        land="unresolved",
        native_ok=True,
        clear=v["clear"],
    )
    assert assess(**base)["label"] == "discretion"
    for delta in [
        dict(start=v["fit"]["floor_m"] - 0.01),
        dict(verified=False),
        dict(native_ok=False),
        dict(land=gate.EXCLUDED),
        dict(own=dict(v["fit"], n=5)),
        dict(inputs=dict(base["inputs"], road_m=1000.1)),
    ]:
        assert assess(**{**base, **delta})["label"] is None
    assert (
        assess(**{**base, "inputs": dict(base["inputs"], steep_sustained=True)})[
            "label"
        ]
        == "discretion_with_steep_review"
    )


def test_due_diligence():
    c = load("comparison")
    assert c["same_full_tuple"] and not c["entity_match"] and not c["mail_match"]
    assert all(v["overlap_m2"] == 0 and v["gap_m"] > 0 for v in c["lots"].values())
    assert all(v["gap_m"] is None for v in load("layers")["permit"]["lots"].values())
    winter = load("winter")
    assert winter["passage"] == "unknown" and all(
        x["winter"] == x["right"] == "unknown" for x in winter["segments"]
    )
    assert (
        abs(sum(x["length_m"] for x in winter["segments"]) - winter["length_m"]) < 1e-6
    )
    assert all(x["listed_count"] == 0 for x in load("sales")["lots"].values())


def test_meter():
    d = load("disk")
    assert d["bytes"] == sum(x["bytes"] for x in d["requests"]) < 2**30
    assert (
        min(x["free_kib"] for x in d["requests"]) >= 6 * 2**20
        and d["cleanup"][-1]["stage"] == "end"
    )
    assert all(x["status"] in [200, 206] for x in d["requests"])
    for x in load("tiles"):
        assert (
            x["start"]["utc"]
            <= x["fetched"]["utc"]
            <= x["used"]["utc"]
            <= x["deleted"]["utc"]
        )


def test_publish():
    for p in m.D.glob("*.json"):
        safe(load(p.stem))
    assert load("sites") == json.loads(json.dumps(sites()))
    assert read(OUT / "reports.json")["us-ut125"] == "us-ut125"
    assert read(OUT / "us-ut125.json") == list(dict(targets()).values())
    assert page.read_text() == build() and build().count(">Open on map</a>") == 14
    assert build().count("discretion · 0.827 m short · Rule 10 unresolved") == 14
