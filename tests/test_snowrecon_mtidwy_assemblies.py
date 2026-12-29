import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_mtidwy_assemblies as a
    from check_snowrecon_privacy import check_us_metrics


def test_shard():
    a.validate(a.OUT, check_us_metrics)


def test_decisions_preserved():
    s = a.read(a.OUT / "seeds.json")
    for name in a.DECKS:
        snapshot = [
            dict(
                id=r["id"],
                passed=r["passed"],
                binding_gate=r["binding_gate"],
                tier=r["tier"],
                floor_m=r["floor_m"],
            )
            for r in s["rows"]
            if r["deck"] == name
        ]
        assert a.digest(snapshot) == s["decisions"][name]
        if name == "wy-sweep":
            # #217 is outside shallow main checkouts. Digest of the published decisions at PIN.
            assert (
                s["wy_pin"] == a.PIN
                and s["decisions"][name]
                == "941e76ad631a1f42c813b971cc4a9f9f23f594bda263175a32a01282774a6ad1"
            )
        else:
            assert snapshot == [a.verdict(r) for r in a.deck(name)]
    assert s["bitterroot_missing_fit"] == sum(
        r["deck"] == "bitterroot" and r["excluded"] == "missing fit" for r in s["rows"]
    )
    for r in s["rows"]:
        assert r["excluded"] == a.excluded(r)
        if not r["excluded"]:
            assert (
                r["deck"] != "bitterroot"
                and r["floor_m"] is not None
                and r["binding_gate"] in ("capacity", "intermediate", "vertical")
            )


def test_growth():
    polys = {i: sh.box(i * 20, 0, i * 20 + 20, 20) for i in range(7)}
    polys[7] = sh.box(20, 20, 40, 40)
    polys[8] = sh.box(0, -15, 19.999, 0)

    def groups(blocked):
        return list(a.grow((0,), polys, lambda k: k not in blocked, lambda k: 20 if k == 7 else 0))

    assert groups(set())[0:2] == [(0, 1), (0, 1, 7)]
    assert max(map(len, groups(set()))) == 5
    assert groups({1}) == []  # no bridge over excluded land or via a corner
    assert groups({0}) == []
    assert a.existing((0, 1, 2), {}, {(0, 1): "prior"}) == ["prior"]
    assert a.existing((0, 1, 2), {(0, 1): "near"}, {}) == []


@pytest.mark.parametrize("tribal", [True, False])
def test_public_and_tribal_exclusion(tribal):
    land = sh.STRtree([sh.box(10, 0, 25, 30)])
    empty = sh.STRtree([])
    with patch.object(
        a.recovery, "context", return_value=(empty, None, land) if tribal else (land, None, empty)
    ):
        assert a.recovery.exclusion(sh.box(0, 0, 20, 20), {}, "ID") == ("tribal" if tribal else "public")


def test_source_fields():
    for state, county, key in [
        ("WY", "Lincoln", "wy"),
        ("MT", "Park", "mt"),
        ("ID", "Adams", "gaps"),
        ("ID", "Elmore", "gaps"),
    ]:
        assert a.service(state, county)[1] == a.recovery.FIELDS[key]
    for county, spec in a.read(a.ids.OUT / "sources.json").items():
        if spec["status"] == "available" and county not in a.GAPS:
            assert a.service("ID", county)[1] == spec["outFields"]
    with pytest.raises(ValueError):
        a.checked([dict(geometry=None, properties=dict(parcelnb=None, extra=None))], "parcelnb")
    with pytest.raises(ValueError):
        a.check_fields({"extra": "text"})


def test_exact_discretion():
    row = next(
        r
        for r in a.read(a.OUT / "index.json")["rows"]
        if r["tier"] == "discretion" and r["binding_gate"] == "intermediate"
    )
    for value, expected in [(145, "discretion"), (144.999999, "fail"), (150, "pass")]:
        row["return_15_25_m"] = value
        a.us.apply(row)
        assert row["calibration"]["tier"] == expected
    row["return_15_25_m"] = 149
    row["calibration"]["ski_ac_above_floor"] = None
    a.us.apply(row)
    assert row["calibration"]["tier"] == "unverified"
