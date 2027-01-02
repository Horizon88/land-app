"""Aggregate operating triggers across retained US layouts."""

import json
import re
from pathlib import Path

from snowrecon_cells120 import plots, project, sh, shape, transform
from snowrecon_sources120 import W, save


def ski():
    result = {}
    for i, g in plots().items():
        if i not in [9, 41, 42]:
            continue
        epsg = 32611 if i == 42 else 32612
        fn = project(4326, epsg)
        p = transform(fn, g)
        result[i] = (
            p,
            fn,
            transform(project(epsg, 4326), p.buffer(25100)).envelope,
            {},
        )
    cache = Path.home() / ".cache/snowrecon"
    for kind, path in [
        ("areas", next((cache / "openskimap").glob("78b31b*geojson"))),
        ("runs", cache / "honshu-retry/runs.geojson"),
        ("lifts", cache / "honshu-retry/lifts.geojson"),
    ]:
        with path.open("rb") as f:
            for line in f:
                if not line.startswith(b'{"geometry"') or not re.search(
                    rb"\[-11[0167]\.", line
                ):
                    continue
                v = json.loads(line.rstrip(b",\r\n"))
                if v["properties"].get("status") != "operating":
                    continue
                a = sh.force_2d(shape(v["geometry"]))
                if kind == "areas" and not a.area:
                    continue
                for p, fn, bbox, r in result.values():
                    if not bbox.intersects(a):
                        continue
                    dist = p.distance(transform(fn, sh.make_valid(a)))
                    if dist <= 25000:
                        r.setdefault(kind, []).append(dist)
    save(
        W / "triggers",
        {
            i: {k: sorted(r.get(k, [])) for k in ["areas", "runs", "lifts"]}
            for i, (_, _, _, r) in result.items()
        },
    )


def summary():
    from snowrecon_sources120 import read

    triggers = read(W / "triggers")
    surveys = {}
    for i, g in plots().items():
        if i not in [9, 41, 42]:
            continue
        fn = project(4326, 32611 if i == 42 else 32612)
        p = transform(fn, g)
        signals = triggers[str(i)]
        distance = {}
        for path in sorted(W.glob("boundary-*")):
            distance[path.name] = min(
                p.distance(transform(fn, sh.make_valid(shape(x)))) for x in read(path)
            )
        surveys[str(i)] = {
            "outcome": "not a lead: resort or club land" if i == 41 else "unresolved",
            "operating_25km": {
                key: {"count": len(a), "nearest_m": min(a) if a else None}
                for key, a in signals.items()
            },
            "permit_samples_m": distance,
        }
    surveys["9"].update(
        irs_exact_checks=read(W / "comparison"),
        cadastral=read(W / "plats"),
        irs_mt_rows=read(W / "irs")[0],
        irs_ski_tokens=read(W / "irs")[1],
        control="unresolved. No direct subdivision or club term on the three parcels. IRS categories do not establish parent control.",
    )
    surveys["42"].update(
        control="unresolved. County planning and GIS indexes reached. No established operating boundary or indirect control. SOS landing page alone cannot establish authorization for a business lookup."
    )
    return surveys


def oregon():
    import snowrecon_warners96 as o
    from snowrecon_sources120 import get, history, read

    layouts = list(read("data/snowrecon_us_warners96/layouts.json").values())[10:22]
    ids = {x: o.feature(x)["lot"] for v in layouts for x in v["members"]}
    url = o.a.urls["41027"] + "/query"
    b = get(
        "hood-river",
        url,
        {
            "where": "MAPTAXLOT IN ("
            + ",".join(repr(k) for k in sorted(set(ids.values())))
            + ")",
            "outFields": "MAPTAXLOT",
            "outSR": 4326,
            "f": "geojson",
        },
    )
    features = json.loads(b)["features"]
    geoms = {
        v["properties"]["MAPTAXLOT"].strip(): shape(v["geometry"]) for v in features
    }
    for k, lot in ids.items():
        if lot in geoms:
            continue
        b = get(
            "offset-" + k,
            url,
            {
                "where": "1=1",
                "orderByFields": "OBJECTID",
                "resultOffset": int(k[6:]),
                "resultRecordCount": 1,
                "outFields": "MAPTAXLOT",
                "outSR": 4326,
                "f": "geojson",
            },
        )
        v = json.loads(b)["features"][0]
        assert v["properties"]["MAPTAXLOT"].strip() == lot
        geoms[lot] = shape(v["geometry"])
    out = []
    for i, v in enumerate(layouts, 11):
        bbox = (
            sh.union_all([geoms[ids[k]] for k in v["members"]])
            .envelope.buffer(0.0001)
            .bounds
        )
        b = get(
            "tnm-" + str(i),
            "https://tnmaccess.nationalmap.gov/api/v1/products",
            {
                "bbox": ",".join(map(str, bbox)),
                "datasets": "Digital Elevation Model (DEM) 1 meter",
                "max": 100,
            },
        )
        known = {t["url"] for t in v["usgs"]["tiles"]}
        urls = {t["downloadURL"] for t in json.loads(b)["items"]} if b else None
        out.append(
            {
                "rank": i,
                "bbox": bbox,
                "http": history()[-1]["code"],
                "prior_missing": v["usgs"]["missing"],
                "required": v["usgs"]["required"],
                "status": "pending lidar",
                "catalog": "unknown"
                if urls is None
                else "unchanged"
                if urls == known
                else "changed",
                "new": sorted(urls - known) if urls else [],
            }
        )
        save(W / "oregon", out)
