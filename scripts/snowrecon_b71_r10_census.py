"""Freeze the projected native queue, source inventory and municipal denominators."""

from snowrecon_b71_r10_bounds import *
from snowrecon_b71_r9_native import here
from snowrecon_b71_r7_scope import fingerprint
import snowrecon_hok_b71_r2_measure as sight
from shapely.geometry import mapping
from snowrecon_b71_r10_restore import pins as landpins

BASE = "docs/snowrecon_b71_r10"
CENSUS = BASE + "_census.json"


def survey(k):
    land = read(T / ("land" + k))
    m = read(T / ("stats" + k))
    crs, adj, groups, drops = pickle.loads((T / ("graph" + k)).read_bytes())
    ix = np.flatnonzero(np.array(land["flags"]) == "")
    gs = whole(k)[ix]
    hs = ids(gs)
    banned, blocks = excluded()
    assert not banned.intersection(hs)
    grain = read(T / ("grain" + k))
    b = read(T / ("bound" + k))
    evidence = b["data"]
    rows = []
    stops = collections.Counter()
    close = []
    proofs = collections.Counter()
    audit = []
    bysize = collections.Counter()
    cache = {}
    for group, why, line in grain:
        if why != "room":
            stops[why] += 1
            if why == "short" and line >= 295:
                close.append([group, line])
            continue
        size = len(group)
        bysize[size] += 1
        reason, span, base = limits(group, evidence)
        if land["missing"]:
            reason = "layers missing"
        elif reason in ("queue", "coarse near miss", "coarse only"):
            g = sh.union_all(gs[group])
            h = v.m.few.c.digest(g)
            if h in banned or v.m.r.gid(g) in banned or tuple(sorted(hs[j] for j in group)) in blocks:
                reason = "prior shape"
            else:
                keys = v.tilekeys(g)
                rows.append(
                    dict(
                        k=k,
                        group=group,
                        shape=h,
                        keys=keys,
                        span=span,
                        low=base,
                        code=base[2],
                        witness=line,
                    )
                )
        proofs[reason] += 1
        if span is not None and 140 <= span < 150:
            audit.append([group, reason, span, base[5]])
    m.update(
        shortByFive=close,
        reliefBand=audit,
        lowCells={j: [a[0], a[1], a[2], a[5], a[6]] for j, a in evidence.items() if a},
    )
    assert len(grain) == len(groups) == sum(stops.values()) + sum(proofs.values())
    m.update(
        crs=crs,
        flags=collections.Counter(t or "remaining" for t in land["flags"]),
        missing=land["missing"],
        eligible=len(gs),
        shortcuts=drops,
        geometry=stops,
        room=bysize,
        proofs=proofs,
        grain=fingerprint(grain),
        adjacency=fingerprint(sorted([i, j] for i in adj for j in adj[i] if i < j)),
        projections=len({t for q in rows for t in q["keys"]}),
        coarsePins=b["pins"],
    )
    write(T / ("survey" + k), dict(counts=m, rows=rows))
    print(k, len(rows), m["room"], m["proofs"], m["projections"], flush=True)


def rank(q):
    if q["k"].startswith("01"):
        return (
            0,
            int(min(q["km"].values()) // 10),
            not q["view"]["clear"],
            -q["span"],
            not q["preferred"],
            len(q["group"]),
            q["shape"],
        )
    return (1, -q["low"][2], -q["span"], len(q["group"]), q["shape"])


def assemble():
    towns = read(T / "towns")
    allrows = []
    for k, m in towns.items():
        if not m["file"]:
            continue
        land = read(T / ("land" + k))
        if land["missing"]:
            # Without the four stop layers there are no cleared roots. Retain
            # the exact denominator pending a complete local map.
            m.update(read(T / ("stats" + k)))
            m.update(
                flags=collections.Counter(t or "held" for t in land["flags"]),
                missing=land["missing"],
                eligible=0,
                room={},
                proofs={},
                projections=0,
            )
            continue
        result = read(T / ("survey" + k))
        m.update(result["counts"])
        for t in result["rows"]:
            t.pop("code")
            t["low"] = t["low"][2:]
            t["preferred"] = 15 <= math.degrees(math.atan2(t["span"], math.dist(*t["witness"]))) <= 25
            allrows.append(t)
    hok = [x for x in allrows if x["k"].startswith("01")]
    unique = {}
    for q in hok:
        z, x, y = q["low"][:3]
        unique[(x, y)] = dict(base=core.to_metres(sh.Point(x, y), 32654).coords[0], z=z)
    write(T / "triples", list(unique.values()))
    sight.views()
    lookup = dict(zip(unique, read(T / "ranked")))
    for q in hok:
        t = lookup[tuple(q["low"][1:3])]
        q.update(view=t["view"], km=t["km"])
    allrows.sort(key=rank)
    keys = {t for q in allrows for t in q["keys"]}
    aliases = []
    unique = {}
    for q in allrows:
        if q["shape"] in unique:
            aliases.append([q["k"], q["group"], q["shape"]])
        else:
            unique[q["shape"]] = q
    allrows = list(unique.values())
    cached = {t: hashfile(here(t)) for t in sorted(keys) if here(t).is_file()}
    print(len(keys), len(cached), len(hok), len(allrows))
    data = dict(
        aliases=aliases,
        towns=towns,
        order=allrows,
        cache=cached,
        projected=len(keys),
        controls=read(T / "controls"),
        land=landpins(),
        snow=read(T / "snow")["pins"],
        osm={p.stem: read(p) for p in T.glob("*.pin")},
        prior=fingerprint(read(T / "excluded")),
    )
    if Path(CENSUS).exists():
        initial = read(CENSUS)
        assert initial["order"] == [q for q in allrows if not initial["towns"][q["k"]].get("missing")]
        assert all(cached.get(k) == h for k, h in initial["cache"].items())
    write(CENSUS, data)


if __name__ == "__main__":
    for k in sys.argv[1:]:
        survey(k)
    if len(sys.argv) == 1:
        assemble()
