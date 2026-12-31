"""Offline evidence checks for the selected four-lot Sugawa advisory."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_sugawa_canopy as canopy


def test_clipped_traces_and_whole_lots():
    data = canopy.inputs.cached_payload(canopy.OUT)
    canopy.check(data)
    assert data["source"]["license"] == "https://creativecommons.org/licenses/by/4.0/"
    assert data["ski_through_canopy"] == "closed"
    assert data["lots"]["1098-11"]["under_2m_share"] == 15128 / 202795
    assert data["lots"]["1098-12"]["under_2m_share"] == 72400 / 444041
    assert data["lots"]["1098-12"]["imagery_dates"] == ["2017-07-21", "2017-10-27"]
    for key, share, run, label in [
        ("return", 146 / 146, 134.5758040388464, "open"),
        ("cat", 109 / 1318, 41.70756112856662, "closed"),
        ("descent", 106 / 1010, 60.54934516840416, "closed"),
    ]:
        line = data["lines"][key]
        assert line["lot_lengths_m"] == {"1098-11": 0, "1098-12": line["length_m"]}
        assert line["imagery_dates"] == ["2017-07-21"]
        assert line["under_2m_share"] == share
        assert line["longest_under_2m_m"] == pytest.approx(run)
        assert line["ski_through_canopy"] == label


@pytest.mark.parametrize("share,label", [(0, "closed"), (0.4, "gladed_possible"), (0.8, "open")])
def test_advisory_cannot_supply_a_tier(share, label):
    lines = {name: {"under_2m_share": share} for name in canopy.LINES}
    overlay = canopy.advisory(lines, {})
    assert overlay["ski_through_canopy"] == label
    assert {"tier", "selected", "verified", "registry_hold"}.isdisjoint(overlay)
    data = canopy.read(canopy.OUT)
    data.pop("_inputs")
    data["tier"] = "pass"
    with pytest.raises(ValueError):
        canopy.check(data)


@pytest.mark.parametrize("section,key", [("lines", "descent"), ("lots", "1098-11")])
def test_reject_nested_private_fields(section, key):
    data = canopy.read(canopy.OUT)
    data.pop("_inputs")
    data[section][key]["owner"] = "injected"
    with pytest.raises(ValueError):
        canopy.check(data)


def test_descent_rejects_uphill_and_excluded_cells():
    import numpy as np
    from affine import Affine
    from shapely.geometry import box

    mask = np.ones((1, 4), dtype=bool)
    area = box(0, 0, 12, 3)
    dst = Affine.scale(3)
    z = np.array([[4.0, 3.0, 2.0, 1.0]])
    assert canopy.descent(z, dst, mask, mask, area).length == 9
    with pytest.raises(ValueError):
        canopy.descent(z, dst, mask, z != 3, area)
    with pytest.raises(ValueError):
        canopy.descent(z[:, [0, 2, 1, 3]], dst, mask, mask, area)
