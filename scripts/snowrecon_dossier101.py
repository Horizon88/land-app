"""Metered public evidence for Park and Carbon. No registration or contact."""

import sys, re, json, io, shutil
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import snowrecon_result95 as r
from snowrecon_result95 import (
    US,
    ROOT,
    read,
    save,
    sh,
    transform,
    edge,
    pair,
    idaho,
    DAY,
)

D = US / "park101"
W = ROOT / ".west/park101"
old = US / "site93"


def setup(stage):
    D.mkdir(exist_ok=True)
    (W / stage).mkdir(parents=True, exist_ok=True)
    r.LOG = D / (stage + "-requests.json")
    r.budget = 2**30
    r.log = (
        read(r.LOG)
        if r.LOG.exists()
        else dict(requests=[], reserved=0, limit=r.budget, guard=6 * 2**30)
    )


def clean(stage):
    setup(stage)
    before = r.guard()
    shutil.rmtree(W / stage)
    save(
        D / (stage + "-disk.json"),
        dict(before=before, after=r.guard(), removed=not (W / stage).exists()),
    )


def links(label, url, pattern):
    raw = r.get(label, url)
    if raw:
        soup = BeautifulSoup(raw, "html.parser")
        urls = list(
            dict.fromkeys(
                urljoin(url, a["href"])
                for a in soup.select("a[href]")
                if re.search(pattern, a["href"] + " " + a.get_text(), re.I)
                and urljoin(url, a["href"]).startswith("https://")
            )
        )
        print(label, urls[:25], flush=True)
        return urls
    return []


county = "https://www.parkcountymt.gov/"
fs = "https://www.fs.usda.gov/r01/custergallatin/maps-guides"


def discover():
    setup("park")
    links("County", county, "commission|road|record|minutes")
    links("Forest", fs, "motor vehicle|mvum|travel|motor-use")
    links("MLRS", "https://mlrs.blm.gov/s/research-map", "case|research")
    for term in [
        '"Gallatin" "land exchange" "Park County"',
        '"T. 5 S." "R. 9 E." "Montana" "exchange"',
    ]:
        d = r.data(
            "Federal Register",
            "https://www.federalregister.gov/api/v1/documents.json",
            {"conditions[term]": term, "per_page": 100},
        )
        if d:
            print(
                term,
                d["count"],
                [
                    (x["document_number"], x["publication_date"], x["title"][:65])
                    for x in d.get("results", [])
                ][:20],
                flush=True,
            )
            save(W / "park" / str(len(term)), d)


def catalog():
    setup("park")
    for tag, url in [
        ("Oil cases", read(old / "park-title.json")["inputs"]["oil_gas"]["url"]),
        ("sales", r.st.HIST),
    ]:
        d = r.data(tag, url, dict(f="json"))
        if d:
            print([x["name"] for x in d["fields"]], flush=True)
    for term in ["BLM Montana patents", "Montana land patents GLO"]:
        d = r.data(
            "Patent catalog",
            "https://www.arcgis.com/sharing/rest/search",
            dict(q=term, f="json", num=50),
        )
        if d:
            print(
                [(x["title"], x.get("url")) for x in d["results"] if x.get("url")][:10],
                flush=True,
            )


def roads():
    setup("park")
    for name, suffix in [
        ("Recorder", "Clerk-Recorder/"),
        ("Roads", "Roads-Bridges/"),
        (
            "Minutes",
            "Commissioners/Commission-Enhanced-Agendas-Audio-and-Meeting-Minutes/",
        ),
    ]:
        urls = links(
            name,
            county + "Government-Departments/" + suffix,
            r"pdf|snow|plow|minute|record|agend|archive|winter",
        )
        save(W / "park" / name, urls)
    lines = [
        sh.LineString(x["line"])
        for x in read(old / "roads.json")["chains"]["pair"]["segments"]
    ]
    bounds = sh.union_all(lines).buffer(0.003).bounds
    d = {}
    for k in ("on", "off", "MDT", "plow"):
        url, fields = r.c.maps()[k]
        rows = r.spatial(k, url, fields, bounds)
        d[k] = []
        for line in lines:
            pieces = {}
            for g, z in rows or []:
                m = (
                    r.c.sg.projected(sh.geometry.mapping(g))
                    .buffer(12)
                    .intersection(r.c.sg.projected(sh.geometry.mapping(line)))
                )
                if m.length:
                    tag = str(
                        {
                            i: v
                            for i, v in z.items()
                            if i in ("CC_LOS_ID", "STATE_MNT", "SEASONAL")
                        }
                    )
                    pieces.setdefault(tag, []).append(m)
            d[k].append(
                {tag: sh.union_all(v).length for tag, v in pieces.items()}
                if rows is not None
                else None
            )
    save(D / "road.json", d)
    raw = r.get("MVUM static", read(old / "static.json")["url"], limit=120 * 2**20)
    if raw:
        print("MVUM bytes", len(raw))


