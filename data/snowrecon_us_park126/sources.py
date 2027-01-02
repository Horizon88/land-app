from park import *
import snowrecon_sale_title as st
from snowrecon_canopy109 import TCC
from urllib.parse import urlsplit
import requests, threading, collections, time
from concurrent.futures import ThreadPoolExecutor

locks = collections.defaultdict(threading.Lock)
lock = threading.Lock()
s = read(Path("data/snowrecon_us_mt163/sources.json"))


def get(k, url, args=None, cache=True):
    f = W / k
    if cache and f.exists():
        return f.read_bytes()
    host = urlsplit(url).hostname
    with locks[host]:
        log = list(map(json.loads, (D / "disk.jsonl").read_text().splitlines()))
        if any(
            x.get("host") == host and x.get("status") in [401, 403, 429, 499, 503]
            for x in log
        ):
            return None
        assert sum(x.get("bytes", 0) for x in log) < 800 * 2**20
        p.guard()
        event = dict(**p.desk.df(), kind=k, host=host, url=url, status="error", bytes=0)
        try:
            with requests.get(
                url,
                params=args,
                timeout=28,
                headers={
                    "User-Agent": "SnowRecon public site verification (github.com/Horizon88/land-app)"
                },
                stream=True,
            ) as resp:
                event["status"] = resp.status_code
                if resp.status_code != 200:
                    return None
                data = resp.raw.read(24 * 2**20, decode_content=True)
                event["bytes"] = len(data)
                if len(data) == 24 * 2**20:
                    return None
                if cache:
                    p.guard()
                    f.write_bytes(data)
                return data
        except Exception as exc:
            event["status"] = type(exc).__name__
        finally:
            with lock:
                p.log(**event)
            print(k, event["status"], event["bytes"], flush=True)


def args(radius, where="1=1", fields="*"):
    return dict(
        f="geojson",
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, transform(ll, g.buffer(radius)).bounds)),
        inSR=4326,
        outSR=4326,
        where=where,
        outFields=fields,
        returnGeometry="true",
    )


def batch(jobs):
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda a: get(*a), jobs))


def survey():
    jobs = []
    for k, u in [
        ("county", "https://www.parkcounty.org/"),
        ("planning", "https://www.parkcounty.org/Government-Departments/Planning/"),
        ("road", "https://www.parkcounty.org/Government-Departments/Road-Department/"),
        ("forecast", "https://api.avalanche.org/v2/public/products/map-layer"),
        (
            "gnis",
            "https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames/DomesticNames_MT_Text.zip",
        ),
        ("dnrc", st.DNRC + "?f=json"),
        ("snow", "https://www.mtavalanche.com/"),
        ("exchange", st.NOTICE),
        ("landwatch", "https://www.landwatch.com/montana-land-for-sale/park-county"),
        ("land", "https://www.land.com/Park-County-MT/all-land/"),
        (
            "realtor",
            "https://www.realtor.com/realestateandhomes-search/Park-County_MT/type-land",
        ),
        ("zillow", "https://www.zillow.com/park-county-mt/land/"),
        ("landsearch", "https://www.landsearch.com/properties/park-county-mt"),
    ]:
        jobs.append((k, u))
    for k, url in (
        [
            ("PAD", st.PAD),
            ("PLSS", st.PLSS),
            ("MLRS", st.MLRS),
            ("NEPA", st.FS),
            ("MTroads", s["overlays"]["MT_roads"]["url"]),
        ]
        + [(k, v["source"]) for k, v in s["roads"].items()]
        + [(k, v["url"]) for k, v in r["diligence"]["sources"].items()]
    ):
        par = args(
            4500 if k in s["roads"] or k == "MTroads" else 1200,
            "Category='Easement'" if k == "PAD" else "1=1",
            "OBJECTID" if k in ["NCED", "state", "mlr", "PAD"] else "*",
        )
        jobs.append((k, url + "/query", par))
    for k, term in [
        ("permit", '"ski areas" owner:USFSEnterprise'),
        ("special", '"Special Use" owner:USFSEnterprise'),
        ("OSV", '"Over Snow" forest service'),
        ("parkroads", '"Park County" Montana roads'),
        ("exchangeFS", '"Land Exchange" USFS'),
    ]:
        jobs.append(
            (
                k,
                "https://www.arcgis.com/sharing/rest/search",
                dict(f="json", num=50, q=term),
            )
        )
    x, y, X, Y = map(int, np.round(g.buffer(10).bounds))
    jobs.append(
        (
            "tree",
            TCC + "/exportImage",
            dict(
                bbox=",".join(map(str, [x, y, X, Y])),
                bboxSR=32612,
                imageSR=32612,
                size=f"{X-x},{Y-y}",
                format="tiff",
                pixelType="U8",
                interpolation="RSP_NearestNeighbor",
                time="1719792000000",
                renderingRule=json.dumps(dict(rasterFunction="None")),
                f="image",
            ),
        )
    )
    batch(jobs)


if __name__ == "__main__":
    survey()


def more():
    county = "https://www.parkcountymt.gov/Government-Departments/"
    v = read(D / "gnis.json")[0]
    x, y = v["point"]
    jobs = [
        ("subdivision", county + "Planning/Subdivisions/"),
        ("bridges", county + "Roads-Bridges/"),
        ("zoning", county + "Planning/Zoning-Applicaitons/"),
        ("forest", "https://www.fs.usda.gov/r01/custergallatin/permits"),
        ("edw", "https://data.fs.usda.gov/geodata/edw/datasets.php"),
        (
            "ski",
            "https://www.arcgis.com/sharing/rest/search",
            dict(f="json", q='"ski area" "permit" forest service', num=100),
        ),
        (
            "epqs",
            "https://epqs.nationalmap.gov/v1/json",
            dict(x=x, y=y, wkid=4326, units="Meters", includeDate="false"),
        ),
        (
            "osm",
            "https://overpass-api.de/api/interpreter",
            dict(data=f"[out:json];node(around:3500,{y},{x})[natural=peak];out;"),
        ),
        (
            "commons",
            "https://commons.wikimedia.org/w/api.php",
            dict(
                action="query",
                format="json",
                generator="search",
                gsrsearch='"Mans Foot Mountain" filetype:bitmap',
                gsrnamespace=6,
                gsrlimit=20,
                prop="imageinfo",
                iiprop="url|extmetadata",
            ),
        ),
        (
            "openverse",
            "https://api.openverse.org/v1/images/",
            {"q": '"Mans Foot Mountain"'},
        ),
        (
            "peakbagger",
            "https://www.peakbagger.com/search.aspx",
            dict(tid="R", ss="Mans Foot Mountain"),
        ),
        (
            "summitpost",
            "https://www.summitpost.org/object_list.php",
            dict(object_name_0="Mans Foot Mountain"),
        ),
        (
            "flickr",
            "https://www.flickr.com/search/",
            dict(text="Mans Foot Mountain", license="4,5,6,9,10"),
        ),
        ("historical", st.HIST + "/query", args(200, "1=1", st.CASE_FIELDS)),
        ("GLO", "https://glorecords.blm.gov/s/advanced-search"),
        ("hall", "https://hallhall.com/ranches-for-sale/montana/"),
        ("fay", "https://fayranches.com/ranches-for-sale/montana/"),
        ("swan", "https://www.swanlandco.com/properties/montana/"),
    ]
    jobs.extend(
        (k + "retry", s["roads"][k]["source"] + "/query", args(4500))
        for k in ("usfs", "mvum")
    )
    batch(jobs)
