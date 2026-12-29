"""AK-0. Isolated, diagnostic R0 validation. No parcel or deck inputs."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from collections import defaultdict
import hashlib
import json
import shutil
import subprocess

if __package__:
    from . import snowrecon_us_gates as us
else:
    import snowrecon_us_gates as us

sl = us.sl
ROOT = sl.ROOT
OUT = ROOT / "data/snowrecon_us_ak_snowfit.json"
CACHE = ROOT / ".west/ak0"
YEARS = list(range(sl.END - sl.SEASONS + 1, sl.END + 1))


def guard():
    CACHE.mkdir(parents=True, exist_ok=True)
    if (
        shutil.disk_usage(CACHE).free < 5 * 2**30
        or sum(p.stat().st_size for p in CACHE.iterdir() if p.is_file()) > 300_000_000
    ):
        raise RuntimeError("AK-0 disk limit")


def inventory():
    sites = sl.snotel_sites()
    ak = {s["stationTriplet"]: s for s in sites if s["stateCode"] == "AK"}
    # Same regional selector as us.inventory, only the AWDB points are Alaska.
    rows = {
        k: dict(point=(s["latitude"], s["longitude"]), region="Montana SNOTEL")
        for k, s in ak.items()
    }
    matches = {}
    for _, (key, elev, triplet) in sl.noaa(rows, sites):
        if triplet in ak:
            matches.setdefault(triplet, []).append((key, elev))
    records = []
    for key, s in sorted(ak.items()):
        pairs = matches.get(key, [])
        gid, elev = pairs[0] if len(pairs) == 1 else (None, s["elevation"] * 0.3048)
        records.append(
            dict(
                id=key,
                name=s["name"],
                role="SNTL",
                ghcn_id=gid,
                start=s["beginDate"][:10],
                county=s["countyName"],
                lat=s["latitude"],
                lon=s["longitude"],
                elev_m=elev,
            )
        )
    periods = {
        l[:11]: [int(l[36:40]), int(l[41:45])]
        for l in sl.fetch(
            "ghcnd-inventory.txt",
            "https://noaa-ghcn-pds.s3.amazonaws.com/ghcnd-inventory.txt",
        ).splitlines()
        if l[31:35] == "SNWD"
    }
    for l in sl.fetch(
        "stations", "https://noaa-ghcn-pds.s3.amazonaws.com/ghcnd-stations.txt"
    ).splitlines():
        key = l[:11]
        if l[38:40] == "AK" and key.startswith("USC") and key in periods:
            records.append(
                dict(
                    id=key,
                    role="COOP",
                    ghcn_id=key,
                    lat=float(l[12:20]),
                    lon=float(l[21:30]),
                    elev_m=float(l[31:37]),
                )
            )
    for row in records:
        row["period"] = periods.get(row["ghcn_id"])
    return records


def download(row):
    if not row["period"] or row["period"][1] < YEARS[0] - 1:
        return
    key = row["ghcn_id"]
    path = CACHE / key
    if not path.exists():
        guard()
        url = f"https://www.ncei.noaa.gov/pub/data/ghcn/daily/all/{key}.dly"
        raw = (
            (sl.CACHE / key).read_bytes()
            if (sl.CACHE / key).exists()
            else subprocess.check_output(
                ["curl", "-fsSL", "--retry", "2", "--max-time", "45", url]
            )
        )
        lines = [
            l
            for l in raw.splitlines()
            if l[17:21] == b"SNWD" and int(l[11:15]) <= sl.END
        ]
        if not lines or not all(l.startswith(key.encode()) for l in lines):
            raise ValueError(key)
        path.write_bytes(b"\n".join(lines) + b"\n")


def products(bounds):
    from urllib.parse import urlencode

    guard()
    bbox = ",".join(map(str, bounds))
    path = CACHE / ("tnm-" + bbox)
    if not path.exists():
        url = "https://tnmaccess.nationalmap.gov/api/v1/products?" + urlencode(
            dict(datasets="Alaska IFSAR 5 meter DEM", bbox=bbox)
        )
        raw = subprocess.check_output(
            ["curl", "-fsSL", "--retry", "3", "--max-time", "120", url]
        )
        if not json.loads(raw)["items"]:
            raise ValueError(bbox)
        path.write_bytes(raw)
    return json.loads(path.read_bytes())["items"]


REGIONS = {
    "Southcentral": ["Anchorage", "Matanuska-Susitna", "Kenai Peninsula"],
    "Chugach": ["Chugach"],
    "Interior": ["Fairbanks North Star"],
    "Southeast": ["Juneau", "Haines"],
}


def measure(r):
    key = r["ghcn_id"]
    if not key:
        return dict(
            r,
            complete=None,
            years=None,
            snow_days=None,
            max_cm=None,
            series="no_unique_ghcn_join",
            eligible=False,
        )
    elif r["period"] and r["period"][1] >= YEARS[0] - 1:
        download(r)
        # Read the trimmed .dly through the same quality flag and unit parser.
        original = sl.CACHE
        try:
            sl.CACHE = CACHE
            daily = sl.ghcn((key, r["elev_m"]))[2]
        finally:
            sl.CACHE = original
    else:
        daily = {}
    winters = defaultdict(list)
    for day, cm in daily.items():
        winters[day.year + (day.month >= 7)].append(cm)
    complete = []
    for y in YEARS:
        start, end = date(y - 1, 7, 1), date(y, 7, 1)
        if len(winters[y]) == (end - start).days:
            complete.append(y)
    m = sl.metric((key, r["elev_m"], daily))
    annual = [
        dict(end=y, snow_days=sum(v >= 50 for v in winters[y]), max_cm=max(winters[y]))
        for y in (m["years"] if m else complete)
    ]
    return dict(
        r,
        complete=complete,
        annual=annual,
        years=m and m["years"],
        snow_days=m and m["snow_days"],
        max_cm=m and m["max_cm"],
        series="GHCN",
        eligible=bool(key and m and r["role"] == "SNTL"),
    )


def local(stations, lat, lon):
    sample = [
        r
        for r in stations
        if r["eligible"]
        and sl.distance((lat, lon), (r["lat"], r["lon"])) <= us.CFG["radius_km"]
    ]
    fit = us.fitted(sample)
    fit["stations"] = [s["id"] for s in sample]
    fit["depth_100_m"] = sl.crossing(
        sl.fit([dict(s, snow_days=s["max_cm"]) for s in sample]), 100, "elev_m"
    )[0]
    fit["observed_100_m"] = min(
        (s["elev_m"] for s in sample if s["max_cm"] >= 100), default=None
    )
    h = fit["floor_m"]
    fit["extrapolation_m"] = (
        None
        if h is None
        else max(
            0,
            min(s["elev_m"] for s in sample) - h,
            h - max(s["elev_m"] for s in sample),
        )
    )
    fit["saturated"] = bool(
        sample
        and (
            all(s["snow_days"] > us.D_STAR for s in sample)
            or (h is not None and h <= 0)
        )
    )
    return fit


# OSM winter_sports outer ways, except for the Skiland chair (endpoint nodes).
CONTROLS = {
    "Alyeska": ("Southcentral", [934351306]),
    "Arctic Valley": ("Southcentral", [759757881, 759757883]),
    "Hilltop": ("Southcentral", [839939642]),
    "Moose Mountain": ("Interior", [938362715]),
    "Skiland": ("Interior", [257386343]),
    "Mt. Aurora": ("Interior", []),  # No independently identifiable lift or polygon.
    "Eaglecrest": ("Southeast", [1010412985]),
    "Mt. Eyak": ("Chugach", [1010406137]),
}
PBF = "https://download.geofabrik.de/north-america/us/alaska/alaska-261228.osm.pbf"
PBF_SHA = "e4282f9bf78288128e3ac6fed3e19c1c76de2ea43ee30d27f5685a6a23eb4500"


def osm():
    import osmium

    guard()
    path = CACHE / "ak.pbf"
    if not path.exists():
        subprocess.run(
            ["curl", "-fsSL", "--max-filesize", "160000000", PBF, "-o", path],
            check=True,
        )
    if hashlib.sha256(path.read_bytes()).hexdigest() != PBF_SHA:
        raise ValueError("OSM snapshot changed")
    ids = {i for _, ways in CONTROLS.values() for i in ways}
    ways = {
        w.id: [n.ref for n in w.nodes]
        for w in osmium.FileProcessor(str(path), osmium.osm.WAY).with_filter(
            osmium.filter.IdFilter(list(ids))
        )
    }
    nodes = {n for ns in ways.values() for n in ns}
    coords = {
        n.id: (n.location.lon, n.location.lat)
        for n in osmium.FileProcessor(str(path), osmium.osm.NODE).with_filter(
            osmium.filter.IdFilter(list(nodes))
        )
    }
    return ways, coords


def terrain(name, ways, coords):
    import numpy as np
    import rasterio as rio
    from rasterio.features import geometry_mask
    from rasterio.transform import from_origin
    from rasterio.vrt import WarpedVRT
    from shapely.geometry import LineString, Polygon
    from shapely.ops import linemerge, transform
    from pyproj import Transformer

    region, ids = CONTROLS[name]
    row = dict(region=region, ways=ids, geometry="no_geometry", base_m=None, top_m=None)
    if not ids:
        return row
    lines = [LineString([coords[n] for n in ways[i]]) for i in ids]
    line = linemerge(lines) if len(lines) > 1 else lines[0]
    if len(lines) > 1:
        row["relation"] = 10517367
    nodes = name == "Skiland"
    geo = line if nodes else Polygon(line)
    assert geo.is_valid and (nodes or line.is_ring)
    projected = transform(
        Transformer.from_crs(4326, 3338, always_xy=True).transform, geo
    )
    x0, y0, x1, y1 = projected.bounds
    width, height = int((x1 - x0) / 5) + 5, int((y1 - y0) / 5) + 5
    affine = from_origin(x0 - 10, y1 + 10, 5, 5)
    z = np.full((height, width), np.nan)
    mask = geometry_mask([projected], z.shape, affine, invert=True)
    if nodes:
        mask[:] = False
        endpoints = [ways[ids[0]][0], ways[ids[0]][-1]]
        pixels = [
            rio.transform.rowcol(affine, *p)
            for p in (projected.coords[0], projected.coords[-1])
        ]
        for p in pixels:
            mask[p] = True
    row.update(
        geometry="lift_nodes" if nodes else "winter_sports",
        lat=geo.centroid.y,
        lon=geo.centroid.x,
        tiles=[],
    )
    for item in sorted(products(geo.bounds), key=lambda t: t["sizeInBytes"]):
        guard()
        url = item["downloadURL"]
        if "DSM" in url.upper() or not url.endswith(".tif"):
            raise ValueError(url)
        with rio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            GDAL_HTTP_TIMEOUT=45,
            GDAL_HTTP_MAX_RETRY=3,
            GDAL_CACHEMAX=32000000,
        ):
            with rio.open(url) as src, WarpedVRT(
                src,
                crs="EPSG:3338",
                transform=affine,
                width=width,
                height=height,
                dtype="float32",
                nodata=float("nan"),
            ) as vrt:
                values = vrt.read(1)
                good = np.isnan(z) & np.isfinite(values)
                if good[mask].any():
                    z[good] = values[good]
                    row["tiles"].append(url)
        if np.isfinite(z[mask]).all():
            break
    if not np.isfinite(z[mask]).all():
        raise ValueError("Incomplete IfSAR " + name)
    if nodes:
        row["nodes"] = sorted(
            [
                dict(id=n, lon=coords[n][0], lat=coords[n][1], elev_m=float(z[p]))
                for n, p in zip(endpoints, pixels)
            ],
            key=lambda r: r["elev_m"],
        )
    return dict(row, base_m=float(z[mask].min()), top_m=float(z[mask].max()))


COUNTIES = "https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_500k.zip"
STEP = 25000


def regions():
    import pyogrio
    import shapely as sh
    from shapely.ops import transform
    from pyproj import Transformer

    guard()
    path = CACHE / "cb.zip"
    if not path.exists():
        subprocess.run(
            ["curl", "-fsSL", "--max-filesize", "20000000", COUNTIES, "-o", path],
            check=True,
        )
    if (
        hashlib.sha256(path.read_bytes()).hexdigest()
        != "da4051717caec55c75e3748c3608c2a3dbde8d1ff401bbaf4f952e3c3fb63ef1"
    ):
        raise ValueError("Borough boundaries changed")
    meta, _, g, attrs = pyogrio.raw.read(str(path), columns=["STATEFP", "NAME"])
    fields = dict(zip(meta["fields"], attrs))
    project = Transformer.from_crs(meta["crs"], 3338, always_xy=True).transform
    counties = {
        n: transform(project, sh.from_wkb(w))
        for n, st, w in zip(fields["NAME"], fields["STATEFP"], g)
        if st == "02"
    }
    return {
        k: sh.union_all([counties[c] for c in counties_in_region])
        for k, counties_in_region in REGIONS.items()
    }


def grid(stations, geom):
    import shapely as sh
    from pyproj import Transformer

    inverse = Transformer.from_crs(3338, 4326, always_xy=True)
    x0, y0, x1, y1 = [int(v // STEP) for v in geom.bounds]
    sh.prepare(geom)
    for i in range(x0, x1 + 1):
        for j in range(y0, y1 + 1):
            x, y = i * STEP, j * STEP
            if sh.contains_xy(geom, x, y):
                lon, lat = inverse.transform(x, y)
                yield dict(x=x, y=y, lat=lat, lon=lon, **local(stations, lat, lon))


def operating(row, stations):
    if row["geometry"] == "no_geometry":
        return dict(row, floor_tier="no_geometry", fit=None, vert_above_floor_m=None)
    fit = local(stations, row["lat"], row["lon"])
    h = fit["floor_m"]
    vert = None if h is None else max(0, row["top_m"] - max(row["base_m"], h))
    tier = "unverified"
    if h is not None and not fit["saturated"] and fit["extrapolation_m"] <= 300:
        margin = vert - us.CFG["minimum_vertical_m"]
        tier = (
            "pass"
            if margin >= 0
            else "near" if margin >= -us.CFG["near_floor_se"] * fit["se_m"] else "fail"
        )
    return dict(row, fit=fit, floor_tier=tier, vert_above_floor_m=vert)


def verdict(cells, controls, negatives):
    reasons = []
    qualified = [c for c in cells if c["floor_m"] is not None]
    usable = [
        c for c in qualified if c["extrapolation_m"] <= 300 and not c["saturated"]
    ]
    samples = [c for c in cells if c["n"]]
    if samples and all(c["saturated"] for c in samples):
        reasons.append("saturated")
    if not qualified:
        reasons.append("no qualifying grid fit")
    elif not usable:
        reasons.append("all qualifying cells saturated or extrapolated beyond 300 m")
    if not controls or any(r["floor_tier"] not in ("near", "pass") for r in controls):
        reasons.append("operating controls below near or unverified")
    if any(r["floor_tier"] == "no_geometry" for r in controls):
        reasons.append("no_geometry")
    if not negatives or any(r["above_floor"] is None for r in negatives):
        reasons.append("negative controls missing or unverified")
    if any(r["above_floor"] for r in negatives):
        reasons.append("negative control above floor")
    return dict(
        verdict="not_validated" if reasons else "validated",
        reasons=reasons,
        grid_points=len(cells),
        qualifying=len(qualified),
        usable=len(usable),
        max_n=max((c["n"] for c in cells), default=0),
        saturated_cells=sum(c["saturated"] for c in cells),
    )


def report(stations, features):
    import shapely as sh
    from pyproj import Transformer

    shapes = regions()
    projection = Transformer.from_crs(4326, 3338, always_xy=True)
    for r in stations:
        x, y = projection.transform(r["lon"], r["lat"])
        r["region"] = next(
            (
                region
                for region, shape in shapes.items()
                if (
                    r["county"] in REGIONS[region]
                    if "county" in r
                    else sh.contains_xy(shape, x, y)
                )
            ),
            "other",
        )
        if r["elev_m"] < -999:
            r["elev_m"] = None
    controls = {n: operating(row, stations) for n, row in features.items()}
    negatives = []
    for r in stations:
        if (
            r["role"] == "COOP"
            and r["region"] in REGIONS
            and r["elev_m"] is not None
            and r["elev_m"] <= 250
            and r["snow_days"] is not None
            and r["snow_days"] < us.D_STAR / 2
        ):
            f = local(stations, r["lat"], r["lon"])
            above = None if f["floor_m"] is None else r["elev_m"] >= f["floor_m"]
            negatives.append(
                dict(
                    id=r["id"],
                    region=r["region"],
                    snow_days=r["snow_days"],
                    elev_m=r["elev_m"],
                    fit=f,
                    above_floor=above,
                )
            )
    results = {}
    for region, shape in shapes.items():
        cells = list(grid(stations, shape))
        pos = [n for n, r in controls.items() if r["region"] == region]
        neg = [r for r in negatives if r["region"] == region]
        results[region] = dict(
            **verdict(cells, [controls[n] for n in pos], neg),
            counties=REGIONS[region],
            controls=pos,
            negatives=[r["id"] for r in neg],
            cells=cells,
        )
    return dict(
        diagnostic=True,
        regions=results,
        fixed_window_eligible=[
            r["id"] for r in stations if r["eligible"] and r["complete"] == YEARS
        ],
        controls=controls,
        negatives=negatives,
        stations=stations,
        method=dict(
            rule="R0",
            D_star=us.D_STAR,
            radius_km=us.CFG["radius_km"],
            window=YEARS,
            metric="GHCN SNWD, unflagged days >=50 cm. Mean of latest ten complete July-June seasons with observations in END, as sl.metric. years lists those seasons; complete lists only the fixed window. No unique join means unknown GHCN coverage. period is GHCN SNWD inventory, start is AWDB start.",
            fit="SNTL only; positive OLS slope, n >=6, r2 >=0.4. SE of fitted mean at crossing. Depth check uses the same regression criteria on median seasonal maxima (100 cm).",
            grid="EPSG:3338, 25 km multiples inside Census boroughs. Neighbourhoods cross boundaries. Controls use exact centroids, no pooling.",
            controls="USGS Alaska IfSAR 5 m DEM, polygon pixel extrema or lift endpoint elevations. Floor-only diagnostic: 150 m vertical, near within one SE; no parcel tiers. No distinct Mt. Aurora geometry confirmed.",
            negatives="Independent COOP at <=250 m and below half D*. Missing comparisons cannot validate.",
            sources=dict(
                awdb=sl.AWDB + "stations?stationTriplets=*:*:SNTL",
                ghcn="https://www.ncei.noaa.gov/pub/data/ghcn/daily/",
                osm=PBF,
                osm_sha256=PBF_SHA,
                attribution="© OpenStreetMap contributors (ODbL)",
                boundaries=COUNTIES,
            ),
        ),
    )


def main():
    guard()
    records = inventory()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(download, records))
    stations = list(map(measure, records))
    ways, coords = osm()
    controls = {n: terrain(n, ways, coords) for n in CONTROLS}
    data = report(stations, controls)
    guard()
    OUT.write_text(
        json.dumps(data, allow_nan=False, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
