"""Anonymous metadata only. One sequential queue per host, shared byte budget."""

import functools
import json
import operator
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

import requests

W = Path(".west/usac-scratch")
lock = threading.Lock()


def read(p):
    return json.loads(Path(p).read_bytes())


def save(p, v):
    Path(p).write_text(json.dumps(v, ensure_ascii=False, separators=(",", ":")) + "\n")


def free():
    return (
        int(
            subprocess.check_output(["df", "-k", "/"], text=True)
            .splitlines()[-1]
            .split()[3]
        )
        * 1024
    )


def marked():
    if (
        W.is_symlink()
        or W.parent.is_symlink()
        or not (W / ".lane-usac").is_file()
        or (W / ".lane-usac").is_symlink()
    ):
        raise ValueError("unmarked")


def history():
    return read(W / "log") if (W / "log").exists() else []


def get(key, url, params=None, limit=2000000):
    marked()
    host = urlsplit(url).hostname
    with lock:
        log = history()
        prior = [r for r in log if r["host"] == host]
        if (
            any(r["key"] == key for r in log)
            or sum(r["code"] == 429 for r in prior) >= 2
        ):
            return
    if prior:
        if any(r["code"] in [401, 403] for r in prior):
            return
        delay = prior[-1]["next"] - time.time()
        if delay > 120:
            return
        time.sleep(max(0, delay))
    with lock:
        log = history()
        f = free()
        if f < 6 * 2**30 or sum(r["bytes"] for r in log) + limit > 2**30:
            return
        t = time.time()
        row = {
            "key": key,
            "host": host,
            "epoch": t,
            "free": f,
            "code": "error",
            "bytes": limit,
            "next": t + 5.2,
        }
        idx = len(log)
        log.append(row)
        save(W / "log", log)
    try:
        with requests.get(
            url,
            params=params,
            headers={"User-Agent": "SnowRecon/1.0 (public geography research)"},
            timeout=15,
            allow_redirects=False,
            stream=True,
        ) as res:
            row["code"] = res.status_code
            if res.is_redirect and key.startswith("county-index"):
                row["redirect"] = res.headers["Location"]
            wait = res.headers.get("Retry-After")
            if wait:
                row["next"] = max(
                    row["next"],
                    time.time() + int(wait)
                    if wait.isdigit()
                    else parsedate_to_datetime(wait).timestamp(),
                )
            elif res.status_code == 429:
                row["next"] = time.time() + 60
            b = res.raw.read(limit, decode_content=True)
            row["bytes"] = len(b)
            if res.status_code == 200 and len(b) < limit:
                return b
    except (OSError, ValueError, requests.RequestException):
        row["code"] = "error"
    finally:
        with lock:
            log = history()
            log[idx] = row
            save(W / "log", log)


def photos(source):
    seen = set()
    for r in read("data/snowrecon_us_peaks118/peaks.json"):
        n = r["nearest"]
        i = n["gnis"]
        if i in seen or r["status"] == "photo_link" or "altered" in r["source_result"]:
            continue
        seen.add(i)
        key = source + "-" + i
        q = '"' + n["summit"] + '"'
        if source == "commons":
            b = get(
                key,
                "https://commons.wikimedia.org/w/api.php",
                {
                    "action": "query",
                    "format": "json",
                    "generator": "search",
                    "gsrsearch": q + " filetype:bitmap",
                    "gsrnamespace": 6,
                    "gsrlimit": 15,
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata",
                    "iiurlwidth": 500,
                },
            )
        elif source == "flickr":
            b = get(
                key,
                "https://api.openverse.org/v1/images/",
                {"q": q, "source": "flickr", "page_size": 20},
            )
        else:
            b = get(
                key,
                "https://images-api.nasa.gov/search",
                {"q": n["summit"] + " " + n["state"], "media_type": "image"},
            )
        if not b:
            continue
        try:
            d = json.loads(b)
        except ValueError:
            continue
        if "error" in d:
            d = {"error": d["error"]["code"]}
        save(W / key, d)


