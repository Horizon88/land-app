"""Offline Honshu replay. Preserve the old measurements and each independent stop."""

from collections import Counter
from pathlib import Path
from functools import lru_cache
import os, csv, io
import numpy as np
import shapely as sh
from shapely.ops import transform
from pyproj import Transformer
import snowrecon_honshu_closed as c
import snowrecon_honshu_ledger as ledger
from snowrecon_honshu_closed import read, write, inputs, order, belt

WORK = Path(os.environ.get("HONSHU_RULE_CACHE", c.CACHE / "rules"))
P1 = c.OLD / "p1"
PINS = read(belt.SOURCES)
OUT = "docs/snowrecon_honshu_rules.json"
EVIDENCE = "scripts/snowrecon_honshu_rules_sources.json"
GASSAN = "docs/snowrecon_honshu_gassan.json"
metric = Transformer.from_crs(4326, 32654, always_xy=True).transform


def metres(g):
    return transform(metric, g)


def pinned(name):
    path = P1 / name
    if belt.digest(path) != PINS[name]["sha256"]:
        raise ValueError(name)
    return path


def ski_ways():
    import osmium

    for name in ("tohoku.pbf", "chubu.pbf"):
        path = pinned(name)
        cache = WORK / (PINS[name]["sha256"] + ".ski")
        if not cache.exists():
            keys = [
                prefix + key
                for key in ("piste:type", "aerialway", "landuse", "club", "leisure", "tourism", "sport")
                for prefix in ("", "disused:", "abandoned:")
            ]
            ways = (
                osmium.FileProcessor(path)
                .with_locations()
                .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
                .with_filter(osmium.filter.KeyFilter(*keys))
            )
            rows = []
            for w in ways:
                tags = {t.k.split(":")[-1]: t.v for t in w.tags}
                area = (
                    tags.get("landuse") == "winter_sports"
                    or tags.get("tourism") == "resort"
                    or "club" in tags
                    or tags.get("leisure") == "golf_course"
                )
                line = "aerialway" in tags or any(t.k.endswith("piste:type") for t in w.tags)
                if not (area or line):
                    continue
                pts = [(n.lon, n.lat) for n in w.nodes if n.location.valid()]
                if len(pts) < 2:
                    continue
                if area and len(pts) > 3 and pts[0] == pts[-1]:
                    rows.append([False, sh.Polygon(pts).wkb_hex])
                if line:
                    rows.append([True, sh.LineString(pts).wkb_hex])
            write(cache, rows)
        for line, wkb in read(cache):
            g = metres(sh.from_wkb(wkb))
            yield g.buffer(30) if line else sh.make_valid(g)


def ski_index():
    features = order.extract(order.CACHE, True)
    areas = [
        metres(sh.make_valid(sh.geometry.shape(f["geometry"])))
        for f in features
        if f["geometry"]
        and f["geometry"]["type"] in ("Polygon", "MultiPolygon")
        and any("JP-" in (p.get("iso3166_2") or "") for p in f["properties"].get("places", []))
    ]
    return sh.STRtree(areas + list(ski_ways()))


def resort_land(fraction):
    return fraction > 0.10


def share(g, tree):
    ii = sorted(tree.query(g, predicate="intersects"))
    return sh.union_all(tree.geometries[ii]).intersection(g).area / g.area if ii else 0.0


def national(a13, modern, contract, protection):
    if protection > 0:
        return "protected_base"
    if contract:
        return "contract_10m"
    if a13 is None or modern is None:
        return "boundary_unknown"
    if max(a13, modern) > 5:
        return "national_depth"


def steep(run, cat=False, descent=False):
    if run >= 100:
        return "steep_penalty" if cat and descent else "steep"


def vertical(relief, median, p25):
    misses = [
        dict(metric=k, value_m=x, shortfall_m=t - x)
        for k, x, t in [("relief", relief, 150), ("median", median, 150), ("p25", p25, 140)]
        if x < t
    ]
    if not misses:
        return "pass", []
    return (
        "discretion"
        if len(misses) == 1 and misses[0]["shortfall_m"] <= ledger.DISCRETION_MARGIN_M
        else "fail"
    ), misses


