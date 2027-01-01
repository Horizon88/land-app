import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r163 import DETAIL, LEDGER, read, inp, verify, keys


def test_native_reconciliation():
    verify(read(inp.R163), read(DETAIL), read(LEDGER))


def test_no_repeat_of_empty_retries():
    d, c, a = read(inp.R163), read(DETAIL), read(LEDGER)
    d["requests"][0]["key"] = a["holds"]["plan"]["retry"][0]
    c["requests"] = d["requests"]
    with pytest.raises(AssertionError):
        keys(d, c, a)
