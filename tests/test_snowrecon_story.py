import json
from pathlib import Path
import sys
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_story as story
import check_snowrecon_story as audit
from snowrecon_story_terrain import stats
from snowrecon_story_wind import modes
from snowrecon_inputs import STORY


def test_offline():
    audit.check()
    data = story.read(STORY)
    assert set(story.read("docs/snowrecon_honshu_order.json")["cards"]) <= set(data["plots"])
    n = data["plots"]["HON-010"]
    assert n["operating"]["inside"] == "marker" and n["lift_status"] == "disused"
    assert n["forest"] == dict(hoan_pct=55, kokuyu_pct=42)
    assert n["nomugi"]["opened"] == "1981-12" and 270 <= n["aspect"]["degrees"] <= 303.75
    assert n["metric"]["score"] is None and n["metric"]["drop"] == 202
    assert "snow hold" in data["plots"]["HB-001"]["metric"]["blocker"]
    assert data["plots"][story.SWEET]["aspect"] != data["variants"][story.SWEET]["central-mt"]["aspect"]


def test_missing_or_flat_cells():
    z = np.indices((7, 7))[1].astype(float) / 2
    mask = np.zeros_like(z, dtype=bool)
    mask[2:5, 2:5] = True
    assert stats(z, mask, 1, 1)["degrees"] == 270
    assert stats(z * 0, mask, 1, 1) is None
    z[3, 1] = np.nan
    assert stats(z, mask, 1, 1) is None
    assert modes("") is None


@pytest.mark.parametrize(
    "key",
    ["owner", "owner_name", "seller", "contact", "operator", "phone", "address", "email", "owner_type"],
)
def test_no_personal_fields(key):
    with pytest.raises(ValueError):
        audit.safe({key: "forbidden"})


def test_schema():
    src = story.read("scripts/snowrecon_story_sources.json")["sources"]
    urls = [s["url"] for s in src.values()][:2]
    unknown = {"unknown": True, "searched": urls}
    facts = dict.fromkeys(story.FIELDS, unknown)
    story.validate(facts, src)
    for bad in [
        dict(unknown, searched=urls[:1]),
        dict(unknown, searched=urls[:1] * 2),
        {"value": "municipal", "sources": []},
    ]:
        with pytest.raises(ValueError):
            story.validate(dict(facts, owner_type=bad), src)


def test_western_story_and_travel():
    stories = story.read(STORY)["plots"]
    access = story.read("docs/snowrecon_access.json")
    for path in story.inputs.STORY_US:
        source = path[len("docs/snowrecon_us/") : -5]
        for row in story.read(path)["rows"]:
            pid = row["snowrecon_id"]
            assert source in stories[pid]["sources"]
            assert stories[pid]["aspect"]["source"] == "3DEP"
            assert pid in access["plots"]

    # Plot Swipe registers independent destination indexes for these shards.
    def trips(table, pid):
        row = table["plots"][pid]
        return [(table["points"][i], d) for i, d in zip(row[::2], row[1::2])]

    for name in ("access", "ornvut-access", "mt/access"):
        shard = story.read(f"docs/snowrecon_us/fs-edge/{name}.json")
        for pid in shard["plots"]:
            assert trips(shard, pid) == trips(access, pid)
