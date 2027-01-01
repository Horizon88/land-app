"""Read-only public checks. Persist only class-level evidence and request outcomes."""

from datetime import date
from pathlib import Path
import json, sys, subprocess, requests, hashlib
from urllib.parse import urljoin, urlsplit
from bs4 import BeautifulSoup
import snowrecon_sweet_grass_close as c
import snowrecon_sale_title as st
from snowrecon_refresh93 import sale
from snowrecon_site93 import (
    sh,
    transform,
    edge,
    n,
    US,
    ROOT,
    read,
    save,
    grass,
    pair,
    idaho,
)
from snowrecon_easement_labels import ce, label

OUT = US / "sweetgrass-result"
OUT.mkdir(exist_ok=True)
LOG = OUT / "requests.json"
DAY = str(date.today())
budget = 2**31
log = (
    read(LOG)
    if LOG.exists()
    else dict(requests=[], reserved=0, limit=budget, guard=6 * 2**30)
)
plots = {
    i: sh.geometry.shape(c.D["lots"][k]["geometry"])
    for k, i in c.sg.IDS.items()
    if i in grass
}
trio = c.CORE
geom = sh.union_all(list(plots.values()))


def guard():
    free = (
        int(
            subprocess.check_output(["df", "-k", str(ROOT)]).splitlines()[-1].split()[3]
        )
        * 1024
    )
    if free < log["guard"]:
        raise RuntimeError("disk below 6 GiB")
    return free


def get(key, url, params=None, limit=8 * 2**20):
    for _ in range(5):
        request = requests.Request("GET", url, params=params).prepare()
        row = dict(
            source=key,
            url=request.url,
            method="GET",
            date=DAY,
            free_bytes=guard(),
            http=None,
        )
        log["requests"].append(row)
        try:
            with requests.get(
                url, params=params, stream=True, allow_redirects=False, timeout=20
            ) as r:
                row["http"] = r.status_code
                print(key, r.status_code, flush=True)
                if r.is_redirect:
                    url = urljoin(url, r.headers["Location"])
                    if (
                        "login" in url.lower()
                        or "signin" in url.lower()
                        or not url.startswith("https://")
                    ):
                        return
                    params = None
                    continue
                if r.status_code != 200:
                    return
                body = bytearray()
                for chunk in r.iter_content(65536):
                    if log["reserved"] + 65536 > budget:
                        raise RuntimeError("transfer budget")
                    log["reserved"] += 65536
                    body.extend(chunk)
                    if len(body) > limit:
                        row["truncated"] = True
                        return
                row["bytes"] = len(body)
                return bytes(body)
        except requests.RequestException as e:
            row["error"] = type(e).__name__
            print(key, row["error"], flush=True)
            return
        finally:
            save(LOG, log)


def data(key, url, params):
    body = get(key, url, params)
    if body:
        d = json.loads(body)
        if "error" in d:
            print(key, d["error"].get("code"), flush=True)
            log["requests"][-1]["service_error"] = d["error"].get("code")
            save(LOG, log)
            return
        return d


