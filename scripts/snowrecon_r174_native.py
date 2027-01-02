"""Cached-only bounds, ordered lift search and void-safe CR-B replay."""

import sys


def no_network(event, args):
    if event in ("socket.connect", "socket.getaddrinfo"):
        raise RuntimeError("offline")


sys.addaudithook(no_network)
from snowrecon_r174 import *
from snowrecon_r172 import tile as primary, decode_gsi, Image
from functools import lru_cache
import snowrecon_r167_fit as f
from snowrecon_r167_fit import b
from snowrecon_r162 import views
from snowrecon_r151_report import travel
from scipy.spatial.distance import pdist
import base64, zlib


@lru_cache(1)
def tile(z, x, y):
    a, h = primary(z, x, y)
    primary.cache_clear()
    if h:
        return a, h
    for path in sorted(Path("/tmp/bst125/dem").glob(f"*/17-{x}-{y}.png")):
        if path.stat().st_size:
            with Image.open(path) as im:
                assert im.size == (256, 256)
                return decode_gsi(np.asarray(im.convert("RGB"))), m.digest(path)
    return None, None


def packed(a):
    return base64.b64encode(zlib.compress(a.tobytes())).decode()


def setup():
    b.setup()
    f.a = np.memmap(T / "sets.bin", "<u2", "r").reshape(-1, 5)
    f.files.clear()

    def cached(x, y, z):
        assert z == 17
        if f"17/{x}/{y}" not in pins:
            return None
        a, h = tile(z, x, y)
        if h:
            assert pins[f"17/{x}/{y}"] == h
        return a

    m.load = m.lidar.load = cached
    global pins
    pins = load("nativePins")
    f.files.update({k: True for k, v in pins.items() if v})


def bounds():
    # Run 167 area, inset rectangle, G02-12 and raw native halo bounds.
    b.first()
    b.setup()
    global pins
    pins = {}
    for key in sorted(set(k for row in b.keys.values() for k in row)):
        z, x, y = map(int, key.split("/"))
        _, pins[key] = tile(z, x, y)
    save("nativePins", pins)
    setup()
    native = {str(i): b.native(i) for i in b.keys}
    (T / "native167").write_text(json.dumps(native))
    state = np.fromfile(T / "initial", "u1")
    lo = np.full(len(b.ids) + 1, np.inf)
    hi = -lo.copy()
    gap = np.zeros(len(lo), bool)
    missing = gap.copy()
    for k, v in native.items():
        i = int(k) + 1
        missing[i] = "missing" in v
        gap[i] = v.get("haloVoid", 0) > 0 or "lo" not in v
        if "lo" in v:
            lo[i] = v["lo"]
            hi[i] = v["hi"]
    ix = np.flatnonzero(state == 4)
    a = f.a[ix]
    relief = hi[a].max(1) - lo[a].min(1)
    state[ix] = np.where(
        missing[a].any(1), 4, np.where(gap[a].any(1), 5, np.where(relief < 140, 6, 7))
    )
    state.tofile(T / "state")
    print(
        "states",
        np.bincount(state),
        "pins",
        len(pins),
        "missing",
        sum(not v for v in pins.values()),
        flush=True,
    )


def order():
    setup()
    f.prepare()
    state = f.initial
    todo = np.flatnonzero(state >= 5)
    ranked = []
    screen = {}
    for j in todo:
        members = f.members(j)
        rows = [f.rows[str(i)] for i in members]
        hi = max((v["hi"] for v in rows if "hi" in v), default=-np.inf)
        lo = min((v["lo"] for v in rows if "lo" in v), default=np.inf)
        if hi - lo < 140:
            continue
        stage, v = f.screen(j)
        screen[int(j)] = [stage, v]
        if stage != "fit":
            continue
        choices = [i for i in members if "lowest" in f.rows[str(i)]]
        if not choices:
            continue
        i = min(choices, key=lambda i: f.rows[str(i)]["lowest"]["z"])
        ranked.append((int(j), i, hi - lo, v, len(members)))
    print(
        "screen",
        Counter(x[0] for x in screen.values()),
        "ranked",
        len(ranked),
        flush=True,
    )
    indices = sorted({i for j, i, *_ in ranked})
    points = [
        dict(point=f.rows[str(i)]["lowest"]["point"], lo=f.rows[str(i)]["lowest"]["z"])
        for i in indices
    ]
    views(points)
    by = dict(zip(indices, points))

    def key(row):
        j, i, h, span, n = row
        x = by[i]
        km = min(m.belt.distances(sh.Point(x["point"])).values())
        return (
            int(km // 10),
            not x["view"]["clear"],
            -h,
            not 15 <= np.degrees(np.arctan2(h, span)) <= 25,
            n,
            j,
        )

    save("rank", (screen, sorted(ranked, key=key), by))


def sweep():
    setup()
    f.prepare()
    screen, ranked, by = load("rank")
    import multiprocessing as mp

    trials = {}
    assert len(ranked) <= 60000
    todo = [r[0] for r in ranked[:5000]]
    with mp.get_context("fork").Pool(4) as pool:
        for start in range(0, len(todo), 250):
            path = "lift" + str(start)
            if not (T / path).exists():
                batch = todo[start : start + 250]
                save(path, dict(zip(batch, pool.imap(f.measure, batch, chunksize=10))))
            trials.update(load(path))
            print(len(trials), Counter(v["stage"] for v in trials.values()), flush=True)
    otaru(trials)


def otaru(trials=None):
    setup()
    f.prepare()
    if trials is None:
        trials = {}
    ranked = load("rank")[1]
    for j, *_ in ranked:
        if f.b.p[f.members(j)[0]].centroid.x > 500000 and j not in trials:
            trials[j] = f.measure(j)
    save(
        "otaru",
        {k: v for k, v in trials.items() if f.b.p[f.members(k)[0]].centroid.x > 500000},
    )


if __name__ == "__main__":
    globals()[sys.argv[1]]()
