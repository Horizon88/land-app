"""Rank native misses by the lane 13 threshold fraction. Verify the first ten."""

from snowrecon_b71_r14_native import *


def compact(d):
    r = {
        k: d[k]
        for k in [
            "verdict",
            "reason",
            "actual",
            "limit",
            "unit",
            "margin",
            "relative",
            "pixels",
            "valid",
            "review",
        ]
        if k in d
    }
    if d["verdict"] == "fail":
        assert r["margin"] > 0
        if r["reason"] == "gain" and r["margin"] <= 5:
            assert r["review"]["otherMisses"]
            r["discretion"] = "not eligible · other gates missed"
        if r["reason"] == "native relief ceiling" and r["margin"] <= 5:
            r["discretion"] = "not eligible · strict return impossible"
            r["returnShortfallAtLeast"] = 150 - r["actual"]
    else:
        assert d["verdict"] == n.native.VOID, d["id"]
        r["verdict"] = "unresolved (no DEM1A)"
    return r


def run():
    configure14()
    jobs = {q["shape"]: q for q in ready(read(T / "plan"))}
    data = {}
    for h, q in jobs.items():
        d = read(T / ("native" + h))
        a = compact(d)
        if "whole" in d:
            a.update(whole=compact(d["whole"]), permittedDigest=d["id"])
        data[h] = a
    top = sorted((a["relative"], h) for h, a in data.items() if a["verdict"] == "fail")[:20]
    pools = facilities()
    stations = {}
    for i, (_, h) in enumerate(top):
        d = read(T / ("native" + h))
        q = jobs[h]
        if i < 10:
            replay = native(q, allowed_site(q))
            assert fingerprint(replay) == fingerprint({k: v for k, v in d.items() if k != "whole"})
            data[h]["replay"] = fingerprint(replay)
        points(d)
        b = d["votes"][d["selected"]]["base"] if "selected" in d else d["reference"]
        if "review" in d:
            b = d["review"]["snow"]
        stations[h] = b["point"]
        data[h].update(
            snow=b,
            travel=travel(b["point"], pools),
            basis="measured base" if "selected" in d or "review" in d else d["basis"],
        )
    used = T / "used16"
    while True:
        roads = {h: n.road.nearest(pt) for h, pt in stations.items()}
        seen = read(used) if used.exists() else []
        more = [
            u
            for u in dict.fromkeys(r["needed"] for r in roads.values() if "needed" in r)
            if u not in seen
        ][: 100 - len(seen)]
        if not more:
            break
        if "--fetch" not in sys.argv:
            raise RuntimeError("Missing frozen road cache")
        request(more)
    for h, r in roads.items():
        data[h]["road"] = {k: t for k, t in r.items() if k != "geometry"}
    write(T / "frontier", dict(results=data, top=[h for _, h in top]))


if __name__ == "__main__":
    run()
