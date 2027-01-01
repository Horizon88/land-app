"""Test actual operating run intersections as well as the broader ski area references."""

from budget100 import bounded

from alternate94 import *
from flags78 import CACHE
from retry100 import check
from aff81 import web
from datetime import date
from sources100 import BASE


def history(ids, sources):
    service = BASE + "BaseMap/Historical_Parcels_Pro/MapServer"
    data = get(service + "/layers", f="json")
    for layer in reversed(data["layers"]):
        cols = {v["name"] for v in layer.get("fields") or []}
        if not set(fields.split(",")) <= cols:
            continue
        url = service + "/" + str(layer["id"]) + "/query"
        sources["snapshot"] = dict(url=url, layer=layer["name"])
        q = get(
            url,
            f="json",
            outFields=fields,
            returnGeometry="false",
            where=ut63.clause(ids).replace("PARCEL_ID", "tax_id"),
        )
        assert not q.get("error") and not q.get("exceededTransferLimit")
        records = [v["attributes"] for v in q["features"]]
        return [
            identity(hits[0]) if len(hits) == 1 else ("", "")
            for i in ids
            for hits in [[v for v in records if clean(v["tax_id"]) == clean(i)]]
        ]
    sources["snapshot"] = dict(url=service, status="no full comparison fields")
    return [("", "") for i in ids]


def clean(v):
    return re.sub(r"[^A-Z0-9]", "", str(v or "").upper()).lstrip("0")


def lookup(i):
    if not i:
        return ("", "")
    try:
        soup = web.page("ownership-info", id=i)
        n = normalize(web.field(soup, "Owner") or "")
        m = web.field(soup, "Mailing") or ""
        # Reject partial strings. Match the normalized street, city, state and ZIP5.
        z = re.search(r"\b(\d{5})(?:-?\d{4})?\s*$", m)
        t = ut63.postal(m[: z.start()].replace("#", " UNIT ")) if z else ""
        return n, t + " " + z[1] if len(t.split()) >= 4 else ""
    except Exception:
        return ("", "")


def run():
    ids = ["16-012-0001", "16-012-0004"]
    hits = county(
        where="tax_id IN ("
        + ",".join(map(repr, ids + [i.replace("-", "") for i in ids]))
        + ")",
        returnGeometry="false",
    )
    targets = [identity(x["properties"]) for x in hits]
    assert len(targets) == 2 and len(set(targets)) == 1 and all(targets[0])
    names = ["Snowbasin", "Powder Mountain", "Cherry Peak", "Beaver Mountain"]
    runs = defaultdict(list)
    for line in (CACHE.parent / "honshu-retry/runs.geojson").open("rb"):
        if not line.startswith(b'{"geometry"') or not any(
            n.encode() in line for n in names
        ):
            continue
        f = json.loads(line.rstrip(b",\r\n"))
        if f["properties"].get("status") != "operating":
            continue
        for a in f["properties"].get("skiAreas") or []:
            for n in names:
                if n in str(a["properties"].get("name")):
                    runs[n].append(
                        sh.make_valid(sh.force_2d(sh.geometry.shape(f["geometry"])))
                    )
    assert set(runs) == set(names)
    geo = get_geo("Cache", ids)
    result = {}
    old = read("data/ut94/review.json")["pair"]["runs"]
    sources = {"Weber": web.BASE, "Cache": us72.COUNTY}
    for n, gs in runs.items():
        p = sh.geometry.GeometryCollection(gs)
        tree = sh.STRtree(gs)
        q = transform(project(4326, 32612), p)
        row = dict(runs=len(gs), gap_m={i: q.distance(g) for i, g in geo.items()})
        for c in (["Cache", "Weber"] if n in names[:2] else ["Cache"]):
            kw = dict(
                where="1=1",
                geometryType="esriGeometryEnvelope",
                geometry=",".join(map(str, p.bounds)),
                inSR=4326,
                outSR=4326,
                returnGeometry="true",
            )
            records = []
            missing = []
            if c == "Cache":
                data = county(**{k: v for k, v in kw.items() if k != "outSR"})
                for f in data:
                    if (
                        f.get("geometry")
                        and tree.query(
                            sh.make_valid(sh.geometry.shape(f["geometry"])),
                            predicate="intersects",
                        ).size
                    ):
                        v = identity(f["properties"])
                        records.append(v)
                        if not all(v):
                            missing.append(clean(f["properties"]["tax_id"]))
            else:
                data = get(
                    VIEW + "/query",
                    f="json",
                    outFields="PARCEL_ID,NAME_ONE,STREET,CITY_STATE,ZIPCODE",
                    **kw
                )
                assert not data.get("exceededTransferLimit")
                for f in data["features"]:
                    if (
                        f.get("geometry")
                        and tree.query(
                            sh.make_valid(geometry(f["geometry"])),
                            predicate="intersects",
                        ).size
                    ):
                        a = f["attributes"]
                        t = ut63.tuple_key(a["STREET"], a["CITY_STATE"], a["ZIPCODE"])
                        records.append(
                            (normalize(a["NAME_ONE"] or ""), " ".join(t or ()))
                        )
                        if not all(records[-1]):
                            missing.append(clean(a["PARCEL_ID"]))
            assert (
                len(records) == old[n][c]["records"]
                and len(missing) == len(records) - old[n][c]["complete"]
            )
            if not missing:
                continue
            # Reconstruct the public reference key and require a spatial intersection.
            lir = us72.LIR.replace("Cache", c)
            data = get(lir + "/query", f="json", outFields="PARCEL_ID", **kw)
            assert not data.get("exceededTransferLimit")
            spatial_ids = {
                clean(f["attributes"]["PARCEL_ID"]): f["attributes"]["PARCEL_ID"]
                for f in data["features"]
                if f.get("geometry")
                and tree.query(
                    sh.make_valid(geometry(f["geometry"])), predicate="intersects"
                ).size
            }
            if c == "Weber":
                with patch.object(
                    web, "get", lambda u, **kw: edges.get(u, params=kw)
                ), ThreadPoolExecutor(3) as pool:
                    vals = list(
                        pool.map(
                            lookup,
                            [
                                re.sub(r"\D", "", str(spatial_ids.get(i) or i))
                                for i in missing
                            ],
                        )
                    )
            else:
                vals = history([spatial_ids.get(i) or i for i in missing], sources)
                cols = [f["name"] for f in get(lir, f="json")["fields"]]
                assert not any(re.search("OWNER|MAIL", a, re.I) for a in cols)
            retry = check([[v] if any(v) else [] for v in vals], targets)
            row[c] = dict(
                retry=retry,
                requested=len(missing),
                lir_matches=sum(i in spatial_ids for i in missing),
                remaining=len(missing) - retry["complete"],
                records=len(records),
                complete=sum(all(v) for v in records),
                entity=any(v[0] == targets[0][0] for v in records),
                mail=any(v[1] == targets[0][1] for v in records),
            )
        result[n] = row
        print(n, row, flush=True)
        safe(result)
        write(
            W / "cache100",
            dict(checked=date.today().isoformat(), runs=result, sources=sources),
        )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
