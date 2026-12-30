"""Offline verdict fixtures and complete, privacy-safe report reconciliation."""

import json
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_lead_verdicts as v

packet = json.loads((v.ROOT / v.OUT).read_text())
rows = packet["sites"]
sites = {s["id"]: s for s in rows}
full = dict(
    lidar="confirmed",
    floor_verified=True,
    legal="public_plus_recorded_row",
    winter="seasonal_closure",
    easement_pct=0,
    listing_checked=True,
    title_checked=True,
    travel_km={"strip": 1},
)


def test_rule_priority():
    assert v.decide(full)[0] == "fully_evidenced_lead"
    for key in full:
        partial = full.copy()
        del partial[key]
        assert v.decide(partial)[0] == "lead_with_open_items"
    for change in (
        dict(lidar="fails_on_lidar"),
        dict(floor_withdrawn=True),
        dict(easement_pct=100, terms="published_prohibition", unencumbered_pass=False),
    ):
        assert v.decide(dict(full, **change))[0] == "reject"
    assert (
        v.decide(dict(full, lidar="fails_on_lidar", passing_improvement=True))[0]
        == "lead_with_open_items"
    )
    assert v.decide(dict(full, lidar="pending_lidar", state="WA", floor_withdrawn=True))[:2] == (
        "lead_with_open_items",
        "lidar_unavailable",
    )
    assert v.decide(dict(full, easement_pct=100, terms="unknown"))[0] == "lead_with_open_items"
    steep = dict(full, lidar="confirmed_with_steep_review")
    assert v.decide(steep)[0] == "lead_with_open_items"
    assert v.decide(dict(steep, both_clear=True))[0] == "fully_evidenced_lead"
    assert v.decide(dict(full, shadow_only=True))[0] == "lead_with_open_items"


def test_inventory_and_privacy():
    assert len(rows) == len(sites)
    assert set(v.TOP) <= sites.keys()
    assert json.loads((v.ROOT / (v.US + "access-rights.json")).read_text()).keys() <= sites.keys()
    for s in rows:
        assert s["verdict"] == v.decide(s)[0]
        assert s["sources"] and set(s["sources"].values()) <= set(packet["inputs"].values())
        assert s["owner_type"] in v.TYPES | {"unknown"}
        assert "tier" not in s and "passed" not in s
        assert len(s["travel_km"]) == 7
        assert all(p in s["sources"] for p in s["drafts"])
    assert sites[v.TOP[0]]["return_margin_m"] == -0.98046875
    assert len(sites[v.TOP[-1]]["pending_layouts"]) == 3
    assert all(sites[k]["reason"] == "lidar_unavailable" for k in v.TOP[-2:])
    for p in (v.OUT, v.TABLE, v.LINES):
        assert not re.search(
            r'(?i)"(?:owner|holder|ownername|mailing|address|contact|name|owner_1)"|@',
            (v.ROOT / p).read_text(),
        )


def test_snapshot_replay():
    # Cards and rendering can be checked in a shallow checkout without other PRs.
    assert v.render(rows) == {p: (v.ROOT / p).read_text() for p in (v.OUT, v.TABLE, v.LINES)}
    assert (
        len([line for line in (v.ROOT / v.TABLE).read_text().splitlines() if line.startswith("| ")])
        == len(rows) + 2
    )
    if all(
        subprocess.run(
            ["git", "cat-file", "-e", rev + "^{commit}"], cwd=v.ROOT, stderr=subprocess.DEVNULL
        ).returncode
        == 0
        for rev in v.PINS.values()
    ):
        assert v.build() == rows
        for row in rows:
            for path, rev in row["sources"].items():
                assert path in v.files(next(key for key, sha in v.PINS.items() if sha == rev))
