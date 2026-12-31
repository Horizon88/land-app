import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import snowrecon_jeff_lpc as lpc
from snowrecon_rule10_us34 import BLOCK, CLEAR
from snowrecon_us34_follow import decision


def test_idw():
    pts = np.array(
        [[0, 0, 999, 1], [0.5, 0, 10, 2], [1, 0, 15, 2], [1.000001, 0, 10000, 2]]
    )
    z, n = lpc.idw(pts, np.array([[0, 0], [0.5, 0], [3, 3]]))
    assert n.tolist() == [2, 3, 0]
    assert z[0] == 11 and z[1] == 10 and np.isnan(z[2])


def test_ring_gate():
    assert lpc.gate([1] * 14, [0.5, -0.5])
    assert not lpc.gate([1] * 14, [0.500001])
    assert not lpc.gate([1] * 13 + [0], [0])
    assert not lpc.gate([1] * 14, [])
    assert not lpc.gate([1] * 14, [np.nan])


def test_result():
    r = lpc.read(lpc.SRC / "jefferson.json")
    assert r["id"] == lpc.KEY and r["status"] == "pending_final"
    assert len(r["cells"]) == 14
    assert [x["center_utm12_m"] for x in r["cells"]] == lpc.centers().tolist()
    assert r["missing_ground"] == sum(x["ground_returns"] == 0 for x in r["cells"])
    assert r["outside_half_m"] == sum(x["outside_half_m"] for x in r["cells"])
    assert r["max_abs_m"] == max(x["max_abs_m"] for x in r["cells"])
    assert not r["gate_passed"] and (r["missing_ground"] or r["outside_half_m"])
    assert all(x["free_bytes"] >= 5 * 2**30 for x in r["sources"])


def test_static_review():
    assert decision(None, 5, None, None, False) == BLOCK
    assert decision(None, 5.00001, None, None, False) == CLEAR
    root = ROOT / "docs/snowrecon_us/rule10-us34"
    cards = json.loads(
        (root / "cards.js")
        .read_text()
        .removeprefix("export default ")
        .strip()
        .removesuffix(";")
    )
    hits = set()
    for card in cards.values():
        assert card["outcome"] == "unresolved"
        for lot, row in card["lots"].items():
            assert "manual registry check pending" in row["unresolved"][0]
            if "naip" not in row:
                continue
            hits.add(lot)
            r = row["naip"]
            assert set(r) == {
                "image",
                "acquired",
                "thumbnail",
                "bbox",
                "inside",
                "ring_10m",
                "ndvi_difference",
                "rgb_brightness_difference",
                "footprint_visible_on_NAIP",
                "next_check",
            }
            assert r["thumbnail"] == lot + ".png" and (root / r["thumbnail"]).is_file()
            assert (
                r["image"].startswith("https://naipeuwest.blob.core.windows.net/naip/")
                and "?" not in r["image"]
            )
            assert r["acquired"].startswith("2024-09-24")
            assert (
                r["footprint_visible_on_NAIP"] == "uncertain"
                and r["next_check"] == "needs field check"
            )
            for metric in ("ndvi", "rgb_brightness"):
                assert (
                    r[metric + "_difference"]
                    == r["inside"][metric] - r["ring_10m"][metric]
                )
    assert hits == {"7070007", "7080092", "7080117"}
