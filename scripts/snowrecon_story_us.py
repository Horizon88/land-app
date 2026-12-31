"""US Site Story review. Store only public categories and derived observations."""

import hashlib
import json
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

from snowrecon_story import ROOT, SWEET, read

US = "docs/snowrecon_us/"
DD = "data/snowrecon_us_due_diligence/"
NOTES = ROOT / "scripts/snowrecon_story_us.json"
SOURCES = ROOT / "scripts/snowrecon_story_sources.json"
FACTS = ROOT / "data/snowrecon_story_facts_us.json"
GAZ = "scripts/snowrecon_story_gazetteer.json"
PAD = "https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/"
LAYERS = dict(
    easement=PAD + "Manager_Name_PADUS/FeatureServer/0",
    fee=PAD + "Fee_Managers_PADUS/FeatureServer/0",
    montana="https://gisservice.mt.gov/arcgis/rest/services/msdi_cadastral_map_v1/MapServer/0",
)


def target(rows):
    gaz = read(GAZ)["records"]
    lots = {v["parcel"] for v in read(US + "sweetgrass/sweetgrass.json")["lots"].values()}
    blocks = {
        v["snowrecon_id"]
        for v in read(US + "owner-blocks/layouts.json")["rows"]
        if set(v["parcel"].split(" + ")) <= lots
    }
    audits = {p.stem for p in (ROOT / DD).glob("*.json")}
    selected = defaultdict(list)
    for tab, deck in rows:
        for i, (pid, lat, lon, g, *extra) in enumerate(deck):
            if gaz[pid]["origin"][0] > 0:
                continue
            m = extra[0] if extra else {}
            if (
                i < 10
                or pid in blocks
                or pid in audits
                or m.get("tier") in ("verified", "pass", "discretion")
                or m.get("blocker") == "6 gates verified"
            ):
                selected[pid].append(tab)
    return dict(selected)


def footprints(rows):
    import snowrecon_story_terrain as dem
    import shapely as sh

    priority = target(rows)
    records = read(GAZ)["records"]
    out = {}
    for pid, tab, g in dem.geometries(rows):
        if pid not in priority:
            continue
        k = pid + "@" + tab if pid + "@" + tab in records else pid
        if records[k]["tab"] != tab:
            continue
        assert g is not None and g.area > 0, k
        out[k] = sh.union_all([p for p in sh.get_parts(g) if p.area])
    assert priority.keys() <= out.keys()
    return out


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def layer_queries(shapes):
    groups = defaultdict(list)
    for k, g in shapes.items():
        groups[round(g.centroid.x, 1), round(g.centroid.y, 1)].append(k)
    for group in groups.values():
        bounds = list(zip(*(shapes[k].bounds for k in group)))
        box = [(min if i < 2 else max)(v) for i, v in enumerate(bounds)]
        for name, base in LAYERS.items():
            if name == "montana" and not (
                box[0] < -104 and box[2] > -116.2 and box[3] > 44.3 and box[1] < 49.1
            ):
                continue
            params = dict(
                geometryType="esriGeometryEnvelope",
                geometry=",".join(map(str, box)),
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                where="Category='Easement'" if name == "easement" else "1=1",
            )
            if name == "fee":
                params.update(f="json", returnCountOnly="true", returnGeometry="false")
            else:
                params.update(f="geojson", outFields="OBJECTID", outSR=4326, returnGeometry="true")
            yield name, group, base + "/query?" + urlencode(params)


def fetch_layers(folder, shapes):
    import requests, shutil, time

    def get(item):
        layer, _, url = item
        path = folder / digest(url)
        if path.exists():
            return True
        if shutil.disk_usage(folder).free < 4 * 1024**3:
            raise RuntimeError("Disk guard")
        for delay in (0.2, 2, 6):
            time.sleep(delay)
            try:
                r = requests.get(url, timeout=30)
                d = r.json()
                if r.status_code != 200 or "error" in d or d.get("exceededTransferLimit"):
                    continue
                if layer == "fee":
                    d["count"]
                else:
                    d["features"]
                path.write_bytes(r.content)
                return True
            except (requests.RequestException, ValueError, KeyError):
                pass
        print("Unavailable", layer, digest(url), flush=True)
        return False

    items = list(layer_queries(shapes))
    print(len(shapes), "footprints", len(items), "queries", flush=True)
    with ThreadPoolExecutor(5) as pool:
        print(sum(pool.map(get, items)), "responses")


