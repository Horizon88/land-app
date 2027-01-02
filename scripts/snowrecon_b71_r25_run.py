"""Use lane 24 shapes and the unmodified corridor pipeline."""

from snowrecon_b71_r25_queue import *
import snowrecon_b71_r23_exact as exact
import snowrecon_b71_r23_replay as replay
import snowrecon_b71_r20_queue as q20

R25 = CACHE / "hok-b71-r25"


def lookup(u):
    p = locate20(u)
    return p if p.exists() else R25 / p.name


def init25():
    setup24()
    m.shape22 = rep.shape22 = ret.shape22 = exact.polygon = replay.polygon = shape24
    for module in (m, ret, exact):
        module.locate20 = lookup
    v.h.location = q20.parent.locate = n.native.locate = lookup


def job(x):
    return x["k"], x["group"], x["shape"]


def search(arg):
    j, x = arg
    h, r = m.run(job(x))
    return j, r


def run():
    init25()
    q = read(D25 / "queue")
    c = json.load(gzip.open(META))
    for k in ["15226", "20583"]:
        roads24(c["towns"][k])
        lots24(k)
        f = D25 / ("out" + k)
        rows = dict(map(json.loads, f.open())) if f.exists() else {}
        todo = [
            (j, x)
            for j, x in q.items()
            if x["k"] == k and j not in rows and (not x["missing"] or (D25 / "acquired").exists())
        ]
        counts = Counter(r["reason"] for r in rows.values())
        with mp.get_context("fork").Pool(4) as pool, f.open("a") as out:
            for j, r in pool.imap_unordered(search, todo, chunksize=4):
                print(json.dumps([j, r]), file=out, flush=True)
                counts[r["reason"]] += 1
                if sum(counts.values()) % 100 == 0:
                    print(k, sum(counts.values()), counts, flush=True)
        print(k, counts, flush=True)


if __name__ == "__main__":
    run()
