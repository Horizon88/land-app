"""Compare identifiers only in memory. Export counts, classes and distances."""

from collect import prepare, ROWS, BW, WORK, Path, sh, guarded, t
import osmium as osm
import snowrecon_us34_follow as follow
from shapely.ops import transform
from pyproj import Transformer
import hashlib, re

PBF = Path.home() / ".cache/snowrecon/us-controls/montana.pbf"
project = Transformer.from_crs(4326, 32612, always_xy=True).transform
BLOCK = "not a lead: resort or club land"


def decision(affiliated, distance, plat, resort, missing):
    if (
        affiliated
        or (distance is not None and follow.base.inside(distance))
        or follow.base.built_out(plat, resort)
    ):
        return BLOCK
    return "unresolved" if missing else "clear"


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


SUPPLEMENT = (
    "Big Sky Resort",
    "Boyne Resorts",
    "Yellowstone Club",
    "Red Lodge Mountain",
    "Aspects Big Sky",
    "Spanish Peaks Mountain Club",
    "Moonlight Basin",
    "CrossHarbor",
    "CrossHarbor Capital Partners",
    "Maverick Mountain",
    "Maverick Mountain Ski Area",
    "Whitefish Mountain",
    "Whitefish Mountain Resort",
    "Winter Sports, Inc.",
    "Foley Entertainment Group",
)


DIRECTORY = (
    "https://tableau-ext.mt.gov/t/DOA/views/BusinessSearchW3P/BusinessSearch.csv"
)


def directory():
    """Send only public brand filters, never parcel attributes."""
    import csv, io
    from requests import RequestException

    # The public workbook uses a comma to separate exact filters.
    brands = [x for x in SUPPLEMENT if "," not in x]
    try:
        resp = guarded(
            DIRECTORY, params={"Business Name": ",".join(brands)}, timeout=35
        )
        resp.raise_for_status()
        rows = list(csv.DictReader(io.StringIO(resp.content.decode("utf-8-sig"))))
        if not rows or not all(
            row.get("PageCount") == "1"
            and follow.norm(row["Business Name"]) in {follow.norm(x) for x in brands}
            for row in rows
        ):
            return [], dict(url=DIRECTORY, status="incomplete")
        refs = [
            dict(
                entity=row["Business Name"],
                addresses=(
                    [row["Mailing Address"]] if row.get("Mailing Address") else []
                ),
            )
            for row in rows
        ]
        return refs, dict(
            url=DIRECTORY,
            status="directory only",
            http=resp.status_code,
            filters=len(brands),
            rows=len(rows),
            mailing_fields=sum(bool(r["addresses"]) for r in refs),
            brands=len({follow.norm(r["entity"]) for r in refs}),
        )
    except (RequestException, UnicodeError, KeyError) as err:
        return [], dict(url=DIRECTORY, status=type(err).__name__)


def main():
    from unittest.mock import patch
    import requests

    (WORK / "queries").mkdir(parents=True, exist_ok=True)
    with patch.object(requests, "get", guarded):
        _, geo = prepare()
    lots = {l: transform(project, v) for l, v in geo.items()}
    records = mapped()
    names = set().union(*(a for _, _, _, a, _ in records))
    # Public resort brands from the review remain in scope even if absent from OSM.
    names.update(SUPPLEMENT)
    refs, summary = directory()
    with osm.io.Reader(str(PBF)) as f:
        date = f.header().get("osmosis_replication_timestamp")
    fields = "PARCELID,Subdivision,OwnerName,OwnerAddress1,OwnerAddress2,OwnerAddress3,OwnerCity,OwnerState,OwnerZipCode"
    r = guarded(
        t.DNRC + "/query",
        params=dict(
            f="json",
            outFields=fields,
            where="PARCELID IN (" + ",".join(map(repr, lots)) + ")",
            returnGeometry="false",
        ),
        timeout=30,
    )
    r.raise_for_status()
    attrs = {v["attributes"]["PARCELID"]: v["attributes"] for v in r.json()["features"]}
    assert lots.keys() == attrs.keys()
    out = {}
    for lot, p in lots.items():
        a = attrs[lot]
        record = {
            "entity": a["OwnerName"],
            "addresses": [" ".join(str(a[k]) for k in fields.split(",")[3:] if a[k])],
        }
        plat = a["Subdivision"]
        trigger = bool(
            plat and re.search(r"SKI|RESORT|COUNTRY CLUB|PRIVATE CLUB", plat, re.I)
        )
        match = any(classify(record, {"entity": name}) for name in names)
        address_match = any(
            classify(record, {"entity": "", "addresses": addresses}) == "address"
            for *_, addresses in records
            if addresses
        )
        directory_hit = next(
            (rule for ref in refs if (rule := classify(record, ref))), None
        )
        closest = {}
        for key, kind, shape, _, _ in records:
            gap = p.distance(shape)
            if gap <= 100000 and gap < closest.get(kind, {}).get("m", float("inf")):
                closest[kind] = dict(osm=key, m=gap)
        out[lot] = dict(
            directory_match=directory_hit,
            nearest=closest,
            plat=bool(plat),
            resort_terms=trigger,
            map_name_match=match,
            map_postal_match=address_match if any(v[-1] for v in records) else None,
            affiliation="unresolved",
            operating_boundary_m=None,
            outcome=decision(
                match or address_match or directory_hit, None, bool(plat), trigger, True
            ),
        )
    t.save(
        WORK / "screen",
        dict(
            date=date,
            sha256=hashlib.sha256(PBF.read_bytes()).hexdigest(),
            scope="Montana extract, no affiliation radius. Permit and corporate coverage incomplete",
            directory=summary,
            candidates=len(records),
            strings=len(names),
            complete_postal_refs=sum(bool(v[-1]) for v in records),
            lots=out,
        ),
    )
    print(len(records), len(names), out)


if __name__ == "__main__":
    main()
