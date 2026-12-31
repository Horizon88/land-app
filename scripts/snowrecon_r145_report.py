"""Build the zero-pass backup from the distance-ordered measurement ledger."""

import snowrecon_r145_measure as m
from snowrecon_r145_measure import *
import snowrecon_otaru_r142 as prior
import snowrecon_backlog_105 as sight


def rays(i):
    path = T / f"ray-{i}"
    if not path.exists():
        terrain = r.p.mid.RayCache()
        targets = {
            k: v["point"]
            for k, v in read(inp.VIEW_FIRST)["targets"].items()
            if k in ("niseko", "rusutsu", "furano", "yotei")
        }
        result = sight.viewpoints(m.shapes[i], load, terrain, targets)
        dump(path, dict(result=result, pins=terrain.pins))
    return read(path)


def contacts(code, g, lots):
    assert archive(code)
    pp = pickle.loads((T / ("whole-" + code)).read_bytes())
    local = core.to_metres(g, 32654)
    mask = core.from_metres(local.buffer(6), 32654)
    out = {}
    for j in sh.STRtree([a for a, b in pp]).query(mask):
        a = pp[j][0]
        k = few.c.digest(a)
        if k in lots:
            continue
        h = core.to_metres(a, 32654)
        gap = h.distance(local)
        if gap <= 5:
            out[k] = dict(
                gap=gap,
                shared=h.boundary.intersection(local.boundary).length,
                area=h.area,
                strip="unknown" if gap else "touch",
            )
    return out


def cards(d, ranking):
    from snowrecon_r144 import resorts
    from snowrecon_yubari_ring import getting_there

    folder = Path.home() / ".cache/snowrecon/story/access"
    prior.access.sources(folder)
    reg = resorts()
    group = [(j, footprint(j)) for score, j in ranking[:10]]
    table = prior.access.build(
        folder,
        [
            (
                "p1-wholesite",
                [[r.gid(g), None, None, sh.geometry.mapping(g)] for j, g in group],
            )
        ],
    )
    out = []
    for j, g in group:
        x = read(T / f"rep-{j}")
        key = r.gid(g)
        lots = [m.ids[i] for i in m.seq[j] if i >= 0]
        code = d["lots"][lots[0]]["code"]
        terrain = free.sites.detail(g, x["station"])
        local = core.to_metres(g, 32654)
        nearby = sorted(
            (float(local.distance(core.to_metres(h, 32654))), name) for name, h in reg
        )[:3]
        out.append(
            dict(
                index=j,
                id=key,
                town=d["towns"][code]["town"],
                lots=lots,
                members=[sh.geometry.mapping(m.shapes[i]) for i in m.seq[j] if i >= 0],
                contacts=contacts(code, g, lots),
                area=local.area,
                travel=getting_there(g, table, key),
                resorts=nearby,
                terrain=terrain,
                **x,
            )
        )
    return out


def build():
    start()
    d = read(CENSUS)
    end = read(T / "boundary")
    end["needed"] = sum(
        not rdcl_file(k).exists() for k in road_keys(end["point"], 1350)
    )
    z = read(T / "envelopes")
    ids, q, delta, wide = split(d, z)
    stats = {}
    for w, name in [(False, "strict"), (True, "widened")]:
        v = delta[wide == w]
        stats[name] = dict(
            total=len(v),
            void=int(np.isnan(v).sum()),
            below=int((v < 145).sum()),
            queue=int((v >= 145).sum()),
        )
    assert stats["widened"]["queue"] == 0
    ledger = []
    ranking = []
    views = {}
    pins = {}
    for j, v in enumerate(m.seq[: end["index"]]):
        x = read(T / f"rep-{j}")
        for i in v:
            if i >= 0 and m.ids[i] not in views:
                ray = rays(i)
                views[m.ids[i]] = ray["result"]
                pins.update(ray["pins"])
        if "deficit" in x:
            assert x["deficit"] > 0
            for pt, a in x["trials"]:
                assert a["road"] < -300 or any(
                    v < 0 for k, v in a.items() if k != "road"
                )
            ranking.append((x["deficit"], j))
            x = {
                k: x[k]
                for k in (
                    "profiled",
                    "fit_count",
                    "capped",
                    "bases",
                    "trials",
                    "margins",
                    "grade",
                    "deficit",
                    "votes",
                    "line",
                    "base",
                )
            }
        else:
            if "reason" in x and "limit" not in x:
                x["limit"] = dict(
                    cross=8, pitch=30, land=300 if x.get("constraint") else 10
                )[x["reason"]]
        lots = [m.ids[i] for i in v if i >= 0]
        ledger.append(
            dict(
                group=v[v >= 0].tolist(),
                km=belt.distances(footprint(j)),
                view=r.p.best_view(lots, views),
                **x,
            )
        )
    print(stats, len(ledger), len(ranking), flush=True)
    featured = cards(d, sorted(ranking))
    dem = read(T / "pins")
    rd = {p.name: digest(p) for p in CACHE.glob("16-*")}
    for p in T.glob("rep-*"):
        for k in read(p).get("road", {}).get("keys", []):
            rd[k.replace("/", "-")] = digest(rdcl_file(k))
    out = dict(
        controls=replay_controls(),
        stations={
            i: calibration()[0][i]["station"]
            for i in sorted({x["station"] for x in d["rows"].values() if x["wide"]})
        },
        stats=stats,
        envelopes=z,
        dem=dem,
        roads=rd,
        new_dem=len(list(CACHE.glob("dem1a*"))),
        new_road=len(list(CACHE.glob("16-*"))),
        boundary=end,
        view_pins=pins,
        ledger=ledger,
        cards=featured,
        complete=len(ranking),
        centres=d["centres"],
        towns=d["towns"],
        excluded=d["excluded"],
        checks=d["controls"],
        zone={i: 1 if x["strict"] else 2 for i, x in d["rows"].items() if x["wide"]},
    )
    dump(RESULT, inp.stamped(RESULT, out))


if __name__ == "__main__":
    with patch("socket.socket.connect", side_effect=RuntimeError("offline")):
        build()
