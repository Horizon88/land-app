"""Replay the #226 grid crop using cached, allow-listed parcels. No discovery or tier writes."""

import json
import shutil
from collections import Counter
from pathlib import Path

import shapely as sh
import snowrecon_mtid_gaps as g
import snowrecon_site_profiles as profiles
import snowrecon_winter_access as winter
from shapely.ops import transform
from snowrecon_mtid_gaps import belt, mt, us
from snowrecon_public_contact import public_contact
from snowrecon_terrain import diagnose, segment_return

ROOT = g.ROOT
WORK = Path("/tmp/sr205id")
SOURCE = g.OUT / "shadow.json"
OUT = ROOT / "docs/snowrecon_us/r2-shadow"


def read(p):
    return json.loads(p.read_bytes())


def write(p, v):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(v, separators=(",", ":"), allow_nan=False) + "\n")


def guard():
    free = shutil.disk_usage(ROOT).free
    if free < 5 * 2**30:
        raise RuntimeError("Disk guard")
    return free


def cells():
    return [
        c
        for c in read(SOURCE)["cells"]
        if c["state"] == "ID"
        and any(r["shadow_tier"] == "pass" for r in c.get("sites", []))
    ]


def crop(polys):
    return transform(mt.inverse, sh.box(*sh.total_bounds(polys))).envelope


def terrain(ds, p, row):
    west = belt.west
    w = g.geometry_window(ds, [p], pad_x=2, pad_y=2)
    grid = ds.window_transform(w)
    z = ds.read(1, window=w)
    mask = g.geometry_mask([p], z.shape, grid, invert=True)
    t, _ = diagnose(z, mask, grid.a, "3DEP")
    ev = {}
    ret = segment_return(z, mask, grid.a, local=p, dst=grid, evidence=ev)
    assert ret == row["gates"]["intermediate"]["value"], (
        row["ids"],
        ret,
        row["gates"]["intermediate"]["value"],
    )
    path = [mt.inverse(*(grid * (x + 0.5, y + 0.5))) for y, x in ev["path"]]
    length = 30 * (len(path) - 1)
    info = west.terrain(ds, p, row["lat"], row["lon"])
    assert info["drop"] == row["drop"]
    return dict(
        return_line={
            "polyline": path,
            "length_m": length,
            "vertical_m": ret,
            "grade_pct": 100 * ret / length,
        },
        pct_35p=t["pct_35p"],
        **{k: info[k] for k in ("cat", "tracked", "view_rays", "steep_max_run_m")},
    )


def representatives():
    groups = read(SOURCE)["summary"]["states"]["ID"]["shadow_sites"]
    choices = [r for c in cells() for r in c["sites"] if r["shadow_tier"] == "pass"]
    picked = []
    for group in groups:
        options = [r for r in choices if set(r["ids"]) <= set(group)]
        assert set().union(*(r["ids"] for r in options)) == set(group)
        lead = min(
            options,
            key=lambda r: (
                len(r["ids"]),
                -r["gates"]["intermediate"]["value"],
                sorted(r["ids"]),
            ),
        )
        picked.append(tuple(sorted(lead["ids"])))
    return sorted(picked, key=lambda ids: (len(ids), ids))


