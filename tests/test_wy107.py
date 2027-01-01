import sys

sys.path.insert(0, "scripts")
import snowrecon_wy107 as a
from check_snowrecon_story import safe


def test_register():
    data = a.read(a.D / "register.json")
    rows = data["rows"]
    assert len(rows) == len({x["key"] for x in rows}) == 259
    assert [r["coarse"]["drop_m"] for r in rows] == sorted(
        [r["coarse"]["drop_m"] for r in rows], reverse=True
    )
    assert {r["key"] for r in rows} == {
        k[4:]
        for k, v in a.read(a.prior.D / "WY-diff.json").items()
        if k.startswith("661:") and v["change"] == "newly eligible"
    }
    assert data["prior_near_miss"]["key"] == a.BEST
    assert data["label"] == a.LABEL
    for r in rows + [data["prior_near_miss"]]:
        ids = data["groups"][r["group"]]["ids"]
        assert r["n"] == len(ids) == 5 and r["floor_m"] is None
        assert r["sixth"] == r["audit"][5] and r["sixth"]["km"] > 60
        assert r["native"] == (r["key"] in a.NATIVE)
        assert set(ids) == {s["id"] for s in r["audit"] if s["km"] <= 60}
        for s in r["audit"]:
            st = data["stations"][s["id"]]
            assert st["ghcn"].startswith("USS") and len(st["seasons"]) == 10
            assert s["km"] <= 70 and (s["reason"] == "included") == (s["km"] <= 60)
        assert r["status"] == "floor_near_miss" and not r["candidate"]
        assert set(r["diagnostics"]) == {"R1", "R2"}
        for measure in ("depth_m", "width_m"):
            assert all(max(v.values()) <= 5 for v in r[measure].values())


def test_no_diagnostic_promotion():
    d = a.read(a.DOC / "summary.json")
    assert len(d["cards"]) == 4 and len(d["snow"]) == 7
    assert d["cards"][0]["id"] == a.BEST
    for c in d["cards"]:
        k = c["id"]
        md = (a.DOC / (k + ".md")).read_text()
        assert md.startswith("# floor near miss") and "diagnostic only, not a candidate" in md
        assert not any(
            p in md.lower().replace("not a candidate", "").replace("not a pass", "")
            for p in ("candidate", " lead", " pass")
        )
        assert len(c["getting_there_km"]) == 7
        assert c["diagnostic"]["return_m"] == a.NATIVE[k]["measurement"]["return_m"]
        assert c["fit"]["floor_m"] is c["vertical_m"] is c["days"] is None
        assert c["clear"]["cat"] and c["clear"]["return"]
        for name in ["R1", "R2", "SNODAS"]:
            m = dict(a.NATIVE[k]["measurement"], **{name: dict(n=10, r2=1, floor_m=0)})
            assert (
                a.prior.classification(m) == c["status"] == "floor_near_miss" and not c["candidate"]
            )
    assert a.read(a.D / "control.json") == a.read(a.Path("data/s2p90/control.json"))


def test_privacy_and_budget():
    for p in [*a.D.glob("*.json"), a.DOC / "summary.json", *a.DOC.glob("*.md")]:
        if p.suffix == ".json":
            safe(a.read(p))
        assert not any(
            k in p.read_text().lower()
            for k in [
                "mailcity",
                "mailaddres",
                "ownername",
                "grantee",
                "@",
                '"geometry"',
                "wkb_hex",
                "registry_number",
            ]
        )
    d = a.read(a.D / "disk.json")
    assert d["minimum_before"] >= 6 * 2**30 and 0 < d["bytes"] <= 2**30 and not d["grids_remaining"]


def test_sixth_requires_unique_join_and_radius(monkeypatch):
    data = a.read(a.D / "register.json")
    row = data["prior_near_miss"]
    ids = data["groups"][row["group"]]["ids"]
    lat, lon = row["centroid"]
    station = data["stations"]
    sixth = row["sixth"]["id"]
    # Supply the actual five series and simulate a sixth outside the radius.
    # A station without a GHCN join is absent from inventory altogether.
    inventory = {k: (station[k]["ghcn"], station[k]["elev_m"], (lat, lon)) for k in ids}
    monkeypatch.setattr(a.us, "inventory", lambda: inventory)
    monkeypatch.setattr(a.us, "annual", lambda k: station[k])
    for joined in (False, True):
        if joined:
            inventory[sixth] = (station[sixth]["ghcn"], station[sixth]["elev_m"], (lat + 0.6, lon))
        f = a.us.floor(lat, lon)
        assert f["n"] == 5 and f["r2"] == row["r2"] and f["floor_m"] is None
