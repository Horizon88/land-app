import hashlib
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_mtid_gaps as gaps


def read(name):
    return json.loads((gaps.OUT / (name + ".json")).read_bytes())


@pytest.mark.parametrize(
    "name,fields",
    [
        ("MT", "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres"),
        ("WY", "parcelnb,jurisdicti,landgrossa,FID"),
        ("ID", "PARCEL_ID,County,FIPS,ASR_ACRES,PUBLIC_STD,ASR_CATS"),
        ("Elmore", "PARCEL_ID,Acres"),
        ("Adams", "PARCEL_ID,Acres"),
        ("Clearwater", "PARCEL_ID,ACRES,ClassCd,PropClsDes"),
        ("Benewah", "Parcel,pin,GIS_Acres,ClassCd"),
        ("Blaine", "Parcel_Num"),
        ("Fremont", "PIDN"),
        ("Bonner", "pin"),
        ("Boundary", "parcel_id"),
        ("Kootenai", "PIN"),
        ("Shoshone", "PV_ID"),
        ("Idaho", "Parcel_ID"),
        ("Latah", "PARCEL_ID"),
    ],
)
def test_allowlist(tmp_path, name, fields):
    layer = {**gaps.DIRECT, **gaps.LOCAL, "ID": gaps.STATE}[name]
    assert layer[1] == fields
    with patch.object(gaps.requests, "post") as post, patch.object(gaps, "WORK", tmp_path), patch.object(
        gaps, "disk"
    ):
        post.return_value.json.side_effect = [
            dict(count=1),
            dict(objectIds=[1]),
            dict(features=[dict(properties=dict.fromkeys(fields.split(",")), geometry=None)]),
        ]
        gaps.acquire(tmp_path, name, gaps.np.ones((2, 2), bool), dict(affine=[1, 0, 0, 0, -1, 0]), layer)
        assert [c.kwargs["data"].get("outFields") for c in post.call_args_list] == [None, None, fields]
        with pytest.raises(ValueError):
            gaps.request(layer, dict(outFields="*"))
        assert post.call_count == 3


@pytest.mark.parametrize(
    "deck,digest",
    [
        ("../bitterroot/index", "637ea5eb2e6bb6812867ec79d8711479424ee5d4f3fe2db75b0201f404c7741e"),
        ("clearwater/index", "162b0ccaa412f710a50fd6e8438d8e8711806503d79acd46095712a4551bec7a"),
        # Nine Wyoming cards after removing the duplicate Teton pair already in id-sweep.
        ("wy-sweep/index", "dec8269bf3e84fe24d7c66cab013d16bbd55cae9b8fe5035c9a63b320ca3a7a3"),
        ("id-sweep/index", "4b65a0c2211dad360987eb7a7435874b0548adb373a262931f6ae2b867a32345"),
    ],
)
def test_source_verdicts_unchanged(deck, digest):
    try:
        rows = gaps.source(deck)["rows"]
    except subprocess.CalledProcessError:
        assert not (gaps.OUT.parent / (deck + ".json")).exists()
        pytest.skip("Source PR is absent from this shallow checkout")
    verdicts = [
        (x.get("parcel", x.get("ids")), x.get("tier", x.get("calibration", {}).get("tier")), x["passed"])
        for x in rows
    ]
    assert hashlib.sha256(json.dumps(verdicts, sort_keys=True).encode()).hexdigest() == digest


def test_grid_and_ward():
    fit = read("fits")
    assert fit["free_bytes"] >= 5 * 2**30
    for r, h, se, n in [(fit["rows"][0], 2232, 56, 6), (fit["reference"], 2260, 48, 7)]:
        assert (round(r["floor_m"]), round(r["se_m"]), r["n"]) == (h, se, n)
    data = read("shadow")
    assert gaps.Counter(r["grid"] for r in data["cells"]) == dict(mt=166, id=142, wy=158, south=171)
    assert set(gaps.WARD) == {pid for row in data["ward"] for pid in row["ids"]}
    evidence = json.loads((gaps.ROOT / "docs/bitterroot/evidence/index.json").read_bytes())["cards"]
    for row in data["bitterroot"]:
        assert evidence["BR-" + "-".join(row["ids"])]["floor_evidence"] == row["evidence"]
    assert all(set(cell["evidence"]) == {"R0", "R1", "R2"} for cell in data["cells"])


def test_no_shadow_publication():
    gaps.privacy(gaps.OUT)
    data = read("index")
    assert all("shadow" not in path for path in data["_inputs"])
    assert "shadow" not in json.dumps(data) and "diagnostic" not in json.dumps(data)
    for r in data["rows"]:
        assert r["zone"].startswith(("Adams", "Elmore", "red-lodge"))
        assert r["calibration"]["basis"] == "D_star"
        assert r["passed"] == all(g["pass"] for g in r["calibration"]["gates"].values())
    for cell in read("shadow")["cells"]:
        for r in cell.get("sites", []):
            if r["shadow_tier"] == "discretion":
                note = r["shortfall"]
                assert -gaps.us.CFG["discretion_margin_m"] <= note["margin"] < 0
                assert note["value"] == r["gates"][note["gate"]]["value"]
                assert all(g["pass"] for k, g in r["gates"].items() if k != note["gate"])
