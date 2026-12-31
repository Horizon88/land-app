"""Due diligence on exact alternative lot sets. Never update the parent verdict."""

import json, re, sys, shutil
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlsplit
import shapely as sh
import snowrecon_top_leads as top
import snowrecon_county_roads as roads
import snowrecon_subsurface as sub
import snowrecon_access as access
import snowrecon_glo as glo
from snowrecon_top_leads import t, pinned, read

UT = "fc3a503a82f56c3c56d0a816063fad86973ea844"
MT = "0d95c5b513fe1dcdfc52c5782056106118282b1a"
RICH = "8027de2e52426ea03129e2a71c6280bfdfe7c39b"
BASE = "7393bc8ac8d36b643f80562d737e76a9e7036dde"
OUT = Path("docs/snowrecon_us/handoff-dd")


def scope():
    u = pinned(UT, "data/snowrecon_us_blocks_ut_nv_id/handoff.json")
    m = pinned(MT, "docs/snowrecon_us/fs-edge/mt-corners/handoff.json")
    rich = "OBW-UT-320BEED9961412A3"
    x = next(
        a
        for a in pinned(RICH, "data/snowrecon_us_lidar_ept/layouts.json")["parents"][
            rich
        ]["alternatives"]
        if a["lots"] == "12-21-000-0003+12-22-000-0001"
    )
    x["lots"] = x["lots"].split("+")
    out = {}
    for a in u + m + [x]:
        k = a["parent"]
        state = "MT" if k.startswith("FSE-") else "UT"
        county = (
            {"12": "Gallatin", "6": "Park", "40": "Meagher"}[k.split("-")[1]]
            if state == "MT"
            else "Rich" if k == rich else k.split("-")[1].title()
        )
        out[k] = dict(
            id=k,
            state=state,
            county=county,
            lots=a["lots"],
            travel_km=a["travel_km"],
            metrics=a.get("metrics", a.get("result", a)),
        )
    assert len(out) == 10
    return out


def guard():
    free = shutil.disk_usage(".").free
    if free < 5 * 2**30:
        raise RuntimeError("5 GiB guard")
    return free


def shapes(root, rows):
    cache = root / "geometry.json"
    if cache.exists():
        return {k: sh.geometry.shape(g) for k, g in read(cache).items()}
    groups = defaultdict(set)
    for r in rows.values():
        url, pid = top.parcel(r)
        groups[url, pid.split(",")[0]].update(r["lots"])
    geom = {}
    for (url, pid), lots in groups.items():
        guard()
        obj = t.query(
            root / "queries",
            url,
            pid,
            where=pid + " IN (" + ",".join(map(repr, sorted(lots))) + ")",
        )
        for g, a in t.features(obj):
            l = str(a[pid]).strip()
            assert l in lots and l not in geom
            geom[l] = g
        assert lots <= geom.keys(), (url, lots - geom.keys())
    t.save(cache, {k: sh.geometry.mapping(g) for k, g in geom.items()})
    return geom


def prepare(root):
    rows = scope()
    geo = shapes(root, rows)
    for r in rows.values():
        r["geometry"] = sh.geometry.mapping(sh.union_all([geo[l] for l in r["lots"]]))
    return rows, geo


def routes(root):
    work = root / "roads"
    work.mkdir(exist_ok=True)
    original = roads.w.guard

    def guarded():
        guard()
        return original()

    with patch.object(roads.w, "guard", guarded):
        for k, r in prepare(root)[0].items():
            if not (work / (k + ".path")).exists():
                print(roads.route((work, k, r["state"], r["geometry"])), flush=True)


def prior():
    return {
        l: v
        for k in top.IDS
        for l, v in pinned(BASE, str(top.OUT / (k + ".json")))["lots"].items()
    }


