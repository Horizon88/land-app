from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r155 import verify, inp, read


def test_reconciliation():
    verify(read(inp.R155))


@pytest.mark.parametrize("change", [
    lambda d: d["archives"]["blocks"].popitem(),
    lambda d: d["archives"]["inventory"]["01459-4500-2026.zip"]["copies"][0].update(matched=True),
    lambda d: d["lane8"]["intersection"].append("collision"),
    lambda d: d["results"]["H9898"]["missingPixels"].popitem(),
    lambda d: d["replayed"].append("T211"),
    lambda d: d["results"]["H7767"]["samples"][0].update(lineVoid=0),
    lambda d: d["closed"].update(H1946=80),
    lambda d: d["cards"][0]["travel"].popitem(),
    lambda d: d["cards"][0]["road"].update(exact=False),
    lambda d: d["cards"][0].update(outcome="pass"),
])
def test_rejects_drift(change):
    data = read(inp.R155)
    change(data)
    with pytest.raises(AssertionError):
        verify(data)
