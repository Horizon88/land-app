from snowrecon_r151_screen import *

OUT = Path("docs/snowrecon_r151_census.json")


def publish():
    d = read(T / "census")
    counts, pool = load("filtered")
    scope = read(SCOPE)
    cells = read(T / "cells")
    stats = {}
    for code, t in scope["towns"].items():
        buckets = collections.defaultdict(list)
        for k, x in cells["rows"].items():
            if code in x["areas"]:
                buckets[x["tier"]].append(x["areas"][code])
        status = (
            "no archive (G空間 closed)"
            if not t["sha256"]
            else (
                "道有林 hold"
                if t["name"] in {n for _, n in few.b.japan.LISTED}
                else "screened" if code in counts else "no passing cell"
            )
        )
        stats[code] = dict(
            **t,
            status=status,
            tiers={k: [len(v), sum(v)] for k, v in buckets.items()},
            lots=counts.get(code, {})
        )
    for x in d["rows"]:
        x["towns"] = sorted({pool[i][1]["code"] for i in x["members"]})
    assert not set(pool) & exclusions()[0]
    d.update(
        towns=stats,
        edgesAndSnowMargins={code: read(T / ("edges" + code)) for code in counts},
        review=[
            k
            for k, (_, x) in pool.items()
            if any(a.get("review") for a in x.get("overlaps", {}).values())
        ],
        controls=read(T / "controls"),
        scope=digest(SCOPE),
        sources=prior.pins(),
        lots={i: x for i, (g, x) in pool.items()},
        snowPins=cells["pins"],
        snow={
            k: [
                x["tier"],
                x["mesh"]["G02-12"],
                x["z"],
                x["difference"],
                x["lower"],
                x["lapse"],
            ]
            for k, x in cells["rows"].items()
        },
    )
    dump(OUT, inp.stamped(inp.R151_CENSUS, d))


if __name__ == "__main__":
    publish()
