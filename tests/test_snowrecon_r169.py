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


@pytest.mark.parametrize(
    "field", ["location", "contentLength", "redirectClass", "redirectTarget"]
)
def test_missing_redirect_evidence(field):
    d = read(inp.R169)
    x = d["rows"][-1]
    del (x if field == "redirectTarget" else x["attempts"][0])[field]
    with pytest.raises(AssertionError):
        verify(d)


@pytest.mark.parametrize(
    "status,target,kind",
    [
        (301, "../next.zip", "same host/new path"),
        (302, "/ckan/user/login?next=/file", "sign-in/auth path"),
        (303, "/sign-in", "sign-in/auth path"),
        (307, "//other.example/files.zip", "different host"),
        (308, None, "unknown"),
    ],
)
def test_redirect_headers_offline(monkeypatch, status, target, kind):
    p = fetch.pins()[0]
    headers = Message()
    headers["Content-Length"] = "0"
    if target:
        headers["Location"] = target
    calls = []

    class Offline:
        def open(self, url, timeout):
            calls.append(url)
            raise HTTPError(url, status, "redirect", headers, io.BytesIO(b""))

    monkeypatch.setattr(fetch, "build_opener", lambda handler: Offline())
    result, _ = fetch.request(p)
    assert calls == [p["url"]]
    assert result["location"] == target and result["contentLength"] == "0"
    assert result["redirectClass"] == kind
