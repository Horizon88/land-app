"""Extend the pinned graph only at newly witnessed public-road seeds."""

from snowrecon_b71_r25_roads import *
from snowrecon_b71_r26_scope import D, P

ROOT = Path("docs/snowrecon_b71_r26_census.json.gz")


def init():
    init25()
    n.road.locate = road25
    n.road.features.cache_clear()


def census():
    init()
    scope = read(P)
    c, a = data24()
    assert hashfile(FILE) == c["groups"]
    result = dict(parent=c["groups"], towns={}, queue={}, excluded={})
    signatures = pickle.loads((D24 / "signatures").read_bytes())
    raw = (D24 / "earlier").read_bytes()
    seen = {raw[i : i + 32] for i in range(0, len(raw), 32)}
    seen.update(h.tobytes() for h in a["hash"])
    for x in sorted(scope["archives"], key=lambda x: -(x["baseM"] or 0)):
        if not x["former"] or x["status"] == "absent":
            continue
        k = x["name"][:5]
        t = c["towns"][k]
        assert t["archive"]["pin"] == x["sha256"]
        extra = {u: hashfile(road25(u)) for u in t["missing"] if road25(u).is_file()}
        lines = [g for u in extra for g, _ in n.road.features(u, 32654)]
        new = []
        if lines and t["ids"]:
            ps = lots24(k)
            tree = sh.STRtree(lines)
            new = [
                i
                for i, (h, d) in enumerate(zip(t["ids"], t["dist"]))
                if d > 1000 and tree.query(ps[h], predicate="dwithin", distance=1000).size
            ]
        inherited = sum(t["counts"])
        record = result["towns"][k] = dict(
            inherited=inherited, extra=extra, seeds=new, flags=t["flags"], added=0
        )
        if not new:
            continue
        oldSeeds = {i for i, d in enumerate(t["dist"]) if d <= 1000}
        groups = [
            g
            for g in connected(dict(t, dist=[1000 if i in new else None for i in range(len(t["ids"]))]))
            if oldSeeds.isdisjoint(g)
        ]
        record["added"] = len(groups)
        print(k, len(new), len(groups), flush=True)
        jobs = [(k, [t["ids"][i] for i in g]) for g in groups]
        with mp.get_context("fork").Pool(4) as pool:
            for (_, hs), h in zip(jobs, pool.imap(key, jobs, chunksize=100)):
                j = str(len(result["queue"]) + len(result["excluded"]))
                r = dict(shape=h, group=hs, k=k)
                if bytes.fromhex(h) in seen or tuple(hs) in signatures:
                    result["excluded"][j] = r
                else:
                    result["queue"][j] = r
                seen.add(bytes.fromhex(h))
    print(len(result["queue"]), len(result["excluded"]))
    ROOT.write_bytes(gzip.compress(json.dumps(result, separators=(",", ":")).encode(), mtime=0))


if __name__ == "__main__":
    census()
