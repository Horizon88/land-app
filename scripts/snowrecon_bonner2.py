"""Evidence for the Bonner single only. No scoring or claims."""

import hashlib
import json
import sys
from pathlib import Path

import shapely as sh
import snowrecon_owner_blocks_west as w
from shapely.ops import transform
from snowrecon_access import distance
from snowrecon_dd_west import classify
from snowrecon_rule10_us34 import W, get, guard, read, save
from snowrecon_us34_follow import decision, match

LOT = "RP57N03W030001A"
KEY = "NW-ID-" + LOT
DOC = Path("docs/snowrecon_us")
OUT = DOC / "bonner2"
DATA = Path("data/snowrecon_us_blocks_ut_nv_id")
BASE = w.URLS["ID-Bonner"].split("Cadastral_Public")[0]
STATES = {
    "idaho": "7d1d194aeec27ea795f80f937c6efc3acefc6cdc592441ce09d648d577606a60",
    "washington": "9d41f85eb1471a19d0d915fdad5309cc0ecfa614533f7f9da6f428d374b104f1",
    "montana": "84a55d1273ff352fd223afe4879028ca203a95b4397552d1d61cea6ea5caa879",
}


def parcel():
    guard()
    [(k, p, token, _)] = w.lot_rows("ID-Bonner", "1=1 AND pin='" + LOT + "'")
    assert k == LOT and token
    return p, token


def spatial_valid(layers):
    return (
        all("error" not in x for x in layers.values())
        and layers["plats"]["intersections"] == 0
    )


def contacts():
    p, token = parcel()
    fwd = w.projector(p.centroid.x)[0]
    ledger = read(DATA / "adjacency.json")["lots"][LOT]
    old = {a["lot"]: a for a in ledger["neighbours"]}
    actual = {}
    for other, q, b, _ in w.lot_rows("ID-Bonner", "1=1", p.buffer(0.00001).bounds):
        if other == LOT or not p.intersects(q):
            continue
        geom = transform(fwd, p.intersection(q))
        basis = (
            ("same_owner" if token == b else "different_owner")
            if token and b
            else "contiguity_only"
        )
        expected = old[other]
        assert (
            basis == expected["basis"]
            and abs(geom.length - expected["contact_m"]) < 1e-6
            and abs(geom.area - expected["overlap_m2"]) < 1e-6
        )
        actual[other] = {
            k: expected[k]
            for k in ["basis", "contact", "contact_m", "overlap_m2", "reason"]
        }
    assert set(actual) == set(old)
    save(
        W / "contacts",
        {
            "contacts": actual,
            "owner_class": classify(" ".join(filter(None, token))),
            "recorded_groups": 1,
            "centroid": list(p.centroid.coords[0]),
        },
    )
    save(W / "shape", sh.geometry.mapping(p))
    print(len(actual), p.bounds)


