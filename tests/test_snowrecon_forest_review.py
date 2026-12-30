import json, sys, socket, urllib.request
from pathlib import Path
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_forest_review as run
import check_snowrecon_forest_review as check


def test_published():
    with run.offline():
        check.check()


@pytest.mark.parametrize(
    "width,expected", [(5.00, "sliver_review"), (5.01, "forest_review")]
)
def test_width(width, expected):
    assert run.category(width) == expected


def test_alignment():
    lot = sh.box(0, 0, 100, 100)
    assert run.flag(sh.box(1, 2, 2, 95), lot.boundary, 3) == "likely_misregistration"
    assert run.flag(sh.box(1, 2, 6, 95), lot.boundary, 3) == "interior_designation"


def test_offline():
    with run.offline():
        with pytest.raises(RuntimeError):
            urllib.request.urlopen("https://example.invalid")
        with socket.socket() as sock, pytest.raises(ValueError, match="network denied"):
            sock.connect(("localhost", 0))


def test_register_schema():
    d = json.loads(run.REPORT.read_text())
    v = d["diagnostic"]["stats"]
    with pytest.raises(ValueError):
        check.forest_fields(dict(v, raw="redacted"))
    with pytest.raises(ValueError):
        check.forest_fields(dict(v, type_share={"text": 1}))


def test_tomamu():
    assert (
        run.tomamu()
        == run.b.read(run.inputs.HB035_TOMAMU)["blocks"][0]["getting_there_km"]
    )


def test_alternatives():
    a, b, c = json.loads(run.REPORT.read_text())["options"]
    assert len(a["lots"]) == 3 and a["relief_1a"] < 145 and a["gate"] == "return"
    assert (
        b["clear_m2"] == a["clear_m2"]
        and b["gate"] == "return"
        and b["graded_3m"] is None
    )
    assert c["review"] == "forest_review" and c["needs"] == ["return_graded"]


def test_existing_products_unchanged():
    paths = [
        run.ROOT / p
        for p in (
            run.inputs.CANDIDATE_BOOK,
            run.inputs.BOOK95,
            run.inputs.DECISIONS,
            run.inputs.HB035_TOMAMU,
            run.inputs.POLICY,
            "docs/snowrecon_story.json",
            "docs/snowrecon_day1.json",
            "scripts/snowrecon_day1.py",
            "scripts/snowrecon_moj2026.json",
            "scripts/snowrecon_site_rules_v3.json",
        )
        if (run.ROOT / p).is_file()
    ]
    paths.extend((run.ROOT / "data").glob("snowrecon_*.csv"))
    before = {p: run.view.digest(p) for p in paths}
    with run.offline():
        check.check()
    assert all(run.view.digest(p) == v for p, v in before.items())
