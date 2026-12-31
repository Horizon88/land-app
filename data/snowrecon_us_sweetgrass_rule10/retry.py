"""Availability receipts only. Discard page content and any registry data."""

import json, time
from urllib.parse import quote

from collect import WORK, OUT, guarded, requests, ThreadPoolExecutor, t, read

BASE = "https://data.fs.usda.gov/geodata/edw/"
SOURCES = {
    "search": "https://biz.sosmt.gov/search/business",
    "business": "https://sosmt.gov/business/",
    "data": "https://sosmt.gov/business/business-data/",
    "state_catalog": "https://data.mt.gov/Datasets",
    "state_library": "https://geoinfo.msl.mt.gov/",
    "clearinghouse": "https://data-usfs.hub.arcgis.com/api/search/v1/collections/dataset/items?q=special%20uses",
    "fs_geodata": "https://geodata.fs.usda.gov/geodata/edw/datasets.php",
    "usda": "https://data.usda.gov/api/3/action/package_search?q=ski%20area",
    "downloads": "https://data.mt.gov/",
    "service": "https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_SpecialUses_01/MapServer?f=pjson",
    "service_directory": "https://apps.fs.usda.gov/arcx/rest/services/EDW?f=pjson",
    "catalog": BASE + "datasets.php",
    "alternate": "https://www.fs.usda.gov/geodata/edw/datasets.php",
    "archive": BASE + "edw_resources/shp/S_USA.SpecialUses.zip",
    "geodatabase": BASE + "edw_resources/fcdb/S_USA.SpecialUses.gdb.zip",
    "federal": "https://catalog.data.gov/api/3/action/package_search?q=forest%20service%20ski%20area%20permits",
    "whitefish": "https://skiwhitefish.com/privacy-policy/",
}
for key, q in [
    ("mt", "Montana business entities secretary of state"),
    ("ski", "owner:USFSEnterpriseContent AND ski"),
    ("special", 'owner:USFSEnterpriseContent AND "special use"'),
    ("boundaries", '"ski area" AND Montana AND type:"Feature Service"'),
]:
    SOURCES[key] = (
        "https://www.arcgis.com/sharing/rest/search?f=json&num=100&q=" + quote(q)
    )


def probe(item):
    key, url = item
    file = WORK / (key + ".receipt")
    if file.exists():
        return
    attempts = []
    for delay in (0, 2, 6):
        time.sleep(delay)
        try:
            r = guarded(
                url,
                timeout=14,
                headers={"Range": "bytes=0-65535"} if url.endswith(".zip") else {},
            )
            attempts.append(r.status_code)
            if r.status_code not in (500, 502, 503, 504, 522, 524):
                break
        except requests.exceptions.SSLError:
            attempts.append("SSLError")
            break
        except requests.RequestException as ex:
            attempts.append(type(ex).__name__)
    file.write_text(json.dumps(dict(url=url, attempts=attempts)))
    print(key, attempts, flush=True)


def publish():
    from publish import verdict

    report = read(OUT / "review.json")
    screen = read(WORK / "screen")
    lots = screen.pop("lots")
    assert screen["sha256"] == report["osm"]["sha256"]
    assert set(lots) == {
        k for layout in report["layouts"].values() for k in layout["lots"]
    }
    for layout in report["layouts"].values():
        for lot, rec in layout["lots"].items():
            rec["rule10"] = lots[lot]
        layout["rule10"] = verdict([rec["rule10"] for rec in layout["lots"].values()])
    report["osm"] = screen
    t.save(OUT / "review.json", report)
    t.save(
        OUT / "retry.json",
        dict(
            date="2026-12-31",
            delay_seconds=[0, 2, 6],
            timeout_seconds=14,
            sources={k: read(WORK / (k + ".receipt")) for k in SOURCES},
        ),
    )


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(probe, SOURCES.items()))
    publish()
