"""Pinned whole-lot evidence for the continuous-return comparison."""

import json
from unittest.mock import patch
import snowrecon_return_definition as r
from snowrecon_return_definition import T, sh, core, shape, mapping, v, p

CODES = {
    "SR-OSA-B01": "01425",
    "MP-08": "01575",
    "MP-14": "01228",
    "RN-01": "01395",
    "RN-01b": "01571",
}


def archives():
    with patch.object(r, "TOP", CODES), patch.object(
        r, "plots", return_value={**r.plots(), "RN-01b": r.plots()["RN-01"]}
    ):
        r.archives()


def width_check(g, tree):
    import numpy as np

    clip = sh.union_all(
        [
            g.intersection(tree.geometries[j])
            for j in tree.query(g, predicate="intersects")
        ]
    )
    if not clip.area:
        return None
    m = core.to_metres(clip, core.local_crs(g))
    results = []
    for part in sh.get_parts(m):
        if not part.area:
            continue
        a, b, c, d = part.bounds
        mask = r.rasterize(
            [part],
            out_shape=(int((d - b) * 2) + 4, int((c - a) * 2) + 4),
            transform=r.from_origin(a - 0.5, d + 0.5, 0.5, 0.5),
        )
        width = float(r.ndimage.distance_transform_edt(mask).max())
        diameter = v.width(part)
        results.append(
            dict(
                m2=part.area,
                raster_m=width,
                width_m=diameter,
                buffer_at_half=not part.buffer(-width / 2).is_empty,
                over_5=not part.buffer(-2.5).is_empty,
            )
        )
    return results


def land():
    if (T / "land").exists():
        return
    gs = r.plots()
    pieces = {}
    groups = {}
    for i in CODES:
        archive = r.cache(i + ".json")
        key = i.rstrip("b")
        groups.setdefault(key, [])
        for lot in archive["lots"]:
            h = lot["hash"]
            pieces[h] = (shape(lot["geometry"]), lot["ref"], archive["pin"])
            groups[key].append(lot)
        pieces[key] = (gs[key], {}, None)
    osm, _ = p.osm()
    with patch.object(
        v.ring, "boundaries", lambda: {i: gs[i].envelope for i in groups}
    ):
        env = v.layers()
        stats = p.describe(pieces, osm, env)
        for k, x in stats.items():
            x.pop("geometry")
            if k == "SR-OSA-B01" or any(k == l["hash"] for l in groups["SR-OSA-B01"]):
                x["hoan_check"] = width_check(pieces[k][0], env[2]["hoan"])
        for group in groups.values():
            for l in group:
                l["screen"] = stats[l["hash"]]
        r.save(
            T / "land", {k: dict(screen=stats[k], lots=ls) for k, ls in groups.items()}
        )


def inventory():
    out = {}
    for i in CODES:
        key = i.rstrip("b")
        out.setdefault(key, []).extend(r.cache(i + ".json")["lots"])
    return out


def footprint(ls):
    return sh.union_all(
        [shape(l["geometry"]) for l in ls if l["overlap"] >= 0.95 * l["area"]]
    )


def bounded(g, src):
    """Run 94 known-cell patch bound. This cannot decide CR-B."""
    import numpy as np

    samples = []
    for step in (2, 3, 4, 5):
        for off in r.lidar.OFFSETS:
            z, _, inside = r.lidar.resample(g, *src[:2], step, off)
            miss = r.lidar.resample(
                g, (~np.isfinite(src[0])).astype(float), src[1], step, off
            )[0]
            known = ~r.ndimage.maximum_filter((miss != 0) | ~np.isfinite(z), size=3)
            pitch = np.degrees(np.arctan(np.hypot(*np.gradient(z, step))))
            labels, n = r.ndimage.label(inside & known & (pitch >= 15) & (pitch < 25))
            ix = np.arange(1, n + 1)
            samples.append(
                float(
                    (
                        r.ndimage.maximum(z, labels, ix)
                        - r.ndimage.minimum(z, labels, ix)
                    ).max()
                )
                if n
                else 0.0
            )
    return r.lidar.summary(samples)


def detail(g, m):
    import numpy as np

    crs = core.local_crs(g)
    src = r.lidar.surface(g)
    z, tf, inside = r.lidar.resample(g, *src[:2], 3)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
    steep = (slope > 35) & inside
    run, sustained = r.lidar.terrain.steep_runs(z, steep, 3)
    result = dict(
        steep=r.polygons(steep, tf, crs),
        steep_pct=100 * float(steep.sum()) / inside.sum(),
        longest_m=run,
        above_m2=None,
    )
    line = m.get("reference", {})
    if line.get("path"):
        pts = line["path"] + line["runout"][1:]
        route = core.to_metres(sh.LineString(np.array(pts)[:, :2]), crs)
        pixels = r.rasterize(
            [route], out_shape=z.shape, transform=tf, all_touched=True
        ).astype(bool)
        dist, nearest = r.ndimage.distance_transform_edt(~pixels, return_indices=True)
        above = steep & (dist * 3 <= 100) & (z > z[tuple(nearest)])
        result.update(
            above_m2=int(above.sum()) * 9,
            above=r.polygons(above, tf, crs),
            touches_steep=bool((pixels & steep).any()),
            touches_sustained=bool((pixels & sustained).any()),
        )
    if src[2] < 1:
        result["known_patch_bound"] = bounded(g, src)
    return result