def edge_layers():
    for name in ["W01-14.zip", "W09-05.zip", "N03-20260101_06_GML.zip"] + [
        f"A{k}-15_06_GML.zip" for k in [10, 11, 12, 13, 15]
    ]:
        src = next(
            d / name
            for d in (P1, c.CACHE, Path(os.getenv("HONSHU_EXTRA", "/tmp/hbnew")))
            if (d / name).is_file() and belt.digest(d / name) == PINS[name]["sha256"]
        )
        target = WORK / name
        if not target.exists():
            target.symlink_to(src.resolve())
        if belt.digest(target) != PINS[name]["sha256"]:
            raise ValueError(name)
    belt.CACHE = WORK
    return {k: sh.STRtree(list(belt.shape_files("06", k))) for k in ("06", "08", "10")}


def tsukioka(card, index):
    layers = edge_layers()
    lots = []
    for p in card["lots"]:
        g = ledger.geometry(p)
        areas = {
            k: metres(g.intersection(sh.union_all(t.geometries[sorted(t.query(g))]))).area
            for k, t in layers.items()
        }
        lots.append(
            dict(
                地番=p["地番"],
                areas_m2=areas,
                land=belt.batch.status(g, belt.land_layers("06")),
                resort_fraction=share(metres(g), index),
            )
        )
    xy = card["cut"]["low"]
    ledger.b.CACHE = P1
    ledger.CACHE = WORK
    route = ledger.drive(xy)
    with np.load(WORK / "station.npz") as data:
        i = np.argmin(((data["x"] - xy[0]) * 0.77) ** 2 + (data["y"] - xy[1]) ** 2)
        road = float(data["distance"][i]) / 1000 if route["km"] is not None else None
        station = data["station"].tolist()
    centre = xy
    resorts = []
    for f in order.extract(order.CACHE, True):
        p = f["properties"]
        if (
            f["geometry"]
            and p.get("status") == "operating"
            and p.get("name")
            and any("JP-06" == q.get("iso3166_2") for q in p.get("places", []))
        ):
            resorts.append(
                (
                    c.distance(centre, sh.geometry.shape(f["geometry"]).centroid.coords[0]) / 1000,
                    p["id"],
                    p["name"],
                )
            )
    return dict(
        lots=lots,
        centroid_resorts=sorted(resorts)[:2],
        morioka=dict(
            station_node=ledger.STATION, road_km=road, great_circle_km=c.distance(station, xy) / 1000
        ),
    )


@lru_cache(2)
def forests(pref):
    return {
        k: sh.STRtree([sh.make_valid(g) for gs, _ in c.vector(f"A13-15_{pref}_GML.zip", k) for g in gs])
        for k in ("08", "10")
    }


def pixels(g):
    c.corridor.DIR = c.CACHE
    ranges = []
    count = missing = 0
    for x, y in belt.tiles(g, 15):
        key = (15, x, y)
        xx, _ = c.corridor.xy(x + (np.arange(256) + 0.5) / 256, y)
        _, yy = c.corridor.xy(x, y + (np.arange(256) + 0.5) / 256)
        mask = sh.contains_xy(g, xx[None, :], yy[:, None])
        count += int(mask.sum())
        if not (c.CACHE / c.corridor.tile_name(key)).exists():
            missing += int(mask.sum())
            continue
        z = c.corridor.load_tile(key)[mask]
        missing += int((~np.isfinite(z)).sum())
        if np.isfinite(z).any():
            ranges.extend([float(np.nanmin(z)), float(np.nanmax(z))])
    return dict(
        min_m=min(ranges, default=None), max_m=max(ranges, default=None), missing=missing, pixels=count
    )


