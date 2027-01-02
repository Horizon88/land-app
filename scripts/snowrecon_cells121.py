"""Reproduce the #672 high cell with archived height and forest-gap controls."""

from snowrecon_recovery121 import *
from snowrecon_eor_native120 import rio, np, requests, hashlib
import math


def fetch(url, a, b):
    assert url.startswith("https://prd-tnm.s3.amazonaws.com/") and "USGS_13_" in url
    p = D / "disk.json"
    log = read(p)
    guard = df()
    size = b - a + 1
    if (
        guard["free"] < 6 * 2**30
        or size + sum(x["bytes"] for x in log["requests"]) > 2**30
    ):
        raise RuntimeError("meter")
    if any(
        x.get("status") in (401, 403, 429)
        and x.get("host") == "prd-tnm.s3.amazonaws.com"
        for x in log["requests"]
    ):
        raise RuntimeError("held host")
    row = dict(
        guard,
        kind="3DEP high cell",
        bytes=0,
        url=url,
        host="prd-tnm.s3.amazonaws.com",
        span=[a, b],
    )
    log["requests"].append(row)
    try:
        with requests.get(
            url,
            headers={"Range": f"bytes={a}-{b}"},
            stream=True,
            allow_redirects=False,
            timeout=60,
        ) as res:
            row["status"] = res.status_code
            if res.status_code != 206:
                raise RuntimeError("range unavailable")
            assert res.headers["Content-Range"].startswith(f"bytes {a}-{b}/")
            buf = res.raw.read(size)
            row["bytes"] = len(buf)
            assert len(buf) == size
            row["sha256"] = hashlib.sha256(buf).hexdigest()
            return int(res.headers["Content-Range"].split("/")[-1]), buf
    finally:
        save(p, log)


def stage(oregon=False, unions=False):
    jobs = defaultdict(list)
    for c in targets():
        if oregon and c != "41023" or not oregon and c.isdigit():
            continue
        for k, v in read(W / ("cut" + c)).items():
            p = sh.from_wkb(v["shape"])
            if not p.area:
                continue
            b = transform(fs.ll, p.envelope.buffer(60)).bounds
            for i in range(math.floor(b[0]), math.ceil(b[2])):
                for j in range(math.floor(b[1]), math.ceil(b[3])):
                    jobs[f"n{j+1}w{-i}"].append(b)
    if unions:
        jobs.clear()
        shapes = read(W / "shapes")
        for r in read(W / "layouts"):
            if not r["added"]:
                continue
            p = sh.union_all([sh.from_wkb(shapes[k]) for k in r["lots"]])
            b = transform(fs.ll, p.envelope.buffer(180)).bounds
            for i in range(math.floor(b[0]), math.ceil(b[2])):
                for j in range(math.floor(b[1]), math.ceil(b[3])):
                    jobs[f"n{j+1}w{-i}"].append(b)
    for key, boxes in sorted(jobs.items()):
        url = se.scan.edge.mt.AWS + key + "/USGS_13_" + key + ".tif"
        path = W / (key + ".tif")
        if not unions and (W / (key + ".done")).exists():
            continue
        if not path.exists():
            size, buf = fetch(url, 0, 262143)
            with path.open("wb") as f:
                f.truncate(size)
                f.write(buf)
        spans = set()
        with rio.open(path) as ds:
            h, w = ds.block_shapes[0]
            for b in boxes:
                win = ds.window(*b)
                for i in range(
                    max(0, int(win.row_off // h)),
                    min(
                        math.ceil(ds.height / h),
                        math.ceil((win.row_off + win.height) / h),
                    ),
                ):
                    for j in range(
                        max(0, int(win.col_off // w)),
                        min(
                            math.ceil(ds.width / w),
                            math.ceil((win.col_off + win.width) / w),
                        ),
                    ):
                        a, n = [
                            int(ds.get_tag_item(f"BLOCK_{k}_{j}_{i}", "TIFF", 1))
                            for k in ["OFFSET", "SIZE"]
                        ]
                        spans.add((a, a + n - 1))
        covered = [
            x["span"]
            for x in read(D / "disk.json")["requests"]
            if x.get("url") == url and x.get("sha256")
        ]
        spans = {
            (a, b) for a, b in spans if not any(i <= a and j >= b for i, j in covered)
        }
        chunks = []
        for a, b in sorted(spans):
            if chunks and a - chunks[-1][1] < 32768 and b - chunks[-1][0] < 8000000:
                chunks[-1][1] = b
            else:
                chunks.append([a, b])
        print(key, len(chunks), sum(b - a + 1 for a, b in chunks), flush=True)
        for a, b in chunks:
            if any(
                x.get("url") == url and x.get("span") == [a, b] and x.get("sha256")
                for x in read(D / "disk.json")["requests"]
            ):
                continue
            _, buf = fetch(url, a, b)
            with path.open("r+b") as f:
                f.seek(a)
                f.write(buf)
        (W / (key + ".done")).touch()


def mosaic():
    paths = sorted(W.glob("n*.tif"))
    bounds = []
    for path in paths:
        with rio.open(path) as ds:
            bounds.append(sh.box(*ds.bounds))
    return paths, sh.STRtree(bounds)


def recover():
    se.W = W
    peaks = doc("se103/peaks")
    cells = {}
    from snowrecon_screen118 import e

    with patch.object(fs, "mosaics", return_value=mosaic()):
        for c in targets():
            if c.isdigit():
                continue
            for k, v in read(W / ("cut" + c)).items():
                old = peaks.get(k, {})
                if (old.get("fit") or {}).get("n") != 5:
                    continue
                p = sh.from_wkb(v["shape"])
                with patch.object(se.k.r.f, "fit", lambda pt: replay(pt.y, pt.x)):
                    a = se.highest(p)
                a["match"] = (
                    all(
                        abs(a.get(n, -999) - old[n]) < 1e-5
                        for n in ("high_m", "cell_gap_m", "center_gap_m")
                    )
                    and signature(a["fit"]) == signature(old["fit"])
                    and station_ids(a["fit"]) == station_ids(old["fit"])
                )
                cells[k] = a
            print(c, Counter(v["match"] for v in cells.values()), flush=True)
            save(W / "cells", cells)


if __name__ == "__main__":
    stage()
    recover()
