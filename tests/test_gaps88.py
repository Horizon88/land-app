import os
import sys
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=os.devnull),
    patch.object(
        sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
    ),
):
    import snowrecon_gaps88 as g
    from check_snowrecon_story import safe


def data(name):
    return g.read(g.D / (name + ".json"))


def test_grouping():
    assert not g.same((), ())
    assert not g.same(("a",), ("a", "b"))
    assert not g.SERV["Pierce"][2] and not g.SERV["Yakima"][2]
    assert all(
        "mail" not in cfg[2].lower() and "contact" not in cfg[2].lower()
        for cfg in g.SERV.values()
    )
    assert g.BON not in data("layouts")
    records = {**data("idaho"), **data("wa")}
    assert len(data("idaho")) == 4
    for k, r in records.items():
        if "contacts" in r:
            assert set(r["contacts"]) == set(k.split("+"))
        else:
            assert set(r["state_only"]) == set(k.split("+"))
        assert set(k.split("+")) <= r["screen"].keys()
    for key, x in data("layouts").items():
        ids = key.split("+")
        root = records[x["parent"]]
        assert len(ids) <= 5 and all(set(ids) <= set(root["groups"][i]) for i in ids)
        assert all(root["screen"][i]["land"] != g.gate.EXCLUDED for i in ids)
        assert len(x["travel"]) == 7 and x["status"] not in (
            "pass",
            "candidate",
            "queued",
        )


def test_bonner():
    b = data("idaho")[g.BON]
    assert b["reference_groups"] == 10
    assert (
        min(
            x["polygon_m"]["Schweitzer Mountain Resort"]
            for i, x in b["screen"].items()
            if i in g.BON.split("+")
        )
        == 4299.147955718383
    )
    assert all(
        not (x["irs_club"] or x["record_match"] or x["operating_name"])
        for x in b["screen"].values()
    )
    site = data("sites")[g.BON]
    assert site["record"] == "multi_owner_assemblage"
    pair = data("layouts")[site["best"]]
    assert pair["source"] == "#430" and pair["status"] == "near"
    x = pair["terrain"]
    assert x["return_m"] == 159.1983642578125 and x["days"] == 2.3162677174122224
    assert {k for k, v in x["gates"].items() if not v["pass"]} == {"capacity"}


def test_per_lot_and_lidar():
    layers = data("layers")
    grids = data("summary")["grids"]
    for v in grids.values():
        assert v["identity"] and all(
            z["resolution_m"] == 1 and z["different"] == 0 for z in v["identity"]
        )
    for k, r in data("layouts").items():
        if any(
            max(x["width_m"], x["depth_m"]) > 5
            for i in k.split("+")
            for x in layers[i].values()
        ):
            assert r["status"] == "boundary review"
        if "grid" not in r:
            continue
        t = r["terrain"]
        assert r["fit"]["floor_m"] == t["fit"]["floor_m"]
        if t["missing"]:
            assert r["status"] == "pending_lidar"
        else:
            assert t["return_m"] == 149.014404296875
            assert r["status"] == g.gate.decision(
                g.f.inputs(t),
                r["fit"],
                native_verified=True,
                lots=[layers[i] for i in k.split("+")],
                cat_clear=t["cat_clear"],
                descent_clear=t["return_clear"],
                land=r["land"],
            )


def test_wa_cap():
    keys = list(g.priority())
    assert list(data("wa")) == keys[:30]
    assert list(data("pending")) == keys[30:] and len(keys) == 443
    assert len(data("tnm")) == 2
    for v in data("tnm").values():
        assert (
            v["checked"]
            and v["products"]
            and not v["new"]
            and v["status"] == "pending_lidar"
        )


def test_calibration_scope():
    s = data("summary")
    assert (
        s["sha256"] == sha256(Path(g.gate.__file__).read_bytes()).hexdigest() == g.c.SHA
    )
    cal = data("calibration")
    assert cal["ranking"] == g.read(g.f.D / "calibration.json")["ranking"]
    assert cal["corridor"]["fit"]["floor_m"] == 2236.420707153126
    assert cal["lidar"]["inputs"]["return_15_25_m"] == 482.558837890625
    assert cal["lidar"]["inputs"]["vert_above_floor_m"] == 804.4054647218741
    assert s["controls"][0]["land"] == "operating land review"
    assert all(v["land"] == g.gate.EXCLUDED for v in s["controls"][1:])
    assert [v["label"] for v in s["controls"][1:]] == [
        "Cache",
        "Weber 57",
        "Weber 220060005",
        "Powder Mountain",
        "Madison",
        "Yellowstone Club",
    ]
    assert 0 < s["bytes"] <= 2**31 and min(s["free_bytes"]) >= 6 * 2**30
    for path in g.D.glob("*.json"):
        safe(g.read(path))
