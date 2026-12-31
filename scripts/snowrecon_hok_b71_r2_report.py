"""Offline report and replay. No registry fields or raw cadastral records."""

from snowrecon_hok_b71_r2_measure import *

LEDGER = OUT2.replace(".json", "_ledger.json")


def restore():
    # Rehydrate from the published ledgers without new network traffic.
    data = read(OUT2)
    ledger = read(LEDGER)
    for k, v in ledger["pins"].items():
        assert m.digest(location(k)) == v, k
    parse()
    osm()
    lots()
    dump(T / "ranked", ledger["triples"])
    dump(T / "measured", ledger["measured"])
    front = {}
    for x in data["frontier"]:
        r = x["road"]
        r.pop("publicSeparationLowerBound")
        r.pop("nearbyFeature")
        front[x["id"]] = r
    dump(T / "front", dict(data=front))


def verify():
    setup()
    init()
    old.batch.compile_solver()
    for key, x in read(T / "measured").items():
        assert m.r.gid(old.shape(x["row"])) == key
        y = native_cover(x["row"], False)
        assert json.loads(json.dumps(y)) == {
            k: v for k, v in x.items() if k not in ("row", "triples", "previous")
        }, key
        print(key[:12], x["stage"])
    items = read(T / "ranked")
    for j, r in read(T / "front")["data"].items():
        assert public(items[int(j)]["point"], False) == r
    print("34 covers and 20 road searches reproduced")


def evidence():
    from snowrecon_r144 import resorts
    from snowrecon_yubari_ring import getting_there

    setup()
    init()
    cards = []
    shapes = {}
    for key, x in read(T / "measured").items():
        if x["stage"] != "snow":
            continue
        row = x["row"]
        site = old.shape(row)
        members = [old.ids[j] for j in row]
        code = old.d["lots"][members[0]]["code"]
        near = sorted((local(site).distance(local(h)), name) for name, h in resorts())[:3]
        contacts = old.report.contacts(code, site, members)
        for k, v in contacts.items():
            v["screen"] = (
                (old.d["lots"][k]["stop"] or "eligible")
                if k in old.d["lots"]
                else "outside belt or below 30%"
            )
        terrain = m.free.sites.detail(site, x["station"])
        terrain.pop("steep", None)
        cards.append(
            dict(
                id=key,
                lots=members,
                members=[sh.geometry.mapping(old.g[j]) for j in row],
                area=local(site).area,
                town=old.d["towns"][code]["town"],
                contacts=contacts,
                resorts=near,
                terrain=terrain,
                osm=osm_info(local(sh.Point(x["base"]["point"]))),
                **x
            )
        )
        shapes[key] = site
        print(key, len(contacts), near)
    items = read(T / "ranked")
    for j in frontier(items):
        item = items[j]
        shapes[str(j)] = geo(sh.LineString([item["base"], item["end"]]).buffer(10))
    folder = Path.home() / ".cache/snowrecon/story/access"
    access = old.report.prior.access
    access.sources(folder)
    table = access.build(
        folder, [("p1-wholesite", [[k, None, None, sh.geometry.mapping(g)] for k, g in shapes.items()])]
    )
    travel = {k: getting_there(g, table, k) for k, g in shapes.items()}
    for x in cards:
        x["travel"] = travel.pop(x["id"])
    dump(T / "evidence", dict(cards=cards, travel=travel))


def reconcile_queue(c, previous):
    import itertools

    ids = eligible(c)
    held = {ids.index(k) for k in isolation(c)}
    terms = {tuple(row): v for row, v in c["terms"]}
    level = {(j,) for j in held}
    counts = collections.Counter()
    incomplete = {tuple(sorted(x["group"])) for x in previous["ledger"] if x["stage"] == "void"}
    for n in range(1, 6):
        for row in level:
            if ",".join(map(str, row)) in c["aliases"]:
                continue
            x = [c["lots"][ids[j]] for j in row]
            area = sum(t["area"] for t in x) - sum(
                terms.get(p, 0) for size in range(2, n + 1) for p in itertools.combinations(row, size)
            )
            b = bounds([f(v) for f, v in zip((min, max, min, min, max, max), zip(*(t["z"] for t in x)))])
            if area >= 30000 and b["length"] >= 300:
                counts["queue" if b["relief"] >= 145 else "unresolved"] += 1
            if row in incomplete:
                counts["incomplete"] += 1
        if n < 5:
            level = {
                tuple(sorted(row + (j,)))
                for row in level
                for i in row
                for j in c["edges"][i]
                if j not in row
            }
    outside = read(T / "defer")
    totals = {
        k: sum(v for a, v in c["counts"].items() if a.endswith("/" + k)) for k in ["queue", "unresolved"]
    }
    totals["incomplete"] = len(incomplete)
    assert all(
        read_dist <= 1300 for i, (read_dist, _) in enumerate(read(T / "lots")["distances"]) if i in held
    )
    return {
        k: dict(total=v, contact=counts[k], outside=outside[k], buffer=v - counts[k] - outside[k])
        for k, v in totals.items()
    }