STATES = {
    "02": "AK",
    "06": "CA",
    "08": "CO",
    "16": "ID",
    "30": "MT",
    "32": "NV",
    "41": "OR",
    "49": "UT",
    "53": "WA",
    "56": "WY",
}
TIGER = "https://www2.census.gov/geo/tiger/TIGER2025/COUNTY/tl_2025_us_county.zip"
REG = "https://www.federalregister.gov/api/v1/documents.json"
CAD = "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0"


def counties(shapes, archive):
    import fiona
    import shapely as sh

    out = defaultdict(list)
    tree = sh.STRtree(list(shapes.values()))
    keys = list(shapes)
    with fiona.open("zip://" + str(archive)) as src:
        for row in src:
            p = row["properties"]
            if p["STATEFP"] not in STATES:
                continue
            g = sh.geometry.shape(row.geometry)
            for i in tree.query(g, predicate="intersects"):
                out[keys[i]].append(p["NAMELSAD"] + ", " + STATES[p["STATEFP"]])
    assert shapes.keys() == out.keys(), shapes.keys() - out.keys()
    return {k: sorted(v) for k, v in out.items()}


def notice_url(county, day, term):
    area, state = county.rsplit(", ", 1)
    args = {
        "conditions[term]": f'"{area}" AND "{term}"',
        "conditions[publication_date][gte]": "2020-01-01",
        "conditions[publication_date][lte]": day,
        "fields[]": ["document_number", "publication_date", "title"],
        "per_page": 100,
    }
    return REG + "?" + urlencode(args, doseq=True)


def cad_queries(shapes, locations):
    # No person, contact, mailing or ownership columns. Centroid context only.
    for key, g in shapes.items():
        if not any(v.endswith(", MT") for v in locations[key]):
            continue
        p = g.representative_point()
        query = dict(
            f="json",
            geometryType="esriGeometryPoint",
            inSR=4326,
            geometry=f"{p.x},{p.y}",
            spatialRel="esriSpatialRelIntersects",
            outFields="PropType",
            returnGeometry="false",
        )
        yield key, CAD + "/query?" + urlencode(query)


LOG = ROOT / "docs/evidence/site_story_us/README.md"
RESORTS = {
    "Big Sky Resort": ("bigsky", 1973),
    "Northstar at Tahoe Resort": ("northstar", 1972),
    "Park City Mountain Resort": ("parkcity", 1963),
}
TERMS = ["land exchange", "land sale", "conservation easement"]
PAGES = {"dnrc": "MT", "ak": "AK", "ca": "CA", "nv": "NV", "wa": "WA"}


RECORDERS = {
    "Sweet Grass County, MT": "https://sgcountymt.gov/government-departments/county-govt/clerk-recorder/",
    "Park County, MT": "https://www.parkcountymt.gov/Government-Departments/Clerk-Recorder/",
}


def listing_counts(shapes):
    import shapely as sh

    tree = sh.STRtree(list(shapes.values()))
    keys = list(shapes)
    hits = {k: [0, 0] for k in keys}
    files = read("docs/shards/manifest.json")["countries"]["USA"]["shards"]
    for f in files:
        for v in read("docs/" + f):
            if v.get("cf") == "USA" and v.get("lon") and v.get("lat"):
                for i in tree.query(sh.Point(v["lon"], v["lat"]), predicate="intersects"):
                    hits[keys[i]][0] += 1
    for v in read("data/mt_parcels.json").values():
        if v.get("geom"):
            g = sh.make_valid(sh.geometry.shape(v["geom"]))
            for i in tree.query(g):
                if shapes[keys[i]].intersection(g).area > 0:
                    hits[keys[i]][1] += 1
    return hits, {
        f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest()
        for f in ["data/mt_parcels.json", *["docs/" + s for s in files]]
    }


def overlap(g, layer):
    from shapely.ops import transform
    from pyproj import Transformer

    if not g.intersects(layer):
        return None
    return transform(
        Transformer.from_crs(4326, 6933, always_xy=True).transform, g.intersection(layer)
    ).area


