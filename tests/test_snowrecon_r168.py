from pathlib import Path
import hashlib, sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r168 import verify, inp, read
from snowrecon_r168_recover import matches, persist


def test_exact_match_and_persistent_copy(tmp_path):
    data = b"local test content"
    file = tmp_path / "fixture.zip"
    file.write_bytes(data)
    pin = dict(size=len(data), sha256=hashlib.sha256(data).hexdigest())
    assert matches(file, file.name, pin)
    assert not matches(file, "other.zip", pin)
    assert not matches(file, file.name, dict(pin, size=len(data) + 1))
    cache = tmp_path / "cache"
    cache.mkdir()
    old = cache / file.name
    old.write_bytes(b"other shared file")
    saved = persist(file, pin, cache)
    assert old.read_bytes() == b"other shared file"
    file.write_bytes(data[::-1])
    assert not matches(file, file.name, pin)
    assert matches(saved, file.name, pin)


def test_recovery_report():
    verify(read(inp.R168))


@pytest.mark.parametrize(
    "field,value",
    [("liveHa", 0), ("sha256", ""), ("status", "recovered"), ("lot_count", 0)],
)
def test_unknown_stays_unknown(field, value):
    d = read(inp.R168)
    d["rows"][0][field] = value
    with pytest.raises(AssertionError):
        verify(d)