def osm(state):
    import osmium

    guard()
    path = W / (state + ".pbf")
    url = (
        f"https://download.geofabrik.de/north-america/us/{state}/{state}-261230.osm.pbf"
    )
    if not path.exists():
        path.write_bytes(get(url, {}))
    assert hashlib.sha256(path.read_bytes()).hexdigest() == STATES[state]
    p, token = parcel()
    fwd = w.projector(p.centroid.x)[0]
    poly = transform(fwd, p)
    factory = osmium.geom.WKBFactory()
    features = []
    refs = set()
    piste = {}

    class Areas(osmium.SimpleHandler):
        def relation(self, r):
            if r.tags.get("site") == "piste":
                piste[r.id] = [m.ref for m in r.members if m.type == "w"]

        def area(self, a):
            tags = a.tags
            ski = tags.get("landuse") == "winter_sports" or tags.get("site") == "piste"
            if not (
                ski
                or tags.get("leisure") in ("resort", "golf_course")
                or tags.get("tourism") == "resort"
                or "club" in tags
            ):
                return
            if tags.get("abandoned") == "yes" or tags.get("disused") == "yes":
                return
            try:
                g = sh.make_valid(sh.from_wkb(factory.create_multipolygon(a)))
            except RuntimeError:
                if ski:
                    raise
                return
            dist = transform(fwd, g).distance(poly)
            if dist > 100000:
                return
            refs.update(
                tags.get(k) for k in ("name", "operator", "brand") if tags.get(k)
            )
            features.append(
                {
                    "kind": "ski" if ski else "club_or_recreation",
                    "osm": ("way/" if a.from_way() else "relation/") + str(a.orig_id()),
                    "distance_m": dist,
                }
            )

    with osmium.io.Reader(str(path)) as reader:
        stamp = reader.header().get("osmosis_replication_timestamp")
    Areas().apply_file(str(path), locations=True, idx="flex_mem")
    ids = {i for members in piste.values() for i in members}
    ways = {}
    if ids:
        for way in (
            osmium.FileProcessor(str(path), osmium.osm.NODE | osmium.osm.WAY)
            .with_locations()
            .with_filter(osmium.filter.IdFilter(ids))
        ):
            if not way.is_way():
                continue
            coords = [(n.lon, n.lat) for n in way.nodes if n.location.valid()]
            if len(coords) > 1:
                ways[way.id] = transform(fwd, sh.LineString(coords)).distance(poly)
    results = []
    for rid, members in piste.items():
        ds = [ways[i] for i in members if i in ways]
        if ds and min(ds) <= 100000:
            results.append(
                {
                    "relation": rid,
                    "distance_m": min(ds),
                    "members": len(members),
                    "mapped": len(ds),
                }
            )
    save(
        W / (state + ".osm"),
        {
            "url": url,
            "sha256": STATES[state],
            "as_of": stamp,
            "features": sorted(features, key=lambda a: a["distance_m"]),
            "pistes": results,
            "reference_count": len(refs),
            "exact_name_hit": any(
                match({"entity": n}, {"entity": r}) for n in token if n for r in refs
            ),
        },
    )
    print(state, len(features), len(refs), len(results), flush=True)


def spatial():
    p = sh.geometry.shape(read(W / "shape"))
    fwd = w.projector(p.centroid.x)[0]
    parcel_utm = transform(fwd, p)
    route = read(Path("data/snowrecon_us_due_diligence") / (KEY + ".json"))[
        "winter_road_evidence"
    ]["path"]["segments"]
    lines = sh.union_all([sh.LineString(s["line"]) for s in route])
    state = "https://services2.arcgis.com/1cvrwLhZRFh3okEF/arcgis/rest/services/"
    jobs = {
        "zoning": (BASE + "ZoningLanduse_Public/MapServer/2", "zonedesc"),
        "land_use": (BASE + "ZoningLanduse_Public/MapServer/1", "landusedesc"),
        "plats": (BASE + "Cadastral_Public/MapServer/3", "subdivision_name"),
        "maintenance": (BASE + "Transportation_Public/MapServer/4", "OBJECTID"),
        "forest_roads": (
            BASE + "Transportation_Public/MapServer/5",
            "oper_maint_level",
        ),
        "trust": (state + "State_Ownership/FeatureServer/0", "OBJECTID"),
        "deeds": (state + "Land_Use_Activities/FeatureServer/17", "OBJECTID"),
        "easements": (state + "Land_Use_Activities/FeatureServer/16", "OBJECTID"),
    }
    out = {}
    for name, (url, field) in jobs.items():
        guard()
        roads = name in ("maintenance", "forest_roads")
        box = lines.buffer(0.001).bounds if roads else p.bounds
        row = {"url": url, "bbox": box, "field": field}
        try:
            items = list(w.raw(url, [field], box=box))
            hits = [
                (a[field], transform(fwd, g).intersection(parcel_utm).area)
                for a, g in items
                if p.intersects(g)
            ]
            row.update(envelope_features=len(items), intersections=len(hits))
            if name in ("zoning", "land_use"):
                row["classes"] = [{"code": v, "area_m2": area} for v, area in hits]
            if name == "plats":
                row["resort_term"] = any(
                    w.re.search("RESORT|SKI|COUNTRY CLUB|GOLF CLUB", str(v), w.re.I)
                    for v, area in hits
                )
            if roads:
                network = transform(fwd, sh.union_all([g for a, g in items]))
                line = transform(fwd, lines)
                row.update(
                    approach_m=line.length,
                    within_5m_m=line.intersection(network.buffer(5)).length,
                    nearest_lot_m=parcel_utm.distance(network) if items else None,
                )
        except RuntimeError:
            row["error"] = "unavailable"
        print(
            name, {k: v for k, v in row.items() if k not in ["url", "bbox"]}, flush=True
        )
        out[name] = row
        save(W / "spatial", out)


