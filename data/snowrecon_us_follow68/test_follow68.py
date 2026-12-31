from pathlib import Path
import sys, os, re, subprocess
import pytest

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here), str(here.parent.parent / "scripts")] + [
    str(here.parent / f"snowrecon_us_{p}")
    for p in ["close66", "ak64", "sweetgrass_rule10", "mt_cadastral"]
]
os.environ.setdefault("SG_WORK", str(here.parent.parent / ".west/close66"))
from publish68 import SITES, build_ak, verdict, source, select, cards, CARD
from measure68 import read, OUT, D, RANKS, sh, nw
from source68 import eligible
from ledger66 import screen, permitted


def test_scope_and_ak(monkeypatch):
    import requests

    monkeypatch.setattr(
        requests.sessions.Session, "request", lambda *a, **k: pytest.fail("network")
    )
    assert list(SITES) == [356, 370, 389, 396, 460, 484, 491, 520]
    assert read(OUT / "replay.json")["sha"].startswith("b9b95575")
    assert set(read(CARD)) == {s["id"] for s in SITES.values()}
    assert cards() == read(CARD)
    assert build_ak() == read(OUT / "alaska.json")
    for k, v in build_ak().items():
        assert v["n"] == 7 and v["status"] == "AK-0 unverified"
        assert v["r2"] == (
            0.00024442792459404415 if v["rank"] == 484 else 0.33872380773015465
        )
        assert set(v["stations"]) <= set(
            read(D.parent / "snowrecon_us_ak64/floors.json")["ghcn"]
        )


@pytest.mark.parametrize("r,count,extra", [(356, 42, 25), (370, 35, 16), (396, 3, 0)])
def test_layouts(r, count, extra):
    block = read(OUT / f"block{r}.json")
    prior = read(D / f"{r}.json")
    assert set(block["lots"]) == set(prior["lots"])
    rows = read(OUT / f"{r}.json")["layouts"]
    assert len(rows) == count and set(rows) == set(prior["layouts"])
    assert sum(k.count("+") >= 3 for k in rows) == extra
    for k, v in rows.items():
        ids = k.split("+")
        assert len(ids) <= 5 and set(ids) & set(prior["roots"])
        assert {block["lots"][i]["block"] for i in ids} == {1}
        assert all(
            permitted(prior["lots"][i]["layers"])
            and prior["lots"][i]["rule10"] == "unresolved"
            for i in ids
        )
        assert len(v["travel_km"]) == 7
        assert (
            nw.snow(sh.Point(*v["centroid"])) == v["fit"] == prior["layouts"][k]["fit"]
        )
        if v["fit"]["floor_m"] is None:
            assert r == 396 and "days" not in v and v["status"] == "no_R0_floor"
            continue
        assert v["required"] > 0 and v["missing"] == 0
        assert "avalanche_exposure" in v["exposure"]
        assert (
            v["assessment"]
            == verdict(v["gates"], v["clear"])
            == ("discretion" if r == 356 else "fail")
        )
        assert v["return_m"] - 150 == v["margin_m"]
    if r == 356:
        assert len({v["fit"]["floor_m"] for v in rows.values()}) == 2
        assert {v["margin_m"] for v in rows.values()} == {-4.267333984375}
    elif r == 370:
        assert max(v["margin_m"] for v in rows.values()) == -5.4344482421875
    else:
        assert [v["days"] for v in rows.values() if "days" in v] == [0]


def test_cross_block():
    prior = read(OUT / "block356.json")["rank151"]
    assert (
        not prior["common_lots"]
        and not prior["same_record"]
        and not prior["same_mailing"]
    )
    corner = prior["contacts"]["230110010"]["230110017"]
    assert not corner["connected"] and corner["shared_m"] == corner["overlap_m2"] == 0


def test_threshold_and_steep_warning():
    row = read(OUT / "356.json")["layouts"]["230110017"]
    gates = row["gates"]
    for margin, expected in [(-5, "discretion"), (-5.00001, "fail")]:
        gates["intermediate"]["margin"] = margin
        assert verdict(gates, row["clear"]) == expected
    gates["intermediate"]["pass"] = True
    gates["steep"]["pass"] = False
    assert verdict(gates, row["clear"]) == "steep_review"
    assert verdict(gates, dict(cat=False, **{"return": True})) == "fail"
    assert (
        select(
            {
                "parent": dict(row, assessment="pass"),
                "parent+extra": dict(row, assessment="fail"),
            }
        )
        == "parent"
    )


def test_source_and_screen():
    v = source()
    assert (
        v == read(OUT / "ladder.json") and v["native_tiles"] == v["accepted_cells"] == 0
    )
    controls = v["powell_controls"]
    assert not eligible("QL2", controls)
    controls[1]["accepted"] = True
    assert not eligible("QL2", controls)
    controls[1]["delta"]["return_m"] = 0.5
    assert eligible("QL2", controls)
    assert not eligible("QL2", controls[:1]) and not eligible("QL2", [controls[0]] * 2)
    assert not eligible("10 m", controls)
    for inside in [True, False]:
        assert screen(
            dict(operator="other"), dict(inside=inside, within_5m=inside)
        ) == ("review" if inside else "unresolved")


def test_privacy_and_meter():
    for r in RANKS:
        for v in read(OUT / f"block{r}.json")["lots"].values():
            assert set(v) == {"block", "kind"} and v["kind"] in {
                "unknown",
                "ranch_entity",
                "company_or_llc",
                "government",
                "unverified",
            }
            assert v["block"] is None or type(v["block"]) is int
    for path in [*OUT.glob("*.json"), *OUT.glob("*.md"), CARD]:
        assert not re.search(
            r'(?i)owner_?(name|address|city|zip)|"street"|"mailing_address"|"owner"|[\w.-]+@[\w.-]+|/Users/',
            path.read_text(),
        )
    log = read(OUT / "run.json")
    assert 0 < log["bytes"] < 2**31 and min(log["df_kib"]) >= 5 * 2**20
