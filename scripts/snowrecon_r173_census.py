"""Offline Otaru approach window. Freeze before native measurements."""

import json, hashlib, re
from itertools import combinations
from collections import defaultdict
from snowrecon_r172 import data, CACHE, DOC
from snowrecon_r160_roads import network, local, sh, m
from snowrecon_crb_belt import fingerprint
from snowrecon_field102 import permitted_footprint


def roads():
    files = {}
    pins = {}
    for k, h in data("otaru_r143")["access"]["tiles"].items():
        f = CACHE / "r143" / k.replace("/", "-")
        if k in data("otaru_r142")["rdcl"] and f.is_file() and f.stat().st_size:
            assert hashlib.sha256(f.read_bytes()).hexdigest() == h
            files[k] = f
            pins[k] = h
    tree, refs = network(files, files)
    return tree, refs, pins


def history(groups, geoms):
    byhash = defaultdict(set)
    seen = defaultdict(set)
    for g, z in zip(groups, geoms):
        for h in (m.r.gid(z), fingerprint(z), m.few.c.digest(z)):
            byhash[h].add(g)
    ids = set().union(*groups)

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                yield from walk(v)
        if isinstance(x, list):
            if 1 <= len(x) <= 5 and all(isinstance(k, str) and k in ids for k in x):
                yield tuple(sorted(x))
            else:
                for v in x:
                    yield from walk(v)

    for p in sorted(DOC.glob("snowrecon_*.json")):
        if p.stem.startswith(("snowrecon_r173", "snowrecon_us", "snowrecon_honshu")):
            continue
        raw = p.read_bytes()
        for h in byhash:
            if h.encode() in raw:
                for g in byhash[h]:
                    if len(g) > 1 or re.search(
                        rb'"(?:shape|fingerprint|shape_hash|id)"\s*:\s*"'
                        + h.encode()
                        + b'"',
                        raw,
                    ):
                        seen[g].add(p.stem)
        if any(k.encode() in raw for k in seeds_of(groups)):
            for g in walk(json.loads(raw)):
                if g in groups:
                    seen[g].add(p.stem)
    return seen


def seeds_of(groups):
    return [g[0] for g in groups if len(g) == 1]


def census():
    a = data("otaru_r142")
    tree, refs, pins = roads()
    lots = {}
    gs = {}
    for k, x in sorted(a["parcels"].items()):
        z = sh.geometry.shape(x["geometry"])
        assert m.few.c.digest(z) == k
        p = local(z)
        i = tree.nearest(p)
        d = p.distance(tree.geometries[i])
        row = lots[k] = dict(road=d, source=refs[i], area=p.area)
        assert abs(p.area - x["area"]) < 1e-5
        if x["overlaps"]:
            row.update(
                pending=x["overlaps"],
                reason="Need original forest polygon to trim and reconnect remainder",
            )
            continue
        assert not any(
            x["zones"][s]
            for s in ["hoan", "kokuyu", "A45 国有林", "道有林 (municipal absence)"]
        )
        assert (
            not x["building_m2"]
            and not x["blocks"]
            and x["kind"] == "clearable"
            and min(x["piste_m"], x["area_m"], x["lift_m"]) > 0
        )
        assert permitted_footprint(p, {})[0].equals(p)
        gs[k] = z
    edges = []
    for u, v in combinations(gs, 2):
        cut = gs[u].intersection(gs[v])
        if cut.length and local(cut).buffer(-2.5).is_empty:
            edges.append((u, v))
    # Two closest approaches. 600 m is a sampling window only.
    seeds = {k for k in gs if lots[k]["road"] <= 600}
    groups = set()

    def visit(g):
        if tuple(sorted(g)) in groups:
            return
        groups.add(tuple(sorted(g)))
        if len(g) < 5:
            for edge in edges:
                if len(g.intersection(edge)) == 1:
                    visit(g.union(edge))

    for k in seeds:
        visit({k})
    groups = sorted(groups, key=lambda g: (len(g), g))
    geoms = [sh.union_all([gs[k] for k in g]) for g in groups]
    seen = history(groups, geoms)
    sets = {}
    for g, z in zip(groups, geoms):
        h = m.r.gid(z)
        assert h not in sets
        sets[h] = dict(members=g, prior=sorted(seen[g]))
    return dict(
        archive=a["archive"],
        roads=pins,
        lots=lots,
        seeds=sorted(seeds),
        edges=edges,
        sets=sets,
    )


if __name__ == "__main__":
    d = census()
    print(len(d["sets"]), sum(not v["prior"] for v in d["sets"].values()))
    (DOC / "snowrecon_r173_census.json").write_text(
        json.dumps(d, indent=2, ensure_ascii=False) + "\n"
    )
