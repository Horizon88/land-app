"""Whole-parcel operating evidence first. Never serialize identity fields."""

import json
import re

import pyogrio
from pyproj import Transformer

from .ends import D, W, m, query, read, save, scan, se, sh, transform

key = "Bear Lake-5702"
xy = Transformer.from_crs(4326, 32612, always_xy=True).transform
lot = sh.from_wkb(read(W / "lots")[key]["shape"])
geo = transform(scan.edge.ll, lot)
site = transform(xy, geo)


def operating():
    root = scan.edge.mt.CACHE.parent
    out = {}
    for kind, path in [
        ("areas", next((root / "openskimap").glob("78b31b*.geojson"))),
        ("runs", root / "honshu-retry/runs.geojson"),
        ("lifts", root / "honshu-retry/lifts.geojson"),
    ]:
        gaps = []
        beaver = []
        for line in path.open("rb"):
            if not line.startswith(b'{"geometry"') or not any(
                x in line for x in (b"[-111.", b"[-112.", b"[-110.")
            ):
                continue
            a = json.loads(line.rstrip(b",\r\n"))
            if a["properties"].get("status") != "operating" or not a["geometry"]:
                continue
            p = sh.geometry.shape(a["geometry"])
            if not p.intersects(geo.buffer(1).envelope):
                continue
            d = site.distance(transform(xy, sh.force_2d(sh.make_valid(p))))
            gaps.append(d)
            if "Beaver Mountain" in str(a["properties"].get("name")):
                beaver.append(d)
        out[kind] = {
            "nearest_m": min(gaps, default=None),
            "beaver_m": min(beaver, default=None),
            "within25km": sum(x <= 25000 for x in gaps),
        }
    return out


def check():
    url = read(m.D / "sources.json")["counties"]["Bear Lake"]["url"]
    data = query(
        "reference",
        url,
        objectIds="5702,2142",
        outFields="*",
        returnGeometry="false",
        f="json",
    )
    print([x["name"] for x in data["fields"]])
    t = {
        x["attributes"]["OBJECTID"]: se.clean_token(x["attributes"]["Owner"])
        for x in data["features"]
    }
    tok = t[5702]
    assert tok and tok == t[2142]
    words = [
        "SKI",
        "RESORT",
        "CLUB",
        "BEAVER MOUNTAIN",
        "DEVELOPMENT",
        "BEAR LAKE",
        "MOUNTAIN REALTY",
    ]
    refs = query(
        "operating comparison",
        url,
        where=" OR ".join("UPPER(Owner) LIKE '%" + w + "%'" for w in words),
        outFields="Owner",
        returnGeometry="false",
        f="json",
    )
    d = {
        "record_class": m.g.classify(tok),
        "operating_match": tok in m.g.operating(),
        "county_reference_count": len(refs["features"]),
        "county_keyword_match": any(
            tok == se.clean_token(x["attributes"]["Owner"]) for x in refs["features"]
        ),
        "keyword": bool(re.search("SKI|RESORT|CLUB|DEVELOP|BEAVER MOUNTAIN", tok)),
    }
    save(D / "review.json", d)
    d["osm"] = operating()
    save(D / "review.json", d)


def overlays():
    from data.snowrecon_us_baker125 import build as old

    d = read(D / "review.json")
    url = old.load("overlay")[old.first]["permits"]["url"]
    a = query(
        "permit sample", url, outSR=4326, outFields="OBJECTID", where="1=1", f="geojson"
    )
    d["permit_m"] = sorted(
        site.distance(transform(xy, sh.make_valid(sh.geometry.shape(x["geometry"]))))
        for x in a["features"]
    )
    save(D / "review.json", d)


def ease():
    d = read(D / "review.json")
    path = f"/vsizip/{scan.edge.mt.CACHE}/payette/PADUS4_0_State_ID_GDB.zip/PADUS4_0_StateID.gdb"
    meta, _, data, _ = pyogrio.raw.read(
        path, layer="PADUS4_0Easement_State_ID", columns=[]
    )
    project = Transformer.from_crs(meta["crs"], 32612, always_xy=True).transform
    a = [transform(project, sh.make_valid(sh.from_wkb(w))) for w in data if w]
    d["PADUS4_easement_m2"] = site.intersection(
        sh.union_all([p for p in a if p.intersects(site)])
    ).area
    save(D / "review.json", d)