def grow(r, labels, tree, index):
    from snowrecon_kokuyu2025 import depth

    d = r["diagnosis"]
    low = (d.get("near") or {}).get("new_low", r["low"])
    roots = sorted(map(int, tree.query(sh.Point(low), predicate="covered_by")))
    if not roots:
        raise ValueError(r["site"])
    table = {}
    edges = []
    gs = tree.geometries

    def add(i, ring):
        if i in table:
            return
        g = gs[i]
        m = metres(g)
        layers = forests(labels[i]["code"][:2])

        def cut(k):
            t = layers[k]
            return metres(g.intersection(sh.union_all(t.geometries[sorted(t.query(g))])))

        nat, protected = cut("08"), cut("10")
        width = depth(m, nat)
        fraction = share(m, index)
        dist = min(m.distance(metres(gs[j])) for j in roots)
        size = transform(c.EQUAL, g).area
        role = (
            "outside_300m"
            if ring == 2 and dist > 300
            else (
                "resort_land"
                if resort_land(fraction)
                else (
                    "national_depth"
                    if width > 5
                    else (
                        "under_size"
                        if size < 1000
                        else (
                            "protected_low"
                            if protected.area and i in roots
                            else "ski_through_pending_private_check" if protected.area else "base"
                        )
                    )
                )
            )
        )
        table[i] = dict(
            **labels[i],
            ring=ring,
            area_m2=size,
            distance_m=dist,
            role=role,
            resort_fraction=fraction,
            a13_m2=nat.area,
            a13_depth_upper_m=width,
            protection_m2=protected.area,
        )

    for i in roots:
        add(i, 0)
    adj = {}
    for ring in (0, 1):
        for i in sorted(j for j, p in table.items() if p["ring"] == ring):
            for j in sorted(map(int, tree.query(gs[i], predicate="intersects"))):
                if (
                    j == i
                    or (j in table and table[j]["ring"] == ring and j < i)
                    or (j in table and table[j]["ring"] < ring)
                ):
                    continue
                shared = metres(gs[i].boundary.intersection(gs[j].boundary)).length
                add(j, ring + 1)
                edges.append([i, j, shared])
                if shared >= 10:
                    adj.setdefault(i, set()).add(j)
                    adj.setdefault(j, set()).add(i)
    allowed = {"base", "ski_through_pending_private_check"}
    for i, p in table.items():
        if p["ring"] and not (
            adj.get(i, set()).intersection(roots)
            or any(adj.get(j, set()).intersection(roots) for j in adj.get(i, []))
        ):
            p["edge_stop"] = "short_shared_edge"
        if p["role"] in allowed and not p.get("edge_stop"):
            p.update(pixels(gs[i]))
    beam = {(i,) for i in roots}
    attempts = []
    for n in range(1, 6):
        pending = []
        for group in sorted(beam):
            lots = [table[i] for i in group]
            stop = next((p["role"] for p in lots if p["role"] not in allowed), None)
            lo = min((p["min_m"] for p in lots if p.get("min_m") is not None), default=None)
            hi = max((p["max_m"] for p in lots if p.get("max_m") is not None), default=None)
            relief = hi - lo if hi is not None else None
            if not stop:
                if any(p["missing"] or not p["pixels"] for p in lots):
                    stop = "dem5a_gap"
                elif relief < 145:
                    stop = "relief"
                else:
                    stop = "full_dem1a_required"
                pending.append((-(relief or 0), group))
            attempts.append(
                dict(
                    lots=group,
                    dem5a_relief_m=relief,
                    shortfall_m=max(0, 150 - relief) if relief is not None else None,
                    first_stop=stop,
                )
            )
        ranked = sorted(pending)
        for _, group in ranked[16:]:
            next(a for a in reversed(attempts) if a["lots"] == group)["expansion_stop"] = "beam_16"
        beam = {
            tuple(sorted((*group, j)))
            for _, group in ranked[:16]
            for i in group
            for j in adj.get(i, [])
            if j not in group and table[j]["role"] in allowed and not table[j].get("edge_stop")
        }
        if not beam:
            break
    used = {i for a in attempts for i in a["lots"]}
    for i, p in table.items():
        if i not in used and p["role"] in allowed and "edge_stop" not in p:
            p["edge_stop"] = "no_eligible_chain"
    return dict(
        site=r["site"],
        low=low,
        missing_municipalities=r["coverage"]["missing"],
        lots={str(i): p for i, p in table.items()},
        edges_m=edges,
        attempts=attempts,
    )


def growth(closed, index):
    seeds = {s["id"]: s for s in closed["seeds"]}
    rows = [
        r
        for r in closed["rows"]
        if r["first_stop"] == "coverage_stop"
        or (
            r["diagnosis"]["category"] == "a"
            and r["diagnosis"]["near"]["distance_m"] <= 50
            and r["diagnosis"]["near"]["loss_m"] <= 5
        )
    ]
    out = []
    for r in sorted(rows, key=lambda r: c.PREFS.index(r["diagnosis"]["code"][:2])):
        seed = seeds[r["site"]]
        labs = []
        geoms = []
        for code in sorted(set(seed["towns"]) - set(r["coverage"]["missing"])):
            for labels, gs in c.lot_stream(code):
                for i in range(len(gs)):
                    labs.append(dict(code=code, **labels[i]))
                    geoms.append(gs[i])
        v = grow(r, labs, sh.STRtree(geoms), index)
        print(r["site"], len(v["lots"]), len(v["attempts"]), flush=True)
        out.append(v)
    return out


