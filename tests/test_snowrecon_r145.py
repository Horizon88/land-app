"""Offline regression checks for the compressed survey ledger."""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_r145 as verify

root = Path(__file__).resolve().parents[1]
census = json.loads((root / verify.inp.R145_CENSUS).read_bytes())
survey = json.loads((root / verify.inp.R145).read_bytes())


def test_reconciliation():
    verify.check()
    assert Counter(x["stop"] for x in census["lots"].values() if x["stop"]) == census["excluded"]
    by_town = Counter(x["code"] for x in census["lots"].values())
    for code, t in census["towns"].items():
        if "sha" in t:
            assert by_town[code] + t["outside"] == t["whole"]
    assert "sha" not in census["towns"]["01392"]


def test_graph_and_bounds():
    edges = census["edges"]
    for i, adjacent in enumerate(edges):
        assert i not in adjacent
        assert all(i in edges[j] for j in adjacent)
    ids = sorted(i for i, x in census["lots"].items() if not x["stop"])
    for x in survey["ledger"]:
        band = [survey["envelopes"][i] for i in x["group"]]
        assert max(b[1] for b in band) - min(b[0] for b in band) >= 145
        assert all(census["lots"][ids[i]]["share"][0] >= .5 for i in x["group"])


def test_no_unearned_discretion_or_backup():
    for x in survey["ledger"]:
        for _, margins in x.get("trials", []):
            assert margins["median"] < -5 or margins["road"] < 0
            assert margins["median"] < 0 or margins["road"] < -300
    assert survey["stats"]["widened"]["queue"] == 0
    assert len({x["id"] for x in survey["cards"]}) == 10