def collect(folder, day, archive):
    """Reduce external responses to anonymous observations. Abort on partial coverage."""
    from bs4 import BeautifulSoup
    import shapely as sh
    from pyproj import Geod

    gaz = read(GAZ)
    assert hashlib.sha256((folder / "rows").read_bytes()).hexdigest() == gaz["inventory"]
    rows = read(folder / "rows")
    shapes = footprints(rows)
    locations = counties(shapes, archive)
    listings, files = listing_counts(shapes)
    records = {
        k: dict(counties=locations[k], listings=listings[k], geometry=digest(sh.geometry.mapping(g)))
        for k, g in shapes.items()
    }
    sources = {}

    def add(url, title, summary):
        key = "us_" + digest(url)[:16]
        sources[key] = dict(
            url=url,
            title=title,
            status=200,
            retrieved=day,
            snapshot=summary,
            snapshot_sha256=digest([url, day, summary]),
        )
        return key

    for name, group, url in layer_queries(shapes):
        data = read(folder / "maps" / digest(url))
        assert not data.get("exceededTransferLimit") and "error" not in data
        if name == "fee":
            summary = dict(envelope_count=data["count"])
        else:
            layer = sh.union_all(
                [sh.make_valid(sh.geometry.shape(f["geometry"])) for f in data["features"]]
            )
            summary = dict(m2={k: overlap(shapes[k], layer) for k in group})
        key = add(
            url,
            dict(
                fee="PAD-US fee managers • regional count",
                montana="Montana conservation easements",
                easement="PAD-US easements",
            )[name],
            summary,
        )
        if name != "fee":
            src = sources[key]
            src.pop("snapshot_sha256")
            src.update(
                observation=src.pop("snapshot"),
                canonical="sorted GeoJSON geometry SHA256 list, excluding attributes",
                sha256=digest(sorted(digest(f["geometry"]) for f in data["features"])),
            )
        for k in group:
            records[k][name] = key
    for k, url in cad_queries(shapes, locations):
        classes = read(folder / "cadpoints" / digest(url))
        assert set(classes) <= {"Vacant Land", "Improved Property"}
        records[k]["point"] = add(url, "Montana cadastral • sample point", classes)
    by_county = {}
    for c in sorted(set(sum(locations.values(), []))):
        by_county[c] = []
        for term in TERMS:
            obj = read(folder / (c + "-" + term))
            assert obj["count"] == len(obj.get("results", []))
            by_county[c].append(
                add(
                    notice_url(c, day, term),
                    "Federal Register • " + c.split(",")[0] + " • " + term,
                    obj["count"],
                )
            )
    for i, (county, url) in enumerate(RECORDERS.items()):
        page = BeautifulSoup((folder / ("recorder" + str(i))).read_bytes(), "html.parser")
        text = page.get_text().casefold()
        assert "recorder" in text
        add(
            url,
            county + " • recorder information",
            {term: text.count(term) for term in ("deed", "sale", "exchange", "easement", "recording")},
        )
    urls = read(folder / "urls")
    for name in [
        *RESORT_KEYS,
        "dd-mt",
        "dd-new-leads",
        "alaska/anchorage",
        "fs-edge/mt/handoff_dd",
        "law",
        *PAGES,
    ]:
        url = urls[name]
        raw = (folder / ("source-" + name.replace("/", "_"))).read_bytes()
        if name in PAGES or name == "law":
            text = " ".join(BeautifulSoup(raw, "html.parser").stripped_strings).casefold()
            if name == "law":
                assert "disclosure of information restricted" in text
                add(url, "Montana sales disclosure limits", {"section": "15-7-308"})
            else:
                state = PAGES[name]
                counts = {
                    c: text.count(c.split(",")[0].casefold())
                    for c in by_county
                    if c.endswith(", " + state)
                }
                ref = add(url, state + " public lands index • county mentions", counts)
                for c in counts:
                    by_county[c].append(ref)
            continue
        src = dict(url=url, title="Parcel review • " + name, status=200, retrieved=day)
        if name in RESORT_KEYS:
            article = BeautifulSoup(raw, "html.parser").select_one("#mw-content-text .mw-parser-output")
            raw = " ".join(article.stripped_strings).encode()
            src.update(
                canonical="joined stripped_strings of #mw-content-text .mw-parser-output",
            )
            title, year = RESORT_KEYS[name]
            assert str(year).encode() in raw
            src.update(title=title + " • opening history")
        else:
            assert raw == (ROOT / (US + name + ".json")).read_bytes()
        sources["us_" + name] = dict(src, sha256=hashlib.sha256(raw).hexdigest())
    points = [
        (x["item"]["value"].split("/")[-1], sh.from_wkt(x["coord"]["value"]))
        for x in read(folder / "wd")["results"]["bindings"]
    ]
    geod = Geod(ellps="WGS84")
    matches = {}
    for k in records:
        lon, lat = gaz["records"][k]["origin"]
        ids = sorted({qid for qid, p in points if geod.inv(lon, lat, p.x, p.y)[2] <= 1000})
        if ids:
            matches[k] = ids
    wiki = add(
        (folder / "wdurl").read_text().strip(),
        "Wikidata • US ski areas within one kilometre",
        dict(count=len(points), matches=matches),
    )
    return dict(
        day=day,
        records=records,
        notices=by_county,
        wiki=wiki,
        sources=sources,
        files=files,
        county_archive=[TIGER, hashlib.sha256(archive.read_bytes()).hexdigest()],
    )


