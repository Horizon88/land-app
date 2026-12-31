"""Road status cannot change a verdict. Void pixels cannot supply terrain."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_r148 as report


def test_evidence():
    d = report.check()
    assert d["ways"]["226243551"]["nearest"] == 13.275576229457231
    assert sum(len(x["pairs"]) for x in d["rows"]) == 6739
    assert (
        sum(x.get("pending") == "profile void" for x in d["terrain"]["jobs"].values())
        == 104
    )


def test_inclusive_bounds():
    assert report.bound([[0, 80, 0, 0, 0, 0, 320, 20]]) == 4
    assert report.bound([[0, 79.999, 0, 0, 0, 0, 320, 20]]) == 3
    assert report.bound([[0, 80, 0, 0, 0, 0, 319.999, 20]]) == 2
    assert report.bound([[None, None, 1, 1, 0, 0, 320, 20]]) == 3


def test_benchmark_members():
    import json
    import snowrecon_sweetgrass as sg

    data = json.loads(sg.OUT.read_bytes())
    assert {
        data["lots"][k]["parcel"] for k in data["rows"]["base-north-west"]["lots"]
    } == {"40111708101010000", "40111705101010000", "40111707101010000"}