def photoid():
    b = get(
        "elk",
        "https://commons.wikimedia.org/w/api.php",
        {
            "action": "query",
            "format": "json",
            "pageids": "23442550",
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "iiurlwidth": 500,
        },
    )
    if b:
        save(W / "elk", json.loads(b))


def archives():
    photoid()
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(photos, ["commons", "flickr", "agency"]))


def utlots():
    groups = {
        i: k for i, k in enumerate(read("data/gate74d/reported.json")["rows"], 27)
    }
    groups.update(
        {
            20: "Cache|16-012-0001+16-012-0004",
            21: "Summit|CD-729+CD-738+CD-739",
            24: "Weber|230070012+230070013+230070039",
        }
    )
    return groups


def ut():
    from collections import defaultdict

    c = defaultdict(set)
    for k in utlots().values():
        county, ids = k.split("|")
        c[county].update(ids.split("+"))
    for county, lots in c.items():
        b = get(
            "SGID-" + county,
            "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_"
            + county.replace(" ", "")
            + "/FeatureServer/0/query",
            {
                "f": "geojson",
                "where": "PARCEL_ID IN ("
                + ",".join("'" + i + "'" for i in sorted(lots))
                + ")",
                "outFields": "PARCEL_ID",
                "outSR": 4326,
            },
        )
        if b:
            d = json.loads(b)
            save(
                W / ("ut-" + county),
                {
                    v["properties"]["PARCEL_ID"]: v["geometry"]
                    for v in d.get("features", [])
                },
            )


def rule():
    import re

    from bs4 import BeautifulSoup

    for key, url in [
        ("sg", "https://sgcountymt.gov/government-departments/county-govt/planning/"),
        ("adams", "https://www.co.adams.id.us/departments/planning-zoning"),
        ("gis", "https://www.co.adams.id.us/departments/assessor"),
        ("sos", "https://sosbiz.idaho.gov/search/business"),
        (
            "permits",
            "https://www.arcgis.com/sharing/rest/search?q=owner%3AUSFSEnterprise%20AND%20%22ski%22&num=100&f=json",
        ),
        (
            "mt",
            "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0?f=json",
        ),
        ("irs", "https://www.irs.gov/pub/irs-soi/eo_mt.csv"),
    ]:
        b = get(key, url, limit=12000000)
        if not b:
            continue
        if key == "mt":
            out = [v["name"] for v in json.loads(b).get("fields", [])]
        elif key == "permits":
            out = [(v["title"], v.get("url")) for v in json.loads(b).get("results", [])]
        elif key == "irs":
            import csv
            import io

            rows = list(csv.DictReader(io.StringIO(b.decode("latin1"))))
            out = [
                len(rows),
                sum(
                    bool(re.search(r"\bski\b|snowboard", v["NAME"], re.IGNORECASE))
                    for v in rows
                ),
            ]
        else:
            page = BeautifulSoup(b, "html.parser")
            out = [
                a["href"]
                for a in page.select("a[href]")
                if re.search(
                    "subdiv|ordinance|planning|zon[ie]|gis|plat", a.text, re.IGNORECASE
                )
            ]
        save(W / key, out)


def gnis(states="MT WY UT ID WA NV"):
    import csv
    import io
    import zipfile

    for state in states.split():
        b = get(
            "names-" + state,
            f"https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/DomesticNames/DomesticNames_{state}_Text.zip",
            limit=16000000,
        )
        if b:
            z = zipfile.ZipFile(io.BytesIO(b))
            rows = csv.DictReader(
                io.TextIOWrapper(
                    z.open(f"Text/DomesticNames_{state}.txt"), "utf-8-sig"
                ),
                delimiter="|",
            )
            save(
                W / ("gnis-" + state),
                [
                    [
                        r["feature_id"],
                        r["feature_name"],
                        float(r["prim_long_dec"]),
                        float(r["prim_lat_dec"]),
                    ]
                    for r in rows
                    if r["feature_class"] == "Summit"
                    and r["prim_lat_dec"]
                    and r["prim_long_dec"]
                ],
            )