if __name__ == "__main__":
    check()
    ease()
    overlays()


def coverage():
    from .ends import rank

    previous = read(D / "excluded.json")
    prior = read(m.D.parent / "idwa110/stops.json")
    ids = sorted({i for k, v in previous.items() if k != "A021-202" for i in v})
    url = read(m.D / "sources.json")["counties"]["Bear Lake"]["url"]
    data = query(
        "prior outlines",
        url,
        where="Parcel_ID IN ('" + "','".join(ids) + "')",
        outFields="Parcel_ID",
        outSR=5070,
        f="geojson",
    )
    shapes = {
        a["properties"]["Parcel_ID"]: sh.make_valid(sh.geometry.shape(a["geometry"]))
        for a in data["features"]
    }
    assert set(ids) == set(shapes)
    result = {}
    for k, ids in previous.items():
        if k == "A021-202":
            continue
        g = sh.union_all([shapes[i] for i in ids])
        result[k] = {
            "replay": 691 if k in prior else 700 if not k.startswith("651/") else 651,
            "bottom_ranks": [
                v["rank"] for v in rank() if g.covers(sh.Point(v["bottom"]))
            ],
        }
    save(D / "covered.json", result)


def summit():
    import csv
    import io
    import zipfile

    import numpy as np
    from affine import Affine
    from pyproj import Geod
    from rasterio.features import geometry_mask

    z = np.load(W / (key + ".npy"))
    a = read(D / "native.json")[key]
    t = Affine(*a["grid"]["transform"])
    g = transform(
        Transformer.from_crs(4326, 26912, always_xy=True).transform,
        sh.from_wkb(read(W / "shapes")[key]),
    )
    y, x = np.unravel_index(
        np.nanargmax(np.where(geometry_mask([g], z.shape, t, invert=True), z, np.nan)),
        z.shape,
    )
    assert float(z[y, x]) == a["max_m"]
    origin = Transformer.from_crs(26912, 4326, always_xy=True).transform(
        *(t * (x + 0.5, y + 0.5))
    )
    src = zipfile.ZipFile(W / "gnis")
    geod = Geod(ellps="WGS84")
    near = []
    for r in csv.DictReader(
        io.TextIOWrapper(src.open("Text/DomesticNames_ID.txt"), "utf-8-sig"),
        delimiter="|",
    ):
        if r["feature_class"] != "Summit" or not r["prim_long_dec"]:
            continue
        point = float(r["prim_long_dec"]), float(r["prim_lat_dec"])
        az, _, d = geod.inv(*origin, *point)
        if d < 15000:
            near.append(
                {
                    "name": r["feature_name"],
                    "gnis": r["feature_id"],
                    "lonlat": point,
                    "distance_m": d,
                    "bearing": az % 360,
                }
            )
    save(
        D / "prepared_peaks.json",
        {
            key: {
                "native_high": origin,
                "elevation_m": a["max_m"],
                "GNIS_ID": sorted(near, key=lambda x: x["distance_m"]),
                "association": "unknown",
                "photo": "unknown",
                "registry": False,
            }
        },
    )


def validate_records():
    """Cross-check every numeric group and placeholder on the touched lots."""
    lots = read(W / "lots")
    seen = read(D / "neighbors.json")
    touched = set(seen) | {x["id"] for rows in seen.values() for x in rows}
    report = {}
    for county in sorted({k.split("-")[0] for k in touched}):
        keys = sorted(k for k in touched if k.startswith(county + "-"))
        url = read(m.D / "sources.json")["counties"][county]["url"]
        result = query(
            "validate " + county,
            url,
            objectIds=",".join(k.split("-")[1] for k in keys),
            outFields="OBJECTID,Owner",
            returnGeometry="false",
            f="json",
        )
        raw = {
            county + "-" + str(i["attributes"]["OBJECTID"]): se.clean_token(
                i["attributes"]["Owner"]
            )
            for i in result["features"]
        }
        assert set(raw) == set(keys)
        grouped = [k for k in keys if lots[k]["block"]]
        assert all(raw[k] for k in grouped)
        assert all(
            (raw[k] == raw[j]) == (lots[k]["block"] == lots[j]["block"])
            for k in grouped
            for j in grouped
        )
        report[county] = {"checked": len(keys), "groupable": len(grouped)}
    save(D / "verification.json", report)
