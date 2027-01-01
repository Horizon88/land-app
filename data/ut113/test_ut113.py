import subprocess, inspect
from report113 import *
from check_snowrecon_story import safe
import snowrecon_search_gate2_m1b as m


def test_close():
    assert freeze() == load("freeze")
    assert [r["remaining"] for r in freeze().values()] == [20, 24]
    for v in freeze().values():
        assert (
            v["status"] == "rule10_unresolved_free_sources_exhausted"
            and v["reopen_if"]
            and not v["rescored"]
        )
    assert (
        not load("whisper")["same_id"]
        and load("whisper")["sgid_overlap_m2"] == 5.262657634433708
    )
    assert all(not any(r.get("hits", {}).values()) for r in load("documents"))
    assert load("documents")[1]["text_pages"] == 0
    for name in ["cache-16-012-0001-16-012-0004", "summit-cd728-729"]:
        s = Path("docs/snowrecon_us/report-ready", name + ".md").read_text().lower()
        assert "lead" not in s and "flag off" in s and "frozen" in s


def test_replay():
    q, c, t = report()
    assert (
        q == load("queue") and c == load("cards") and t == (D / "ledger.md").read_text()
    )
    assert len(q["rows"]) == 1183 and q["counts"]["queued"] == 1111
    assert q["rows"][-1]["stage"].startswith("not a lead")
    assert len(c) == len(batch()) == 30 and set(batch()).isdisjoint(
        load("../ut110/stops")
    )
    assert all("00-0009-9692" in k and "+" in k for k in batch())
    assert not load("grid")["missing"] and all(
        w["identical"] for w in load("grid")["windows"]
    )
    for v in c:
        assert (
            v["inside"]["short_m"] == 0.353759765625
            and v["inside"]["road_m"] == 147.90903044181556
        )
        assert v["prior"]["short_m"] == 0.350341796875
        assert v["fit"]["r2"] >= 0.4 and v["fit"]["n"] >= 6
        assert v["inside"]["start_m"] >= v["fit"]["floor_m"]
        assert not v["qualifying"] and v["supported"] is None
        assert len(v["travel"]) == 7 and v["native_cells"] > 0
        assert set(v["flags"]) == set(v["key"].split("|")[-1].split("+"))


def test_edges():
    b = load("blocks")
    assert len(b["pairs"]) == 435 and not any(r["eligible"] for r in b["pairs"])
    for r in b["pairs"]:
        if "00-0009-9692" in (r["a"], r["b"]):
            assert r["edge_m"] == 0
    assert not any(v["edge_m"] for v in load("ring")["00-0009-9692"])
    assert all(
        v["area_m2"] == 0 for lot in b["lots"].values() for v in lot["checks"].values()
    )
    assert set(load("external")) == {
        v["lot"] for a in load("ring").values() for v in a if v["edge_m"] > 0
    }
    assert all(not r["block"] for r in b["lots"].values())


def test_controls():
    assert (
        load("calibration") == load("../ut109/controls")["False"]
        and load("calibration")["hashes"] == 70
    )
    assert inspect.signature(m.decision).parameters["m1b"].default is False
    ravalli = subprocess.check_output(
        ["git", "show", "31a15cab:docs/snowrecon_us/report-ready/ravalli-163.md"]
    ).decode()
    assert (
        "|Return, m|163.6060791015625|" in ravalli
        and "|Mapped gap, m|359.27110475571095|" in ravalli
    )
    for p in D.glob("*.json"):
        safe(load(p.stem))
    meter = load("disk")
    assert (
        meter["checks"] == len(meter["before"]) == len(meter["root"])
        and min(map(int, meter["before"])) >= 6 * 2**20
        and meter["acquired_bytes"] < 2**30
    )
