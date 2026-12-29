"""Exercise station selection offline and replay the recorded control fits."""

import json
from pathlib import Path

from scripts import snowrecon_us_gates as us


def test_calibration_and_controls():
    data = json.loads(
        (Path(__file__).parents[1] / "data/snowrecon_ladder_controls.json").read_bytes()
    )
    baseline = json.loads(
        (us.ROOT / "data/snowrecon_us_calibration.json").read_bytes()
    )["controls"]
    from scripts.snowrecon_inputs import payload

    data = payload("data/snowrecon_ladder_controls.json", data)
    assert set(data) == set(baseline) | {"McCall"}
    for name, site in data.items():
        assert list(site["rungs"]) == ["R0", "R1", "R2"]
        base = site["rungs"]["R0"]
        for rung, f in site["rungs"].items():
            stations = f["stations"]
            for k, v in us.fitted(stations).items():
                assert v == f[k]
            assert all(len(s["years"]) == us.sl.SEASONS for s in stations)
            if rung == "R1":
                assert all(s["id"].split(":")[1] == site["state"] for s in stations)
            if rung == "R2":
                assert stations[: base["n"]] == base["stations"]
                assert all(s["id"].startswith("USC") for s in stations[base["n"] :])
            if name == "McCall":
                assert abs(f["floor_m"] - 1700) <= f["se_m"]
            else:
                assert us.floor_test(f)[1] == f["floor_tier"] != "fail"
        if name != "McCall":
            for key in (
                "floor_m",
                "se_m",
                "n",
                "r2",
                "floor_tier",
                "ski_ac_above_floor",
            ):
                assert base[key] == baseline[name][key]


def test_masks_and_radius(monkeypatch):
    inventory = {
        "1:OR:SNTL": ("a", 1500, (44.65, -119.3)),
        "2:ID:SNTL": ("b", 1500, (44.65, -119.2)),
        "3:OR:SNTL": ("c", 1500, (45.01, -119.3)),
        "4:OR:SNTL": ("d", 1500, (44.5, -118.1)),
        "5:OR:SNTL": ("e", 1500, (44.5, -117.5)),
    }

    def sample(k):
        return {"id": k, "elev_m": 1500, "snow_days": 15}

    monkeypatch.setattr(us, "inventory", lambda: inventory)
    monkeypatch.setattr(us, "annual", sample)
    monkeypatch.setattr(
        us,
        "coop_inventory",
        lambda: {
            "complete": (1000, (44.6, -119.3)),
            "distant": (1200, (44.5, -117)),
            "incomplete": (1300, (44.5, -119.2)),
        },
    )
    monkeypatch.setattr(
        us, "coop_metric", lambda k: None if k == "incomplete" else sample(k)
    )
    result = us.station_ladder(44.5, -119.3, "OR", "blue")
    assert result["R0"] == us.floor(44.5, -119.3)
    ids = {k: [s["id"] for s in f["stations"]] for k, f in result.items()}
    assert ids["R0"] == ["1:OR:SNTL", "2:ID:SNTL", "3:OR:SNTL"]
    assert ids["R1"] == ["1:OR:SNTL", "4:OR:SNTL"]
    assert ids["R2"] == ids["R0"] + ["complete"]
    assert result["R2"]["coop_checked"] == 2
    assert all(f["floor_m"] is None for f in result.values())
