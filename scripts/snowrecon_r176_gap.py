"""Inspect held footprints even below the observed range. No native fills."""

from snowrecon_r176_plan import *
import multiprocessing as mp


def attempt(j):
    stage, value = f.screen(j)
    if stage != "fit":
        limit = {"inset": 300, "union area": 30000, "corridor snow": 159.41}[stage]
        return dict(stage=stage, actual=value, limit=limit, margin=limit - value)
    trial = f.measure(j)
    lines = trial["validLines"]
    if lines:
        g, src, holes, sample = f.prev.terrain(f.shape(j))
        votes = {}
        for line in lines:
            pt = np.asarray(line["line"][0])
            if line["base"] not in votes:
                votes[line["base"]] = f.prev.route(f.shape(j), g, src, holes, pt)
        trial["votes"] = votes
    return trial


def setup_gap():
    q, p, a, state, jobs = inputs()
    save("nativePins", p["pins"])
    setup()
    f.prepare()
    assert np.array_equal(a, f.a)
    return q, p, a, state, jobs


if __name__ == "__main__":
    q, p, a, state, jobs = setup_gap()
    todo = np.flatnonzero(state == 5).tolist()
    f.prev.crb.solver()
    with mp.get_context("fork").Pool(3) as pool:
        for i, row in enumerate(pool.imap(attempt, todo, chunksize=3)):
            save("gap" + str(todo[i]), row)
            if i % 20 == 0:
                print(i, row["stage"], flush=True)