def inputs(root):
    work = root / "queries"
    rows, geo = prepare(root)
    known = prior()
    geom = {(r["state"], l): geo[l] for r in rows.values() for l in r["lots"]}
    jobs = []
    for r in rows.values():
        jobs.extend(args for x, n, args in top.jobs(r, geom) if x not in known)
        for l in r["lots"]:
            if l in known:
                continue
            jobs.extend(a for n, a in sub.queries(r["state"], geo[l]))
            if r["state"] == "UT":
                for n, s, f in [
                    ("Dingell", "FeatureServer", "status,parcel_no_id"),
                    ("Recreation", "MapServer", "status,parcelnoid"),
                ]:
                    jobs.append((t.SITLA + n + "/" + s + "/0", f, geo[l].bounds))
        if r["state"] == "UT":
            jobs.append(
                (top.UT_CE, "OBJECTID", sh.geometry.shape(r["geometry"]).bounds)
            )
    with ThreadPoolExecutor(4) as pool:
        for j, d in zip(jobs, pool.map(lambda args: t.query(work, *args), jobs)):
            if d.get("error"):
                print(j[0], d["error"], flush=True)
    print(
        "queries",
        len(jobs),
        "lots",
        len(geo),
        "exact",
        len(set(geo) & known.keys()),
        flush=True,
    )


def approach(root, k):
    path = read(root / "roads" / (k + ".path"))
    seg = []
    if path["boundary_gap_m"]:
        seg.append(
            dict(
                length_m=path["boundary_gap_m"], winter="unknown", reason="unmapped gap"
            )
        )
    for i, x in enumerate(path["segments"]):
        seg.append(
            dict(
                length_m=x["length_m"],
                path_index=i,
                start_fraction=0,
                end_fraction=1,
                winter="unknown",
            )
        )
    return (
        dict(total_m=sum(x["length_m"] for x in seg), segments=seg, status="unknown"),
        path,
    )


def chains(root):
    work = root / "queries"
    with patch.object(top, "route", lambda k: approach(root, k)), patch.object(
        top, "dd", lambda k: {"legal_access": {"status": "unknown"}}
    ):
        rows = scope()
        todo = [args for r in rows.values() for _, args in top.corridor(r)]
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda args: t.query(work, *args), todo))
        for k, r in rows.items():
            f = root / (k + ".chain")
            if f.exists():
                continue
            guard()
            x = top.chain(work, r)
            del x["source"]
            t.save(f, x)
            print(k, len(x["crossings"]), x["pending_retry"], flush=True)


SOURCES = {
    "Weber": "https://webercountyutah.gov/parcelsearch/results.php",
    "Cache": "https://gis.cachecounty.gov/arcgis/rest/services/BaseMap/Parcels_Current/MapServer/0/query",
    "Morgan": "https://www.morgancountyutah.gov/assessor",
    "Summit": "https://www.summitcountyutah.gov/234/Assessor",
    "Rich": "https://search.richcounty.gov/PropertyTaxSearch.aspx",
    "Wasatch": "https://experience.arcgis.com/experience/0851a1a067a045cdb011545a7485394a/",
    "MT": t.DNRC + "/query",
}
RICH_LAYER = "https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Rich_LIR/FeatureServer/0"


def public(url, **params):
    guard()
    with requests.get(url, params=params, timeout=18, stream=True) as resp:
        resp.raise_for_status()
        return resp.raw.read(2**20, decode_content=True)


