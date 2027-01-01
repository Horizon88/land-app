"""One-off public source check. No redirect, authentication or automatic invocation."""

import datetime, hashlib, io, json, os, shutil, subprocess, time, zipfile, http.client
from pathlib import Path
from urllib.request import build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from snowrecon_r168_recover import read, targets, persist

ORDER = "scripts/snowrecon_r169_targets.json"


def pins():
    frozen = read(ORDER)
    original = read("scripts/snowrecon_moj2026.json")
    source = targets()
    rows = sorted(
        read("docs/snowrecon_r168.json")["rows"],
        key=lambda x: (
            not x["file"].startswith("01397"),
            -x["liveHa"],
            x["band"],
            x["file"],
        ),
    )
    assert len(frozen) == len(source) == 10
    assert [p["url"].split("/")[-1] for p in frozen] == [x["file"] for x in rows]
    for p in frozen:
        name = p["url"].split("/")[-1]
        assert p in original and p["url"].startswith("https://www.geospatial.jp/")
        assert (p["bytes"], p["sha256"]) == (
            source[name]["size"],
            source[name]["sha256"],
        )
    return frozen


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="milliseconds"
    )


def request(pin):
    try:
        response = build_opener(NoRedirect).open(pin["url"], timeout=90)
    except HTTPError as e:
        response = e
    with response:
        status = response.code
        mime = response.headers.get_content_type()
        raw = response.read()
        result = dict(
            http=status,
            mime=mime,
            bytes=len(raw),
            sha256=hashlib.sha256(raw).hexdigest(),
        )
        if status != 200:
            return result, "HTTP error or redirect"
        if "html" in mime or raw.lstrip().startswith(b"<"):
            return result, "HTML response"
        if not zipfile.is_zipfile(io.BytesIO(raw)):
            return result, "not a ZIP"
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if z.testzip() or not z.namelist():
                return result, "invalid ZIP"
        if result["bytes"] != pin["bytes"] or result["sha256"] != pin["sha256"]:
            result["lastModified"] = response.headers.get("Last-Modified")
            return result, "changed ZIP pending version verification"
        return result, raw


def run():
    os.umask(0o077)
    root = Path(os.environ["SNOWRECON_SCRATCH"])
    assert not root.resolve().is_relative_to(Path.cwd().resolve())
    cache = Path.home() / ".cache" / "snowrecon" / "moj"
    for pin in pins():
        name = pin["url"].split("/")[-1]
        receipt = root / (name[:5] + ".json")
        if receipt.exists():
            continue
        attempts = []
        for n in range(2):
            if any(root.glob("01???.json")) or n:
                time.sleep(5.1)
            subprocess.run(["df", "-h", "/"], check=True)
            free = shutil.disk_usage("/").free
            if free < 5 * 2**30 + pin["bytes"]:
                raise RuntimeError("disk floor")
            row = dict(start=now(), free=free)
            attempts.append(row)
            try:
                meta, out = request(pin)
                row.update(meta, end=now())
                break
            except (
                URLError,
                TimeoutError,
                ConnectionError,
                http.client.HTTPException,
            ) as exc:
                row.update(
                    end=now(),
                    http=None,
                    bytes=None,
                    sha256=None,
                    error=type(exc).__name__,
                )
                out = "transport error"
        state = "unavailable"
        if isinstance(out, bytes):
            import tempfile

            with tempfile.TemporaryDirectory(dir=root) as folder:
                path = Path(folder) / name
                path.write_bytes(out)
                persist(path, dict(size=pin["bytes"], sha256=pin["sha256"]), cache)
            state = "matched"
            out = "verified ZIP"
        record = dict(file=name, status=state, reason=out, attempts=attempts)
        with receipt.open("x") as f:
            json.dump(record, f)
        print(name, row["http"], row["bytes"], out, flush=True)


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--fetch-once"]:
        run()
