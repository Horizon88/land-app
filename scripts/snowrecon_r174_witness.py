"""Prove a lift exists when the full station-independent ceiling already
rules out every return. Only use original lattice endpoints and replay the
unchanged lift gates. If no witness succeeds, evaluate the full lattice.
"""

from snowrecon_r174_native import *
from unittest.mock import patch
import multiprocessing as mp


def witness(j):
    z = f.shape(j)
    pts = f.lift.lattice(z.buffer(-10))
    if len(pts) > 1:
        # Try actual nodes close to the first ranked successful line's endpoints.
        # This changes evaluation order only. A failure here never rejects a set.
        ix = sorted(
            {int(np.argmin(np.linalg.norm(pts - pt, axis=1))) for pt in anchors}
        )
        with patch.object(f.lift, "lattice", lambda poly: pts[ix]):
            v = f.measure(j)
        if any(line["gain"] >= 80 for line in v["validLines"]):
            for line in v["validLines"]:
                line["base"] = ix[line["base"]]
                line["top"] = ix[line["top"]]
            v["witnessOnly"] = True
            return v
    return f.measure(j)


def main():
    global anchors
    setup()
    f.prepare()
    first = load("lift0")
    anchors = np.array(
        [q["line"] for q in next(iter(first.values()))["validLines"]]
    ).reshape(-1, 2)
    anchors = np.unique(anchors, axis=0)
    print("anchors", len(anchors), flush=True)
    ranked = load("rank")[1]
    done = load("otaru")
    todo = [j for j, *_ in ranked[5000:] if j not in done]
    with mp.get_context("fork").Pool(3) as pool:
        for start in range(0, len(todo), 250):
            path = "sample" + str(start)
            if not (T / path).exists():
                batch = todo[start : start + 250]
                out = dict(zip(batch, pool.imap(witness, batch, chunksize=12)))
                save(path, out)
                print(
                    start,
                    Counter(x["stage"] for x in out.values()),
                    sum(bool(x.get("witnessOnly")) for x in out.values()),
                    flush=True,
                )


if __name__ == "__main__":
    main()
