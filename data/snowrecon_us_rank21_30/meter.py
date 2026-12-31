import requests, subprocess, threading
from pathlib import Path

WORK = Path(".west/d52")
WORK.mkdir(parents=True, exist_ok=True)
ROOT = WORK
GET = requests.get
LOCK = threading.Lock()
BLOCKED = set()


def guarded(url, **kwargs):
    free = (
        int(
            subprocess.check_output(["df", "-k", "."], text=True)
            .splitlines()[-1]
            .split()[3]
        )
        * 1024
    )
    if free < 5 * 2**30:
        raise RuntimeError("disk guard")
    if url in BLOCKED:
        raise requests.HTTPError("blocked")
    kwargs["stream"] = True
    with GET(url, **kwargs) as r:
        if r.status_code in (401, 403):
            BLOCKED.add(url)
        body = bytearray()
        for chunk in r.iter_content(65536):
            with LOCK:
                meter = WORK / "bytes"
                total = (int(meter.read_text()) if meter.exists() else 0) + len(chunk)
                if (
                    total
                    + sum(
                        int(p.read_text())
                        for p in [
                            ROOT / "bytes",
                            ROOT / "dd/bytes",
                            ROOT / "land/bytes",
                            ROOT / "or/bytes",
                        ]
                        if p != meter and p.exists()
                    )
                    >= 2**31
                ):
                    raise RuntimeError("meter")
                meter.write_text(str(total))
            body.extend(chunk)
        r._content = bytes(body)
        r._content_consumed = True
        return r
