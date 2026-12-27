import copy
import csv
import json
import sys
from pathlib import Path
from unittest.mock import patch

import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_handoff_audit as audit
    import snowrecon_inputs as inputs


def sample():
    row = audit.batch.read(inputs.BATCH)["plots"]["HB-004"]
    return row, {audit.key(p): sh.geometry.shape(g)
                 for p, g in zip(row["parcels"], row["parcel_geometries"])}


def test_wrong_shape():
    row, source = sample()
    row["parcel_geometries"].reverse()
    assert "shape mismatch" in audit.match(row, source)[1]


def test_duplicate():
    row, source = sample()
    row["parcels"][1] = row["parcels"][0]
    assert "duplicate" in audit.match(row, source)[1]


def test_fallback_held():
    row, _ = sample()
    row["parcels"][0].pop("地番")
    assert "chiban missing" in audit.match(row, {})[1]


def test_outline_repair():
    _, source = sample()
    lot = sh.union_all(list(source.values()))
    feature = dict(properties=dict(id="HB-004"), geometry=sh.geometry.mapping(next(iter(source.values()))))
    assert audit.repair(feature, lot) > .5
    assert feature["properties"]["id"] == "HB-004"
    assert sh.geometry.shape(feature["geometry"]).equals(lot)
    assert audit.repair(feature, lot) == 0


def test_missing_neighbors(tmp_path, monkeypatch):
    row, source = sample()
    monkeypatch.setattr(audit.batch.honshu, "fude", lambda k: [])
    path = tmp_path / "HB-004.geojson"
    assert audit.neighbors(path, row, sh.union_all(list(source.values())))
    assert json.loads(path.read_bytes())["features"]
    assert not audit.neighbors(path, row, sh.union_all(list(source.values())))


def test_csv_fails_closed():
    row, _ = sample()
    rows = {"HB-004": row}
    result = inputs.load_audit()
    assert len(list(csv.DictReader(inputs.batch_csv(rows, [], result).splitlines()))) == 2
    for status in ("mismatch", "chiban pending", None):
        result["HB-004"]["status"] = status
        assert len(inputs.batch_csv(rows, [], result).splitlines()) == 1
    assert len(inputs.batch_csv(rows, [], {}).splitlines()) == 1
    stale = copy.deepcopy(row)
    stale["parcels"].reverse()
    assert len(inputs.batch_csv({"HB-004": stale}, []).splitlines()) == 1


def test_privacy_rejects_extra_keys():
    import pytest
    with patch.object(sys, "path", [str(inputs.ROOT / "scripts"), *sys.path]):
        import check_snowrecon_privacy as privacy
    row, _ = sample()
    report = inputs.load_audit()["HB-004"]
    with pytest.raises(ValueError, match="audit fields"):
        privacy.check_handoff_audit({"HB-004": dict(report, notes="unexpected")}, {"HB-004": row})
