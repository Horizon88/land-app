"""Hokkaido frontier. All points are diagnostic, none are proposed stations."""

from snowrecon_r155 import *


def frontier(online=False):
    gs = load("gs155")

    def score(i):
        x = pending[i]
        return x["margin"] / (x["limit"] or 30), i

    picks = sorted(
        (
            i
            for i in incomplete
            if i.startswith("H") and pending[i]["margin"] is not None
        ),
        key=score,
    )[:20]
    pins.update(previous["pins"])
    rep.DEST = replay.DEST = ROOT / "r155"
    rep.DEST.mkdir(exist_ok=True)
    cards = []
    manifest = {}
    for i in picks:
        x = pending[i]
        g = gs[i]
        p = x["line"][0]
        with patch.object(belt, "guard", guard154):
            road = rep.road(p, manifest, online)
        print(i, road["exact"], road["lower"], flush=True)
        snow = m.snow(
            p,
            x["base_m"],
            "Kamikawa" if p[0] > 141.6 else "Shiribeshi",
            depths([opp.snow.mesh_code(*p[::-1])]),
        )
        z = prior["results"][i[1:]]
        cards.append(
            dict(
                id=r.gid(g),
                block=i,
                town=" / ".join(x["towns"]),
                count=z["lots"],
                band=z["band"],
                geometry=sh.geometry.mapping(g),
                point=p,
                line=x["line"],
                origin="diagnostic base only",
                reason=x["fit"]["reason"],
                margin=x["margin"],
                limit=x["limit"],
                normalized=score(i)[0],
                view=x["view"],
                outcome="unresolved",
                road=road,
                snow=snow,
            )
        )
    travel(cards, [])
    dump(
        T / "front155",
        dict(
            cards=cards,
            roadPins=manifest,
            newRoads=sorted(f.name for f in rep.DEST.glob("16-*")),
        ),
    )


def verify_windows(zone):
    ref = "c2c2f171fd99e3ffd24badbaa536ff185cfaeab5"
    scope = json.loads(pinned(ref, "scripts/snowrecon_b71_r8_scope.json"))
    shapes = {}
    for x in json.loads(pinned(ref, "docs/snowrecon_b71_r6.json"))["cards"]:
        if x["id"] not in scope["windows"]:
            continue
        p = sh.Point(x["point"])
        crs = core.local_crs(p)
        shapes[x["id"]] = (
            x["window"]
            if x["lifts"]
            else sh.geometry.mapping(
                core.from_metres(core.to_metres(p, crs).buffer(2000, quad_segs=64), crs)
            )
        )
    assert len(shapes) == 193
    assert {
        i: hashlib.sha256(
            json.dumps(v, separators=(",", ":"), sort_keys=True).encode()
        ).hexdigest()
        for i, v in shapes.items()
    } == scope["windows"]
    catchment_ref = "e306de00a004d17b1e440bac570300aeedbfe412"
    raw = pinned(catchment_ref, "docs/snowrecon_b71_r8_windows.json")
    hills = json.loads(raw)["rows"]
    assert len(hills) == 153
    zone.update(
        catchmentRef=catchment_ref,
        catchments=len(hills),
        catchmentDigest=hashlib.sha256(raw).hexdigest(),
    )
    tree = sh.STRtree(
        [
            local(belt.shape(v))
            for v in list(shapes.values()) + [x["window"] for x in hills.values()]
        ]
    )
    gs = load("gs155")
    gaps = {}
    for i in incomplete:
        g = local(gs[i])
        gaps[i] = g.distance(tree.geometries[tree.nearest(g)])
        assert gaps[i] > 0 or i in zone["excluded"]
    assert not set(zone["lotHashes"]).intersection(scope["windows"].values())
    zone.update(ref=ref, windows=len(shapes), windowGapM=gaps)
    print(sorted(gaps.items(), key=lambda a: a[1])[:5])


def publish():
    from snowrecon_r155_archives import reconcile

    d = read(T / "native155")
    verify_windows(d["lane8"])
    archives = reconcile(
        read(T / "r4_census"),
        prior["results"],
        *read(T / "inventory"),
        read(T / "manifests")
    )
    print(archives["counts"])
    d.update(read(T / "front155"))
    assert len(d["cards"]) == 20 and all(x["road"]["exact"] for x in d["cards"])
    for i, x in previous["results"].items():
        if x["cause"] in ("no DEM1A", "void on route"):
            d["results"][i] = {
                k: x[k]
                for k in (
                    "towns",
                    "status",
                    "cause",
                    "coverage",
                    "empty",
                    "samples",
                    "keys",
                )
            }
    d.update(
        archives=archives,
        replayed=[i for i in incomplete if i not in d["lane8"]["excluded"]],
        nativePins={
            k: baseline["pins"][k] for i in incomplete for k in pending[i]["keys"]
        },
        controls=read(T / "controls"),
        bounds=read(T / "bounds"),
        tsukioka=previous["tsukioka"],
        kuroishi=previous["kuroishi"],
        closed={
            i: x["bound"]["actual"]
            for i, x in previous["results"].items()
            if x.get("bound")
        },
    )
    dump(inp.R155, inp.stamped(inp.R155, d))


if __name__ == "__main__":
    publish()
