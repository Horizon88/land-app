import hashlib
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import check_or_gaps as check
    import snowrecon_or_gaps as g

EXPECTED = {
    "Union": "MapTaxlot,ORTaxlot",
    "Grant": "MapTaxlot",
    "Wallowa": "OBJECTID,Taxlot",
    "Baker": "MapTaxlot",
    "Harney": "MapTaxlot",
    "Deschutes": "TAXLOT",
    "Klamath": "MAPTAXLOT_",
    "Lake": "MapTaxlot",
    "Hood River": "MAPTAXLOT",
    "Wasco": "MapTaxlot",
    "Jefferson": "MapTaxlot",
    "Lane": "maptaxlot",
    "Linn": "PIN",
    "Marion": "TAXLOT",
    "Clackamas": "OBJECTID,TLNO",
    "WA": "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD",
    "Umatilla": "map_tax",
    "Jackson": "MAPTAXLOT",
    "Josephine": "TAXLOT",
    "Multnomah": "ORTAXLOT",
    "Douglas": "TAXID,MTLACREAGE,PROPCLASS",
}
BASE = {
    "east-or": "cc9724482dc9875de614706d5d8f46bbbaacaee705fdcd28e374298e69398f27",
    "warners-east-cascades": "7b79a9234e1fb6bb898fc1d6cd31f1234aa0c514d7e6b9b9fe5e5847b90da8ba",
    "south-cascades": "ae05e7c28c0a5a419bcf6b09a0c9d8212cac1e7878e7dab8c0f78ac13f7f1e25",
    "wa-west": "8985632e115e9d356acb091ae2089b5084b7936a46094c7a36cadd7c3ec02af9",
    "pnw-sweep": "3339e0bd5de54019b555b813bb7cde489c8d4af9216f70dd624c35df11fb3c49",
}


def read(name):
    return json.loads((g.OUT / (name + ".json")).read_bytes())


@pytest.mark.parametrize("source", EXPECTED)
def test_public_fields(source):
    assert g.FIELDS.keys() == EXPECTED.keys()
    assert g.FIELDS[source] == EXPECTED[source]
    if source == "Douglas":
        assert read("sources")[source]["fields"] == EXPECTED[source].split(",")


@pytest.mark.parametrize("deck", BASE)
def test_ranked_rows_unchanged(deck):
    path = g.ROOT / deck / "index.json"
    if path.exists():
        raw = path.read_bytes()
    else:
        assert deck == "pnw-sweep"
        # The separate PR is optional in a shallow checkout. Its full input
        # digest is also verified by the builder before processing.
        proc = subprocess.run(
            ["git", "show", g.PIN + ":docs/snowrecon_us/pnw-sweep/index.json"],
            check=False,
            capture_output=True,
        )
        if proc.returncode:
            pytest.skip("Pinned #219 input unavailable in shallow checkout")
        raw = proc.stdout
        assert hashlib.sha256(raw).hexdigest() == g.PNW_SHA
    state = sorted(
        (r["snowrecon_id"], r["tier"], r["passed"]) for r in json.loads(raw)["rows"]
    )
    assert hashlib.sha256(json.dumps(state).encode()).hexdigest() == BASE[deck]


def test_complete_and_separate():
    check.check(g.OUT)
    assert "shadow" not in (g.OUT / "index.html").read_text().lower()
    index = read("index")
    assert not index["rows"] and not index["passes"]
    report = read("report")
    t = report["totals"]
    assert t["received"] == t["duplicate"] + t["records"] == 335
    assert t["query_cells"] == 13026
    assert t["prior"] == t["private"] == t["routed"] == 0
    assert t["fee_overlaps"] == t["records"] == t["ambiguous"] + t["public"] == 12
    assert [round(w["fit"]["floor_m"]) for w in report["windows"].values()] == [
        1683,
        1716,
        1546,
        1533,
        1465,
        1499,
    ]
    data = read("shadow")
    s = data["summary"]
    assert len(data["sites"]) == 278
    assert sum("query_pixels" in r for r in data["cells"]) == 112
    assert [
        (v["qualifying_cells"], v["shadow_passes"], v["distinct_shadow_sites"])
        for v in s["all"]["rungs"]
    ] == [(48, 10, 4), (91, 18, 12)]
    assert all(
        v["shadow_passes"] == 0 for k in ["wallowas", "steens"] for v in s[k]["rungs"]
    )
    assert s["elkhorns"]["rungs"][1]["existing"]["shadow_passes"] == 1
    assert [(r["cell"], r["gaps"]) for r in data["cells"] if r.get("gaps")] == [
        (147, {"41045": 44834})
    ]


def test_shared_discretion_and_diagnostic_only():
    data = read("shadow")
    hit = next(r for r in data["sites"] if r["parcel"] == "P51096")
    assert hit["R0"]["shadow_tier"] == "unverified"
    for r in hit["rungs"]:
        assert r["shadow_tier"] == "discretion"
        assert r["shortfall"]["value"] == 145.03322277918096
        assert r["shortfall"]["margin"] == -4.96677722081904
    hit["rungs"][0]["shadow_tier"] = "pass"
    with pytest.raises(ValueError, match="decision"):
        check.check_shadow(check.payload(g.SHADOW, data))


def test_disk_guard(monkeypatch, tmp_path):
    monkeypatch.setattr(g, "WORK", tmp_path)
    with patch.object(g.shutil, "disk_usage") as disk:
        disk.return_value.free = 5 * g.GIB - 1
        with pytest.raises(RuntimeError, match="Disk guard"):
            g.guard()
