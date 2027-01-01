"""GNIS summit and public photo metadata. Never request image bytes."""

from pyproj import Geod, Transformer
from snowrecon_probe118 import Path, W, json, metadata, read, save

U = Path("docs/snowrecon_us")
D = Path("data/snowrecon_us_peaks118")
geo = Geod(ellps="WGS84")
ll = Transformer.from_crs(5070, 4326, always_xy=True).transform


def us(key):
    return read(U / (key + ".json"))


def data(key):
    return read("data/" + key + ".json")


def points():
    out = []

    def add(label, p, source, basis="route high endpoint", excluded=False):
        assert -125 < p[0] < -100 and 36 < p[1] < 50, (label, p)
        out.append(
            {
                "label": label,
                "point": list(p),
                "source": source,
                "basis": basis,
                "excluded": excluded,
            }
        )

    def cat(x):
        return x["routes"]["cat"]["line"]["polyline"][-1]

    ids = us("discretion-id/evidence")["sites"]
    blocks = us("idwa111/blocks")
    for v in us("provenance115/ledger"):
        k = v["site"]
        if k in ids:
            t = us("id79/review")["rows"]["+".join(ids[k]["lots"])]["trace"]
            add(k, us("id79/returns")[t][0], "id79/returns", "return head")
        elif k == "Idaho":
            add(k, cat(us("id83/report")["RP38N14E270010A"]["lidar"]), "id83/report")
        elif k == "Park":
            a = us("site93/park")
            add(k, a["layouts"][a["pair"]]["line"][0], "site93/park", "return head")
        elif k == "Ruby":
            add(
                k,
                data("nv91/review")["options"]["NV|Elko|6510019"]["alternate"]["cat"][
                    "line"
                ]["polyline"][-1],
                "nv91/review",
            )
        elif k.startswith("Carbon"):
            x = list(us("discretion-wy/cards").values())[int(k == "CarbonPair")]
            add(k, ll(*x["survey_lines"]["cat"][-1]), "discretion-wy/cards")
        elif k == "Sweet Grass":
            add(
                k,
                us("sweetgrass/sweetgrass")["rows"]["base-north-west"]["cat"][
                    "polyline"
                ][-1],
                "sweetgrass/sweetgrass",
                "summit cat endpoint",
            )
        elif k == "MT96":
            add(
                k,
                us("report-ready/mt96/loop")["best"]["head"],
                "report-ready/mt96/loop",
                "return head",
            )
        elif " " in k:
            area, key = k.split(" ")
            add(k, cat(blocks[area]["cases"][key]["measurement"]), "idwa111/blocks")
        elif k == "King":
            add(
                k,
                cat(
                    next(
                        v["measurement"]
                        for i, v in us("idwa110/stops").items()
                        if "King-" in i
                    )
                ),
                "idwa110/stops",
            )
        elif k == "Summit":
            add(k, cat(data("ut108/route")), "ut108/route")
        else:
            add(
                k,
                [v["fit"]["lon"], v["fit"]["lat"]],
                "provenance115/ledger",
                "fit centre only",
            )
    add(
        "Broadwater A+B+H",
        cat(data("snowrecon_us_mt163/layouts")["replayed"][8]),
        "snowrecon_us_mt163/layouts",
    )
    add(
        "MT-O19 pair",
        us("report-ready/o19/summits")["1"]["summit"]["polyline"][-1],
        "report-ready/o19/summits",
        "summit cat endpoint",
    )
    add("Weber triple", data("ut116/routes")["cat"][-1], "ut116/routes")
    for n in (51, 100):
        key = f"report-ready/ravalli/stop-{n}"
        x = us(key)
        add(f"Ravalli {n}", (x["best"] or x["longest"])["head"], key, "return head")
    for i, (key, x) in enumerate(data("gate74d/reported")["rows"].items(), 1):
        add(
            key.split("|")[0] + f" · UT archive {i}",
            [x["fit"]["lon"], x["fit"]["lat"]],
            "gate74d/reported",
            "fit centre only",
        )
    picked = data("snowrecon_us_picks")[1]
    x = next(
        r for r in us("clearwater/index")["rows"] if r["parcel"] == picked["lots"][0]
    )
    add(
        picked["site"],
        [x["lon"], x["lat"]],
        "clearwater/index",
        "first lot centre only",
        True,
    )
    return out


def near():
    summits = [
        (state, *r)
        for state in ["MT", "WY", "ID", "NV", "WA", "UT"]
        for r in read(W / state)
    ]
    for v in points():
        x, y = v["point"]
        options = []
        for state, i, name, a, b in summits:
            if abs(a - x) > 0.2 or abs(b - y) > 0.13:
                continue
            az, _, d = geo.inv(x, y, a, b)
            if d <= 10000:
                options.append((d, i, name, state, a, b, az % 360))
        if options:
            d, i, name, state, a, b, az = min(options)
            v["nearest"] = {
                "distance_m": d,
                "gnis": i,
                "summit": name,
                "state": state,
                "point": [a, b],
                "bearing_deg": az,
            }
        yield v


