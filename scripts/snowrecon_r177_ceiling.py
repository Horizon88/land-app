"""Use Run 174's all-station relaxation only to prove a return impossible."""

from snowrecon_r177_native import *
from snowrecon_r174_ceiling import key, ceiling


def main(batch):
    init(batch)
    groups = defaultdict(list)
    for j, r in load("bounds" + str(batch))[1].items():
        if r["status"] == "fit":
            groups[key(f.shape(j))].append(j)
    tasks = sorted(groups.items(), key=lambda x: -len(x[1]))
    print(len(tasks), [len(x[1]) for x in tasks[:15]], flush=True)
    f.prev.crb.solver()
    save("groups" + str(batch), tasks)
    with mp.get_context("fork").Pool(3) as pool:
        for i, v in enumerate(pool.imap(ceiling, tasks)):
            save("ceiling%d_%d" % (batch, i), v)
            if i < 20 or i % 20 == 0:
                print(i, len(v["sets"]), v["median"], v["p25"], flush=True)


def stations():
    import snowrecon_r174_return as r

    init(4)
    f.prev.crb.solver()
    r.values = m.depths(set(b.depths))
    r.trials = {}
    for batch in (2, 3, 4):
        for i in range(len(load("groups" + str(batch)))):
            v = load("ceiling%d_%d" % (batch, i))
            if v["median"] >= 145:
                for j in v["sets"]:
                    r.trials[j] = f.measure(j)
    save("full177", r.trials)
    with mp.get_context("fork").Pool(2) as pool:
        pool.map(r.one, [j for j, x in r.trials.items() if x["validLines"]])


def held():
    init(4)
    groups = defaultdict(list)
    trials = {j: v for p in T.glob("held[0-9]*") for j, v in load(p.name).items()}
    assert len(trials) == 21965, len(trials)
    for j, t in sorted(trials.items()):
        if t["validLines"]:
            groups[key(f.shape(j))].append(j)
    print(len(groups), sum(map(len, groups.values())), flush=True)
    f.prev.crb.solver()
    with mp.get_context("fork").Pool(3) as pool:
        out = pool.map(ceiling, groups.items(), chunksize=1)
    save("heldCeil", out)
    print(
        max(x["median"] for x in out),
        sum(len(x["sets"]) for x in out if x["median"] >= 145),
    )


if __name__ == "__main__":
    main(int(sys.argv[1])) if sys.argv[1].isdigit() else globals()[sys.argv[1]]()
