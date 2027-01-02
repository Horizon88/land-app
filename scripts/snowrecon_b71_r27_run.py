"""Continue only unmeasured 425be3bb rows, using the same pinned native grids."""

import snowrecon_b71_r24_measure as measure27
from snowrecon_b71_r24_measure import *
from snowrecon_b71_r27_scope import D, P
from snowrecon_b71_r26_scope import doc as lane

K = "15225"
CAP = 80000


def order27(c, a, native):
    status = np.frombuffer(gzip.decompress(Path(P24 + "_ledger.bin.gz").read_bytes()), "u1")
    prior = json.load(gzip.open("docs/snowrecon_b71_r25_search.json.gz"))
    recent = json.load(gzip.open("docs/snowrecon_b71_r26_census.json.gz"))["queue"]
    seen = {bytes.fromhex(x["shape"]) for x in recent.values()}
    rows = np.flatnonzero(status == 7)
    rows = rows[~np.isin(rows, list(map(int, prior)))]
    t = c["towns"][K]
    assert (
        len(rows) == 859064 and rows.min() >= t["start"] and rows.max() < t["start"] + sum(t["counts"])
    )
    assert not a["prior"][rows].any() and not any(a[i]["hash"].tobytes() in seen for i in rows)
    d = native["lots"][K]
    lo = np.full(len(t["ids"]) + 1, np.inf)
    hi = -lo
    z = lo.copy()
    good = np.zeros(len(lo), bool)
    gap = good.copy()
    for i, r in d.items():
        i = int(i)
        gap[i] = bool(r.get("void") or any(not native["pins"][u] for u in r["keys"]))
        if "lo" in r:
            lo[i], hi[i] = r["lo"], r["hi"]
        if "lowest" in r:
            z[i] = r["lowest"]["z"]
            good[i] = r["lowest"]["live"] == "pass"
    g = a["idx"][rows]
    relief = hi[g].max(1) - lo[g].min(1)
    assert np.isfinite(relief).all() and np.all((relief >= 140) | gap[g].any(1))
    assert good[g[np.arange(len(g)), z[g].argmin(1)]].all()
    b = np.array(native["bounds"][K])[:, 1:]
    low = np.vstack(([np.inf, np.inf], b[:, :2]))[g].min(1)
    high = np.vstack(([-np.inf, -np.inf], b[:, 2:]))[g].max(1)
    span = np.linalg.norm(np.maximum(0, high - low - 20), axis=1)
    angle = np.degrees(np.arctan2(relief, span))
    return rows[np.lexsort((rows, (g > 0).sum(1), ~((angle >= 15) & (angle <= 25)), -relief))]


def prepare():
    setup24()
    m.shape22 = ret.shape22 = rep.shape22 = shape24
    c, a = data24()
    assert hashfile(FILE) == c["groups"]
    t = c["towns"][K]
    roads24(t)
    lots24(K)
    native = json.load(gzip.open(P24 + "_native.json.gz"))
    measure27.tiles = {t["ids"][int(i) - 1]: x["keys"] for i, x in native["lots"][K].items()}
    return c, a, native


def job(i):
    r = groups[i]
    return int(i), K, [ids[j - 1] for j in r["idx"] if j], r["hash"].tobytes().hex()


def trial(i):
    arg = job(i)
    p = shape24(K, arg[2])
    span = m.span(p)
    if span < 300:
        return int(i), dict(reason="inset span", span=span, margin=300 - span)
    with patch.object(measure27, "shape24", lambda k, g: p), patch.object(m, "span", lambda geom: span):
        j, r = measure27.run24(arg)
    r["span"] = span
    return j, r


def run():
    global groups, ids
    c, groups, native = prepare()
    ids = c["towns"][K]["ids"]
    order = order27(c, groups, native)
    print("ranked", len(order), flush=True)
    order.astype("<u4").tofile(D / "order")
    f = D / "trials"
    done = dict(map(json.loads, f.open())) if f.exists() else {}
    used = sum(r["reason"] != "inset span" for r in done.values())
    start = len(done)
    counts = Counter(r["reason"] for r in done.values())
    assert set(done) == set(order[:start])
    with mp.get_context("fork").Pool(5) as pool, f.open("a") as out:
        while used < CAP and start < len(order):
            todo = order[start : start + min(5000, CAP - used)]
            for i, r in pool.imap(trial, todo, chunksize=35):
                print(json.dumps([i, r]), file=out)
                used += r["reason"] != "inset span"
                counts[r["reason"]] += 1
            out.flush()
            start += len(todo)
            print(start, used, counts, flush=True)


if __name__ == "__main__":
    run()
