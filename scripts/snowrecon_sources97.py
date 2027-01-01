"""Public-source supplement. Only class information and request outcomes leave memory."""

import sys, re
from urllib.parse import urljoin
import snowrecon_result95 as r
from bs4 import BeautifulSoup

r.LOG = r.OUT / "sources97.json"
r.log = (
    r.read(r.LOG)
    if r.LOG.exists()
    else dict(requests=[], reserved=0, limit=r.budget, guard=6 * 2**30)
)
county = "https://sgcountymt.gov/"


def links(key, url, pattern):
    raw = r.get(key, url)
    if not raw:
        return []
    doc = BeautifulSoup(raw, "html.parser")
    hits = list(
        dict.fromkeys(
            urljoin(url, a["href"])
            for a in doc.select("a[href]")
            if re.search(pattern, a.get_text() + " " + a["href"], re.I)
            and urljoin(url, a["href"]).startswith("https://")
        )
    )
    print(len(hits), "public links", flush=True)
    return hits


def discover():
    links("County inventory", r.c.ROADS, "map|commission|minutes|road|agenda")
    for k in ("county", "on", "off"):
        d = r.data(k + " schema", r.c.maps()[k][0], {"f": "json"})
        if d:
            print([x["name"] for x in d.get("fields", [])], flush=True)
    links(
        "Custer Gallatin maps",
        "https://www.fs.usda.gov/r01/custergallatin/maps-guides",
        "mvum|motor.vehicle|crazy",
    )
    links(
        "BLM Montana records",
        "https://www.blm.gov/programs/lands-and-realty/land-tenure/land-records/montana-dakotas",
        "plat|status|record",
    )
    for k, url in [
        (
            "GovInfo exchange",
            "https://www.govinfo.gov/app/search/%7B%22query%22%3A%22%5C%22Crazy%20Mountains%5C%22%20exchange%22%7D",
        ),
        (
            "Congress exchange",
            "https://www.congress.gov/search?q=%7B%22search%22%3A%22Crazy%20Mountains%20land%20exchange%22%7D",
        ),
        ("MLRS case search", "https://mlrs.blm.gov/s/research-map"),
        (
            "Montana digital collections",
            "https://mtmemory.org/nodes/browse/?keywords=Crazy%20Mountains%20exchange",
        ),
        ("State Library catalog", "https://geoinfo.msl.mt.gov/"),
        ("USFS archive mirror", "https://www.fs.usda.gov/Internet/FSE_DOCUMENTS/"),
    ]:
        r.page(k, url)


agenda = (
    county + "government-departments/county-govt/county-commissioners/agendaminutes/"
)


def inventory():
    links("Board records", agenda, r"\.pdf|agenda|minute")
    links(
        "County maps",
        county + "government-departments/other-departments/planning/maps/",
        "road|pdf",
    )
    bounds = r.transform(
        r.c.sg.co.mt.inverse,
        r.sh.union_all([r.c.FOOT, *r.c.lines()]).envelope.buffer(400),
    ).bounds
    current = {}
    for k in ["MDT", "plow", "on", "off", "county", "plss", "dnrc"]:
        url, fields = r.c.maps()[k]
        if k == "county":
            fields += ",FullRoadName"
        if k in ("on", "off"):
            fields += ",MAINT_SECT,STATE_RESP,ROUTE_NAME"
        rows = r.spatial(k, url, fields, bounds)
        assert rows is not None
        current[k] = [(r.c.sg.projected(r.sh.geometry.mapping(g)), a) for g, a in rows]
    assert not current["plow"]
    result = r.c.route_segments(current)
    for seg in result["segments"]:
        seg.pop("mlrs", None)
        seg["inventory"] = {
            k: {
                i: x
                for i, x in v.items()
                if i
                in [
                    "STATE_MNT",
                    "STATE_RESP",
                    "MAINT_SECT",
                    "SEASONAL",
                    "Road_Class",
                    "CC_LOS_ID",
                ]
            }
            for k, v in seg["inventory"].items()
        }
        seg["winter"] = classify(seg)
    result["verified_m"] = sum(
        x["length_m"] for x in result["segments"] if x["winter"] == "winter_maintained"
    )
    r.save(r.OUT / "approach97.json", result)


def classify(seg):
    inv = seg["inventory"]
    if (
        seg["jurisdiction"] == "state highway"
        and inv.get("on", {}).get("STATE_MNT") == "Yes"
    ):
        return (
            "winter_maintained"
            if inv.get("MDT", {}).get("CC_LOS_ID") == 4
            else "maintained_no_winter_evidence"
        )
    return "unknown"


