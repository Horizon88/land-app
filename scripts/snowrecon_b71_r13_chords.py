"""Independent clearance witnesses. Absence of a witness never proves failure."""

from snowrecon_b71_r13_cases import *
from snowrecon_b71_r12_frontier import extra


def verify(k):
    f = T / ("span" + k)
    if f.exists():
        return
    rows = [q for q in cases(k) if q["source"] == "unproved chord"]
    if not rows:
        write(f, {})
        return
    while not (T / ("parts" + k)).exists():
        time.sleep(4)
    crs = read(CENSUS)["towns"][k]["crs"]
    data = parts(k)
    projected = dict(zip(data, core.to_metres(np.array(list(data.values())), crs)))
    out = {}
    for q in rows:
        span, ok = extra(np.array([projected[i] for i in q["group"]]))
        out[q["shape"]] = [span, bool(ok)]
    write(f, out)
    print(k, len(out), flush=True)


if __name__ == "__main__":
    growth()
    ledger()
    with mp.get_context("fork").Pool(2) as pool:
        pool.map(verify, towns(), chunksize=1)