RESORT_KEYS = {key: (name, year) for name, (key, year) in RESORTS.items()}


def owner_classes():
    categories = {
        "ranch entity": "private",
        "private": "private",
        "company or llc": "company",
        "timber or resource company": "company",
    }
    out = {}
    for key in ("dd-mt", "dd-new-leads"):
        for pid, review in read(US + key + ".json").items():
            for line in review["lines"]:
                if line.startswith("Recorded owner type · "):
                    label = line.split(" · ")[1]
                    if label in categories:
                        out[pid] = (categories[label], "us_" + key)
    for row in read(US + "alaska/anchorage.json")["rows"]:
        if row["ownership"] == "private" and row["private_proxy"] is False:
            out[row["snowrecon_id"]] = ("private", "us_alaska/anchorage")
    return out


def build(notes, manifest):
    from snowrecon_story import validate

    src = {k: v for k, v in manifest["sources"].items() if not k.startswith(("us_", "jp_"))}
    for key, s in notes["sources"].items():
        if "snapshot" in s:
            if digest([s["url"], s["retrieved"], s["snapshot"]]) != s["snapshot_sha256"]:
                raise ValueError(key)
        elif key.startswith("us_dd-") or key in ("us_alaska/anchorage", "us_fs-edge/mt/handoff_dd"):
            if s["sha256"] != hashlib.sha256((ROOT / (US + key[3:] + ".json")).read_bytes()).hexdigest():
                raise ValueError(key)
        src[key] = s
    src["us_county"] = dict(
        url=notes["county_archive"][0],
        sha256=notes["county_archive"][1],
        retrieved=notes["day"],
        status=200,
        title="Census • county boundaries",
    )
    src.update({k: v for k, v in manifest["sources"].items() if k.startswith("jp_")})

    def unknown(keys):
        return dict(unknown=True, searched=list(dict.fromkeys(src[k]["url"] for k in keys)))

    def fact(refs, **kwargs):
        return dict(
            kwargs,
            sources=[
                dict(url=src[k]["url"], retrieved=src[k]["retrieved"], title=src[k]["title"], kind=kind)
                for k, kind in refs
            ],
        )

    gaz = read(GAZ)
    classes = owner_classes()
    mt_checks = {r["id"] for r in read(US + "fs-edge/mt/handoff_dd.json")["sites"]}
    plots = {}
    log = [
        "# US Site Story search log",
        "",
        notes["day"]
        + " · Each row represents one map footprint. Follow its query links for the sources. The [worksheet](../../../scripts/snowrecon_story_us.json) preserves the dated results, county and listing input hashes, and the geometry hash for each footprint.",
        "",
        "## How to read the results",
        "",
        "Only an OpenSkiMap operating boundary containing the marker gets a resort name. Opening years refer to the resort. Neither ownership nor permission to ski follows from that match. Each marker was checked against OpenSkiMap and Wikidata. Nearby Wikidata IDs within one kilometre are leads only. Unmatched identities remain open for manual verification. The ski resort portal returned a generic page.",
        "",
        "Easement areas are square metres of intersection with each map separately (WGS84 overlay, EPSG:6933 area). A dash means no mapped intersection. Zero means contact. Where every mapped overlap is below 1 m², the card flags possible boundary misalignment. This display convention changes no gate. Never sum the layers. The same Sweet Grass intersection measures 4051.52 m² in UTM zone 12N and 4054.44 m² in the equal-area projection used here. Check the recorded instrument before relying on either figure.",
        "",
        "The PAD-US fee count covers the surrounding query box only. Montana property class describes one interior point. Owner categories use only recorded classifications from the existing parcel audits. These screening maps cannot establish ownership. Anchorage uses the federal Bureau of Land Management surface management map’s private classification (PVT) only where coverage is complete. This is a map classification, not verified title. Montana classifications inferred from DNRC remain unknown because title is unverified. Montana restricts disclosure of sales information. County-name searches cover federal notices since January 2020, including possible namesakes. State links count mentions in public land indexes where available. For Sweet Grass and Park counties the linked recorder information pages were checked for deed, exchange, sale and easement references. These searches cannot replace a recorded instrument check.",
        "",
        "Listing counts show US shard points inside the footprint and cached Montana parcel polygons with positive overlap. They establish neither availability nor a sale. Sale status remains unknown throughout.",
        "",
        "Rebuild offline with `python3 scripts/snowrecon_story_us.py` followed by `python3 scripts/snowrecon_story.py`. Use `--check` on the first command to compare the facts, log and source manifest. Run `--refresh EXTERNAL_FOLDER --day YYYY-MM-DD --counties COUNTY_ZIP` only for a new review. The [county archive]("
        + TIGER
        + ") is Census TIGER 2025. Search snapshots preserve observations, not live response hashes.",
        "",
        " | ".join(
            "[" + s["title"] + "](" + s["url"] + ")"
            for k, s in notes["sources"].items()
            if ("sha256" in s and "observation" not in s) or k == notes["wiki"] or "legmt" in s["url"]
        ),
        "",
        "| Plot | County and searches | Fee count | PAD-US m² | Montana m² | Point class | Listings | Nearby Wikidata |",
        "|---|---|---:|---:|---:|---|---|---|",
    ]
    links = {}

    def link(key, label):
        ref = links.setdefault(key, "q" + str(len(links) + 1))
        return "[" + str(label) + "][" + ref + "]"

    for pid, row in notes["records"].items():
        rec = gaz["records"][pid]
        assert rec["origin"][0] < 0

        def area(key):
            return src[row[key]]["observation"]["m2"][pid] if key in row else None

        def display(key):
            return link(row[key], area(key) if area(key) is not None else "none") if key in row else "—"

        county = []
        sales = []
        restrictions = []
        for c in row["counties"]:
            if c in RECORDERS:
                office = "us_" + digest(RECORDERS[c])[:16]
                sales.append(office)
                restrictions.append(office)
                county.append(link(office, "recorder information"))
            keys = notes["notices"][c]
            sales.extend(keys[:2] + keys[3:])
            restrictions.append(keys[2])
            county.append(
                c
                + " "
                + " ".join(
                    link(
                        key,
                        term
                        + " "
                        + str(src[key]["snapshot"][c] if term == "index" else src[key]["snapshot"]),
                    )
                    for key, term in zip(keys, TERMS + ["index"])
                )
            )
        point = row.get("point")
        nearby = src[notes["wiki"]]["snapshot"]["matches"].get(pid, [])
        log.append(
            "| "
            + " | ".join(
                [
                    pid,
                    " / ".join(county),
                    link(row["fee"], src[row["fee"]]["snapshot"]["envelope_count"]),
                    display("easement"),
                    display("montana"),
                    link(point, ", ".join(src[point]["snapshot"])) if point else "—",
                    " / ".join(map(str, row["listings"])),
                    ", ".join(nearby) or "—",
                ]
            )
            + " |"
        )
        if "@" in pid:
            for key in ("easement", "montana"):
                assert area(key) == src[row[key]]["observation"]["m2"][SWEET]
            assert not rec["operating"].get("inside")
            assert pid.split("@")[0] == SWEET and all(
                row[k] == notes["records"][SWEET][k]
                for k in ("counties", "easement", "montana", "fee", "listings")
            )
            continue
        maps = [row[key] for key in ("easement", "montana") if key in row]
        f = dict(
            resort=unknown(["areas", notes["wiki"]]),
            sales=unknown(sales),
            current_use=unknown(["areas", "lifts"] + ([point] if point and pid != SWEET else [])),
            owner_type=unknown([row["fee"], *maps] + ([point] if point and pid != SWEET else [])),
            easements=unknown(maps + restrictions),
        )
        f["history_note"] = fact(
            [("us_county", "county")], text_en="Mapped location: " + " / ".join(row["counties"])
        )
        if rec["operating"].get("inside") == "marker":
            name = gaz["areas"][rec["operating"]["id"]]["name"]
            article, year = RESORTS[name]
            f.update(
                resort=fact(
                    [("areas", "osm"), ("us_" + article, "wikipedia")], name_en=name, opened=year
                ),
                current_use=fact(
                    [("areas", "osm")],
                    value="marker inside a mapped operating ski area",
                    as_of=src["areas"]["retrieved"],
                ),
            )
        if pid in classes:
            value, key = classes[pid]
            f["owner_type"] = fact(
                [(key, "blm" if key == "us_alaska/anchorage" else "state")], value=value
            )
        elif pid in mt_checks:
            f["owner_type"]["searched"].append(src["us_fs-edge/mt/handoff_dd"]["url"])
        hits = [
            (row[k], kind)
            for k, kind in [("easement", "padus"), ("montana", "state")]
            if area(k) is not None
        ]
        if hits:
            largest = max(src[key]["observation"]["m2"][pid] for key, _ in hits)
            label = (
                "boundary alignment review" if largest < 1 else "mapped overlap, recording unverified"
            )
            f["easements"] = fact(hits, value=label)
        validate(f, src)
        plots[pid] = f
    log.append("")
    log.extend("[" + ref + "]: " + src[k]["url"] for k, ref in links.items())
    return dict(manifest, sources=src), dict(_schema=1, plots=plots), "\n".join(log) + "\n"


