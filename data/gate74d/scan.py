"""Count S2 origins and examine high-drop representatives in the unclipped halo."""

from windows74 import *
from screen70 import records, prior
from scipy.spatial import cKDTree
from functools import lru_cache
import hashlib

CAL = read(OUT / "calibration.json")["corridor"]["calibration"]


@lru_cache(None)
def seeds(s):
    grid = load(D / "nodes.json.gz") if s == "UT" else read(OLD / (s + ".json"))
    fits = [v for v in grid["nodes"] if gate.floor_status(v) == "qualified"]
    return fits, cKDTree([[v["x"], v["y"]] for v in fits])


@lru_cache(None)
def holdings(s):
    if s == "UT":
        g = {k: sh.from_wkb(v) for k, v in load(WORK / "UT.geo.gz").items()}
    else:
        g = {}
        ids = prior(s)
        to_region = project(4326, CRS[s])
        for region in (windows() if s == "NV" else ["kenai", "anchorage", "matsu"]):
            for a, p in records(region):
                key = str(next(iter(a.values())))
                if key in ids:
                    continue
                g[key] = transform(to_region, p)
    return list(g), sh.STRtree(list(g.values()))


def process(path):
    s = path.name.split("-")[1]
    out = path.with_suffix(".summary")
    if out.exists():
        return
    fits, tree = seeds(s)
    with rasterio.open(path) as ds:
        t = ds.transform
        z = ds.read(1, masked=True).filled(np.nan).astype(float)
    ok = np.isfinite(z)
    core = ok[100:-100, 100:-100]
    if not ok.all():
        save(out, dict(status="incomplete halo", missing=int((~ok).sum())))
        return
    # Unique origins in the core, one maximum path per origin. Neighbours
    # beyond the core are still available to the full shared graph.
    high = np.zeros(z.shape, bool)
    for dy, dx in [(0, 1), (1, 0), (1, 1), (1, -1)]:
        h = z - np.roll(z, (-dy, -dx), (0, 1))
        angle = np.degrees(np.arctan(h / (t.a * math.hypot(dx, dy))))
        high |= (angle >= 15) & (angle <= 25)
        high |= np.roll((angle <= -15) & (angle >= -25), (dy, dx), (0, 1))
    count = int(high[100:-100, 100:-100].sum())
    kept = 0
    probes = {}
    for r in gate.paths(z, t, min_drop=150 / CAL["p90"]):
        top = r["cells"][0]
        y, x = divmod(top, z.shape[1])
        if not 100 <= x < 900 or not 100 <= y < 900:
            continue
        kept += 1
        # Rank the longest directed line per 4 km quadrant for S3.
        probes.setdefault(((x - 100) // 400, (y - 100) // 400), r)
    lines = []
    for r in probes.values():
        trace = gate.rt.coords(t, r["cells"], z.shape)
        _, idx = tree.query(trace[0])
        f = fits[idx]
        upper = gate.upper(z, t, r["cells"][0], f["floor_m"])
        rec = dict(
            drop_m=r["drop_m"],
            bottom_m=r["bottom_m"],
            top_m=r["top_m"],
            upper=upper,
            provisional_node=[f["x"], f["y"]],
            floor_m=f["floor_m"],
            **gate.shortlist(r["drop_m"], CAL)
        )
        if upper["keep"]:
            line = sh.LineString(trace)
            keys, land = holdings(s)
            rec["ledger_hits"] = sorted(
                keys[i] for i in land.query(line, predicate="intersects")
            )
            rec["line"] = sh.geometry.mapping(transform(project(CRS[s], 4326), line))
        lines.append(rec)
    save(
        out,
        dict(
            status="screened",
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            origins=count,
            kept=kept,
            probes=lines,
        ),
    )
    print(
        path.name,
        count,
        kept,
        len(lines),
        sum(v["upper"]["keep"] for v in lines),
        flush=True,
    )


if __name__ == "__main__":
    pinned()
    from multiprocessing import get_context

    paths = sorted(WORK.glob("locked-*.tif"), key=lambda p: p.stat().st_mtime)
    paths = [p for p in paths if not p.with_suffix(".summary").exists()]
    if len(sys.argv) > 1:
        paths = paths[: int(sys.argv[1])]
    with get_context("spawn").Pool(2) as pool:
        list(pool.imap_unordered(process, paths))
