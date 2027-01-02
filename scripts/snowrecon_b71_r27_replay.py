"""Independently replay native profiles in survey order without filling gaps."""

from snowrecon_b71_r27_run import *
from snowrecon_b71_r24_report import replay24, replay, exact
from snowrecon_b71_r26_replay import proof
from snowrecon_b71_r25_roads import road25


def select(rows, a):
    rank = sorted(
        (r["margin"] / (30 if r["reason"] == "pitch" else 8), a[i]["hash"].tobytes(), i)
        for i, r in rows.items()
        if r["reason"] in ("pitch", "cross")
    )
    return [i for _, _, i in rank[:20]] + [i for i, r in rows.items() if r["reason"] == "fit"]


def replay27():
    c, a, native = prepare()

    def cached(u):
        path = road25(u)
        return path if path.is_file() else D.parent / "lane26" / path.name

    n.road.locate = cached
    n.road.features.cache_clear()
    t = c["towns"][K]
    rows = dict(map(json.loads, (D / "trials").open()))
    assert sum(r["reason"] != "inset span" for r in rows.values()) == CAP
    selected = select(rows, a)
    pool = replay.facilities()
    if len(selected) > 20:
        exact.crb.solver()
    tasks = []
    for i in selected:
        if (D / f"replay{i}").exists():
            continue
        g = [t["ids"][j - 1] for j in a[i]["idx"] if j]
        tasks.append((i, K, g, a[i]["hash"].tobytes().hex(), rows[i]))
    with mp.get_context("fork").Pool(2) as workers:
        for item, x in zip(tasks, workers.imap(replay24, tasks)):
            if "snow" in x:
                pt = x["snow"]["point"]
                x["travel"] = replay.travel(pt, pool)
                x["road"], x["known"] = proof(pt, x["known"])
            write(D / f"replay{item[0]}", x)
            print(item[0], item[-1]["reason"], x.get("known"), flush=True)
    write(D / "selected", selected)


if __name__ == "__main__":
    replay27()
