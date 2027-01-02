"""Rebuild the nearest 20 attempted profiles within each active belt."""

from snowrecon_b71_r25_run import *


def frontier():
    init25()
    q = read(D25 / "queue")
    c = json.load(gzip.open(META))
    pool = replay.facilities()
    front = []
    for k in ["15226", "20583"]:
        roads24(c["towns"][k])
        rows = dict(map(json.loads, open(D25 / ("out" + k))))
        rank = sorted(
            (r["margin"] / (30 if r["reason"] == "pitch" else 8), q[j]["shape"], j)
            for j, r in rows.items()
            if r["reason"] in ("pitch", "cross")
        )
        for score, h, j in rank[:20]:
            x = replay.witness(*job(q[j]), rows[j])
            line = v.local(sh.LineString(x["attempt"]["line"]))
            x.update(
                row=j,
                relative=score,
                roles={u: line.intersection(lots24(k)[u]).length for u in x["group"]},
                travel=replay.travel(x["snow"]["point"], pool),
            )
            front.append(x)
            print(k, j, x["margin"], x["road"].get("m"), flush=True)
    write(D25 / "front", front)


if __name__ == "__main__":
    frontier()
