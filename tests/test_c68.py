import inspect
import os
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=os.devnull),
    patch.object(
        sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
    ),
):
    import snowrecon_c68 as c
    import snowrecon_field102 as field
    from check_snowrecon_story import safe


def load(key):
    return c.read(c.D / (key + ".json"))


def test_reconciliation():
    old = {
        k: v
        for k, v in c.data("rescreen106/diff").items()
        if v["new"] == "pending_lidar"
    }
    rows = load("layouts")
    assert len(rows) == len(old) == 68
    assert {x["key"] for x in rows.values()} == set(old)
    assert [x["coarse_m"] for x in rows.values()] == sorted(
        (v["coarse_m"] for v in old.values()), reverse=True
    )
    assert +Counter(load("summary")["groups"]) == Counter(
        v["reason"] for v in old.values()
    )
    grids = load("grids")
    for g in grids.values():
        assert g["query"]["date"] == "2027-01-01" and g["query"]["total"] == len(
            g["products"]
        )
        assert all(
            u.startswith("https://prd-tnm.s3.amazonaws.com/") for u in g["products"]
        )
        assert g["info"]["missing"] == 0 and sum(v["valid"] for v in g["identity"]) > 0
        assert all(
            v["resolution_m"] == 1 and v["different"] == 0 for v in g["identity"]
        )
    for x in rows.values():
        before = old[x["key"]]
        t = x["measurement"]
        assert x["grid"] in grids and t["required"] > 0 and t["missing"] == 0
        assert (
            x["fit"] == before["fit"]
            and t["fit"]["floor_m"] == before["fit"]["floor_m"]
        )
        assert x["land"] == "unresolved" and x["status"] == "fail"
        assert (
            t["shortfall_m"] == 150 - t["return_m"] > 5
            and "intermediate" in x["failed"]
        )
        assert x["overlap_m"] <= 5 and x["records"] == before["records"]
        assert x["travel"] == before["travel"] and len(x["travel"]) == 7
        assert not x["checks"]["inside_or_5m"] and not x["checks"]["near_run_or_lift"]
        assert (
            set(x["checks"]["edges"]) == set(x["ids"])
            and before["ownership"] == "same record"
        )
        assert (
            c.scan.gate.decision(
                {},
                x["fit"],
                native_verified=False,
                lots=[],
                cat_clear=True,
                descent_clear=True,
                land="clear",
            )
            == "pending_lidar"
        )


def test_diagnostics():
    rows = load("register")
    assert set(c.data("id79/review")["discretion_candidates"]) <= set(rows)
    assert len(rows) == len({frozenset(i.split("+")) for i in rows}) == 549
    assert sum("also" in v for v in rows.values()) == 23
    assert {i for i, v in rows.items() if v["n"] == 5} == set(
        c.data("rescreen106/blocks")
    )
    for x in rows.values():
        assert len(x["travel"]) == 7
        s = x["sixth"]
        assert not x["candidate"] and s == x["stations"][5]
        assert x["stations"] == sorted(x["stations"], key=lambda v: v["km"])
        assert x["n"] == sum(v["km"] <= 60 for v in x["stations"])
        if x["n"] == 5:
            assert x["floor_m"] is None and x["r2"] == 0.6122076903424987
            assert s["km"] > 60 and s["reason"] == "> 60 km"
        else:
            assert s["km"] <= 60 and s["reason"] == "included"
            assert 0 < x["shortfall_m"] == 150 - x["return_m"] <= 5


def test_overlap():
    box = c.sh.box
    lot = box(0, 0, 20, 20)
    for size in [0.1, 4.9, 5.1]:
        cut = box(0, 0, size, size)
        result, _ = field.permitted_footprint(lot, {"pad": cut})
        assert result.equals(lot if size <= 5 else lot.difference(cut))
    # Exercise independent *measured* width. Strip length isn't inscribed diameter.
    cut = box(0, 0, 4.9, 12)
    with patch.object(field.a.m, "width", return_value=12):
        result, metrics = field.permitted_footprint(lot, {"pad": cut})
    assert abs(metrics["pad"]["depth_m"] - 4.9) < 1e-5 and result.equals(
        lot.difference(cut)
    )


def test_budget_controls_privacy():
    d = load("summary")
    assert d["controls"] == c.read(c.r.g.ROOT / "data/s2p90/control.json")
    assert d["s2"] == sha256(Path(c.scan.gate.__file__).read_bytes()).hexdigest()
    assert (
        d["private"] == sha256(Path(c.scan.private.__file__).read_bytes()).hexdigest()
    )
    assert (
        d["footprint"]
        == sha256(inspect.getsource(field.permitted_footprint).encode()).hexdigest()
        == c.data("se103/summary")["footprint"]
    )
    assert sum(x["bytes"] for x in d["meters"].values()) < 2**30
    assert min(min(x["disk"]) for x in d["meters"].values()) >= 6 * 2**30
    for p in c.D.glob("*.json"):
        safe(c.read(p))


def test_washington_is_parcels_only(tmp_path, monkeypatch):
    with patch.object(
        sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
    ):
        import snowrecon_wa106 as wa

    monkeypatch.setattr(c, "W", tmp_path)
    monkeypatch.setattr(wa, "W", tmp_path)
    monkeypatch.setattr(wa, "D", tmp_path)
    calls = []

    def count(url, **params):
        assert url == wa.u.f.URL + "/query" and params["returnCountOnly"] == "true"
        calls.append(url)
        return {"count": 0}

    def mask(label, url, *args):
        assert url == wa.u.c.park.SMA
        calls.append(url)

    def forbidden(*args, **kwargs):
        raise AssertionError("No WA elevation or DNR retry")

    monkeypatch.setattr(wa.e, "get", count)
    monkeypatch.setattr(wa.k, "get_shapes", mask)
    monkeypatch.setattr(wa, "download", forbidden)
    monkeypatch.setattr(
        wa,
        "strips",
        lambda: c.save(tmp_path / "strips.json", c.data("rescreen106/strips")),
    )
    c.washington()
    assert len(calls) == 4
