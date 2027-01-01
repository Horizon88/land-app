"""Keep survey negatives separate from missing evidence."""

from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_r151 as audit


@pytest.fixture(scope="module")
def data():
    return audit.check()


def test_census_order_and_members(data):
    c, d = data

    def key(i):
        x = c["rows"][i]
        return (
            x["tier"],
            int(x["m"] // 10000),
            -x["drop"],
            not 15 <= (x["grade"] or 0) <= 25,
            not x["view"]["clear"],
            -x["area"],
        )

    assert sorted(c["queue"], key=key) == c["queue"]
    assert sum(t["lots"].get("belowHalf", 0) for t in c["towns"].values()) == sum(
        "snow" in x for e in c["edgesAndSnowMargins"].values() for x in e.values()
    )
    assert all(
        0 <= v["depthM"] <= 5
        for k in c["review"]
        for v in c["lots"][k]["overlaps"].values()
        if v.get("review")
    )


def test_no_pending_promotions(data):
    c, d = data
    i = next(i for i, x in d["results"].items() if x["status"] == "pending")
    changed = dict(d["results"][i], status="fail")
    with pytest.raises(AssertionError):
        audit.verify(c, dict(d, results={**d["results"], i: changed}))


def test_single_gate_only(data):
    c, d = data
    first, *rest = d["backup"]["rows"]
    assert first["gate"] == "live snow"
    with pytest.raises(AssertionError):
        audit.verify(
            c, dict(d, backup=dict(d["backup"], rows=[dict(first, road=1001), *rest]))
        )


def test_unchanged_road_review(data):
    _, d = data
    row = next(x for x in d["backup"]["rows"] if x["ref"] == "3555227")
    assert row["decision"] == "road review" and row["road"] == 2155.870057157733
    assert row["median"] == 157.12919550697364 and row["p25"] == 157.03203377856948
    assert sum(len(x.get("also", [])) for x in d["backup"]["rows"]) == 2