def exact():
    from snowrecon_continuous_return import terrain

    fs = r.plots()
    old = r.read("return_definition")["cards"]
    for i, ls in inventory().items():
        if i == "SR-OSA-B01":
            continue
        g = footprint(ls)
        base = r.read("terrain")[i]["base_pt"]
        row = terrain(g, base)
        row.update(detail(g, row))
        row["legacy_iou"] = g.intersection(fs[i]).area / g.union(fs[i]).area
        r.save(T / ("exact-" + i), row)
        print(i, row["legacy_iou"], row.get("reason"), row.get("median"), flush=True)
    for i, g in [
        (r.AKA, r.assembly(r.aka()[0])),
        ("MP-01", fs["MP-01"]),
        ("HB-035", next(g for _, i, _, g in r.catalog() if i == "HB-035")),
    ]:
        r.reserve(r.keys(g, 17))
        row = r.cache("crb-" + i)
        if i == r.AKA and not row["reference"]["path"]:
            # Show the strongest connected phase when the 3 m reference has zero credit.
            j = row["estimates"].index(row["max"])
            step, off = 2 + j // 4, r.lidar.OFFSETS[j % 4]
            from snowrecon_continuous_return import prepare, search

            crs = core.local_crs(g)
            base = core.transformer(4326, crs)(*row["base"])
            grid, tf, _ = r.lidar.resample(g, *r.lidar.surface(g)[:2], step, off)
            line = search(prepare(core.to_metres(g, crs), base), base, grid, tf)
            for k in ("path", "runout"):
                line[k] = [
                    [*core.transformer(crs, 4326)(x, y), h] for x, y, h in line[k]
                ]
            row.update(reference=line, phase=[step, off])
        row.update(geometry=mapping(g), **detail(g, row))
        r.save(T / ("detail-" + i), row)


