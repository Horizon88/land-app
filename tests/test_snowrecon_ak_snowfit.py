"""Offline AK-0 replay and lower-48 regression checks."""

import hashlib
import json
import re
from statistics import mean, median

from scripts import snowrecon_ak_snowfit as ak


def load():
    return json.loads(ak.OUT.read_bytes())


def test_station_roles_and_winters():
    d = load()
    assert d["diagnostic"] is True
    assert d["method"]["D_star"] == ak.us.D_STAR
    assert d["method"]["window"] == ak.YEARS
    assert d["method"]["radius_km"] == 60
    stations = d["stations"]
    assert len({s["id"] for s in stations}) == len(stations)
    sensors = [r for r in stations if r["role"] == "SNTL"]
    assert len(sensors) == 78
    assert len({r["ghcn_id"] for r in sensors if r["ghcn_id"]}) == 51
    assert sum(r["eligible"] for r in sensors) == 37
    assert (
        d["fixed_window_eligible"]
        == [r["id"] for r in sensors if r["complete"] == ak.YEARS]
        == []
    )
    assert not re.search(
        r"owner|mailing|situs|assessor|register_name|legal_description",
        ak.OUT.read_text(),
        re.I,
    )
    for r in stations:
        assert r["region"] in {*ak.REGIONS, "other"}
        assert r["eligible"] == bool(
            r["role"] == "SNTL" and r["ghcn_id"] and r["years"]
        )
        if not r["ghcn_id"]:
            assert r["complete"] is None and r["snow_days"] is None
            continue
        assert set(r["complete"]) <= set(ak.YEARS)
        if r["years"]:
            assert len(r["years"]) == ak.sl.SEASONS
            assert r["years"] == [a["end"] for a in r["annual"]]
            assert r["complete"] == sorted(set(r["years"]) & set(ak.YEARS))
            assert r["snow_days"] == mean(a["snow_days"] for a in r["annual"])
            assert r["max_cm"] == median(a["max_cm"] for a in r["annual"])


def test_replay_cells_and_controls():
    d = load()
    assert set(d["regions"]) == set(ak.REGIONS)
    assert set(d["controls"]) == set(ak.CONTROLS)
    stations = d["stations"]
    by_id = {s["id"]: s for s in stations}
    for name, r in d["controls"].items():
        assert (r["region"], r["ways"]) == ak.CONTROLS[name]
        if r["geometry"] == "no_geometry":
            assert name == "Mt. Aurora" and r["top_m"] is None
        else:
            assert r["top_m"] > r["base_m"] and r["tiles"]
            assert all(
                "prd-tnm.s3.amazonaws.com" in url and "DSM" not in url.upper()
                for url in r["tiles"]
            )
            assert r == ak.operating(r, stations)
    for r in d["negatives"]:
        s = by_id[r["id"]]
        assert s["role"] == "COOP" and s["snow_days"] < ak.us.D_STAR / 2
        assert r["fit"] == ak.local(stations, s["lat"], s["lon"])
    for name, r in d["regions"].items():
        assert r["verdict"] == "not_validated" and r["reasons"]
        for cell in r["cells"]:
            assert cell["x"] % 25000 == cell["y"] % 25000 == 0
            f = ak.local(stations, cell["lat"], cell["lon"])
            assert f.items() <= cell.items()
            assert all(by_id[key]["role"] == "SNTL" for key in f["stations"])
        v = ak.verdict(
            r["cells"],
            [d["controls"][n] for n in r["controls"]],
            [n for n in d["negatives"] if n["region"] == name],
        )
        assert all(r[k] == value for k, value in v.items())


def test_validation_requires_controls_and_supported_crossing():
    cell = dict(floor_m=100, n=6, saturated=False, extrapolation_m=300)

    def check(tier="near", above=False, **updates):
        return ak.verdict(
            [{**cell, **updates}], [dict(floor_tier=tier)], [dict(above_floor=above)]
        )["verdict"]

    assert check() == "validated"
    assert (
        check(above=True)
        == check(above=None)
        == check(tier="no_geometry")
        == "not_validated"
    )
    assert (
        check(extrapolation_m=301)
        == check(saturated=True)
        == check(floor_m=None)
        == "not_validated"
    )


# Byte digests from main 0c266ca56617b1e990390aafbd9735dc95784c0a.
BASELINE = {
    "data/snowrecon_us_calibration.json": "f5d93e65965e4f8dc29a3b594fc784d136ab44ae3b5fc50d9505cec0bf473981",
    "docs/snowrecon_us/bear-river/fits.json": "4e1711b41a79d89c9fb80822a8643796973778c3cfab2cc26252a2061b8f5968",
    "docs/snowrecon_us/bigbelt-seam/fits.json": "684aad2df1fb372392eb5a6d27ba03012cfb129ef85a6ff9176b07fa6699d9ed",
    "docs/snowrecon_us/clearwater/fits.json": "9654567e6e9935cc6febea63db34fa35320b71c8840db7d39f494f25a70ba69e",
    "docs/snowrecon_us/garnet/fits.json": "e4570986672f69c77f93aa05bbb835ab253e6e32212cffa12a00adf30ac6f45d",
    "docs/snowrecon_us/id-sweep/fits.json": "7f83118307945d6c3a956241cf2f5d5d1d3d15432d27eea60a8d29a4b80335dc",
    "docs/snowrecon_us/mtid-gaps/fits.json": "0845b9200349fa1ee9bfe08d57f8a031f095fed9351767a252e072fe594de4b1",
    "docs/snowrecon_us/nv-sweep/fits.json": "b8e700a3f8ddbb3e062193306cd35fd379757e808c0a09a6ab46b894542afdba",
    "docs/snowrecon_us/payette/fits.json": "e8743559aa3d0b4207cd741fd42dc43a72c96ad8cc87eec483147ae795342367",
    "docs/snowrecon_us/pnw-sweep/fits.json": "edeade478c308351ab88f90c9e212c1954981c06d7da48a56c3ab752b2531208",
    "docs/snowrecon_us/rich/fits.json": "33fc1828b4068dd3da8824db421a60edb878648cf2e4ec8717a0755e55e336aa",
    "docs/snowrecon_us/sierra-west/fits.json": "3c41f4ca6d50cccc53d014a998c05c495cb7192c199845a1fe3e7852127ce0db",
    "docs/snowrecon_us/snake-schell/fits.json": "5ee615e2a437248308d1146f15cfe4d1bdee3d49e2bed1671c4f80d7a42684f2",
    "docs/snowrecon_us/swan-bigbelt/fits.json": "43b683658e6056001c19868d5303bf0d342783338a6aae932df9975ba631fe19",
    "docs/snowrecon_us/truckee/fits.json": "c9fd7fc2e1f08d76ff507be5a43ef049a6b6060be214819859201e1eb7c63012",
    "docs/snowrecon_us/wa-west/fits.json": "844dce698adaf3f138784f80ab20de607e708f9e9bec58b78ec1d668db10cf5b",
    "docs/snowrecon_us/wy-ranch/fits.json": "292b15d64c4fc70e6faaf736a545096e0904414d67e52078105facd09bf6e1d4",
    "docs/snowrecon_us/wy-sweep/fits.json": "9d9c3b1ca856282bb228295484f6e202a93cba5ff1a1e35d599c4712222c2a2d",
}


def test_lower_48_bytes_unchanged():
    assert "AK" not in ak.us.CFG["states"]
    for name, digest in BASELINE.items():
        assert hashlib.sha256((ak.ROOT / name).read_bytes()).hexdigest() == digest, name