def county_records():
    setup("park")
    url = next(v for v in read(W / "park/Minutes") if "granicus" in v)
    raw = r.get("Commission archive", url)
    if raw:
        soup = BeautifulSoup(raw, "html.parser")
        records = [
            urljoin(url, a["href"])
            for a in soup.select("a[href]")
            if "minute" in a.get_text().lower() or "minute" in a["href"].lower()
        ]
        print("minute links", len(records), records[:3], flush=True)
        save(W / "park/minutes", records)
    for i in ["2016-16562", "97-16937"]:
        date = {"2016-16562": "2016-07-13", "97-16937": "1997-06-27"}[i]
        raw = r.get(
            "Govinfo " + i,
            "https://www.govinfo.gov/content/pkg/FR-" + date + "/html/" + i + ".htm",
        )
        if raw:
            text = " ".join(BeautifulSoup(raw, "html.parser").stripped_strings)
            print(
                i,
                re.findall(
                    ".{0,70}(?:Gallatin|Park County|T[.] 5 S[.]).{0,120}", text, re.I
                )[:6],
                flush=True,
            )
    d = r.data(
        "Federal Register sections",
        "https://www.federalregister.gov/api/v1/documents.json",
        {
            "conditions[term]": '"T. 5 S." "R. 9 E." "Montana" "exchange"',
            "per_page": 100,
        },
    )
    print("FR", list(d), d.get("count"), flush=True)


def plots(ids):
    url, *fields = idaho.SOURCE["MT"]
    cols = ",".join(" ".join(fields).split())
    geo = r.data(
        "Parcel comparison",
        url + "/query",
        dict(
            where="PARCELID IN (" + ",".join(map(repr, sorted(ids))) + ")",
            outFields="PARCELID,CertificateOfSurvey,Subdivision,PropType,TotalValue,TotalBuildingValue,"
            + cols,
            f="geojson",
            outSR=4326,
            geometryPrecision=9,
        ),
    )
    rows = {
        x["properties"]["PARCELID"]: (
            sh.make_valid(sh.geometry.shape(x["geometry"])),
            x["properties"],
        )
        for x in geo["features"]
    }
    assert set(rows) == set(ids)
    return rows


def title():
    setup("park")
    rows = plots(pair)
    p = sh.union_all([g for g, z in rows.values()])
    road = sh.LineString(
        read(old / "roads.json")["chains"]["pair"]["segments"][0]["line"]
    )
    url = "https://services3.arcgis.com/De8iY1SoM3l4PKku/arcgis/rest/services/ParkCOunty_RoadMaintenance2025PUBLIC/FeatureServer/236"
    d = r.data("Road fields", url, dict(f="json"))
    print([v["name"] for v in d["fields"]], flush=True)
    cases = {}
    for name, url, cols in [
        ("historic sales", r.st.HIST, "PAT_NR,CSE_DISP,SF_ID"),
        ("acquisitions", r.st.MLRS, "PAT_NR,CSE_DISP,SF_ID"),
        (
            "oil",
            read(old / "park-title.json")["inputs"]["oil_gas"]["url"],
            "CSE_DISP,SF_ID",
        ),
    ]:
        hits = r.spatial(name, url, cols, p.bounds)
        if hits is None:
            continue
        cases[name] = []
        for g, z in hits:
            cut = g.intersection(p)
            if not cut.area:
                continue
            item = dict(
                status=z["CSE_DISP"],
                area_m2=transform(edge.xy, cut).area,
                patent_number_present=bool(z.get("PAT_NR")),
            )
            if z.get("SF_ID") and re.fullmatch("[a-zA-Z0-9]{15,18}", z["SF_ID"]):
                raw = r.get("MLRS case", "https://mlrs.blm.gov/s/record/" + z["SF_ID"])
                item["case_verified"] = bool(
                    raw and z["SF_ID"].encode() in raw and b"Case Disposition" in raw
                )
            cases[name].append(item)
    print(cases, flush=True)
    save(D / "title.json", cases)