def layer(pt):
    p = local(sh.Point(pt))
    lines = roads()[0]
    region = p.buffer(2200)
    segs = lines.geometries.take(lines.query(region, predicate="intersects"))
    buf = sh.union_all(sh.intersection(segs, region)).buffer(1300).intersection(p.buffer(900))
    return sh.geometry.mapping(geo(buf.simplify(2)))


def nearby_feature(road):
    """Context only. No shared identifiers between OSM and GSI."""
    point = road["osm"]["point"]
    p = local(sh.Point(point))
    hits = []
    for k in m.road_keys(point, 50):
        assert k in road["tested"]
        f = location(k)
        for x in read(f)["features"] if f.stat().st_size else []:
            if x["geometry"]["type"] != "LineString":
                continue
            gap = p.distance(local(sh.geometry.shape(x["geometry"])))
            if gap <= 50:
                props = x["properties"]
                assert not m.few.b.scan.public_rdcl(props)
                hits.append(dict(m=gap, kind=props.get("rdCtg"), type=props.get("type")))
    return min(hits, key=lambda x: x["m"], default=None)


def build():
    init()
    c = old.d
    evidence = read(T / "evidence")
    items = read(T / "ranked")
    measured = read(T / "measured")
    covers_data = read(T / "covers")
    native = read(T / "profiles")
    zone_data = read(T / "cells")
    front = read(T / "front")
    coverpins = read(T / "coverpins")
    for x in evidence["cards"]:
        x["buffer"] = layer(x["base"]["point"])
    rows = []
    for j in frontier(items):
        x = items[j]
        r = front["data"][str(j)]
        z = native["data"][j].get("base")
        b = m.snow(x["point"], z if z is not None else x["z"], "Shiribeshi", old.snow_values())
        assert x["point"][0] < 141.6 and r["m"] > r["osm"]["m"]
        r["nearbyFeature"] = nearby_feature(r)
        r["publicSeparationLowerBound"] = r["m"] - r["osm"]["m"]
        rows.append(
            dict(
                id=str(j),
                triple=x,
                cover=covers_data[j],
                profile=native["data"][j],
                road=r,
                base=b,
                label=old.label(b),
                elevation="DSM" if z is None else "DEM1A",
                travel=evidence["travel"][str(j)],
                buffer=layer(x["point"]),
                lift=list(geo(sh.LineString([x["base"], x["end"]])).coords),
                track=list(geo(sh.LineString(x["path"])).coords),
            )
        )
    counts = collections.Counter(
        "uncached" if "reason" in p else "void" if p["missing"] else "complete" for p in native["data"]
    )
    tiles = {k: v for src in [front, coverpins, native] for k, v in src["pins"].items()}
    for k, v in tiles.items():
        assert m.digest(location(k)) == v
    ledger = dict(
        zone=zone_data,
        lots=read(T / "lots"),
        replay=read(T / "replay"),
        measured=measured,
        triples=items,
        covers=covers_data,
        profiles=native["data"],
        rank=sorted(range(len(items)), key=lambda j: rank(items[j])),
        pins=dict(sorted(tiles.items())),
        errors={k: v for src in [front, coverpins, native] for k, v in src["requests"].items()},
    )
    dump(LEDGER, m.inp.stamped(LEDGER, ledger))
    summary = dict(
        cards=evidence["cards"],
        frontier=rows,
        discrepancies=[x["id"] for x in rows if x["road"]["osm"]["m"] <= 1000 < x["road"]["m"]],
        controls=zone_data["control"],
        queue=reconcile_queue(c, read(OUT)),
        profiles=counts,
        towns={k: [v["town"], zone_data["ha"].get(k, 0)] for k, v in c["towns"].items()},
        bands=ledger["lots"]["counts"],
        cells=collections.Counter(x["reason"] for x in zone_data["cells"].values()),
        stages=collections.Counter(x["stage"] for x in measured.values()),
        newDEM=len(list(cache.glob("dem1a*"))),
        newRoad=len(list(cache.glob("16-*"))),
    )
    print(summary["queue"], counts, summary["cells"], summary["stages"])
    dump(OUT2, m.inp.stamped(OUT2, summary))


if __name__ == "__main__":
    if "--rebuild" in sys.argv:
        online = "--fetch" in sys.argv
        for step in [parse, osm, zone, lots, raster, population, replay, search, covers, views]:
            step()
        for step in [measure_covers, road_front, native_lines]:
            pins2.clear()
            requests.clear()
            step(online)
    with patch("socket.socket.connect", side_effect=RuntimeError("offline")):
        if "--native" in sys.argv or "--rebuild" in sys.argv:
            if "--rebuild" not in sys.argv:
                restore()
            verify()
            if "--rebuild" not in sys.argv:
                sys.exit()
            evidence()
        build()
