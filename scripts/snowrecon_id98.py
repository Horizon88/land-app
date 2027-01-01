"""Idaho gap recovery and the next Washington parcel ledgers, public GET only."""

import hashlib
import json
import sys
from datetime import date
from unittest.mock import patch

import snowrecon_id95 as previous
from snowrecon_id95 import W, base, blocks, g, m, r, read, save, scan, sh, transform, u

D = previous.D.parent / "id98"
DAY = date.today().isoformat()
REGION = "Big Hole"


def query(url, **kwargs):
    # Bound the length of GET requests. Merge only complete, disjoint batches.
    if not url.startswith("https://") or "/usrsvcs/" in url:
        raise ValueError("Restricted or insecure parcel service")
    ids = kwargs.get("objectIds", "").split(",")
    if len(ids) > 90:
        batches = [
            query(url, **{**kwargs, "objectIds": ",".join(ids[i : i + 90])})
            for i in range(0, len(ids), 90)
        ]
        return {"features": [x for batch in batches for x in batch["features"]]}
    return g.get(url + "/query", **{"where": "1=1", **kwargs})


def setup():
    r.setup()
    D.mkdir(exist_ok=True)
    # Older ArcGIS builders call this adapter. All of their queries use GET here.
    m.post = query
    g.D = blocks.D = scan.D = previous.D = D
    scan.GROUPS = u.GROUPS = blocks.GROUPS = previous.GROUPS = {
        REGION: ["Clark"],
        "Albion": ["Cassia"],
    }


def box(key):
    i, j = map(int, key.split("_"))
    return sh.box(i / 10, j / 10, (i + 1) / 10, (j + 1) / 10)


def triage():
    areas = u.counties()
    gaps = {
        k: v
        for k, v in read(D.parent / "id95/Big-Hole/coverage.json")["windows"].items()
        if not v["valid"]
    }
    assert len(gaps) == 52 and all(not v["tiles"] for v in gaps.values())
    cassia = areas["Cassia"][1]
    for label, keys in [
        ("Big", gaps),
        (
            "Cassia",
            [
                f"{i}_{j}"
                for i in range(-1143, -1129)
                for j in range(419, 427)
                if cassia.intersects(box(f"{i}_{j}"))
            ],
        ),
    ]:
        save(W / label, {k: r.f.fit(box(k)) for k in keys})


def acquire():
    keys = [k for k, v in read(W / "Big").items() if v["n"] >= 5]
    area = sh.union_all([box(k) for k in keys]).envelope.buffer(0.11).envelope
    county = u.counties()["Clark"][1]
    assert all(county.intersects(box(k)) for k in keys)
    previous.get_dem(["n45w113"])
    with scan.dem("n45w113").open("rb") as stream:
        digest = hashlib.sha256()
        for buf in iter(lambda: stream.read(1048576), b""):
            digest.update(buf)
        (W / "hash").write_text(digest.hexdigest())
    src = read(D.parent / "id95/sources.json")["counties"]["Clark"]
    save(W / "schema", {"Clark": src})
    previous.acquire("Clark")
    for prefix, url, sql in [
        ("sma", u.c.park.SMA, "ADMIN_AGENCY_CODE NOT IN ('PVT','UND','UNK')"),
        ("idl", m.u.IDL, "MGMT_AGNCY='PRIVATE'"),
    ]:
        u.geom(url, sql, area, W / (prefix + "-" + REGION))
    sma, idl = [
        sh.STRtree(u.valid(u.source(W / (p + "-" + REGION)))) for p in ("sma", "idl")
    ]
    trees = base(False)
    with patch.object(u, "parcel_url", lambda name: src["url"]):
        u.tiles(
            REGION,
            "Clark",
            county.intersection(area),
            trees["pad"],
            trees["tribal"],
            sma,
            idl,
        )


def scan_windows():
    eligible = {
        tuple(map(int, k.split("_"))) for k, v in read(W / "Big").items() if v["n"] >= 5
    }

    # Iterate only eligible origins. Keep every adjacent tile available to
    # polygon() by key so screening never clips a route to the station mask.
    class Windows(dict):
        def __iter__(self):
            return iter(eligible)

    original = scan.files
    with patch.object(scan, "files", lambda region: Windows(original(region))):
        previous.triage(REGION)
    (W / "n45w113.tif").unlink(missing_ok=True)


