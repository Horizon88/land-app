import hashlib
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_orwa_assemblies3 as o
    import snowrecon_public_contact as contact
    from check_orwa_assemblies3 import check
    from check_snowrecon_privacy import check_us_metrics


def test_lane_a_parity():
    # Exact source and configuration at lane A 1beaa0fa46da00d34b173ff6b3df43d4aa8849ce.
    f = Path(contact.__file__)
    assert (
        hashlib.sha256(f.read_bytes()).hexdigest()
        == "1ed351c3ed3182baea4c1eae3dcf587a39752f3d7fd40b74cf1b428576968bb3"
    )
    assert (
        hashlib.sha256(f.with_suffix(".json").read_bytes()).hexdigest()
        == "2489881b389570842980f47487687e46d05091de2c43bf2be7d8d1c5398a8129"
    )
    parcel, fee = sh.box(0, 0, 20, 20), sh.box(23, 0, 43, 20)
    assert o.public_contact(parcel, fee, 0) == 0
    assert o.public_contact(parcel, fee, 5) > 0
    assert o.public_contact(parcel, sh.STRtree([fee, fee])) == o.public_contact(
        parcel, fee, 10
    )


def test_packet():
    check(o.OUT, check_us_metrics)
    d = o.read(o.OUT / "seeds.json")
    assert d["pool_b"]["contacts"] == {
        "public": [0, 19, 24, 29],
        "USFS": [0, 13, 17, 22],
        "WA DNR": [0, 6, 7, 7],
        "OR state forest": [0, 0, 0, 0],
    }
    assert d["pool_b"]["seeds"] == 19
    assert [d["by_source"][k]["seeds"] for k in ("242", "250")] == [6, 1]
    assert o.read(o.OUT / "report.json")["totals"]["binding_gates"] == {
        "floor": 5,
        "steep": 3,
    }


def test_tiers_unchanged():
    assert (
        o.digest(
            {
                n: [(r["snowrecon_id"], r["tier"], r["passed"]) for r in o.a.deck(n)]
                for n in (
                    *o.a.DECKS,
                    "pnw-assemblies",
                    "east-or",
                    "or-gaps",
                    "central-cascades",
                )
            }
        )
        == "abe211631d3a09d702a781e98fb6a720f60b71fa40bc9db3d962d70152838410"
    )
    if o.SECOND.exists():
        assert (
            o.us.file_digest(o.SECOND / "index.json")
            == o.read(o.OUT / "plan.json")["source_250"]["index.json"]
        )


def test_discretion_exact_boundary():
    row = next(r for r in o.a.deck("pnw-assemblies") if r["tier"] == "discretion")
    assert row["passed"] is False
    for value, tier in [
        (144.999999, "fail"),
        (145, "discretion"),
        (149.999999, "discretion"),
        (150, "pass"),
    ]:
        r = dict(row, return_15_25_m=value, calibration=row["calibration"].copy())
        o.us.apply(r)
        assert r["calibration"]["tier"] == tier
        if tier == "discretion":
            assert (
                r["passed"] is False and r["calibration"]["shortfall"]["value"] == value
            )
            assert all(
                g["pass"] is (k != "intermediate")
                for k, g in r["calibration"]["gates"].items()
            )


def test_direction_adjacency_and_cap():
    parcels = {str(i): sh.box(i * 20, 0, i * 20 + 20, 20) for i in range(10)}

    def line(group):
        return len(group), sh.LineString([(5, 10), (20 * len(group) - 5, 10)])

    def grow(lots, measure=line):
        with patch.object(o.mt, "inverse", lambda x, y: (x, y)):
            return list(o.extensions(["0"], lots, measure))

    assert [len(g) for g, _ in grow(parcels)] == list(range(2, 9))
    assert not grow({**parcels, "1": sh.box(20, 0, 40, 19.999)})
    assert not grow(
        parcels, lambda group: (len(group), sh.LineString([(22, 10), (30, 10)]))
    )
    assert not grow(parcels, lambda group: (1, line(group)[1]))


@pytest.mark.parametrize("excluded", ["public", "tribal"])
def test_no_bridge(excluded):
    shapes = {
        ("41001", str(i)): {0: (None, sh.box(20 * i, 0, 20 * i + 20, 20))}
        for i in range(3)
    }
    with patch.object(o.rec, "exclusion", side_effect=[None, excluded, None]):
        raw, status = o.first.private_parts(shapes)
    assert status[excluded] == 1 and not any(o.first.graph(raw).values())


def test_fields():
    assert o.FIELDS["WA"] == "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD"
    for source, fields in o.FIELDS.items():
        assert o.p.SOURCES[source][1] == fields
        with pytest.raises(ValueError, match="Unexpected parcel fields"):
            o.p.identify(source, dict.fromkeys([*fields.split(","), "extra"]))
