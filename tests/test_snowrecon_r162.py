import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r162 import LEDGER, inp, read, verify


def test_rebuild_all_groups_and_prevent_silent_trim_loss():
    d, a = read(inp.R162), read(LEDGER)
    verify(d, a)
    k = next(k for k in a["graph"]["ids"] if a["evidence"][k].get("lost"))
    del a["graph"]["membership"][k]
    with pytest.raises(AssertionError):
        verify(d, a)


def test_double_miss_cannot_be_return_discretion():
    d, a = read(inp.R162), read(LEDGER)
    winner = max(
        (t for t in a["trials"].values() if t["status"] == "return"),
        key=lambda t: t["return"]["median"],
    )
    assert winner["return"]["median"] == 131.8811949543267
    assert winner["vertical"]["p25"][0] == 131.59810954623418
    winner["status"] = "discretion"
    with pytest.raises(AssertionError):
        verify(d, a)
