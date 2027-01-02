"""US v21.18 metadata reader. No raw responses written to disk."""

import datetime as dt
import json
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests

W = Path("/tmp/sra118-usac")
BASE = "https://elko-search.gsacorp.io"
UA = "SnowRecon/1.0 (public land research; limited metadata and parcel checks)"


def free():
    return (
        int(
            subprocess.check_output(["df", "-k", "/"], text=True)
            .splitlines()[-1]
            .split()[3]
        )
        * 1024
    )


def clean(p):
    if (
        W.is_symlink()
        or not (W / ".lane-usac").is_file()
        or (W / ".lane-usac").is_symlink()
        or p.is_symlink()
        or W.resolve() not in p.resolve().parents
        or p.name == ".lane-usac"
    ):
        raise ValueError("unsafe path")
    before = free()
    if p.exists():
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()
    after = free()
    return {"before": before, "after": after, "bytes_freed": max(0, after - before)}


def save(p, x):
    p.write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n")


def read(p):
    return json.loads(Path(p).read_bytes())


def history():
    return read(W / "log") if (W / "log").exists() else []


def fetch(key, url, params=None, pace=0, attempts=1):
    h = history()
    prev = [v for v in h if v["key"] == key]
    if len(prev) >= attempts or (prev and prev[-1]["http"] not in (504, "timeout")):
        raise RuntimeError("already checked " + key)
    host = urlsplit(url).netloc
    earlier = [r for r in h if r["host"] == host]
    if pace and earlier:
        time.sleep(max(0, pace + 0.1 - (time.time() - earlier[-1]["epoch"])))
    f = free()
    if f < 6 * 2**30 or sum(i["bytes"] for i in h) + 8000000 > int(0.3 * 2**30):
        raise RuntimeError("paused")
    r = {
        "key": key,
        "host": host,
        "epoch": time.time(),
        "utc": dt.datetime.now(dt.timezone.utc).isoformat(),  # noqa: UP017
        "free": f,
        "bytes": 0,
        "http": "unknown",
    }
    h.append(r)
    save(W / "log", h)
    try:
        with requests.get(
            url,
            params=params,
            headers={"User-Agent": UA},
            stream=True,
            allow_redirects=False,
            timeout=30,
        ) as res:
            r["http"] = res.status_code
            buf = res.raw.read(8000000, decode_content=True)
            r["bytes"] = len(buf)
            return r["http"], buf
    except requests.Timeout:
        r["http"] = "timeout"
    except requests.RequestException:
        r["http"] = "network error"
    finally:
        save(W / "log", h)
    return r["http"], b""


def metadata(key, url, params=None):
    for _ in range(2):
        status, b = fetch(key, url, params, attempts=2)
        if status not in (504, "timeout"):
            break
    return b if status == 200 else None


def gnis():
    import csv
    import io
    import zipfile

    for state in ["MT", "ID", "WY", "WA", "UT", "NV"]:
        p = W / state
        if p.exists():
            continue
        url = f"https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames/DomesticNames_{state}_Text.zip"
        b = metadata("GNIS " + state, url)
        if not b:
            continue
        z = zipfile.ZipFile(io.BytesIO(b))
        rows = csv.DictReader(
            io.TextIOWrapper(z.open(f"Text/DomesticNames_{state}.txt"), "utf-8-sig"),
            delimiter="|",
        )
        out = [
            [
                r["feature_id"],
                r["feature_name"],
                float(r["prim_long_dec"]),
                float(r["prim_lat_dec"]),
            ]
            for r in rows
            if r["feature_class"] == "Summit"
            and r["prim_lat_dec"]
            and r["prim_long_dec"]
        ]
        save(p, out)
        print(state, len(out), flush=True)


def elko_allowed(log, terms_verified, delay=10):
    if not terms_verified or len(log) >= 200:
        return False
    if any(r["http"] != 200 or r.get("captcha") or r.get("login") for r in log):
        return False
    return not log or time.time() - log[-1]["epoch"] >= max(10, delay)


def same_record(a, b):
    return bool(a[0] and a[1] and all(a[1]) and a == b)
