"""Madison checks. OSM extraction and affiliation logic from #469 (8e35319b)."""

from pathlib import Path
import hashlib, re
import osmium as osm
import snowrecon_us34_follow as follow
from snowrecon_rank_mt53 import (
    W,
    sites,
    read,
    save,
    rb,
    n,
    b,
    sh,
    transform,
    requests,
    patch,
)
from pyproj import Transformer

PBF = Path.home() / ".cache/snowrecon/us-controls/montana.pbf"
project = Transformer.from_crs(4326, 32612, always_xy=True).transform
BLOCK = "not a lead: resort or club land"


def classify(record, candidate):
    return follow.match(record, candidate) or (
        "developer"
        if candidate.get("developer")
        and follow.norm(record["entity"]) == follow.norm(candidate["developer"])
        else None
    )


def postal_reference(tags):
    fields = [
        tags.get("addr:" + k)
        for k in ("housenumber", "street", "city", "state", "postcode")
    ]
    if not all(fields):
        return []
    if tags.get("addr:unit"):
        fields.insert(2, "UNIT " + tags.get("addr:unit"))
    return [" ".join(fields)]


def mapped():
    records = []
    factory = osm.geom.WKBFactory()

    def add(tags, key, geometry, kind):
        shape = transform(project, geometry)
        names = {
            tags.get(k)
            for k in (
                "name",
                "operator",
                "brand",
                "owner",
                "developer",
                "parent",
                "operator:parent",
                "management",
            )
            if tags.get(k)
        }
        full = postal_reference(tags)
        records.append((key, kind, shape, names, full))

    class Handler(osm.SimpleHandler):
        def node(self, a):
            tags = a.tags
            if (
                tags.get("sport") in ("skiing", "ski")
                or tags.get("leisure") == "resort"
                or tags.get("club") in ("ski", "skiing")
                or tags.get("site") == "piste"
            ):
                if (
                    a.location.valid()
                    and tags.get("disused") != "yes"
                    and tags.get("abandoned") != "yes"
                ):
                    add(
                        tags,
                        "node/" + str(a.id),
                        sh.Point(a.location.lon, a.location.lat),
                        "point_context",
                    )

        def area(self, a):
            tags = a.tags
            if tags.get("abandoned") == "yes" or tags.get("disused") == "yes":
                return
            for key, value in [
                ("landuse", "winter_sports"),
                ("site", "piste"),
                ("leisure", "resort"),
                ("tourism", "resort"),
                ("club", "ski"),
                ("club", "skiing"),
            ]:
                if tags.get(key) == value:
                    add(
                        tags,
                        ("way/" if a.from_way() else "relation/") + str(a.orig_id()),
                        sh.make_valid(sh.from_wkb(factory.create_multipolygon(a))),
                        value,
                    )
                    break

    Handler().apply_file(str(PBF), locations=True, idx="flex_mem")
    rels = {
        r.id: (dict(r.tags), [m.ref for m in r.members if m.type == "w"])
        for r in osm.FileProcessor(str(PBF), osm.osm.RELATION).with_filter(
            osm.filter.TagFilter(("site", "piste"))
        )
    }
    ids = {i for _, members in rels.values() for i in members}
    ways = {}
    for way in (
        osm.FileProcessor(str(PBF), osm.osm.NODE | osm.osm.WAY)
        .with_locations()
        .with_filter(osm.filter.IdFilter(ids))
    ):
        if way.is_way():
            coords = [(v.lon, v.lat) for v in way.nodes if v.location.valid()]
            if len(coords) > 1:
                ways[way.id] = sh.LineString(coords)
    for rid, (tags, members) in rels.items():
        lines = [ways[k] for k in members if k in ways]
        if lines:
            add(tags, "relation/" + str(rid), sh.union_all(lines), "piste_members")
    return records


BASE = "https://services7.arcgis.com/xh3dsZbIkSAmWWRV/arcgis/rest/services/"
SUB = BASE + "Subdivisions/FeatureServer/0"
SEARCH = "https://www.arcgis.com/sharing/rest/search"


