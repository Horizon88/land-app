from collections import Counter
from pathlib import Path
from unittest.mock import patch
import sys

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_idwy_newsites as d
    from snowrecon_public_contact import public_contact
    from check_snowrecon_privacy import check_us_metrics


def test_sources():
    sources = d.read(d.OUT / "sources.json")
    assert len(sources) == 10
    for county, spec in sources.items():
        assert spec["tried"] and spec["state_count"] == 0
        if spec["status"] == "gap":
            assert county not in d.LAYERS
            continue
        url, fields = d.service("ID", county)
        assert url == spec["url"] and spec["returnCountOnly"] > 0
        assert fields == spec["outFields"] == ",".join(spec["allowlist"])
        with patch.object(d, "disk"), patch.object(d.ids, "query") as query:
            d.query(county, {"outFields": fields})
            assert query.call_args.args[-1]["outFields"] == fields
            with pytest.raises(ValueError):
                d.query(county, {"outFields": "*"})


def test_contact_and_members():
    assert d.contact is public_contact
    ledger = d.read(d.OUT / "seeds.json")
    selected = {s["id"] for s in ledger["rows"] if s["deck"] == "contact"}
    assert len(selected) == 114
    for county, values in ledger["contact_counts"].items():
        rows = [r for r in ledger["rejected"] if r["area"] == county and r["excluded"] != "duplicate"]
        assert len(rows) == values["screened"]
        for t in map(str, d.TOLS):
            assert values[t] == sum(r["shared_m"][t] > 0 for r in rows)
        for r in rows:
            if not r["excluded"]:
                assert r["id"] in selected and r["shared_m"]["10"] > 0 and r["parcel"] not in d.reserved()


@pytest.mark.parametrize("tribal", [True, False])
def test_no_bridge(tribal):
    polys = {str(i): sh.box(20 * i, 0, 20 * i + 20, 20) for i in range(3)}
    land = sh.STRtree([sh.box(21, 0, 24, 5)])
    empty = sh.STRtree([])
    context = (empty, empty, land) if tribal else (land, empty, empty)
    inventory = lambda r: (polys, {k: {} for k in polys})
    with patch.object(d.rec, "context", return_value=context), patch.object(
        d.rec, "counties", return_value={"Valley": (None, sh.box(-180, -90, 180, 90))}
    ):
        net = d.ids.configured(d.network, inventory=inventory)(
            dict(area="Valley, ID", starts=[dict(parcels=["0"], id="a")])
        )
        assert net["parts"] == ["0"]


def test_gates_and_previous_decks():
    d.validate(check_us_metrics)
    audit = d.read(d.OUT / "assemblies.json")
    assert not d.reserved().intersection(audit["parcels"])
    assert Counter(r["growth"] for r in audit["rows"]) == {"single": 8, "high": 431, "return": 13}
    for r in audit["rows"]:
        assert all(x["m"] >= 20 for x in r["links"])
        assert len(r["parcels"]) <= (8 if r["growth"] == "return" else 5)
        assert not r["passed"] and r["tier"] == "fail"
    assert d.read(d.OUT / "seeds.json")["decisions"] == d.snapshots()


def test_discretion():
    row = next(r for r in d.read(d.prev.OUT / "index.json")["rows"] if r["passed"])
    for value, tier in [(145, "discretion"), (144.999999, "fail"), (150, "pass")]:
        row["return_15_25_m"] = value
        d.us.apply(row)
        assert row["calibration"]["tier"] == tier
        assert row["passed"] == (tier == "pass")
    row["return_15_25_m"] = 149
    row["calibration"]["ski_ac_above_floor"] = None
    d.us.apply(row)
    assert row["calibration"]["tier"] == "unverified" and not row["passed"]
