from report117 import *
from native117 import shortlist, exclusions, cal, grid
from check_snowrecon_story import safe
from report114 import eligibility
import inspect
import snowrecon_search_gate2_m1b as m


def test_calibration():
    assert get117("calibration") == load116("calibration")
    assert get117("calibration")["hashes"] == 70
    assert inspect.signature(m.decision).parameters["m1b"].default is False
    for x in [
        -257.42980343981844,
        -164.99746786214428,
        -44.985198910878125,
        -2.5263786105383588,
    ]:
        assert eligibility(x, {"return": 1}, "unresolved", True) == "floor failure"
    for path, rev in [
        ("snowrecon_search_gate2", "0105f964"),
        ("snowrecon_search_gate2_private", "a8a61903"),
        ("snowrecon_search_gate2_m1b", "13be8122"),
    ]:
        f = "scripts/" + path + ".py"
        assert Path(f).read_bytes() == subprocess.check_output(
            ["git", "show", rev + ":" + f]
        )


def test_recovery():
    refs = get117("references")
    assert len(refs) == 41
    assert Counter((r["county"], r["keyed"]) for r in refs) == Counter(
        (r["county"], r["keyed"]) for r in load116("references")
    )
    assert all(v["outcome"] in ("match", "no_match", "unresolved") for v in refs)
    assert get117("screen")["exclusions"] == ["different"] * 5
    for k in ("pace", "forest-pace"):
        rows = get117(k)
        assert all(
            y["at"] - x["at"] >= y["min_interval_s"] - 0.01
            for x, y in zip(rows, rows[1:])
        )
        assert all(
            set(v) <= set("host at utc status min_interval_s backoff_s".split())
            for v in rows
        )
        assert sum(r["status"] == 429 for r in rows) <= 2
    assert delay("125", 0) == 125 and delay(None, 0) == 60
    t = get117("title")
    assert t["code"] == "271000" and t["patent_reference"] and not t["disposition_date"]
    assert t["deed_limits"] == t["sale_date"] == t["patent_date"] == "unknown"
    assert all(
        x["status"] == "free_sources_exhausted" and x["reopen_if"]
        for x in get117("freeze")
    )


def test_triple():
    assert get117("native") == load116("native") and get117("lots") == load116("lots")
    ctrl, *rows = get117("layouts")
    assert ctrl == load116("layouts")[0]
    assert [v["lots"] for v in rows] == [
        v["lots"] for v in load116("layouts") if "reason" in v
    ]
    assert len(rows) == 3
    for v in rows:
        stop = v["stops"]["inside"]
        assert not v["stops"]["supported"] and stop["return_m"] == 163.136962890625
        assert stop["start_m"] - v["fit"]["floor_m"] == -134.17776362629957
    before = report.cards()
    with patch.object(report, "load116", current):
        after = report.cards()
    assert len(after) == 17
    for a, z in zip(before, after):
        assert (
            a["key"] == z["key"]
            and a["high"] == z["high"]
            and a["built"] == z["built"] == z["lots"]
        )
        assert z["stop"]["return_m"] <= 174.94580078125 and len(z["travel"]) == 7
        if z["margin_m"] < 0:
            assert "rejected" in z["reason"]


def test_forest():
    rows = get117("corners")
    old = exclusions()
    assert all(
        r["anchor"] not in old
        or (not r["layouts"] and r["status"] == "prior or excluded ID")
        for r in rows
    )
    jobs = shortlist(rows)
    assert 0 < len(jobs) <= 15
    assert set(get117("measured")) == {v["key"] for v in jobs}
    for r in rows:
        for v in r["layouts"]:
            assert r["identity"] == "available" and r["public_gap_m"] == 0
            assert not old.intersection(v["lots"])
            assert set(v["lots"][1:]) <= {
                e["lot"]
                for e in r["ring"]
                if e["edge_m"] > 0 and e["relation"] == "same"
            }
            if "proxy_m" in v:
                assert (
                    v["r_median_m"] == v["proxy_m"] * cal["median"]
                    and v["r_p90_m"] == v["proxy_m"] * cal["p90"]
                )
    for k, v in get117("measured").items():
        if "stops" in v:
            assert not v["grid"]["missing"] and all(
                w["identical"] for w in v["grid"]["windows"] if w.get("cells")
            )
            assert len(get117("distances")[k]) == 7


def test_publish():
    for file in D.glob("*.json"):
        safe(get117(file.stem))
    safe(grid.load(D / "inventory.json.gz"))
    for ext, text in build().items():
        assert text == (report.DOC / (BASE + "." + ext)).read_text()
        assert "three combinations pending" not in text
    d = get117("disk")
    assert (
        d["acquired_bytes"] <= 2**29
        and min(map(int, d["before"])) >= 6 * 2**20
        and len(d["root"]) == d["checks"]
    )