def scan():
    WORK.mkdir(exist_ok=True, parents=True)
    c.guard_cache(read(c.PINS))
    index = ski_index()
    card = read(order.EDGE)["card"]
    closed = read(c.OUT)
    ledger_data = read(inputs.HONSHU_LEDGER)
    shares = {}
    for row in ledger_data["rows"] + read("docs/snowrecon_honshu_mojgaps.json")["rows"]:
        for p in row["parcels"]:
            key = ledger.fingerprint(row["code"], [p])
            shares[key] = share(metres(ledger.geometry(p)), index)
    districts = {}
    for r in closed["rows"]:
        d = r["diagnosis"]
        if d["category"] == "b":
            code = d["code"]
            raw = read(c.CACHE / (code + ".index"))["arbitrary"]
            for name in d["arbitrary"]:
                districts.setdefault(code, {})[name] = raw[name]
    return dict(
        edge=tsukioka(card, index),
        resort_shares=shares,
        districts=districts,
        growth=growth(closed, index),
    )


def edge_result(card, obs):
    base, through = obs["lots"]
    assert [p["地番"] for p in obs["lots"]] == [p["地番"] for p in card["lots"]]
    f = card["forest"]
    m = card["cut"]
    robust = m["robustness"]
    tier, miss = vertical(m["relief_m"], robust["median_m"], robust["p25_m"])
    stop = national(
        0 if all(p["areas_m2"]["08"] == 0 for p in obs["lots"]) else None,
        f["depth_upper_m"],
        f["contract_10m"],
        base["areas_m2"]["10"],
    )
    if any(resort_land(p["resort_fraction"]) for p in obs["lots"]):
        stop = "resort_land"
    elif any(p["areas_m2"]["06"] or p["land"] != "none" for p in obs["lots"]):
        stop = "land"
    elif steep(max(m["steep_m"], robust["max_steep_m"])):
        stop = "steep"
    elif tier == "fail":
        stop = "vertical"
    if stop:
        raise ValueError("Re-evaluate alternatives: " + stop)
    return dict(
        **obs,
        old_first_stop="national_10m_through",
        rule_refresh="reopened",
        tier=tier,
        misses=miss,
        pref_forest="verify via registry",
        registry="hold",
        canopy="unconfirmed",
        cat_route="unknown",
        tbar="unknown",
        winter_access="unknown",
        sale="unknown",
        easement="unknown",
        grouping="unknown",
    )


def replay_row(r, keys, lot_data, shares):
    old = r["first_stop"]
    checks = []
    for key in keys:
        p = lot_data.get(key, {})
        nat = p.get("kokuyu2025") or {}
        a = p.get("a13_08_sliver") or {}
        checks.append(
            national(
                a.get("a13_depth_upper_m"), nat.get("depth_upper_m"), nat.get("contract_code_10m"), 0
            )
        )
    stop = next((s for s in checks if s), None)
    known = [shares[k] for k in keys if k in shares]
    verdict = "unchanged"
    reason = old
    stats = r["robustness"]
    tier = "fail"
    misses = []
    if stats and r["relief_m"] is not None:
        tier, misses = vertical(r["relief_m"], stats["median_m"], stats["p25_m"])
    if len(keys) > 5:
        verdict, reason = "over_cap", "alternative_over_cap"
    elif any(resort_land(x) for x in known):
        verdict = reason = "resort_land"
    elif old == "steep":
        # No mapped avoiding pair in these historical measurements.
        reason = steep(r["steep_m"] or 0) or old
    elif old in ("relief", "return") and stats and tier != "fail":
        reason = stop or next(
            (
                name
                for gate, name in [
                    ("G1", "land"),
                    ("G2", "low_outside_base"),
                    ("G5", "steep"),
                    ("G7", "snow"),
                    ("G8", "road"),
                ]
                if r["gates"].get(gate) != True
            ),
            None,
        )
        if not reason:
            reason = "full_dem1a_required" if r["dem"] != "DEM1A" else "requires_new_measurement"
            verdict = "reopened"
    return dict(
        steep_m=r["steep_m"],
        geometry_status="resort_footprint_unmapped" if len(known) < len(keys) else "screened",
        key=r["key"],
        old_first_stop=old,
        rule_refresh=verdict,
        reason=reason,
        lots=len(keys),
        boundary_stop=stop,
        missing_footprints=len(keys) - len(known),
        max_resort_fraction=max(known, default=None),
        misses=misses,
    )


