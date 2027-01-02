"""Serial, bounded public reads. The marker and paths stay outside all shared stores."""

from pathlib import Path
import datetime, subprocess, json, shutil, time, threading, requests
from urllib.parse import urlsplit

D = Path("data/ut118")
W = Path(".west/ut118-scratch")
shared = [Path(".west") / k for k in ("ut71", "ut72", "close66", "d74", "nv90")] + [
    Path.home() / ".cache/snowrecon"
]
marker = ".lane-UsaD118"


def load(k):
    return json.loads((D / (k + ".json")).read_text())


def save(k, v):
    (D / (k + ".json")).write_text(
        json.dumps(v, allow_nan=False, separators=(",", ":")) + "\n"
    )


def stamp():
    return dict(
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        free_kib=int(
            subprocess.check_output(["df", "-k", "/"]).splitlines()[-1].split()[3]
        ),
    )


def validate(root, protected):
    root = Path(root)
    if (
        root.is_symlink()
        or not (root / marker).is_file()
        or (root / marker).is_symlink()
    ):
        raise ValueError("unmarked")
    for p in protected:
        if (
            root.resolve() == p.resolve()
            or p.resolve() in root.resolve().parents
            or root.resolve() in p.resolve().parents
        ):
            raise ValueError("shared")
    paths = list(root.rglob("*"))
    if any(x.is_symlink() or root.resolve() not in x.resolve().parents for x in paths):
        raise ValueError("outside")
    return paths


def cleanup(stage):
    a = stamp()
    if not W.exists():
        W.mkdir()
        (W / marker).touch()
    paths = validate(W, shared)
    size = sum(x.stat().st_blocks * 512 for x in paths if x.is_file())
    shutil.rmtree(W)
    book = load("disk")
    book["cleanup"].append(
        dict(
            stage=stage,
            before=a,
            after=stamp(),
            files=len(paths),
            allocated_bytes_removed=size,
        )
    )
    save("disk", book)
    if stage != "end":
        W.mkdir()
        (W / marker).touch()


lock = threading.Lock()


def get(url, **kw):
    with lock:
        book = load("disk")
        host = urlsplit(url).hostname
        tile = "Range" in kw.get("headers", {})
        kind = "native" if tile else "metadata"
        if "arcgis.com" in host:
            time.sleep(2)
        limit = int(0.3 * 2**30) - book["bytes"]
        if not tile:
            limit = min(limit, 1000000)
        rec = dict(host=host, kind=kind, bytes=0, status="queued_disk", **stamp())
        book["requests"].append(rec)
        try:
            if rec["free_kib"] < (7 if tile else 6) * 2**20 or limit < 1:
                raise RuntimeError("queued_disk")
            rec["status"] = "network error"
            with requests.get(
                url, stream=True, timeout=40, allow_redirects=False, **kw
            ) as r:
                rec["status"] = r.status_code
                r.raise_for_status()
                if r.is_redirect:
                    raise ValueError("redirect")
                if tile and r.status_code != 206:
                    raise ValueError("range")
                buf = r.raw.read(limit, decode_content=True)
                rec["bytes"] = len(buf)
                if len(buf) >= limit:
                    raise ValueError("byte limit")
                r._content = buf
                r._content_consumed = True
                return r
        finally:
            book["bytes"] += rec["bytes"]
            save("disk", book)


if __name__ == "__main__":
    assert not (D / "disk.json").exists()
    save(
        "disk",
        dict(
            shared=[
                ".west/" + p.name if p.parent == Path(".west") else "~/.cache/snowrecon"
                for p in shared
            ],
            cleanup=[],
            requests=[],
            bytes=0,
        ),
    )
    cleanup("start")
