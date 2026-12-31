from pathlib import Path
import sys
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_rank_mt53 as m
    from check_snowrecon_story import safe


def rows():
    return m.read(m.OUT / "sites.json")


def test_scope_citations():
    pin = m.read(m.OUT / "ranking.json")
    assert pin["sha"] == "b9b95575b187de49da99604a61e1e814f9c156b5"
    assert (
        set(rows())
        == set(m.read(m.CARD))
        == {
            "MT-O169",
            "MT-O156",
            "MT-O203",
            "CW-MT-25042620101010000-25042620102100000-25042629101010000",
            "MT-O86",
            "MT-O19",
            "MT-O217",
        }
    )
    refs = m.read(m.n.OUT / "layouts.json")
    for s in pin["sites"]:
        if str(s["rank"]) in pin["cite_only"]:
            assert s["id"] not in rows() and m.n.key(s["lots"]) in refs
            if s["rank"] == 47:
                assert any(
                    l["site"] == s["id"] and l["original"] == s["lots"][0]
                    for l in m.b.REF["layouts"]
                )
        else:
            assert rows()[s["id"]]["lots"] == s["lots"]


def test_floor_and_madison_stop():
    for uid, r in rows().items():
        f = r["fit"]
        assert len(f["stations"]) == f["n"]
        assert all(
            x["ghcn"].startswith("USS") and x["id"].endswith(":SNTL")
            for x in f["stations"]
        )
        if r["rank"] == 41:
            assert f["n"] == 9 and f["floor_m"] is not None
            assert (
                r["screen"]["status"] == "rule10_unresolved"
                and r["screen"]["distinct_blocks"] == 3
            )
            assert set(r["screen"]["lots"]) == set(r["lots"])
            assert r["screen"]["term_checks"]["25042620101010000"]["association"]
            for status in [
                "rule10_unresolved",
                "not a lead: resort or club land",
                None,
            ]:
                assert not m.allowed(r, f, dict(status=status))
        elif uid != "MT-O19":
            assert (
                f["floor_m"] is None and r["vertical_m"] is None and r["days"] is None
            )
            assert r["legacy"] == m.read(m.e.ROOT / "docs/snowrecon_terrain.json")[uid]
        assert (
            m.allowed(r, f, r.get("screen", {})) == ("grid" in r) == (uid == "MT-O19")
        )


def test_before_acquisition():
    for r in rows().values():
        if r["rank"] == 45:
            continue
        with patch.object(
            m, "sites", return_value=[dict(r, id="MT-O19")]
        ), patch.object(m, "read", return_value={"MT-O19": r["fit"]}), patch.object(
            m.e, "acquire"
        ) as get, pytest.raises(
            AssertionError
        ):
            m.acquire()
        get.assert_not_called()


def test_measured():
    r = rows()["MT-O19"]
    assert r["grid"]["missing"] == 0
    assert len([w for w in r["grid"]["windows"] if "native" in w]) == 2
    root = r["lots"][0]
    assert set(r["layouts"]) == set(r["blocks"][0]["layouts"])
    assert not set(r["layouts"]) & m.read(m.n.OUT / "layouts.json").keys()
    assert not set(r["layouts"]) & m.read(m.n.CLAIMS).keys()
    assert m.best(r["layouts"], root) == r["best"]
    v = r["layouts"][r["best"]]
    assert v["assessment"] == "fail" and v["margin_m"] == -4.7432861328125
    assert v["gates"]["floor"]["margin"] == -66.83910753316377
    assert v["routes"]["cat"]["clear"] and v["routes"]["return"]["clear"]
    assert v["exposure"]["avalanche_exposure"]["area_m2"] == 799
    assert r["details"]["13187102201010000"]["depth_m"] > 5
    r["layouts"][root]["assessment"] = "pass"
    assert m.best(r["layouts"], root) == root


def test_contacts_and_privacy():
    p = m.sh.box(0, 0, 100, 100)
    assert not m.b.contact(p, m.sh.box(100, 100, 200, 200))["connected"]
    strip = m.b.contact(p, m.sh.box(96, 0, 196, 100))
    assert strip["connected"] and 0 < strip["depth_m"] <= 5
    for r in rows().values():
        for block in r["blocks"]:
            assert all(
                set(v) == {"contacts", "reason", "block"}
                for v in block["ledger"].values()
            )
            assert all(len(k.split("+")) <= 5 for k in block["layouts"])
        assert all(
            set(v) == {"classification", "built_flag", "high_value", "density_ratio"}
            for v in r["flags"].values()
        )
    for path in [*m.OUT.glob("*.json"), m.CARD]:
        safe(m.read(path))
    d = m.read(m.OUT / "sources.json")
    assert (
        min(d["df_free_bytes"]) >= 5 * 2**30
        and 0 < d["bytes_reserved"] <= d["limit"] == 2**31
    )
