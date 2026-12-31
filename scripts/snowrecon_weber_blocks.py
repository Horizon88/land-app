"""R0-first Weber re-cut and western rank gap ledger. No publication decisions."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import snowrecon_ut_verify as u
from snowrecon_ut_verify import W, mt, n, prev, read, save, sh, transform
from snowrecon_weber_screen import PLOT, identity

OUT = u.OUT.parent / "weber-blocks"
IRON = u.UT[1]["id"]
ROOTS = read(u.OUT / (PLOT + ".json"))["best"].split("+")
TRUST = "https://gis.trustlands.utah.gov/mapping/rest/services/Ownership_Surface/FeatureServer/0"


def raw(county, ids):
    url = n.w.URLS["UT-" + county]
    with patch.object(n.w, "request", u.clean_request):
        items = list(
            n.w.raw(
                url,
                ["PARCEL_ID", "OWN_TYPE"],
                "PARCEL_ID IN ('" + "','".join(ids) + "')",
            )
        )
    return items


def ut(k, county, ids):
    base = raw(county, ids)
    assert {a["PARCEL_ID"] for a, p in base} == set(ids)
    area = sh.union_all([p for a, p in base])
    with patch.object(n.w, "request", u.clean_request):
        found = {
            a["PARCEL_ID"]
            for a, p in n.w.raw(
                n.w.URLS["UT-" + county],
                ["PARCEL_ID", "OWN_TYPE"],
                box=area.buffer(0.0001).bounds,
            )
            if area.intersects(p)
        }
    assert found and all(found)
    pieces = defaultdict(list)
    for a, p in raw(county, sorted(found)):
        pieces[a["PARCEL_ID"]].append((a["OWN_TYPE"], p))
    assert pieces.keys() == found
    data = {
        pid: {
            "geometry": sh.geometry.mapping(sh.union_all([p for c, p in group])),
            "private": all(c == "Private" for c, p in group),
            "parts": len(group),
        }
        for pid, group in pieces.items()
    }
    if county == "Weber":
        with ThreadPoolExecutor(3) as pool:
            names = {i: v[0] for i, v in zip(data, pool.map(identity, data))}
        match = u.blocks(ids + sorted(found - set(ids)), names)
        for i, entry in data.items():
            entry.update(match[i])
    else:
        for v in data.values():
            v.update(block=None, kind="unverified")
    save(W / k, data)
    print(k, len(data), [(i, v.get("block")) for i, v in data.items()], flush=True)


def iron():
    ids = read(u.OUT / (IRON + ".json"))["best"].split("+")
    rows = raw("Iron", ids)
    url = n.w.URLS["UT-Iron"]
    attrs = []
    for layer in [url, url.replace("/FeatureServer", "_LIR/FeatureServer")]:
        attrs.append(
            [
                v["name"]
                for v in u.get(layer, f="json").json()["fields"]
                if "own" in v["name"].lower()
            ]
        )
    master = {}
    for i in ids:
        g = sh.union_all([p for a, p in rows if a["PARCEL_ID"] == i])
        d = u.get(
            TRUST + "/query",
            geometry=",".join(map(str, g.bounds)),
            inSR=4326,
            geometryType="esriGeometryEnvelope",
            spatialRel="esriSpatialRelIntersects",
            returnCountOnly="true",
            where="1=1",
            f="json",
        ).json()
        print(i, d.get("count"), flush=True)
        master[i] = {
            "ugrc_private": all(
                a["OWN_TYPE"] == "Private" for a, p in rows if a["PARCEL_ID"] == i
            ),
            "trust_envelope_records": d["count"],
        }
    save(
        W / "iron",
        {
            "lots": master,
            "source": TRUST,
            "fields": attrs,
            "same_owner": "unverified",
            "status": "ownership_unverified",
        },
    )


R = read(OUT / "rank.json")["sites"]
MAIN = [r for r in R if r["rank"] in (57, 71, 73, 79)]
RES = [r for r in R if r not in MAIN]
A = ["RP59N02W190001A", "RP59N02W070001A"]


def fetch_rank(r):
    k = r["id"]
    if r["rank"] == 73:
        with patch.object(u, "county", lambda r: "ID-Shoshone"):
            u.adjoining(r)
        with patch.object(u, "ID", R):
            u.overlay(k)
    else:
        ut(k, {57: "Weber", 71: "Sevier", 79: "Rich"}[r["rank"]], r["lots"])
    fit = u.fit(r)
    save(W / (k + ".fit"), fit)
    print(k, fit["floor_m"], fit["n"], fit["r2"], flush=True)


from functools import lru_cache

import snowrecon_fs_edge_ornvut as west


@lru_cache(None)
def layers():
    west.W = W
    return west.layers("ut")


def connected(lots, rows, roots):
    graph = {
        i: {
            j
            for j, q in lots.items()
            if j != i
            and rows[i]["block"]
            and rows[i]["block"] == rows[j]["block"]
            and prev.contact(p, q)["connected"]
        }
        for i, p in lots.items()
    }
    return {
        n.key(t): {
            "connected": sh.union_all([lots[i] for i in t]).geom_type == "Polygon",
            "block": rows[t[0]]["block"],
        }
        for t in sorted(
            n.ob.groups(graph, set(roots) & lots.keys()), key=lambda t: (len(t), t)
        )
        if rows[t[0]]["block"]
    }


def prepare(r):
    k = r["id"]
    ids = ROOTS if k == PLOT else r["lots"]
    d = read(W / k)
    fit = u.fit(r)
    if k == PLOT:
        assert fit["floor_m"] == read(prev.OUT / (PLOT + ".json"))["floor_m"]
    save(W / (k + ".fit"), fit)
    fee, nf, tribe = layers()
    raw = {
        i: transform(mt.edge.xy, sh.geometry.shape(v.pop("geometry")))
        for i, v in d.items()
    }
    extent = sh.union_all(list(raw.values())).envelope.buffer(100)
    public = mt.edge.clip(fee, extent)
    forest = mt.edge.clip(nf, extent)
    lots = {}
    for i, p in raw.items():
        v = d[i]
        v["contacts"] = {
            j: prev.contact(p, raw[j]) for j in ids if i != j and p.intersects(raw[j])
        }
        v["pad"] = u.stats(p, public)
        if not v["private"] or len(tribe.query(p, predicate="intersects")):
            reason = "public or tribal"
        elif v["pad"]["status"] == "boundary_review":
            reason = "boundary review"
        elif not v["block"]:
            reason = "identity unverified"
        elif v["block"] not in {d[j]["block"] for j in ids}:
            reason = "different block"
        else:
            reason = "root" if i in ids else "matching record"
            lots[i] = mt.edge.polygon(p.difference(public))
        v["reason"] = reason
    layouts = connected(lots, d, ids)
    save(W / (k + ".plan"), {"contacts": d, "layouts": layouts, "cites": {}})
    save(
        W / (k + ".geom"),
        {"nf": forest.wkb_hex, "lots": {i: p.wkb_hex for i, p in lots.items()}},
    )
    print(k, len(layouts), [(i, v["reason"]) for i, v in d.items()], flush=True)
    if lots and u.qualified(fit):
        setup(r)
        if k == PLOT:
            save(
                W / (k + ".json"),
                [w["url"] for w in read(prev.OUT / (PLOT + ".json"))["dem"]["windows"]],
            )
        else:
            u.metadata(k)


def setup(r):
    prev.configure()
    k = r["id"]
    prev.scope[k] = r
    mt.rows[k] = dict(r, floor_m=read(W / (k + ".fit"))["floor_m"])


def roads(k):
    area = transform(
        mt.edge.ll, sh.union_all(list(mt.geometry(k)[0].values()))
    ).envelope.buffer(0.025)
    for code, (_, g) in n.county_shapes().items():
        if not g.intersects(area):
            continue
        name = f"tl_2025_{code}_roads.zip"
        path = W / name
        if path.exists():
            continue
        if (n.w.CACHE / name).exists():
            path.symlink_to(n.w.CACHE / name)
        else:
            path.write_bytes(
                u.get(
                    "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + name
                ).content
            )


def terrain(r):
    # Select #473's explicit-floor path instead of the historical Utah claim shortcut.
    original = r["id"]
    assert u.qualified(read(W / (original + ".fit")))
    k = "block-" + original
    for suffix in [".geom", ".json", ".plan", ".fit"]:
        p = W / (k + suffix)
        if not p.exists():
            p.symlink_to(W / (original + suffix))
    temp = dict(r, id=k)
    setup(temp)
    roads(k)
    u.tiles([temp])
    n.county_shapes()
    with patch.object(n.w, "CACHE", W):
        mt.road_network.cache_clear()
        u.measure(temp)
    for suffix in [".results", ".high", ".dem"]:
        save(W / (original + suffix), read(W / (k + suffix)))


def reserves():
    ids = A + [r["lots"][0] for r in RES if r["rank"] not in (83, 90)]
    with patch.object(n.w, "request", u.clean_request):
        lots = {
            i: (p, name)
            for i, p, name, _ in n.w.lot_rows(
                "ID-Bonner", "pin IN ('" + "','".join(ids) + "')"
            )
        }
        print("found", list(lots), flush=True)
        for r in RES:
            i = r["lots"][0]
            if r["rank"] in (83, 90):
                continue
            assert i in lots
            p, name = lots[i]
            checks = {
                j: {
                    "intersects": p.intersects(q),
                    "same_owner": bool(name and name == other),
                }
                for j, (q, other) in lots.items()
                if j in A
            }
            assert len(checks) == 2
            save(W / (r["id"] + ".coord"), checks)
            print(i, checks, flush=True)
            with patch.object(u, "county", lambda r: "ID-Bonner"):
                u.adjoining(r)
            save(W / (r["id"] + ".fit"), u.fit(r))


def boundary_county():
    with patch.object(n.w, "request", u.clean_request):
        other = {
            i: (p, t)
            for i, p, t, _ in n.w.lot_rows(
                "ID-Bonner", "pin IN ('" + "','".join(A) + "')"
            )
        }
        assert set(other) == set(A)
        for r in RES:
            if r["rank"] not in (83, 90):
                continue
            i = r["lots"][0]
            [(pid, p, t, _)] = list(n.w.lot_rows("ID-Boundary", f"parcel_id='{i}'"))
            assert i == pid
            checks = {
                j: {
                    "intersects": p.intersects(q),
                    "same_owner": bool(t and name and t[0] == name[0] and t[0])
                    if t and name
                    else None,
                }
                for j, (q, name) in other.items()
            }
            save(W / (r["id"] + ".coord"), checks)
            print(i, checks, flush=True)
            with patch.object(u, "county", lambda r: "ID-Boundary"):
                u.adjoining(r)
            save(W / (r["id"] + ".fit"), u.fit(r))


def prior57():
    import gzip
    import json

    r = MAIN[0]
    k = r["id"]
    path = W / (k + ".plan")
    d = read(path)
    file = "owner-blocks/west/ut/ledger.json.gz"
    with gzip.open(prev.e.DOC / file) as f:
        for v in json.load(f)["layouts"]:
            key = n.key(v["lots"])
            if key in d["layouts"]:
                d["cites"][key] = {"source": file, "reason": v["reason"]}
    save(path, d)


def resort_screen():
    from pathlib import Path

    import osmium

    path = Path.home() / ".cache/snowrecon/us-controls/idaho.pbf"
    with osmium.io.Reader(str(path)) as source:
        stamp = source.header().get("osmosis_replication_timestamp")
    maker = osmium.geom.WKBFactory()
    features = []

    class Areas(osmium.SimpleHandler):
        def area(self, a):
            tags = a.tags
            if tags.get("abandoned") == "yes" or tags.get("disused") == "yes":
                return
            if (
                tags.get("landuse") == "winter_sports"
                or tags.get("site") == "piste"
                or tags.get("leisure") in ("resort", "golf_course")
                or tags.get("tourism") == "resort"
                or "club" in tags
            ):
                poly = sh.make_valid(sh.from_wkb(maker.create_multipolygon(a)))
                features.append(
                    (
                        ("way/" if a.from_way() else "relation/") + str(a.orig_id()),
                        transform(mt.edge.xy, poly),
                    )
                )

    Areas().apply_file(str(path), locations=True, idx="flex_mem")
    for r in RES:
        k = r["id"]
        rows = read(W / k)
        p = transform(mt.edge.xy, sh.geometry.shape(rows[r["lots"][0]]["geometry"]))
        dist, ref = min((p.distance(g), ref) for ref, g in features)
        save(
            W / (k + ".rule"),
            {
                "status": "unresolved",
                "osm_timestamp": stamp,
                "nearest_area": ref,
                "gap_m": dist,
                "area_count": len(features),
                "affiliation": "unverified",
                "subdivision": "unverified",
                "measured": False,
            },
        )
        print(k, dist, flush=True)


def reserve_plans():
    fee, nf, tribe = mt.edge.layers("id")
    for r in RES:
        k = r["id"]
        d = read(W / k)
        raw = {
            i: transform(mt.edge.xy, sh.geometry.shape(v.pop("geometry")))
            for i, v in d.items()
        }
        root = r["lots"][0]
        extent = sh.union_all(list(raw.values())).envelope.buffer(100)
        public = mt.edge.clip(fee, extent)
        forest = mt.edge.clip(nf, extent)
        for i, p in raw.items():
            v = d[i]
            v.update(
                pad=u.stats(p, public),
                contacts={root: prev.contact(p, raw[root])} if i != root else {},
                forest_m=p.distance(forest) if not forest.is_empty else None,
                tribal_contact=bool(len(tribe.query(p, predicate="intersects"))),
            )
        save(W / (k + ".plan"), {"contacts": d, "layouts": {}, "cites": {}})


def same_block(key, rows):
    codes = {rows[i]["block"] for i in key.split("+")}
    return len(codes) == 1 and None not in codes


def best(results, block):
    def order(key):
        v = results[key]
        return (
            v["terrain"] not in ("pass", "steep terrain review"),
            v["terrain"] != "pass",
            v["terrain"] != "discretion",
            not v["road_link"]["connected"],
            -v["return_m"],
            key.count("+"),
            key,
        )

    return min(
        (
            key
            for key, v in results.items()
            if v["status"] == "measured" and v["block"] == block
        ),
        key=order,
        default=None,
    )


def layouts(r):
    k = r["id"]
    d = read(W / (k + ".plan"))
    data = read(W / (k + ".results"))
    assert data.keys() == d["layouts"].keys()
    for key, v in data.items():
        assert same_block(key, d["contacts"])
        v["block"] = d["layouts"][key]["block"]
        if v["status"] == "prior":
            del v["source"], v["reason"]
            v["citation"] = d["cites"][key]
        if v["status"] == "measured":
            v["traces"] = read(W / (key + ".paths"))
            v["terrain"] = v.pop("assessment")
            v["assessment"] = "unverified"
            v["windows"] = [k]
    return data


def summary(key, v):
    return (
        f"{key} · terrain {v['terrain']}, {v['vertical_m']} m above floor, {v['return_m']} m return ({v['return_m'] - 150:+} m vs 150 m), {v['days']} days vs 3 required. "
        f"Cat and return steep-cell hits {v['cat_hits']} / {v['return_hits']}. Road gap {v['road_m']} m. "
        f"{v['pct_35p']}% ≥35°, longest run {v['steep_max_run_m']} m. Exposure above return {v['exposure']['area_m2']} m²."
    )


def baseline(r):
    file = "data/snowrecon_us_lidar_pending_west.json"
    for v in read(n.ROOT / file)["rows"]:
        if v["id"] == r["id"]:
            assert n.key(v["lots"]) == n.key(r["lots"])
            return {
                "file": file,
                "reference": v["evidence_id"],
                "status": v["lidar_check"]["status"],
                "baseline": v["baseline"],
            }
    return None


def ranked(r):
    k = r["id"]
    rank = r["rank"]
    fit = read(W / (k + ".fit"))
    d = read(W / (k + ".plan"))
    source = baseline(r)
    data = dict(
        r,
        fit=fit,
        before={
            "parent": source or "gap",
            "adjoining": "gap",
            "same_block": "gap",
            "forest_high": "gap",
            "exposure": "gap",
            "margins": "gap",
        },
        source=n.w.URLS[
            {
                14: "UT-Weber",
                57: "UT-Weber",
                71: "UT-Sevier",
                73: "ID-Shoshone",
                79: "UT-Rich",
                83: "ID-Boundary",
                90: "ID-Boundary",
            }.get(rank, "ID-Bonner")
        ],
        contacts=d["contacts"],
        layouts={},
    )
    lines = [
        f"US #{rank} · {len(d['contacts']) - (3 if k == PLOT else len(r['lots']))} adjoining lots"
    ]
    if u.qualified(fit):
        lines.append(
            f"R0 floor {fit['floor_m']} m · {fit['n']} stations, R² {fit['r2']}."
        )
    else:
        lines.append(
            f"No qualifying R0 floor · {fit['n']} stations, R² {fit['r2']}. No new mosaic."
        )
    if r in RES:
        rule = read(W / (k + ".rule"))
        coord = read(W / (k + ".coord"))
        hand = [i for i, v in coord.items() if v["intersects"] or v["same_owner"]]
        data.update(rule10=rule, coordination=coord, handoff=hand)
        lines.append(
            f"Rule 10 unresolved · nearest mapped OSM resort, club or recreation area {rule['gap_m']} m away. Affiliation and plat unverified."
        )
        if hand:
            lines.append(
                "Adjoining lot referred to the earlier review · " + ", ".join(hand)
            )
        parent = next(
            v
            for v in read(prev.e.DOC / "panhandle/index.json")["rows"]
            if v["snowrecon_id"] == k
        )
        data["existing_context"] = {
            f: parent[f]
            for f in ["drop", "return_15_25_m", "steep_max_run_m", "road_m"]
        }
        data["outcome"] = "handoff" if hand else "no_R0_floor"
    elif rank == 71:
        parent = next(
            v
            for v in read(prev.e.DOC / "plateaus/index.json")["rows"]
            if v["snowrecon_id"] == k
        )
        data["existing_context"] = {
            f: parent[f]
            for f in ["drop", "return_15_25_m", "steep_max_run_m", "road_m"]
        }
        data["outcome"] = "no_R0_floor"
        lines.append("UGRC private class only. Common ownership unknown.")
    elif rank == 73:
        assert d["layouts"].keys() == d["cites"].keys()
        data.update(outcome="prior sets only", layouts=d["cites"])
        lines.append(
            f"All {len(d['layouts'])} eligible sets have prior records. No new route claim. See exact keys and public overlap depths in the ledger."
        )
    elif rank == 79:
        v = d["contacts"][r["lots"][0]]["pad"]
        data.update(outcome="boundary_review", related_only=[429, 435, 440])
        lines.append(
            f"PAD-US boundary review · {v['depth_m']} m deep, {v['area_m2']} m². Earlier Rich layouts cover different lots. Ownership unverified."
        )
    else:
        values = layouts(r)
        data.update(
            layouts=values,
            high=read(W / (k + ".high")),
            dem=read(W / (k + ".dem")),
            outcome="terrain comparison only",
        )
        for key, v in values.items():
            if v["status"] == "measured":
                lines.append(summary(key, v))
            elif v["status"].startswith("pending"):
                lines.append(
                    f"{key} · {v['status']}, {v['missing_cells']} missing cells."
                )
        if k == PLOT:
            parent = read(prev.OUT / (PLOT + ".json"))
            comparison = parent["layouts"][parent["best"]]
            assert not same_block(parent["best"], d["contacts"])
            data["comparison"] = {
                "label": "multi_owner_assemblage (3 blocks)",
                "same_owner": False,
                "passed": False,
                "lots": ROOTS,
                "source": "rank-w-mt-ut/" + PLOT + ".json",
                "return_m": comparison["return_m"],
            }
            data["best"] = {str(i): best(values, i) for i in range(1, 4)}
            lines = (
                lines[:2]
                + ["Three separate blocks"]
                + [
                    f"Block {i} · " + summary(key, values[key])
                    for i, key in data["best"].items()
                ]
                + [
                    f"Multi-owner comparison only · 3 blocks, {comparison['return_m']} m return. Never a pass."
                ]
            )
        else:
            lines.insert(
                2,
                "Two different parent records. Earlier lot sets retained. Rule 10 unresolved.",
            )
    return data, lines


def screen_blocks(row, lines, handoff):
    evidence = read(u.OUT / (PLOT + ".json"))["rule10"]
    matched = {i for i, v in evidence["lots"].items() if v["mail_unit_match"]}
    assert matched == {"230440010"}
    status = evidence["status"]
    row["rule10"] = handoff["rule10"] = status
    row["comparison"]["rule10"] = handoff["comparison"]["rule10"] = status
    for key, v in row["layouts"].items():
        v["rule10"] = status if matched.intersection(key.split("+")) else "unverified"
        v["lead"] = False
    handoff["excluded_blocks"] = [
        i for i, key in row["best"].items() if matched.intersection(key.split("+"))
    ]
    lines[2] = (
        "Block 2 and the three-block comparison · "
        + status
        + ". Lot 230440010 shares a full county mailing address with a Powder Mountain development record. Blocks 1 and 3 remain unverified."
    )


def publish():
    access = read(n.ROOT / "docs/snowrecon_access.json")
    handoff = {}
    cards = {}
    for r in u.UT + R:
        k = r["id"]
        if k == IRON:
            prior = read(u.OUT / (k + ".json"))
            evidence = read(W / "iron")
            evidence["lots_by_id"] = evidence.pop("lots")
            row = dict(
                r,
                **evidence,
                ugrc=prior["source"],
                layout=prior["best"],
                return_m=prior["cited"][prior["best"]]["return_m"],
            )
            assert all(
                v["ugrc_private"] and v["trust_envelope_records"] == 0
                for v in row["lots_by_id"].values()
            )
            lines = [
                "Iron · ownership unverified",
                "UGRC reports private class only. No Utah Trust Lands surface records intersect the three parcel envelopes. Common ownership is unknown.",
                f"{row['return_m']} m return · terrain comparison only.",
            ]
            handoff[k] = {
                "layout": row["layout"],
                "same_owner": "unverified",
                "lead": False,
            }
        else:
            row, lines = ranked(r)
            if k == PLOT:
                handoff[k] = {
                    "lead": False,
                    "blocks": row["best"],
                    "comparison": row["comparison"],
                }
                screen_blocks(row, lines, handoff[k])
            elif row.get("handoff"):
                handoff[k] = {
                    "lead": False,
                    "refer_to": "UsaA",
                    "adjoining": row["handoff"],
                }
            else:
                handoff[k] = {"lead": False, "outcome": row["outcome"]}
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
        ut(PLOT, "Weber", ROOTS)
        iron()
        prev.pad()
        prepare(u.UT[0])
        for r in MAIN:
            fetch_rank(r)
            if r["rank"] == 73:
                u.plan(r, mt.edge.layers("id"), u.old())
            else:
                prepare(r)
        prior57()
        reserves()
        boundary_county()
        resort_screen()
        reserve_plans()
    elif sys.argv[1] == "terrain":
        for r in [u.UT[0], MAIN[0]]:
            terrain(r)
    elif sys.argv[1] == "publish":
        publish()
    else:
        raise ValueError("collect, terrain or publish")


if __name__ == "__main__":
    main()
