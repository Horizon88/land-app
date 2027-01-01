"""Offline v20.89 recovery checks."""

import sys, json, subprocess
from pathlib import Path
from unittest.mock import patch
from collections import Counter

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_pending89 as m
    import snowrecon_live89 as live
    import snowrecon_lead_verdicts as verdict
    from check_snowrecon_story import safe


def test_correction_is_scoped():
    def keyed(d):
        return {r["id"]: r for r in d["sites"]}

    original = keyed(json.loads(verdict.git("show", "2baa96f64:" + verdict.OUT)))
    current = keyed(m.read(m.ROOT / verdict.OUT))
    assert current.keys() == original.keys()
    assert [k for k in current if current[k] != original[k]] == [m.SITE]
    row = current[m.SITE]
    assert row["verdict"] == "reject" and row["snow"]["vertical_m"] == 139.2060153968614
    assert row["snow"]["floor_m"] == 2013.8242580406386
    assert row["snow"]["n"] == 6 and row["snow"]["r2"] == 0.7588578830894941
    assert "10.793984603138597 m short" in verdict.line(row)
    assert m.read(m.OUT / "review.json")["verdict"] == verdict.line(row)


def test_no_unverified_promotion():
    d = m.read(m.OUT / "review.json")
    prior = m.read(m.US / "site87/recovery.json")
    assert len(d["rows"]) == 5 and len(d["ledger"]) == 9
    assert set(d["ledger"]) == {i for x in d["rows"].values() for i in x["lots"]}
    flags = m.read(m.OUT / "screen.json")["ledger"]
    assert flags.keys() == d["ledger"].keys()
    assert {f["group"] for f in flags.values()} == {1}
    assert all(
        f["full_tuple_available"]
        and not f["exclude"]
        and not f["built"]
        and not f["high_value"]
        for f in flags.values()
    )
    assert d["grid"]["bounds"] == prior["source"]["bounds"] and not d["grid"]["missing"]
    assert len(d["identity"]) == 4 and all(
        f["valid"] and not f["different"] and f["resolution_m"] == 1
        for f in d["identity"]
    )
    for i, x in d["rows"].items():
        assert set(x["lots"]) == set(prior["parent"]["lots"]) | {i}
        old = prior["additions"]["+".join(sorted(x["lots"]))]
        assert (
            all(
                old["fit"][key] == x["fit"][key]
                for key in ("n", "stations", "r2", "floor_m", "status")
            )
            and old["vertical_m"] == x["comparison_m"]
        )
        assert x["easement"]["easement_label"] == "near_total"
        assert x["native_replay"] and not x["claim"] and not x["promote"]
        a = x["measurement"]
        assert a["cat_clear"] and a["return_line_clear"] and a["steep_max_run_m"] == 150
        assert a["return_m"] == 175.6771240234375 and a["vertical_m"] == (
            190.1518161781114 if i == "25059905101010000" else 206.01996404958322
        )
        lots = [d["ledger"][j] for j in x["lots"]]
        assert all(live.v.a.m.permitted(l) for l in lots)
        assert (
            live.gate.decision(
                m.b.raw_inputs(a),
                x["fit"],
                native_verified=True,
                lots=lots,
                cat_clear=True,
                descent_clear=True,
                land="unresolved",
            )
            == x["status"]
            == "steep terrain review"
        )
        assert (
            "lead"
            not in (m.US / "discretion-mt" / f"FSE-19-{i}.md").read_text().lower()
        )
    for path in m.OUT.glob("*.json"):
        safe(m.read(path))
    log = m.read(m.OUT / "disk.json")
    assert all(
        t["minimum_free"] >= 6 * 2**30 and 0 <= t["meter_bytes"] <= 2**31
        for t in log["runs"].values()
    )
    gaps = m.read(m.OUT / "gaps.json")
    assert gaps["refetch"]["status"] == 404 and len(gaps["windows"]) == 12
    assert (
        len(gaps["grids"]) == 10
        and len({tuple(sorted(t["lots"])) for t in gaps["grids"].values()}) == 9
    )
    assert all(
        t["missing"] and t["decision"] == "pending_lidar_final"
        for t in gaps["grids"].values()
    )
    # #697 added only the dossier navigation. Pin its exact bytes.
    page = "docs/snowrecon_us/site87/index.html"
    assert Path(page).read_bytes() == subprocess.check_output(
        ["git", "show", "0cd42ba69:" + page]
    )
    assert not subprocess.check_output(
        [
            "git",
            "diff",
            "--name-only",
            "2baa96f64",
            "--",
            "docs/snowrecon_us/site87",
            ":(exclude)" + page,
            "scripts/snowrecon_search_gate2.py",
            "scripts/snowrecon_us_gates.py",
            "data/snowrecon_us_lidar_claims.json",
        ]
    )