def query(url, **params):
    r = rb.checked(url, params=dict(f="json", **params), timeout=40)
    r.raise_for_status()
    data = r.json()
    assert "error" not in data
    return data


def check():
    site = next(s for s in sites() if s["rank"] == 41)
    assert site["id"] in read(W / "floors")
    ids = site["lots"]
    for lot in ids:
        one = dict(id=site["id"] + "-" + lot, lots=[lot])
        if not (W / (one["id"] + ".geo")).exists():
            save(W / (one["id"] + ".geo"), rb.collect(one))
    fields = "PARCELID,Subdivision,OwnerName,OwnerAddress1,OwnerAddress2,OwnerAddress3,OwnerCity,OwnerState,OwnerZipCode"
    with patch.object(requests, "get", rb.checked):
        anchors = list(
            n.w.raw(
                b.URL,
                fields.split(","),
                "PARCELID IN (" + ",".join(map(repr, ids)) + ")",
            )
        )
    assert {r["PARCELID"] for r, _ in anchors} == set(ids)
    records = mapped()
    names = set().union(*(v[3] for v in records))
    names.update(
        (
            "Big Sky Resort",
            "Boyne Resorts",
            "Yellowstone Club",
            "Red Lodge Mountain",
            "Aspects Big Sky",
        )
    )
    zoning = query(
        SEARCH, q='orgid:xh3dsZbIkSAmWWRV (zoning OR "zoning district")', num=100
    )
    layers = query(BASE + "PublicMap/FeatureServer")["layers"]
    out = {}
    for a, p in anchors:
        k = a["PARCELID"]
        projected = transform(project, p)
        rec = dict(
            entity=a["OwnerName"],
            addresses=[" ".join(str(a[t]) for t in fields.split(",")[3:] if a[t])],
        )
        match = any(classify(rec, dict(entity=name)) for name in names)
        postal = any(
            classify(rec, dict(entity="", addresses=v[-1])) == "address"
            for v in records
            if v[-1]
        )
        near = {}
        for key, kind, g, _, _ in records:
            d = projected.distance(g)
            if d < near.get(kind, {}).get("m", float("inf")):
                near[kind] = dict(
                    m=d, osm=key, intersection_m2=projected.intersection(g).area
                )
        trigger = bool(
            re.search(
                "SKI|RESORT|COUNTRY CLUB|PRIVATE CLUB", a["Subdivision"] or "", re.I
            )
        )
        with patch.object(requests, "get", rb.checked):
            subs = list(n.w.raw(SUB, ["FID"], box=p.bounds))
        cuts = [
            projected.intersection(transform(project, g)).area
            for _, g in subs
            if p.intersects(g)
        ]
        inside = any(v["intersection_m2"] > 0 for v in near.values())
        status = BLOCK if match or postal or inside or trigger else "rule10_unresolved"
        out[k] = dict(
            nearest=near,
            entity_match=match,
            postal_match=postal if any(v[-1] for v in records) else None,
            plat_terms=trigger,
            subdivision_intersections_m2=cuts,
            status=status,
        )
    report = dict(
        status=(
            BLOCK
            if any(x["status"] == BLOCK for x in out.values())
            else "rule10_unresolved"
        ),
        lots=out,
        distinct_blocks=len({n.ob.normalize(a["OwnerName"]) for a, _ in anchors}),
        osm_sha256=hashlib.sha256(PBF.read_bytes()).hexdigest(),
        osm_records=len(records),
        subdivision=SUB,
        zoning_search=SEARCH,
        zoning_hits=zoning["total"],
        public_map=BASE + "PublicMap/FeatureServer",
        public_layers=[r["name"] for r in layers],
        manual=[
            "County land-use zoning polygon not verified. Emergency service zones do not establish land use.",
            "Montana SOS parent, manager and developer checks blocked in #469. Manual affiliation review required.",
        ],
    )
    save(W / "screen", report)
    print(report["status"], report["zoning_hits"])


if __name__ == "__main__":
    from snowrecon_rank_mt53 import init

    init()
    check()