def generate(check=False):
    manifest, facts, log = build(read(NOTES), read(SOURCES))
    for path, text in [
        (SOURCES, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"),
        (FACTS, json.dumps(facts, ensure_ascii=False, separators=(",", ":")) + "\n"),
        (LOG, log),
    ]:
        if check:
            if path.read_text() != text:
                raise ValueError("Regenerate " + path.name)
        else:
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(text)


def refresh(folder, day, archive):
    """Use a fresh external directory. No full cadastral records are requested."""
    import requests, time
    from snowrecon_story_snapshot import inventory
    from datetime import date

    if date.fromisoformat(day) != date.today() or ROOT in folder.resolve().parents:
        raise ValueError("Use today and a fresh external folder")
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "maps").mkdir()
    (folder / "cadpoints").mkdir()
    rows = inventory()
    (folder / "rows").write_bytes(rows)
    shapes = footprints(json.loads(rows))
    locations = counties(shapes, archive)
    if (
        requests.head(TIGER, timeout=25).status_code != 200
        or hashlib.sha256(archive.read_bytes()).hexdigest() != read(NOTES)["county_archive"][1]
    ):
        raise ValueError("Review county archive before refreshing")
    fetch_layers(folder / "maps", shapes)
    prev = read(NOTES)
    urls = {}
    jobs = [("recorder" + str(i), url) for i, url in enumerate(RECORDERS.values())]
    for key, s in prev["sources"].items():
        if "observation" in s:
            continue
        if "sha256" in s or "legmt" in s["url"] or "public lands index" in s["title"]:
            tag = (
                key[3:]
                if "sha256" in s
                else (
                    "law"
                    if "legmt" in s["url"]
                    else next(k for k, v in PAGES.items() if s["title"].startswith(v + " "))
                )
            )
            urls[tag] = s["url"]
            jobs.append(("source-" + tag.replace("/", "_"), s["url"]))
    (folder / "urls").write_text(json.dumps(urls))
    url = prev["sources"][prev["wiki"]]["url"]
    (folder / "wdurl").write_text(url)
    jobs.append(("wd", url))
    jobs.extend(
        (c + "-" + term, notice_url(c, day, term))
        for c in sorted(set(sum(locations.values(), [])))
        for term in TERMS
    )
    jobs.extend(
        ("cadpoints/" + digest(url), url)
        for url in sorted({u for _, u in cad_queries(shapes, locations)})
    )

    def fetch(job):
        path, url = job
        time.sleep(0.45)
        req = requests.get(
            url,
            timeout=40,
            headers={"User-Agent": "SnowRecon/1.0 (https://github.com/Horizon88/land-app)"},
        )
        if req.status_code != 200:
            raise ValueError(path)
        raw = req.content
        if path.startswith("cadpoints/"):
            data = req.json()
            assert not data.get("exceededTransferLimit")
            raw = json.dumps([v["attributes"]["PropType"] for v in data["features"]]).encode()
        (folder / path).write_bytes(raw)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch, jobs))
    notes = collect(folder, day, archive)
    build(notes, read(SOURCES))
    NOTES.write_text(json.dumps(notes, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--refresh", type=Path)
    parser.add_argument("--day")
    parser.add_argument("--counties", type=Path)
    args = parser.parse_args()
    if args.refresh:
        refresh(args.refresh, args.day, args.counties)
    generate(args.check)
