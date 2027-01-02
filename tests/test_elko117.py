"""Offline checks. No requests to parcel services."""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]):
    import snowrecon_elko117 as lane
    import snowrecon_search_gate2 as gate
    from check_snowrecon_story import safe


def read(k):
    return json.loads((lane.D / (k + ".json")).read_bytes())


def test_probes(tmp_path, monkeypatch):
    rows = read("sources")
    assert len(rows) == len({r["source"] for r in rows}) == 15
    assert (
        rows[0]["source"] == "Elko assessor"
        and rows[0]["http"] == 200
        and rows[0]["identity"] == "unknown"
    )
    assert not any(lane.can_group(r) or r.get("bulk") for r in rows)
    assert not lane.can_group(
        {"identity": "yes", "mailing": "yes", "permitted_pattern": False}
    )
    monkeypatch.setattr(lane, "W", tmp_path)
    with patch.object(lane.requests, "get") as http:
        lane.save(tmp_path / "log", rows)
        lane.nv()
        lane.ak()
        with pytest.raises(ValueError):
            lane.attempt("layers", rows[1]["url"] + "/query", {"where": "1=1"})
        http.assert_not_called()
    for status in [403, 401, 200, 504]:
        h = [{"http": status}]
        assert not lane.allowed(h, "Elko assessor", False)
        assert lane.allowed(h, "TNM kenai DEM", True) == (status == 504)
        assert not lane.allowed(h * 2, "TNM kenai DEM", True)


def test_parser_only_flags(tmp_path, monkeypatch):
    monkeypatch.setattr(lane, "W", tmp_path)
    with patch.object(
        lane,
        "attempt",
        return_value=(
            [{}],
            b'<div class="ownership"><div>REDACTED<p>WITHHELD</p></div></div>',
        ),
    ):
        lane.schema("Elko assessor", "", html=True)
    assert "REDACTED" not in (tmp_path / "log").read_text()
    assert "WITHHELD" not in (tmp_path / "log").read_text()
    assert not lane.can_group(lane.log()[0])


def test_held():
    rows = read("corners")
    assert rows == lane.corners() and len(rows) == 58
    assert all(
        r["status"] == "ownership_unverified"
        and not r["candidate"]
        and not r["discretion"]
        and len(r["travel"]) == 7
        for r in rows
    )
    assert sum(r["archived_return_m"] is not None for r in rows) == 13
    assert max(r["archived_return_m"] or 0 for r in rows) == 169.3211669921875
    assert all(r["prior_floor"] == "floor_near_miss" for r in rows if r["n"] == 5)
    assert lane.land_control(operator_permit=True) == "operator permit only"
    assert lane.land_control(inside=True, operator_permit=True) == "resort or club land"


def test_windows():
    w = read("windows")
    assert w == json.loads(json.dumps(lane.windows(read("sources"))))
    assert len(w[0]["counts"]) == 1281 and min(w[0]["counts"]) == 6
    assert [r["lpc"] for r in w] == [549, 6, 6]
    assert all(r["dem"] == 0 and r["status"] == "closed_by_data" for r in w)
    assert lane.available("unknown", "yes", "yes") == "closed_by_data"
    assert lane.available("yes", "yes", "yes") == "ready_for_screen"


def test_pins():
    for rev, path in [
        ("0105f964", gate.__file__),
        ("a8a61903", "scripts/snowrecon_search_gate2_private.py"),
    ]:
        p = Path(path).resolve().relative_to(Path.cwd())
        assert p.read_bytes() == subprocess.check_output(["git", "show", f"{rev}:{p}"])
    d = json.loads(Path("docs/snowrecon_us/provenance115/ledger.json").read_bytes())
    ruby = next(x for x in d if x["site"] == "Ruby")
    assert ruby["check"]["above_floor"]["return_m"] == 157.402587890625
    assert not ruby["at_floor"] and ruby["margin_m"] == -164.99746786214428


def test_privacy_budget():
    m = read("meter")
    rows = read("sources")
    assert min(r["free"] for r in rows) == m["minimum_free"] >= 6 * 2**30
    assert sum(r["bytes"] for r in rows) == m["total_bytes"] < 0.3 * 2**30
    assert m["ak_bytes"] <= 50000000 and m["lidar_bytes"] == 0
    ids = [i.split("|")[-1] for i in lane.load("snowrecon_us_wy103/blocks")["held"]]
    for p in lane.D.iterdir():
        if p.suffix == ".json":
            safe(json.loads(p.read_bytes()))
        assert not any('"' + i + '"' in p.read_text() for i in ids)
        assert "lead" not in p.read_text().lower()
