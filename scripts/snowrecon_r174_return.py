"""Run 167 void avoidance, every eligible base, no retained rasters."""

from snowrecon_r174_native import *
import multiprocessing as mp


def one(j):
    dest = T / f"vote{j}"
    if dest.exists():
        return
    z = f.shape(j)
    g, src, holes, sample = f.prev.terrain(z)
    out = {}
    for line in trials[j]["validLines"]:
        k = line["base"]
        if k in out:
            continue
        xy = np.array(line["line"][0])
        crb = f.prev.route(z, g, src, holes, xy)
        point = list(geo(sh.Point(xy)).coords[0])
        snow = m.snow(
            point,
            float(sample(xy[None, :])[0]),
            "Shiribeshi" if point[0] < 141.6 else "Kamikawa",
            values,
        )
        assert snow["mesh"]["G02-12"] >= 159.41 and line["road"] <= 1000
        out[k] = dict(crb=crb, snow=snow)
    save("vote" + str(j), out)
    print(j, len(out), max(x["crb"].get("median", 0) for x in out.values()), flush=True)


if __name__ == "__main__":
    setup()
    f.prepare()
    trials = load("otaru")
    f.prev.crb.solver()
    values = m.depths(set(b.depths))
    todo = [j for j, x in trials.items() if x["validLines"]]
    with mp.get_context("fork").Pool(4) as pool:
        pool.map(one, todo, chunksize=1)
