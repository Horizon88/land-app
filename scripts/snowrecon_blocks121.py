"""Retained parcel unions and station replay. Never average parcel points."""

from snowrecon_recovery121 import *
from snowrecon_extension119 import role, classify, proxy
from snowrecon_search_gate2 import floor_status
from snowrecon_cells121 import mosaic
from snowrecon_screen118 import e
from itertools import combinations
from functools import lru_cache


def fit(p):
    if not p.area:
        return None
    center = transform(fs.ll, p).centroid
    return replay(center.y, center.x)


def status(f):
    if not f:
        return "empty after cuts"
    if f["n"] == 5:
        return "still_n5"
    if f["n"] < 5:
        return "fewer than five"
    return "recovered_floor" if floor_status(f) == "qualified" else "r2_fail"


def edge(p, q):
    return p.boundary.intersection(q.boundary).length if p.area and q.area else 0


def checked(p, ks):
    return sh.union_all([p[k] for k in ks])


def build():
    pos, mis = inputs()
    cells = read(W / "cells")
    ns = doc("se103/neighbors")
    north = {alias("ID", v["lots"]): v for v in doc("id74/sites")["sites"].values()}
    raw = {c: geometries(c) for c in targets()}
    cuts = {c: read(W / ("cut" + c)) for c in raw}
    extra = read(W / "grant-extra")
    props = {j["properties"]["MapTaxlot"]: j["properties"] for j in read(W / "410230")}
    old = {c: se.e.union(c) for c in ("41023", "41059")}
    fills = [
        v
        for v in doc("king101/fill")
        if (v.get("footprint") or {}).get("n") == 5
        and alias("OR", [v["code"] + "|" + v["lot"]]) in keys_cached
    ]
    assert len(fills) == 28
    rows = []
    layouts = []
    pins = {}
    shapes = {}
    metadata = {}
    for i, r in enumerate(pos + mis):
        code = "P" + str(i + 1).zfill(3) if i < 33 else "A" + str(i - 32).zfill(3)
        uid = r["id"]
        row = dict(
            key=code,
            id=uid,
            source=r.get("ref") or r["refs"][0]["source"],
            original=r["fit"],
            hold=r.get("hold"),
            p90=r["p90"],
        )
        rows.append(row)
        if uid not in keys_cached:
            assert r["pr"] == 675
            item = read(W / "unverified")[uid]
            shapes[code] = item.pop("shape")
            row.update(
                **item,
                result="still_n5",
                hold="ownership_unverified",
                archive_fit=item["fit"]
            )
            continue
        c, base = keys_cached[uid]
        row["county"] = c
        if c in ("41063", "41001", "41061"):
            row.update(result="excluded", hold="v21.20 county", corner=r["corner"])
            continue
        add = set()
        hold = row["hold"]
        if row["source"] == "king101/fill":
            v = fills.pop(0)
            assert (
                alias("OR", [c + "|" + v["lot"]]) == uid
                and signature(v["footprint"]) == r["fit"]
            )
            candidates = []
            for oid, g in raw[c][v["lot"]]:
                if c == "41023" and oid != v["oid"]:
                    continue
                clip = fs.polygon(sh.clip_by_rect(old[c], *g.buffer(1).bounds))
                orig = fs.polygon(clip.intersection(g))
                if (
                    abs(orig.area - v["area_m2"]) < 0.01
                    and g.distance(sh.Point(fs.xy(*v["corner"]))) < 0.01
                ):
                    candidates.append((str(oid), orig))
            assert candidates and all(p.equals(candidates[0][1]) for j, p in candidates)
            row["duplicate_geometries"] = len(candidates)
            base = [candidates[0][0]]
            row["archive_fit"] = fit(candidates[0][1])
            assert signature(row["archive_fit"]) == r["fit"]
        elif c == "41023":
            b = [props[k]["block"] for k in base]
            base = [str(props[k]["FID"]) for k in base]
            if uid in extra:
                add = {k for k, v in extra[uid].items() if v["same"]} - set(base)
                row["nearby"] = len(extra[uid]) - len(base)
            else:
                hold = "different records" if all(b) else "public or unverified"
        elif uid in north:
            g = north[uid]["ledger"]
            block = g[base[0]]["block"]
            row["nearby"] = len(g) - 1
            add = {k for k, v in g.items() if v["block"] == block} - set(base)
        else:
            if len(base) == 1:
                a = cells[base[0]]
                assert a["match"]
                row.update(
                    archive_fit=a["fit"],
                    cell={k: v for k, v in a.items() if k != "fit"},
                )
            contacts = set()
            for k in base:
                m = ns[k]
                hold = hold or m.get("hold")
                if m.get("public"):
                    hold = "public"
                if m["land"] != "unresolved":
                    hold = m["land"]
                for x in m["contacts"]:
                    contacts.add(x["feature"])
                    if x["same_record"] and x["shared_m"] > 0:
                        add.add(x["feature"])
            add -= set(base)
            row["nearby"] = len(contacts - set(base))
        ids = sorted(set(base) | add)
        p = {k: sh.from_wkb(cuts[c][k]["shape"]) for k in ids}

        def name(k):
            return alias("OR" if c.isdigit() else "ID", [c + "|" + k])

        for k in ids:
            metadata[name(k)] = {a: b for a, b in cuts[c][k].items() if a != "shape"}
        root = checked(p, base)
        f = fit(root)
        if row["source"] == "se103/layouts":
            assert signature(f) == r["fit"] and station_ids(f) == r["stations"]
            row["archive_fit"] = f
        row.update(
            lots=list(map(name, base)),
            area_m2=root.area,
            fit=f,
            hold=hold,
            edges=[
                dict(pair=[name(a), name(b)], shared_m=edge(p[a], p[b]))
                for a, b in combinations(ids, 2)
            ],
            matching_neighbors=len(add),
        )
        if f:
            row["corner"] = [f["lon"], f["lat"]]
            shapes[code] = root.wkb_hex
        elif "corner" in r:
            row["corner"] = r["corner"]
        if (
            not hold
            and len(base) > 1
            and sum(edge(p[a], p[b]) > 0 for a, b in combinations(base, 2))
            < len(base) - 1
        ):
            hold = "disconnected after cuts"
        row["hold"] = hold
        row["result"] = status(f)
        if not f or hold:
            continue
        for n in range(min(5 - len(base), len(add)) + 1):
            for more in combinations(sorted(add), n):
                ks = base + list(more)
                if any(not p[j].area for j in ks):
                    continue
                connected = {ks[0]}
                for _ in ks:
                    connected |= {
                        j
                        for j in ks
                        if j not in connected
                        and any(edge(p[i], p[j]) > 0 for i in connected)
                    }
                if len(connected) < len(ks):
                    continue
                geom = checked(p, ks)
                ff = fit(geom) if more else f
                key = code + "-" + str(len(layouts))
                layouts.append(
                    dict(
                        key=key,
                        parent=code,
                        lots=list(map(name, ks)),
                        added=list(map(name, more)),
                        fit=ff,
                        result=status(ff),
                        area_m2=geom.area,
                        parts=len(sh.get_parts(geom)),
                    )
                )
                for k in ks:
                    shapes[name(k)] = p[k].wkb_hex
    assert not fills
    save(D / "lots.json", metadata)
    save(W / "shapes", shapes)
    save(W / "rows", rows)
    save(W / "layouts", layouts)
    print(Counter(r["result"] for r in rows), Counter(r["hold"] for r in rows))
    print(Counter((bool(r["added"]), r["result"]) for r in layouts))