def other():
    sites = read("docs/snowrecon_us/discretion-id/evidence.json")["sites"]
    for key, root, field, ids in [
        (
            "mtlots",
            "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0",
            "Geocode",
            read("docs/snowrecon_us/site93/park.json")["pair"].split("+")
            + functools.reduce(
                operator.iadd,
                [
                    read(f"docs/snowrecon_us/report-ready/ravalli/stop-{n}.json")[
                        "lots"
                    ]
                    for n in [51, 100]
                ],
                [],
            )
            + list(
                read("docs/snowrecon_us/sweetgrass-rule10/review.json")["layouts"][
                    "MT-4794AFC2C63919B1"
                ]["lots"]
            ),
        ),
        (
            "id-lots",
            "https://services7.arcgis.com/gqcDdwE7LMrYrEMJ/arcgis/rest/services/Parcels/FeatureServer/0",
            "PS_PAR_15",
            ["RP38N14E270010A", "RP36N14E110010A"],
        ),
        (
            "king",
            "https://services.arcgis.com/jsIt88o09Q0r1j8h/arcgis/rest/services/Current_Parcels/FeatureServer/0",
            "ORIG_PARCEL_ID",
            ["3022109001"],
        ),
        (
            "shoshone",
            "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Shoshone_County_Parcels/FeatureServer/0",
            "PV_ID",
            sites["Shoshone"]["lots"],
        ),
        (
            "benewah",
            "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Benewah_County_Parcels/FeatureServer/0",
            "Parcel",
            sites["Benewah"]["lots"],
        ),
        (
            "adamslots",
            "https://services1.arcgis.com/Qqv4dYPC8Vv8e3c3/ArcGIS/rest/services/D3_Parcels/FeatureServer/4",
            "PARCEL_ID",
            ["RP17N02E030800", "RP17N02E040001", "RP17N02E090001"],
        ),
        (
            "kc",
            "https://services1.arcgis.com/igNkUJZ7SGoMjDNi/arcgis/rest/services/ParcelsFull_KC/FeatureServer/7",
            "PIN",
            ["48N01E345800"],
        ),
    ]:
        b = get(
            key,
            root + "/query",
            {
                "where": field
                + " IN ("
                + ",".join("'" + v + "'" for v in sorted(set(ids)))
                + ")",
                "outFields": field
                + (",Subdivision,CertificateOfSurvey" if key == "mtlots" else ""),
                "outSR": 4326,
                "f": "geojson",
            },
        )
        if not b:
            continue
        d = json.loads(b)
        save(
            W / key,
            {v["properties"][field]: v["geometry"] for v in d.get("features", [])},
        )
        if key == "mtlots":
            save(
                W / "plat",
                [
                    [
                        bool(v["properties"][k])
                        for k in ["Subdivision", "CertificateOfSurvey"]
                    ]
                    for v in d.get("features", [])
                    if v["properties"][field].startswith("401117")
                ],
            )


def plans():
    from bs4 import BeautifulSoup

    for k, u in [
        (
            "planning",
            "https://sgcountymt.gov/government-departments/county-govt/planning",
        ),
        ("adamsGIS", "https://www.co.adams.id.us/department/assessor/gis-maps"),
        (
            "usfs",
            "https://www.arcgis.com/sharing/rest/search?f=json&num=100&q=%22special%20use%22%20AND%20%22ski%22%20AND%20boundary",
        ),
    ]:
        b = get(k, u)
        if not b:
            continue
        if k == "usfs":
            save(W / k, [(r["title"], r.get("url")) for r in json.loads(b)["results"]])
        else:
            save(
                W / k,
                sorted(
                    {
                        a["href"]
                        for a in BeautifulSoup(b, "html.parser").select("a[href]")
                        if any(
                            x in a.get_text().lower()
                            for x in ["subdivision", "plat", "zoning", "parcel", "map"]
                        )
                    }
                ),
            )


def mtids():
    pair = sorted(
        {
            i
            for k, x in read("data/snowrecon_us_queue111a/endpoints.json").items()
            if x.get("block") == "O19-A"
            for i in k.split("+")
        }
    )[-2:]
    return {
        4: read("docs/snowrecon_us/site93/park.json")["pair"].split("+"),
        23: pair,
        25: read("docs/snowrecon_us/report-ready/ravalli/stop-51.json")["lots"],
        26: read("docs/snowrecon_us/report-ready/ravalli/stop-100.json")["lots"],
        9: read("data/snowrecon_us_picks.json")[0]["lots"],
    }


