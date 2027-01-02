"""Cached lane 22 pipeline on the frozen eligible product unions."""

from snowrecon_b71_r23_census import *
import snowrecon_b71_r22_measure as m
import snowrecon_b71_r22_returns as ret
import snowrecon_b71_r22_report as rep


def start():
    setup20()
    m.shape22 = ret.shape22 = rep.shape22 = polygon
    return json.load(gzip.open(P23 + "_census.json.gz"))


def jobs23(k, t):
    return [(k, [t["ids"][i] for i in g], h) for g, h, status, _ in t["sets"] if status == "fresh"]


def batch(k, t):
    m.roads(t)
    f = D23 / ("results" + k)
    rows = read(f) if f.exists() else {}
    jobs = jobs23(k, t)
    with mp.get_context("fork").Pool(4) as pool:
        for h, r in pool.imap(m.run, [x for x in jobs if x[2] not in rows], chunksize=4):
            rows[h] = r
            if len(rows) % 200 == 0:
                write(f, rows)
                print(k, len(rows), Counter(x["reason"] for x in rows.values()), flush=True)
    write(f, rows)
    print(k, len(rows), Counter(x["reason"] for x in rows.values()), flush=True)


def earlier(c):
    raw = pickle.loads((D23 / "raw").read_bytes())
    # Also compare unions before projection and public-land trimming.
    out = {}
    for k, t in c["towns"].items():
        for _, g, h in jobs23(k, t):
            old = v.m.few.c.digest(sh.union_all([raw[i] for i in g]))
            out[h] = old
    prior, _ = history({x.encode() for x in out.values()})
    return {h: j for h, j in out.items() if j in prior}


if __name__ == "__main__":
    c = start()
    write(D23 / "previous", earlier(c))
    for k in ("02204", "02321", "06322", "15225"):
        batch(k, c["towns"][k])