def identities(c, lots):
    # Personal fields remain in memory and are never logged, exported or hashed.
    url = SOURCES[c]
    records = defaultdict(list)
    if c == "Weber":
        for l in sorted(lots):
            html = public(url, type="parcelNumber", parcelNumber=l)
            table = BeautifulSoup(html, "html.parser").select_one("table")
            if not table:
                continue
            header = [x.get_text(strip=True) for x in table.select("th")]
            for tr in table.select("tr"):
                cells = [x.get_text(" ", strip=True) for x in tr.select("td")]
                if (
                    len(cells) == len(header)
                    and re.sub("[^0-9]", "", cells[header.index("Parcel #")]) == l
                ):
                    records[l].append(cells[header.index("Owner")])
    elif c in ("Cache", "MT"):
        pid, field = (
            ("tax_id", "owner_name") if c == "Cache" else ("PARCELID", "OwnerName")
        )
        ids = set(lots) | {l.replace("-", "") for l in lots}
        q = json.loads(
            public(
                url,
                f="json",
                where=pid + " IN (" + ",".join(map(repr, sorted(ids))) + ")",
                outFields=pid + "," + field,
                returnGeometry="false",
            )
        )
        for x in q.get("features", []):
            a = x["attributes"]
            for l in lots:
                if str(a[pid]).strip().replace("-", "") == l.replace("-", ""):
                    records[l].append(a[field] or "")
    else:
        public(url)
    return {
        l: " ".join(v[0].upper().split())
        for l, v in records.items()
        if len(v) == 1
        and v[0].strip().upper()
        not in ("", "PRIVATE", "REDACTED", "UNKNOWN", "N/A", "WITHHELD")
    }


def classify(v):
    v = v.replace(".", "")
    if re.search(r"\b(FARMS?|AGRICULTURAL|CATTLE)\b", v):
        return "ranch_entity"
    if re.search(r"\b(CO|LC|LLP|LIMITED|PARTNERSHIP|LTD|INCORPORATED)\b", v):
        return "company_or_llc"
    return top.dw.classify(v)


def owner_rows():
    rows = scope()
    for k in top.IDS:
        if k.startswith("UT-"):
            rows["parent-" + k] = dict(
                county=k.split("-")[1].title(),
                state="UT",
                lots=list(read(top.OUT / (k + ".json"))["lots"]),
            )
    output = {}
    for county, url in SOURCES.items():
        group = {
            k: v["lots"]
            for k, v in rows.items()
            if ("MT" if v["state"] == "MT" else v["county"]) == county
        }
        try:
            vals = identities(county, set().union(*group.values()))
            reason = "no usable class"
        except (requests.RequestException, ValueError, KeyError) as exc:
            vals = {}
            reason = type(exc).__name__
            if isinstance(exc, requests.HTTPError):
                reason = "HTTP " + str(exc.response.status_code)
        print(county, len(vals), reason if not vals else "matched", flush=True)
        for k, lots in group.items():
            labels = {vals.get(l) for l in lots}
            count = len(labels) if all(labels) else None
            kinds = {classify(v) for v in labels if v}
            typ = (
                "unknown"
                if count is None or "unknown" in kinds
                else next(iter(kinds)) if len(kinds) == 1 else "mixed"
            )
            output[k] = dict(
                source=url,
                owner_type=typ,
                owners_count=count,
                one_class=None if typ == "unknown" else len(kinds) == 1,
                block=(
                    "ownership_unverified"
                    if count is None
                    else "single_block" if count == 1 else "multiple_blocks"
                ),
                status=(
                    "checked"
                    if typ != "unknown"
                    else "not_checked (" + urlsplit(url).hostname + ")"
                ),
                reason=None if typ != "unknown" else reason,
            )
    return output


