"""One outcome per eligible shape, with prior geometry aliases kept separately."""

from snowrecon_b71_r23_exact import *


def report():
    c = start()
    old = doc("b71_r21")
    prior = read(D23 / "previous")
    rows = {}
    towns = {}
    for k, t in c["towns"].items():
        towns[k] = dict(
            lots=sum(x["k"] == k for x in c["lots"].values()),
            eligible=sum(not c["lots"][i]["hold"] for i in t["ids"]),
            missing=len(t["missing"]),
            **t["counts"]
        )
        if not t["counts"].get("fresh"):
            continue
        batch = read(D23 / ("results" + k))
        for _, _, h in jobs23(k, t):
            if h in prior:
                towns[k]["previous"] = towns[k].get("previous", 0) + 1
                towns[k]["fresh"] -= 1
            else:
                rows[h] = batch[h]
    upper = read(D23 / "ceilings")
    shrunk = read(D23 / "shrunk")
    t = c["towns"]["06322"]
    shrunk.update(more(t, upper))
    controls = read(D23 / "pairs")
    ((previous, group),) = triple(t)
    h = digest23(("06322", group))
    controls[h] = dict(read(D23 / ("vote" + h)), prior=previous)
    pool = facilities()
    sites = {}
    for j, x in controls.items():
        if "prior" not in x:
            continue
        options = [
            v0
            for v0 in x["votes"]
            if v0["status"] == "road pending"
            and v0["road"]["exact"]
            and v0["road"]["m"] <= 1000
            and v0["median"] >= 150
            and v0["p25"] >= 135
            and v0["votes"] >= 12
        ]
        best = min(options, key=lambda q: (q["road"]["m"], -q["median"]))
        sites[j] = dict(
            id=j,
            town="06322",
            lift=x["lines"][best["index"]],
            vote=best,
            prior=x["prior"],
            travel=travel(best["base"]["point"], pool),
            sets=sum(s == x["prior"] for s in shrunk.values()),
        )
    assert sum(x["sets"] for x in sites.values()) == len(shrunk)
    exact = {}
    for h, r in rows.items():
        why = r["reason"]
        if h in shrunk:
            r.update(outcome="existing subset", prior=shrunk[h])
        elif h in upper:
            bound = float(np.median(upper[h]))
            if bound < 145:
                r.update(outcome="return ceiling", ceiling=bound, margin=150 - bound)
            else:
                x = read(D23 / ("vote" + h))
                assert x["trial"] == r and all(q["status"] == "return" for q in x["votes"])
                best = max(q["median"] for q in x["votes"])
                assert best < 145
                r.update(outcome="return miss", median=best, margin=150 - best)
                exact[h] = x
        elif why == "inset span":
            r["outcome"] = "inset span"
        elif why == "unknown DEM1A" or r.get("voidPixels"):
            r["outcome"] = "unknown coverage"
        elif why == "no valid corridor start":
            r["outcome"] = "unknown start"
        else:
            assert why in ("pitch", "cross", "length", "clearance", "average")
            if why == "clearance":
                r["margin"] = 10 - r["actual"]
            r["outcome"] = "lift miss"
    pins = {
        key: (
            hashfile(locate20(key)) if locate20(key).is_file() and locate20(key).stat().st_size else None
        )
        for key in sorted({i for r in rows.values() for i in r.get("keys", [])})
    }
    counts = Counter(x["outcome"] for x in rows.values())
    print(counts, len(pins), sum(x == None for x in pins.values()), flush=True)
    write(
        Path(P23 + ".json"),
        dict(
            base=BASE23,
            census=hashfile(Path(P23 + "_census.json.gz")),
            scope=c["overlap"],
            sources=c["sources"],
            towns=towns,
            aliases=prior,
            results=rows,
            counts=counts,
            dem=pins,
            snowPin=hashfile(T / "snow"),
            upper=upper,
            exact=exact,
            controls=controls,
            newSites=sites,
            frontier=read(D23 / "front"),
            sites=old["sites"],
            approach=old["approach"],
            control=read(D23 / "ctrl"),
            downloads=0,
            untested=0,
            restore="not run: gate closed",
            peaks=old["peaks"]["rows"],
        ),
    )


if __name__ == "__main__":
    report()
