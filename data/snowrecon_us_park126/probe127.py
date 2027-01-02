"""Bounded public catalogue and page checks. Never persist raw cadastral responses."""

import requests, time, json, shutil, datetime, sys
from pathlib import Path
from urllib.parse import urlsplit
from bs4 import BeautifulSoup

D = Path(__file__).parent
W = Path("/tmp/usaA127")
W.mkdir(exist_ok=True)
log = D / "requests127.jsonl"


def get(key, url, params=None, headers=None, private=False):
    host = urlsplit(url).hostname
    events = (
        [json.loads(s) for s in log.read_text().splitlines()] if log.exists() else []
    )
    history = [e for e in events if e["host"] == host]
    if history:
        last = history[-1]
        if last["status"] in (401, 403, 499):
            return
        if last["status"] in (429, 503, "ReadTimeout", "ConnectTimeout"):
            if not (
                key == "opr2"
                and last["key"] == "opr"
                and last["status"] == "ReadTimeout"
            ):
                return
            time.sleep(max(0, 121 + last["end"] - time.time()))
        time.sleep(max(0, 11 + last["end"] - time.time()))
    free = shutil.disk_usage("/").free
    assert free >= 6 * 2**30
    event = dict(
        key=key,
        host=host,
        url=url,
        params=None if private else params,
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        free=free,
        bytes=0,
        retry_after=None,
    )
    try:
        with requests.get(
            url,
            params=params,
            headers={
                "User-Agent": "SnowRecon public land evidence (github.com/Horizon88/land-app)",
                **(headers or {}),
            },
            stream=True,
            timeout=16,
            allow_redirects=False,
        ) as r:
            event.update(status=r.status_code, retry_after=r.headers.get("Retry-After"))
            if r.status_code in (200, 206):
                raw = r.raw.read(8000000, decode_content=True)
                event["bytes"] = len(raw)
                if len(raw) < 8000000:
                    if not private:
                        (W / key).write_bytes(raw)
                    return raw
            elif r.is_redirect:
                print(key, r.headers["Location"][:120])
    except Exception as exc:
        event.update(status=type(exc).__name__)
    finally:
        event["end"] = time.time()
        with log.open("a") as f:
            f.write(json.dumps(event) + "\n")
        print(key, event["status"], event["bytes"], flush=True)


def photos():
    # Prior 403 on Peakbagger, SummitPost and USFS. Do not retry.
    name = "Mans Foot Mountain"
    get(
        "osm",
        "https://overpass-api.de/api/interpreter",
        {
            "data": "[out:json][timeout:12];nwr[natural=peak](around:10000,45.143647098383404,-110.90352731914459);out center;"
        },
    )
    for key, url, params in [
        ("usgs", "https://www.usgs.gov/search", {"keywords": name}),
        ("blm", "https://www.blm.gov/search", {"search_api_fulltext": name}),
        ("mt", "https://mt.gov/search/", {"q": name}),
        (
            "commons",
            "https://commons.wikimedia.org/w/api.php",
            dict(
                action="query",
                list="search",
                srsearch=name,
                srnamespace=6,
                format="json",
            ),
        ),
        (
            "geo",
            "https://commons.wikimedia.org/w/api.php",
            dict(
                action="query",
                list="geosearch",
                gscoord="45.1344614|-110.9213202",
                gsradius=3000,
                gsnamespace=6,
                format="json",
            ),
        ),
        (
            "flickr",
            "https://www.flickr.com/search/",
            dict(text=name, license="4,5,9,10"),
        ),
    ]:
        get(key, url, params)


if __name__ == "__main__":
    photos()


def layers():
    import desk
    from park import g, transform, ll, read

    services = read(D.parent / "snowrecon_us_broadwater115/evidence.json")["records"]
    broad = read(D.parent / "snowrecon_us_broadwater114/evidence.json")["desk"]
    urls = {
        k: services[k]["source"]
        for k in ["trust", "Withdrawals", "mining", "ROW", "Mining_Claims_Closed", "FS"]
    }
    urls["managed"] = broad["Managed Areas"]["url"]
    for k, url in urls.items():
        box = transform(ll, g.buffer(2700)).bounds
        if k not in ("trust", "managed"):
            pts = [x["end"] for x in read(D / "winter.json")["chain"]]
            box = (*box[:2], max(box[2], max(x for x, y in pts) + 0.001), box[3])
            box = (box[0], min(box[1], min(y for x, y in pts) - 0.001), *box[2:])
        get(
            k,
            url + "/query",
            dict(
                f="geojson",
                geometryType="esriGeometryEnvelope",
                geometry=",".join(map(str, box)),
                inSR=4326,
                outSR=4326,
                returnGeometry="true",
                where="1=1",
                outFields=(
                    "MA_TYPE,INSTTYPE,UNITTYPE,GAP_Sts,Des_Tp"
                    if k == "managed"
                    else "OBJECTID"
                ),
            ),
        )


