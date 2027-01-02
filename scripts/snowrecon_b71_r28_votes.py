"""All surviving lines and independent nearest-miss replays."""

from snowrecon_b71_r28_run import *


def vote28(item):
    i, r = item
    _, k, g, h = job28(i)
    _, raw = m.run((k, g, h))
    assert raw["reason"] == r["reason"], (i, raw, r)
    if r["reason"] == "fit":
        x = exact.projected((k, g, h, raw))
        for l, t in zip(x["lines"], x["votes"]):
            t["road"] = road(l["line"][0])
            t["shortfallM"] = [max(0, limit - t[key]) for key, limit in [("median", 150), ("p25", 135)]]
        return i, dict(x, group=g, shape=h, voidPixels=raw["voidPixels"])
    x = replay.witness(k, g, h, raw)
    pt = x["snow"]["point"]
    rd = road(pt)
    line = v.local(sh.LineString(x["attempt"]["line"]))
    lots = parts(k) if k in TOWNS else lots24(k)
    x.update(
        row=i,
        road=rd,
        known=rd["upperM"],
        travel=replay.travel(pt, fac),
        roles={j: line.intersection(lots[j]).length for j in g},
        coverage=(
            "partial native coverage" if raw["voidPixels"] or raw["unavailable"] else "native profile"
        ),
    )
    return i, x


def votes(k):
    global fac
    configure(k)
    fac = replay.facilities()
    exact.crb.solver()
    rows = [json.loads(s) for s in (D / ("trial" + k)).open() if s.endswith("\n")]
    rank = sorted(
        (r["margin"] / (30 if r["reason"] == "pitch" else 8), job28(i)[-1], i, r)
        for i, r in rows
        if r["reason"] in ("pitch", "cross")
    )
    tasks = [(i, r) for i, r in rows if r["reason"] == "fit"] + [(i, r) for _, _, i, r in rank[:20]]
    dest = D / ("votes" + k)
    seen = {i for i, r in map(json.loads, dest.open())} if dest.exists() else set()
    tasks = [item for item in tasks if item[0] not in seen]
    print(k, len(tasks), flush=True)
    with mp.get_context("fork").Pool(3) as pool, dest.open("a") as f:
        for i, x in pool.imap(vote28, tasks):
            print(json.dumps([i, x], separators=(",", ":")), file=f, flush=True)
            print(i, [(t["status"], t["median"]) for t in x.get("votes", [])], flush=True)


if __name__ == "__main__":
    import sys

    for k in sys.argv[1:]:
        votes(k)
