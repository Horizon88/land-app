"""Recount published Honshu evidence without private caches or a terrain replay."""

from collections import Counter, defaultdict
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_closeout as report


@pytest.fixture(scope="module")
def published():
    return report.inputs.cached_payload(report.OUT)


def test_rebuild_and_nested_privacy(published):
    path = report.inputs.ROOT / report.OUT
    rebuilt = report.build()
    assert (
        path.read_bytes() == (report.encode(report.inputs.stamped(report.OUT, rebuilt)) + "\n").encode()
    )
    rebuilt["unmeasured"]["windows"]["arbitrary"][0]["owner"] = "injected"
    with pytest.raises(ValueError):
        report.check(rebuilt)


def test_gaps_and_indexes(published):
    gaps = published["unmeasured"]
    assert gaps["amx"]["no_dem1a"] == 36515
    assert gaps["amx"]["gap_classes"] == {
        "absent": 9524,
        "nodata_pixels": 17001,
        "absent+nodata_pixels": 9990,
    }
    assert gaps["amx"]["tile_counts"] == {"absent": 427, "nodata_pixels": 429, "covered": 914}
    belt = gaps["belt_sweep"]
    assert (belt["unresolved_roots"], belt["unresolved_assemblies"]) == (204, 1350)
    assert belt["no_dem1a"] >= 17736
    assert sum(belt["gap_classes"].values()) == belt["no_dem1a"]
    assert belt["towns"]["15225"]["assemblies"] == 44861
    assert sum(t["assemblies"] for t in belt["towns"].values()) == 74894
    pending = 0
    for t in report.read("belt_sweep")["towns"]:
        code = t["code"]
        stops = [r["first_stop"] for _, _, r in t["assemblies"]]
        assert Counter(stops) == published["first_stops"]["belt_sweep"].get(code, {})
        assert stops.count("no_dem1a") == belt["towns"][code]["no_dem1a"]
        indexes = defaultdict(list)
        for i, stop in enumerate(stops):
            if stop.startswith("deferred_"):
                indexes[stop].append(i)
                pending += 1
        assert indexes == gaps["deferred_indexes"].get(code, {})
    assert pending == gaps["deferred"] <= 20145


def test_archive_diagnosis_and_district_counts(published):
    windows = published["unmeasured"]["windows"]
    closed = report.read("closed")["rows"]
    requests = report.read("mojgaps")["requests"]
    assert windows["sweep_cache_missing"] == {"06201": "山形市"}
    assert windows["unavailable_count"] == len(windows["unavailable"]) == 19
    assert {w["site"] for w in windows["unavailable"]} == {
        r["site"] for r in closed if r["diagnosis"]["reason"] == "archive_unavailable"
    }
    assert windows["arbitrary_count"] == len(windows["arbitrary"]) == 38
    assert {w["site"]: w["district_counts"] for w in windows["arbitrary"]} == {
        r["site"]: {
            a: len(requests[d["code"]][a]) if a in requests.get(d["code"], {}) else None
            for a in d["arbitrary"]
        }
        for r in closed
        if (d := r["diagnosis"])["category"] == "b"
    }
    assert {p["utc"] for p in windows["ckan"] if p["status"] == 503} >= {
        "2026-12-31T02:04:09Z",
        "2026-12-31T02:56:39Z",
    }