def rest():
    import re

    for key, root, field, ids in [
        (
            "mtpar",
            "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0",
            "PARCELID",
            functools.reduce(operator.iadd, mtids().values(), []),
        ),
        (
            "koot",
            "https://services1.arcgis.com/igNkUJZ7SGoMjDNi/arcgis/rest/services/ParcelsFull_KC/FeatureServer/7",
            "PIN",
            ["48N01E345800", "47N01E033599", "47N01E041500", "48N01E338600"],
        ),
        (
            "nv-lots",
            read("docs/snowrecon_us/elko117/sources.json")[3]["url"],
            "APN",
            ["6510019", "006510019"],
        ),
    ]:
        b = get(
            key,
            root + "/query",
            {
                "where": field
                + " IN ("
                + ",".join("'" + v + "'" for v in sorted(set(ids)))
                + ")",
                "outFields": field
                + (
                    ",Subdivision,CertificateOfSurvey,OwnerName"
                    if key == "mtpar"
                    else ""
                ),
                "outSR": 4326,
                "f": "geojson",
            },
        )
        if not b:
            continue
        d = json.loads(b)
        save(
            W / key,
            {v["properties"][field]: v["geometry"] for v in d.get("features", [])},
        )
        if key == "mtpar":
            rows = [
                v["properties"]
                for v in d.get("features", [])
                if v["properties"][field] in mtids()[9]
            ]
            save(
                W / "plats",
                [
                    {
                        "subdivision": bool(v["Subdivision"]),
                        "cos": bool(v["CertificateOfSurvey"]),
                        "trigger": bool(
                            re.search(
                                r"\bski\b|resort|mountain club",
                                v["OwnerName"] or "",
                                re.IGNORECASE,
                            )
                        ),
                    }
                    for v in rows
                ],
            )
    for j, (title, url) in enumerate(read(W / "usfs")[:3]):
        b = get(
            "permit" + str(j),
            url + "/0/query",
            {"where": "1=1", "outFields": "OBJECTID", "outSR": 4326, "f": "geojson"},
        )
        if b:
            d = json.loads(b)
            save(
                W / ("permit" + str(j)),
                [r["geometry"] for r in d.get("features", []) if r.get("geometry")],
            )


def follow():
    for j, (title, url) in enumerate(read(W / "usfs")[:3]):
        b = get("layers" + str(j), url, {"f": "json"})
        if not b:
            continue
        for layer in json.loads(b).get("layers", [])[:2]:
            key = f"boundary-{j}-{layer['id']}"
            b = get(
                key,
                url + "/" + str(layer["id"]) + "/query",
                {"where": "1=1", "outFields": "*", "outSR": 4326, "f": "geojson"},
            )
            if b:
                d = json.loads(b)
                save(
                    W / key,
                    [r["geometry"] for r in d.get("features", []) if r.get("geometry")],
                )


def more():
    old = {v["nearest"]["gnis"] for v in read("data/snowrecon_us_peaks118/peaks.json")}
    for v in read(W / "origins").values():
        n = v["nearby"][0]
        i = n["gnis"]
        if i in old:
            continue
        old.add(i)
        for key, url, args in [
            (
                "epqs-" + i,
                "https://epqs.nationalmap.gov/v1/json",
                {
                    "x": n["point"][0],
                    "y": n["point"][1],
                    "units": "Meters",
                    "wkid": 4326,
                },
            ),
            (
                "commons-" + i,
                "https://commons.wikimedia.org/w/api.php",
                {
                    "action": "query",
                    "format": "json",
                    "generator": "search",
                    "gsrsearch": '"' + n["summit"] + '" filetype:bitmap',
                    "gsrnamespace": 6,
                    "gsrlimit": 15,
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata",
                    "iiurlwidth": 500,
                },
            ),
            (
                "agency-" + i,
                "https://images-api.nasa.gov/search",
                {"q": n["summit"] + " " + n["state"], "media_type": "image"},
            ),
        ]:
            b = get(key, url, args)
            if b:
                save(W / key, json.loads(b))