def ski_tags():
    import osmium

    f = r.b.routes.CACHE / "osm/hokkaido.osm.pbf"
    assert (
        r.view.digest(f)
        == r.b.read(r.inputs.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"]
    )
    g = r.plots()["SR-OSA-B01"]
    types = [
        "aerialway",
        "landuse",
        "abandoned",
        "disused",
        "abandoned:aerialway",
        "disused:aerialway",
        "abandoned:landuse",
        "piste:type",
        "abandoned:piste:type",
        "sport",
        "leisure",
    ]
    rows = []
    for w in (
        osmium.FileProcessor(f)
        .with_locations()
        .with_filter(osmium.filter.KeyFilter(*types))
    ):
        if not w.is_way() or len(w.nodes) < 2:
            continue
        tags = {k: w.tags[k] for k in types if k in w.tags}
        if not (
            "winter_sports" in tags.values()
            or any("aerialway" in k or "piste:" in k for k in tags)
            or tags.get("sport") == "skiing"
        ):
            continue
        if not all(n.location.valid() for n in w.nodes):
            continue
        line = sh.LineString([(n.lon, n.lat) for n in w.nodes])
        if g.intersects(line) or (line.is_ring and sh.Polygon(line).intersects(g)):
            rows.append(dict(way=w.id, tags=tags))
    r.save(T / "ski", rows)


def subsets(lots, x):
    """Enumerate connected station-containing blocks, retaining every other lot in the ring ledger."""
    import itertools

    gs = [shape(l["geometry"]) for l in lots]
    crs = core.local_crs(gs[0])
    local = [core.to_metres(g, crs) for g in gs]
    station = sh.Point(x["base"])
    inside = set(j for j, g in enumerate(gs) if g.covers(station))
    core_ids = {j for j, l in enumerate(lots) if l["overlap"] >= 0.95 * l["area"]}
    options = []
    seen = set()
    for j in sorted(inside):
        frontier = [(j,)]
        while frontier:
            group = frontier.pop()
            if group in seen:
                continue
            seen.add(group)
            held = [
                a
                for a in group
                if lots[a]["screen"]["kind"]
                not in ("clearable", "ski-through only", "sliver_review")
            ]
            if held or lots[j]["screen"]["kind"] == "ski-through only":
                reason = "land hold • see parcel measurements"
            elif core_ids.issuperset(group) and x.get("median", 150) < 145:
                reason = "fixed-base return bounded by full layout"
            else:
                reason = "untested • separate terrain search needed"
            options.append(dict(indices=group, reason=reason))
            if len(group) < 3:
                for a, g in enumerate(local):
                    if a not in group and any(
                        g.distance(local[b]) <= 30 for b in group
                    ):
                        frontier.append(tuple(sorted((*group, a))))
    return sorted(options, key=lambda o: (len(o["indices"]), o["indices"]))


def cards():
    survey = r.read("return_definition")["cards"]
    stats = r.cache("land")
    access = r.read("access")["plots"]
    roads = r.read("routes")
    story = r.read("story")
    out = {}
    for i in [
        r.AKA,
        "HB-035",
        "MP-01",
        "MP-08",
        "MP-14",
        "RN-01",
        "SR-OSA-B01",
        *filter(lambda i: survey[i].get("cadastral_index") is not None, survey),
    ]:
        if i in stats:
            x = stats[i]
            for l in x["lots"]:
                l["audit"] = "archive hash verified"
                l["share_pct"] = 100 * l["overlap"] / l["area"]
                l["core"] = l["share_pct"] >= 95
            x["geometry"] = mapping(footprint(x["lots"]))
            x["core_count"] = sum(l["core"] for l in x["lots"])
            if i == "SR-OSA-B01":
                src = story["plots"][i]
                x.update(
                    geometry=survey[i]["geometry"],
                    reason="no DEM1A • protected forest",
                    register="Sorachi • no matching cached 2014 zone • registry review pending",
                    osm=r.cache("ski"),
                    former=story["areas"][src["former"]["id"]],
                    lifts=src["lifts"],
                    scope="survey outline and intersecting parcels",
                )
            else:
                x.update(r.cache("exact-" + i))
                x["options"] = subsets(x["lots"], x)
                x["scope"] = (
                    "Archive union • "
                    + str(x["core_count"])
                    + " lots • survey only, over five lots"
                )
        elif i in survey and survey[i].get("scope"):
            row = survey[i]
            lot = row["ring"][row["cadastral_index"]]
            x = dict(
                geometry=lot["geometry"],
                lots=row["ring"],
                screen=lot["screen"],
                scope=lot["ref"]["所在"] + " " + lot["ref"]["地番"],
                reason="whole-lot return unmeasured",
            )
        else:
            x = r.cache("detail-" + i)
            x.update(scope="Recorded layout", lots=survey.get(i, {}).get("ring", []))
        x["travel"] = {
            k: access[i][2 * j + 1] / 10
            for k, j in zip(
                (
                    "Airstrip",
                    "Public airport",
                    "Airline airport",
                    "Major airport",
                    "Town",
                    "50k population",
                    "100k population",
                ),
                (0, 1, 3, 5, 6, 9, 10),
            )
        }
        if i in survey:
            x.update(road=survey[i]["road"], cat=survey[i].get("cat"))
        elif i == "HB-035":
            h = r.read("hb035_tomamu")["blocks"][0]
            x.update(
                road=dict(m=h["road_m"], geometry=mapping(sh.Point(h["road"]))),
                cat=h["paths"]["cat"],
            )
        else:
            road = roads[i]["road"]
            x.update(
                road=dict(
                    m=road["distance_m"], geometry=mapping(sh.Point(road["point"]))
                ),
                cat=mapping(sh.LineString(r.read("routes/" + i)["cat"])),
            )
        x["use"] = (
            "Abandoned per OSM, operating status unverified"
            if x.get("former")
            else "Operating status unverified"
        ) + " • club ties, buildings, assessment, winter rights and sale unknown"
        out[i] = x
    return out


def trials():
    """For each size check the largest connected option retaining a legal station."""
    from snowrecon_continuous_return import terrain

    for i, x in cards().items():
        if not x.get("options"):
            continue
        for n in (1, 2, 3):
            trials = [
                o["indices"]
                for o in x["options"]
                if len(o["indices"]) == n and not o["reason"].startswith("land hold")
            ]
            if not trials:
                continue
            group = max(trials, key=lambda js: sum(x["lots"][j]["area"] for j in js))
            dest = T / ("subset-" + i + str(n))
            if dest.exists():
                continue
            g = sh.union_all([shape(x["lots"][j]["geometry"]) for j in group])
            result = terrain(g, x["base"], False)
            if result.get("coverage") == 1:
                result.update(detail(g, result))
                result.pop("steep", None)
                result.pop("above", None)
            result.update(
                indices=group,
                road_contact=any(x["lots"][j]["screen"]["road"] for j in group),
            )
            r.save(dest, result)
            print(i, group, result.get("median"), result.get("reason"), flush=True)
