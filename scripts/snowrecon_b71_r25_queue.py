"""Continuation only. Row indices and keys refer to #795's frozen products."""

from snowrecon_b71_r24_measure import *
from snowrecon_b71_r24_cache import manifest

D25 = T / "lane25"
P25 = "docs/snowrecon_b71_r25"


def queue():
    setup24()
    c, a = data24()
    native = json.load(gzip.open(P24 + "_native.json.gz"))
    status = np.frombuffer(gzip.decompress(Path(P24 + "_ledger.bin.gz").read_bytes()), "u1")
    assert (status == 7).sum() == 862766
    out = {}
    for k, t in c["towns"].items():
        if k == "15225":
            continue
        rows = np.flatnonzero(status[t["start"] : t["start"] + sum(t["counts"])] == 7) + t["start"]
        if not len(rows):
            continue
        assert k in ("15226", "20583")
        d = native["lots"][k]
        bounds = native["bounds"][k]
        for j in rows:
            assert not a[j]["prior"]
            g = [int(i) for i in a[j]["idx"] if i]
            ls = [d[str(i)] for i in g]
            drop = max(x.get("hi", -np.inf) for x in ls) - min(x.get("lo", np.inf) for x in ls)
            boxes = np.array([bounds[i - 1][1:] for i in g])
            span = np.linalg.norm(np.maximum(boxes[:, 2:].max(0) - boxes[:, :2].min(0) - 20, 0))
            keys = sorted({u for x in ls for u in x["keys"]})
            out[str(j)] = dict(
                k=k,
                group=[t["ids"][i - 1] for i in g],
                shape=a[j]["hash"].tobytes().hex(),
                relief=drop,
                angle=math.degrees(math.atan2(drop, span)),
                missing=[u for u in keys if not native["pins"][u]],
            )

    def rank(j):
        r = out[j]
        return (r["k"] == "20583", -r["relief"], not 15 <= r["angle"] <= 25, len(r["group"]), int(j))

    return {j: out[j] for j in sorted(out, key=rank)}


if __name__ == "__main__":
    assert manifest() == read(D24 / "before")["moj"]
    q = queue()
    write(D25 / "queue", q)
    print(Counter((x["k"], len(x["missing"])) for x in q.values()))
    print(Counter(u for x in q.values() for u in x["missing"]))
