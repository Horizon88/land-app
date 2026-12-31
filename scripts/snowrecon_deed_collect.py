"""Optional live refresh of geometry-only evidence. Use a new external cache directory."""

import json
import subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import shapely as sh
from shapely.ops import transform
import fiona
import snowrecon_sale_title as t
import snowrecon_subsurface as sub
import snowrecon_easement_wa as ce

BASE = "c375d114c6471a74850a04adfd5ced81da35a0f6"
RULE = "cfb42d464bf3ba1a6468a6fbf7bc45dc3fa878d9"
BW = "6ec10bfbf5d94dbe41fccc9968850617178e2e90"
D = "225f6e25c0370447c92b7e7c2af2784304c8c9aa"
PARK = "ASM-MT-BC680900DA48F490"
MEAGHER = "BLOCK-47169617101010000+47169618101010000"
SHOSHONE = "OBW-ID-D3FC52A63B4DA93F"
PLSS = t.PLSS[:-1] + "3"
FIELDS = "PLSSID,FRSTDIVNO,SECDIVTYP,QSEC,QQSEC,GOVLOT"
OUT = t.ROOT / "data/snowrecon_us_deed_15.json"


def pin(ref, path):
    return json.loads(subprocess.check_output(["git", "show", ref + ":" + path], cwd=t.ROOT))


def footprint(work, rows, alternatives):
    ids = {r["id"] for r in rows}
    inventory = {r["id"]: r for r in t.inventory() if r["id"] in ids}
    mt = sorted(
        {k for r in rows if r["state"] == "MT" for k in r["lots"]}
        | {k for v in alternatives for k in v["lots"]}
    )
    shapes = t.lots(
        work,
        [dict(state="MT", lots=mt, parts=[None] * len(mt))]
        + [r for r in inventory.values() if r["state"] == "ID"],
    )
    added = MEAGHER.split("+")[-1]
    shapes.update(t.lots(work, [dict(state="MT", lots=[added], parts=[None])]))
    return {k: g for (_, k), g in shapes.items()}


def area(g):
    return transform(sub.PROJECT, sh.segmentize(g, 0.0001)).area


def aliquots(p, features):
    hits = []
    for g, v in features:
        clip = p.intersection(g)
        if clip.area > 0:
            hits.append(
                dict(
                    section=v["PLSSID"] + "-" + v["FRSTDIVNO"],
                    quarter=v["QSEC"],
                    aliquot=v["QQSEC"],
                    govlot=v["GOVLOT"],
                    m2=area(clip),
                )
            )
    return sorted(hits, key=lambda r: -r["m2"])


def mineral(work, k, p):
    state = "MT" if k.isnumeric() else "ID"
    checks = sub.screen(work, state, k, p)["sources"]
    active = []
    for name, d in checks.items():
        for r in d.get("records", []):
            if r["status"] in ("Active", "Authorized"):
                active.append(dict(layer=name, **r))
    estate = checks["estate"]
    fraction = estate.get("share")
    if fraction is not None:
        data = t.query(work, *sub.ESTATE[state], p.bounds)
        lot = transform(sub.PROJECT, sh.segmentize(p, 0.0001))
        clips = [
            lot.intersection(transform(sub.PROJECT, sh.segmentize(g, 0.0001)))
            for g, a in t.features(data)
            if set(a.values()) & {"ALL", "ACQ", "O&G", "OGE", "GEO"} and g.intersects(p)
        ]
        intersection = sh.union_all(clips).area
        assert intersection / lot.area == fraction
    else:
        intersection = None
    known = all(checks[name]["status"] == "checked" for name in (*sub.FED, "state"))
    return dict(
        lot_m2=area(p),
        federal_m2=intersection,
        percent=None if fraction is None else fraction * 100,
        codes=estate.get("codes"),
        active_nearby=active,
        active_overlap=any(a["overlaps_lot"] for a in active) if known else None,
        sources={x: {k: v for k, v in y.items() if k != "records"} for x, y in checks.items()},
    )


def lot_record(work, k, p, path):
    prior = t.read(t.ROOT / path)
    r = next(x for x in prior["title_history"]["lots"] if x["lot"] == k)
    divisions = aliquots(p, t.features(t.query(work, PLSS, FIELDS, p.bounds)))
    assert divisions
    sections = {x["section"] for x in divisions}
    patents = [
        x
        for x in r["patents"].get("records", [])
        if x["status"] == "section match" and sections.intersection(x["sections_in_common"])
    ]
    exchange = []
    for url, fields, where in t.EXCHANGES:
        q = t.query(work, url, fields, p.bounds, where)
        assert not q.get("error")
        hits = [(g, a) for g, a in t.features(q) if g.intersection(p).area]
        exchange.append(
            dict(
                url=url,
                intersections=len(hits),
                cases=[
                    dict(product=a.get("BLM_PROD"), status=a.get("CSE_DISP"), case=a.get("CSE_NR"))
                    for _, a in hits
                ],
            )
        )
    return dict(
        source=path,
        county=r["county"],
        survey=divisions,
        state_searches=["dnrc", "dnrc_sale"] if k.isnumeric() else ["idl", "idl_sales"],
        patent_sources=["GLO", "data/snowrecon_us_sale_title/glo.json", path],
        match="section_match_only",
        patent_status="patent_found" if patents else "no_patent_record",
        patents=patents,
        reservations=dict(
            minerals=sorted({a["mineral_reservations"] for a in patents}) or ["unknown"],
            ditches="unknown",
            row="unknown",
        ),
        deed=dict(status="not_available_public", url=r["deeds"]["url"]),
        exchange_checks=exchange,
        exchange_limits="unknown",
        subsurface=mineral(work, k, p),
    )