def boundary():
    from snowrecon_owner_blocks import overlap

    p = sh.geometry.shape(read(W / "shape"))
    fwd = w.projector(p.centroid.x)[0]
    parcel_utm = transform(fwd, p)
    hits = {}
    for layer, field in [("trust", "OWNERTYPE"), ("deeds", "Type")]:
        guard()
        data = read(W / "spatial")[layer]
        for a, g in w.raw(data["url"], [field], box=p.bounds):
            if not p.intersects(g):
                continue
            assert a[field] in ("Beneficiary: IDL Endowment", "Acquisition Deed")
            q = parcel_utm.intersection(transform(fwd, g))
            clip = overlap(parcel_utm, q)
            clip["bounds_utm11"] = clip.pop("bounds_utm12")
            clip["category"] = (
                "public school endowment" if layer == "trust" else "acquisition deed"
            )
            hits[layer] = clip
    assert set(hits) == {"trust", "deeds"}
    save(W / "boundary", hits)


def sale():
    import snowrecon_sale_title as sales

    sources, rows = sales.sales(
        [{"id": KEY, "geometry": read(W / "shape"), "lots": [LOT], "state": "ID"}]
    )
    record = rows[KEY]
    if record["matches"]:
        raise ValueError("review listing hit in memory")
    record["sources"] = [{"file": r["file"], "sha256": r["sha256"]} for r in sources]
    save(W / "sales", record)


def assess():
    import snowrecon_lot_flags as flags

    [parcel] = flags.parcels("ID", "Bonner", [LOT])
    a = parcel["properties"]
    stats = flags.cohort("ID", "Bonner", a["propclsdescr"], None)
    data = {
        **stats,
        **flags.valuation(a["lastasmvalue"], a["lglacres"], stats["median_per_ha"]),
        **flags.flags(a, flags.footprints(parcel["geometry"])),
    }
    save(W / "flags", data)
    print(data, flush=True)


def travel():
    import snowrecon_handoff_dd as h

    center, ds = h.distances({KEY: {"geometry": read(W / "shape")}})
    assert (
        list(center[KEY]["comparison"])
        == read(DOC / "top5-dd" / (KEY + ".json"))["origin"]
    )
    save(W / "travel", h.top.travel(ds, KEY))


def operators():
    p, token = parcel()
    data = read(Path("scripts/snowrecon_story_gazetteer.json"))["areas"]
    pool = [
        r
        for r in data.values()
        if r.get("point")
        and r["status"] == "operating"
        and distance(p.centroid.coords[0], r["point"]) <= 100
    ]
    names = {r["name"] for r in pool if r.get("name")}
    save(
        W / "operators",
        {
            "operating_points": len(pool),
            "distinct_named": len(names),
            "direct_match": any(
                match({"entity": n}, {"entity": r}) for n in token if n for r in names
            ),
        },
    )


