"""Conditional Plot Swipe deck. Rebuild offline from pinned reports and audit evidence."""

import argparse
import csv
import hashlib
import io
import os
import json
from pathlib import Path

import shapely as sh

import snowrecon_batch as batch
import snowrecon_core as core
import snowrecon_handoff_audit as audit
import snowrecon_inputs as inputs
from snowrecon_snowline import mesh_code, load_mesh, CACHE

ROOT = inputs.ROOT
PACKET = ROOT / "data/snowrecon_handoff_conditional.csv"
RESORTS = {
    "niseko": "Niseko United",
    "rusutsu": "Rusutsu Resort Ski Area",
    "furano": "Furano ski resort",
}
TBAR = inputs.TBAR_DECISION
# The packet ships with the deck on main. PR commit IDs can disappear after squash.
MAP_REVISION = "main"
SEEDS = "scripts/snowrecon_tbar_seeds.json"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def flag_rows():
    decision = inputs.cached_payload(TBAR)
    seeds = batch.read(SEEDS)
    book = batch.read(batch.ID_BOOK)
    (scenario,) = [s for s in decision["scenarios"] if s["role"] == "flag" and s["graded"]]
    for fingerprint in scenario["added"]:
        item = decision["rows"][fingerprint]
        pin = seeds[fingerprint]
        require(
            all(item["checks"].values())
            and item["lane"] == "base"
            and not item["fits"]
            and item["audit"] in inputs.PASSING
            and not item["natural"]
            and not pin["ski"],
            "ineligible flag site",
        )
        lots = item["map"]["parcels"]
        row = dict(
            municipality=item["town"],
            lane="conditional",
            area_ha=item["base_ha"],
            parcel_count=item["lots"],
            parcels=[{k: p[k] for k in ("所在", "地番")} for p in lots],
            parcel_geometries=[p["geometry"] for p in lots],
            chiban_source="MOJ 2026 XML " + pin["archive"],
        )
        (pid,) = [i for i, digest in book.items() if digest == batch.lot_key(row)]
        parts = [sh.geometry.shape(p["geometry"]) for p in lots]
        require(
            [audit.digest(p) for p in parts] == pin["base"]
            and audit.digest(sh.union_all(parts)) == fingerprint
            and sh.union_all(parts).equals(sh.geometry.shape(item["map"]["base"])),
            pid,
        )
        yield pid, row, item


def lift_areas():
    regions = inputs.cached_payload(inputs.AUDIT)["regions"]
    for name, label in RESORTS.items():
        (area,) = [a for region in regions.values() for a in region["areas"] if a["name"] == label]
        yield name, area