def build():
    obs = read(EVIDENCE)
    kok = read(inputs.KOKUYU_2025)
    data = read(inputs.HONSHU_LEDGER)
    groups = {}
    for name in ("rows", "alternatives"):
        groups[name] = [
            replay_row(r, kok["ledger"][r["key"]], kok["lots"], obs["resort_shares"]) for r in data[name]
        ]
    for name in ("corridors_a", "corridors_b", "mojgaps"):
        src = read("docs/snowrecon_honshu_" + name + ".json")
        for kind in ("corridors", "rows", "gaps"):
            if kind not in src:
                continue
            groups[name + "." + kind] = [
                dict(
                    index=i,
                    old_first_stop=r.get("first_stop"),
                    rule_refresh="unchanged",
                    reason=r.get("first_stop")
                    or ("gap_hold" if kind == "gaps" else "source_screen_only"),
                )
                for i, r in enumerate(src[kind])
            ]
    edge = read(order.EDGE)["card"]
    groups["edge"] = [
        dict(
            key=edge["key"],
            old_first_stop=edge["rule_refresh"]["old_first_stop"],
            rule_refresh="reopened",
            reason=edge["tier"],
            registry="hold",
        )
    ]
    groups["edge_alternatives"] = [
        dict(
            key=r["measurement"]["key"],
            old_first_stop=r["first_stop"],
            rule_refresh="reopened",
            reason="alternative_same_ski_through",
            parent=edge["key"],
        )
        for r in read(GASSAN)["replacements"]
        if r["measurement"]["key"] != edge["key"]
    ]
    closed = read(c.OUT)
    pins = read(c.PINS)["moj"]
    windows = {w["site"]: w for w in obs["growth"]}
    groups["closed"] = []
    for r in closed["rows"]:
        d = r["diagnosis"]
        code = d["code"]
        item = dict(
            site=r["site"],
            code=code,
            old_first_stop=r["first_stop"],
            rule_refresh="unchanged",
            reason=r["first_stop"],
            registry="hold",
        )
        if r["site"] in windows:
            attempts = windows[r["site"]]["attempts"]
            item.update(
                rule_refresh="reopened",
                reason="no_complete_site",
                stops=dict(Counter(a["first_stop"] for a in attempts)),
            )
        elif d["reason"] == "archive_unavailable":
            item.update(
                http_history=[pins[code]["error"]], retry="pending_offline", request="archive required"
            )
        else:
            item.update(request=d["arbitrary"] or "no matched arbitrary lots in district")
        groups["closed"].append(item)
    return dict(
        groups=groups,
        counts={k: dict(Counter(x["rule_refresh"] for x in v)) for k, v in groups.items()},
        growth=obs["growth"],
        requests=obs["districts"],
        registry="hold",
        pref_forest="verify via registry",
    )


PACKET = "docs/snowrecon_honshu_rules_packet.csv"


def packet(data):
    f = io.StringIO()
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["code", "所在", "地番", "role", "request", "registry"])
    card = read(order.EDGE)["card"]
    for i, p in enumerate(card["lots"]):
        writer.writerow(
            [
                card["code"],
                p["所在"],
                p["地番"],
                "ski-through only" if i else "base",
                "甲区 区分のみ / 乙区 地上権・分収",
                "hold",
            ]
        )
    for code, names in sorted(data["requests"].items()):
        for name, numbers in sorted(names.items()):
            writer.writerow(
                [
                    code,
                    name,
                    " / ".join(numbers) or "unknown",
                    "district only",
                    "公図 / 地積測量図",
                    "hold",
                ]
            )
    return f.getvalue()


def check(data):
    if data != build() or (inputs.ROOT / PACKET).read_text() != packet(data):
        raise ValueError("Unreviewed Honshu replay or packet")


if __name__ == "__main__":
    import sys

    if "--scan" in sys.argv:
        write(inputs.ROOT / EVIDENCE, scan())
    else:
        data = build()
        print(data["counts"])
        (inputs.ROOT / PACKET).write_text(packet(data))
        write(inputs.ROOT / OUT, inputs.stamped(OUT, data))
