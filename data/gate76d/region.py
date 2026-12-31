"""Process downloaded batches using the unmodified shared S2/S3 traversal."""

from batch import *

sys.path.insert(0, str(OLD))
import scan, complete, intersect
from shapely.geometry import LineString, mapping
from shapely.ops import transform
from multiprocessing import get_context


def process(path):
    scan.process(path)
    complete.complete(path)


def sweep(w):
    paths = [
        p for p in w.glob("locked-*.tif") if not p.with_suffix(".lines.gz").exists()
    ]
    with get_context("spawn").Pool(3) as pool:
        list(pool.imap_unordered(process, paths))


def queries(w):
    allpaths = []
    for p in sorted(w.glob("*.lines.gz")):
        tile = p.name.split(".")[0]
        for a in read(p):
            a.update(tile=tile, triage_only=True)
            allpaths.append(a)
    allpaths.sort(key=lambda a: -a["rank_m"])
    for a in [r for r in allpaths if "-AK-" not in r["tile"]][:40]:
        tile = a["tile"]
        s, x, y = tile.split("-")[1:]
        line = LineString(
            [
                (int(x) - 995 + (i % 1000) * 10, int(y) + 8995 - (i // 1000) * 10)
                for i in a["cells"]
            ]
        )
        geom = mapping(transform(win.project(win.CRS[s], 4326), line))
        p = w / (tile + ".summary")
        rec = read(p)
        if not any(
            v.get("line") == json.loads(json.dumps(geom)) for v in rec["probes"]
        ):
            rec["probes"].append(
                dict(line=geom, rank_m=a["rank_m"], upper=dict(keep=True), top40=True)
            )
            save(p, rec)
    intersect.WORK = w
    intersect.areas()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(intersect.hit, intersect.hits()))
    with gzip.GzipFile(str(D / (w.name + "-paths.jsonl.gz")), "wb", mtime=0) as f:
        for a in allpaths:
            f.write((json.dumps(a, separators=(",", ":")) + "\n").encode())


if __name__ == "__main__":
    w = setup(int(sys.argv[1]))
    sweep(w)
    if "query" in sys.argv:
        queries(w)
