"""Public-source availability checks. No account, challenge retries or registry cache."""

from collect import (
    WORK,
    CLOSE,
    EAST,
    sg,
    ROWS,
    BW,
    guarded,
    read,
    t,
    requests,
    ThreadPoolExecutor,
)
import hashlib, re
from bs4 import BeautifulSoup

EDW = "https://data.fs.usda.gov/geodata/edw/"
URLS = {
    "registry": "https://biz.sosmt.gov/search/business",
    "special": "https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_SpecialUses_01/MapServer?f=pjson",
    "catalog": EDW + "datasets.php",
    "mvum": EDW + "edw_resources/shp/S_USA.MVUMRoad.zip",
    "clerk": sg.CLERK,
    "county": sg.ROADS,
    "planning": sg.TOWN + "county-govt/planning/",
    "cadastral": t.DNRC + "?f=json",
    "trust": t.NOTICE,
    "county_zoning": sg.TOWN + "other-departments/planning/zoning/",
    "county_plats": sg.TOWN + "other-departments/planning/subdivisions/",
    "zone_map": "https://sgcountymt.speedstorecdn.com/2024/10/signed-zoning-map2023.pdf",
    "static_permits": EDW + "edw_resources/shp/S_USA.SpecialUses.zip",
    "permits_hub": "https://hub.arcgis.com/api/search/v1/collections/dataset/items?q=USFS%20recreation%20special%20uses",
    "mvum_catalog": "https://www.arcgis.com/sharing/rest/search?f=json&num=100&q=title%3A%22Motor%20Vehicle%20Use%20Map%22%20AND%20owner%3AUSFSEnterpriseContent",
    **{
        "glo-" + lot: CLOSE["title"]["glo"][lot]["url"]
        for lot in sorted(set(ROWS[TRIO]["lots"] + EAST))
    },
}
for lot in ROWS[BW]["lots"]:
    facts = read(WORK / BW)["lots"][lot]
    section = max(facts["survey"], key=lambda x: x["m2"])["section"]
    assert section.startswith("MT200080N0050E0-")
    URLS["glo-" + lot] = (
        CLOSE["title"]["glo"][EAST[0]]["url"]
        .replace("0020N", "0080N")
        .replace("0120E", "0050E")
        .replace("sections%3D08", "sections%3D" + section[-2:])
    )
URLS["bw_recorder"] = facts["recorder"]
for key, term in [
    ("plat", "Sweet Grass Montana subdivision"),
    ("zoning", "Sweet Grass Montana zoning"),
    ("permits", "USFS ski area special use permits"),
]:
    URLS[key] = (
        "https://www.arcgis.com/sharing/rest/search?f=json&num=100&q="
        + requests.utils.quote(term)
    )


def probe(key):
    path = WORK / (key + ".status")
    if path.exists():
        return
    u = URLS[key]
    info = dict(url=u)
    try:
        r = guarded(u, timeout=30)
        info["http"] = r.status_code
        if r.ok:
            if key == "cadastral":
                info["fields"] = [
                    x["name"]
                    for x in r.json()["fields"]
                    if any(
                        s in x["name"].lower()
                        for s in [
                            "sub",
                            "plat",
                            "zone",
                            "own",
                            "mail",
                            "city",
                            "zip",
                            "legal",
                        ]
                    )
                ]
            elif key in ("plat", "zoning", "permits"):
                info["hits"] = r.json()["total"]
                print(
                    key,
                    [
                        (v["id"], v["title"])
                        for v in r.json()["results"]
                        if "sweet" in v["title"].lower() or "ski" in v["title"].lower()
                    ][:6],
                    flush=True,
                )
            elif key == "mvum":
                info["sha256"] = hashlib.sha256(r.content).hexdigest()
                if r.content.startswith(b"PK"):
                    (WORK / "mvum.zip").write_bytes(r.content)
            elif key == "zone_map":
                info["pdf"] = r.content.startswith(b"%PDF")
            elif key in ("permits_hub", "mvum_catalog"):
                hits = r.json().get("features", r.json().get("results", []))
                info["hits"] = len(hits)
                print(
                    key,
                    [
                        (
                            x.get("id"),
                            x.get("title") or x.get("properties", {}).get("title"),
                        )
                        for x in hits
                    ][:8],
                )
            elif key == "special":
                print([x["name"] for x in r.json()["layers"]][:12])
            else:
                html = BeautifulSoup(r.content, "html.parser")
                if key in ("county_zoning", "county_plats"):
                    info["resort_terms"] = bool(
                        re.search(
                            "ski resort|ski club|ski area",
                            html.get_text(" ", strip=True),
                            re.I,
                        )
                    )
                    print(
                        key,
                        [
                            a["href"]
                            for a in html.select("a[href]")
                            if "map" in a.get_text().lower()
                        ][:5],
                    )
                if key == "registry":
                    info["challenge"] = bool(
                        re.search("captcha|access denied|security check", r.text, re.I)
                    )
                    info["form"] = bool(html.find("form"))
                    print(
                        "registry", str(html.title)[:90], len(html.get_text(strip=True))
                    )
                if key.startswith("glo-") and key.endswith(EAST[0]):
                    info["patent_in_response"] = "SER-25-2022-0004" in r.text
                if key in ("catalog", "county", "clerk", "planning"):
                    print(
                        key,
                        [
                            a["href"]
                            for a in html.select("a[href]")
                            if re.search(
                                "planning|zoning|subdivision|special.use|mvumroad|snow.plow",
                                a.get_text() + " " + a["href"],
                                re.I,
                            )
                        ][:10],
                    )
    except (ValueError, KeyError, requests.RequestException) as exc:
        info["error"] = type(exc).__name__
    t.save(path, info)
    print(key, info.get("http"), info.get("error"), flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(probe, URLS))
