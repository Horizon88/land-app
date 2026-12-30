import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_niseko_midlot as run
import check_snowrecon_niseko_midlot as check


@pytest.fixture
def report():
    return json.loads((run.ROOT / run.inputs.NISEKO_MIDLOT).read_bytes())


def test_replay(report):
    check.validate(report)
    kut, rank = report["seeds"]
    assert run.outcome(kut)[2]["shortfall_m"] == "0.2246264301034"
    assert run.vertical(rank) == max(map(run.vertical, report["variants"]))
    assert len({r["outline"] for r in report["variants"]}) == 25


def test_natural_and_graded_are_separate(report):
    row = report["seeds"][0]
    assert run.outcome(dict(row, graded_5m=145))[0] == "discretion"
    assert run.outcome(dict(row, graded_5m=144.9999))[0] == "return"
    assert run.outcome(dict(row, graded_3m=149))[0] == "return"
    assert run.outcome(dict(row, graded_5m=150))[0] == "pass"
    assert run.outcome(dict(row, median=150, p25=135))[1] == "natural"


@pytest.mark.parametrize("gate", ["steep", "road", "cat", "snow"])
def test_no_bypass(gate):
    row = dict(coverage_ratio=1, median=110, gate=gate)
    assert run.screen(row) == gate
    row.update(gate="return", median=109, graded_3m=120, graded_5m=119.999)
    assert run.screen(row) == "vertical"


def test_no_duplicate(report):
    report["variants"].append(report["variants"][0])
    with pytest.raises(ValueError, match="duplicate"):
        check.validate(report)


def test_deny_other_hosts_and_low_disk():
    with pytest.raises(ValueError):
        run.allowed("https://example.invalid/17/1/1.png")
    with patch.object(run.shutil, "disk_usage") as usage:
        usage.return_value.free = 4 * 1024**3
        with pytest.raises(ValueError):
            run.space()