def evaluate():
    rows = read(W / "rows")
    layouts = read(W / "layouts")
    shapes = read(W / "shapes")
    edges = {
        tuple(sorted(x["pair"])): x["shared_m"]
        for r in rows
        for x in r.get("edges", [])
    }
    sources = mosaic()

    @lru_cache(None)
    def terrain(keys):
        g = sh.union_all([sh.from_wkb(shapes[k]) for k in keys])

        with patch.object(e, "mosaics", return_value=sources):
            return proxy(g)

    for r in sorted(layouts, key=lambda x: x["result"] != "recovered_floor"):
        if not r["added"]:
            continue
        keys = r["lots"]
        t = r["estimate"] = terrain(tuple(keys))
        roles = r["roles"] = []
        for k in r["added"]:
            without = terrain(tuple(j for j in keys if j != k))
            shared = max(edges[tuple(sorted((k, j)))] for j in keys if j != k)
            if "return_m" not in t or "return_m" not in without:
                roles.append(dict(lot=k, edge_m=shared, role="unknown"))
                continue
            gain = t["max_m"] - without["max_m"]
            drop = t["return_m"] - without["return_m"]
            roles.append(
                dict(
                    lot=k,
                    same_block=True,
                    edge_m=shared,
                    upper_gain_m=gain,
                    return_gain_m=drop,
                    role=role(True, shared, gain, drop),
                )
            )
        r["classification"] = (
            "centroid_only"
            if any(x["role"] == "unknown" for x in roles)
            else classify(r["fit"], roles)
        )
        if r["result"] == "recovered_floor":
            print(r, flush=True)
    save(W / "evaluated", layouts)
