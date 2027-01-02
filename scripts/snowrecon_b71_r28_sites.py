"""Fixed-line confirmations, shortest-path controls and no gratuitous extra lots."""

from snowrecon_b71_r28_route import *
import snowrecon_b71_r27_context as hazard


def verify():
    c, _, _ = prepare()
    init()
    exact.crb.solver()
    prior = lane(27)
    for h, x in prior["newSites"].items():
        f = D / ("site" + h)
        if f.exists():
            continue
        route = read(D / ("route" + h))[0]
        path = route["path"]
        g = x["group"]
        p = shape24(K, g)
        site = v.geo(p)
        src = v.source(site, x["keys"])
        assert grade(*src[:2], path)["peak"] == route["trace"]["peak"] <= 25
        assert not route["trace"]["overM"] and not route["missing"] and not route["void"]
        line = x["lift"]["line"]
        grid, tf, _ = v.r3.masked(site, *src[:2], 3)
        l = profile(dict(id=h, geometry=mapping(sh.LineString(line))), p, grid, tf, 32654)
        assert not l["reason"]
        trial = ret.trial(site, src, [x["lift"]], False, 32654)[0]
        assert trial["drops"] == x["trial"]["drops"] and np.array_equal(
            trial["reference"], x["trial"]["reference"]
        )
        assert trial["status"] == "road pending" and trial["base"]["live"] == "pass"
        assert (
            path[0] == line[1]
            and np.array_equal(path[-1], trial["reference"][0])
            and np.array_equal(trial["reference"][-1], line[0])
        )
        rd = road(line[0])
        assert abs(rd["upperM"] - x["road"]["upperM"]) < 1e-6 and rd["exact"] == x["road"]["exact"]
        assert active(x["roles"]) == g and not x["inside"] and not x["buildingHits"]
        for j in g:
            e = prior["context"]["plots"][j]
            assert not e["evidence"]["inside"] and all(d["context"] for d in e["adjoining"].values())
        x.update(cat=dict(feasible=True, path=path[1:-1]), road=rd)
        with patch.object(hazard, "locate20", tile):
            ex = hazard.exposure(x)
        # A relaxed graph over every eligible adjacent lot is a lower bound only.
        # It cannot contribute land, a pass, or a route to a site.
        adj = options(x, c["towns"][K])
        relaxed = search(dict(group=g, lift=line, descent=trial["reference"]), adj)
        check = dict(
            adjoining=adj,
            lowerBoundGraphM=relaxed.get("trace", {}).get("m"),
            touched=relaxed.get("added", []),
        )
        x.update(
            cat=route,
            exposure=ex,
            adjacency=check,
            verdict="cat route feasible",
            status="survey pass · pre-report items open",
            roles={j: vals + [route["catM"][j]] for j, vals in x["roles"].items()},
        )
        assert all(
            v.local(sh.LineString(seq)).difference(p).length <= 1e-6
            for seq in [line, path, trial["reference"]]
        )
        write(f, x)
        print(
            h[:8],
            route["trace"]["m"],
            check["lowerBoundGraphM"],
            len(check["touched"]),
            ex["segments"]["cat"]["sustainedCells"],
            flush=True,
        )


if __name__ == "__main__":
    verify()


def optional():
    init()
    for h, x in packed(SCOPE)["sites"].items():
        a = read(D / ("site" + h))["adjacency"]
        if a["touched"]:
            assert len(x["group"]) + len(a["touched"]) <= 5
            result = search(x, a["touched"])
            assert result["trace"]["peak"] <= 25 and result["added"] == a["touched"]
            write(D / ("option" + h), result)
            print("optional", h[:8], result["trace"], flush=True)


if __name__ == "__main__":
    optional()