def reconstruct():
    WORK.mkdir(exist_ok=True)
    write(WORK / "before.json", guard())
    public, _, _ = g.context("ID")
    wild = [
        p
        for state in ("MT", "ID", "WY")
        for p, _ in profiles.pad(state, "Designation", "Des_Tp='WA'", ["Des_Tp"])
    ]
    leads = set(representatives())
    for cell in cells():
        guard()
        key = g.key(cell)
        seen = set(g.read("shadow/" + key)["seen"])
        features = [
            f
            for f in g.shadow_features(cell)
            if str(f[2]["properties"].get(f[1].split(",")[0]) or "").strip() in seen
        ]
        lots, names, _ = g.inventory("ID", features, set(), set(), Counter())
        assert len(lots) == cell["stats"]["private"], (key, len(lots), cell["stats"])
        area = crop(list(lots.values()))
        roads = g.roads("ID", area)
        valid = []
        for ids in mt.assemblies(lots):
            if len(ids) > 3:
                continue
            p = sh.union_all([lots[k] for k in ids])
            if (
                p.geom_type == "Polygon"
                and p.is_valid
                and p.distance(roads.geometries[roads.nearest(p)])
                <= us.CFG["road_limit_m"]
            ):
                valid.append(p)
        box = crop(valid)
        print(key, box.bounds, flush=True)
        with g.terrain(box) as (ds, tiles):
            for row in cell["sites"]:
                if (
                    row["shadow_tier"] != "pass"
                    or tuple(sorted(row["ids"])) not in leads
                ):
                    continue
                ids = row["ids"]
                p = sh.union_all([lots[k] for k in ids])
                assert abs(p.area - row["m2"]) < 0.01
                nearby = [
                    public.geometries[i]
                    for i in public.query(p, predicate="dwithin", distance=10)
                ]
                geometries = {
                    str(f[2]["properties"].get(f[1].split(",")[0]) or "").strip(): f[2][
                        "geometry"
                    ]
                    for f in features
                }
                geometry = sh.geometry.mapping(transform(mt.inverse, p))
                neighbors = {
                    "type": "GeometryCollection",
                    "geometries": [
                        v
                        for k, v in geometries.items()
                        if k not in ids
                        and sh.geometry.shape(v).distance(sh.geometry.shape(geometry))
                        < 0.02
                    ],
                }
                parcels = [
                    {"id": k, "county": names[k], "acres": lots[k].area / us.ACRE}
                    for k in sorted(ids)
                ]
                info = terrain(ds, p, row)
                road_classes = profiles.roads(
                    {
                        "area": row["county"] + ", ID",
                        "geometry": geometry,
                        "road_m": row["gates"]["road"]["value"],
                    },
                    area,
                )
                write(
                    WORK / ("+".join(sorted(ids)) + ".json"),
                    {
                        "parcels": parcels,
                        "geometry": geometry,
                        "neighbors": neighbors,
                        "tiles": tiles,
                        "terrain": info,
                        "road_classes": road_classes,
                        "public_contact_m": public_contact(p, public, 10),
                        "inholding": profiles.shared(p, nearby) >= 0.75 * p.length,
                        "wilderness_m": min(p.distance(q) for q in wild),
                    },
                )
                print(ids, flush=True)


def winter_distance(geometry):
    _, bounds, _, _ = winter.frame({"area": "ID", "geometry": geometry})
    records = []
    for name in winter.STATE["ID"]:
        log, _ = winter.source(name, bounds)
        records.append(
            {
                "source": name,
                "status": log["status"],
                "hits": log["hits"],
                "role": log["role"],
            }
        )
    # ITD reporting is context only. No Idaho winter maintenance layer in #249.
    return {
        "search_radius_m": winter.RADIUS,
        "sources": records,
        "nearest_published_plowed_m": None,
        "winter_access": "unknown",
    }


def winter_data():
    winter.WORK = WORK / "service"
    winter.WORK.mkdir(exist_ok=True)
    for f in sorted(WORK / ("+".join(ids) + ".json") for ids in representatives()):
        guard()
        a = winter_distance(read(f)["geometry"])
        print(f.stem, a, flush=True)
        write(WORK / ("winter-" + f.name), a)


def flag_overlaps(rows):
    live = read(ROOT / "docs/snowrecon_us/panhandle/index.json")["rows"]
    for row in rows:
        row.pop("superseded_by_r0", None)
        for plot in live:
            if plot["tier"] == "pass" and set(row["parcels"]).intersection(
                p.strip() for p in plot["parcel"].split("+")
            ):
                row["superseded_by_r0"] = plot["snowrecon_id"]
                break


