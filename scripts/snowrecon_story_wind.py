"""Pin the nearest wind station. Use monthly modes, never infer a site wind."""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import hashlib, json, re
from pathlib import Path
from urllib.request import urlopen
from snowrecon_access import distance
from snowrecon_story_terrain import CACHE

URL = "https://www.data.jma.go.jp/stats/etrn/"
TABLE = "https://www.jma.go.jp/bosai/amedas/const/amedastable.json"
DIRECTIONS = dict(
    zip(
        "北 北北東 北東 東北東 東 東南東 南東 南南東 南 南南西 南西 西南西 西 西北西 北西 北北西".split(),
        "N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split(),
    )
)


def modes(html):
    if "最多風向" not in html:
        return
    result = {}
    for row in re.findall("<tr.*?</tr>", html, re.S):
        cells = re.sub("<[^>]+>", " ", row).split()
        if cells and cells[0] in ("12月", "1月", "2月") and len(cells) == 11 and cells[7] in DIRECTIONS:
            result[cells[0]] = DIRECTIONS[cells[7]]
    if len(result) == 3:
        return [result[x] for x in ("12月", "1月", "2月")]


def refresh(records, day):
    pins = {}

    @lru_cache(None)
    def get(name, url):
        f = CACHE / name
        if not f.exists():
            with urlopen(url, timeout=25) as res:
                if res.status != 200:
                    raise ValueError(url)
                f.write_bytes(res.read())
        data = f.read_bytes()
        pins[name] = dict(
            url=url,
            status=200,
            retrieved=day,
            sha256=hashlib.sha256(data).hexdigest(),
            title="JMA • " + name,
        )
        return data.decode()

    stations = {key: s for key, s in json.loads(get("stations", TABLE)).items() if s["elems"][0] == "1"}
    points = {key: [s[x][0] + s[x][1] / 60 for x in ("lon", "lat")] for key, s in stations.items()}
    nearest = {
        pid: min(points, key=lambda k: distance(r["origin"], points[k]))
        for pid, r in records.items()
        if r["origin"][0] > 0
    }

    def load(key):
        st = stations[key]
        prec = key[:2]
        try:
            page = get("pref" + prec, URL + "select/prefecture.php?prec_no=" + prec)
            for spec in re.findall(r"viewPoint\('([^)]*)'\)", page):
                kind, block, name, _, d, m, e, n, *_ = spec.split("','")
                if (
                    name != st["kjName"]
                    or [int(d), float(m)] != st["lat"]
                    or [int(e), float(n)] != st["lon"]
                ):
                    continue
                source = "amd" if kind == "a" else "sfc"
                if source != "amd":
                    return
                url = (
                    URL
                    + f"view/nml_{source}_ym.php?prec_no={prec}&block_no={block}&year=&month=&day=&view=a3"
                )
                wind = modes(get("wind" + key, url))
                if wind:
                    return dict(station=st["enName"], modes=wind, source="wind" + key)
        except OSError as exc:
            print(key, exc)

    keys = sorted(set(nearest.values()))
    with ThreadPoolExecutor(3) as pool:
        values = dict(zip(keys, pool.map(load, keys)))
    return dict(pins=pins, stations=values, nearest=nearest)


def us_modes(text):
    import csv, cmath, math

    months = {12: [], 1: [], 2: []}
    for row in csv.DictReader(text.splitlines()):
        month = int(row["month"])
        if month not in months:
            continue
        try:
            d = float(row["HLY-WIND-VCTDIR"])
            speed = float(row["HLY-WIND-VCTSPD"])
        except ValueError:
            return
        if not (0 <= d <= 360 and speed >= 0):
            return
        months[month].append(cmath.rect(speed, math.radians(d)))
    if [len(v) for v in months.values()] != [744, 744, 672] or not all(
        abs(sum(v)) > 1e-8 for v in months.values()
    ):
        return
    return [
        list(DIRECTIONS.values())[int((math.degrees(cmath.phase(sum(v))) + 11.25) % 360 // 22.5)]
        for v in months.values()
    ]


def noaa(records, day):
    base = "https://www.ncei.noaa.gov/data/normals-hourly/1991-2020/"
    pins = {}

    def get(name, path):
        f = CACHE / name
        if not f.exists():
            with urlopen(base + path, timeout=45) as res:
                if res.status != 200:
                    raise ValueError(path)
                f.write_bytes(res.read())
        data = f.read_bytes()
        pins[name] = dict(
            url=base + path,
            status=200,
            retrieved=day,
            sha256=hashlib.sha256(data).hexdigest(),
            title="NOAA • " + name,
        )
        return data.decode()

    lines = get("ncei-inventory", "doc/hly_inventory_30yr.txt").splitlines()
    points = {s[:11]: [float(s.split()[2]), float(s.split()[1])] for s in lines if s.startswith("US")}
    nearest = {
        pid: min(points, key=lambda k: distance(r["origin"], points[k]))
        for pid, r in records.items()
        if r["origin"][0] < 0
    }

    def load(key):
        try:
            wind = us_modes(get("ncei" + key + ".csv", "access/" + key + ".csv"))
            if wind:
                return dict(station=key, modes=wind, source="ncei" + key + ".csv")
        except OSError as exc:
            print(key, exc, flush=True)

    keys = sorted(set(nearest.values()))
    print(len(keys), flush=True)
    with ThreadPoolExecutor(4) as pool:
        values = dict(zip(keys, pool.map(load, keys)))
    return dict(pins=pins, stations=values, nearest=nearest)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Refresh station evidence from the dated cache")
    parser.add_argument("--retrieved", required=True)
    here = Path(__file__).parent
    day = parser.parse_args().retrieved
    records = json.loads((here / "snowrecon_story_gazetteer.json").read_bytes())["records"]
    bundle = {name: {} for name in ("nearest", "stations", "pins")}
    for subset in (refresh(records, day), noaa(records, day)):
        for name, values in subset.items():
            bundle[name].update(values)
    (here / "snowrecon_story_wind.json").write_text(
        json.dumps(bundle, sort_keys=True, separators=(",", ":")) + "\n"
    )