def winter(root, k):
    from shapely.ops import transform

    w, path = approach(root, k)
    a = read(root / (k + ".chain"))
    fwd, _ = roads.a.proj(32612)
    for i, x in enumerate(path["segments"]):
        if not x.get("source"):
            continue
        agency = x["source"]
        part = transform(fwd, sh.LineString(x["line"]))
        src = path["sources"][0]
        guard()
        query, features = roads.a.fetch(
            (k, agency, src["query"]["geometry"].split(","))
        )
        opts = [
            (
                transform(fwd, sh.geometry.shape(f["geometry"])).distance(
                    part.centroid
                ),
                f["properties"],
            )
            for f in features
        ]
        if not opts:
            a["pending_retry"].append(urlsplit(src["url"]).hostname)
            continue
        gap, meta = min(opts, key=lambda item: item[0])
        if gap > 12:
            continue
        plow = agency == "MDT" or (
            str(meta.get("routepriority")) in ("1", "2", "3")
            and meta.get("roadname") not in ("0039PM", "0065PM", "0224PM")
        )
        if plow:
            for step in a["crossings"]:
                if w["segments"][step["segment"]].get("path_index") == i:
                    step["winter"] = "plowed"
            a["terminal"] = dict(
                agency=agency,
                source=src["url"],
                offset_m=gap,
                priority=meta.get("routepriority"),
                route=meta.get("roadname"),
            )
    a["unknown_m"] = sum(
        x["length_m"] for x in a["crossings"] if x["winter"] == "unknown"
    )
    a["gap_m"] = path["boundary_gap_m"]
    a["network"] = [s["url"] for s in path["sources"]]
    return a


def notices():
    pages = {}
    for url in [t.GLO, t.NOTICE, t.NCED, "https://www.fs.usda.gov/sopa/"]:
        try:
            pages[url] = dict(
                http=200,
                text=BeautifulSoup(public(url), "html.parser").get_text(
                    " ", strip=True
                ),
            )
        except requests.RequestException as e:
            pages[url] = dict(
                http=e.response.status_code if e.response is not None else None, text=""
            )
    return pages


def title_for(work, r, l, p, results, pages):
    state = r["state"]
    enrich = glo.enrich

    def available(record):
        if set(glo.candidates(record)) <= glo.snapshot()["cases"].keys():
            enrich(record)

    with patch.object(glo, "enrich", available):
        h, _ = t.history(work, state, l, p, r["county"], pages)
    evidence = top.title(
        l, p, dict(title_history=h, subsurface=sub.screen(work, state, l, p)), results
    )
    evidence["glo_http"] = pages[t.GLO]["http"]
    evidence["patent_scope"] = (
        "section match only" if evidence["section_only"] else "unverified"
    )
    return evidence


def terrain(r):
    m = r["metrics"]
    clear = (
        (m["cat_hits"] == 0 and m["return_hits"] == 0)
        if "cat_hits" in m
        else m["cat_clear"] and m["return_clear"]
    )
    assert clear and m["assessment"] in ("pass", "steep terrain review")
    return dict(
        return_m=m["return_m"],
        vertical_m=m["vertical_m"],
        days=m["days"],
        steep_run_m=m["steep_max_run_m"],
        both_clear=clear,
        lidar=(
            "confirmed_with_steep_review"
            if m["assessment"] == "steep terrain review"
            else "confirmed"
        ),
    )


def lots_and_layers(root):
    rows, geo = prepare(root)
    old = prior()
    pages = notices()
    work = root / "queries"
    geom = {(r["state"], l): geo[l] for r in rows.values() for l in r["lots"]}
    for k, r in rows.items():
        dest = root / (k + ".title")
        if dest.exists():
            continue
        jobs = [(x, n, args) for x, n, args in top.jobs(r, geom) if x not in old]
        results = {(x, n): t.query(work, *args) for x, n, args in jobs}
        record = {
            l: old[l] if l in old else title_for(work, r, l, geo[l], results, pages)
            for l in r["lots"]
        }
        poly = sh.geometry.shape(r["geometry"])
        layers = top.easements(work, r, poly, results)
        for v in layers.values():
            v.pop("holder_class", None)
        t.save(
            dest,
            dict(
                lots=record, layers=layers, reused=sorted(set(r["lots"]) & old.keys())
            ),
        )
        print(k, [x["pct"] for x in layers.values()], flush=True)


def terminal(root):
    for k in scope():
        path = root / (k + ".winter")
        if not path.exists():
            a = winter(root, k)
            t.save(path, a)
            print(k, a.get("terminal"), flush=True)


