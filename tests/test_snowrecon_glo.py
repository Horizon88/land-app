"""Reconcile the frozen GLO extract without a portal session or personal data."""

import hashlib
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_glo as glo
    import snowrecon_sale_title as title


def test_public_metadata_only():
    cases = glo.snapshot()["cases"]
    assert len(cases) == 115
    for serial, x in cases.items():
        assert re.fullmatch(r"[A-Z]+ +\d+(?: +\d+)?", serial)
        assert set(x) == set(
            "status id acc number date authority federal mineral cancelled sections total".split()
        )
        assert (
            x["status"] == "record"
            and x["id"].isdigit()
            and (x["number"].isdigit() or x["number"] == "-----")
        )
        assert re.fullmatch(r"SER-(?:[A-Z]+ )?\d+(?: \d+)?|STA-[A-Z]+\d+__\.\d+", x["acc"])
        assert x["authority"] == "April 24, 1820: Sale-Cash Entry (3 Stat. 566)"
        assert x["federal"] in ("Yes", "No") and x["mineral"] in ("Yes", "No") and x["cancelled"] == "No"
        assert int(x["total"]) == len(x["sections"]) > 0
        for pm, t, r, s in x["sections"]:
            assert (
                pm in glo.MERIDIANS and re.fullmatch(r"\d{4}[NS]", t) and re.fullmatch(r"\d{4}[EW]", r)
            )
            assert s.isdigit()


def test_replay_every_layout_and_preserve_other_evidence():
    seen = set()
    lots = set()
    layouts = set()
    stable = {}
    cards = title.read(title.CARDS)
    table = (title.DATA / "sites.md").read_text()
    for key in title.read(title.DATA / "sites.json"):
        doc = title.read(title.DD / (key + ".title.json"))
        assert title.line(doc) == cards[key]
        rows = doc["title_history"]["lots"]
        assert glo.column(rows) in next(
            row for row in table.splitlines() if row.startswith("| [" + key + "]")
        )
        for x in rows:
            if glo.candidates(x):
                layouts.add(key)
                lots.add(x["lot"])
                seen.update(glo.candidates(x))
                saved = x["patents"]
                x["patents"] = saved["legacy"]
                glo.enrich(x)
                assert x["patents"] == saved
                assert all(
                    r["url"].startswith(glo.PORTAL + "#/searchresults?documentid=")
                    for r in saved["records"]
                )
            x.pop("patents")
        doc.pop("subsurface")
        doc["title_history"].pop("plss_followup", None)
        stable[key] = doc
    assert (len(lots), len(layouts)) == (31, 33)
    assert seen == set(glo.snapshot()["cases"])
    # Parent #386, excluding patent blocks and subsequent mineral review
    assert (
        hashlib.sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest()
        == "bbeccb3047ef0689e4a441d9f207b38920b2bd6a7939617335fcd87c172704ed"
    )


def test_serial_and_number_alone_are_insufficient():
    serial = "MTBOZ 0002099"
    record = glo.snapshot()["cases"][serial]
    div = dict(
        plssid="MT200080S0060E0",
        meridian="20",
        township="0080S",
        range="0060E",
        section="04",
        division_type="SN",
    )

    def result(ref="416982", d=div, r=record):
        return glo.reconcile(serial, ref, [d], r, "2026-12-30")["status"]

    assert result() == "section match"
    assert result(ref=None) == "reference mismatch"
    assert result(r=dict(record, total="3")) == "incomplete description"
    assert result(r=dict(record, cancelled="Yes")) == "cancellation review"
    assert result(r=dict(status="HTTP 401")) == "HTTP 401"
    for field, value in [
        ("section", "05"),
        ("meridian", "08"),
        ("township", "0082S"),
        ("range", "0060W"),
        ("plssid", "ID080080S0060E0"),
    ]:
        assert result(d=dict(div, **{field: value})) == "different section"
