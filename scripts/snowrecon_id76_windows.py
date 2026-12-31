"""Disjoint continuations of the #573 window ledger. One transfer meter per batch."""

import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import lru_cache
from unittest.mock import patch

import rasterio as rio
import requests
from snowrecon_id74 import transform
from snowrecon_id76 import BASE, OUT, W, a, m, pinned_module, read, save, sh

PRIORITY = [
    "n45w115 n45w116 n46w116 n46w117",
    "n45w114 n45w113 n44w114 n44w115",
    "n45w117 n44w116 n44w117 n45w118",
    "n47w117 n47w118 n48w118 n49w118",
    "n50w118 n50w117 n50w116 n48w115",
    "n44w113 n44w112 n44w111 n45w111",
    "n47w116 n46w118",
]


def get_tile(k):
    dest = a.tile(k)
    if dest.exists():
        return
    m.u.disk_sample()
    url = m.edge.mt.AWS + k + "/" + dest.name
    h = requests.head(url, timeout=45)
    h.raise_for_status()
    size = int(h.headers["Content-Length"])
    if a.n.guard() < 5 * 2**30 + size:
        raise RuntimeError("disk guard")
    if size + int((W / "bytes").read_text()) > 2**31:
        raise RuntimeError("run budget")
    tmp = dest.with_suffix(".part")
    tmp.touch()

    def part(i):
        end = min(i + 8 * 2**20, size)
        mark = W / f"{k}-{i}.done"
        if mark.exists():
            return
        a.n.guard()
        a.n.locked_reserve(end - i)
        with requests.get(
            url,
            headers={"Range": f"bytes={i}-{end - 1}", "If-Match": h.headers["ETag"]},
            stream=True,
            timeout=90,
        ) as r:
            r.raise_for_status()
            assert (
                r.status_code == 206
                and r.headers["Content-Range"] == f"bytes {i}-{end - 1}/{size}"
            )
            with tmp.open("r+b") as f:
                f.seek(i)
                for chunk in r.iter_content(65536):
                    f.write(chunk)
                assert f.tell() == end
        mark.touch()

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(part, range(0, size, 8 * 2**20)))
    with rio.open(tmp) as src:
        assert src.tags(ns="IMAGE_STRUCTURE")["LAYOUT"] == "COG"
    tmp.rename(dest)
    save(W / (k + ".meta"), {"url": url, "bytes": size, "etag": h.headers["ETag"]})
    print(k, size, flush=True)


@lru_cache(None)
def state():
    p = transform(m.edge.xy, sh.union_all(list(m.counties().values())))
    sh.prepare(p)
    return p


def scan(b):
    src = a.pathfile(b)
    if src.with_suffix(".max").exists():
        return
    a.scan(b)
    a.reduce_paths(b)
    d = read(src.with_suffix(".max"))
    # Never clip the graph. Assign each terminal only after tracing the full path.
    inside = []
    outside = []
    for row in d["maxima"]:
        xy = a.point(b, row[-1])
        (inside if sh.contains_xy(state(), *xy) else outside).append(row)
    d.update(maxima=inside, outside=outside)
    save(src.with_suffix(".max"), d)
    src.unlink()


def batch(index):
    pinned_module()
    m.init()
    assert read(OUT / "calibration.json")["ranking"][-1]["land"] == a.gate.EXCLUDED
    original = read(BASE / "coverage.json")["windows"]
    boxes = [
        {k: b[k] for k in ("x", "y", "hint", "tiles")}
        for b in original
        if "missing" in b
    ]
    assert len(boxes) == 772
    if not (W / "region").exists():
        with patch.object(a, "OUT", W):
            a.schedule()
    if not (W / "run").exists():
        (W / "run").write_text(str(index))
    assert int((W / "run").read_text()) == index
    done = {
        (r["x"], r["y"]) for p in OUT.glob("batch*.json") for r in read(p)["windows"]
    }
    errors = {}
    with ProcessPoolExecutor(3) as pool:
        jobs = {}

        def submit():
            for b in boxes:
                k = b["x"], b["y"]
                if k in done or k in jobs:
                    continue
                if all(a.tile(t).exists() for t in b["tiles"]):
                    jobs[k] = pool.submit(scan, b)

        submit()
        for k in PRIORITY[index].split():
            try:
                get_tile(k)
            except m.SOURCE_ERRORS as e:
                errors[k] = str(e)[:120]
                print(k, errors[k], flush=True)
            submit()
        for i, job in enumerate(jobs.values()):
            job.result()
            if i % 10 == 0:
                print(i, len(jobs), flush=True)
    selected = [b for b in boxes if (b["x"], b["y"]) in jobs]
    save(W / "boxes", selected)
    a.upper_checks()
    a.traces()
    rows = read(W / "coverage")
    for r in rows:
        d = read(a.pathfile(r).with_suffix(".max"))
        r.update(id_bottoms=len(d["maxima"]), other_bottoms=len(d["outside"]))
    lines = []
    for b, start, end, r in read(W / "shortlist"):
        xy = read(a.pathfile(b).with_suffix(".lines"))[str(start)]
        lines.append(
            {
                "type": "Feature",
                "properties": r,
                "geometry": sh.geometry.mapping(
                    transform(m.edge.ll, sh.LineString(xy))
                ),
            }
        )
    m.u.disk_sample()
    log = [
        int(line.split()[3]) * 1024
        for line in (W / "disk").read_text().splitlines()
        if line.startswith("/")
    ]
    used = int((W / "bytes").read_text())
    assert min(log) >= 5 * 2**30 and used <= 2**31
    save(
        OUT / f"batch{index}.json",
        {
            "windows": rows,
            "errors": errors,
            "tiles": [
                read(W / (k + ".meta"))
                for k in PRIORITY[index].split()
                if (W / (k + ".meta")).exists()
            ],
            "shortlist": lines,
            "screen": read(W / "checks"),
            "bytes": used,
            "free_bytes": log,
        },
    )
    print("batch", index, len(rows), used, flush=True)
    done.update(jobs)
    needed = {k for b in boxes if (b["x"], b["y"]) not in done for k in b["tiles"]}
    for p in W.glob("USGS_13_*.tif"):
        if p.stem[8:] not in needed:
            p.unlink()
    for pattern in ["*.max", "*.upper", "*.lines", "*.done", "*.part"]:
        for p in W.glob(pattern):
            p.unlink()
    for name in ["run", "disk", "bytes"]:
        (W / name).unlink()


if __name__ == "__main__":
    for i in map(int, sys.argv[1:]):
        batch(i)
