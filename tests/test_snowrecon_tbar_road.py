from pathlib import Path
import sys, subprocess
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_tbar_road as m
from check_snowrecon_tbar_road import check


def test_reconcile():
    check()


def test_thresholds():
    t = m.lift
    assert (
        t.TBAR_MIN_LEN,
        t.TBAR_MAX_LEN,
        t.TBAR_MIN_GAIN,
        t.TBAR_MIN_AVG,
        t.TBAR_MAX_AVG,
        t.TBAR_MAX_PITCH,
        t.TBAR_MAX_CROSS,
        t.CLEARANCE,
    ) == (300, 1200, 80, 8, 27, 30, 8, 10)
    assert t.first_limit(300, 80, 8, [0, 30], [8], True) is None
    assert t.first_limit(300, 80, 8, [0, 30.01], [8], True) == "pitch"
    assert t.first_limit(300, 80, 8, [0, 30], [8.001], True) == "cross"
    assert t.first_limit(300, 80, 8, [0, 30], [8], False) == "clearance"
    assert m.belt.station_gate(12, 3, 1000, True, False) == "eligible"
    assert m.belt.station_gate(12, 3, 1000.01, True, False) == "road"


@pytest.mark.parametrize(
    "name", ["その他", "市区町村道等", "市町村道", "国道", "都道府県道"]
)
def test_public(name):
    assert m.scan.public_rdcl(dict(rdCtg=name, state="通常部")) == (
        name in {"国道", "都道府県道", "市町村道"}
    )
    assert not m.scan.public_rdcl(dict(rdCtg=name, state="通常部", lfSpanTo="2024"))
    assert not m.scan.public_rdcl(dict(rdCtg=name, state="建設中"))


def test_scope():
    if (
        subprocess.check_output(["git", "branch", "--show-current"], text=True).strip()
        != "snowrecon/tbar-road-r139"
    ):
        return
    names = subprocess.check_output(
        ["git", "diff", "--name-only", m.SEED, "--"], text=True
    ).splitlines()
    assert all(
        "snowrecon_tbar_road" in k
        or k.startswith("docs/evidence/run139/")
        or k
        in {
            "scripts/check_snowrecon_privacy.py",
            "scripts/snowrecon_inputs.py",
            ".github/workflows/snowrecon-checks.yml",
            "data/snowrecon_gsi_rdcl_manifest_r139.json",
        }
        for k in names
    )


def test_fixed_base_growth():
    d = m.source()
    v = m.r.read("tbar_road")
    for j, q in v["lifts"].items():
        a = d["rows"][int(j)]
        assert (q["reason"] == "fit") == bool(a["terrain"]["lift"])
        if q.get("line"):
            assert m.core.hav_km(q["line"][0][::-1], m.point(a)[::-1]) < 1e-6
        if not q.get("line"):
            assert q["reason"] == "clearance" and q["clearance_m"] < 10
    assert v["fit"]["site"]["needs"] == ["mesh_src=G02-22"]
    assert (
        len(set(t["shape"] for t in v["variants"] if t["lift"]["reason"] == "fit")) == 1
    )
