"""Build Run 90 conditional decision evidence separately from legacy scenarios."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh

import snowrecon_batch as b
import snowrecon_batch_rank as rank
import snowrecon_bst as bst
import snowrecon_capacity_frontier as cap
import snowrecon_components as c
import snowrecon_inputs as inputs
import snowrecon_tbar_decision as lift


def current_tiers(site, rows, indices, road, parts):
    """Build the Run 87 graph from all complete lots within 3 km of the road."""
    town = site["town"]
    lots = [r[0] for r in rows]
    mask = b.scan.zone(sh.Point(road), cap.REACH+50)
    public, pistes = bst.public_index(mask), b.ski_index()
    clear, ski = bst.roles(lots, *indices[:2], public)
    _, state = b.filter_lots(lots, public, sh.STRtree([]))
    keep = {}
    for tier, ids in enumerate((clear, ski, state), 1):
        for i in ids:
            if not b.ski_overlap(lots[i], pistes) and b.status(lots[i], indices) in ("none","notice"):
                keep[i] = tier
    gs = np.asarray([lots[i] for i in keep])
    links = defaultdict(set)
    for i,j in b.graph(list(gs), indices[-1]):
        links[i].add(j)
        links[j].add(i)
    ledger = [(c.digest(lots[i]), role) for i,role in keep.items()]
    pin = hashlib.sha256(json.dumps(ledger).encode()).hexdigest()
    inventory = gs, np.asarray(list(keep.values())), links, {}, pin
    record = cap.measure_site((site["fingerprint"],town,parts,road,None),
                              inventory_data=inventory, natural=site["natural"])
    geoms, tiers = [], []
    for i, entry in enumerate(record["tiers"]):
        geom, tier = cap.evidence(town, record, entry, i, inventory_data=inventory)
        geoms.append(geom)
        tiers.append(tier)
    extra = set(record["tiers"][3]["ids"])-set(record["tiers"][2]["ids"])
    if extra:
        tiers[3]["extension"] = sh.geometry.mapping(sh.simplify(cap.footprint(gs, extra), .000035))
    return dict(town=town, inventory=pin, dem=record["dem"], road=road, tiers=tiers), geoms


def build(site, town):
    import snowrecon_g02_22_search as search
    name = site["town"]
    keys = bst.parcel_keys(name, site["lots"])
    # Reopen the entire local XML catchment, independent of the snow-window halo.
    radius = b.scan.zone(sh.Point(site["low"]), cap.REACH+1100)
    lots = []
    for _, pin, _, boundary, _ in search.windows({name:town}):
        sh.prepare(boundary)
        lots.extend(r for r in c.trim.archive((pin, radius)) if boundary.covers(r[0]))
    base = [r for r in lots if bst.parcel_keys(name,[r[1]]) & keys]
    parts = [g for g, _, _ in base]
    geom = sh.union_all(parts)
    if len(base) != len(keys) or c.digest(geom) != site["fingerprint"]:
        raise ValueError("MOJ lot mismatch")
    mask = radius.envelope.buffer(.05)
    sh.prepare(mask)
    indices = b.layers(mask)
    stats, review = Counter(), {}
    detail = dict(region=town["region"], lane="component")
    result = bst.evaluate(name, base, [], indices, b.ski_index(), stats, trim=detail, component=dict(graded=True),
                          policy=inputs.policy(preview=True, source=search.SOURCE), review=review)
    if not result or result["low"] != site["low"]:
        raise ValueError("site evidence changed")
    crs = b.core.local_crs(geom)
    evidence, m = result["evidence"], result["metrics"]
    road = review["road_point"]
    cat = result["cat"]
    vertical = m["return_msr"]["median"] if site["natural"] else m["graded_1a"]
    efficiency = lift.efficiency(cat, vertical)
    from snowrecon_bst_publish import return_outline
    lift_info, line = result["lift"] or ({}, None)
    if line is None:
        attempt = bst.lift_line(b.core.to_metres(geom, crs), evidence["grid"], evidence["dst"],
                                crs, road, diagnose=True)
    else:
        attempt = dict(line=list(line.coords), reason=lift_info["tbar_reason"],
                       length_m=lift_info["tbar_len_m"], gain_m=lift_info["tbar_gain_m"])
    parcels = [dict(所在=p["所在"], 地番=p["地番"], area_m2=round(b.core.to_metres(g, crs).area,2),
                    geometry=sh.geometry.mapping(g)) for g,p,_ in base]
    plans = [g for g, _ in b.permits.features(b.japan.CACHE / "A13-15_01_GML.zip", geom.envelope.buffer(.001))]
    permit = b.permits.permit_level(0, b.core.to_metres(geom, crs).intersection(
        b.core.to_metres(sh.union_all(plans), crs)).area/10000)
    cell = b.climate.mesh_code(*site["low"][::-1])
    card = dict(municipality=name, center=list(geom.centroid.coords[0]), cell=cell,
                ha=round(b.core.to_metres(geom, crs).area/10000,4), crs=f"EPSG:{crs} WGS84 UTM",
                land_use=b.status(geom, indices), permit=permit, km=site["km"], needs=site["needs"],
                audit=site["audit"], flag=not site["fits"], road_m=detail["road_m"], natural=site["natural"],
                length=attempt.get("length_m"), gain=attempt.get("gain_m"), reason=attempt["reason"],
                relief=detail["relief_1a"], median=detail["median"], p25=detail["p25"], steep=detail["steep"],
                graded=site["graded"], cat_km=site["cat_km"], cat_ratio=efficiency["cat_km_per_100m"],
                share=efficiency["share_le25"], shares=[], snow_point="base cell", floor_src=search.SOURCE,
                map=dict(base=sh.geometry.mapping(geom), parcels=parcels, cat=cat["path"], tbar=attempt.get("line"),
                         natural=return_outline(evidence, crs, geom) if site["natural"] else None,
                         track=None if site["natural"] else evidence["return_track"]["geometry"]))
    capacity, geoms = current_tiers(site, lots, indices, road, parts)
    return card, capacity, geoms


def rank_tiers(card, capacity, geoms, model):
    unique = {c.digest(g):g for g in geoms}
    views = rank.batch_views(unique, endpoints=True)
    town = card["municipality"]
    with rank.model_directory(model):
        weather = dict(rank.weather_data(model, {"base":geoms[0]}, {"base":{"municipality":town}}))["base"]
    if not weather["model_test"]["passed"]:
        raise ValueError("V2 calibration drift")
    base = views[c.digest(geoms[0])]
    card.update(weather, **base)
    card["map"]["rays"] = {k:[base["observer"], t] for k,t in base["targets"].items()
                           if t and base["observer"] and base["view_clear_m"][k] is not None}
    # Hold the storm station fixed when comparing the different envelopes.
    records = {str(i):t for i,t in enumerate(capacity["tiers"])}
    if len(unique) == 1:
        for tier in records.values():
            tier.update(inputs.select(base, {"observer","view_targets","view_clear_m","targets","dem","resort"}),
                        station=weather["station_id"], series_sha256=weather["series_sha256"],
                        capacity_days=weather["capacity_days"], storm_days=weather["storm_days"],
                        **cap.estimates(tier["ha"], weather["capacity_days"], weather["storm_days"]))
    else:
        cap.score_all(model, {str(i):g for i,g in enumerate(geoms)}, records, {k:(town,weather) for k in records})
    card["capacity"] = capacity
    card["examples"] = cap.decision({"site":capacity})["site"]
    return card


def order(card):
    days = card["capacity"]["tiers"][1]["capacity_days"]
    return (card["lane"] == "verify-doyu", len(card["needs"]) != 1, min(card["km"].values()),
            not card["view_targets"], card["cat_ratio"], -(days or 0), card["id"])


def assemble(site, card, town):
    cell = card["cell"]
    data = inputs.cached_payload(inputs.FLOOR_CURRENCY)
    fit = data["regions"][site["region"]]
    card.update(fingerprint=site["fingerprint"], lane=site["lane"], low=site["low"])
    for src in ("G02-12", "G02-22"):
        from snowrecon_opportunity import depths
        cm = depths({cell}, True, source=src)[cell]
        fields = b.climate.floor_fields(fit[src])
        _, threshold, se = fields["v1" if site["v1"] else "v2"]
        card[src] = dict(cm=cm, threshold=threshold, se=se, verdict=b.climate.verdict(cm,threshold,se))
        if src == "G02-12":
            card["active"] = b.climate.verdict(cm, *fields["v1"][1:])
        if src == "G02-22":
            card.update(cm=cm, floor_v1=b.climate.verdict(cm, *fields["v1"][1:]),
                        floor_v2=b.climate.verdict(cm, *fields["v2"][1:]))
    if card["G02-22"]["verdict"] != "pass" or town["registry"] != (card["lane"] == "verify-doyu"):
        raise ValueError("inconsistent candidate")
    return card


def write_context(card):
    """Clip complete, checksum-verified municipal XML lots to the usual HB window."""
    lot = sh.geometry.shape(card["map"]["base"])
    clip = lot.buffer(.002)
    sources = c.trim.sources(clip)
    rows = [g for pin, _ in sources for g, _, _ in c.trim.archive((pin, clip))]
    path = inputs.ROOT / "docs/snowrecon_neighbors" / (card["id"] + ".geojson")
    parts = [p["geometry"] for p in card["map"]["parcels"]]
    b.write_neighbors(path, dict(parcel_geometries=parts), lot, surrounding=rows)
    card["neighbors"] = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                             archives=[pin["sha256"] for pin, _ in sources])


def publish(cards, *, reserve=False):
    # Reserve numbers with Run 61's existing allocator. Do not add a live HB row.
    book = b.read(b.ID_BOOK)
    rows = [dict(municipality=c["municipality"], parcels=c["map"]["parcels"], mesh=c["cell"],
                 area_ha=c["ha"], card=c) for c in cards]
    for pid, row in b.number(rows, book).items():
        if reserve and pid not in book:
            book[pid] = b.lot_key(row)
        if book.get(pid) != b.lot_key(row):
            raise ValueError("reserve the new HB identity and refresh input stamps first")
        row["card"].update(id=pid, group=pid)
    if reserve:
        b.ID_BOOK.write_text(json.dumps(dict(sorted(book.items())), indent=2)+"\n")
        return
    cards.sort(key=order)
    for i, card in enumerate(cards, 1):
        card["rank"] = i
        write_context(card)
    from snowrecon_hb_discretion import hokkaido
    discretion = hokkaido(inputs.cached_payload(inputs.CURRENT_SEARCH))
    product = inputs.CURRENT_CARDS
    (inputs.ROOT / product).write_text(json.dumps(inputs.stamped(product, dict(cards=cards, discretion=discretion)), ensure_ascii=False,
                                                allow_nan=False, indent=1)+"\n")


def validate(report, cards):
    sites = {s["fingerprint"]:s for s in report["sites"]}
    book = b.read(b.ID_BOOK)
    if sorted(cards, key=order) != cards:
        raise ValueError("current card order")
    occupied = [sh.geometry.shape(r["map"]["base"]) for r in inputs.cached_payload(inputs.DECISIONS)["cards"]]
    occupied.extend(sh.geometry.shape(g) for row in inputs.cached_payload(inputs.BATCH)["plots"].values()
                    for g in row["parcel_geometries"])
    for i, card in enumerate(cards, 1):
        site = sites.pop(card["fingerprint"])
        parts = card["map"]["parcels"]
        key = b.lot_key(dict(municipality=card["municipality"], parcels=parts))
        geom = sh.union_all([sh.geometry.shape(p["geometry"]) for p in parts])
        trial, = [r for r in next(g["towns"][site["town"]] for g in report["groups"].values()
                                 if site["town"] in g["towns"])["trials"]
                  if r["gate"]=="passed" and r["outline"] == site["fingerprint"]]
        path = inputs.ROOT / "docs/snowrecon_neighbors" / (card["id"] + ".geojson")
        context = card["neighbors"]
        lines = sh.geometry.shape(b.read(path)["features"][0]["geometry"])
        if (hashlib.sha256(path.read_bytes()).hexdigest() != context["sha256"]
                or not context["archives"] or not set(context["archives"]) <= {r["sha256"] for r in b.read("scripts/snowrecon_moj2026.json")}
                or lines.difference(geom.buffer(1e-7)).length <= 0):
            raise ValueError("missing or changed surrounding parcel outlines")
        if any(geom.intersection(other).area > 0 for other in occupied):
            raise ValueError("overlapping current result")
        occupied.append(geom)
        if (book.get(card["id"]) != key or c.digest(geom) != site["fingerprint"]
                or not sh.geometry.shape(card["map"]["base"]).equals(geom)
                or card["municipality"] != site["town"] or card["rank"] != i
                or card["cell"] != b.climate.mesh_code(*site["low"][::-1])
                or card["flag"] == site["fits"] or card["road_m"] != trial["road_m"]
                or any(card[k] != site[k] for k in ("needs","natural","lane","audit","low","floor_src",
                                                      "km","graded","cat_km"))
                or any(card[k] != trial[k] for k in ("median","p25","steep"))
                or not card["map"]["cat"] or not card["map"]["natural" if site["natural"] else "track"]
                or not card["model_test"]["passed"] or not card["station_id"]
                or len(card["capacity"]["tiers"]) != 4):
            raise ValueError("current card evidence")
        from snowrecon_g02_22_search import result_town
        if assemble(site,card.copy(),result_town(report["groups"],site["town"])) != card:
            raise ValueError("current card snow")
    if sites:
        raise ValueError("missing current decision")


def main():
    import snowrecon_g02_22_search as search
    report = inputs.cached_payload(inputs.CURRENT_SEARCH)
    cards = []
    for site in report["sites"]:
        town = search.result_town(report["groups"], site["town"])
        card, capacity, geoms = build(site, town)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"site.json"
            path.write_text(json.dumps([card,capacity,[sh.geometry.mapping(g) for g in geoms]]))
            env = dict(os.environ, PYTHONPATH=os.environ.get("SNOWRECON_RANK_PYTHONPATH", "scripts"))
            subprocess.run([os.environ.get("RANK_PYTHON",sys.executable), __file__, "--rank", str(path)],
                           check=True, env=env)
            cards.append(assemble(site,json.loads(path.read_bytes()),town))
    publish(cards, reserve=sys.argv[1:] == ["--reserve"])


if __name__ == "__main__":
    if sys.argv[1:2] == ["--rank"]:
        path = Path(sys.argv[2])
        card, capacity, geoms = json.loads(path.read_bytes())
        result = rank_tiers(card, capacity, [sh.geometry.shape(g) for g in geoms], Path(os.environ["MODEL"]))
        path.write_text(json.dumps(result, allow_nan=False))
    else:
        main()