def secondary(host):
    from bs4 import BeautifulSoup

    for n in read(W / "searches"):
        i = n["gnis"]
        if i == "1588237":
            continue
        name = n["summit"]
        key = host + "-" + i
        url, args = {
            "summitpost": (
                "https://www.summitpost.org/object_list.php",
                {"object_name": name},
            ),
            "peakbagger": (
                "https://www.peakbagger.com/search.aspx",
                {"tid": 0, "ss": name},
            ),
            "nps": ("https://www.nps.gov/search/", {"query": name}),
            "commons": (
                "https://commons.wikimedia.org/w/api.php",
                {
                    "action": "query",
                    "format": "json",
                    "generator": "search",
                    "gsrsearch": '"' + name + '" filetype:bitmap',
                    "gsrnamespace": 6,
                    "gsrlimit": 15,
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata",
                    "iiurlwidth": 500,
                },
            ),
        }[host]
        b = get(key, url, args)
        if not b:
            if any(
                v["key"] == key and v["code"] in (401, 403, 429, "error")
                for v in history()
            ):
                break
            continue
        if host == "commons":
            save(W / key, json.loads(b))
            continue
        page = BeautifulSoup(b, "html.parser")
        save(
            W / key,
            [
                a.get("href", "")
                for a in page.select("a[href]")
                if name.lower() in a.get_text().lower()
            ][:20],
        )


def county():
    from urllib.parse import urljoin

    from bs4 import BeautifulSoup

    u = "https://sgcountymt.gov/government-departments/county-govt/planning/"
    for i in range(4):
        k = f"county-index-{i}"
        b = get(k, u)
        if b:
            save(
                W / "county-links",
                [
                    a["href"]
                    for a in BeautifulSoup(b, "html.parser").select("a[href]")
                    if any(
                        x in a.text.lower()
                        for x in ["subdivision", "planning", "zoning", "plat"]
                    )
                ],
            )
            break
        dest = history()[-1].get("redirect")
        if not dest:
            break
        u = urljoin(u, dest)
        if urlsplit(u).hostname not in ("www.sgcountymt.gov", "sgcountymt.gov"):
            break


def compare():
    import csv
    import io
    import re

    ids = mtids()[9]
    b = get(
        "cad-check",
        "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0/query",
        {
            "f": "json",
            "where": "PARCELID IN (" + ",".join("'" + x + "'" for x in ids) + ")",
            "outFields": "OwnerName,OwnerAddress1,OwnerCity,OwnerState,OwnerZipCode",
            "returnGeometry": "false",
        },
    )
    if not b:
        return
    rows = [x["attributes"] for x in json.loads(b)["features"]]

    def norm(s):
        return re.sub("[^A-Z0-9]", "", str(s or "").upper())

    def postal(r, keys):
        return tuple(
            norm(r.get(k))[:5] if "zip" in k.lower() else norm(r.get(k)) for k in keys
        )

    b = get(
        "eo-MT-comparison", "https://www.irs.gov/pub/irs-soi/eo_mt.csv", limit=12000000
    )
    if not b:
        return
    ski = [
        r
        for r in csv.DictReader(io.StringIO(b.decode("latin1")))
        if re.search(r"\bski\b|snowboard", r["NAME"], re.IGNORECASE)
    ]
    names = {norm(r["NAME"]) for r in ski}
    mail = {postal(r, ["STREET", "CITY", "STATE", "ZIP"]) for r in ski}
    result = []
    for v in rows:
        p = postal(v, ["OwnerAddress1", "OwnerCity", "OwnerState", "OwnerZipCode"])
        a = norm(v.get("OwnerName"))
        result.append(
            {
                "entity": a in names if a else None,
                "postal": p in mail if all(p) else None,
            }
        )
    save(W / "comparison", result)


def clean(p):
    import shutil

    marked()
    if (
        p.is_symlink()
        or W.resolve() not in p.resolve().parents
        or p.name == ".lane-usac"
    ):
        raise ValueError("outside owned scratch")
    if p.is_dir():
        shutil.rmtree(p)
    else:
        p.unlink()