def probe():
    for x in near():
        if not x.get("nearest"):
            continue
        v = x["nearest"]
        i = v["gnis"]
        for key, url, params in [
            (
                "epqs " + i,
                "https://epqs.nationalmap.gov/v1/json",
                {
                    "x": v["point"][0],
                    "y": v["point"][1],
                    "units": "Meters",
                    "wkid": 4326,
                    "includeDate": "false",
                },
            ),
            (
                "photos " + i,
                "https://commons.wikimedia.org/w/api.php",
                {
                    "action": "query",
                    "format": "json",
                    "generator": "search",
                    "gsrsearch": '"' + v["summit"] + '" filetype:bitmap',
                    "gsrnamespace": 6,
                    "gsrlimit": 20,
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata",
                },
            ),
        ]:
            if (W / key).exists():
                continue
            b = metadata(key, url, params)
            try:
                d = json.loads(b or "{}")
            except ValueError:
                d = {}
            save(W / key, d)
            print(
                key,
                v["summit"],
                d.get("value"),
                d.get("error", {}).get("code"),
                len(d.get("query", {}).get("pages", {})),
                flush=True,
            )


def openverse():
    import time

    for v in near():
        n = v["nearest"]
        k = "openverse " + n["gnis"]
        if (W / k).exists():
            continue
        b = metadata(
            k,
            "https://api.openverse.org/v1/images/",
            {"q": '"' + n["summit"] + '"', "page_size": 20},
        )
        if not b:
            break
        rows = json.loads(b)["results"]
        save(W / k, rows)
        print(k, n["summit"], len(rows), flush=True)
        time.sleep(3)


def sight(v):
    import math

    import numpy as np
    import rasterio

    n = v["nearest"]
    if "centre only" in v["basis"]:
        return "unknown"
    x, y = v["point"]
    a, b = n["point"]
    steps = max(2, math.ceil(n["distance_m"] / 10))
    pts = [(x, y), *geo.npts(x, y, a, b, steps - 1), (a, b)]
    keys = {f"USGS_13_n{math.ceil(lat)}w{math.ceil(-lon)}.tif" for lon, lat in pts}
    if len(keys) != 1:
        return "unknown"
    p = Path.home() / ".cache/snowrecon/us/dem" / keys.pop()
    if not p.exists():
        return "unknown"
    with rasterio.open(p) as src:
        if not src.crs.is_geographic:
            return "unknown"
        z = np.array([s[0] for s in src.sample(pts, masked=True)], float)
    if not np.isfinite(z).all() or z.min() < 0:
        return "unknown"
    profile = np.linspace(z[0] + 2, z[-1], len(z))
    return "possible" if max(z - profile) <= 0 else "obstructed"


def ledger():
    from snowrecon_probe118 import history

    logs = {r["key"]: r for r in history()}
    rows = []
    for j, v in enumerate(near(), 1):
        n = v["nearest"]
        i = n["gnis"]
        z = read(W / ("epqs " + i))
        n.update(
            elevation_m=float(z["value"]), resolution=z["resolution"], sight=sight(v)
        )
        log = logs["photos " + i]
        err = read(W / log["key"]).get("error", {}).get("code")
        status = "unknown" if err or log["http"] != 200 else "no_public_photo_found"
        v.update(
            id=f"PK118-{j}",
            centroid=v.pop("point"),
            status=status,
            photos=[],
            checked=log["utc"],
            source_result=err
            or (
                "HTTP " + str(log["http"])
                if log["http"] != 200
                else "Maps and altered image rejected"
            ),
            photo_source="https://commons.wikimedia.org/w/api.php",
        )
        k = "openverse " + i
        if k in logs:
            v["additional_search"] = {
                "service": "https://api.openverse.org/v1/images/",
                "http": logs[k]["http"],
                "checked": logs[k]["utc"],
            }
            if (W / k).exists():
                v["status"] = "no_public_photo_found"
                if i == "1588237":
                    photo = next(
                        p
                        for p in read(W / k)
                        if p["foreign_landing_url"]
                        == "https://commons.wikimedia.org/w/index.php?curid=23442550"
                    )
                    assert photo["title"] == "Elk Mountain (Wyoming) oblique aerial"
                    v["photos"] = [
                        {
                            "title": photo["title"],
                            "credit": photo["creator"],
                            "licence": photo["license_url"],
                            "url": photo["foreign_landing_url"],
                        }
                    ]
                    v["status"] = "photo_link"
        rows.append(v)
    return rows