def spatial(key, url, cols, bounds, where="1=1"):
    d = data(
        key,
        url + "/query",
        dict(
            f="geojson",
            geometry=",".join(map(str, bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            outSR=4326,
            spatialRel="esriSpatialRelIntersects",
            outFields=cols,
            where=where,
            returnGeometry="true",
            geometryPrecision=9,
        ),
    )
    if d is None:
        return None
    assert not d.get("exceededTransferLimit") and not d.get("properties", {}).get(
        "exceededTransferLimit"
    )
    print(key, len(d["features"]), flush=True)
    return [
        (sh.make_valid(sh.geometry.shape(f["geometry"])), f["properties"])
        for f in d["features"]
        if f["geometry"]
    ]


def page(key, url):
    body = get(key, url)
    if not body:
        return
    soup = BeautifulSoup(body, "html.parser")
    text = " ".join(soup.stripped_strings)
    print(
        key,
        len(text),
        [
            w
            for w in (
                "SER-25-2022-0004",
                "reservation",
                "cabin",
                "1.03",
                "exchange",
                "seasonal",
                "plow",
                "login",
            )
            if w.lower() in text.lower()
        ],
        flush=True,
    )
    return soup


def patent():
    doc = c.route.read(c.OUT)["title"]["glo"]["40111708101010000"]["rows"][0]
    page(
        "GLO accession",
        "https://glorecords.blm.gov/details/patent/default.aspx?accession="
        + doc["accession"],
    )
    page("GLO document", doc["url"])
    page("MLRS public records", "https://mlrs.blm.gov/s/research-map")
    out = dict(section_record=doc, case_layers={})
    for key, url in [("MLRS acquisitions", st.MLRS), ("MLRS historic sales", st.HIST)]:
        hits = spatial(key, url, "BLM_PROD,CSE_DISP,CSE_TYPE_NR,PAT_NR", geom.bounds)
        if hits is not None:
            out["case_layers"][key] = [
                dict(
                    product=x["BLM_PROD"],
                    disposition=x["CSE_DISP"],
                    type_code=x["CSE_TYPE_NR"],
                    accession_match=x.get("PAT_NR")
                    in [doc["accession"], doc["accession"][4:]],
                    lots=[i for i, p in plots.items() if p.intersection(g).area > 0],
                )
                for g, x in hits
            ]
    out["notices"] = []
    for term in [
        '"South Crazy Mountains"',
        '"Custer Gallatin" "land exchange"',
        '"Crazy Mountains" "exchange"',
    ]:
        d = data(
            "Federal Register",
            "https://www.federalregister.gov/api/v1/documents.json",
            {"conditions[term]": term, "per_page": 100},
        )
        if d:
            print(
                term,
                d["count"],
                [r["title"][:105] for r in d.get("results", [])][:15],
                flush=True,
            )
            out["notices"].append(
                dict(
                    query=term,
                    count=d["count"],
                    documents=[x["document_number"] for x in d.get("results", [])],
                )
            )
    save(OUT / "patent.json", out)
    page("USFS 56687", "https://www.fs.usda.gov/project/?project=56687")
    page(
        "USFS public project archive",
        "https://www.fs.usda.gov/sopa/forest-level.php?110111",
    )
    page(
        "Montana exchange records",
        "https://dnrc.mt.gov/TrustLand/land-transactions-easements/land-exchanges",
    )
    page("County roads", c.ROADS)
    get("MVUM static", read(US / "site93/static.json")["url"], limit=512 * 2**20)


def other():
    # Search independent public document collections for the project references.
    for name, host in [
        ("Montana Free Press", "montanafreepress.org"),
        ("Wild Montana", "wildmontana.org"),
        ("Greater Yellowstone Coalition", "greateryellowstone.org"),
    ]:
        body = get(
            name,
            "https://" + host + "/wp-json/wp/v2/search",
            dict(search="Crazy Mountains", per_page=50),
        )
        if not body or not body.lstrip().startswith(b"["):
            continue
        for item in json.loads(body):
            if "crazy" in item["title"].lower() and "mountain" in item["title"].lower():
                print(item["url"], flush=True)
                soup = page(name + " article", item["url"])
                if soup:
                    print(
                        [
                            a.get("href", "")
                            for a in soup.select("a")
                            if any(
                                t in a.get("href", "").lower()
                                for t in [".pdf", "56687"]
                            )
                        ][:15],
                        flush=True,
                    )
    d = data(
        "Public GIS catalog",
        "https://www.arcgis.com/sharing/rest/search",
        dict(q='"South Crazy Mountains" AND "exchange"', num=50, f="json"),
    )
    if d:
        print([(x["title"], x["id"]) for x in d["results"]], flush=True)


def easements():
    layers = {}
    for k, (url, fields) in dict(
        NCED=ce_source(), MT=c.maps()["mtlegacy"], PAD=c.maps()["pad"]
    ).items():
        rows = spatial(
            k, url, fields, geom.bounds, "Category='Easement'" if k == "PAD" else "1=1"
        )
        if rows is None:
            continue
        features = [
            (c.sg.projected(sh.geometry.mapping(g)), attrs) for g, attrs in rows
        ]
        if k == "PAD":
            print([(x.get("Des_Tp"), x.get("EHoldTyp")) for g, x in features])
        layers[k] = features
    polys = {i: c.sg.projected(sh.geometry.mapping(p)) for i, p in plots.items()}
    polys["trio"] = c.FOOT
    polys["base-east"] = sh.union_all([c.PLOTS["base"], c.PLOTS["east"]])
    out = {}
    for i, p in polys.items():
        scores = {}
        for k, features in layers.items():
            hits = [
                (p.intersection(g), a)
                for g, a in features
                if p.intersection(g).area > 0
            ]
            area = sh.union_all([g for g, a in hits]).area
            scores[k] = dict(
                pct=100 * area / p.area,
                area_m2=area,
                holder_class=next(
                    (a.get("EHoldTyp") or a.get("eholdtype") for g, a in hits),
                    "unknown",
                ),
                classes=[a.get("Des_Tp") for g, a in hits],
            )
        out[i] = label(scores, len(scores) == 3)
    save(OUT / "easements.json", out)


def ce_source():
    return ce.NCED, "eholdtype"


def roads():
    bounds = transform(
        c.sg.co.mt.inverse, sh.union_all([c.FOOT, *c.lines()]).envelope.buffer(400)
    ).bounds
    current = {}
    for k in ["MDT", "plow", "on", "off", "county", "plss", "dnrc"]:
        url, fields = c.maps()[k]
        rows = spatial(k, url, fields, bounds)
        if rows is None:
            continue
        current[k] = [(c.sg.projected(sh.geometry.mapping(g)), a) for g, a in rows]
    assert not current["plow"]
    result = c.route_segments(current)
    for seg in result["segments"]:
        seg.pop("mlrs", None)
        seg["inventory"] = {
            k: {
                i: x
                for i, x in v.items()
                if i in ["SEASONAL", "STATE_MNT", "Road_Class", "CC_LOS_ID"]
            }
            for k, v in seg["inventory"].items()
        }
        verified = (
            seg["winter"] == "plowed"
            and seg["inventory"]["MDT"]["CC_LOS_ID"] == 4
            and seg["inventory"]["on"]["STATE_MNT"] == "Yes"
        )
        seg["winter"] = "winter_maintained" if verified else "unknown"
    result["verified_m"] = sum(
        x["length_m"] for x in result["segments"] if x["winter"] == "winter_maintained"
    )
    save(OUT / "winter.json", result)


def listings():
    rows = sale(plots)
    assert not any(any(x["within250_m"].values()) for x in rows)
    save(
        OUT / "sale.json",
        dict(
            checked=DAY,
            radius_m=250,
            status="not_listed_in_checked_sources",
            availability="unknown",
            sources=rows,
        ),
    )


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
