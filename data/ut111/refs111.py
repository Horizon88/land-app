from source111 import *
from bs4 import BeautifulSoup


def areas():
    src = next((s.CACHE.parent / "openskimap").glob("78b31b*.geojson"))
    names = {r["area"] for r in read("data/ut101/comparisons.json")}
    for line in src.open("rb"):
        if not line.startswith(b'{"geometry"') or not any(
            n.encode() in line for n in names
        ):
            continue
        f = json.loads(line.rstrip(b",\n\r"))
        p = f["properties"]
        if p.get("name") in names and p.get("status") == "operating":
            yield p["name"], sh.make_valid(
                sh.force_2d(sh.geometry.shape(f["geometry"]))
            )


def runs():
    groups = {"Powder Mountain": [], "Snowbasin": []}
    for line in (s.CACHE.parent / "honshu-retry/runs.geojson").open("rb"):
        if not line.startswith(b'{"geometry"') or not any(
            n.encode() in line for n in groups
        ):
            continue
        f = json.loads(line.rstrip(b",\n\r"))
        p = f["properties"]
        if p.get("status") != "operating":
            continue
        for area in p.get("skiAreas") or []:
            for n in groups:
                if n in str(area["properties"].get("name")):
                    groups[n].append(
                        sh.make_valid(sh.force_2d(sh.geometry.shape(f["geometry"])))
                    )
    for n, parts in groups.items():
        assert len(parts) == read("data/ut100/cache.json")["runs"][n]["runs"]
        yield n, sh.GeometryCollection(parts)


def missing(county, p):
    url, col, fields = {
        "Summit": (U, "SERIAL", ["OWNER", "ADDRESS1", "CITY", "STATE", "ZIP"]),
        "Cache": (
            C,
            "tax_id",
            ["owner_name", "owner_address1", "owner_city_state_zip"],
        ),
        "Weber": (a.VIEW, "PARCEL_ID", ["NAME_ONE", "STREET", "CITY_STATE", "ZIPCODE"]),
    }[county]
    # Geometry and join key only. No identity fields in the spatial index query.
    condition = " OR ".join(f"({f} IS NULL OR {f} = '')" for f in fields)
    if county == "Summit":
        condition += " OR (ZIP NOT LIKE '_____' AND ZIP NOT LIKE '_________' AND ZIP NOT LIKE '_____-____') OR OWNER IN ('UNKNOWN','REDACTED','PRIVATE','WITHHELD','N/A') OR CITY=' ' OR STATE=' '"
    if county == "Cache":
        condition += " OR (owner_city_state_zip NOT LIKE '% % _____' AND owner_city_state_zip NOT LIKE '% % _____-____' AND owner_city_state_zip NOT LIKE '% % _________') OR owner_address1=' '"
    kw = s.spatial(p)
    kw.pop("where")
    hits = query(url, col, condition, True, **kw)
    result = []
    for f in hits:
        if not f.get("geometry"):
            continue
        g = sh.make_valid(s.geometry(f["geometry"]))
        if g.intersection(p).area > 0 if county == "Summit" else g.intersects(p):
            result.append(f["attributes"][col])
    return result


from rules111 import verdict


def webref(key):
    page = BeautifulSoup(
        edges.get(
            s.web.BASE.replace("results", "ownership-info"),
            params=dict(id=re.sub(r"\D", "", key)),
        ).content,
        "html.parser",
    )
    n = s.normalize(s.web.field(page, "Owner") or "")
    m = s.web.field(page, "Mailing") or ""
    z = re.search(r"\b(\d{5})(?:-?\d{4})?\s*$", m)
    t = s.ut63.postal(m[: z.start()].replace("#", " UNIT ")) if z else ""
    return n, t + " " + z[1] if len(t.split()) >= 4 else ""


def supplement(key):
    for service, cols in [
        ("ParcelService", ["OwnershipTable_" + i for i in s.fields.split(",")]),
        ("Parcels", ["Serial"] + s.fields.split(",")[1:]),
        (
            "TaxParcels",
            [
                "PARCELID",
                "OWNERNME1",
                "PSTLADDRESS",
                "ADDRESS2",
                "PSTLCITY",
                "PSTLSTATE",
                "PSTLZIP5",
            ],
        ),
    ]:
        a = one(s.ROOT + service + "/FeatureServer/0", cols[0], key, ",".join(cols))
        if a:
            v = s.person(dict(zip(s.fields.split(","), [a[c] for c in cols])))
            if all(v):
                return v
    return False


def compare(job):
    name, c, i, target = job
    if not i:
        return dict(
            outcome="unresolved",
            reason="no serial or unique two-way polygon join",
            source="Summit 2024 + #664 spatial audit + SGID",
        )
    if c == "Summit":
        primary = identity(c, i)
        complete = primary if all(primary) else supplement(i)
        if complete:
            if verdict(target, complete) != "no_match":
                return dict(
                    outcome=verdict(target, complete),
                    source="Summit 2024 or alternate",
                    reason="operating area comparison requires review",
                )
            return
        v = one(
            s.ROOT + "Parcels_for_Affordable_Housing/FeatureServer/23",
            "Serial",
            i,
            "Serial,Owner",
        )
        ref = (s.normalize(v["Owner"]) if v and v["Owner"] else "", "")
        src = "Summit 2024, ParcelService, Parcels, TaxParcels and housing"
    elif c == "Weber":
        ref = webref(i)
        src = "Weber GeoGizmo and parcel viewer"
    else:
        ref = identity(c, i)
        src = "Cache current parcels and #659 historical check"
    layer = s.us72.LIR.replace("Cache", c)
    sgid = one(layer, "PARCEL_ID", i, "PARCEL_ID")
    outcome = verdict(target, ref)
    return dict(
        outcome=outcome,
        source=src + " + SGID",
        exact_sgid_key=bool(sgid),
        entity_available=bool(ref[0]),
        mail_available=bool(ref[1]),
        entity_match=bool(ref[0] and ref[0] == target[0]),
        mail_match=bool(ref[1] and ref[1] == target[1]),
        reason=(
            "complete comparison"
            if outcome != "unresolved"
            else (
                "missing mailing tuple"
                if ref[0] and not ref[1]
                else "incomplete entity or mailing evidence"
            )
        ),
    )


def run():
    rows = []
    for site, groups in [(SUMMIT, areas), (CACHE, runs)]:
        target = targets(site)
        for name, p in groups():
            for c in (["Summit"] if site == SUMMIT else ["Cache", "Weber"]):
                ids = missing(c, p)
                if not ids:
                    continue
                out = []
                print(name, c, len(ids), flush=True)
                with ThreadPoolExecutor(3) as pool:
                    for r in pool.map(compare, [(name, c, i, target) for i in ids]):
                        if r:
                            out.append(r)
                print(
                    name,
                    len(out),
                    sum(r["entity_available"] for r in out if "entity_available" in r),
                    flush=True,
                )
                for j, r in enumerate(out):
                    rows.append(dict(area=name, county=c, observation=j + 1, **r))
                write(W / "refs", rows)
    return rows


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        try:
            rows = run()
            assert len(rows) == 44
            write(D / "comparisons.json", rows)
        except Exception as e:
            import traceback

            print(
                error(e),
                [(x.name, x.lineno) for x in traceback.extract_tb(e.__traceback__)],
            )
            raise SystemExit(1)
