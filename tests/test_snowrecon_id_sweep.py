import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_id_sweep as ids
    from check_snowrecon_privacy import check_id_sweep


def read(name):
    return json.loads((ids.OUT / (name + ".json")).read_bytes())


@pytest.mark.parametrize(
    "name,fields",
    [
        ("state", "PARCEL_ID,County,FIPS,ASR_ACRES,PUBLIC_STD,ASR_CATS"),
        ("Benewah", "Parcel,pin,GIS_Acres,ClassCd"),
        ("Clearwater", "PARCEL_ID,ACRES,ClassCd,PropClsDes"),
        ("Latah", "PARCEL_ID"),
        ("Idaho", "Parcel_ID"),
        ("Shoshone", "PV_ID"),
        ("Bonner", "pin"),
        ("Boundary", "parcel_id"),
        ("Kootenai", "PIN"),
        ("Blaine", "Parcel_Num"),
        ("Fremont", "PIDN"),
    ],
)
def test_request_fields(name, fields, tmp_path):
    url, allowed = ids.STATE if name == "state" else ids.LOCAL[name]
    assert allowed == fields
    with patch.object(ids.requests, "post") as post:
        post.return_value.json.side_effect = [
            {"count": 1},
            {"objectIds": [1]},
            {"features": [{"properties": dict.fromkeys(fields.split(",")), "geometry": None}]},
        ]
        ids.mt.save(tmp_path / "cell.json", dict(affine=[1, 0, 0, 0, -1, 0]))
        ids.np.savez_compressed(tmp_path / "cell.npz", candidate=ids.np.ones((2, 2), bool))
        ids.configured(
            ids.sweep.acquire,
            WORK=tmp_path,
            FIELDS=allowed,
            query=ids.partial(ids.query, url, allowed, "1=1"),
        )(tmp_path / "cell.json")
        assert [call.kwargs["data"].get("outFields") for call in post.call_args_list] == [
            None,
            None,
            fields,
        ]
        with pytest.raises(ValueError):
            ids.query(url, allowed, "1=1", dict(outFields="*"))
        assert post.call_count == 3


def test_grid_and_fits():
    fits = read("fits")
    rows = {(r["lat"], r["lon"]): r for r in fits["rows"]}
    assert len(rows) == 391
    assert fits["unverified_cells"] == [
        r["cell"] for r in fits["rows"] if r["inside"] and r["floor_m"] is None
    ]
    for lat, lon, h, se, n in [
        (46.8, -115.3, 1255, 26, 8),
        (46.8, -115.7, 1275, 25, 10),
        (46.48, -115.3, 1256, 43, 8),
        (46.48, -115.7, 1261, 40, 6),
        (47.12, -115.7, 1322, 36, 9),
        (47.12, -116.1, 1326, 37, 7),
        (47.44, -116.1, 1320, 37, 6),
        (47.44, -116.5, 1320, 37, 6),
    ]:
        r = rows[lat, lon]
        assert ids.eligible(r)
        assert (round(r["floor_m"]), round(r["se_m"]), r["n"]) == (h, se, n)


def test_public_bundle():
    check_id_sweep(ids.OUT)
    report = read("report")
    for key, total in report["totals"].items():
        assert total == sum(w.get(key, 0) for w in report["windows"].values())
    assert report["totals"]["prior"] == len(report["also_in"])
    for row in read("index")["rows"]:
        if row["tier"] == "discretion":
            note = row["calibration"]["shortfall"]
            assert -ids.us.CFG["discretion_margin_m"] <= note["margin"] < 0
            assert all(
                g["pass"] is True for k, g in row["calibration"]["gates"].items() if k != note["gate"]
            )