def park(work, p):
    layers = {}
    for name, url, fields in [
        ("msl", ce.STATE, "OBJECTID,EaseDate,GISAcreage"),
        ("nced", ce.NCED, "unique_id,eholdtype,purpose,pubaccess,duration,year_est,gis_acres"),
    ]:
        response = t.query(work, url, fields, p.bounds)
        assert not response.get("error")
        hits = [(g.intersection(p), a) for g, a in t.features(response) if g.intersection(p).area]
        layers[name] = dict(
            url=url,
            features=[dict(a, intersection_m2=area(g)) for g, a in hits],
            pct=100 * area(sh.union_all([g for g, a in hits])) / area(p),
        )
    for row in layers["msl"]["features"]:
        row.update(
            year=datetime.fromtimestamp(row.pop("EaseDate") / 1000, timezone.utc).year,
            holder_class="unknown",
            purpose="unknown",
            public_access="unknown",
        )
    archive = ce.mt.belt.CACHE / "mt.zip"
    assert ce.edge.us.file_digest(archive) == ce.mt.belt.PAD_SHA
    gross = transform(sub.PROJECT, p)
    fields = ["NCED_UID", "EHoldTyp", "Date_Est", "Des_Tp", "Pub_Access", "Duration", "FeatClass"]
    with fiona.open(
        "/vsizip/" + str(archive) + "/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Easement_State_MT",
        include_fields=fields,
    ) as src:
        hits = [
            (sh.geometry.shape(f.geometry).intersection(gross), dict(f.properties))
            for f in src.filter(bbox=gross.bounds)
        ]
        layers["pad"] = dict(
            layer=src.name,
            sha256=ce.mt.belt.PAD_SHA,
            features=[dict(a, intersection_m2=g.area) for g, a in hits if g.area],
            pct=100 * sh.union_all([g for g, a in hits]).area / gross.area,
        )
    return layers


def collect(work):
    work.mkdir(exist_ok=True, parents=True)
    start = t.guard(work)
    packet = pin(RULE, "data/snowrecon_us_rule6.json")
    rows = [
        x
        for x in packet["sites"]
        if (x["aligned"].startswith("reportable") and x["county"] != "Sweet Grass")
        or x["id"] == SHOSHONE
    ]
    assert len(rows) == 15 and all(x["id"] != "MT-4794AFC2C63919B1" for x in rows)
    bw = pin(BW, "docs/snowrecon_us/broadwater/audit.json")["layouts"]
    shapes = footprint(work, rows, bw)
    paths = {
        k: f"data/snowrecon_us_due_diligence/{r['id']}.title.json" for r in rows for k in r["lots"]
    }
    paths[MEAGHER.split("+")[-1]] = (
        "data/snowrecon_us_due_diligence/MB-" + MEAGHER[6:].replace("+", "-") + ".title.json"
    )
    for row in bw:
        d = pin(BW, "data/snowrecon_us_due_diligence/" + row["id"] + ".json")
        for k, v in d["title"].items():
            paths.setdefault(k, v["source"])
    assert paths.keys() == shapes.keys() and all(shapes.values())
    with ThreadPoolExecutor(5) as pool:
        records = dict(
            zip(paths, pool.map(lambda k: lot_record(work, k, shapes[k], paths[k]), paths))
        )
    p = sh.union_all([shapes[k] for r in rows if r["id"] == PARK for k in r["lots"]])
    survey = park(work, p)
    t.BASE = BASE
    sources, sales = t.sales(
        [
            dict(
                id=k,
                lots=[k],
                state="MT" if k.isnumeric() else "ID",
                geometry=sh.geometry.mapping(v),
            )
            for k, v in shapes.items()
        ]
    )
    for k, s in sales.items():
        records[k]["listing_match"] = dict(
            checked_on=s["checked_on"],
            status="listed" if s["listed_count"] else "not_listed_in_checked_sources",
            matches=[
                {a: b[a] for a in ("source", "last_seen", "basis", "distance_m")}
                for b in s["matches"]
            ],
        )
    return dict(
        checked_on=t.DAY,
        source_log="data/snowrecon_us_deed_sources.json",
        base=BASE,
        rule6=RULE,
        broadwater=BW,
        meagher=D,
        plss=PLSS,
        listing_sources=sources,
        lots=records,
        park=survey,
        disk=dict(
            start_free=start,
            end_free=t.guard(work),
            cache_bytes=sum(p.stat().st_size for p in work.iterdir()),
            arcgis_bytes=int((work / "meter").read_text()),
        ),
    )


if __name__ == "__main__":
    import sys

    t.save(OUT, collect(Path(sys.argv[1])))