def recheck():
    import desk
    from unittest.mock import patch

    def memory(k, url, args=None, cache=False):
        return get(k, url, args, private=True)

    with patch.object(desk, "get", memory), patch.object(desk, "D", W):
        desk.identity()
    for k, v in json.loads((D / "diligence.json").read_text())["sale"].items():
        if v["http"] == 200:
            get("sale_" + k, v["source"])


def front():
    from snowrecon_lidar_ept_path import MT
    from snowrecon_nv_mt_lidar_floor import MSLT

    bbox = json.loads((D / "front176.json").read_text())["params"]["bbox"]
    for k, url in [("projects", MT), ("inventory", MSLT)]:
        get(
            k,
            url + "/query",
            dict(
                f="geojson",
                geometry=bbox,
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                outSR=4326,
                returnGeometry="true",
                where="1=1",
                outFields="*",
            ),
        )
    get(
        "quad",
        "https://ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/Quads/46112g6.zip",
        headers={"Range": "bytes=-131072"},
    )


def follow():
    prior = {a["key"]: a for a in map(json.loads, log.read_text().splitlines())}
    a = prior["Withdrawals"]
    get(
        "classes",
        a["url"],
        dict(
            a["params"],
            outFields="OBJECTID,BLM_PROD,CSE_DISP",
            returnGeometry="false",
            f="json",
        ),
    )
    get("hall", "https://hallhall.com/montana/")
    get("swan", "https://www.swanlandco.com/properties/montana")
    get(
        "ngs",
        "https://geodesy.noaa.gov/api/nde/bounds",
        dict(minlat=46.81679, maxlat=46.83154, minlon=-112.68283, maxlon=-112.66201),
    )
    get("datasets", "https://tnmaccess.nationalmap.gov/api/v1/datasets")
    get(
        "oprindex",
        "https://prd-tnm.s3.amazonaws.com/",
        {
            "list-type": "2",
            "prefix": "StagedProducts/Elevation/OPR/Projects/MT_",
            "delimiter": "/",
        },
    )


def controls():
    v = json.loads((D / "front176.json").read_bytes())
    get(
        "opr",
        v["catalog"],
        dict(
            v["params"],
            datasets="Original Product Resolution (OPR) Digital Elevation Model (DEM)",
        ),
    )


def tenure():
    from park import sh, xy, transform, read, save
    from snowrecon_dd_mt import classify
    import desk

    roads = desk.roads(True)
    a = read(D / "diligence.json")["sources"]["cadastre"]
    raw = get(
        "classes_road",
        a["source"],
        dict(
            f="geojson",
            geometryType="esriGeometryEnvelope",
            geometry=",".join(
                map(str, sh.union_all([o for _, o in roads]).buffer(20).bounds)
            ),
            inSR=32612,
            outSR=4326,
            returnGeometry="true",
            outFields="OwnerName",
            where="1=1",
        ),
        private=True,
    )
    if not raw:
        return
    data = json.loads(raw)
    assert "features" in data and not data.get("exceededTransferLimit")
    grouped = {}
    for f in data["features"]:
        kind = classify(f["properties"].get("OwnerName") or "")
        grouped.setdefault(kind, []).append(
            transform(xy, sh.make_valid(sh.geometry.shape(f["geometry"])))
        )
    save(
        W / "tenure.json",
        {
            key: {
                kind: o.intersection(sh.union_all(parts)).length
                for kind, parts in grouped.items()
                if o.intersects(sh.union_all(parts))
            }
            for key, o in roads
        },
    )


def extra():
    prior = {a["key"]: a for a in map(json.loads, log.read_text().splitlines())}
    get(
        "mvum_index",
        "https://www.arcgis.com/sharing/rest/search",
        dict(f="json", q='"Custer Gallatin" "MVUM"', num=50),
    )
    get(
        "permit_index",
        "https://www.arcgis.com/sharing/rest/search",
        dict(
            f="json", q='"ski" "special use" "Montana" type:"Feature Service"', num=50
        ),
    )
    get(
        "exchange_index",
        "https://www.arcgis.com/sharing/rest/search",
        dict(f="json", q='"Custer Gallatin" "land exchange"', num=50),
    )
    get("opr2", prior["opr"]["url"], prior["opr"]["params"])


def exchange():
    from park import geo

    base = json.loads((W / "exchange_index").read_bytes())["results"][1]["url"]
    meta = json.loads(get("change_meta", base, {"f": "json"}))
    for item in meta["layers"]:
        if item.get("subLayerIds"):
            continue
        get(
            "change_" + str(item["id"]),
            base + "/" + str(item["id"]) + "/query",
            dict(
                f="json",
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                geometry=",".join(map(str, geo.bounds)),
                returnCountOnly="true",
                where="1=1",
                spatialRel="esriSpatialRelIntersects",
            ),
        )