def lifts_from_pbf(path):
    import osmium

    pin = batch.read(inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"]
    require(hashlib.sha256(path.read_bytes()).hexdigest() == pin, "unreviewed OSM")
    wanted = {a["base_lift"]: (name, a["base_cell"]) for name, a in lift_areas()}
    nodes = {}
    ways = (
        osmium.FileProcessor(str(path))
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
    )
    for way in ways:
        if way.id in wanted:
            name, cell = wanted[way.id]
            # Floor-check stores way IDs. Require exactly one endpoint in the recorded base cell.
            (node,) = [n for n in (way.nodes[0], way.nodes[-1]) if mesh_code(n.lat, n.lon) == cell]
            nodes[name] = dict(way=way.id, node=node.ref, point=[node.lon, node.lat])
    require(nodes.keys() == RESORTS.keys(), "missing lift endpoint")
    return nodes


def replay(path):
    """Reconcile the four whole-lot assemblies against local pinned XML and AMX."""
    flags = list(flag_rows())
    reports = {}
    for sha in sorted({r["chiban_source"].split()[-1] for _, r, _ in flags}):
        group = [(pid, r, item) for pid, r, item in flags if r["chiban_source"].endswith(sha)]
        require(
            (Path(os.environ["SNOWRECON_MOJ_CACHE"]) / Path(audit.MANIFEST[sha]).name).is_file(),
            "missing XML",
        )
        source = audit.archive((sha, [r for _, r, _ in group]))
        for pid, r, item in group:
            base = item["map"]["base"]
            for key in batch.honshu.tiles(sh.geometry.shape(base).buffer(0.0001)):
                require(batch.scan.parcels.tile_path(batch.honshu.CACHE, key).exists(), "missing AMX")
            proof = audit.audit(pid, r, dict(geometry=base), source, {}, preview=True)
            require(proof["status"] in inputs.PASSING and not proof["fixes"], pid)
            reports[pid] = proof
    codes = {
        mesh_code(*r["run"][-1][::-1])
        for pid, r in batch.read(inputs.BATCH)["plots"].items()
        if pid in batch.read(inputs.POLICY_REPORT)["plots"]
    }
    for _, _, item in flags:
        codes.add(mesh_code(*item["map"]["track"]["coordinates"][-1][:2][::-1]))
    require(all((CACHE / f"G02-12_{c[:4]}-jgd_GML.zip").exists() for c in codes), "missing G02")
    proof = dict(
        audits=reports,
        lifts=lifts_from_pbf(path),
        cm=load_mesh(codes, batch.read(inputs.MESH)["sha256"]),
    )
    (ROOT / inputs.DECISION_PROOF).write_text(json.dumps(proof, indent=2, sort_keys=True) + "\n")


def proximity(center, nodes, areas):
    require(nodes.keys() == areas.keys() == RESORTS.keys(), "resort inventory")
    result = {}
    for name, a in areas.items():
        n = nodes[name]
        require(
            n["way"] == a["base_lift"] and mesh_code(*n["point"][::-1]) == a["base_cell"], "wrong lift"
        )
        result[name] = round(core.hav_km(center[::-1], n["point"][::-1]), 3)
    return result


def groups(rows):
    """Components include the live baseline. Keep direct edges separate from transitive membership."""
    import itertools

    keys = {
        pid: {(r["municipality"], *audit.key(p)) for p in inputs.parcel_refs(r)}
        for pid, r in rows.items()
    }
    shapes = {
        pid: sh.union_all([sh.geometry.shape(g) for g in r["parcel_geometries"]])
        for pid, r in rows.items()
    }
    labels = {pid: pid for pid in rows}
    shared = {pid: [] for pid in rows}
    pairs = []
    for a, b in itertools.combinations(sorted(rows), 2):
        n = len(keys[a] & keys[b])
        area = core.to_metres(shapes[a].intersection(shapes[b]), core.local_crs(shapes[a])).area
        if n:
            shared[a].append(b)
            shared[b].append(a)
        if n or area > 0:
            pair = {labels[a], labels[b]}
            labels = {p: min(pair) if v in pair else v for p, v in labels.items()}
        pairs.append(dict(ids=[a, b], lots=n, m2=round(area, 4)))
    return labels, shared, pairs


def scenarios(cards, baseline, labels):
    current = {labels[p] for p in baseline}
    result = []
    for mask in range(8):
        enabled = [
            name for i, name in enumerate(("graded", "tbar_flag", "Kamikawa_v2")) if mask & (1 << i)
        ]
        ids = [c["id"] for c in cards if set(c["needs"]) <= set(enabled)]
        added = sorted({labels[p] for p in ids} - current)
        result.append(dict(enabled=enabled, ids=ids, groups=added, total=len(current) + len(added)))
    return result


def current_rows(cards):
    """Additional audited current-normal rows only. Keep Run 86 scenarios intact."""
    for card in cards:
        require(card["audit"] in inputs.PASSING and card["G02-22"]["verdict"] == "pass",
                "current handoff eligibility")
        if card["lane"] == "verify-doyu":
            continue
        for lot in card["map"]["parcels"]:
            row = {k:card[k] for k in ("id","municipality","road_m","land_use","permit","audit",
                    "floor_v1","floor_v2","resort","resort_km","view_method","station","station_id",
                    "station_km","observed_pairs","capacity_days","storm_days","lasts_to_refill")}
            row.update(所在=lot["所在"], 地番=lot["地番"], parcel_area_m2=lot["area_m2"],
                       projected_crs=card["crs"], assembly_area_ha=card["ha"], vertical_m=card["relief"],
                       terrain_basis="dem1a", coverage_ratio=1, relief_1a=card["relief"],
                       return_msr_median=card["median"], return_msr_p25=card["p25"],
                       steep_1a=card["steep"], return_mode="natural" if card["natural"] else "graded",
                       cat=True, tbar=not card["flag"], alternative_group=card["group"],
                       needs="+".join(card["needs"]), view_targets=" ".join(card["view_targets"] or []),
                       lane="conditional", check="conditional",
                       map_link=f"https://raw.githack.com/Horizon88/land-app/{MAP_REVISION}/docs/index.html?plot={card['id']}#snowrecon-decisions")
            row["floor(active)"] = card["active"]
            row["switch needed"] = " + ".join(card["needs"])
            row.update(zip(inputs.SNOW_COLUMNS, inputs.snow_fields(card["G02-22"])))
            yield row


def csv_packet(cards, preview):
    out = io.StringIO()
    writer = csv.DictWriter(
        out,
        fieldnames=list(next(iter(preview.values())))
        + ["alternative_group", "needs", "shares_lots_with"],
        lineterminator="\n",
    )
    writer.writeheader()
    snow = inputs.snow_labels()
    for c in cards:
        require(c["audit"] in inputs.PASSING, "unaudited site")
        pid = c["id"]
        for lot in c["map"]["parcels"]:
            ref = (pid, *audit.key(lot))
            if c["flag"]:
                row = {
                    k: c[k]
                    for k in (
                        "id",
                        "municipality",
                        "road_m",
                        "permit",
                        "land_use",
                        "floor_v1",
                        "floor_v2",
                        "audit",
                        "resort",
                        "resort_km",
                        "view_method",
                        "storm_days",
                        "capacity_days",
                        "station",
                        "station_id",
                        "station_km",
                        "observed_pairs",
                        "lasts_to_refill",
                    )
                }
                row.update(
                    所在=lot["所在"],
                    地番=lot["地番"],
                    parcel_area_m2=lot["area_m2"],
                    projected_crs=c["crs"],
                    assembly_area_ha=c["ha"],
                    cat=True,
                    tbar=False,
                    terrain_basis="dem1a",
                    coverage_ratio=1,
                    relief_1a=c["relief"],
                    return_msr_median=c["median"],
                    return_msr_p25=c["p25"],
                    return_mode="graded",
                    view_targets=" ".join(c["view_targets"] or []),
                )
                row["floor(active)"] = c["floor_v1"]
                row["switch needed"] = "Graded return + T-bar flag"
            else:
                row = preview[ref].copy()
            row.update(
                lane="conditional",
                check="conditional",
                alternative_group=c["group"],
                needs="+".join(c["needs"]),
                shares_lots_with=" ".join(c["shares"]),
                map_link=f"https://raw.githack.com/Horizon88/land-app/{MAP_REVISION}/docs/index.html?plot={pid}#snowrecon-decisions",
            )
            row.update(zip(inputs.SNOW_COLUMNS, inputs.snow_fields(snow[pid])))
            writer.writerow(row)
    writer.writerows(current_rows(inputs.cached_payload(inputs.CURRENT_CARDS)["cards"]))
    return out.getvalue()


def build():
    proof = batch.read(inputs.DECISION_PROOF)
    areas = dict(lift_areas())
    policy = inputs.cached_payload(inputs.POLICY_REPORT)
    baseline = policy["verified_ids"]
    preview = list(csv.DictReader((ROOT / inputs.PREVIEW_CSV).read_text().splitlines()))
    preview_refs = {(r["id"], *audit.key(r)): r for r in preview}
    real = {
        r["id"]
        for r in csv.DictReader((ROOT / "data/snowrecon_handoff_batch.csv").read_text().splitlines())
    }
    require(set(baseline) == real and len(preview_refs) == len(preview), "handoff mismatch")
    plots = inputs.cached_payload(inputs.BATCH)["plots"]
    audits = inputs.cached_payload(inputs.HANDOFF_AUDIT)["plots"]
    flags = {pid: (row, v) for pid, row, v in flag_rows()}
    require(
        flags.keys() == proof["audits"].keys() and not flags.keys() & plots.keys(),
        "conditional id collision",
    )
    graded = list(dict.fromkeys(r["id"] for r in preview))
    require(set(graded) == set(policy["plots"]) and not real.intersection(graded), "preview membership")
    rows = {**{p: plots[p] for p in baseline + graded}, **{p: r for p, (r, _) in flags.items()}}
    labels, shared, pairs = groups(rows)
    targets = {
        k: v for row in inputs.cached_payload(TBAR)["rows"].values() for k, v in row["targets"].items()
    }
    cards = []
    for pid in [*flags, *graded]:
        r = rows[pid]
        is_flag = pid in flags
        status = (proof["audits"] if is_flag else audits)[pid]
        require(
            status["status"] in inputs.PASSING
            and not status["errors"]
            and status["input_sha256"] == inputs.parcel_digest(r),
            pid + " audit",
        )
        if is_flag:
            require(
                status["lane"] == "conditional"
                and not status["fixes"]
                and status["sha256"] == r["chiban_source"].split()[-1]
                and status["sha256"] in audit.MANIFEST
                and status["parcels"] == r["parcel_count"] == len(r["parcels"]),
                pid + " archive",
            )
        parts = [sh.geometry.shape(g) for g in r["parcel_geometries"]]
        require([audit.digest(g) for g in parts] == status["hashes"], pid + " lot hashes")
        geom = sh.union_all(parts)
        crs = core.local_crs(geom)
        center = list(geom.centroid.coords[0])
        lots = [
            dict(
                所在=p["所在"],
                地番=p["地番"],
                area_m2=p.get("area_m2", round(core.to_metres(g, crs).area, 2)),
                geometry=sh.geometry.mapping(g),
            )
            for p, g in zip(inputs.parcel_refs(r), parts)
        ]
        if is_flag:
            v = flags[pid][1]
            m = v["map"]
            lift = v["lift"]
            planner = v["planner"]
            track = m["track"]
            cat = m["cat"]
            code = mesh_code(*track["coordinates"][-1][:2][::-1])
            fields = dict(
                needs=["graded", "tbar_flag"],
                relief=v["relief"],
                median=v["median"],
                p25=v["p25"],
                graded=v["graded"],
                steep=v["steep"],
                road_m=v["road_m"],
                permit=v["permit"],
                land_use="screen passed" if v["checks"]["land_use"] else None,
                floor_v1="pass" if v["checks"]["snow"] else None,
                floor_v2=None,
                cat_km=v["cat_km"],
                cat_ratio=v["cat_km_per_100m"],
                share=v["share_le25"],
                reason=lift["reason"],
                length=lift["length_m"],
                gain=lift["gain_m"],
                snow_point="graded track bottom",
            )
            line = lift["line"]
        else:
            path = ROOT / f"docs/snowrecon_batch/{pid}.json"
            require(
                hashlib.sha256(path.read_bytes()).hexdigest() == r["overlay_sha256"], pid + " overlay"
            )
            m = json.loads(path.read_bytes())
            planner = r["planner"]
            track = m["return_track"]["geometry"]
            cat = m["paths"]["cat"]
            line = m["tbar"]["coordinates"]
            code = mesh_code(*r["run"][-1][::-1])
            route = r["routes"]["cat"]
            needs = [
                {"return_graded": "graded", "Kamikawa": "Kamikawa_v2"}[k]
                for k in policy["plots"][pid]["needed"]
            ]
            fields = dict(
                needs=needs,
                relief=r["relief_1a"],
                median=r["return_msr"]["median"],
                p25=r["return_msr"]["p25"],
                graded=[r["graded_3m"], r["graded_5m"]],
                steep=r["steep_msr"]["median"],
                road_m=r["road_m"],
                permit=r["permit"],
                land_use=r["land_use"],
                floor_v1=r["floor_v1"],
                floor_v2=r.get("floor_v2"),
                cat_km=route["cat_route_km"],
                cat_ratio=round(route["cat_route_km"] * 100 / r["graded_1a"], 4),
                share=1 if route["max_grade"] <= 25 else None,
                reason=r["lift"]["tbar_reason"],
                length=r["lift"]["tbar_len_m"],
                gain=r["lift"]["tbar_gain_m"],
                road_class=r["routes"]["road"].get("road_class"),
                track_km=r["return_track_km"],
                turns=r["return_switchbacks"],
                max_deg=r["return_max_deg"],
                snow_point="run bottom",
            )
        weather = inputs.select(
            planner,
            {
                "resort",
                "resort_km",
                "view_method",
                "view_targets",
                "view_clear_m",
                "storm_days",
                "capacity_days",
                "lasts_to_refill",
                "station",
                "station_id",
                "station_km",
                "observed_pairs",
                "assumptions",
            },
        )
        rays = {
            name: [planner["observer"][:2], targets[name][:2]]
            for name in planner["view_clear_m"]
            if name in targets
        }
        cards.append(
            dict(
                id=pid,
                municipality=r["municipality"],
                lane="conditional",
                flag=is_flag,
                ha=r["area_ha"],
                audit=status["status"],
                group=labels[pid],
                shares=shared[pid],
                crs=f"EPSG:{crs}",
                cell=code,
                cm=proof["cm"][code],
                km=proximity(center, proof["lifts"], areas),
                **fields,
                **weather,
                map=dict(
                    base=sh.geometry.mapping(geom),
                    parcels=lots,
                    cat=cat,
                    track=track,
                    tbar=line,
                    rays=rays,
                ),
            )
        )
    require(
        {(c["id"], *audit.key(l)) for c in cards if not c["flag"] for l in c["map"]["parcels"]}
        == preview_refs.keys(),
        "preview lots",
    )
    return inputs.stamped(
        inputs.DECISIONS, dict(cards=cards, pairs=pairs, scenarios=scenarios(cards, baseline, labels))
    ), csv_packet(cards, preview_refs)


def generate(check=False):
    report, packet = build()
    for path, text in (
        (
            ROOT / inputs.DECISIONS,
            json.dumps(report, ensure_ascii=False, indent=1, allow_nan=False) + "\n",
        ),
        (PACKET, packet),
    ):
        if check:
            require(path.read_bytes() == text.encode(), f"stale {path.name}")
        else:
            path.write_text(text)
    print(
        "Conditional sites",
        len(report["cards"]),
        "lookup rows",
        len(packet.splitlines()) - 1,
        "scenario totals",
        [s["total"] for s in report["scenarios"]],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--replay",
        type=Path,
        help="Refresh audit and local evidence from the pinned Hokkaido PBF, G02 and MOJ caches",
    )
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.replay:
        replay(args.replay)
    generate(args.check)