def test_inventory():
    rows = m.read(m.OUT / "windows.json")
    assert len(rows) == 2787
    assert Counter(x["status"] for x in rows.values()) == {
        "full scan": 1703,
        "upper-terrain exclusion": 1072,
        "pending": 12,
    }
    omitted = [x for x in rows.values() if x["source"] == "prior scope omission"]
    assert len(omitted) == 62 and sum(x["within_5m"] for x in omitted) == 41
    assert sum(x["kept"] for x in omitted) == 11954
    assert {k for k, x in rows.items() if x["source"] == "site87"} == set(
        m.read(m.US / "site87/gaps.json")["windows"]
    )
    for x in rows.values():
        if x["status"] == "pending":
            assert x["counties"] and x["mt_core_m2"] > 0 and x["missing_buffer_tiles"]
            assert x["within_5m"] == (x["pad_usfs_blm_gap_m"] <= 5)


def test_screen_before_native():
    import pytest

    screen = m.read(m.OUT / "screen.json")
    first = next(iter(screen["ledger"].values()))
    for field, value in [
        ("group", 2),
        ("exclude", True),
        ("full_tuple_available", False),
    ]:
        with patch.dict(first, {field: value}), patch.object(
            live, "setup"
        ), patch.object(live, "combine", return_value=screen), patch.object(
            m.b, "window"
        ) as window:
            with pytest.raises(AssertionError):
                live.native()
            window.assert_not_called()
    assert verdict.git(
        "rev-parse", "0105f964:scripts/snowrecon_search_gate2.py"
    ).decode().strip() == live.idaho.blob(live.gate.__file__)


def test_ranked_paths():
    import gzip

    with gzip.open(m.OUT / "paths.jsonl.gz") as fh:
        paths = [json.loads(line) for line in fh]
    assert len(paths) == 11954
    assert [x["rank_m"] for x in paths] == sorted(
        (x["rank_m"] for x in paths), reverse=True
    )
    safe(paths)
    checks = m.read(m.OUT / "intersections.json")
    assert len(checks) == 124
    assert set(checks) == {x["id"] for x in paths if x["triage"] == "parcel query"}
    assert all("parcels" in x for x in checks.values())


def test_regional_decisions():
    d = m.read(m.OUT / "regional.json")
    assert len(d["roots"]) == 42 and len(d["ledger"]) == len(d["checks"]) == 71
    assert all(t["neighbours"] for t in d["ledger"].values())
    rows = list(d["layouts"].values())
    assert len(rows) == len({tuple(sorted(x["lots"])) for x in rows}) == 127
    assert Counter(x["decision"] for x in rows) == {
        "boundary review": 5,
        "no_R0_floor": 119,
        "floor_near_miss": 3,
    }
    assert not d["grids"]
    for x in rows:
        assert (
            len(x["lots"]) <= 3
            and len({d["ledger"][i]["block"] for i in x["objects"]}) == 1
        )
        if x["fit"]["status"] == "qualified":
            assert not all(
                live.v.a.m.permitted(d["ledger"][i]["sources"]) for i in x["objects"]
            )
    page = (m.OUT / "index.html").read_text()
    assert all(
        i in page for i, t in d["checks"].items() if t["built"] or t["high_value"]
    )
    for f in [
        *m.OUT.glob("*.md"),
        *m.OUT.glob("*.html"),
        *(m.US / "discretion-mt").glob("FSE-19-*.md"),
    ]:
        safe(f.read_text())
