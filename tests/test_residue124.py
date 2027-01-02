"""Offline v21.24 source, guard and publication checks."""

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest

from test_dossier_link_precedence import AUDIT82_LINKS

with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
    import snowrecon_residue124 as r
    from check_snowrecon_story import safe


def data(key):
    return r.read(r.D / (key + ".json"))


def test_sweetgrass():
    s = data("sweetgrass")
    assert s["parcels"] == [
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    ]
    assert s["outcome"] == "unresolved" and s["same_record"] and len(s["lots"]) == 15
    assert s["controls"] == data("rule10")["controls"]
    assert all(c["land"] == r.e.gate.EXCLUDED for c in s["controls"])
    assert s["ski_rows"] == 26 < s["irs_rows"]
    assert all(v["count"] == 0 for v in s["operating_25km"].values())
    assert min(v["nearest_m"] for v in s["permit_samples"]) == 106051.3169281556
    for v in s["lots"].values():
        assert v["gap_m"] <= 5
        assert (
            v["Big Sky Resort"] == [False, False]
            and v["controls"] == [[False, False]] * 2
        )
        assert not any(
            v[k]
            for k in ("trigger", "club_terms", "operating_hit", "irs_name", "irs_mail")
        )
    assert data("control") == r.read("data/s2p90/control.json")


def test_block_replay():
    rows = data("layouts")
    assert Counter(x["status"] for x in rows) == {"short": 9, "desk": 3}
    old = r.read(r.e.D / "ends.json")
    for x in rows:
        trace = old[x["trace"]]
        assert (
            trace["range"] == "Crazies"
            and trace["rank"] > 108
            and trace["outcome"].startswith("pending")
        )
        assert not r.e.COMPARE.intersection(x["parcels"])
        assert len(x["travel"]) == 7 and x["land"] == "unresolved"
        assert not x["lead"] and not x["discretion"]
        assert x["fit"]["n"] >= 6 and x["median_m"] == trace["median_m"]
        if x["status"] == "desk":
            assert (
                "native" not in x
                and data("roles")[trace["block"] + "|base"]["road_m"] > 1000
            )
            continue
        archive = data("native")[x["grid"]]
        sw = x["native"]["sweep"]
        assert (
            not archive["info"]["missing"] and sw["sha256"] == archive["info"]["sha256"]
        )
        assert all(
            v["resolution_m"] == 1 and not v["different"] for v in archive["identity"]
        )
        assert sw["inside"]["drop_m"] < 145 and sw["within"] == 0
        assert x["governing_fit"]["n"] >= 6
        assert (
            x["start_margin_m"]
            == sw["longest"]["start_m"] - x["governing_fit"]["floor_m"]
        )
    assert (
        rows[1]["start_margin_m"] < 0
        and rows[1]["terrain"]["return_m"] == 135.550048828125
    )
    g = rows[1]["guard"]
    assert g["lot_roles"] == {
        "49034215301010000": "centroid_only",
        "49034222301010000": "needed capacity",
    }
    assert rows[1]["terrain"]["days"] == 3.8785137457905665
    assert data("native")["grid7"]["first"][".info"]["missing"] == 500231
    assert len(rows[8]["guard"]["governing_lots"]) == 1


@pytest.mark.parametrize("code", [401, 403, 499, 429, 503])
def test_stop_host(tmp_path, monkeypatch, code):
    monkeypatch.setattr(r, "W", tmp_path)
    with patch.object(r.session, "get") as get:
        resp = get.return_value.__enter__.return_value
        resp.status_code = code
        resp.headers = {"Retry-After": "300"}
        resp.is_redirect = False
        for i in range(4):
            assert r.fetch(str(i), "https://example.test/tile") is None
        assert get.call_count == 1
        assert r.read(tmp_path / "log")[0]["retry_after"] == "300"


def test_evidence():
    for p in r.D.glob("*.json"):
        safe(r.read(p))
    log = data("requests")
    assert sum(x["bytes"] for x in log) == data("disk")["bytes"] < 2**30
    assert all(x["utc"] and x["free"] >= 6 * 2**30 and "retry_after" in x for x in log)
    assert all(
        x["events"] == ["fetched", "used", "deleted"] for x in data("disk")["tiles"]
    )
    assert not any(x["status"] in [429, 503] for x in log)
    assert (
        max(
            Counter(
                x["tag"] for x in log if x["host"] == "prd-tnm.s3.amazonaws.com"
            ).values()
        )
        <= 3
    )
    assert len(r.read("docs/dossiers/us-residue124.json")) == 12
    for k in ("reports", "targets"):
        path = "docs/dossiers/" + k + ".json"
        before = json.loads(
            subprocess.check_output(
                ["git", "show", "5d16cd2c097b6900fd206252a0c29e125d554d46:" + path]
            )
        )
        after = r.read(path)
        if k == "targets":
            before["parcels"].update(AUDIT82_LINKS)
        for group, v in before.items():
            if k == "reports":
                assert after[group] == v
            else:
                assert all(after[group][key] == value for key, value in v.items())