def distances(rows):
    cache = Path.home() / ".cache/snowrecon/story/access"
    access.sources(cache)
    deck = [("comparison", [[k, None, None, v["geometry"]] for k, v in rows.items()])]
    return access.centers(deck), access.build(cache, deck)


def screen(parent, added, lot_results=()):
    # A parent clearance cannot be inherited by newly assembled lots.
    flags = set(lot_results) | {parent}
    if top.CLUB in flags:
        return top.CLUB
    if "owner not checked" in flags:
        return "owner not checked"
    return top.PENDING if added else parent


def compare(rule6, original, r, checks, status, pct):
    m = terrain(r)
    change = dict(
        **m,
        checks=checks,
        resort=status,
        travel_km=r["travel_km"],
        lots=r["lots"],
        easement_pct=pct,
        legal="unknown",
        winter="unknown",
        terms="unknown",
        sale_status="unknown",
        title_checked=False,
        listing_checked=True,
    )
    return dict(
        **change,
        before=original["aligned"],
        after=rule6.verdict({**original, **change}, True),
    )


def owner_text(o):
    return (
        o["owner_type"].replace("_", " ")
        if o["owner_type"] != "unknown"
        else "unknown · " + o["status"]
    )


def county_draft(packet):
    # Compose with whichever approved county packet is present at read time.
    # Do not overwrite #419 or #427, or produce a second request for the county.
    index = read(OUT / "county-index.json")
    keys = index[packet]
    base = (Path("docs/snowrecon_records_requests") / packet).read_text()
    assert "unsent" in base.lower()
    additions = []
    for k in keys:
        record = read(OUT / (k + ".json"))
        lots = " + ".join(record["comparison"]["lots"])
        a = record["access"]
        additions.append(
            f"- {lots} · {a['total_m']} m approach including {a['gap_m']} m unmapped gap. Winter service unverified over {a['unknown_m']} m. [Intervals](../snowrecon_us/handoff-dd/{k}.json)"
        )
    return (
        base.rstrip()
        + "\n\n## Alternative approaches for the same request\n\n"
        + "\n".join(additions)
        + "\n"
    )


