"""Join the audit, native replay, road evidence and travel for diagnostic cards."""

from snowrecon_r160_fit import *
from snowrecon_r151_report import travel
import snowrecon_hok_b71_r2_measure as view
from snowrecon_r160_proof import point


def controls():
    files.update(load("allfiles"))
    c = m.replay_controls()
    c["otaruRoad"] = read(inp.OTARU_R142)["rows"][0]["road"]
    c["fine"] = next(
        x["fine"]["gain"]
        for k, x in read(inp.R157)["rows"].items()
        if k.startswith("54cf1ab6")
    )
    a = read(inp.R158)
    x = next(x for x in a["rows"].values() if x.get("config") == "3555227")
    site = sh.union_all([sh.geometry.shape(a["shapes"][k]) for k in x["members"]])
    needed = [k for k in keys(site) if k not in files]
    write(T / "controlkeys", needed)
    assert len(needed) + len(read(T / "dem")) <= 1500
    acquire(needed)
    pins = read(inp.R149)["a4"]["pins"]
    assert all(sha(files[k].read_bytes()) == pins[k] for k in keys(site))
    votes = m.lidar.summary(
        native.batched(site, m.lidar.surface(site), [x["point"]])[0].tolist()
    )
    print("aka", votes["median"], votes["p25"], flush=True)
    assert np.allclose(
        [votes["median"], votes["p25"]], [x["median"], x["p25"]], rtol=0, atol=1e-6
    )
    c["aka"] = [votes["median"], votes["p25"], x["road"]]
    write(T / "control", c)