def publish():
    import snowrecon_r2_dossier as shared

    guard()

    groups = representatives()
    lookup = {
        tuple(sorted(r["ids"])): r
        for c in cells()
        for r in c["sites"]
        if r["shadow_tier"] == "pass"
    }

    snodas = [r for r in read(ROOT / "data/snowrecon_us_snodas_truth.json")["rows"]]
    rows = []
    for n, ids in enumerate(groups, 1):
        r = lookup[tuple(ids)]
        key = "+".join(ids)
        a = read(WORK / (key + ".json"))
        access = read(WORK / ("winter-" + key + ".json"))
        access.update(
            road_m=r["gates"]["road"]["value"], road_classes=a["road_classes"]
        )
        snow = shared.snow(r["lat"], r["lon"], "ID", r["crest"], r["evidence"])
        (truth,) = [s for s in snodas if s["id"] == key and s.get("kind") == "shadow"]
        assert truth["rungs"]["R2"]["floor_m"] == snow["fits"]["R2"]["floor_m"]
        h = truth["rungs"]["SNODAS"]["floor_m"]
        snow.update(
            snodas_floor_m=h,
            snodas_status="not_available" if h is None else "diagnostic",
            r0_vertical_m=truth["rungs"]["R0"]["vert_above_floor_m"],
            r0_margin_m=truth["rungs"]["R0"]["gates"]["floor"]["margin"],
            r0_comparison=truth["rungs"]["R0"]["shadow_tier"],
            r0_binding=truth["rungs"]["R0"]["binding_gate"],
        )
        days = r["gates"]["capacity"]["value"]
        assert (
            days
            == us.capacity(
                r["gates"]["floor"]["ski_ac"],
                r["vert_above_floor_m"],
                "private_tracked",
            )["days_without_refill"]
        )
        terrain = dict(
            a["terrain"],
            vertical_above_floor_m=r["vert_above_floor_m"],
            relief_m=r["drop"],
            ski_ac=r["gates"]["floor"]["ski_ac"],
            model="private_tracked",
            laps_per_day=us.CFG["laps"],
            days_without_refill=days,
            at_least_3_days=days >= 3,
            at_least_5_days=days >= 5,
        )
        sources = {
            "source": "docs/snowrecon_us/mtid-gaps/shadow.json",
            "source_sha256": us.file_digest(SOURCE),
            "parcels": "Idaho county #226 cached polygons. Projected area EPSG:32612 / 4046.8564224.",
            "snow": "snowrecon_us_gates.station_ladder, #235 leave_out and nearest R0 SNTL storm intervals from GHCN. COOP periods cover the selected complete seasons.",
            "snodas": "data/snowrecon_us_snodas_truth.json exact site comparison, including the R0 comparison and margin.",
            "land": "PAD-US 4.0 ID fee contact within 10 m. Inholding requires 75% exact shared boundary. Wilderness distance to MT, ID or WY designations.",
            "terrain": "USGS 3DEP 10 m replay of #226. Return is the whole parcel fall line. R2 floor applies to supported vertical and private_tracked capacity. Cat and tracked limits 25 and 15 degrees. Views use 16 rays at 1 km.",
            "tiles": a["tiles"],
            "access": "TIGER 2025 road distance. ITD reporting hits count records within the #249 search envelope and do not establish plowing.",
            "service_urls": [winter.LAYERS[k][0] for k in winter.STATE["ID"]],
        }
        assert all(gate["pass"] is True for gate in r["gates"].values())
        doc = shared.dossier(
            "ID",
            n,
            parcels=a["parcels"],
            snow=snow,
            terrain=terrain,
            access=access,
            land={k: a[k] for k in ("public_contact_m", "inholding", "wilderness_m")},
            sources=sources,
            verdict="yes",
            lat=r["lat"],
            lon=r["lon"],
        )
        path = f"data/snowrecon_us_r2_dossiers/ID-{n}.json"
        write(ROOT / path, doc)
        rows.append(
            {
                "shadow_only": True,
                "profile_data": doc,
                "snowrecon_id": "R2-ID-" + key.replace("+", "-"),
                "state": "ID",
                "area": r["county"] + ", ID",
                "parcels": ids,
                "lat": r["lat"],
                "lon": r["lon"],
                "m2": r["m2"],
                "geometry": a["geometry"],
                "neighbors": a["neighbors"],
                "floor_m": snow["fits"]["R2"]["floor_m"],
                "se_m": snow["fits"]["R2"]["se_m"],
                "r0_status": snow["r0_status"],
                "r0_comparison": snow["r0_comparison"],
                "snodas_floor_m": h,
                "vertical_m": r["vert_above_floor_m"],
                "return_m": terrain["return_line"]["vertical_m"],
                "days_without_refill": days,
                "road_m": access["road_m"],
                "would_pass_if_R2": doc["would_pass_if_R2"],
                "dossier": path,
            }
        )
    from snowrecon_inputs import stamped

    path = "docs/snowrecon_us/r2-shadow/id.json"
    flag_overlaps(rows)
    write(ROOT / path, stamped(path, {"shadow_only": True, "rows": rows}))
    write(
        OUT / "id-summary.json",
        shared.shadow_numbers(
            {
                "diagnostic": True,
                "decision_table": "https://github.com/Horizon88/land-app/blob/cfd0ee453390278a5ef958d6839b2661ab844f3d/data/snowrecon_us_r2_decision_table.md",
                "states": {
                    "ID": {
                        k: sum(r["would_pass_if_R2"] == k for r in rows if not r.get("superseded_by_r0"))
                        for k in ("yes", "discretion", "no")
                    }
                },
                "disk_bytes": {
                    "before": read(WORK / "before.json"),
                    "after": guard(),
                    "scratch": sum(
                        p.stat().st_size for p in WORK.rglob("*") if p.is_file()
                    ),
                },
            }
        ),
    )


if __name__ == "__main__":
    import sys

    for step in sys.argv[1:] or ["reconstruct", "winter", "publish"]:
        {"reconstruct": reconstruct, "winter": winter_data, "publish": publish}[step]()
