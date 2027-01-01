"""Rebuild each retained high corner with its one- and two-edge additions."""

from gaps105 import *
from blocks import compare, prior, same, contact
from mechanics102 import combos
from diff105 import travel_for, evaluate, safe
import layouts


def county(c, roots, layers, ski):
    geo = dict(rows(c))
    keys = list(geo)
    idx = sh.STRtree(list(geo.values()))
    old = prior()
    known = {int(i) for b in cards if b["county"] == c for i in b["parts"]}
    attrs = {}
    links = defaultdict(set)
    lots = {}
    sites = []

    def record(i):
        if i in lots:
            return
        p = geo[i]
        neighbours = sorted(
            keys[j] for j in idx.query(p, predicate="intersects") if keys[j] != i
        )
        need = sorted(set(neighbours + [i]) - attrs.keys())
        if need:
            attrs.update(compare(c, need))
        pid, key, kind = attrs[i]
        near = min(p.distance(g) for g in ski.values())
        _, sources = permitted_footprint(p, masks(p, layers))
        note = (
            "#669"
            if i in known
            else old.get(pid, "missing parcel key" if not pid else "" if key else kind)
        )
        lots[i] = dict(
            kind=kind,
            prior_or_limit=note,
            sources=sources,
            nearest_m=near,
            neighbours=[],
            built="unknown",
            value="unknown",
            rule10="unresolved",
        )
        for j in neighbours:
            q = geo[j]
            large = sh.get_num_coordinates(q) > 500
            r = contact(
                p,
                (
                    polygon(sh.clip_by_rect(q, *p.envelope.buffer(50).bounds))
                    if large
                    else q
                ),
            )
            if large and r["depth_m"] >= 49:
                r["depth_lower_bound"] = True
            eq = same(key, attrs[j][1])
            if eq and r["connected"]:
                links[i].add(j)
            lots[i]["neighbours"].append(dict(feature=j, same=eq, **r))

    for i in roots:
        record(i)
        for j in sorted(links[i]):
            record(j)
            for k in sorted(links[j]):
                record(k)
    distances = {str(i): transform(ll, geo[i]) for i in lots}
    for parts in combos(sorted(lots), links, set(roots)):
        reason = next(
            (lots[i]["prior_or_limit"] for i in parts if lots[i]["prior_or_limit"]), ""
        )
        over = [i for i in parts if any(d["trim"] for d in lots[i]["sources"].values())]
        p = sh.union_all([geo[i] for i in parts])
        key = "+".join(map(str, parts))
        distances[key] = transform(ll, p)
        a = dict(
            parts=parts, over=over, rule10="unresolved", candidate=False, limit=reason
        )
        if over:
            a["status"] = "survey only"
        elif reason:
            a["status"] = reason
        else:
            names = ["ID|" + c + "|" + str(i) for i in parts]
            a["terrain"] = evaluate(
                p,
                names,
                {n: dict(cuts=lots[i]["sources"]) for n, i in zip(names, parts)},
                2,
            )
            a["status"] = a["terrain"]["status"]
        sites.append(a)
    travel = travel_for(distances)
    for i, r in lots.items():
        r["travel"] = travel[str(i)]
    for a in sites:
        a["travel"] = travel["+".join(map(str, a["parts"]))]
    print(c, len(lots), Counter(a["status"] for a in sites), flush=True)
    return dict(lots={str(i): r for i, r in lots.items()}, layouts=sites)


def run():
    windows = read(D / "windows.json")
    wanted = {
        c: [int(i) for i, r in t.items() if r.get("floor_triage")]
        for c, t in windows.items()
    }
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, [j for j in jobs() if wanted.get(j[0])]))
    with patch.object(layouts, "D", W):
        ski = layouts.resorts()
    fee, _, tribe = edge.layers("id")
    result = {}
    for reg, cs in REGIONS.items():
        tag = reg.split()[0]
        for c in cs:
            if not wanted.get(c):
                continue
            assert c not in C_SCOPE
            path = W / (c + ".blocks105")
            if not path.exists():
                layers = {
                    "fee": fee,
                    "tribal": tribe,
                    **{k: tree(g for i, g in rows(k + tag)) for k in ("idl", "sma")},
                }
                out = county(c, wanted[c], layers, ski)
                safe(out)
                write(path, out)
            result[c] = read(path)
    write(D / "blocks.json", result)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
