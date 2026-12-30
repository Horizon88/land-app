"""Rule 6 is an opt-in comparison, with no changes to #395 or the parcel decks."""

import json, re, subprocess, sys
from pathlib import Path
from unittest.mock import patch
from copy import deepcopy

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_rule6 as m

packet = json.loads((m.ROOT / m.PACKET).read_bytes())
rows = packet["sites"]
sweet = next(r for r in rows if r["id"] == m.SWEET)


def test_unchecked_or_uncited():
    assert m.verdict(sweet) == m.OPEN
    assert m.verdict(sweet, True) == m.ALIGNED
    for field in m.FIELDS:
        x = deepcopy(sweet)
        x["checks"][field] = m.item(None)
        assert m.verdict(x, True) == m.OPEN
        x["checks"][field]["checked"] = True
        assert m.verdict(x, True) == m.OPEN
    assert not m.tried({"url": "https://example.org", "link_kind": "referral"})
    assert not m.tried({"draft": "never sent"})


def test_ineligible_and_reject():
    for change in [
        dict(neighbour_record=False),
        dict(floor_verified=False),
        dict(both_clear=False),
        dict(lidar="weakened"),
        dict(travel_km={}),
        dict(resort=None),
        dict(shadow_only=True),
    ]:
        assert m.verdict(dict(sweet, **change), True) == m.OPEN
    for change in [
        dict(floor_withdrawn=True),
        dict(lidar="fails_on_lidar"),
        dict(resort=m.CLUB),
        dict(terms="published_prohibition", easement_pct=100, unencumbered_pass=False),
    ]:
        for enabled in [False, True]:
            assert m.verdict(dict(sweet, **change), enabled) == "reject"
    full = dict(
        sweet,
        legal="public_road_all_the_way",
        winter="plowed",
        easement_pct=0,
        listing_checked=True,
        title_checked=True,
    )
    assert m.verdict(full, True) == m.verdict(full) == "fully_evidenced_lead"


def test_replay_and_privacy():
    prior = json.loads((m.ROOT / m.base.OUT).read_bytes())["sites"]
    assert [s["id"] for s in rows] == [s["id"] for s in prior]
    assert packet["inputs"] == m.PINS
    assert "const RULE6_ALIGNED = false;" in (m.ROOT / "docs/index.html").read_text()
    for old, s in zip(prior, rows):
        assert s["current"] == ("reject" if s["resort"] == m.CLUB else old["verdict"])
        assert s["lots"] == old["lots"]
        if s["aligned"] == m.ALIGNED:
            assert s["unknown"] and not s["missing"]
            for field in set(s["unknown"]) & set(m.FIELDS):
                assert s["checks"][field]["sources"]
        for mode in ("current", "aligned"):
            assert all(field in m.detail(s) for field in s["unknown"]) or s["resort"] == m.CLUB
    for path, text in m.render(rows).items():
        assert (m.ROOT / path).read_text() == text
        assert not re.search(
            r'(?i)"(owner|ownername|holder|grantee|claimant|mailing|address|contact|name|tier)"|@', text
        )
    if all(
        subprocess.run(
            ["git", "cat-file", "-e", sha + "^{commit}"], stderr=subprocess.DEVNULL
        ).returncode
        == 0
        for sha in m.PINS.values()
    ):
        assert m.build() == rows
