"""Rebuild public SnowRecon snow-line evidence. Raw downloads stay outside git."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import hashlib
import json
from functools import lru_cache
from math import asin, cos, fsum, isfinite, radians, sin, sqrt
import os
from pathlib import Path
import re
from statistics import mean, median
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("SNOWLINE_CACHE", Path.home() / ".cache/snowrecon/snowline"))
ANCHOR = 1700  # score.cfg["floor_m"]["ID"]
END = 2026  # last complete July-June season
SEASONS = 10
RADIUS = 60
JMA = "https://www.data.jma.go.jp/stats/etrn/"
MESH_REGIONS = {"Shiribeshi", "Kamikawa", "North44", "Tohoku"}
MESH_SRC = "G02-12"
MESH_URL = "https://nlftp.mlit.go.jp/ksj/gml/data/G02/G02-12/"


def mesh_code(lat, lon):
    """JIS X 0410 third-order cell, 30 by 45 arcseconds, SW inclusive."""
    # AMeDAS minutes converted to degrees can land a few ulps below a boundary.
    y, x = int(lat * 120 + 1e-9), int((lon - 100) * 80 + 1e-9)
    return f"{y//80:02}{x//80:02}{y//10%8}{x//10%8}{y%10}{x%10}"


@lru_cache(None)
def mesh():
    return json.loads((ROOT / "data/snowrecon_mesh.json").read_bytes())


def load_mesh(codes, hashes):
    """Extract annual maximum normals from pinned MLIT tiles, never the monthly fields."""
    import pyogrio
    CACHE.mkdir(parents=True, exist_ok=True)
    depths = {}
    for tile in sorted({c[:4] for c in codes}):
        name = f"G02-12_{tile}-jgd_GML.zip"
        path = CACHE / name
        raw = path.read_bytes() if path.exists() else subprocess.check_output(
            ["curl", "-fsSL", "--retry", "2", "--max-time", "90", MESH_URL + name])
        if hashlib.sha256(raw).hexdigest() != hashes[tile]:
            raise ValueError(f"changed mesh tile {tile}")
        if not path.exists():
            path.write_bytes(raw)
        with zipfile.ZipFile(path) as archive:
            shp, = [n for n in archive.namelist() if n.endswith(".shp")]
        ids, values = pyogrio.raw.read(f"/vsizip/{path.resolve()}/{shp}",
                                       columns=["G02_001", "G02_058"], read_geometry=False)[3]
        depths.update({c: int(v) for c, v in zip(ids, values) if c in codes and 0 <= v < 1000})
    return depths


def montana_clusters(points):
    """Connected components of the 60 km graph, named by least plot ID."""
    remaining = set(points)
    groups = {}
    while remaining:
        seed = min(remaining)
        remaining.remove(seed)
        queue = [seed]
        for pid in queue:
            groups[pid] = "Montana " + seed
            neighbors = {q for q in remaining if distance(points[pid], points[q]) <= RADIUS}
            remaining -= neighbors
            queue.extend(sorted(neighbors))
    return groups


def regional_us(name):
    return name == "Wallowas" or (name or "").startswith("Montana ")


def fetch(name, url):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / name
    if not path.exists():
        raw = subprocess.check_output(["curl", "-fsSL", "--retry", "2", "--max-time", "60", url])
        path.write_bytes(raw)
    return path.read_text()


def distance(a, b):
    x, y = map(radians, a)
    u, v = map(radians, b)
    return 2 * 6371 * asin(sqrt(sin((x-u)/2)**2 + cos(x)*cos(u)*sin((y-v)/2)**2))


def plot_base(match, row, terrain):
    for value, basis in ((match.get("low"), "v2_low"), (row.get("base_m"), "row_base"),
                         ((terrain or {}).get("base_m"), "dem_min")):
        if value is not None:
            return value, basis
    return None, None


def plots():
    def load(name):
        return json.loads((ROOT / name).read_bytes())

    v2 = load("docs/snowrecon_v2.json")
    terrain = load("data/snowrecon_terrain.json")
    rows = {r["id"]: r for r in load("data/snowrecon_winners.json")["plots"]}
    rows.update({r["snowrecon_id"]: r for r in load("data/snowrecon_decks.json")["cards"] + v2["rows"]})
    names = {"montana": "Montana", "ruby": "Ruby", "rankoshi": "Shiribeshi",
             "furano": "Kamikawa", "north44": "North44", "honshu": "Tohoku"}
    result = {}
    for pid, r in rows.items():
        if r.get("status", "live") != "live":
            continue
        deck = r.get("deck", "montana" if r.get("country") == "USA" else "japan")
        deck = deck.removeprefix("snowrecon-")
        region = names.get(deck)
        if deck == "orid":
            region = r["area"]
        elif r.get("region") == "Iwate":
            region = "Iwate"
        # Western v2 rows carry low directly, outside matches.
        base, basis = plot_base(v2["matches"].get(pid, r), r, terrain.get(pid))
        result[pid] = dict(deck=deck, region=region, point=(r["lat"], r["lon"]),
                           base=base, base_basis=basis)
    # Mixed Hokkaido decks inherit the nearest named deck within the search radius.
    seeds = [p for p in result.values() if p["deck"] in ("rankoshi", "furano", "north44")]
    for p in result.values():
        if not p["region"]:
            km, name = min((distance(p["point"], q["point"]), q["region"]) for q in seeds)
            if km <= RADIUS:
                p["region"] = name
    for pid, name in montana_clusters({k: r["point"] for k, r in result.items()
                                       if r["region"] == "Montana"}).items():
        result[pid]["region"] = name
    for pid, row in result.items():
        if row["region"] in MESH_REGIONS:
            pt = terrain.get(pid, {}).get("base_pt")
            row["local_ids"] = mesh()["within_15km"].get(pid, [])
            row["mesh_code"] = mesh_code(*pt[::-1]) if pt else None
    return result


def nearby(point, rows):
    return {r["region"] for r in rows.values() if r["region"] and distance(point, r["point"]) <= RADIUS}


def jma_station(item):
    key, st, prec, page = item
    for spec in re.findall(r"viewPoint\('([^)]*)'\)", page):
        kind, block, name, _, d, m, e, n, *_ = spec.split("','")
        if name != st["kjName"] or [int(d), float(m)] != st["lat"] or [int(e), float(n)] != st["lon"]:
            continue
        source = "amd" if kind == "a" else "sfc"
        html = fetch("normal"+key, JMA+f"view/nml_{source}_ym.php?prec_no={prec}"
                     f"&block_no={block}&year=&month=&day=&view=a4")
        if "最深積雪" not in html or "≧50cm" not in html:
            return None

        def cells(label):
            row = re.search(f'<th scope="row">{label}</th>(.*?)</tr>', html, re.S)
            return re.findall(r"<td[^>]*>(.*?)</td>", row[1]) if row else []

        annual, periods = cells("年"), cells("統計期間")
        if len(annual) != {"amd": 14, "sfc": 17}[source] or len(periods) != len(annual):
            return None
        days = annual[-2].strip()
        depth = annual[8 if source == "amd" else 9].strip()
        years = re.findall(r"\d{4}", periods[-2])
        if len(years) == 2 and re.fullmatch(r"[0-9.]+", days):
            return dict(id=key, elev_m=st["alt"], snow_days=float(days),
                        years="-".join(years), max_cm=int(depth) if depth.isdigit() else None)
        break


def japan(rows):
    stations = json.loads(fetch("amedas", "https://www.jma.go.jp/bosai/amedas/const/amedastable.json"))
    selected = []
    for key, st in stations.items():
        if st["elems"][5] != "1":
            continue
        regions = nearby([st[k][0]+st[k][1]/60 for k in ("lat", "lon")], rows)
        if regions:
            selected.append((regions, key, st))
    # JMA's historical prefecture code can differ from the modern AMeDAS prefix.
    pages = {p: fetch("pref"+p, JMA+"select/prefecture.php?prec_no="+p)
             for p in sorted({key[:2] for _, key, _ in selected})}
    for regions, key, st in selected:
        for prec, page in pages.items():
            if "'" + st["kjName"] + "'" in page:
                yield regions, (key, st, prec, page)


def noaa(rows, sites):
    lines = fetch("stations", "https://noaa-ghcn-pds.s3.amazonaws.com/ghcnd-stations.txt")
    for line in lines.splitlines():
        if line.startswith("USS"):
            key, lat, lon, elev, *_ = line.split()
            point = float(lat), float(lon)
            regions = nearby(point, rows)
            legacy = {n for n in regions if not regional_us(n)}
            if legacy:
                yield legacy, (key, float(elev), None)
            if sites and regions - legacy:
                # USS positions are rounded to hundredths of a degree. Reject ambiguous matches.
                matches = [st["stationTriplet"] for st in sites if st["stateCode"] == line[38:40]
                           and distance(point, (st["latitude"], st["longitude"])) <= 1.5]
                if len(matches) == 1:
                    yield regions - legacy, (key, float(elev), matches[0])


def ghcn(item):
    key, elev = item
    data = fetch(key, f"https://www.ncei.noaa.gov/pub/data/ghcn/daily/all/{key}.dly")
    daily = {}
    for line in data.splitlines():
        if line[17:21] != "SNWD":
            continue
        for i in range(31):
            cell = line[21+i*8:29+i*8]
            # GHCN daily cells: VALUE (5), MFLAG, QFLAG, SFLAG.
            if cell[6:7] == " " and int(cell[:5]) >= 0:
                daily[date(int(line[11:15]), int(line[15:17]), i+1)] = int(cell[:5])/10
    return key, elev, daily


def metric(item):
    key, elev, daily = item
    winters = defaultdict(list)
    for day, cm in daily.items():
        year = day.year + (day.month >= 7)
        if year <= END:
            winters[year].append(cm)
    if END not in winters:
        return None
    years = sorted(y for y, values in winters.items()
                   if len(values) == (date(y, 7, 1) - date(y-1, 7, 1)).days)[-SEASONS:]
    if len(years) < SEASONS:
        return None
    return dict(id=key, elev_m=elev, years=years,
                snow_days=mean(sum(cm >= 50 for cm in winters[y]) for y in years),
                max_cm=median(max(winters[y]) for y in years))


def fit(stations, predictor="elev_m"):
    n = len(stations)
    result = dict(stations=stations, n=n, slope=None, intercept=None, r2=None,
                  floor_m=None, se_m=None, observed_m=None)
    if n < 2:
        return result
    x = [s[predictor] for s in stations]
    y = [s["snow_days"] for s in stations]
    a, b = mean(x), mean(y)
    xx = fsum((v-a)**2 for v in x)
    yy = fsum((v-b)**2 for v in y)
    xy = fsum((u-a)*(v-b) for u, v in zip(x, y))
    if xx and yy:
        result.update(slope=xy/xx, intercept=b-a*xy/xx, r2=xy**2/(xx*yy))
    return result


def qualifies(f):
    return f["n"] >= 6 and (f["r2"] or 0) >= .4 and f["slope"] > 0


def calibrate(regions):
    anchor = regions["McCall"]
    if not qualifies(anchor):
        for f in regions.values():
            f["observed_m"] = min((s["elev_m"] for s in f["stations"] if (s["max_cm"] or 0) >= 100),
                                  default=None)
        return None
    target = anchor["intercept"] + ANCHOR*anchor["slope"]
    for f in regions.values():
        if not qualifies(f):
            continue
        f["floor_m"], f["se_m"] = crossing(f, target, "elev_m", f is anchor)
    return target


def crossing(f, target, predictor, anchor=False):
    if target is None or not qualifies(f):
        return None, None
    slope, intercept = f["slope"], f["intercept"]
    floor = ANCHOR if anchor else (target-intercept)/slope
    stations = f["stations"]
    x = mean(s[predictor] for s in stations)
    xx = fsum((s[predictor]-x)**2 for s in stations)
    rss = fsum((s["snow_days"]-intercept-slope*s[predictor])**2 for s in stations)
    # Standard error of the fitted mean at the crossing in predictor units.
    return floor, sqrt(rss/(f["n"]-2)*(1/f["n"]+(floor-x)**2/xx))/slope


def fit_mesh(stations, target):
    f = fit([s for s in stations if s.get("mesh_max_cm") is not None], "mesh_max_cm")
    star, se = crossing(f, target, "mesh_max_cm")
    f.update(basis="mesh" if star is not None else "station", mesh_src=MESH_SRC,
             mesh_cm_star=star, mesh_se_cm=se)
    if star is None:
        f["local_stations"] = stations
    return f


def region_fits(groups):
    regions = {name: fit(stations) for name, stations in groups.items() if name not in MESH_REGIONS}
    target = calibrate(regions)
    for name, stations in groups.items():
        if name in MESH_REGIONS:
            regions[name] = fit_mesh(stations, target)
        elif regional_us(name):
            regions[name]["basis"] = "station"
    return {name: regions[name] for name in groups}, target


@lru_cache(None)
def mesh_sites():
    stations = json.loads(fetch("amedas", "https://www.jma.go.jp/bosai/amedas/const/amedastable.json"))
    return {k: stations[k] for k in mesh()["stations"]}


def verify_base(pid, pt, code):
    if not pt:
        return
    if mesh_code(*pt[::-1]) != code or code not in mesh()["cm"]:
        raise ValueError(f"Update mesh sample for {pid}")
    if local_ids(pt, mesh_sites()) != mesh()["within_15km"].get(pid, []):
        raise ValueError(f"Update nearby stations for {pid}")


def local_ids(base_pt, sites):
    """Snapshot only candidate IDs so the fallback can be replayed offline."""
    if not base_pt:
        return []
    return sorted(key for key, site in sites.items()
                  if distance(base_pt[::-1], [site[k][0]+site[k][1]/60 for k in ("lat", "lon")]) <= 15)


def local_station(row, stations, target):
    if row["base"] is None or target is None:
        return None
    return next((st["id"] for st in stations if st["id"] in row.get("local_ids", ())
                 and st["snow_days"] >= target and st["elev_m"] <= row["base"]), None)


def verdict(base, floor, se):
    if None in (base, floor, se):
        return None
    if base >= floor + se:
        return "pass"
    return "fail" if base < floor - se else "marginal"


def plot_result(row, regions):
    f = regions.get(row["region"], {})
    floor, se = f.get("floor_m"), f.get("se_m")
    result = dict(region=row["region"], floor_m=floor, se_m=se,
                  verdict=verdict(row["base"], floor, se), base_basis=row.get("base_basis"))

    if "basis" in f:
        result["basis"] = f["basis"]
    if "mesh_src" in f:
        code = row.get("mesh_code")
        value = mesh()["cm"].get(code)
        result.update(mesh_code=code, plot_mesh_cm=value, mesh_src=f["mesh_src"],
                      mesh_cm_star=f["mesh_cm_star"], mesh_se_cm=f["mesh_se_cm"],
                      verdict=verdict(value, f["mesh_cm_star"], f["mesh_se_cm"]))
        if f["basis"] == "station":
            anchor = regions["McCall"]
            target = anchor["intercept"] + ANCHOR*anchor["slope"] if qualifies(anchor) else None
            station = local_station(row, f["local_stations"], target)
            if station:
                result.update(station_id=station, verdict="pass")
    return result


def route_sample(pid, point):
    """Use the same cached cell and zoom as the route builder."""
    import snowrecon_routes as routes

    lon, lat = point
    z = 14 if lon > 0 else 13
    x, y = routes.tile_xy(lat, lon, z)
    key = z, int(x), int(y)
    if not (routes.CACHE / f"{z}-{int(x)}-{int(y)}.png").exists():
        print("Fetching missing route DEM tile", key, "for", pid)
    height = routes.tile(key)[int(y * 256) % 256, int(x * 256) % 256]
    return round(float(height)) if isfinite(height) else None


def plot_results(rows, regions, sample):
    """Only sample a legacy access point when it can resolve a verdict."""
    context = json.loads((ROOT / "data/snowrecon_context.json").read_bytes())
    results = {}
    for pid, row in rows.items():
        result = plot_result(row, regions)
        point = (context.get(pid) or {}).get("lot_pt")
        if row["base"] is None and point and result["floor_m"] is not None:
            height = sample(pid, point)
            if height is not None:
                if type(height) is not int or not -500 <= height <= 9000:
                    raise ValueError(f"Invalid route elevation for {pid}")
                result.update(base_basis="route_point", route_m=height,
                              verdict=verdict(height, result["floor_m"], result["se_m"]))
        results[pid] = result
    return results


AWDB = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/"


def snotel_sites():
    meta = json.loads(fetch("awdb-stations", AWDB+"stations?stationTriplets=*:*:SNTL"))
    return [st for st in meta if st.get("networkCode") == "SNTL"
            and st["stationTriplet"].endswith(":SNTL")]


def awdb(rows, sites):
    for st in sites:
        regions = {n for n in nearby((st["latitude"], st["longitude"]), rows) if regional_us(n)}
        if regions:
            yield regions, (st["stationTriplet"], st["elevation"] * .3048, AWDB)


def snwd(item):
    key, elev, root = item
    name = key.replace(":", "_") + ".json"
    local = Path(os.environ.get("SNOWRECON_SCAN", ".")) / "cache/snotel" / name
    daily = {}

    def ingest(raw):
        for station in json.loads(raw):
            if station["stationTriplet"] != key:
                raise ValueError(key)
            for series in station["data"]:
                if series["stationElement"]["elementCode"] == "SNWD":
                    for v in series["values"]:
                        if v["value"] is not None and v["value"] >= 0:
                            daily[date.fromisoformat(v["date"][:10])] = v["value"] * 2.54

    if local.exists():
        ingest(local.read_bytes())
    if not metric((key, elev, daily)):
        ingest(fetch(f"{END}-{name}", root+f"data?stationTriplets={key}&elements=SNWD"
                     f"&duration=DAILY&beginDate=POR&endDate={END}-06-30"))
    return key, elev, daily


def build(rows, source="ghcn"):
    if source not in ("ghcn", "awdb"):
        raise ValueError(source)
    groups = {p["region"]: {} for p in rows.values() if p["region"]}
    sites = snotel_sites()
    # Always reproduce the Run 13 anchor from GHCN. AWDB daily is optional for new US fits.
    readers = [(list(noaa(rows, sites if source == "ghcn" else [])), lambda item: metric(ghcn(item[:2]))),
               (list(japan(rows)), jma_station)]
    if source == "awdb":
        readers.append((list(awdb(rows, sites)), lambda item: metric(snwd(item))))
    with ThreadPoolExecutor(4) as pool:
        for items, reader in readers:
            for (names, item), station in zip(items, pool.map(reader, (x[1] for x in items))):
                if not station:
                    continue
                for name in names:
                    key = station["id"]
                    record = station
                    if regional_us(name) and source == "ghcn":
                        record = dict(station, id=item[2], ghcn_id=key)
                    if name in MESH_REGIONS:
                        site = item[1]
                        code = mesh_code(*(site[k][0]+site[k][1]/60 for k in ("lat", "lon")))
                        if code != mesh()["stations"][key]:
                            raise ValueError(f"Station moved: {key}")
                        record = dict(station, mesh_code=code, mesh_max_cm=mesh()["cm"].get(code))
                    groups[name][record["id"]] = record
    regions, target = region_fits({name: list(group.values()) for name, group in groups.items()})
    return dict(regions=regions, calibration=dict(D_star=target, anchor="score.cfg floor_m ID 1700",
                                                 snotel=source),
                plots=plot_results(rows, regions, route_sample))


if __name__ == "__main__":
    if os.environ.get("SNOWRECON_VERIFY_MESH"):
        terrain = json.loads((ROOT / "data/snowrecon_terrain.json").read_bytes())
        for pid, row in plots().items():
            if row["region"] in MESH_REGIONS:
                verify_base(pid, terrain.get(pid, {}).get("base_pt"), row["mesh_code"])
        if load_mesh(mesh()["cm"], mesh()["sha256"]) != mesh()["cm"]:
            raise ValueError("mesh sample mismatch")
    if __package__:
        from .snowrecon_inputs import stamped
    else:
        from snowrecon_inputs import stamped
    source = os.environ.get("SNOWLINE_SOURCE", "ghcn")
    result = stamped("data/snowrecon_snowline.json", build(plots(), source))
    (ROOT / "data/snowrecon_snowline.json").write_text(
        json.dumps(result, indent=1, allow_nan=False) + "\n")
