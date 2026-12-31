"""Read-only audit checks with no local parcel data or network requirement."""

import hashlib
import json
import re
from unittest.mock import patch

from west_audit_snapshot import audit_bytes

from scripts import snowrecon_loss_audit as audit

DATA = json.loads(audit.OUT.with_suffix(".json").read_bytes())
ROWS = DATA["windows"]


def test_scope_and_unchanged_inputs():
    assert {w["deck"] for w in ROWS} == set(audit.PRS)
    assert len({(w["deck"], w["window"]) for w in ROWS}) == len(ROWS)
    for w in ROWS:
        assert w["state"] in ("ID", "OR", "WA", "OR/WA", "WY", "UT", "NV")
        assert set(w["loss"]) == set(audit.CAUSES)
        assert all({"parcels", "acres"} <= v.keys() for v in w["loss"].values())
        assert all(f in DATA["source_sha256"] for f in w["source"] + w.get("masks", []))
        for missed in w.get("close_calls", []):
            assert 0 < missed["shortfall_m"] == 150 - missed["value_m"] <= 5
    assert all(
        hashlib.sha256(audit_bytes(audit.ROOT / f)).hexdigest() == digest
        for f, digest in DATA["source_sha256"].items()
    )
    assert DATA["disk"]["download_bytes"] == 0


def test_no_personal_fields_or_live_decisions():
    def inspect(v):
        if isinstance(v, list):
            for a in v:
                inspect(a)
        if isinstance(v, dict):
            for key, value in v.items():
                if key == "owner_check":
                    assert value == "not_allowed"
                elif key == "same_owner_split":
                    assert value == audit.NA
                else:
                    assert not re.search(
                        r"owner|mail|situs|deed|lastsell|locationad|legal|address|registry|^(tier|passed)$",
                        key,
                        re.I,
                    )
                inspect(value)

    inspect(DATA)
    for file in audit.OUT.parent.glob(audit.OUT.name + ".*"):
        text = (
            file.read_text()
            .replace('"owner_check"', "")
            .replace('"same_owner_split"', "")
        )
        assert not re.search(
            r"owner|mail|situs|deed|lastsell|locationad|legal", text, re.I
        )


def test_steep_requires_both_lines_and_both_clearances():
    gates = dict(
        steep=False,
        transport=True,
        road=True,
        intermediate=True,
        capacity=True,
        floor=True,
    )
    line = [[0, 0], [1, 1]]
    assert audit.rule3(gates, line, line, 0, 0) == "pass"
    for values in [
        (None, line, 0, 0),
        (line, None, 0, 0),
        (line, [[0, 0], [0, 0]], 0, 0),
        ([[None, None], [1, 2]], line, 0, 0),
        (line, line, None, 0),
        (line, line, 0, None),
        (line, line, 0, 1),
        (line, line, 1, 0),
    ]:
        assert audit.rule3(gates, *values) != "pass"
    assert audit.rule3(dict(gates, capacity=None), line, line, 0, 0) == "review"
    assert audit.rule3(dict(gates, road=False), line, line, 0, 0) == "still_fail (road)"
    assert all(
        v["under_standing_rules"] != "pass"
        for w in ROWS
        for v in w.get("steep_rows", [])
    )


def test_narrow_strip_needs_positive_private_evidence():
    assert audit.rule4(5, True) == "pass"
    for width, private in [(5.000001, True), (5, None), (1, False), (None, True)]:
        assert audit.rule4(width, private) != "pass"
    assert all(
        p["width_m"] == audit.NA and p["under_standing_rules"] == "review"
        for w in ROWS
        for p in w.get("overlap_rows", [])
    )


def test_top_15_replay_without_local_cache_or_network():
    with patch.object(audit, "wa_cache"), patch(
        "socket.socket.connect", side_effect=AssertionError
    ):
        top = audit.build()
    assert json.loads(json.dumps(top)) == DATA["top_15"]
    assert len(top) == 15
    seen = set()
    for n, r in enumerate(top, 1):
        assert n == r["rank"] and 1 <= len(r["seeds"]) <= 3
        keys = {(r["county"], r["state"], k) for k in r["seeds"]}
        assert not seen & keys
        seen.update(keys)
        w = audit.WINDOWS[r["deck"], r["window"]]
        assert r["review_acres"] > 0
        assert (
            r["masked_review_acres"] == audit.NA
            or 0 <= r["masked_review_acres"] <= r["review_acres"] + 1e-6
        )
        assert (
            w.get("area_cap_options") or w.get("cap_neighbors") or w.get("steep_rows")
        )


def test_options_are_excluded_layouts_not_new_sites():
    for w in ROWS:
        if "area_cap_options" in w:
            options = w["area_cap_options"]
            assert len(options) <= w["reported"]["relief_options"]
            assert all(
                2 <= len(r["lots"]) <= 3 and r["m2"] > 2000000 and r["shared_m"] >= 20
                for r in options
            )
            assert (
                len(set().union(*(r["lots"] for r in options)))
                == w["loss"]["cap"]["parcels"]
            )
        for n in w.get("cap_neighbors", []):
            assert (
                n["shared_m"] >= 20
                and n["limit"] in (5, 8)
                and n["layout"] in w["at_cap"]
            )
