"""Offline Plot Swipe access table. See docs/snowrecon_access.md for inputs."""

import csv
import hashlib
import io
import json
import subprocess
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
from urllib.request import urlopen

import fiona
import numpy as np
import shapely as sh
from pyproj import Geod
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs"
GEOD = Geod(ellps="WGS84")
HUBS = {
    "NRT",
    "NGO",
    "KIX",
    "ITM",
    "HND",
    "CTS",
    "WKJ",
    "KUH",
    "HKD",
    "SDJ",
    "KIJ",
    "HIJ",
    "TAK",
    "MYJ",
    "KCZ",
    "FUK",
    "KKJ",
    "NGS",
    "KMJ",
    "OIT",
    "KMI",
    "KOJ",
    "OKA",
    "AKJ",
    "OBO",
    "AXT",
    "GAJ",
    "UBJ",
}
# Northern public civil, joint-use and locally managed airports outside the 28 hubs.
LOCAL = {
    "RJCM",
    "RJCN",
    "RJCO",
    "RJEB",
    "RJEO",
    "RJER",
    "RJSA",
    "RJSD",
    "RJSF",
    "RJSI",
    "RJSM",
    "RJSR",
    "RJSY",
    "RJAH",
    "RJAF",
    "RJNW",
    "RJNT",
    "RJNK",
    "RJFS",
    "RJTO",
    "RJAN",
    "RJAZ",
    "RJTQ",
    "RJTH",
}


def distance(a, b):
    return GEOD.inv(*a, *b)[2] / 1000


def origin(g):
    p = sh.geometry.shape(g)
    if not p.is_valid:
        p = sh.make_valid(p)
    if p.geom_type == "GeometryCollection":
        p = sh.union_all(sh.get_parts(p))
    if not p.area:
        raise ValueError("Missing polygon area")
    return p.centroid.coords[0]


def centers(rows):
    base = {}
    for f in (
        ROOT / "data/snowrecon_outlines.geojson",
        DOC / "snowrecon_plots.geojson",
    ):
        base.update(
            {
                x["properties"]["id"]: x["geometry"]
                for x in json.loads(f.read_bytes())["features"]
            }
        )
    by_id = defaultdict(dict)
    for tab, deck in rows:
        for pid, lat, lon, g in deck:
            if not pid:
                raise ValueError("Missing plot ID in " + tab)
            if tab == "bitterroot":
                g = json.loads((DOC / "bitterroot" / (pid + ".json")).read_bytes())[
                    "plot"
                ]
            g = g or base.get(pid)
            if not g and pid != "RB-001":
                raise ValueError("Missing footprint " + pid)
            xy = origin(g) if g else (lon, lat)
            by_id[pid][tab] = tuple(round(v, 7) for v in xy)
    return by_id


def workbook(path):
    import openpyxl

    with path.open("rb") as f:
        yield from openpyxl.load_workbook(
            f, read_only=True, data_only=True
        ).active.values


def towns(d):
    with zipfile.ZipFile(d / "gaz.zip") as z:
        lines = z.read(z.namelist()[0]).decode("latin1").splitlines()
        gaz = {
            r["GEOID"]: r
            for r in csv.DictReader([s.strip() for s in lines], delimiter="|")
        }
    with (d / "us.csv").open(encoding="latin1") as f:
        for r in csv.DictReader(f):
            if r["SUMLEV"] != "162":
                continue
            k = r["STATE"] + r["PLACE"]
            if k not in gaz:
                continue
            a = gaz[k]
            pop = int(r["POPESTIMATE2025"])
            if pop > 0:
                yield (
                    "US",
                    (float(a["INTPTLONG"]), float(a["INTPTLAT"])),
                    [r["NAME"] + ", " + a["USPS"], pop, 2025, k],
                )
    census = {
        r[5]: (r[6].split("_", 1)[1].strip(), r[7])
        for r in workbook(d / "tab")
        if r[0] in ("1", "2", "3")
    }
    for f in sorted(d.glob("P34-??.zip")):
        with fiona.open("zip://" + str(f.resolve()), encoding="cp932") as ds:
            for r in ds:
                if r.properties["P34_002"] != "1":
                    continue
                code = r.properties["P34_001"]
                code = {"04423": "04216", "40305": "40231"}.get(code, code)
                if code in census:
                    name, pop = census.pop(code)
                    if pop == "-":
                        continue
                    yield (
                        "JP",
                        tuple(r.geometry.coordinates[:2]),
                        [name, int(pop), 2020, code],
                    )
    if set(census) != {"13100"}:
        raise ValueError(("missing municipalities", list(census)[:10]))


def nasr(d):
    z = zipfile.ZipFile(d / "nasr.zip")

    def table(name):
        return csv.DictReader(
            io.TextIOWrapper(z.open(name + ".csv"), encoding="latin1")
        )

    rw = defaultdict(list)
    for r in table("APT_RWY"):
        if r["RWY_LEN"].isdigit() and r["SURFACE_TYPE_CODE"] != "WATER":
            rw[r["SITE_NO"]].append((int(r["RWY_LEN"]), r["SURFACE_TYPE_CODE"]))
    for r in table("APT_BASE"):
        yield {
            "code": r["ARPT_ID"],
            "kind": r["SITE_TYPE_CODE"],
            "open": r["ARPT_STATUS"] == "O",
            "use": r["FACILITY_USE_CODE"],
            "name": r["ARPT_NAME"],
            "xy": (float(r["LONG_DECIMAL"]), float(r["LAT_DECIMAL"])),
            "runway": max(rw[r["SITE_NO"]], default=(0, "")),
            "carrier": r["FAR_139_CARRIER_SER_CODE"],
        }


