"""Free Park section searches and road evidence. Never retain personal fields."""

import snowrecon_dossier101 as d
from snowrecon_dossier101 import (
    r,
    US,
    ROOT,
    read,
    save,
    sh,
    transform,
    edge,
    DAY,
    BeautifulSoup,
    urljoin,
    re,
    io,
    sys,
)

D = US / "edge102"
W = ROOT / ".west/edge102"


def setup(stage):
    d.D = D
    d.W = W
    d.setup(stage)


def sections():
    setup("park")
    layers = read(US / "site93/park-title.json")["inputs"]
    ids = sorted(
        {
            g["classes"]["FRSTDIVID"]
            for i in d.pair
            for g in read(US / "site93/park-title.json")["lots"][i]["plss"]
        }
    )
    url = layers["plss"]["url"]
    data = r.data(
        "PLSS first divisions",
        url + "/query",
        dict(
            where="FRSTDIVID IN (" + ",".join(map(repr, ids)) + ")",
            outFields="FRSTDIVID",
            outSR=4326,
            geometryPrecision=9,
            f="geojson",
        ),
    )
    polys = {
        v["properties"]["FRSTDIVID"]: sh.make_valid(sh.geometry.shape(v["geometry"]))
        for v in data["features"]
    }
    assert sorted(polys) == ids
    extent = sh.union_all(list(polys.values())).bounds
    out = {}
    for key, url in [("historic", r.st.HIST), ("acquisition", r.st.MLRS)] + [
        (k, layers[k]["url"]) for k in ("row", "mining", "oil_gas", "geothermal")
    ]:
        cols = "CSE_DISP,CSE_TYPE_NR,CSE_NR,LEG_CSE_NR" + (
            ",PAT_NR" if key in ("historic", "acquisition") else ""
        )
        rows = r.spatial(key, url, cols, extent)
        if rows is None:
            rows = r.spatial(
                key + " published serial", url, "CSE_DISP,CSE_TYPE_NR,CSE_NR", extent
            )
        out[key] = dict(url=url, checked=DAY, sections={})
        for i, p in polys.items():
            hits = [] if rows is not None else None
            for g, z in rows or []:
                area = transform(edge.xy, g.intersection(p)).area
                if area:
                    hits.append(dict(**z, section_overlap_m2=area))
            out[key]["sections"][i] = hits
        print(
            key,
            [
                (i, len(v) if v != None else None)
                for i, v in out[key]["sections"].items()
            ],
            flush=True,
        )
        save(D / "sections.json", out)


def archive():
    setup("park")
    url = "https://parkcounty.granicus.com//ViewPublisher.php?view_id=1"
    soup = BeautifulSoup(r.get("Archive", url), "html.parser")
    urls = list(
        dict.fromkeys(
            urljoin(url, a["href"])
            for a in soup.select("a[href]")
            if "MinutesViewer.php?" in a["href"]
        )
    )
    previous = {x["url"] for x in read(US / "park101/park-requests.json")["requests"]}
    docs = [u for u in urls if u not in previous]
    save(W / "park/more", docs)
    print(len(docs), flush=True)
    links = d.links(
        "Petitions",
        d.county + "Government-Departments/Roads-Bridges/",
        "petition|plow|mill.creek|pray|snow",
    )
    print(links, flush=True)


import threading, requests, json, hashlib
from concurrent.futures import ThreadPoolExecutor

lock = threading.Lock()


def fetch(label, url, params=None, limit=32 * 2**20, method="GET"):
    for j in range(5):
        with lock:
            if any(
                x["http"] in (401, 403) and x["url"] == url for x in r.log["requests"]
            ):
                return
            row = dict(
                source=label,
                url=url,
                date=DAY,
                method=method,
                http=None,
                free_bytes=r.guard(),
                bytes=0,
            )
            if params:
                row["params_sha256"] = hashlib.sha256(
                    json.dumps(params, sort_keys=True).encode()
                ).hexdigest()
            r.log["requests"].append(row)
        try:
            with requests.request(
                method,
                url,
                **({"data": params} if method == "POST" else {"params": params}),
                timeout=100,
                stream=True,
                allow_redirects=False
            ) as res:
                row["http"] = res.status_code
                if res.is_redirect:
                    url = urljoin(url, res.headers["Location"])
                    if not url.startswith("https://") or "login" in url.lower():
                        return
                    params = None
                    continue
                if not res.ok:
                    return
                buf = bytearray()
                for piece in res.iter_content(65536):
                    with lock:
                        if r.log["reserved"] + len(piece) > r.budget:
                            raise RuntimeError("meter")
                        r.log["reserved"] += len(piece)
                        row["bytes"] += len(piece)
                    if row["bytes"] > limit:
                        row["truncated"] = True
                        return
                    buf.extend(piece)
                return bytes(buf)
        except requests.RequestException as e:
            row["error"] = type(e).__name__
            return
        finally:
            with lock:
                save(r.LOG, r.log)


def minutes():
    import pypdf

    setup("park")
    urls = read(W / "park/more")

    def check(url):
        raw = fetch("Minutes", url)
        x = dict(url=url, status="unavailable")
        if not raw:
            return x
        if raw.startswith(b"%PDF"):
            try:
                body = " ".join(
                    p.extract_text() or ""
                    for p in pypdf.PdfReader(io.BytesIO(raw)).pages
                )
            except Exception:
                return dict(x, status="unreadable")
            x["status"] = "PDF"
        else:
            body = BeautifulSoup(raw, "html.parser").get_text(" ")
            x["status"] = "HTML"
        text = " ".join(body.lower().split())
        terms = re.findall(r"\b(?:mill\s*cr(?:eek|k)?|pray)\b", text)
        if terms:
            (W / "park" / hashlib.sha256(url.encode()).hexdigest()).write_text(text)
        x.update(
            characters=len(text),
            hits=len(terms),
            winter=len(
                re.findall(r"plow|snow removal|winter maintenance|road petition", text)
            ),
        )
        return x

    with ThreadPoolExecutor(5) as pool:
        results = list(pool.map(check, urls[:60] + urls[60::24]))
    save(D / "minutes.json", results)
    print(len(results), sum(x.get("hits", 0) > 0 for x in results))


def clean():
    setup("park")
    d.clean("park")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
