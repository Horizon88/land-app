"""Explicit one-shot public probes. Private responses stay outside the checkout."""

import os, json, shutil, subprocess, time, zipfile, io, hashlib
from pathlib import Path
from urllib.request import build_opener
from urllib.error import HTTPError, URLError
from snowrecon_r169_fetch import NoRedirect, classify_redirect, now, pins, read
from snowrecon_doyu_watch import PAGE, url, maintenance

CAT = "https://www.geospatial.jp/ckan/api/3/action/package_search?q="
DISTRICTS = ["1991200", "1991300", "1991600", "1991900"]


def inspect(source, kind, key):
    root = Path(os.environ["SNOWRECON_SCRATCH"])
    assert not root.resolve().is_relative_to(Path.cwd().resolve())
    receipt = root / (kind + key + ".json")
    if receipt.exists():
        return read(receipt)
    subprocess.run(["df", "-h", "/"], check=True)
    free = shutil.disk_usage("/").free
    if free < 6 * 2**30:
        raise RuntimeError("disk guard")
    r = dict(
        url=source, free=free, start=now(), http=None, location=None, contentLength=None
    )
    with receipt.open("x") as f:
        try:
            try:
                response = build_opener(NoRedirect).open(source, timeout=40)
            except HTTPError as e:
                response = e
            with response:
                status = response.code
                loc = response.headers.get("Location")
                r.update(
                    http=status,
                    location=loc,
                    contentLength=response.headers.get("Content-Length"),
                    mime=response.headers.get_content_type(),
                )
                if 300 <= status < 400:
                    r.update(redirectClass=classify_redirect(source, loc))
                if status == 200:
                    raw = response.read(min(512 * 2**20, free - 5 * 2**30))
                    r.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
                    if kind == "page":
                        body = raw.decode("utf8", "replace")
                        r.update(
                            maintenance=maintenance(body), forestPage="道有林" in body
                        )
                    elif kind == "catalogue" and raw.lstrip().startswith(b"{"):
                        data = json.loads(raw)
                        r["matches"] = data.get("result", {}).get("count")
                        (root / (kind + key + ".private")).write_bytes(raw)
                    elif zipfile.is_zipfile(io.BytesIO(raw)):
                        with zipfile.ZipFile(io.BytesIO(raw)) as z:
                            if z.testzip() is None and z.namelist():
                                (root / (kind + key + ".zip")).write_bytes(raw)
                                r["zip"] = True
        except (URLError, OSError) as e:
            exc = getattr(e, "reason", e)
            r.update(error=type(exc).__name__, detail=str(exc))
        r["end"] = now()
        json.dump(r, f, ensure_ascii=False)
    print(
        kind,
        key,
        r["http"],
        r.get("error"),
        r.get("redirectClass"),
        r.get("maintenance"),
        flush=True,
    )
    return r


def route_a():
    for p in pins():
        key = p["url"].split("/")[-1][:5]
        root = Path(os.environ["SNOWRECON_SCRATCH"])
        if not (root / ("archive" + key + ".json")).exists() and any(
            root.glob("archive*.json")
        ):
            time.sleep(5.2)
        inspect(p["url"], "archive", key)


def catalogue():
    root = Path(os.environ["SNOWRECON_SCRATCH"])
    for p in pins():
        key = p["url"].split("/")[-1][:5]
        receipt = read(root / ("archive" + key + ".json"))
        if (
            receipt["http"] == 403
            or receipt.get("redirectClass") == "sign-in/auth path"
            or receipt.get("zip")
        ):
            continue
        if (
            receipt.get("location")
            and receipt["location"].split("?")[0].endswith(".zip")
            and receipt["redirectClass"] == "same host/new path"
        ):
            raise ValueError("check direct public candidate first")
        inspect(CAT + key, "catalogue", key)
        time.sleep(1)


def route_b():
    inspect(PAGE, "page", "DOP")
    for k in DISTRICTS:
        inspect(url(k), "district", k)


if __name__ == "__main__":
    import sys

    os.umask(0o077)
    {"--catalogue": catalogue, "--originals": route_a, "--forest": route_b}[
        sys.argv[1]
    ]()
