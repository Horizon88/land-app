"""Offline checks for AK-0b. No network access or station downloads."""

import hashlib
import json
import re
from datetime import date, timedelta
from unittest.mock import patch

from scripts import snowrecon_ak_snowfit2 as b


def season(days):
    first = date(2025, 7, 1)
    return (
        "fixture",
        1,
        {first + timedelta(days=i): 50 if i < days else 0 for i in range(365)},
    )


def test_acceptance_requires_covered_seasons_and_two_day_limit():
    a = season(120)
    assert b.comparison("fixture", a, season(118), None)["agrees"]
    assert not b.comparison("fixture", a, season(123), None)["agrees"]
    incomplete = season(120)
    incomplete[2].pop(date(2026, 4, 1))
    assert not b.comparison("fixture", a, incomplete, None)["agrees"]
    assert not b.comparison("fixture", incomplete, incomplete, None)["agrees"]
    assert not b.comparison("fixture", a, None, "curl_28")["agrees"]


def test_missing_or_failed_comparison_prevents_all_substitution():
    rows = [dict(id="joined", ghcn_id="paired"), dict(id="missing", ghcn_id=None)]
    with patch.object(b, "collect", side_effect=AssertionError):
        for checks in (
            [],
            [dict(id="joined", agrees=False)],
            [dict(id="other", agrees=True)],
        ):
            ok, table = b.fill(rows, checks)
            assert not ok and table[1]["source"] is None
    rows[1]["eligible"] = False
    with patch.object(b, "collect", return_value={"missing": (season(120), None)}):
        ok, table = b.fill(rows, [dict(id="joined", agrees=True)])
        assert ok and not table[1]["eligible"] and table[1]["complete"] == [2026]


def test_unavailable_is_not_agreement():
    d = json.loads(b.OUT.read_bytes())
    assert d["diagnostic"] and not d["equivalence"]["accepted"]
    paired = {s["id"] for s in d["stations"] if s["ghcn_id"]}
    checks = d["equivalence"]["comparisons"]
    assert len(paired) == len(checks) == 51
    assert {r["id"] for r in checks} == paired
    for c in checks:
        assert c["reasons"] == ["curl_28"] and not c["agrees"]
        assert set(b.YEARS) <= {w["end"] for w in c["years"]}
        assert all(w["abs_delta"] is None and w["awdb"] is None for w in c["years"])
    assert len(d["stations"]) == 78
    assert set(d["missing"]) == {r["id"] for r in d["stations"] if not r["eligible"]}
    assert sum(s["eligible"] for s in d["stations"]) == 37
    assert {s["source"] for s in d["stations"]} == {"ghcn", None}
    assert not re.search(
        "owner|assessor|mailing|situs|legal_description", b.OUT.read_text(), re.I
    )


def test_unchanged_verdict_and_shadow_isolation():
    d = json.loads(b.OUT.read_bytes())
    assert d["appendix"]["shadow_only"] is True
    assert d["before"] == d["after"]
    assert all(v["verdict"] == "not_validated" for v in d["after"].values())
    assert {k: v["qualifying"] for k, v in d["after"].items()} == dict(
        Southcentral=9, Chugach=0, Interior=0, Southeast=0
    )
    for option, regions in d["appendix"]["options"].items():
        for region, r in regions.items():
            if not r["applicable"]:
                assert option == "divide" and region in ("Interior", "Southeast")
                continue
            assert len(r["cells"]) == d["after"][region]["grid_points"]
            assert r["cells_qualifying"] == sum(
                v["supported"] for v in r["cells"].values()
            )
            assert r["controls_near_or_better"] == (
                None
                if option == "proximity"
                else sum(v["supported"] for v in r["controls"].values())
            )
            assert r["negatives_below"] == (
                None
                if option == "proximity"
                else sum(v["supported"] for v in r["negatives"].values())
            )


def test_baseline_evidence():
    d = json.loads(b.OUT.read_bytes())
    assert (
        d["baseline_sha256"]
        == "789ef8b62f99a87b6a2582f56afe2f3b0335f220c5eeef5dc99e643202435b8d"
    )
    path = b.ROOT / "data/snowrecon_us_ak_snowfit.json"
    if path.exists():
        from scripts import snowrecon_ak_snowfit as ak

        assert hashlib.sha256(path.read_bytes()).hexdigest() == d["baseline_sha256"]
        base = json.loads(path.read_bytes())
        inventory = {r["id"]: r for r in base["stations"]}
        replay = [{**inventory[r["id"]], **r} for r in d["stations"]]
        assert b.summary(ak, base, replay) == d["after"]
        for name, region in d["after"].items():
            original = base["regions"][name]
            assert region["verdict"] == original["verdict"]
            assert region["qualified_cells"] == [
                i for i, c in enumerate(original["cells"]) if c["floor_m"] is not None
            ]
            for key, row in region["controls"].items():
                assert all(base["controls"][key][k] == v for k, v in row.items())
            for key, row in region["negatives"].items():
                comparison = next(r for r in base["negatives"] if r["id"] == key)
                assert all(comparison[k] == v for k, v in row.items())


def test_lower_48_byte_identity():
    files = [
        b.ROOT / "data/snowrecon_us_calibration.json",
        *sorted((b.ROOT / "docs/snowrecon_us").glob("*/fits.json")),
    ]
    digest = hashlib.sha256()
    for f in files:
        digest.update(hashlib.sha256(f.read_bytes()).digest())
    assert (
        digest.hexdigest()
        == "386c3167dc0aa326af0fe2533118ad6408066c298fadfe5d0ebc7c992e46e68e"
    )
