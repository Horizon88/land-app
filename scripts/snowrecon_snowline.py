"""Rebuild public SnowRecon snow-line evidence. Raw downloads stay outside git."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import json
from math import asin, cos, fsum, isfinite, radians, sin, sqrt
import os
from pathlib import Path
import re
from statistics import mean, median
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("SNOWLINE_CACHE", Path.home() / ".cache/snowrecon/snowline"))
ANCHOR = 1700  # score.cfg["floor_m"]["ID"]
END = 2026  # last complete July-June season
SEASONS = 10
RADIUS = 60
JMA = "https://www.data.jma.go.jp/stats/etrn/"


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


def noaa(rows):
    lines = fetch("stations", "https://noaa-ghcn-pds.s3.amazonaws.com/ghcnd-stations.txt")
    for line in lines.splitlines():
        if line.startswith("USS"):
            key, lat, lon, elev, *_ = line.split()
            regions = nearby((float(lat), float(lon)), rows)
            if regions:
                yield regions, (key, float(elev))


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


def fit(stations):
    n = len(stations)
    result = dict(stations=stations, n=n, slope=None, intercept=None, r2=None,
                  floor_m=None, se_m=None, observed_m=None)
    if n < 2:
        return result
    x = [s["elev_m"] for s in stations]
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
        slope, intercept = f["slope"], f["intercept"]
        floor = ANCHOR if f is anchor else (target-intercept)/slope
        stations = f["stations"]
        x = mean(s["elev_m"] for s in stations)
        xx = fsum((s["elev_m"]-x)**2 for s in stations)
        rss = fsum((s["snow_days"]-intercept-slope*s["elev_m"])**2 for s in stations)
        # Standard error of fitted mean response at the crossing, converted to metres.
        se = sqrt(rss/(f["n"]-2)*(1/f["n"]+(floor-x)**2/xx))/slope
        f.update(floor_m=floor, se_m=se)
    return target


def verdict(base, floor, se):
    if None in (base, floor, se):
        return None
    if base >= floor + se:
        return "pass"
    return "fail" if base < floor - se else "marginal"


def plot_result(row, regions):
    f = regions.get(row["region"], {})
    floor, se = f.get("floor_m"), f.get("se_m")
    return dict(region=row["region"], floor_m=floor, se_m=se,
                verdict=verdict(row["base"], floor, se), base_basis=row.get("base_basis"))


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


def awdb(rows):
    root = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/"
    meta = json.loads(fetch("awdb-stations", root+"stations?stationTriplets=*:*:SNTL"))
    for st in meta:
        regions = nearby((st["latitude"], st["longitude"]), rows)
        if regions:
            yield regions, (st["stationTriplet"], st["elevation"] * .3048, root)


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


def build(rows, source):
    groups = {p["region"]: {} for p in rows.values() if p["region"]}
    inventory, load = (noaa, ghcn) if source == "ghcn" else (awdb, snwd)
    with ThreadPoolExecutor(4) as pool:
        for items, reader in [(list(inventory(rows)), lambda item: metric(load(item))),
                              (list(japan(rows)), jma_station)]:
            for (names, _), station in zip(items, pool.map(reader, (x[1] for x in items))):
                if station:
                    for name in names:
                        groups[name][station["id"]] = station
    regions = {name: fit(list(group.values())) for name, group in groups.items()}
    target = calibrate(regions)
    return dict(regions=regions, calibration=dict(D_star=target, anchor="score.cfg floor_m ID 1700",
                                                 snotel=source),
                plots=plot_results(rows, regions, route_sample))


if __name__ == "__main__":
    source = os.environ.get("SNOWLINE_SOURCE", "awdb" if "SNOWRECON_SCAN" in os.environ else "ghcn")
    if source not in ("ghcn", "awdb"):
        raise ValueError(source)
    if __package__:
        from .snowrecon_inputs import stamped
    else:
        from snowrecon_inputs import stamped
    result = stamped("data/snowrecon_snowline.json", build(plots(), source))
    (ROOT / "data/snowrecon_snowline.json").write_text(
        json.dumps(result, indent=1, allow_nan=False) + "\n")