def airports(d):
    faa = {v["code"]: v for v in nasr(d)}
    service = {r[3]: r[7] for r in workbook(d / "hubs.xlsx") if isinstance(r[0], int)}
    runways = defaultdict(list)
    with (d / "runways.csv").open() as f:
        for r in csv.DictReader(f):
            if r["closed"] == "0" and r["surface"].upper() not in ("WATER", "WTR"):
                runways[r["airport_ident"]].append(
                    (int(r["length_ft"] or 0), r["surface"])
                )
    matched = set()
    with (d / "airports.csv").open() as f:
        for r in csv.DictReader(f):
            country = r["iso_country"]
            if country not in ("US", "JP"):
                continue
            code = r["ident"]
            xy = float(r["longitude_deg"]), float(r["latitude_deg"])
            a = None
            if country == "US":
                for key in (r["local_code"], r["iata_code"], code.removeprefix("K")):
                    if key in faa and distance(xy, faa[key]["xy"]) < 5:
                        a = faa[key]
                        matched.add(key)
                        break
            if r["type"] not in ("small_airport", "medium_airport", "large_airport"):
                continue
            if a and (not a["open"] or a["kind"] not in ("A", "G", "U")):
                continue
            length, surface = max(runways[code], default=(0, ""))
            if a and a["runway"][0]:
                length, surface = a["runway"]
            if country == "US":
                use = {"PU": "public", "PR": "private"}.get(
                    a["use"] if a else "", "unknown"
                )
                hub = service.get(a["code"]) if a else None
                major = hub in ("L", "M")
                evidence = (
                    "commercial"
                    if a and a["code"] in service
                    else a["carrier"]
                    if a
                    else ""
                )
            else:
                major = r["iata_code"] in HUBS
                use = "public" if major or code in LOCAL else "unknown"
                evidence = ""
            airline = (
                use == "public"
                and r["scheduled_service"] == "yes"
                and (country == "JP" or evidence in ("commercial", "S"))
            )
            yield (
                country,
                xy,
                [code, r["name"], use, length, surface, airline, major, evidence],
            )
    for k, a in faa.items():
        if k in matched or not a["open"] or a["kind"] not in ("A", "U", "G"):
            continue
        use = {"PU": "public", "PR": "private"}.get(a["use"], "unknown")
        yield (
            "US",
            a["xy"],
            [
                k,
                a["name"],
                use,
                *a["runway"],
                False,
                service.get(k) in ("L", "M"),
                a["carrier"],
            ],
        )


def xyz(xy):
    lon, lat = np.radians(xy).T
    return np.column_stack(
        (np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat))
    )


def nearest(records):
    xyzs = xyz([x for x, _ in records])
    tree = cKDTree(xyzs)

    def lookup(point, n):
        # Enclose ellipsoidal top n with a conservative spherical chord radius.
        p = xyz([point])[0]
        radius = max(np.atleast_1d(tree.query(p, k=n)[0])) * 1.02 + 1e-10
        return sorted(
            (distance(point, records[i][0]), i)
            for i in tree.query_ball_point(p, radius)
        )[:n]

    return lookup


def build(d, rows):
    plots = centers(rows)
    air = list(airports(d))
    places = list(towns(d))
    pools = {}
    for country in ["US", "JP"]:
        for key, test in [
            ("strip", lambda v: True),
            ("public", lambda v: v[2] == "public"),
            ("airline", lambda v: v[5]),
            ("major", lambda v: v[6]),
            ("town", lambda v: True),
            ("50k", lambda v: v[1] >= 50000),
            ("100k", lambda v: v[1] >= 100000),
        ]:
            src = places if key in ("town", "50k", "100k") else air
            group = [(xy, v) for c, xy, v in src if c == country and test(v)]
            pools[country, key] = group, nearest(group)
    dest = {}
    points = []

    def record(point):
        country = "US" if point[0] < 0 else "JP"
        result = []
        for key in ["strip", "public", "airline", "major", "town", "50k", "100k"]:
            items, find = pools[country, key]
            for km, i in find(
                point, 2 if key in ("public", "airline") else 3 if key == "town" else 1
            ):
                xy, v = items[i]
                k = tuple(v)
                if k not in dest:
                    dest[k] = len(points)
                    points.append([*v, *xy])
                result.extend([dest[k], round(km * 10)])
        return result

    data = {}
    variants = {}
    for pid, entries in sorted(plots.items()):
        point = next(iter(entries.values()))
        data[pid] = record(point)
        for tab, other in entries.items():
            if other != point:
                variants.setdefault(pid, {})[tab] = record(other)
    return {"points": points, "plots": data, "variants": variants}


def sources(d, fetch=False):
    manifest = json.loads(
        Path(__file__).with_name("snowrecon_access_sources.json").read_bytes()
    )
    for name, source in manifest.items():
        path = d / name
        if not path.exists() and fetch:
            with urlopen(source["url"], timeout=120) as response:
                path.write_bytes(response.read())
        if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError(
                f"{name} changed. Review new snapshot and update manifest and source dates before rebuilding."
            )


if __name__ == "__main__":
    d = Path(sys.argv[1]).resolve()
    d.mkdir(parents=True, exist_ok=True)
    if d.is_relative_to(ROOT):
        raise ValueError("Use a source directory outside the checkout")
    sources(d, "--fetch" in sys.argv)
    subprocess.run(
        ["node", "scripts/snowrecon_access_inventory.cjs", str(d / "plots")],
        cwd=ROOT,
        check=True,
    )
    from snowrecon_inputs import stamped

    data = stamped(
        "docs/snowrecon_access.json", build(d, json.loads((d / "plots").read_bytes()))
    )
    (DOC / "snowrecon_access.json").write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        + "\n"
    )
