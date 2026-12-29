import json
from pathlib import Path

import numpy as np
import shapely as sh
from scripts import snowrecon_bitterroot as br


def test_pair_needs_shared_edge():
    lots = dict(a=sh.box(0, 0, 50, 50), b=sh.box(50, 0, 100, 50), c=sh.box(50, 50, 100, 100))
    pairs = [ids for ids, _ in br.candidates(lots) if len(ids) == 2]
    assert pairs == [("a", "b"), ("b", "c")]


def test_downhill_return_break():
    z = np.tile(np.arange(40) * 3.0, (12, 1))
    mask = np.zeros_like(z, dtype=bool)
    mask[2:-2, 2:-2] = True
    slope = np.full_like(z, 17.0)
    complete = br.routes(z, mask, mask, slope)
    assert complete["return_m"] == 105 and complete["cat"] and complete["tbar"]
    mid = mask.copy()
    mid[:, 20] = False
    assert br.routes(z, mask, mid, slope)["return_m"] == 51


def test_bitterroot_release():
    folder = Path(__file__).resolve().parents[1] / "docs" / "bitterroot"
    data = json.loads((folder / "index.json").read_bytes())
    assert sorted(data["rows"], key=br.rank) == data["rows"]
    for row in data["rows"]:
        path = folder / ("BR-" + "-".join(row["ids"]) + ".json")
        geom = json.loads(path.read_bytes())
        g = br.projected({"geometry": geom["plot"]})
        assert abs(g.area - row["m2"]) < 0.001 * row["m2"]
        assert np.allclose(
            br.inverse(*g.centroid.coords[0]), [row["lon"], row["lat"]], atol=2e-6, rtol=0
        )
        assert br.us.publishable(row) and row["return_m"] <= row["drop"]
        c = row["calibration"]
        assert row["gates"]["floor"] is (
            None
            if c["floor_m"] is None
            else c["vert_above_floor_m"] >= br.us.CFG["minimum_vertical_m"]
            and c["ski_ac_above_floor"] > 0
        )
        assert row["gates"]["transport"] == (row["cat"] or row["tbar"])
        assert row["storm"] == data["sites"][row["site"]]["storm"]


def test_publish_removes_only_retired_plots(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "__file__", str(tmp_path / "scripts" / "snowrecon_bitterroot.py"))
    monkeypatch.setattr(br, "small", lambda: [])
    folder = tmp_path / "docs" / "bitterroot"
    folder.mkdir(parents=True)
    (folder / "BR-retired.json").touch()
    (folder / "methods.html").write_text("keep")
    br.publish([], {}, 0, {}, [], {})
    assert not (folder / "BR-retired.json").exists()
    assert (folder / "methods.html").read_text() == "keep"
    assert json.loads((folder / "index.json").read_bytes())["rows"] == []
