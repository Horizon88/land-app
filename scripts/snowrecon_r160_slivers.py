"""Supplement the frozen census without removing previously tested shapes."""

from snowrecon_r160 import *
from snowrecon_r160_rules import PUBLIC, measure, stops


def layers():
    import snowrecon_otaru_r142 as a

    b = read(inp.HOK_B71_CENSUS)
    lane = set(read(inp.R159)["lane"]["members"])
    gs, stop, _ = load("one")
    for card in read(inp.HOK_B71_R5)["cards"]:
        for k, v in card["parcels"]["current"].items():
            if k in stop and v.get("geometry"):
                gs[k] = sh.geometry.shape(v["geometry"])
    shapes = {}
    for f in sorted(T.glob("01???")):
        shapes.update(load(f.name))
    codes = {f.name for f in T.glob("01???")}
    assert len(codes) == 10, codes
    rows = {}
    selected = {}
    for k, x in b["lots"].items():
        tag = x["stop"]
        if tag not in PUBLIC:
            continue
        z = x["overlaps"][tag]
        v = measure(z["m2"], z["length"], x["area"])
        if v["width"] > 5:
            continue
        reason = "outside corridor towns"
        if k in lane:
            reason = "lane 10"
        elif x["code"] in codes or k in stop:
            reason = "extension" if k in stop else "corridor"
            selected[k] = shapes[k] if k in shapes else gs[k]
        rows[k] = dict(
            code=x["code"], area=x["area"], old=tag, original=v, scope=reason
        )
    assert len(rows) == 2435
    print(collections.Counter(x["scope"] for x in rows.values()), flush=True)
    save("selected", selected)
    mask = sh.box(*sh.total_bounds(list(selected.values()))).buffer(0.001)
    for name in PUBLIC:
        source = (
            a.D / "A45shp.zip"
            if name == "A45"
            else Path.home() / ".cache/snowrecon/hok-b71-r5/A13-15_01_GML.zip"
        )
        assert sha(source.read_bytes()) == b["sources"][source.name]["sha256"]
        tree = sh.STRtree(
            list(a.layer(source, mask, code="SectionofUnit"))
            if name == "A45"
            else a.load_kind(source, name, mask, simplify=False, windowed=True)
        )
        for k, g in selected.items():
            cut = local(
                sh.union_all(
                    [
                        g.intersection(h)
                        for h in tree.geometries.take(
                            tree.query(g, predicate="intersects")
                        )
                    ]
                )
            )
            x = rows[k]
            x.setdefault("sources", {})[name] = measure(cut.area, cut.length, x["area"])
        print(name, flush=True)
    for k in selected:
        x = rows[k]
        x["blocked"] = stops(x["sources"])
        print(k[:9], x, flush=True) if x["scope"] == "extension" else None
    write(T / "audit", rows)


if __name__ == "__main__":
    layers()


def regroup():
    audit = read(T / "audit")
    s = load("selected")
    lane = set(read(inp.R159)["lane"]["members"])
    admitted = {
        k for k, v in audit.items() if v["scope"] == "corridor" and not v["blocked"]
    }
    old = read("docs/snowrecon_r160_census.json")
    shapes = {}
    for f in sorted(T.glob("01???")):
        shapes.update(load(f.name))
    adj = collections.defaultdict(set)
    eligible = set(admitted)
    for path in [inp.HOK_B71_R4_CENSUS, inp.R151_CENSUS]:
        d = read(path)
        ids = d["ids"]
        eligible.update(ids)
        for i, j in d["edges"]:
            u, v = ids[i], ids[j]
            if u in shapes and v in shapes and not lane.intersection([u, v]):
                adj[u].add(v)
                adj[v].add(u)
    eligible.difference_update(lane)
    names = sorted(shapes)
    z = local(np.array([shapes[k] for k in names]))
    tree = sh.STRtree(z)
    for k in sorted(admitted):
        a = local(s[k])
        contacts = audit[k]["contacts"] = {}
        for j in sorted(tree.query(a, predicate="dwithin", distance=5)):
            v = names[j]
            if v == k:
                continue
            b = z[j]
            edge = a.boundary.intersection(b.boundary).length
            gap = a.distance(b)
            overlap = a.intersection(b).area
            connected = v in eligible and (edge > 0 or overlap > 0)
            contacts[v] = dict(
                gap=gap,
                edge=edge,
                overlap=overlap,
                eligible=v in eligible,
                connected=connected,
            )
            if connected:
                adj[k].add(v)
                adj[v].add(k)
    groups = {}
    extra = {}
    read_first = read(inp.R160)["first"]["results"]
    for k in sorted(admitted):
        groups["lot/" + k] = [k]
    seen = set()
    for k in sorted(admitted):
        if k in seen:
            continue
        component = set()
        q = [k]
        while q:
            v = q.pop()
            if v in component:
                continue
            component.add(v)
            q.extend(adj[v] - component)
        seen.update(component)
        key = "block/" + k if len(component) > 1 else "lot/" + k
        groups[key] = sorted(component)
        for i in component & admitted:
            audit[i]["block"] = key
    for k, x in audit.items():
        if x["scope"] != "extension" or x["blocked"]:
            continue
        shapes[k] = s[k]
        for card in read(inp.HOK_B71_R4)["covers"]:
            if k in card["contacts"]:
                x.setdefault("contacts", {})[card["id"]] = card["contacts"][k]
        for i, y in old["rows"].items():
            if not y.get("original"):
                continue
            ids = [old["ids"][v] for v in old["members"][i]]
            if k in ids:
                continue
            g = sh.geometry.shape(read_first[i]["geometry"])
            a, b = local(g), local(s[k])
            gap = a.distance(b)
            if gap > 5:
                continue
            tag = "extension/" + i + "/" + k
            x.setdefault("extensions", {})[i] = dict(
                gap=gap,
                shared=a.boundary.intersection(b.boundary).length,
                count=len(ids) + 1,
                outcome=tag if len(ids) < 5 else "five lot cap",
            )
            if len(ids) < 5:
                groups[tag] = ids + [k]
                extra[tag] = a.union(b)
    print(
        collections.Counter(k.split("/")[0] for k in groups),
        max(map(len, groups.values())),
        flush=True,
    )
    geoms = {
        k: extra[k] if k in extra else local(sh.union_all([shapes[i] for i in v]))
        for k, v in groups.items()
    }
    assert not lane.intersection(itertools.chain(*groups.values()))
    save("groups", (groups, geoms, audit))