def sources():
    old = read(D.parent / "id95/sources.json")["counties"]
    layer = old["Clark"]["url"].rsplit("/", 1)[0]
    layers = g.get(layer)["layers"]
    out = {
        "checked": DAY,
        "idl": m.u.IDL,
        "alternate": layer,
        "state": m.adapter.STATE[0],
    }
    fields = [x["name"] for x in g.get(m.u.IDL)["fields"]]
    out["idl_fields"] = [
        k for k in fields if k in ("MGMT_AGNCY", "AGNCY_NAME", "Owner", "Parcel_ID")
    ]
    for county in ["Lemhi", "Cassia"]:
        n = query(
            m.adapter.STATE[0], where=f"County='{county}'", returnCountOnly="true"
        )["count"]
        items = g.get(
            "https://www.arcgis.com/sharing/rest/search",
            q=f'title:"{county}" AND (parcel OR cadastral) AND type:"Feature Service"',
            num=100,
        )
        urls = sorted(
            {
                v["url"]
                for v in items["results"]
                if v.get("url")
                and county.lower() in v["title"].lower()
                and "parcel" in v["title"].lower()
            }
        )
        out[county] = {
            "state_count": n,
            "alternate_layers": [x["id"] for x in layers if county in x["name"]],
            "catalog": urls,
        }
        print(county, out[county], flush=True)
    url = old["Lemhi"]["url"]
    out["subset"] = {
        "url": url,
        "count": query(url, returnCountOnly="true")["count"],
        "fields": [f["name"] for f in g.get(url)["fields"]],
    }
    save(D / "sources.json", out)


def washington():
    deferred = read(r.D / "deferred.json")
    assert list(deferred) == sorted(deferred) and all(
        x["rank"] is None for x in deferred.values()
    )
    selected = dict(list(deferred.items())[:60])
    assert {x["county"] for x in selected.values()} == {"King"}
    ids = sorted({i for k in selected for i in k.split("+")})
    url = g.SERV["King"][0]
    fields = {x["name"] for x in g.get(url)["fields"]}
    assert {"PIN", "APPR_IMPR", "APPRLNDVAL"} <= fields and not any(
        "OWNER" in k for k in fields
    )
    roots = g.roots("King", ids)
    ledger = {}
    for i in ids:
        path = W / ("adj-" + i)
        if not path.exists():
            links, _ = g.contacts("King", {i: roots[i]})
            save(path, links[i])
        ledger[i] = read(path)
        print(i, len(ledger[i]), flush=True)
    values = query(
        url,
        where="PIN IN (" + ",".join(map(repr, ids)) + ")",
        outFields="PIN,APPR_IMPR,APPRLNDVAL",
        returnGeometry="false",
    )["features"]
    for i in ids:
        rows = [v["attributes"] for v in values if v["attributes"]["PIN"] == i]
        vals = [
            v["APPR_IMPR"] + v["APPRLNDVAL"]
            for v in rows
            if None not in (v["APPR_IMPR"], v["APPRLNDVAL"])
        ]
        roots[i][2]["high_value"] = max(vals) >= 1e6 if vals else None
    maps = g.screen("WA", roots, set())
    for x in maps.values():
        for f in ("operating_name", "irs_club", "record_match"):
            x[f] = None
    for key, row in selected.items():
        lots = key.split("+")
        row.update(
            status="ownership_unverified",
            source=url,
            contacts={i: ledger[i] for i in lots},
            lots={i: maps[i] for i in lots},
            excluded=any(maps[i]["land"] == g.gate.EXCLUDED for i in lots),
        )
    save(
        D / "wa.json",
        dict(sorted(selected.items(), key=lambda item: item[1]["excluded"])),
    )
    save(D / "deferred.json", dict(list(deferred.items())[60:]))
    g.statewide()


def maps():
    m.footprints()
    previous.resorts()


