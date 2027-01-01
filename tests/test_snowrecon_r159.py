import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pytest
from check_snowrecon_r159 import read, inp, tiles, archives


def test_no_credit_at_cap():
    d = read(inp.R159)
    tiles(d)
    next(x for x in d["records"].values() if x["deferred"])[
        "outcome"
    ] = "held · unchanged"
    with pytest.raises(AssertionError):
        tiles(d)


def test_changed_tile_needs_replay():
    d = read(inp.R159)
    next(x for x in d["tiles"].values() if x["new"])["new"] = None
    with pytest.raises(AssertionError):
        tiles(d)


def test_unverified_archive_never_zero():
    d = read(inp.R159)
    archives(d)
    next(x for x in d["towns"].values() if not x["pinned"])["sliceHa"] = 0
    with pytest.raises(AssertionError):
        archives(d)
