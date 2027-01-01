"""Distance witnesses only. Inventory and maintenance cannot grant passage."""

from snowrecon_report110 import (
    D,
    US,
    prior,
    stage,
    read,
    save,
    c,
    sh,
    transform,
    r,
    base,
    f,
    ids,
)
from snowrecon_county_roads import EXTRA
from snowrecon_access_rights import MAPS
from concurrent.futures import ThreadPoolExecutor
import sys, json

xy = f.n.w.projector(-111)[0]
p = read(prior / "short.json")["cat"]["polyline"][0]
q = read(prior / "south.json")["segments"][0]["line"][0]
line = transform(xy, sh.LineString([p, q]))
bounds = sh.LineString([p, q]).envelope.buffer(0.00025).bounds


def chain():
    stage("crossing")
    hits = r.spatial(
        "DNRC crossing", c.url.removesuffix("/query"), "PARCELID,PropType", bounds
    )
    rows = []
    for g, attr in hits:
        shape = transform(xy, g)
        for v in sh.get_parts(shape.intersection(line)):
            if v.length <= 0:
                continue
            a, b = sorted(
                line.project(sh.Point(pt)) for pt in (v.coords[0], v.coords[-1])
            )
            rows.append(
                dict(
                    start_m=a,
                    end_m=b,
                    length_m=b - a,
                    kind=attr["PropType"],
                    site=attr["PARCELID"] in ids,
                    parcel=attr["PARCELID"],
                    source="MT DNRC",
                )
            )
    rows.sort(key=lambda x: x["start_m"])
    print(rows)
    save(D / "crossings.json", rows)


def rights():
    stage("rights")
    url = "https://gis.mtmdt.us/server/rest/services/MDTGIS/Routes/MapServer/"
    layers = {
        "MDT on": (url + "0", "OBJECTID"),
        "MDT off": (url + "1", "OBJECTID"),
        "Gallatin": (
            EXTRA["gallatin"][0],
            "ROADTYPE,MAINTENANCE,OWNERSHIP,CLASSIFICATION",
        ),
        "BLM MLRS": (MAPS["row"][0], "CSE_DISP"),
        "USFS": MAPS["usfs"],
        "MVUM": MAPS["mvum"],
        "BLM public": MAPS["gtlf"],
        "BLM limited": MAPS["limited"],
    }

    def check(item):
        k, (url, cols) = item
        hits = r.spatial(k, url, cols, bounds)
        return k, dict(
            url=url,
            count=len(hits) if hits is not None else None,
            features=[
                dict(
                    gap_m=line.distance(transform(xy, g)),
                    overlap_m=line.intersection(transform(xy, g)).length,
                    inventory={
                        i: z for i, z in v.items() if i not in ("OBJECTID", "ID")
                    },
                )
                for g, v in hits or []
            ],
        )

    with ThreadPoolExecutor(4) as pool:
        result = {}
        for k, v in pool.map(check, layers.items()):
            print(k, v, flush=True)
            result[k] = v
            save(D / "rights.json", result)


def grants():
    stage("grants")
    layers = {
        "MLRS grant": (MAPS["row"][0], "BLM_PROD,CSE_DISP"),
        "PAD-US fee": MAPS["fee"],
        "USFS polygons": (
            "https://services.arcgis.com/ZzrwjTRez6FJiOq4/arcgis/rest/services/Easement_Polygons_USFS/FeatureServer/0",
            "OBJECTID",
        ),
    }
    report = {}
    for name, (url, fields) in layers.items():
        rows = r.spatial(
            name,
            url,
            fields,
            bounds,
            "Category='Fee'" if name == "PAD-US fee" else "1=1",
        )
        records = []
        for g, v in rows or []:
            for s in sh.get_parts(line.intersection(transform(xy, g))):
                if not s.length:
                    continue
                a, b = sorted([line.project(sh.Point(s.coords[i])) for i in (0, -1)])
                records.append(
                    dict(
                        start_m=a,
                        end_m=b,
                        length_m=b - a,
                        attributes={k: z for k, z in v.items() if k != "OBJECTID"},
                    )
                )
        report[name] = dict(
            url=url, count=len(rows) if rows is not None else None, crossings=records
        )
        print(name, report[name], flush=True)
        save(D / "grants.json", report)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