def summary():
    c = read(W / "contacts")
    assert all(a["basis"] == "different_owner" for a in c["contacts"].values())
    site = read(DATA / "sites.json")[KEY]
    assert site["outcome"] == "no_eligible_neighbours" and site[
        "distinct_external_ids"
    ] == len(c["contacts"])
    old = read(DOC / "top5-dd" / (KEY + ".json"))
    lot = old["lots"][LOT]
    flags = read(W / "flags")
    prior = read(DOC / "lot-flags/lots.json")["lots"][LOT]
    assert all(v == prior[k] for k, v in flags.items())
    assert old["owner_screen"]["owner"]["classes"][LOT] == c["owner_class"]
    assert old["owner_screen"]["owner"]["owners_count"] == c["recorded_groups"] == 1
    assert old["travel_km"] == read(W / "travel")
    assert not read(W / "sales")["matches"]
    assert (
        read(W / "boundary")["trust"]["status"]
        == read(W / "boundary")["deeds"]["status"]
        == "strip"
    )
    assert spatial_valid(read(W / "spatial"))
    spatial_data = read(W / "spatial")
    osm = [read(W / (s + ".osm")) for s in STATES]
    refs = read(W / "operators")
    assert not refs["direct_match"] and not any(r["exact_name_hit"] for r in osm)
    nearest = min(
        (f for r in osm for f in r["features"] if f["kind"] == "ski"),
        key=lambda v: v["distance_m"],
    )
    assert all(f["distance_m"] > 5 for r in osm for f in r["features"])
    assert {v["code"] for v in spatial_data["zoning"]["classes"]} == {
        "Forest 40 (F)",
        "Agricultural/forestry 20 (A/f-20)",
    }
    plats = spatial_data["plats"]
    missing = [
        "Operating permit or private base perimeter unverified (USFS EDW and independent PUD layer unavailable)",
        "Affiliation not checked (sosbiz.idaho.gov challenge)",
    ]
    verdict = decision(
        None, None, plats["intersections"], plats["resort_term"], missing
    )
    road = old["access"]
    assert abs(sum(r["length_m"] for r in road["crossings"]) - road["total_m"]) < 1e-6
    record = {
        "id": KEY,
        "lot": LOT,
        "checked_on": "2026-12-31",
        "neighbours": {
            "result": site["outcome"],
            "ledger": str(DATA / "adjacency.json"),
            "contacts": c["contacts"],
        },
        "rule10": {
            "outcome": verdict,
            "missing": missing,
            "affiliation": "not_checked",
            "operating_boundary_m": None,
            "nearest_mapped": nearest,
            "operating_directory": refs,
            "osm": osm,
            "flags": flags,
        },
        "county": spatial_data,
        "rule7": {
            "owner_type": {
                "class": c["owner_class"],
                "count": c["recorded_groups"],
                "source": prior["source"],
            },
            "title": {
                k: lot[k]
                for k in (
                    "patent_search",
                    "patent_scope",
                    "glo_http",
                    "deed",
                    "recorder",
                    "exchange",
                    "exchange_terms",
                    "subsurface",
                )
            }
            | {"state_boundary": read(W / "boundary"), "restrictions": "unknown"},
            "conservation": read(DOC / "easement-labels/labels.json")[KEY],
            "winter": {
                k: road[k]
                for k in (
                    "legal",
                    "total_m",
                    "plowed_m",
                    "unknown_m",
                    "network",
                    "winter",
                )
            }
            | {
                "crossing_count": len(road["crossings"]),
                "chain": "../top5-dd/" + KEY + ".json",
            },
            "sale": read(W / "sales")
            | {
                "availability": "unknown",
                "walled": ["www.landwatch.com", "www.land.com", "www.landsearch.com"],
            },
        },
        "rule9": {
            "centroid_lon_lat": c["centroid"],
            "origin": old["origin"],
            "km": read(W / "travel"),
        },
    }
    for item in record["rule7"].values():
        item["check"] = "checked"
    return record


def publish():
    OUT.mkdir(exist_ok=True)
    record = summary()
    (OUT / "review.json").write_text(
        json.dumps(record, indent=2, allow_nan=False) + "\n"
    )
    import snowrecon_top5_pair as pair

    cards = read(pair.OUT / "cards.json")
    r = next(r for r in pair.prev.ROWS if r["id"] == KEY)
    (pair.OUT / "bonner.md").write_text(pair.packet(r, read(pair.OUT / "pair.json")))
    pair.bonner_card(cards[KEY])
    pair.t.save(pair.OUT / "cards.json", cards)


if __name__ == "__main__":
    W.mkdir(parents=True, exist_ok=True)
    if not (W / "bytes").exists():
        (W / "bytes").write_text("0")
    guard()
    if sys.argv[1] == "collect":
        contacts()
        spatial()
        boundary()
        assess()
        operators()
        travel()
        sale()
        for state in STATES:
            osm(state)
    elif sys.argv[1] == "publish":
        publish()
    else:
        sys.exit("collect | publish")
