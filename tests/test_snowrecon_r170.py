from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r170 import verify, read, inp


def test_two_public_routes():
    verify(read(inp.R170))


@pytest.mark.parametrize(
    "field", ["location", "length", "url", "hold", "overlap", "scope", "floor", "count"]
)
def test_reject_missing_evidence_or_inferred_result(field):
    d = read(inp.R170)
    r = d["rows"][0]
    if field == "location":
        r["archive"]["location"] = None
    if field == "length":
        r["archive"]["contentLength"] = None
    if field == "url":
        r["catalogue"]["url"] = r["archive"]["url"]
    if field == "hold":
        d["forest"]["towns"][0]["released"] = 1
    if field == "overlap":
        d["forest"]["towns"][0]["areaOverlap"] = 0
    if field == "scope":
        d["scope"]["intersection"] = 1
    if field == "floor":
        r["archive"]["free"] = 5 * 2**30
    if field == "count":
        r["lot_count"] = 0
    with pytest.raises(AssertionError):
        verify(d)
