"""Assemble the no-pass map and independently replay the native controls."""

from snowrecon_r146 import *
import snowrecon_doyu_watch as watch
import snowrecon_otaru_r142 as sources


def forest(d):
    import osmium

    assert digest(sources.OSM) == read(inp.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"]
    observed = collections.Counter()
    for w in osmium.FileProcessor(sources.OSM).with_filter(
        osmium.filter.TagFilter(("landuse", "forest"))
    ):
        observed["total"] += 1
        if any(
            "道有林" in w.tags.get(k, "") for k in ["name", "operator", "ownership"]
        ):
            observed["tag"] += 1
    assert observed["tag"] == 0
    held = collections.Counter(
        x["code"] for x in d["lots"].values() if x["stop"] and "道有林" in x["stop"]
    )
    towns = {d["towns"][k]["town"]: {"held": n, "released": 0} for k, n in held.items()}
    assert sum(held.values()) == 21768
    return dict(
        towns=towns,
        checked="2026-12-31",
        page=watch.PAGE,
        sha256="525cb8a0c9f356bb4e45d6b80515bbd31646fee19d44acb1ca8894e8c6dcbf7f",
        notice="Download suspended for maintenance",
        districts={watch.url(k): "DNS timeout twice" for k in ["1991200", "1991300"]},
        osm=digest(sources.OSM),
        forests=observed["total"],
        matches=observed["tag"],
        codes=d["sources"]["道有林"],
    )


def closure(d, v):
    c = {}
    for x in v["cards"]:
        assert len(x["lots"]) == 5
        a = {
            i: dict(
                gap=t["gap"],
                status=(
                    (d["lots"][i]["stop"] or "clear")
                    if i in d["lots"]
                    else "outside zone"
                ),
            )
            for i, t in x["contacts"].items()
        }
        c[x["id"]] = dict(
            contacts=a,
            median=x["station"]["median"],
            p25=x["station"]["p25"],
            road=x["road"]["m"],
            margins=x["margins"],
            additions=0,
        )
    return c


def lines(d, rank, results):
    snow_at = {}
    vals = depths(d["rows"])
    counts = {k: collections.Counter() for k in ("queued", "void")}
    ledger = []
    tops = []
    for j, ((neg, km, group, lane), r0) in enumerate(zip(rank, results)):
        c = counts[lane]
        c[r0[0]] += 1
        if r0[0] == "fit":
            z = read(T / f"votes-{j}")
            if z["best"] is not None:
                i = z["selected"]
                med, q, v = z["scores"][i]
                for a, b, n in z["scores"]:
                    if n >= 12 and belt.crb.verdict("lidar_search", a, b) != "fail":
                        raise ValueError(
                            f"Run snow and classified-road review before publication for {j}"
                        )
                f = read(T / f"lift-{j}")
                line = f["lines"][z["indices"][i]]
                c["complete"] += 1
                c["capped"] += int(f["capped"])
                c["bases"] += len(z["scores"])
                tops.append((z["best"], j))
                key = tuple(line["line"][0]) + (line["base_m"],)
                if key not in snow_at:
                    snow_at[key] = snow(
                        line["line"][0], line["base_m"], "Shiribeshi", vals
                    )
                r0 = r0 + [
                    z["best"],
                    med,
                    q,
                    int(v),
                    z["grade"],
                    line["line"][0],
                    line["base_m"],
                ]
            else:
                r0 = r0 + [None, z["why"]]
        ledger.append([group, -neg, km, lane, *r0])
    return counts, ledger, sorted(tops, reverse=True)[:10], list(snow_at.values())


def build():
    d = read(CENSUS)
    v = read(RESULT)
    nativecheck = native_controls()
    z = read(T / "coarse")
    rank = read(T / "order") + read(T / "extra")
    assert rank == sorted(rank) and len(rank) == 47941
    counts, ledger, tops, bases = lines(d, rank, measurements())
    context = read(T / "context")
    pp = pickle.loads((T / "pp").read_bytes())
    ids = sorted(k for k, x in d["lots"].items() if not x["stop"])
    keys = sorted({i for x in ledger for i in x[0]})
    tree = sh.STRtree([pp[ids[i]] for i in keys])
    for code, x in context["cells"].items():
        cell = opp.snow.mesh_cell(code)
        x["prescreenLots"] = sum(
            1
            for j in tree.query(cell, predicate="intersects")
            if tree.geometries[j].intersection(cell).area
        )

    ha = collections.Counter()
    for x in context["cells"].values():
        ha.update(x.get("ha", {}))
    print("terrain", counts, tops, ha, flush=True)
    ids, u, w = queues(d, v)
    z0 = np.array(
        [x or [np.nan, np.nan] for x in read(T / "nativebounds")] + [[np.inf, -np.inf]]
    )
    cz = np.array(z["z"] + [[np.inf, -np.inf, 0, 0, 0, 0, 0]])
    ch = cz[:, 1][w].max(1) - cz[:, 0][w].min(1)
    nh = z0[:, 1][w].max(1) - z0[:, 0][w].min(1)
    below = int(((ch < 145) & (nh < 145)).sum())
    missing = int(((ch < 145) & np.isnan(nh)).sum())
    assert below + missing + len(ledger) == 587095
    out = dict(
        below=below,
        missing=missing,
        snow=bases,
        controls=controls(),
        native=nativecheck,
        mesh=context,
        hectares=ha,
        closures=closure(d, v),
        claims=claims_by_rule(d),
        forest=forest(d),
        counts=counts,
        ledger=ledger,
        highest=tops,
        coarse=z,
        initial=read(T / "stats"),
        coverage=read(T / "void"),
        nativeBounds=read(T / "nativebounds"),
        dem={
            "/".join(map(str, k)): digest(native(tuple(k))) for k in read(T / "tiles")
        },
        limits=dict(newDEM=0, newRoad=0),
    )
    dump(inp.R146, inp.stamped(inp.R146, out))


if __name__ == "__main__":
    with patch(
        "socket.socket.connect", side_effect=RuntimeError("offline")
    ), patch.object(core, "transformer", lru_cache(96)(core.transformer)):
        build()