def minutes():
    import pypdf

    setup("park")
    road = sh.LineString(
        read(old / "roads.json")["chains"]["pair"]["segments"][0]["line"]
    )
    url = "https://services3.arcgis.com/De8iY1SoM3l4PKku/arcgis/rest/services/ParkCOunty_RoadMaintenance2025PUBLIC/FeatureServer/236"
    rows = r.spatial(
        "County road alignment", url, "FULLNAME,AGENCY", road.buffer(0.002).bounds
    )
    names = {
        z["FULLNAME"].lower()
        for g, z in rows
        if z.get("FULLNAME")
        and transform(edge.xy, g)
        .buffer(12)
        .intersection(transform(edge.xy, road))
        .length
        > 100
    }
    keys = {re.sub(r" (road|rd|lane|ln|highway|hwy|dr|drive)$", "", x) for x in names}
    print("road terms", keys, flush=True)
    urls = list(
        dict.fromkeys(x for x in read(W / "park/minutes") if "/MinutesViewer.php?" in x)
    )
    out = []
    for url in urls[:12] + urls[12:400:28]:
        raw = r.get("Commission minutes", url, limit=16 * 2**20)
        if not raw:
            if r.log["requests"][-1]["http"] in (401, 403):
                break
            continue
        pdf = raw.startswith(b"%PDF")
        body = (
            " ".join(
                p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(raw)).pages
            )
            if pdf
            else BeautifulSoup(raw, "html.parser").get_text(" ")
        )
        text = " ".join(body.lower().split())
        if not pdf and "minute" not in text:
            continue
        hits = sum(
            len(re.findall(r"\b" + re.escape(term) + r"\b", text)) for term in keys
        )
        out.append(
            dict(
                url=url,
                format="pdf" if pdf else "html",
                characters=len(text),
                alignment_hits=hits,
                winter_hits=len(
                    re.findall("plow|snow removal|winter maintenance", text)
                ),
            )
        )
        print("minutes", len(text), hits, flush=True)
        save(D / "minutes.json", out)


def easement(polys):
    p = sh.union_all(list(polys.values()))
    q = transform(edge.xy, p)
    layers = {}
    for key, (url, fields) in dict(
        NCED=r.ce_source(), MT=r.c.maps()["mtlegacy"], PAD=r.c.maps()["pad"]
    ).items():
        hits = r.spatial(
            key, url, fields, p.bounds, "Category='Easement'" if key == "PAD" else "1=1"
        )
        if hits is None:
            continue
        area = sh.union_all(
            [q.intersection(transform(edge.xy, g)) for g, z in hits]
        ).area
        layers[key] = dict(
            area_m2=area, pct=100 * area / q.area, holder_class="unknown"
        )
    return r.label(layers, len(layers) == 3)


def operating(rows, park=True):
    url, *fields = idaho.SOURCE["MT"]
    cols = ",".join(" ".join(fields).split())
    tuples = {i: idaho.identity("MT", z) for i, (g, z) in rows.items()}
    area = transform(edge.xy, sh.union_all([g for g, z in rows.values()]))
    out = []
    for name, p in idaho.maps():
        if not park and name != "Red Lodge Mountain":
            continue
        gap = area.distance(p)
        if gap > 100000:
            continue
        item = dict(area=name, gap_m=gap, geometry=p.geom_type)
        out.append(item)
        if not p.area:
            item["status"] = "no operating polygon"
            continue
        refs = r.spatial("Operating footprint", url, cols, transform(edge.ll, p).bounds)
        if refs is None:
            item["status"] = "unresolved"
            continue
        pairs = [
            idaho.identity("MT", z)
            for g, z in refs
            if transform(edge.xy, g).intersection(p).area > 0
        ]
        full = {x for x in pairs if all(x)}
        item.update(
            intersections=len(pairs),
            complete=sum(all(x) for x in pairs),
            matched=[i for i, x in tuples.items() if x in full],
            inside=[
                i
                for i, (g, z) in rows.items()
                if transform(edge.xy, g).intersection(p).area > 0
            ],
        )
    return out


def control():
    setup("control")
    rows = plots(pair)
    g = {i: v[0] for i, v in rows.items()}
    result = dict(
        checked=DAY,
        operating=operating(rows),
        sale=r.sale(g),
        easement=easement(g),
        travel=read(old / "park.json")["layouts"]["+".join(pair)]["travel"],
        flags={
            i: dict(
                cos=bool(z["CertificateOfSurvey"]),
                subdivision=bool(z["Subdivision"]),
                built=z["PropType"] == "Improved Property",
                high_value=(z["TotalValue"] or 0) >= 1000000
                or (z["TotalBuildingValue"] or 0) >= 500000,
            )
            for i, (p, z) in rows.items()
        },
    )
    save(D / "control.json", result)
    print(result["operating"], flush=True)