def terrain_catalog():
    from snowrecon_lidar_ept_path import TNM

    params = {
        "bbox": ",".join(
            map(str, sh.union_all([box(k) for k in read(W / "Big")]).bounds)
        ),
        "datasets": "National Elevation Dataset (NED) 1/3 arc-second Current",
        "max": 500,
    }
    response = r.b.rb.checked(TNM, params=params, timeout=45)
    response.raise_for_status()
    result = response.json()
    assert result["total"] == len(result["items"])
    products = {
        k: [x["downloadURL"] for x in result["items"] if k in x["downloadURL"].lower()]
        for k in ("n44w113", "n45w113")
    }
    save(
        D / "terrain.json",
        {
            "checked": DAY,
            "url": TNM,
            "params": params,
            "products": products,
            "downloaded": "n45w113",
            "sha256": (W / "hash").read_text().split()[0],
        },
    )


def reference():
    pins = read(W / "pins")
    old = read(D.parent / "west79/run.json")
    assert pins["ski_areas"] == old["map_sha256"]
    footprints = previous.resorts()
    q = footprints["Grand Targhee"]
    url = old["parcel_layers"]["WY"]
    d = query(
        url,
        geometry=",".join(map(str, q.bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        f="geojson",
        outFields="ownername1,ownername2",
    )
    hits = matches = 0
    for x in d["features"]:
        if not x["geometry"] or not q.intersects(
            sh.make_valid(sh.geometry.shape(x["geometry"]))
        ):
            continue
        hits += 1
        tokens = [scan.edge.ob.normalize(v or "") for v in x["properties"].values()]
        if any("targhee" in t for t in tokens if t):
            matches += 1
    print("Reference lots and label matches", hits, matches)
    save(
        D / "maps.json",
        {
            "checked": DAY,
            "hashes": pins,
            "wy_source": url,
            "intersecting": hits,
            "targhee_reference_hits": matches,
            "prior": old["references"]["Grand Targhee Resort"],
            "direct_name_checks": {
                name: any(
                    scan.edge.ob.normalize(name) in token for token in g.operating()
                )
                for name in previous.TARGETS
            },
        },
    )


def lemhi():
    subset = read(D / "sources.json")["subset"]
    rows = query(
        subset["url"], outFields="FID", outSR=4326, f="geojson", geometryPrecision=8
    )["features"]
    assert len(rows) == subset["count"]
    tree = sh.STRtree(
        u.valid([sh.geometry.shape(x["geometry"]) for x in rows if x["geometry"]])
    )
    out = {}
    for x in read(D.parent / "recovery93/Salmon/corridors.json"):
        if "Lemhi" not in x["counties"]:
            continue
        line = sh.LineString(x["line"])
        ids = tree.query(transform(scan.edge.ll, line), predicate="intersects")
        outside = line.difference(
            transform(scan.edge.xy, sh.union_all(tree.geometries[ids]))
        ).length
        out[str(x["rank"])] = {
            "checked": DAY,
            "source": "sources.json",
            "basis": x["basis"],
            "travel": x["travel"],
            "drop_m": x["drop_m"],
            "polygons": len(ids),
            "outside_m": outside,
            "status": "ownership_unverified" if len(ids) else "no_open_parcel_geometry",
        }
    save(D / "manual.json", out)


def flags():
    rows = read(D / "wa.json")
    ids = sorted(
        {
            e["lot"]
            for x in rows.values()
            for links in x["contacts"].values()
            for e in links
        }
    )
    parcels = {}
    for batch in r.c.a.chunks(ids, 16):
        parcels.update(g.roots("King", batch))
    for _, _, info in parcels.values():
        info["public"] = None
    for batch in r.c.a.chunks(ids, 16):
        vals = query(
            g.SERV["King"][0],
            where="PIN IN (" + ",".join(map(repr, batch)) + ")",
            outFields="PIN,APPR_IMPR,APPRLNDVAL",
            returnGeometry="false",
        )["features"]
        for i in batch:
            prices = [v["attributes"] for v in vals if v["attributes"]["PIN"] == i]
            totals = [
                x["APPR_IMPR"] + x["APPRLNDVAL"]
                for x in prices
                if None not in (x["APPR_IMPR"], x["APPRLNDVAL"])
            ]
            parcels[i][2]["high_value"] = max(totals) >= 1e6 if totals else None
    checks = g.screen("WA", parcels, set())
    for x in checks.values():
        for f in ("operating_name", "irs_club", "record_match"):
            x[f] = None
    for site in rows.values():
        for x in site["lots"].values():
            x["public"] = None
        for links in site["contacts"].values():
            for e in links:
                e.update(
                    public=None,
                    high_value=checks[e["lot"]]["high_value"],
                    land=checks[e["lot"]]["land"],
                )
    save(D / "wa.json", rows)
    save(
        D / "neighbours.json",
        dict(
            sorted(checks.items(), key=lambda item: item[1]["land"] == g.gate.EXCLUDED)
        ),
    )


def publish():
    coverage = read(D / "Big-Hole/coverage.json")
    old = read(D.parent / "id95/Big-Hole/coverage.json")["windows"]
    assert coverage["distinct_bottoms"] == 0, (
        "new corridors require parcel and native follow-up"
    )
    # Keep the original group label, with actual intersecting counties per window.
    with patch.object(
        u,
        "GROUPS",
        {"Big Hole": ["Clark", "Fremont", "Bonneville", "Madison", "Teton"]},
    ):
        counties = u.counties()
    windows = {}
    for key, fit in read(W / "Big").items():
        assert not old[key]["valid"] and not old[key]["tiles"]
        tile = f"n{int(key.split('_')[1]) // 10 + 1}w113"
        rec = {
            "cause": "terrain tile outside prior meter allocation",
            "tile": tile,
            "fit": fit,
            "counties": sorted(
                k for k, v in counties.items() if box(key).intersects(v[1])
            ),
        }
        if fit["n"] < 5:
            rec.update(status="floor_triage_skip", floor_triage=f"n={fit['n']}")
        else:
            scan_row = coverage["windows"][key]
            assert scan_row["valid"] == scan_row["core_cells"] and scan_row["sha256"]
            rec.update(status="screened", coverage=scan_row)
        windows[key] = rec
    save(D / "windows.json", windows)
    cassia = read(W / "Cassia")
    assert all(v["n"] < 5 for v in cassia.values())
    save(
        D / "cassia.json",
        {
            "checked": DAY,
            "status": "no_open_parcel_geometry",
            "prior_http": 403,
            "restricted_requests": 0,
            "source": "sources.json",
            "windows": {
                k: {
                    "fit": v,
                    "status": "floor_triage_skip",
                    "floor_triage": f"n={v['n']}",
                }
                for k, v in cassia.items()
            },
        },
    )
    cal = json.loads((W / "cal.log").read_text().splitlines()[-1])
    assert cal == read(g.ROOT / "data/s2p90/control.json")
    wa = read(D / "wa.json")
    contacts = {i: v for row in wa.values() for i, v in row["contacts"].items()}
    summary = {
        "checked": DAY,
        "bytes": int((W / "bytes").read_text()),
        "disk": [int(x.split()[0]) for x in (W / "df").read_text().splitlines()],
        "calibration": cal,
        "gate_sha256": r.c.SHA,
        "module": scan.PIN,
        "controls": read(D.parent / "id95/summary.json")["controls"],
        "alaska": "closed: no 1 m (Kenai 0 hits) + AWDB location-blocked (US runner / Actions billing)",
        "sites": len(wa),
        "roots": len(contacts),
        "contacts": sum(map(len, contacts.values())),
        "deferred": len(read(D / "deferred.json")),
        "native": 0,
    }
    assert summary["bytes"] <= 2**31 and min(summary["disk"]) >= 6 * 2**30
    save(D / "summary.json", summary)


if __name__ == "__main__":
    setup()
    steps = (
        triage,
        acquire,
        scan_windows,
        terrain_catalog,
        maps,
        reference,
        sources,
        lemhi,
        washington,
        flags,
        publish,
    )
    for step in steps:
        if not sys.argv[1:] or step.__name__ in sys.argv[1:]:
            step()
