"""Capacity, near-miss and boundary follow-ups. No edits to rankings or claims."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import snowrecon_weber_blocks as b
from snowrecon_weber_blocks import (
    IRON,
    PLOT,
    W,
    mt,
    n,
    prev,
    read,
    save,
    sh,
    transform,
    u,
)

OUT = b.OUT.parent / "weber-capacity"
R = read(OUT / "rank.json")["sites"]
W57 = b.MAIN[0]
RICH = b.MAIN[-1]
n.w.URLS["UT-SanJuan"] = n.w.URLS["UT-Beaver"].replace("Beaver", "SanJuan")
SITLA = b.TRUST.replace("Ownership_Surface", "Land_Ownership")
COUNTY = {102: "SanJuan", 120: "Sevier", 125: "Sevier", 128: "Beaver"}


def floor_rank(r):
    k = r["id"]
    county = COUNTY[r["rank"]]
    b.ut(k, county, r["lots"])
    fit = u.fit(r)
    print(k, fit["n"], fit["r2"], fit["floor_m"], flush=True)
    save(W / (k + ".fit"), fit)


def rich_layers():
    pid = RICH["lots"][0]
    rows = b.raw("Rich", [pid])
    g = sh.union_all([p for f, p in rows])
    assert rows and all(f["OWN_TYPE"] == "Private" for f, p in rows)
    save(W / "rich", sh.geometry.mapping(g))
    u.layer("rich", u.dd.top.SMA, "ADMIN_AGENCY_CODE", g)
    for url, key in [(SITLA, "agency"), (b.TRUST, "admin")]:
        with patch.object(n.w, "request", u.clean_request):
            features = list(n.w.raw(url, [key], box=g.buffer(0.0002).bounds))
        print(
            key,
            len(features),
            [f[key] for f, p in features] if key == "agency" else "",
            flush=True,
        )
        save(
            W / ("rich." + key),
            [
                {
                    "code": f[key] if key == "agency" else "trust",
                    "geometry": sh.geometry.mapping(p),
                }
                for f, p in features
            ],
        )


def neighbours(county, ids):
    base = sh.union_all([p for f, p in b.raw(county, ids)])
    with patch.object(n.w, "request", u.clean_request):
        hits = {
            v["PARCEL_ID"]
            for v, p in n.w.raw(
                n.w.URLS["UT-" + county],
                ["PARCEL_ID", "OWN_TYPE"],
                box=base.buffer(0.0001).bounds,
            )
            if p.intersects(base)
        }
    assert set(ids) <= hits
    if not all(hits):
        save(
            W / "unkeyed",
            {
                "county": county,
                "frontier": ids,
                "reason": "blank UGRC parcel ID; identity unavailable",
            },
        )
        hits = {i for i in hits if i}
    return hits


def expand(r, roots):
    k = r["id"]
    old = read(b.OUT / (k + ".json"))["contacts"]
    seen = set()
    names = {}
    rows = {}
    for step in range(4):
        frontier = sorted(set(roots) - seen)
        if not frontier:
            break
        seen.update(frontier)
        additions = sorted(neighbours("Weber", frontier) - rows.keys())
        if not additions:
            break
        pieces = defaultdict(list)
        for f, p in b.raw("Weber", additions):
            pieces[f["PARCEL_ID"]].append((f["OWN_TYPE"], p))
        assert pieces.keys() == set(additions)
        with ThreadPoolExecutor(3) as pool:
            names.update(
                {
                    i: record[0]
                    for i, record in zip(additions, pool.map(b.identity, additions))
                }
            )
        assert all(names.get(i) for i in roots)
        for i, parts in pieces.items():
            rows[i] = {
                "geometry": sh.geometry.mapping(sh.union_all([p for c, p in parts])),
                "private": all(c == "Private" for c, p in parts),
                "parts": len(parts),
                "hop": step,
            }
        anchors = b.ROOTS if k == PLOT else r["lots"]
        # Preserve the local ordinal for each pinned root even if an excluded block is absent.
        mapping = u.blocks(anchors + sorted(rows.keys() - set(anchors)), names)
        for i, v in rows.items():
            v.update(mapping[i])
        for root in anchors:
            if root in rows:
                assert rows[root]["block"] == old[root]["block"]
        save(W / k, rows)
        save(W / (k + ".fit"), read(b.OUT / (k + ".json"))["fit"])
        eligible = {
            old[i]["block"]
            for i in (["230440009", "230440012"] if k == PLOT else r["lots"])
        }
        roots = [
            i
            for i in additions
            if rows[i]["block"] in eligible
            and rows[i]["private"]
            and old.get(i, {}).get("reason") != "boundary review"
        ]
        print(k, step, len(additions), roots, flush=True)


def affiliation():
    # Compare to the verified #481 match. Persist only comparison outcomes.
    ids = ["230440010", "230120211", "230120138", "231280034", "231530001"]
    assert read(u.OUT / (PLOT + ".json"))["rule10"]["lots"][ids[0]]["mail_unit_match"]
    vals = [b.identity(i) for i in ids]
    save(
        W / "control",
        {
            i: {
                "same_record": bool(x and x == vals[0][0]),
                "same_unit": bool(y and y == vals[0][1]),
            }
            for i, (x, y) in zip(ids, vals)
        },
    )


def iron_geometry():
    ids = read(W / "ironhits")
    d = defaultdict(list)
    for f, p in b.raw("Iron", ids):
        d[f["PARCEL_ID"]].append((p, f["OWN_TYPE"]))
    assert set(ids) == d.keys()
    rows = {
        i: {
            "geometry": sh.geometry.mapping(sh.union_all([g for g, c in parts])),
            "parts": len(parts),
            "private": all(c == "Private" for g, c in parts),
        }
        for i, parts in d.items()
    }
    save(W / IRON, rows)
    url = n.w.URLS["UT-Iron"].replace("/FeatureServer", "_LIR/FeatureServer")
    with patch.object(n.w, "request", u.clean_request):
        matches = {
            a["PARCEL_ID"]
            for a, p in n.w.raw(
                url, ["PARCEL_ID"], "PARCEL_ID IN ('" + "','".join(ids) + "')"
            )
        }
    save(W / "lir", sorted(matches))


def plan_site(r):
    k = r["id"]
    iron = k == IRON
    roots = (
        read(prev.OUT / (IRON + ".json"))["best"].split("+")[:2]
        if iron
        else ["230440009", "230440012"]
        if k == PLOT
        else r["lots"]
    )
    d = read(W / k)
    fit = u.fit(r) if iron else read(W / (k + ".fit"))
    assert u.qualified(fit)
    if iron:
        assert fit["floor_m"] == read(prev.OUT / (k + ".json"))["floor_m"]
        save(W / (k + ".fit"), fit)
    raw = {
        i: transform(mt.edge.xy, sh.geometry.shape(v.pop("geometry")))
        for i, v in d.items()
    }
    fee, nf, tribe = b.layers()
    extent = sh.union_all(list(raw.values())).envelope.buffer(100)
    public = mt.edge.clip(fee, extent)
    forest = mt.edge.clip(nf, extent)
    lots = {}
    for i, v in d.items():
        p = raw[i]
        v["contacts"] = {
            j: prev.contact(p, q) for j, q in raw.items() if i != j and p.intersects(q)
        }
        v["pad"] = u.stats(p, public)
        if not v["private"] or len(tribe.query(p, predicate="intersects")):
            reason = "public or tribal"
        elif v["pad"]["status"] == "boundary_review":
            reason = "boundary review"
        elif iron:
            v.update(lir_polygon=i in read(W / "lir"), block=None, kind="unverified")
            reason = "root" if i in roots else "addition"
            lots[i] = mt.edge.polygon(p.difference(public))
        elif not iron and (
            not v["block"] or v["block"] not in {d[t]["block"] for t in roots}
        ):
            reason = "different or unverified block"
        else:
            reason = "root" if i in roots else "addition"
            lots[i] = mt.edge.polygon(p.difference(public))
        v["reason"] = reason
    if iron:
        layouts = {}
        for i, p in lots.items():
            if i in roots:
                continue
            for base in [roots, roots[:1], roots[1:]]:
                group = base + [i]
                layouts[n.key(group)] = {
                    "connected": sh.union_all([lots[t] for t in group]).geom_type
                    == "Polygon"
                }
        layouts[n.key(roots)] = {"connected": True}
    else:
        layouts = b.connected(lots, d, roots)
    prior = read((prev.OUT if iron else b.OUT) / (k + ".json"))["layouts"]
    cites = {
        key: ("rank-w-mt-ut" if iron else "weber-blocks")
        for key in layouts
        if prior.get(key, {}).get("status") == "measured"
    }
    todo = [key for key, v in layouts.items() if v["connected"] and key not in cites]
    print(k, len(layouts), len(cites), len(todo), todo[:15], flush=True)
    save(W / (k + ".plan"), {"contacts": d, "layouts": layouts, "cites": cites})
    used = {i for key in todo for i in key.split("+")} | set(roots)
    save(
        W / (k + ".geom"),
        {
            "nf": forest.wkb_hex,
            "lots": {i: p.wkb_hex for i, p in lots.items() if i in used},
        },
    )
    if todo:
        b.setup(r)
        u.metadata(k)


def measurement_plan(k):
    d = read(W / (k + ".plan"))
    tmp = W / (k + ".todo")
    save(
        tmp,
        {
            "layouts": {
                i: v
                for i, v in d["layouts"].items()
                if v["connected"] and i not in d["cites"]
            },
            "cites": {},
        },
    )
    tmp.replace(W / ("block-" + k + ".plan"))


def boundary():
    g = sh.geometry.shape(read(W / "rich"))
    p = transform(mt.edge.xy, g)

    def projected(geometries):
        return sh.union_all(
            [
                transform(
                    mt.edge.xy,
                    sh.clip_by_rect(sh.geometry.shape(x), *g.buffer(0.003).bounds),
                )
                for x in geometries
            ]
        )

    pad = mt.edge.clip(b.layers()[0], p.envelope.buffer(100))
    sma = projected(
        [
            read(W / ("ADMIN_AGENCY_CODE" + i))
            for i, v in read(W / "rich.ids").items()
            if v != "PVT"
        ]
    )
    state = projected(
        [v["geometry"] for v in read(W / "rich.agency") if v["code"] != "Private"]
    )
    result = {
        name: dict(u.stats(p, layer), source=url)
        for name, layer, url in [
            ("PAD-US 4.0", pad, "PAD-US 4.0 Utah fee"),
            ("BLM SMA", sma, u.dd.top.SMA),
            ("UGRC/SITLA", state, SITLA),
        ]
    }
    save(W / "boundary", result)
    print(result)


def clears(v):
    return (
        v["status"] == "measured"
        and v["days"] >= 3
        and v["return_m"] >= 150
        and v["cat_clear"]
        and v["return_clear"]
        and v["road_link"]["connected"]
        and all(g["pass"] for key, g in v["gates"].items() if key != "steep")
    )


def ledger(k):
    plan = read(W / (k + ".plan"))
    rows = plan["layouts"]
    iron = k == IRON
    prior = read((prev.OUT if iron else b.OUT) / (k + ".json"))
    data = read(W / (k + ".results")) if k != PLOT else {}
    assert data.keys() == {
        i for i, v in rows.items() if v["connected"] and i not in plan["cites"]
    }
    for key, v in rows.items():
        if not iron:
            assert b.same_block(key, plan["contacts"])
        if key in plan["cites"]:
            old = prior["layouts"][key]
            assert old["status"] == "measured" and v["connected"]
            v.update(
                {
                    s: old[s]
                    for s in [
                        "status",
                        "return_m",
                        "vertical_m",
                        "days",
                        "cat_clear",
                        "return_clear",
                        "cat_hits",
                        "return_hits",
                        "road_m",
                        "road_link",
                        "gates",
                        "pct_35p",
                        "steep_max_run_m",
                        "steep_review",
                        "exposure",
                        "shortfall",
                    ]
                }
            )
            v.update(
                citation=plan["cites"][key] + "/" + k + ".json#/layouts/" + key,
                terrain=old.get("terrain", old.get("terrain_assessment")),
            )
        elif not v["connected"]:
            v.update(status="disconnected")
        else:
            v.update(data[key])
            if v["status"] == "measured":
                v["traces"] = read(W / (key + ".paths"))
                v["terrain"] = v.pop("assessment")
                v["windows"] = [k]
        v.update(
            assessment="ownership_unverified" if iron else "unverified", lead=False
        )
    if k != PLOT:
        plan.update(dem=read(W / (k + ".dem")), high=read(W / (k + ".high")))
    if k == W57["id"] and (W / "unkeyed").exists():
        plan["unkeyed"] = read(W / "unkeyed")
    return plan


def results(r, handoff):
    k = r["id"]
    fit = read(W / (k + ".fit"))
    row = dict(
        r, **ledger(k), fit=fit, source=n.w.URLS["UT-" + k.split("-")[1].title()]
    )
    layouts = row["layouts"]
    measured = {key: v for key, v in layouts.items() if v["status"] == "measured"}
    lines = [f"US #{r['rank']} · 1 m lidar · R0 floor {fit['floor_m']} m"]
    if k == IRON:
        pairs = {i: v for i, v in measured.items() if "+" in i and i.count("+") == 1}
        best = max(pairs, key=lambda i: pairs[i]["return_m"])
        trio = max(measured, key=lambda i: measured[i]["return_m"])
        row.update(outcome="ownership_unverified", best_pair=best, best_return=trio)
        lines += [
            "Ownership unverified · terrain comparison only. County access blocked. No repeat requests.",
            f"Original pair 149.173095703125 m (0.826904296875 m short). Best two-lot return {pairs[best]['return_m']} m ({pairs[best]['return_m'] - 150:+} m vs 150 m).",
            f"Best return {measured[trio]['return_m']} m on {trio}. {len(measured)} measured or cited, {len(layouts) - len(measured)} disconnected or pending. See the single-addition table.",
        ]
    else:
        row["blocks"] = {}
        if k == PLOT:
            cut = row["contacts"]["230440007"]["pad"]
            lines += [
                "Original pair and three-block route · not a lead: resort or club land. Block 2 excluded.",
                f"Block 1 neighbour 230440007 needs boundary review · PAD-US {cut['depth_m']} m deep across {cut['area_m2']} m². Block 3 has no eligible matching neighbour.",
            ]
        else:
            checks = read(W / "control")
            assert all(
                checks[i]["same_unit"] for key in measured for i in key.split("+")
            )
            row.update(control=checks, rule10="not a lead: resort or club land")
            for v in layouts.values():
                v["rule10"] = row["rule10"]
            lines += [
                "Rule 10 · not a lead: resort or club land. Both blocks share the full county mailing field with the Powder Mountain development match on 230440010. Only block 1 also matches its recorded name. Reopen only if an unrelated shared agent or manager is verified."
            ]
        for block in sorted({v["block"] for v in layouts.values()}):
            group = {i: v for i, v in layouts.items() if v["block"] == block}
            winners = [i for i, v in group.items() if clears(v)]
            outcome = "capacity_cleared" if winners else "no_same_owner_addition_clears"
            row["blocks"][block] = {
                "layouts": list(group),
                "cleared": winners,
                "outcome": outcome,
            }
            if winners and not row.get("rule10"):
                handoff.setdefault(k, []).extend(winners)
            lines.append(
                f"Block {block} · "
                + (
                    "capacity cleared, due diligence pending"
                    if winners
                    else "no qualifying addition"
                )
            )
            for key, v in group.items():
                if v["status"] == "measured":
                    lines.append(
                        f"{key} · {v['days']} days ({v['days'] - 3:+} vs 3), {v['return_m']} m return ({v['return_m'] - 150:+} m vs 150 m). Cat / return steep hits {v['cat_hits']} / {v['return_hits']}."
                    )
                elif v["status"] != "disconnected":
                    lines.append(key + " · " + v["status"])
        row["outcome"] = (
            "capacity_cleared" if k in handoff else "no_same_owner_addition_clears"
        )
    return row, lines


def publish():
    access = read(n.ROOT / "docs/snowrecon_access.json")
    cards = {}
    handoff = {}
    for r in [*u.UT, W57, RICH, *R]:
        k = r["id"]
        if r == RICH:
            cuts = read(W / "boundary")
            row = dict(
                r,
                sources=cuts,
                outcome="boundary_verify",
                parcel_source=n.w.URLS["UT-Rich"],
            )
            lines = [
                "US #79 · boundary verification needed. All three exceed 5 m. Resolve the differing extents against a survey."
            ]
            lines += [
                f"{i} · {v['depth_m']} m deep, {v['area_m2']} m²"
                for i, v in cuts.items()
            ]
        elif r in R:
            fit = read(W / (k + ".fit"))
            assert not u.qualified(fit)
            base = next(
                v
                for v in read(prev.e.DOC / (r["tab"] + "/index.json"))["rows"]
                if v["snowrecon_id"] == k
            )
            row = dict(
                r,
                fit=fit,
                contacts=read(W / (k + ".plan"))["contacts"],
                source=n.w.URLS["UT-" + COUNTY[r["rank"]]],
                outcome="no_r0_floor",
                baseline={
                    i: base[i]
                    for i in ["drop", "return_15_25_m", "steep_max_run_m", "road_m"]
                },
            )
            lines = [
                f"US #{r['rank']} · no R0 floor · {fit['n']} stations, R² {fit['r2']}.",
                f"Requires ≥6 stations and R² ≥0.4. {len(row['contacts']) - len(r['lots'])} neighbours checked. Ownership unverified. No lidar run.",
            ]
        else:
            row, lines = results(r, handoff)
        save(OUT / (k + ".json"), dict(row, lead=False, travel_km=n.travel(access, k)))
        cards[k] = {"tab": r["tab"], "lines": lines}
    save(OUT / "cards.json", cards)
    save(OUT / "handoff.json", handoff)
    u.disk_sample()
    samples = [
        int(line.split()[3]) * 1024
        for line in ((W / "start").read_text() + (W / "disk").read_text()).splitlines()
        if line.startswith("/dev/")
    ]
    save(
        OUT / "run.json",
        {
            "start_free": samples[0],
            "minimum_sample": min(samples),
            "end_free": samples[-1],
            "reserved_bytes": int((W / "bytes").read_text()),
            "limit": n.LIMIT,
        },
    )


def main():
    import subprocess
    import sys

    n.guard()
    prev.configure()
    if sys.argv[1] == "collect":
        W.mkdir(exist_ok=True)
        with (W / "bytes").open("x") as f:
            f.write("0")
        (W / "start").write_text(subprocess.check_output(["df", "-k", "."], text=True))
        prev.pad()
        expand(u.UT[0], ["230440009", "230440012"])
        expand(W57, W57["lots"])
        save(
            W / "ironhits",
            sorted(
                neighbours(
                    "Iron", read(prev.OUT / (IRON + ".json"))["best"].split("+")[:2]
                )
            ),
        )
        iron_geometry()
        affiliation()
        rich_layers()
        boundary()
        for r in R:
            floor_rank(r)
            b.prepare(r)
    elif sys.argv[1] == "terrain":
        for r in [u.UT[0], W57, u.UT[1]]:
            plan_site(r)
            k = r["id"]
            measurement_plan(k)
            if read(W / ("block-" + k + ".plan"))["layouts"]:
                b.terrain(r)
    elif sys.argv[1] == "publish":
        publish()
    else:
        raise ValueError(sys.argv[1])


if __name__ == "__main__":
    main()