def cards():
    files.update(load("allfiles"))
    d = read(T / "fit")
    tree, refs, used = load("network")
    a, g, ids, *_ = load("blocks")
    screen = read(T / "corridors")
    order = sorted(
        d, key=lambda i: (d[i]["margin"] / (d[i]["limit"] or 30), d[i]["road"], i)
    )
    cards = []
    parts = {}
    points = []
    replay = []
    for f in T.glob("01???"):
        parts.update(load(f.name))
    samples = read(T / "samples")
    for k in order[:20] + [i for i in order if "line" in d[i]]:
        x = d[k]
        z = g[k]
        pt = local(sh.Point(x["point"]))
        base = x["point"]
        assert abs(pt.distance(tree.geometries[tree.nearest(pt)]) - x["road"]) < 1e-6
        if len(cards) < 10:
            for i in ids[k]:
                assert bounds(local(parts[i])) == {
                    key: v for key, v in samples[i].items() if key != "snow"
                }
            assert json.loads(json.dumps(test(z, screen[k], tree, refs))) == x
            replay.append(k)
        geom = sh.union_all([parts[i] for i in ids[k]])
        centre = m.belt.distances(geom)
        origin = geo(z)
        raw, tf, *_ = m.lidar.surface(origin)
        px, py = ~tf * m.core.transformer(4326, 3857)(*base)
        elevation = float(map_coordinates(raw, [[py - 0.5], [px - 0.5]], order=1)[0])
        assert math.isfinite(elevation)
        points.append(dict(base=list(pt.coords[0]), z=elevation))
        cards.append(
            dict(
                id=m.r.gid(geom),
                key=k,
                point=base,
                km=centre,
                geometry=sh.geometry.mapping(geom),
                town=read(inp.R151_CENSUS)["towns"][a[k]["towns"][0]]["name"],
                count=len(ids[k]),
                area=z.area,
                band=int(min(centre.values()) // 10) * 10,
            )
        )
    print("replayed", replay, flush=True)
    assert len(set(x["id"] for x in cards)) == len(cards)
    travel(cards, [])
    write(T / "triples", points)
    view.views()
    estimates = m.depths({m.opp.snow.mesh_code(*x["point"][::-1]) for x in cards})
    for x, t in zip(cards, read(T / "ranked")):
        x["snow"] = m.snow(x["point"], t["z"], "Shiribeshi", estimates)
        x["view"] = t["view"]
    print(collections.Counter(x["snow"]["live"] for x in cards))
    write(T / "cards", dict(cards=cards, replay=replay, order=order))


def coverage():
    a, g, ids, *_ = load("blocks")
    tree, refs, used = load("network")
    data = read(T / "corridors")
    fits = read(T / "fit")
    polygons = {}
    towns = {}
    band = {}
    for f in sorted(T.glob("01???")):
        shapes = load(f.name)
        for key in shapes:
            towns[key] = f.name
        polygons.update(shapes)
    rows = {}
    lots = collections.defaultdict(set)
    tested = set()
    for i in fits:
        tested.update(ids[i])
    c = read(inp.R159)
    for code, v in c["extents"].items():
        for b in range(0, 80, 10):
            rows[code + "/" + str(b)] = dict(
                name=c["towns"][code]["name"], screened=0, unresolved=0, sets=0, m2=0
            )

    def tag(k):
        if k not in band:
            km = min(m.belt.distances(polygons[k]).values())
            band[k] = towns[k] + "/" + str(10 * int(km // 10))
        return band[k]

    for i, x in a.items():
        if i.startswith("A"):
            continue
        for label in set(tag(k) for k in ids[i]):
            y = rows[label]
            y["screened"] += 1
            if i in fits:
                y["sets"] += 1
            if "unresolved" in data.get(i, {}).get("status", ""):
                y["unresolved"] += 1
    for k in sorted(tested):
        poly = local(polygons[k])
        segments = tree.geometries[tree.query(poly, predicate="dwithin", distance=1000)]
        if len(segments):
            cut = poly.intersection(
                sh.union_all(sh.buffer(segments, 1000, quad_segs=128))
            )
            lots[tag(k)].add(k)
            rows[tag(k)]["m2"] += cut.area
    for label, group in lots.items():
        rows[label]["lots"] = len(group)
    print([x for x in rows.items() if x[1]["sets"]], flush=True)
    write(T / "area", rows)


def publish():
    files.update(load("allfiles"))
    d = read(T / "cards")
    a, g, ids, *_ = load("blocks")
    tree, refs, used = load("network")
    d.update(
        controls=read(T / "control"),
        first=read(T / "proof"),
        area=read(T / "area"),
        results=read(T / "corridors"),
        samples=read(T / "samples"),
        trials=read(T / "fit"),
        below=[],
        passes=[],
    )
    for x in d["cards"]:
        k = x["key"]
        z = g[k]
        lines = tree.geometries[tree.query(z, predicate="dwithin", distance=1000)]
        x["corridor"] = sh.geometry.mapping(
            geo(z.intersection(sh.union_all(sh.buffer(lines, 1000, quad_segs=128))))
        )
        x["roadGeometry"] = [sh.geometry.mapping(geo(h)) for h in lines]
    packet = read(inp.R158)
    d["reviews"] = {
        k: dict(
            point=x["point"],
            town=x["town"],
            road=x["road"],
            penalty=x["road"] - 1000,
            count=x["count"],
            travel=x["travel"],
            status="road review with penalty",
        )
        for k, x in packet["rows"].items()
    }
    census = read("docs/snowrecon_r160_census.json")
    old = {
        v["original"][0][4:]: k
        for k, v in census["rows"].items()
        if v.get("original") and v["original"][0].startswith("151/")
    }
    origins = {
        x["id"]: x["base"]["point"]
        for x in read(inp.HOK_B71)["ledger"]
        if x.get("stage") == "road"
    }
    for x in read(inp.R151)["backup"]["rows"]:
        if x["gate"] == "road" and x["source"] == "B71.1" and x["ref"] in old:
            d["reviews"][x["ref"]] = dict(
                point=origins[x["ref"]],
                town=x["town"],
                road=x["road"],
                penalty=x["road"] - 1000,
                count=x["count"],
                travel=x["travel"],
                status="road review with penalty",
            )
    d["newDEM"] = read(T / "dem") + read(T / "controlkeys")
    d["newRoad"] = read(T / "extra") + read(T / "second")
    d["disk"] = (T / "disk").read_text().splitlines()
    tiles = set(used)
    for i in load("ordered"):
        if i[0] != "A":
            tiles.update(keys(geo(g[i])))
    d["pins"] = {k: sha(files[k].read_bytes()) for k in sorted(tiles) if k in files}
    d["pins"].update(
        {
            k: read(inp.R149)["a4"]["pins"][k]
            for k in d["newDEM"]
            if k in read(T / "controlkeys")
        }
    )
    for i, y in d["first"]["results"].items():
        row = census["rows"][i]
        ref = (row["original"] or row["extensions"])[0][4:]
        if ref not in d["reviews"]:
            ref = next(
                z["original"][0][4:]
                for z in census["rows"].values()
                if "151/" + ref in z.get("original", [])
            )
        y["reference"] = ref
        y["geometry"] = sh.geometry.mapping(geo(g[i]))
    write(inp.R160, inp.stamped(inp.R160, d))


def verify_cached():
    files.update(load("allfiles"))
    d = read(inp.R157)
    x = next(x for k, x in d["rows"].items() if k.startswith("54cf1ab6"))
    site = sh.union_all(
        [sh.geometry.shape(d["parcels"][k]["geometry"]) for k in x["lots"]]
    )
    grid, tf, _ = native.r3.masked(site, *m.lidar.surface(site)[:2], 3)
    xy = sh.get_coordinates(local(sh.LineString(x["fine"]["line"])))
    u, v = ~tf * tuple(xy.T)
    gain = float(np.diff(map_coordinates(grid, [v - 0.5, u - 0.5], order=1))[0])
    print(gain)
    assert abs(gain - 83.73184810582035) < 1e-6
    d = read(inp.R160)
    tree, _ = network(d["first"]["pins"], files)
    for k, x in d["reviews"].items():
        p = local(sh.Point(x["point"]))
        gap = tree.geometries[tree.nearest(p)].distance(p)
        assert abs(gap - x["road"]) < 1e-6, (k, gap, x["road"])
    print("all 246")


if __name__ == "__main__":
    publish()
    verify_cached()
