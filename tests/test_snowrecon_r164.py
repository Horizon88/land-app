import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r164 import AUDIT, inp, read, verify, verify_row


def test_evidence_reconciles_without_promotions():
    verify(read(inp.R164), read(AUDIT))


def test_observed_range_cannot_close_unknown_terrain():
    rows = read(AUDIT)["subsets"]
    x = next(v for v in rows.values() if v["reason"] == "native void")
    assert x["unobserved"] and x["bound"] is None
    with pytest.raises(AssertionError):
        verify_row(dict(x, bound=x["observedRange"]))


def test_span_never_gets_vertical_discretion():
    x = next(v for v in read(AUDIT)["subsets"].values() if v["reason"] == "inset span")
    assert x["spanGap"] > 0
    with pytest.raises(AssertionError):
        verify_row(dict(x, label="discretion"))
