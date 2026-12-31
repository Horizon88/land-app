import sys
from pathlib import Path
import pytest
import numpy as np
from rasterio.transform import from_origin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_continuous_return as c
import check_snowrecon_crb as verify


@pytest.mark.parametrize(
    "tier,m,q,result",
    [
        ("context_only", 420, 400, "pending"),
        ("lidar_route_lower_bound", 149.999, None, "pending"),
        ("lidar_route_lower_bound", 150, None, "pass"),
        ("lidar_search", 150, 135, "pass"),
        ("lidar_search", 145, 135, "discretion"),
        ("lidar_search", 144.999999, 135, "fail"),
        ("lidar_search", 150, 130, "discretion"),
        ("lidar_search", 149, 134, "fail"),
    ],
)
def test_gate(tier, m, q, result):
    assert c.verdict(tier, m, q) == result


def test_connector():
    g = c.sh.box(0, 0, 600, 20)
    base = (596, 10)
    gr = c.prepare(g, base)
    x = np.arange(320) * 2
    z = np.tile(np.maximum(0, 500 - x) * 0.36 + (600 - x) * 0.01, (12, 1))
    tf = from_origin(-1, 21, 2, 2)
    good = c.search(gr, base, z, tf)
    assert good["m"] > 150 and good["runout"][-1][:2] == list(base)
    z[:, 270:] += 30
    assert c.search(gr, base, z, tf)["m"] == 0


def test_disk(monkeypatch):
    monkeypatch.setattr(
        c.r.shutil, "disk_usage", lambda _: type("Space", (), {"free": 5 * 2**30 - 1})
    )
    with pytest.raises(RuntimeError, match="disk"):
        c.r.space()


def test_labels():
    assert "4.5 m under" in c.explain(145.5, 140)
    assert "100 m over" in c.explain(200, 140, 1100)
    cards = c.r.read("crb")["cards"]
    assert (
        sum(
            bool(
                c.explain(
                    v.get("median"), v.get("p25"), v["road"]["m"], v.get("screen")
                )
            )
            for v in cards.values()
        )
        >= 2
    )
    for v in cards.values():
        if v.get("reason") == "whole-lot return unmeasured":
            assert "wide" in c.explain(None, None, screen=v["screen"])


def test_publish():
    verify.check()


@pytest.mark.parametrize("country,n", [("Japan", 16), ("USA", 8)])
def test_same_search(country, n):
    # Artificial inclined plane in a metre CRS. No survey row is created.
    crs = 32654
    local = c.sh.box(500000, 4700000, 500600, 4700030)
    g = c.core.from_metres(local, crs)
    base = c.core.transformer(crs, 4326)(500594, 4700014)
    z = np.tile(300 - np.arange(660) * 0.35, (90, 1))
    src = (z, from_origin(499980, 4700050, 1, 1), 1)
    result = c.measure(g, base, src, country, crs)
    assert len(result["estimates"]) == n and result["p25"] > 150
    if country == "USA":
        coarse = (z, from_origin(499980, 4700050, 3, 3), 1)
        assert c.measure(g, base, coarse, country, crs)["reason"].startswith(
            "pending_lidar"
        )
