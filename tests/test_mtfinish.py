import sys
from pathlib import Path

sys.path.insert(0, "scripts")
import snowrecon_mtfinish as m
from check_snowrecon_story import safe

d = m.read(m.DOC / "summary.json")
lots = m.read(m.D / "parcels.json")
run = m.read(m.D / "run.json")


def test_exact_remainder():
    queue = m.a.inventory()[1]
    assert [(r["rank"], r["id"]) for r in d["ranks"]] == [
        (i, queue[i][0]) for i in range(121, 166)
    ]
    assert d["counts"] == dict(
        endpoints=10187938, qualifying=11540, within=2105, above_within=1531
    )
    for key, total in d["counts"].items():
        assert sum(r["stops"][key] for r in d["ranks"]) == total
    for row in d["ranks"]:
        s = row["stops"]
        i = row["rank"]
        assert s["longest"]["drop_m"] >= row["prior"]["return_m"]
        assert row["fit"]["n"] >= 6 and row["fit"]["r2"] >= 0.4
        assert row["required"] > 0 and s["private_access"] == "unresolved"
        if i not in [123, 132, 133, 134, 135, 136, 137]:
            assert m.source(i)[1]["sha256"] == row["sha256"]
        assert bool(s["within"]) == (122 <= i <= 132)
        assert row["status"].startswith("existing") == (
            i in [122, 124, 126, 127, 128, 129, 130]
        )
        if row["status"].startswith("existing"):
            assert row["paired"]["retained"]["top_m"] >= row["fit"]["floor_m"]
            assert s["vertical_m"] >= 150 and row["prior"]["days"] >= 3
            assert row["earlier"]["cat"] and row["earlier"]["descent"]
            assert row["paired"]["retained"]["drop_m"] == 162.933349609375
            assert all(
                not any(lots[k]["checks"].values()) for k in row["id"].split("+")
            )
    row = d["ranks"][8]
    assert (
        row["rank"] == 129
        and row["paired"]["unrestricted_top_m"] < row["fit"]["floor_m"]
    )
    for r in d["ranks"][14:16]:
        assert r["return_margin_m"] == -0.25830078125 and r["vertical_margin_m"] < -5


def test_shared_composite():
    c = d["diagnosis"]
    ref = m.load("data/snowrecon_us_rank_mt63/chain.json")
    assert (
        c["target"] == ref["grid"]["sha256"] == c["zero_exterior_diagnostic"]["sha256"]
    )
    assert c["expected_changes"] == c["zero_exterior_diagnostic"]["changed"] == 327505
    assert c["zero_cells"] == 8339382
    rows = m.read(m.a.D / "ranks.json")[:7]
    assert [r["affected_cells"] for r in c["layouts"]] == [1088217] * 3 + [0] * 4
    for original, r in zip(rows, c["layouts"]):
        assert original["id"] == r["id"]
        assert original["sha256"] == c["survey_then_reference"]["sha256"] != c["target"]
        assert (
            original["stops"]["relief_m"] == r["corrected_relief_m"] == 658.490966796875
        )
        assert (r["prior_relief_m"] != r["corrected_relief_m"]) == bool(
            r["affected_cells"]
        )


def test_survey():
    assert len(lots) == 37 and len(d["cards"]) == 6
    assert sum(len(v["contacts"]) for k, v in lots.items() if k.startswith("131")) == 43
    for r in d["cards"] + d["ranks"]:
        ids = r["id"].split("+")
        assert len(ids) <= 5 and r["same_block"] and r["connected"]
        assert m.a.same_block(ids, {k: v["block"] for k, v in lots.items()})
        assert (
            len(r["travel"]) == 7
            and r["rule10"] == r["rights"] == r["winter"] == "unresolved"
        )
        assert set(r["neighbours"]) == {
            c["id"] for k in ids for c in lots[k]["contacts"]
        } - set(ids)
    for c in d["cards"]:
        assert c["outside_m"] == 0 and c["road_m"] == 179.29998685665922
        for k in c["id"].split("+"):
            l = lots[k]
            assert len(l["checks"]) == 6 and not any(l["checks"].values())
            assert not any(
                l["rule10"][f]
                for f in [
                    "club_code",
                    "subdivision_trigger",
                    "resort_match_exact",
                    "control_match",
                ]
            )
            assert not (l["operating_intersections"] or l["built"] or l["high_value"])
    assert lots["47169809101010000"]["built"]


def test_retries_and_controls():
    assert [r["id"] for r in d["oregon"]] == [
        x["id"] for x in m.read(m.a.D / "oregon.json")[10:]
    ]
    assert sum(r["error"] == "HTTP 504 twice" for r in d["oregon"]) == 10
    for r in d["oregon"]:
        assert r["native_required"] == r["native_missing"] > 0
        assert not r["controls_pass"] and not r["additional"]
        assert r["status"] == "pending lidar"
        assert (
            m.load("data/snowrecon_us_warners96/layouts.json")[r["id"]]["usgs"][
                "tiles"
            ][0]["native"]
            == d["native_oregon"]
        )
    assert run["controls"] == m.read(m.a.D / "controls.json")
    assert run["total_bytes"] == sum(run["by_host"].values()) <= 2**30
    assert run["minimum_free_bytes"] >= 6 * 2**30
    for obj in [d, lots, run]:
        safe(obj)
