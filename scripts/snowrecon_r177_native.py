"""Replay frozen permitted terrain and road inputs in completion batches."""

from snowrecon_r174_native import *
from snowrecon_r177_plan import read as ledger, write as record
from snowrecon_r177_fetch import D
import multiprocessing as mp
from snowrecon_r176 import roles


def receipts(batch):
    out = {}
    for x in ledger("r177_plan")["queue"]:
        if x["batch"] > batch:
            continue
        k = x["key"]
        stem = k.replace("/", "-")
        r = json.loads((D / (stem + ".json")).read_bytes())
        assert r["key"] == k
        if r["http"] == 200:
            assert m.digest(D / (stem + ".png")) == r["sha256"]
        out[k] = r
    return out


def init(batch):
    plan = ledger("r177_plan")
    logs = receipts(batch)
    pins = ledger("r174_ledger")["pins"]
    pins.update({x["key"]: x["sha256"] for x in data("r176")["log"]})
    pins.update({k: r["sha256"] for k, r in logs.items() if r.get("pixels")})
    save("nativePins", pins)
    setup()
    f.prepare()
    base = m.load

    @lru_cache(96)
    def frozen(x, y, z):
        if not pins.get(f"{z}/{x}/{y}"):
            return None
        return base(x, y, z)

    m.load = m.lidar.load = frozen
    f.window.cache_clear()
    assert hashlib.sha256(f.a.tobytes()).hexdigest() == ledger("r176_plan")["tupleSHA"]
    assert b.ids == data("r174_census")["ids"]
    jobs = [j for x in plan["queue"] if x["batch"] == batch for j in x["sets"]]
    if batch == 4:
        jobs += plan["gaps"]
    return jobs, logs


def bounds(batch):
    jobs, logs = init(batch)
    idx = sorted({i for j in jobs for i in f.members(j)})
    native = {i: b.native(i) for i in idx}
    partial = {k for k, r in logs.items() if r["status"] != "complete"}
    result = {}
    for j in jobs:
        ix = f.members(j)
        rs = [native[i] for i in ix]
        affected = any(partial.intersection(b.keys[i]) for i in ix)
        gap = any(r.get("haloVoid", 0) or "lo" not in r for r in rs)
        rel = max((v["hi"] for v in rs if "hi" in v), default=0) - min(
            (v["lo"] for v in rs if "lo" in v), default=0
        )
        low = min(
            (i for i in ix if "lowest" in native[i]),
            key=lambda i: native[i]["lowest"]["z"],
            default=None,
        )
        status = (
            "partial"
            if affected
            else "native gaps" if gap else "relief" if rel < 140 else "fit"
        )
        result[j] = dict(status=status, relief=rel, lowest=low)
    save("bounds" + str(batch), (native, result))
    print(
        batch,
        Counter(x["status"] for x in result.values()),
        Counter((r["status"], r["match"]) for r in logs.values()),
        flush=True,
    )


def gap(j):
    t = f.measure(j)
    assert not t["validLines"], "run full station replay"
    t["roles"] = roles(j, t["closest"])
    src = m.lidar.surface(geo(f.shape(j)), masks=True)
    t.update(share=src[2], inside=int(src[-2].sum()), void=int(src[-1].sum()))
    return t


def gaps(batch):
    init(batch)
    jobs = ledger("r177_plan")["gaps"]
    with mp.get_context("fork").Pool(3) as pool:
        out = dict(zip(jobs, pool.imap(gap, jobs, chunksize=4)))
        save("gap177", out)
        print(Counter(x["stage"] for x in out.values()))


def trial(j):
    # A witness may end only the lift stage. The all-stations ceiling must
    # independently rule out every return or we require full enumeration.
    import snowrecon_r174_witness as w

    t = w.witness(j) if len(w.anchors) else f.measure(j)
    if t["validLines"] and not t.get("witnessOnly"):
        w.anchors = np.unique(
            np.array([x["line"] for x in t["validLines"][:12]]).reshape(-1, 2), axis=0
        )
    line = next((x for x in t["validLines"] if x["gain"] >= 80), t["closest"])
    t.update(lines=len(t.pop("validLines")), best=line, roles=roles(j, line))
    t.pop("closest")
    return t


def chunk(js):
    import snowrecon_r174_witness as w

    w.anchors = []
    return {j: trial(j) for j in js}


def sweep(batch):
    import snowrecon_r174_witness as w

    w.anchors = []
    init(batch)
    _, result = load("bounds" + str(batch))
    todo = sorted(j for j, x in result.items() if x["status"] == "fit")
    print("search", len(todo), flush=True)
    with mp.get_context("fork").Pool(4) as pool:
        for i in range(0, len(todo), 250):
            k = "search%d_%d" % (batch, i)
            if not (T / k).exists():
                js = todo[i : i + 250]
                out = {
                    j: v
                    for group in pool.map(
                        chunk,
                        [js[u : u + 25] for u in range(0, len(js), 25)],
                        chunksize=1,
                    )
                    for j, v in group.items()
                }
                save(k, out)
                print(i, Counter(x["stage"] for x in out.values()), flush=True)


def inherited():
    init(4)
    old = set(ledger("r177_plan")["gaps"])
    todo = sorted(
        j
        for batch in range(1, 5)
        for j, x in load("bounds" + str(batch))[1].items()
        if x["status"] == "native gaps" and j not in old
    )
    print("additional inherited gaps", len(todo), flush=True)
    with mp.get_context("fork").Pool(3) as pool:
        for i in range(0, len(todo), 500):
            js = todo[i : i + 500]
            k = "held%d" % i
            if (T / k).exists():
                continue
            out = dict(zip(js, pool.imap(f.measure, js, chunksize=15)))
            save(k, out)
            print(i, Counter(v["stage"] for v in out.values()), flush=True)


if __name__ == "__main__":
    globals()[sys.argv[1]](*map(int, sys.argv[2:]))
