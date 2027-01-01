"""Whole-lot intersections in metres. Retain exclusions before forming components."""

from snowrecon_b71_r6_measure import *
import snowrecon_hok_b71_r4 as r
import snowrecon_honshu_ledger as ledger
import re


@lru_cache(None)
def prior_ids():
    allrows = {}
    for p, pin in read(SCOPE)["prior"].items():
        raw = Path(p).read_bytes()
        assert digest(raw) == pin
        for k in set(re.findall(rb'"([0-9a-f]{64})"', raw)):
            allrows.setdefault(k.decode(), p)
    return allrows


def features(pref, zone):
    if pref == "01":
        root = Path.home() / ".cache/snowrecon"
        src = root / "hok-b71-r5"
        other = root / "r142"
        a45 = other / "A45shp.zip"
        a09 = other / "A09.zip"
        a29 = other / "A29.zip"
    else:
        src = T if pref in ("03", "05") else s.ROOT
        a45 = T / f"A45-24_{pref}_SHP.zip"
        a09 = T / f"A09-18_{pref}_GML.zip"
        a29 = T / f"A29-19_{pref}_GML.zip"
    a13 = src / f"A13-15_{pref}_GML.zip"
    a12 = src / f"A12-15_{pref}_GML.zip"
    for name, p, suffix in [
        ("protection", a13, "10.shp"),
        ("national", a13, "08.shp"),
        ("A45", a45, "sectionofunit.shp"),
        ("A13", a13, "09.shp"),
        ("A12", a12, "05.shp"),
        ("farmland", a12, "06.shp"),
        ("A09", a09, ".shp"),
        ("A29", a29, ".shp"),
    ]:
        parts = list(r.prior.layer(p, zone) if name in ("A09", "A29") else r.vector(p, zone, suffix))
        fragments = []
        for g in parts:
            if sh.get_num_coordinates(g) < 500:
                fragments.append(g)
                continue
            x, y, u, v = g.bounds
            for a in range(int(x * 40), int(u * 40) + 1):
                for b in range(int(y * 40), int(v * 40) + 1):
                    q = sh.clip_by_rect(g, a / 40, b / 40, (a + 1) / 40, (b + 1) / 40)
                    if not q.is_empty:
                        fragments.append(q if q.is_valid else q.buffer(0))
        yield name, sh.STRtree(fragments)
    if pref != "01":
        assert s.sha(s.ROOT / (pref + ".gis")) == sweep["sha256"][pref + ".gis"]
        yield "forest2025", s.g.forest(pref)[0]
    yield "operating", sh.STRtree([sh.geometry.shape(x["geometry"]) for x in read(T / "ops")])
    if pref != "01" and not (T / "north").is_file():
        return
    for k, v in read(T / ("hok" if pref == "01" else "north"))["layers"].items():
        yield k, sh.STRtree(sh.from_wkb(v))


def land(pref):
    seen = prior_ids()
    shapes = {}
    records = {}
    codes = defaultdict(dict)
    for x in read(T / "hits").values():
        if x["code"][:2] != pref:
            continue
        for k, v in x["rows"].items():
            shapes[k] = sh.geometry.shape(v["geometry"])
            records[k] = dict(
                code=x["code"], index=v["index"], layers={}, prior="sweep" if v["prior"] else seen.get(k)
            )
    for k, v in records.items():
        codes[v["code"]][v["index"]] = k
    if pref != "01":
        for code, ix in codes.items():
            with (s.ROOT / (code + ".lots")).open() as f:
                for j, line in enumerate(f):
                    if j not in ix:
                        continue
                    label = json.loads(line)[0]
                    fp = ledger.fingerprint(code, [label])
                    if fp in seen:
                        records[ix[j]]["prior"] = seen[fp]
    if not shapes:
        write(T / ("land" + pref), {})
        return
    keys = list(shapes)
    gs = np.array(list(shapes.values()), dtype=object)
    zone = sh.box(*sh.total_bounds(gs)).buffer(0.0001)
    local = r.local(gs)
    for k, g in zip(keys, local):
        records[k]["area"] = g.area
    for name, tree in features(pref, zone):
        guard()
        xx = s.core.to_metres(gs, 6678) if name == "forest2025" else gs
        a, b = tree.query(xx, predicate="intersects")
        batch = defaultdict(list)
        for i, j in zip(a, b):
            batch[i].append(j)
        for i, ids in batch.items():
            g = sh.union_all(sh.intersection(tree.geometries[ids], xx[i]))
            if name != "forest2025":
                g = r.local(g)
            if g.area > 0:
                records[keys[i]]["layers"][name] = dict(m2=g.area, strip=g.buffer(-2.5).is_empty)
        print(pref, name, len(batch), flush=True)
    for k, v in records.items():
        v["stop"] = (
            "earlier footprint"
            if v["prior"]
            else next(
                (
                    name
                    for name in (
                        "protection",
                        "national",
                        "forest2025",
                        "A45",
                        "operating",
                        "development",
                        "building",
                    )
                    if name in v["layers"]
                    and (name not in ("national", "forest2025", "A45") or not v["layers"][name]["strip"])
                ),
                None,
            )
        )
    write(T / ("land" + pref), records)
    print(pref, Counter(v["stop"] for v in records.values()), flush=True)


def buildings():
    d = read(T / "north")
    for pref in ("02", "03", "05", "06"):
        records = read(T / ("land" + pref))
        shapes = {}
        for x in read(T / "hits").values():
            if x["code"][:2] == pref:
                shapes.update({k: sh.geometry.shape(v["geometry"]) for k, v in x["rows"].items()})
        records = {k: records[k] for k in shapes}
        keys = list(shapes)
        gs = np.array(list(shapes.values()), dtype=object)
        for name, wkbs in d["layers"].items():
            tree = sh.STRtree(sh.from_wkb(wkbs))
            idx = defaultdict(list)
            for i, j in zip(*tree.query(gs, predicate="intersects")):
                idx[i].append(j)
            for i, js in idx.items():
                hit = r.local(sh.union_all(sh.intersection(gs[i], tree.geometries[js])))
                if hit.area:
                    t = records[keys[i]]
                    t["layers"][name] = dict(m2=hit.area, strip=hit.buffer(-2.5).is_empty)
                    if name != "derelict" and not t["stop"]:
                        t["stop"] = name
        write(T / ("final" + pref), records)
    write(T / "final01", read(T / "land01"))
