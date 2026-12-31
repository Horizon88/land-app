from pathlib import Path
import os, sys, re, subprocess

here = Path(__file__).resolve().parent
for folder in [
    here.parent.parent / "scripts",
    here,
    here.parent / "snowrecon_us_ak64",
    here.parent / "snowrecon_us_sweetgrass_rule10",
    here.parent / "snowrecon_us_mt_cadastral",
]:
    sys.path.insert(0, str(folder))
os.environ.setdefault("SG_WORK", str(here.parent.parent / ".west/close66"))
from floors66 import D, SITES, read, compute_all
from ledger66 import screen, permitted, u, sh
from publish66 import render, CARD, select
from grid66 import approved
import pytest


def test_scope():
    assert list(SITES) == [
        337,
        338,
        341,
        342,
        343,
        346,
        349,
        350,
        355,
        356,
        357,
        364,
        365,
        370,
        371,
        372,
        373,
        377,
        378,
        379,
        380,
        381,
        385,
        386,
        388,
        389,
        391,
        392,
        396,
        398,
    ]
    assert read(D / "replay.json")["sha"].startswith("b9b95575")
    assert render() == read(CARD)
    assert len(render()) == 40


def test_offline_floors(monkeypatch):
    import requests

    monkeypatch.setattr(
        requests.sessions.Session, "request", lambda *a, **k: pytest.fail("network")
    )
    fits = compute_all()
    assert fits == read(D / "fits.json")
    assert [f["rank"] for f in fits.values() if f["floor_m"] is not None] == [
        370,
        396,
        356,
        389,
    ]
    assert fits[SITES[350]["id"]]["r2"] == 0.33872380773015465
    with pytest.raises(AssertionError):
        approved(350)


def test_controls():
    ref = read(D / "reference.json")
    assert ref["polygons"] == 39 and ref["parcels"] == 2416
    for r in [338, 357, 370, 396, 389, 349, 356, 365]:
        data = read(D / f"{r}.json")
        for k in data["roots"]:
            v = data["lots"][k]
            assert v["rule10"] == "unresolved"
            assert read(D / "maps.json")["results"][str(r)][k]["nearest_m"] > 5
            if r in (338, 357, 370, 396, 389):
                assert ref["lots"][k] == dict(inside=False, comparison="no_match")
                assert v["yellowstone"] == "no_match" and v["irs"].startswith(
                    "no_match"
                )
    assert read(D / "356.json")["lots"]["230110017"]["prior"] == "no_match"
    assert (
        screen(dict(operator="other"), dict(inside=False, within_5m=False))
        == "unresolved"
    )
    assert screen(dict(operator="other"), dict(inside=True, within_5m=True)) == "review"
    assert (
        screen(dict(operator="other", yellowstone="match (exact name)"), {})
        == "not a lead: resort or club land"
    )


def test_contacts():
    p = sh.box(0, 0, 1, 1)
    assert not u.prev.contact(p, sh.box(1, 1, 2, 2))["connected"]
    assert u.prev.contact(p, sh.box(1, 0, 2, 1))["connected"]
    assert permitted({"one": {"width_m": 5, "depth_m": 5}})
    assert not permitted(
        {"one": {"width_m": 5, "depth_m": 5}, "two": {"width_m": 5.00001, "depth_m": 0}}
    )


def test_exact_sets():
    out = read(D / "outcomes.json")
    travel = read(D / "travel.json")
    assert len(travel) == 182
    assert len(read(D / "handoff.json")) == 16
    for r, layouts in out.items():
        d = read(D / f"{r}.json")
        assert d["layouts"].keys() == layouts.keys()
        ok = approved(int(r))
        for key, v in layouts.items():
            ids = key.split("+")
            assert 1 <= len(ids) <= 5 and len(set(ids)) == len(ids)
            assert set(ids) & set(d["roots"])
            assert len({d["lots"][i]["block"] for i in ids}) == 1
            assert all(permitted(d["lots"][i]["layers"]) for i in ids)
            assert len(travel[key]) == 7
            if v["status"] == "measured":
                assert (
                    set(ids) <= ok
                    and v["missing"] == 0
                    and v["fit"]["floor_m"] is not None
                )
                assert v["margin_m"] == v["return_m"] - 150
                assert "avalanche_exposure" in v["exposure"]
                if v["assessment"] == "discretion":
                    assert (
                        -5 <= v["margin_m"] < 0
                        and v["clear"]["return"]
                        and v["clear"]["cat"]
                    )
                    assert [k for k, g in v["gates"].items() if not g["pass"]] == [
                        "intermediate"
                    ]
    assert select(out["356"]) == "230110017"
    assert select(out["370"]) == "+".join(read(D / "370.json")["roots"])
    assert out["370"][select(out["370"])]["margin_m"] == -5.4344482421875
    assert all(v["status"] == "pending_lidar" for v in out["389"].values())
    for checks in read(D / "identity.json").values():
        assert all(v["native_m"] == v["grid_m"] for v in checks)


def test_steep_addition_preserves_earlier_result():
    parent, extra = "parent", "parent+steep"
    assert (
        select(
            {
                parent: dict(
                    status="measured", assessment="pass", return_m=151, days=4
                ),
                extra: dict(status="measured", assessment="fail", return_m=170, days=5),
            }
        )
        == parent
    )


def test_scoped_privacy_and_disk():
    for path in [*D.glob("*.json"), *D.glob("*.md"), CARD]:
        assert not re.search(
            r'(?i)owner_?(name|address|city|zip)|"street"|"mailing_address"|"owner"|[\w.-]+@[\w.-]+|/Users/',
            path.read_text(),
        )
    for path in D.glob("[0-9][0-9][0-9].json"):
        for v in read(path)["lots"].values():
            assert v["kind"] in {
                "company_or_llc",
                "government",
                "ranch_entity",
                "unknown",
                "unverified",
            }
            assert v["block"] is None or type(v["block"]) is int
    assert read(D / "run.json")["bytes"] < 2**31
    assert (
        int(subprocess.check_output(["df", "-k", "."]).splitlines()[-1].split()[3])
        > 5 * 2**20
    )
