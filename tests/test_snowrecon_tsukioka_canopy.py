"""Canopy is a dated advisory overlay, with no route or tier selection."""

import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_nishiwaga as actions
import snowrecon_tsukioka_canopy as canopy


def test_all_routes():
    data = canopy.inputs.cached_payload(canopy.OUT)
    canopy.check(data)
    source = data["source"]
    assert source["acquisition_start"] == source["acquisition_end"] == "2018-11-04"
    assert source["license"] == "https://creativecommons.org/licenses/by/4.0/"
    assert len(canopy.read(canopy.PINS)["sha256"]) == 3
    assert len(data["options"]) == 4
    for row, (n, total) in zip(
        data["options"], [(129, 1472), (102, 1004), (102, 1002), (102, 1402)]
    ):
        assert row["return"]["under_2m_share"] == 50 / 1068
        assert row["climb"]["under_2m_share"] == n / total
        assert row["return"]["longest_under_2m_m"] == pytest.approx(18.67165915059219)
        assert row["climb"]["longest_under_2m_m"] == pytest.approx(72.46566201687352)
        assert row["ski_through_canopy"] == "closed"
    data["options"][0]["return"]["owner"] = "injected"
    with pytest.raises(ValueError):
        canopy.check(data)


@pytest.fixture(scope="module")
def selection():
    return actions.selection()


@pytest.mark.parametrize(
    "share,expected",
    [(0.399999, "closed"), (0.4, "gladed_possible"), (0.799999, "gladed_possible"), (0.8, "open")],
)
def test_canopy_only_changes_visit_note(monkeypatch, selection, share, expected):
    monkeypatch.setattr(actions, "selection", lambda: deepcopy(selection))
    assert canopy.classify(share) == expected
    original = canopy.inputs.cached_payload(actions.OUT)
    evidence = canopy.read(canopy.OUT)
    evidence["options"][0]["ski_through_canopy"] = expected
    read = actions.sweep.read
    monkeypatch.setattr(
        actions.sweep, "read", lambda path: evidence if path == canopy.OUT else read(path)
    )

    def packet(site):
        tasks = actions.tasks(site)
        note = ("canopy model closed on all four routes; visit should confirm"
                if expected == "closed" else "canopy model: " + expected)
        assert tasks[-1][-1].endswith(note)
        rows = [list(actions.FIELDS)] + [[*task, "not_sent", "2026-12-31"] for task in tasks]
        return actions.status(site, rows)

    monkeypatch.setattr(actions, "packet", packet)
    rebuilt = actions.build(original["screen"])
    assert rebuilt == original
    assert rebuilt["registry"] == "hold"
    assert rebuilt["options"][0]["tier"] == "pass"


def test_repeated_pixel_and_strict_height_cutoff():
    import numpy as np
    from rasterio.io import MemoryFile
    from rasterio.transform import from_origin
    from shapely.geometry import LineString

    with (
        MemoryFile() as mem,
        mem.open(
            driver="GTiff",
            width=3,
            height=1,
            count=1,
            dtype="uint8",
            transform=from_origin(0, 1, 1, 1),
            crs="EPSG:32654",
        ) as grid,
    ):
        grid.write(np.array([[1, 2, 0]], dtype="uint8"), 1)
        line = LineString([(0.5, 0.5), (1.1, 0.5), (2.75, 0.5), (1.5, 0.5)])
        m = canopy.measure(grid, 32654, line)
    assert m["under_2m_share"] == 2 / 3
    assert m["longest_under_2m_m"] == pytest.approx(1.5)
    assert m["height_percentiles_m"][2] == 1