def more():
    links(
        "BLM land records",
        "https://www.blm.gov/services/land-records",
        "montana|master title|plat",
    )
    links("BLM Montana Dakotas", "https://www.blm.gov/montana-dakotas", "records|plat")
    r.page(
        "GovInfo E6-11125",
        "https://www.govinfo.gov/content/pkg/FR-2006-07-14/html/E6-11125.htm",
    )
    r.page(
        "GovInfo exchange authority",
        "https://www.govinfo.gov/content/pkg/USCODE-2023-title16/html/USCODE-2023-title16-chap2-subchapI-sec485.htm",
    )
    r.page(
        "State Library search",
        "https://mslservices.mt.gov/Geographic_Information/Data/DataList/datalist_Details.aspx?did=4",
    )
    r.get(
        "FSGeodata MVUM", r.read(r.US / "site93/static.json")["url"], limit=512 * 2**20
    )


def catalogs():
    for term in [
        '"Master Title Plats"',
        '"MVUM" AND owner:USFSEnterprise',
        '"Montana" AND "Land Status"',
    ]:
        r.data(
            "Federal GIS catalog",
            "https://www.arcgis.com/sharing/rest/search",
            dict(q=term, num=50, f="json"),
        )
    for service in ("mtarcgis", "arcgis"):
        links(
            "BLM public catalog",
            f"https://gis.blm.gov/{service}/rest/services",
            "record|land|title|cadastral",
        )
    for suffix in ("", "/Lands", "/Cadastral"):
        r.data(
            "BLM MT land status",
            "https://gis.blm.gov/mtarcgis/rest/services" + suffix,
            {"f": "json"},
        )


def minutes():
    import io, pypdf

    urls = links("Board PDF index", agenda, r"\.pdf")
    docs = [
        u
        for u in urls
        if "speedstorecdn.com/" in u
        and re.search(r"/202[456]/", u)
        and u.lower().endswith(".pdf")
    ]
    print("archive PDFs", len(docs), flush=True)
    results = []
    for url in dict.fromkeys(
        docs[:12]
        + [u for u in docs if re.search("minute|signed|regular|special", u, re.I)][:14]
        + docs[::15]
    ):
        raw = r.get("Board PDF", url)
        if not raw:
            continue
        try:
            text = " ".join(
                " ".join(
                    p.extract_text() or ""
                    for p in pypdf.PdfReader(io.BytesIO(raw)).pages
                ).split()
            ).lower()
        except Exception:
            text = ""
        flags = {
            k: len(re.findall(v, text))
            for k, v in dict(
                swamp=r"swamp\s*(?:cr|ck)",
                highway=r"(?:hwy|highway|us)\s*191",
                winter=r"plow|snow removal",
                action=r"petition|abandon|maintenance",
            ).items()
        }
        results.append(dict(url=url, characters=len(text), hits=flags))
        print(flags, flush=True)
        r.save(r.OUT / "minutes97.json", results)


def alt():
    for term in [
        "Montana Master Title Plats",
        "Custer Gallatin MVUM",
        "South Crazy Mountains Land Exchange",
    ]:
        d = r.data(
            "Public map index",
            "https://www.arcgis.com/sharing/rest/search",
            dict(q=term, num=40, f="json"),
        )
        if d:
            print(
                [
                    (x["title"], x.get("url"))
                    for x in d["results"]
                    if re.search("plat|mvum|motor vehicle|exchange", x["title"], re.I)
                ][:5],
                flush=True,
            )
    r.save(r.OUT / "availability97.json", dict(checked=r.DAY, sources=r.sale(r.plots)))


def scans():
    import subprocess, json

    records = r.read(r.OUT / "minutes97.json")
    capped = {
        x["url"]
        for x in r.log["requests"]
        if x["source"] == "Board PDF" and x.get("truncated")
    }
    records.extend(
        dict(url=url, characters=0, hits=dict(swamp=0, highway=0, winter=0, action=0))
        for url in sorted(capped - {x["url"] for x in records})
    )
    for x in records:
        if x["characters"]:
            continue
        raw = r.get("Board scan OCR", x["url"], limit=48 * 2**20)
        if not raw:
            continue
        res = subprocess.run(["/tmp/sgocr97"], input=raw, stdout=subprocess.PIPE)
        if not res.returncode:
            counts = json.loads(res.stdout)
            x.update(ocr=True, characters=counts[-1], hits=dict(zip(x["hits"], counts)))
            print(counts, flush=True)
            r.save(r.OUT / "minutes97.json", records)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
