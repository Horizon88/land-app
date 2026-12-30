import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

import shapely as sh
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_sweetgrass as sg

data = json.loads(sg.OUT.read_bytes())


def test_boundary_width():
    p = sh.box(500000, 5000000, 500100, 5000100)
    for width in [4.999, 5, 5.001]:
        (part,) = sg.overlap(p, sh.box(499990, 5000010, 500000 + width, 5000090))
        assert abs(part["max_depth_m"] - width) < 0.000001
        assert part["review"] == (width > 5)
    assert sg.overlap(p, sh.box(500001, 5000001, 500002, 5000002))[0]["review"]


def test_scope():
    assert data["same_private"] is True
    assert data["base_id"] == sg.BASE["snowrecon_id"]
    assert list(data["rows"]) == ["-".join(group) for group in sg.GROUPS]
    assert len(data["neighbors"]["geometries"]) >= 80
    assert not re.search(
        r'"(?:owner[^"]*|mailing[^"]*|address|registry|accountno|assessment[^"]*)"\s*:',
        json.dumps(data),
        re.I,
    )
    assert all(w["cog"] for w in (*data["source"]["windows"],))
    assert data["source"]["source_m"] == 1 and data["source"]["grid_m"] == 3
    assert data["winter_access"] == "unknown"
    assert data["sources"]["winter_status"] == "checked"
    for key, lot in data["lots"].items():
        assert lot["parcel"] == sg.IDS[key] and not lot["boundary_review"]
        strips = lot["strips"]
        assert len(strips) == int(key != "south")
        for bit in strips:
            assert bit["max_depth_m"] <= 5 and bit["area_m2"] > 0
            assert shape(bit["geometry"]).buffer(1e-9).covers(sh.Point(bit["deepest_lonlat"]))
        if key in ("north", "west", "east"):
            assert strips[0]["area_m2"] > 5
    for key in ("north", "west"):
        assert 0 < data["verify_5m"][key]["pct_at_least_35"] < 100


def test_clipped_paths_and_shared_gates():
    for key, r in data["rows"].items():
        whole = sh.union_all([sg.projected(data["lots"][k]["geometry"]) for k in r["lots"]])
        strips = sh.union_all(
            [sg.projected(strip["geometry"]) for k in r["lots"] for strip in data["lots"][k]["strips"]]
        )
        assert abs(whole.difference(strips).area - r["clipped_m2"]) < 0.01
        for kind in ["return_line", "cat", "tracked", "descent", "loop_cat"]:
            line = r.get(kind)
            if not line:
                continue
            path = sg.projected(sh.LineString(line["polyline"]).__geo_interface__)
            assert whole.buffer(0.00001).covers(path)
            assert path.disjoint(strips)
            if kind in ("descent", "return_line"):
                assert all(-25 <= v <= -15 for v in line["grade_deg"])
            else:
                assert line["max_deg"] <= (25 if kind in ("cat", "loop_cat") else 15)
        assert r["road_m"] == min(data["rows"][x]["road_m"] for x in r["lots"])
        assert r["floor_m"] == sg.BASE["floor_m"]
        assert r["steep_margin_m"] == 100 - r["steep_max_run_m"]
        result = sg.co.us.evaluate(
            dict(
                drop=r["high_m"] - r["low_m"],
                vert_above_floor_m=r["vertical_m"],
                ski_ac_above_floor=r["reachable_ac"],
                road_m=r["road_m"],
                return_15_25_m=r["return_m"],
                steep_sustained=r["steep_margin_m"] <= 0,
                transport=bool(r["cat"]),
                models=sg.co.us.capacity(r["reachable_ac"], r["reachable_vertical_m"]),
            )
        )
        assert result["gates"] == r["gates"]
        assert result["tier"] == ("pass" if key == "base" else "fail")
        if len(r["lots"]) > 1:
            assert set(r["failed"]) == {"steep"}
        assert r["land"]["wilderness_m2"] == 0 and not r["land"]["tribal_intersection"]
        assert not r["boundary_review"]


