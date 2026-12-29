import copy
from collections import Counter
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_honshu_ledger as ledger
    import check_snowrecon_privacy as privacy

inputs = ledger.inputs


@pytest.fixture(scope="module")
def data():
    return inputs.cached_payload(inputs.HONSHU_LEDGER)


def row_by_label(data, code, place, labels):
    found = [
        r
        for r in data["rows"]
        if r["code"] == code
        and {(p["所在"], p["地番"]) for p in r["parcels"]} == {(place, i) for i in labels}
    ]
    assert len(found) == 1
    return found[0]


def test_replays(data):
    base = row_by_label(data, "02210", "小国和古婦沢", ["1-6"])
    assert base["lane"] == "strict" and base["relief_m"] == 184
    assert base["robustness"]["median_m"] == 157.19 and base["robustness"]["passed"]
    assert base["snow_cm"] == 210 and (base["snow_v1"], base["snow_v2"]) == ("fail", "pass")
    assert base["key"] not in data["packet"]
    both = row_by_label(data, "02210", "小国和古婦沢", ["1-6", "1-3"])
    assert both["lane"] == "base+ski-through" and both["key"] not in data["packet"]
    iwate = row_by_label(data, "03214", "古屋敷", ["99-7", "99-8"])
    assert (iwate["relief_m"], iwate["return_m"]) == (202, 144)
    assert iwate["growth"]["attempts"] > 0
    assert any(r["site"] == "HON-003" and r["relief_m"] == 147 for r in data["rows"])


def test_identity_and_deduplication(data):
    all_rows = data["rows"] + data["alternatives"]
    keys = {r["key"] for r in all_rows}
    assert len(keys) == len(all_rows)
    used = set()
    for row in data["rows"]:
        assert ledger.fingerprint(row["code"], row["parcels"][::-1]) == row["key"]
        for p in row["parcels"]:
            k = row["lane"], ledger.identity(row["code"], p)
            assert k not in used
            used.add(k)
    assert data["overlap"] == []
    for r in all_rows:
        assert r["registry"] == {"status": "hold"}
        assert r["first_stop"] not in ("verified", "unmeasured", None)
        assert (r["snow_v1"], r["snow_v2"]) == ledger.thresholds(r["snow_cm"])
        if r["first_stop"] == "no_dem":
            assert r["tile_ids"]
        if r.get("growth"):
            assert r["growth"]["attempts"] <= 200
            assert r["growth"]["best"] is None or r["growth"]["best"] in keys
        if r["first_stop"] == "registry":
            assert all(r["gates"].values()) and r["robustness"]["passed"] and not r["provisional"]
    assert data["dem1a_tiles"] <= 3000
    assert Counter((r["stage"], r["lane"]) for r in all_rows if r["stage"] in ("resort", "pool")) == {
        ("resort", "strict"): 40,
        ("resort", "base+ski-through"): 15,
        ("pool", "strict"): 94,
        ("pool", "base+ski-through"): 40,
    }
    assert sum(r["origin"] == "B" for r in all_rows) == 53


def test_cache_publication(data, tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "CACHE", tmp_path)
    # Replay the original G02-12 cache, including its now-held paid rank.
    base = row_by_label(data, "02210", "小国和古婦沢", ["1-6"])
    ledger.save("packet.json", dict(data, packet=[base["key"]]))
    original = inputs.stamped
    monkeypatch.setattr(inputs, "ROOT", tmp_path)
    (tmp_path / "docs").mkdir()
    monkeypatch.setattr(inputs, "stamped", lambda key, obj: original(key, obj, ROOT))
    for _ in range(2):
        ledger.publish()
        for path in (inputs.HONSHU_LEDGER, inputs.HONSHU_PACKET):
            assert (tmp_path / path).read_bytes() == (ROOT / path).read_bytes()


@pytest.mark.parametrize("field", ["所有者", "氏名", "住所", "owner", "name_of", "address", "holder"])
def test_closed_schema(data, field):
    bad = copy.deepcopy(data)
    bad["rows"][0]["registry"][field] = None
    with pytest.raises(ValueError, match="restricted field"):
        privacy.check_honshu_ledger(bad)
    packet = (ROOT / inputs.HONSHU_PACKET).read_text()
    with pytest.raises(ValueError, match="restricted CSV"):
        privacy.check_honshu_ledger(data, packet.replace("checks", field, 1))


def test_packet_matches(data):
    privacy.check_honshu_ledger(data)
    selected = [r for r in data["rows"] if r["key"] in data["packet"]]
    assert ledger.csv_text(selected[::-1]) == (ROOT / inputs.HONSHU_PACKET).read_text()
