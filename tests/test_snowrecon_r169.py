from pathlib import Path
import sys, io
from email.message import Message
from urllib.error import HTTPError
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_snowrecon_r169 import verify, read, inp
import snowrecon_r169_fetch as fetch


def test_receipts():
    verify(read(inp.R169))


@pytest.mark.parametrize(
    "field,value",
    [
        ("bytes", 5),
        ("http", 200),
        ("free", 0),
        ("start", "2027-01-01T14:47:14.870+00:00"),
    ],
)
def test_reject_changed_receipt(field, value):
    d = read(inp.R169)
    d["rows"][1]["attempts"][0][field] = value
    with pytest.raises(AssertionError):
        verify(d)


@pytest.mark.parametrize("status", [302, 403])
def test_http_stops(monkeypatch, status):
    p = fetch.pins()[0]
    calls = []

    class Offline:
        def open(self, url, timeout):
            calls.append(url)
            raise HTTPError(url, status, "stop", Message(), io.BytesIO(b""))

    monkeypatch.setattr(fetch, "build_opener", lambda handler: Offline())
    assert (
        fetch.NoRedirect().redirect_request(None, None, None, None, None, None) is None
    )
    result, reason = fetch.request(p)
    assert result["http"] == status and reason == "HTTP error or redirect"
    assert calls == [p["url"]]