def test_buckets_from_source_rows(published):
    # Independent graph of qualifying fingerprints. No baseline row may be counted as an unlock.
    data = published["sensitivity"]
    metrics, links, screened = {}, defaultdict(set), set()
    for source in ("amx", "sweep", "belt_sweep"):
        product = report.read(source)
        selected = {r["key"]: r["selected"] for r in product.get("rows", [])}
        towns = product["towns"]
        if source == "belt_sweep":
            towns = {t["code"]: t for t in towns}
        for code, t in towns.items():
            lots = defaultdict(set)
            for a in t.get("assemblies", []):
                if source == "sweep":
                    key, ids, stop, e = a
                    if len(e) < 7 or e[5] is None:
                        continue
                    relief, median, p25 = e[3], e[5], e[6]
                else:
                    ids, r = a[-2:]
                    if "median_m" not in r:
                        continue
                    relief, median, p25 = r["relief_m"], r["median_m"], r["p25_m"]
                    key = (
                        a[0]
                        if source == "belt_sweep"
                        else report.fingerprint(
                            code,
                            [{"所在": t["lot_table"][i][1], "地番": t["lot_table"][i][2]} for i in ids],
                        )
                    )
                    stop = r["first_stop"]
                if relief < 150:
                    continue
                metrics[key] = median, p25
                if stop in ("return", "registry", "needs_moj2026"):
                    screened.add(key)
                for i in ids:
                    lots[i].add(key)
                if key in selected:
                    links[key].add(selected[key])
                    links[selected[key]].add(key)
            if not lots:
                continue
            edges = t["edges"]
            if source == "amx":
                edges = ((int(i), int(j), x) for i, adj in edges.items() for j, x in adj.items())
            for group in lots.values():
                for key in group:
                    links[key].update(group)
            for i, j, _ in edges:
                if i in lots and j in lots:
                    for key in lots[i] | lots[j]:
                        links[key].update(lots[i] | lots[j])
    ledger = report.read("ledger")
    for r in ledger["rows"] + ledger["alternatives"] + report.read("mojgaps")["rows"]:
        v = r.get("vertical")
        if v and not r["provisional"] and r["dem"] == "DEM1A" and v["relief_m"] >= 150:
            metrics[r["key"]] = v["median_m"], v["p25_m"]
    for name in ("corridors_a", "corridors_b"):
        assert report.read(name)["rows"] == []
    baseline = {k for k, (m, p) in metrics.items() if m >= 150 and p >= 140}
    for source in ("sweep", "belt_sweep"):
        baseline.update(r["key"] for r in report.read(source)["rows"] if r["selected"])
    for scenario in ("fixed_p25", "paired"):
        assert [b["median_m"] for b in data[scenario]] == [150, 145, 140, 135, 130, 120]
        for b in data[scenario]:
            threshold = b["median_m"]
            floor = threshold - 10 if scenario == "paired" else 140
            assert b["p25_m"] == floor
            remaining = {k for k, (m, p) in metrics.items() if m >= threshold and p >= floor}
            groups = []
            while remaining:
                todo = [remaining.pop()]
                seen = set()
                while todo:
                    key = todo.pop()
                    seen.add(key)
                    todo.extend(remaining & links[key])
                    remaining.difference_update(links[key])
                groups.append(seen)
            new = [g for g in groups if g.isdisjoint(baseline)]
            assert b["vertical_sites"] == len(groups)
            assert b["return_only_sites"] == len(new)
            assert sorted(b["unions"]) == sorted(sorted(g) for g in new)
            assert b["mapped_screen_sites"] == sum(bool(g & screened) for g in new)
            assert b["verified_other_gates_sites"] == 0


def test_interleaved_resume_and_missing_shares():
    coverage = dict(share_pct=dict(absent=0, nodata_pixels=100, fetch_error=0))
    belt = [
        dict(
            code="15225",
            name="魚沼市",
            roots=[],
            assemblies=[
                [None, [], dict(first_stop="deferred_disk")],
                [None, [], dict(first_stop="no_dem1a", coverage=coverage)],
                [None, [], dict(first_stop="deferred_disk")],
            ],
        )
    ]
    pools = report.pools({}, belt, dict(towns={}, tile_counts={}))
    assert pools["deferred_indexes"] == {"15225": {"deferred_disk": [0, 2]}}
    assert pools["belt_sweep"]["gap_classes"] == {"nodata_pixels": 1}


def test_exact_comparisons_and_site_bridge(published):
    tile = published["unmeasured"]["amx"]
    for k, v in tile["tile_counts"].items():
        assert tile["tile_share_pct"][k] == 100 * v / 1770
    assert report.eligible(dict(relief_m=150, median_m=120, p25_m=110))
    assert not report.eligible(dict(relief_m=150, median_m=120, p25_m=109.999999))
    assert not report.eligible(dict(relief_m=150, p25_upper_m=134.99))
    rows = [
        dict(
            source="sweep",
            code="06322",
            key=i,
            selected=None,
            lots=lots,
            median_m=145,
            p25_m=135,
            mapped_screen=True,
            rule10="unknown",
        )
        for i, lots in enumerate(([1], [2], [1, 2]))
    ]
    results = report.sensitivity(rows, defaultdict(dict), True)
    assert results[0]["vertical_sites"] == 0
    assert results[1]["return_only_sites"] == 1
    assert results[1]["mapped_screen_sites"] == 1
    assert results[1]["verified_other_gates_sites"] == 0