def publish(root):
    import rule6

    rows, geo = prepare(root)
    centers, dist = distances(rows)
    _, listing = t.sales(list(rows.values()))
    owners = read(root / "classes")
    originals = {
        x["id"]: x for x in pinned(top.RULE, "data/snowrecon_us_rule6.json")["sites"]
    }
    original_data = {
        x["id"]: x
        for x in pinned(top.RULE, "data/snowrecon_us_lead_verdicts.json")["sites"]
    }
    OUT.mkdir(exist_ok=True, parents=True)
    cards = {}
    comparison = {}
    packets = defaultdict(list)
    for k, r in rows.items():
        original = {**original_data[k], **originals[k]}
        own = owners[k]
        lotset = r["lots"]
        added = sorted(set(lotset) - set(original["lots"]))
        status = screen(
            top.resort(k),
            added,
            (
                [top.resort("RICH-UT-RICH-" + l) for l in added]
                if r["county"] == "Rich"
                else []
            ),
        )
        record = read(root / (k + ".title"))
        a = read(root / (k + ".winter"))
        a["unknown_m"] = a["total_m"] - sum(
            s["length_m"] for s in a["crossings"] if s["winter"] == "plowed"
        )
        layers = record["layers"]
        layer, source = top.easement_source(layers)
        pct = layer["pct"]
        assert top.travel(dist, k) == r["travel_km"]
        assert listing[k]["result"] == "no_listing_found_in_repo_sources"
        sale = {
            f: listing[k][f] for f in ("checked_on", "result", "radius_m", "sources")
        }
        checks = {}
        for field, value, urls in [
            (
                "owner type",
                own["owner_type"],
                [own["source"]] + ([RICH_LAYER] if r["county"] == "Rich" else []),
            ),
            (
                "deed and exchange limits",
                "unknown",
                [x["recorder"] for x in record["lots"].values()],
            ),
            (
                "conservation easements",
                "mapped overlap" if pct else "zero mapped overlap",
                [x["url"] for x in layers.values()],
            ),
            (
                "subsurface",
                "see lot measurements",
                [x["subsurface"]["estate"]["url"] for x in record["lots"].values()],
            ),
            ("legal access", "unknown", [a["mlrs"], a["parcel_layer"]]),
            ("winter road", "unknown", a["network"]),
            (
                "sale status",
                "unknown",
                [
                    "https://github.com/Horizon88/land-app/blob/"
                    + BASE
                    + "/"
                    + sale["sources"]
                ],
            ),
        ]:
            checks[field] = dict(value=value, checked=True, sources=sorted(set(urls)))
        comparison[k] = compare(rule6, original, r, checks, status, pct)
        packet = r["county"].lower() + "_roads.md"
        assert (Path("docs/snowrecon_records_requests") / packet).exists()
        packets[packet].append(k)
        evidence = dict(
            **record,
            parent=k,
            added=added,
            ownership=own,
            access=a,
            sale=sale,
            origin_lon_lat=centers[k]["comparison"],
            county_packet=packet,
            reported_easement_pct=r["metrics"].get("easement_pct"),
            comparison=comparison[k],
        )
        t.save(OUT / (k + ".json"), evidence)
        m = terrain(r)
        km = r["travel_km"]
        fields = " · ".join(
            (
                f"{l} {x['mineral_pct']}%"
                if x["mineral_pct"] is not None
                else l + " unknown"
            )
            for l, x in record["lots"].items()
        )
        lines = [
            " + ".join(lotset),
            f"Owner class · {owner_text(own)}. {own['block'].replace('_',' ')}.",
            f"Above floor {m['vertical_m']} m · return {m['return_m']} m. Longest steep run {m['steep_run_m']} m.",
            f"Mapped easement · {pct}% of this layout ({source}). Federal mineral overlap · {fields}.",
            f"Access chain {a['total_m']} m · winter service unknown on {a['unknown_m']} m. A road on the map does not establish legal access.",
            f"Recorded rights, deed, patent and exchange limits unknown. Sale unknown · no match on {sale['checked_on']}.",
            "Resort check · " + status + ". Comparison only.",
            f"Getting there · straight-line km. Airstrip {km['strip']} · public airport {km['public']} · airline {km['airline']} · major {km['major']} · town {km['town']} · 50k+ {km['city50k']} · 100k+ {km['city100k']}.",
        ]
        if m["lidar"] == "confirmed_with_steep_review":
            lines.insert(
                3,
                "Steep terrain review · both modeled routes avoid sustained slopes above 35°. Check avalanche exposure above the return.",
            )
        if status == top.CLUB:
            lines.insert(0, "Not a lead · resort or club land.")
        cards[k] = dict(lines=lines)
    for key, o in owners.items():
        if key.startswith("parent-"):
            cards.setdefault(key[7:], dict(lines=[]))["original"] = (
                "Original lots · county owner class " + owner_text(o)
            )
    t.save(OUT / "cards.json", cards)
    t.save(OUT / "owners.json", owners)
    t.save(OUT / "inputs.json", comparison)
    t.save(OUT / "county-index.json", packets)


if __name__ == "__main__":
    if sys.argv[1] == "--draft":
        print(county_draft(sys.argv[2]))
        sys.exit(0)
    root = Path(sys.argv[1]).resolve()
    work = root / "queries"
    work.mkdir(exist_ok=True, parents=True)
    guard()
    if not (root / "UT.zip").exists():
        top.archive(root)
    inputs(root)
    routes(root)
    chains(root)
    terminal(root)
    lots_and_layers(root)
    t.save(root / "classes", owner_rows())
    publish(root)
    print("query bytes", (work / "meter").read_text(), "free", guard())
