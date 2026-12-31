"""Phase 0 must be reproducible from the checkout alone."""

from datetime import datetime, timedelta
import json
from pathlib import Path
import sys
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_reopen as r


def test_product_and_nested_injection(monkeypatch):
    r.public_check()
    data = r.read(r.QUEUE)
    data["resources"]["06201"]["owner"] = None
    original = Path.read_bytes
    monkeypatch.setattr(
        Path, "read_bytes", lambda path: r.encode(data) if path == r.ROOT / r.QUEUE else original(path)
    )
    with pytest.raises(ValueError, match="unexpected reopening data"):
        r.public_check()


def test_archive_coverage():
    queue = r.read(r.QUEUE)
    rows, resources = queue["entries"], queue["resources"]
    assert (len(rows), len(resources)) == (49, 29)
    assert {code for code, v in resources.items() if v["url"]} == {"06201", "04324", "07210", "20201"}
    assert {row["code"] for row in rows if row["reason"] == "failed_lookup"} == set(
        r.product("retry")["archives"]
    )
    assert {row["site"] for row in rows if row["reason"] == "local_xml_missing"} == {
        "HON-007",
        "HON-018",
    }
    assert (
        next(row for row in rows if row.get("site") == "HON-018" and "missing" in row)["first_stop"]
        == "status_exclusion"
    )
    for code, entry in resources.items():
        assert entry["entries"] == [
            i for i, row in enumerate(rows) if code in row.get("missing", [row["code"]])
        ]
        if entry["url"]:
            assert {k: entry[k] for k in ("url", "sha256", "bytes")} in r.read(entry["manifest"])
        else:
            assert entry["action"] == "resolve_after_reopen"
            assert entry["previous_query"].startswith(r.API + "?")


def test_no_promotion():
    data = r.inputs.cached_payload(r.OUT)
    assert data["phase"] == 0
    assert all(data[k] == [] for k in ("tiers", "fetches", "probes", "calibration", "funnels"))
    census = data["census"]
    assert sum(census["totals"].values()) == 57673
    assert {x["prefecture"] for x in census["searches"]} == {"15", "21", "02", "03", "05", "06", "20"}
    assert all(x["terms"] == r.TERMS and x["status"] == "pending" for x in census["searches"])


def test_probe(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    clock = Mock(wraps=datetime)
    monkeypatch.setattr(r, "datetime", clock)
    get = Mock(side_effect=[(503, False), (200, False), (200, True)])
    monkeypatch.setattr(r, "request", get)
    for seconds, count in [(-1, 0), (0, 1), (21599, 1), (21600, 2), (43200, 3), (64800, 3)]:
        clock.now.return_value = r.START + timedelta(seconds=seconds)
        r.probe()
        assert get.call_count == count
    events = [json.loads(line) for line in next(tmp_path.rglob("probes.jsonl")).read_text().splitlines()]
    assert [(e["status"], e["ready"]) for e in events if e["event"] == "response"] == [
        (503, False),
        (200, False),
        (200, True),
    ]


def test_html_is_not_reopening(monkeypatch):
    response = Mock(status_code=200)
    response.json.side_effect = ValueError
    get = Mock(return_value=response)
    monkeypatch.setattr("requests.get", get)
    assert r.request() == (200, False)
    get.assert_called_once_with(r.API + "?rows=0", timeout=20, allow_redirects=False)
    response.json.side_effect = None
    response.json.return_value = {"success": True, "result": {"results": []}}
    assert r.request() == (200, True)