def test_into_base():
    for name in ("north", "west"):
        r = data["rows"]["base-" + name]
        line = r["descent"]["polyline"]
        assert shape(data["lots"][name]["geometry"]).contains(sh.Point(line[0]))
        assert shape(data["lots"]["base"]["geometry"]).contains(sh.Point(line[-1]))
        assert r["descent_exposure"]["overhead"] == (name == "west")
        assert r["descent_exposure"]["area_m2"] == (936 if name == "west" else 0)


def test_review_keeps_raw_gate_and_connects_loop():
    card = data["card"]
    assert card["tier"] == "steep terrain review"
    assert card["snowrecon_id"] != data["base_id"]
    assert card["sweetGrass"] == "base-north-west"
    r = data["rows"][card["sweetGrass"]]
    assert len(card["parcel_shapes"]) == 3
    assert card["parcel"] == "+".join(sorted(r["parcels"]))
    assert card["parcel_shapes"] == [data["lots"][k]["geometry"] for k in r["lots"]]
    assert abs(sg.projected(card["geometry"]).area - card["m2"]) < 0.01
    assert card["sustained_cells_touched"] == dict(cat=0, loop_cat=0, west_descent=0, **{"return": 0})
    assert r["steep_max_run_m"] == data["rows"][card["longest_lot"]]["steep_max_run_m"] > 100
    assert r["gates"]["steep"]["value"] == 1 and r["gates"]["steep"]["pass"] is False
    assert all(g["pass"] for k, g in r["gates"].items() if k != "steep")
    assert r["return_line"]["polyline"] == data["rows"]["base-north"]["descent"]["polyline"]
    assert r["loop_cat"]["polyline"][0] == r["return_line"]["polyline"][-1]
    assert r["loop_cat"]["polyline"][-1] == r["return_line"]["polyline"][0]
    assert round(data["rows"]["base-west"]["steep_max_run_m"], 2) == 100.97


def test_only_expected_strings():
    allowed = {
        *sg.IDS,
        *sg.IDS.values(),
        sg.BASE["snowrecon_id"],
        "MT-4794AFC2C63919B1",
        "+".join(sorted(sg.IDS[k] for k in ("base", "north", "west"))),
        "EPSG:26912",
        "GeometryCollection",
        "Polygon",
        "Sweet Grass, MT",
        "TIGER/Line 2025 S1100 S1200 S1400",
        "above 200 ha assembly cap",
        "base-north-west",
        "checked",
        "confirmed",
        "excluded_land",
        "failed 10 m screen",
        "fails_on_lidar",
        "outside",
        "published",
        "steep terrain review",
        "unknown",
        sg.EXCHANGE,
        *sg.EASEMENTS.values(),
        sg.PLSS,
        sg.co.DNRC,
        sg.co.west.PAD,
        sg.swan.ROADLESS,
        sg.swan.DESIGNATIONS,
        sg.winter.LAYERS["MDT"][0],
    }

    def check(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                assert re.fullmatch(r"[a-zA-Z0-9_-]+", k)
                check(v)
        elif isinstance(obj, list):
            for v in obj:
                check(v)
        elif isinstance(obj, str):
            assert obj in allowed or re.fullmatch(
                r"https://prd-tnm[.]s3[.]amazonaws[.]com/StagedProducts/Elevation/1m/Projects/(MT_Statewide_Phase5_D23|WY_YellowstoneNP_2020_D20)/TIFF/USGS_1M_12_x5[56]y5(?:09|10)_\1[.]tif",
                obj,
            )

    check(data)


def test_land_checks():
    assert data["sources"]["exchange"] == sg.EXCHANGE
    assert data["sources"]["easements"] == sg.EASEMENTS
    assert data["sale_status"] == data["winter_access"] == "unknown"
    assert data["easement_check"]["counts"] == {"state": 0, "mlr": 0}
    envelope = sh.box(*data["easement_check"]["bounds"])
    assert all(envelope.covers(shape(lot["geometry"])) for lot in data["lots"].values())
    with patch.object(sg.requests, "get") as get:
        get.return_value.json.return_value = {"count": 1}
        import pytest
        with pytest.raises(ValueError, match="Recheck"):
            sg.easement_check(data["lots"])
        assert get.call_args.kwargs["params"]["returnCountOnly"] == "true"
