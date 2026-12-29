from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pytest
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_iwate_p2 as p2
    import check_snowrecon_privacy as privacy

inputs = p2.inputs


def test_provider_thresholds():
    assert p2.eligible(99, 100, 0.98, 20, 19)
    assert not p2.eligible(98, 100, 1, 20, 20)
    assert not p2.eligible(100, 100, 0.979, 20, 20)
    assert not p2.eligible(100, 100, 1, 20, 18)
    assert not p2.eligible(100, 100, 1, 19, 19)


def test_spatial_boundary():
    g = sh.box(0, 0, 100, 100)

    def assess(gap, cover=95, complete=True, outside=True):
        tree = sh.STRtree([sh.box(0, 0, cover, 100), sh.box(100 + gap, 0, 200, 100)])
        return p2.assess(g, tree, np.array([False, True]), np.zeros(2, bool), complete, outside)

    assert assess(30) == ("block", 0.95)
    assert assess(30.01) == ("clear", 0.95)
    assert assess(31, 94) == ("hold", 0.94)
    assert assess(31, complete=False)[0] == "hold"
    assert assess(31, outside=False)[0] == "hold"


def test_flags_discard_unrelated_fields():
    r = {
        "森林所有形態": "01",
        "土地所有形態": "01",
        "分収林": "",
        "保安林＿１": "",
        "保安林＿２": "",
        "氏名": "REDACTED",
        "分収契約者": "REDACTED",
    }
    assert p2.flags(r) == (False, False, False)
    for code in ("04", "05", "06", "13", "14", "15"):
        assert p2.flags(dict(r, 土地所有形態=code))[0]
    for code in ("1", "2"):
        assert p2.flags(dict(r, 分収林=code))[0]
    with pytest.raises(ValueError):
        p2.flags(dict(r, 分収林="REDACTED"))


def test_aggregates_and_privacy():
    data = inputs.cached_payload(inputs.IWATE_P2)
    assert data["acceptance"] == "pending acceptance"
    assert set(data["towns"]) == set(p2.TOWNS)
    for t in data["towns"].values():
        ok = p2.eligible(t["joined"], t["polygons"], t["coverage"], t["sample"], t["agree"])
        assert t["status"] == ("pending acceptance" if ok else "hold")
        assert t["join_rate"] == round(t["joined"] / t["polygons"], 7)
        assert t["sample"] == 20 and t["public_or_contract_m2"] > 0
    for field in ("氏名", "分収契約者", "holder"):
        bad = inputs.cached_payload(inputs.IWATE_P2)
        bad["towns"]["03366"][field] = "REDACTED"
        with pytest.raises(ValueError):
            privacy.check_honshu_ledger(p2=bad)


def test_reject_changed_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(p2.b, "CACHE", tmp_path)
    (tmp_path / "sample.zip").write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="source mismatch"):
        p2.checked("sample.zip", {"sample.zip": {"sha256": "0" * 64}})