def supplemental():
    setup("control")
    wy = edge.SRC["wy"][1]
    d = r.data("Wyoming schema", wy, dict(f="json"))
    if d:
        print([x["name"] for x in d["fields"]], flush=True)
    for term in ['"Moonlight Basin" ski boundary', '"Yellowstone Club" ski runs']:
        data = r.data(
            "Operating map catalog",
            "https://www.arcgis.com/sharing/rest/search",
            dict(q=term, f="json", num=30),
        )
        if data:
            print(
                [(x["title"], x.get("url")) for x in data["results"] if x.get("url")][
                    :5
                ],
                flush=True,
            )
    d = r.get(
        "Govinfo order",
        "https://www.govinfo.gov/content/pkg/FR-2016-07-13/html/2016-16562.htm",
    )
    if d:
        print(
            re.findall(r".{0,10}T\.\s*\d+\s*S\..{0,55}", d.decode(errors="ignore")),
            flush=True,
        )


def extra():
    setup("control")
    rows = plots(pair + list(idaho.YC))
    target = {idaho.identity("MT", rows[i][1]) for i in pair}
    refs = {idaho.identity("MT", rows[i][1]) for i in idaho.YC}
    out = dict(
        yellowstone_full_match=bool(target & refs),
        yellowstone_complete=sum(
            all(idaho.identity("MT", rows[i][1])) for i in idaho.YC
        ),
    )
    basin = next(
        p for name, p in idaho.maps() if name == "Beartooth Basin Summer Ski Area"
    )
    wy = r.spatial(
        "WY Beartooth",
        edge.SRC["wy"][1],
        "ownername1,ownername2,mailaddres,mailcity,mailstate,mailzipcod",
        transform(edge.ll, basin).bounds,
    )
    if wy is not None:
        records = [z for g, z in wy if transform(edge.xy, g).intersection(basin).area]
        full = [
            (
                idaho.norm(z[k]),
                idaho.unit(
                    *(
                        z[f]
                        for f in ("mailaddres", "mailcity", "mailstate", "mailzipcod")
                    )
                ),
            )
            for z in records
            for k in ("ownername1", "ownername2")
            if z[k]
        ]
        out["wy"] = dict(
            intersections=len(records),
            complete_tuples=sum(all(q) for q in full),
            match=bool(target.intersection(full)),
        )
    url, *fields = idaho.SOURCE["MT"]
    d = r.data(
        "Moonlight subdivision references",
        url + "/query",
        dict(
            f="json",
            where="UPPER(Subdivision) LIKE '%MOONLIGHT BASIN%'",
            outFields=",".join(" ".join(fields).split()),
            returnGeometry="false",
        ),
    )
    if d:
        tuples = [idaho.identity("MT", x["attributes"]) for x in d["features"]]
        out["moonlight"] = dict(
            truncated=d.get("exceededTransferLimit", False),
            rows=len(tuples),
            complete=sum(all(q) for q in tuples),
            match=bool(target.intersection(tuples)),
        )
    print(out, flush=True)
    save(D / "supplement.json", out)


def winter(segment, los):
    return (
        "winter_maintained"
        if segment.get("source") == "MDT"
        and los.get("{'CC_LOS_ID': 4}", 0) >= segment["length_m"] - 0.001
        else "unknown"
    )


def finish():
    chain = read(old / "roads.json")["chains"]["pair"]
    segs = [
        dict(
            length_m=chain["boundary_gap_m"], jurisdiction="off road", winter="unknown"
        )
    ]
    for x, y in zip(chain["segments"], read(D / "road.json")["MDT"]):
        segs.append(
            dict(
                length_m=x["length_m"],
                jurisdiction=x["source"] or "mixed or unverified",
                winter=winter(x, y),
            )
        )
    save(
        D / "winter.json",
        dict(
            segments=segs,
            total_m=sum(x["length_m"] for x in segs),
            verified_m=sum(
                x["length_m"] for x in segs if x["winter"] == "winter_maintained"
            ),
        ),
    )
    for stage in ["control", "park"]:
        if not (D / (stage + "-disk.json")).exists():
            clean(stage)


if __name__ == "__main__":
    for step in sys.argv[1:]:
        globals()[step]()
