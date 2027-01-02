"""Retain each signed margin, role and reduction, even when routes coincide."""

from snowrecon_b71_r27_context import *


def candidates(reductions):
    sites = {}

    def rank(x):
        return (
            not x["status"].startswith("terrain"),
            "cat" not in x,
            not x["road"]["exact"],
            round(x["road"]["upperM"], 6),
            -(x.get("trial", {}).get("median") or 0),
            x["token"],
        )

    for key, y in reductions.items():
        if y["status"] == "frozen pair":
            continue
        x = dict(y["trail"][-1], token=key, status=y["status"], travel=y["travel"], road=y["road"])
        h = x["shape"]
        if h not in sites or rank(x) < rank(sites[h]):
            sites[h] = x
    ctx = context(sites)
    return (
        dict(sorted(sites.items(), key=lambda p: (p[1]["inside"], len(p[1]["group"]), rank(p[1])))),
        ctx,
    )


def witnesses(indices, rows, out):
    prepare()

    def cached(u):
        path = road25(u)
        return path if path.is_file() else D.parent / "lane26" / path.name

    n.road.locate = cached
    n.road.features.cache_clear()
    fits = {}
    reductions = {}
    counts = Counter()
    for i in indices:
        x = read(D / f"replay{i}")
        fits[i] = x
        assert len(x["lines"]) == len(x["votes"]) == rows[i]["count"]
        outcomes = []
        for l, t in zip(x["lines"], x["votes"]):
            role = roles(x["group"], l["line"], t["reference"] or [])
            t.update(roles=role, road=road(l["line"][0]))
            if t["median"] is not None and t["p25"] is not None:
                t["shortfallM"] = [max(0, limit - t[k]) for k, limit in [("median", 150), ("p25", 135)]]
                if (
                    t["status"] == "return"
                    and t["votes"] >= 12
                    and t["base"]["live"] == "pass"
                    and t["shortfallM"].count(0) == 1
                    and max(t["shortfallM"]) <= 5
                ):
                    t["discretion"] = "pending, no waiver"
            outcome = t["status"]
            if outcome == "road pending":
                key = token(active(role), l["line"])
                t["reduction"] = key
                if key not in reductions:
                    reductions[key] = read(D / ("shrink" + key))
                outcome = reductions[key]["status"]
            t["outcome"] = outcome
            outcomes.append(outcome)
            counts[outcome] += 1
        # Each parent has one disposition. Never grant its unused lots a role.
        rows[i]["outcome"] = min(
            outcomes,
            key=lambda s: (
                not s.startswith("terrain"),
                s != "upper connection unresolved",
                s != "frozen pair",
                s,
            ),
        )
    sites, ctx = candidates(reductions)
    out.write_bytes(
        gzip.compress(
            json.dumps(
                dict(fits=fits, reductions=reductions), allow_nan=False, separators=(",", ":")
            ).encode(),
            mtime=0,
        )
    )
    return sites, ctx, counts
