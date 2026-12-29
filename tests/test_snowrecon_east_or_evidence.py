"""Offline replay of every published diagnostic. No NOAA requests."""

import json
from collections import Counter

import pytest

from scripts import snowrecon_east_or_evidence as eo
from scripts import snowrecon_mountain_checks as checks


def read(name):
    return json.loads((eo.OUT / name).read_bytes())


def test_all_station_sets_replay():
    rows = read("index.json")["rows"]
    d = json.loads(eo.LEDGER.read_bytes())
    checks.check_evidence(d, rows)
    assert len(rows) == 135
    counts = Counter()
    for v in rows:
        assert (
            v["tier"] == "unverified" and not v["passed"] and v["capacity_days"] is None
        )
        point = v["lat"], v["lon"]
        fits = d["cards"][v["snowrecon_id"]]
        for k, f in fits.items():
            stations = [d["stations"][i] for i in f["stations"]]
            assert eo.diagnostic(eo.us.fitted(stations)) == eo.diagnostic(f)
            if f["floor_m"] is not None:
                counts[k] += 1
            for s in stations:
                assert eo.us.sl.distance(point, s["point"]) <= (
                    100 if k == "R1" else 60
                )
                if k == "R1":
                    line = eo.us.CFG["diagnostics"]["crests"][eo.crest(v)]
                    assert ":OR:SNTL" in s["id"]
                    assert eo.us.crest_side(s["point"], line) == eo.us.crest_side(
                        point, line
                    )
                if k == "R0":
                    assert s["id"].endswith(":SNTL")
        assert fits["R2"]["stations"][: fits["R0"]["n"]] == fits["R0"]["stations"]
        assert all(
            i.startswith("USC") for i in fits["R2"]["stations"][fits["R0"]["n"] :]
        )
    assert counts == {"R1": 16, "R2": 75}
    assert all(t["change"] == 0 for t in d["tier_changes"].values())


def test_centroid_references():
    refs = json.loads(eo.LEDGER.read_bytes())["reference_fits"]
    w = refs["Wallowa"]
    assert [w[k]["n"] for k in ["60", "80", "100"]] == [5, 9, 19]
    assert round(w["100"]["floor_m"]) == 1736 and round(w["100"]["se_m"]) == 76
    assert refs["Grant"]["100_OR"]["n"] == 17
    assert round(refs["Grant"]["100_OR"]["r2"], 2) == 0.38
    assert round(refs["Baker"]["100_OR"]["r2"], 2) == 0.39
    assert round(refs["Harney"]["150"]["floor_m"]) == 2306
    assert [refs["Harney"][k]["n"] for k in ["60", "80", "100", "150"]] == [2, 2, 3, 8]


def test_ledger_rejects_added_fields_and_changed_verdict():
    rows = read("index.json")["rows"]
    d = json.loads(eo.LEDGER.read_bytes())
    station = next(iter(d["stations"].values()))
    station["unexpected"] = "text"
    with pytest.raises(ValueError):
        checks.check_evidence(d, rows)
    del station["unexpected"]
    d["tier_changes"]["pass"]["after"] = 1
    with pytest.raises(ValueError):
        checks.check_evidence(d, rows)
