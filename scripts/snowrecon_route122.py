"""Lot 28 positive-edge search and bounded Kenai control audit."""

from pathlib import Path
from unittest.mock import patch
import json
from snowrecon_ak121 import p, q, a, sh, read, save, ROOT, D as prior, BASE

D = prior.parent / "snowrecon_us_route122"
W = Path("/tmp/sra122-UsaA")


def run(fn):
    D.mkdir(exist_ok=True)
    with patch.object(p, "D", D), patch.object(p, "W", W):
        if not W.exists():
            p.stage("start")
        fn()


def geometry(shapes, key):
    return a.transform(q.edge.ll, sh.union_all([shapes[i] for i in key.split("+")]))


def survey():
    rows = read(prior / "blocks.json")
    ids = {i for key in rows for i in key.split("+")}
    if not (W / "polys").exists():
        save(W / "polys", {i: g.wkb_hex for i, g in p.parcels(ids).items()})
    shapes = polys()
    old = read(p.US / "corners104/layouts.json")
    bounds = read(p.US / "corners104/boundary.json")
    links = read(p.US / "corners104/neighbours.json")[ROOT]
    edges = {}
    for i in ids:
        assert all(
            max(b["width_m"], b["depth_m"]) <= 5 for b in bounds[i]["sources"].values()
        )
        edges[i] = {}
        for j, v in links[i].items():
            if v["reason"] == "same group":
                hit = q.c.contact(shapes[i], shapes[j])
                assert hit["connected"] and hit["shared_m"] > 0
                edges[i][j] = hit["shared_m"]
    save(D / "edges.json", edges)
    out = {}
    with patch.object(p.old.gate.sl, "fetch", p.old.cached):
        for key in rows:
            g = geometry(shapes, key)
            f = a.gate.site_fit(g)
            assert all(f[i] == old[key]["fit"][i] for i in ["n", "r2", "floor_m"])
            print(
                key,
                f["n"],
                old[key]["road_m"],
                old[key].get("screen", {}).get("maximum_m"),
            )
            out[key] = dict(
                fit=f,
                sixth=p.old.station_rows(f["lat"], f["lon"])[5],
                road_m=old[key]["road_m"],
                status="floor_near_miss",
                lead=False,
                discretion=False,
            )
    save(W / "survey", out)
    print(
        a.rt.project(p.native.n.row("group", geometry(shapes, "+".join(sorted(ids)))))[
            1
        ].bounds
    )


def polys():
    return {i: sh.from_wkb(g) for i, g in read(W / "polys").items()}


def native():
    p.setup()
    shapes = polys()
    n = p.native
    label = "block"
    urls = next(iter(read(BASE / "finds.json").values()))["urls"]
    assert len(urls) == 1
    save(
        W / "jobs", {label: n.n.row(label, geometry(shapes, "+".join(sorted(shapes))))}
    )
    save(W / "block.json", urls)
    if not (W / "block.identity").exists():
        with patch.object(n, "chunk", p.chunk), patch.object(
            n.requests, "head", n.size
        ), patch.object(n.n.audit, "fetch_range", p.chunk):
            n.b.window(label)
    info = read(W / "block.info")
    assert not info["missing"]
    checks = read(W / "block.identity")
    assert all(x["resolution_m"] == 1 and not x["different"] for x in checks)
    save(D / "source.json", dict(url=urls[0], grid=info, identity=checks))


def shortlist(rows):
    # Root, only unmeasured pair, then one triple per new outside lot.
    # Final slot goes to the highest coarse span among the remaining pair joins.
    earlier = read(BASE / "roles.json")
    covered = set(earlier) | {
        v["original"] for k, v in read(BASE / "finds.json").items() if k in earlier
    }
    pending = set(rows) - covered
    coarse = read(p.US / "corners104/layouts.json")
    ordered = sorted(
        pending, key=lambda k: (len(k.split("+")), -coarse[k]["screen"]["maximum_m"], k)
    )
    used = {i for k in covered for i in k.split("+")}
    chosen = []
    for k in ordered:
        if k == ROOT or set(k.split("+")) - used:
            chosen.append(k)
            used.update(k.split("+"))
    return (chosen + [k for k in ordered if k not in chosen])[:6]


def routes():
    p.setup()
    shapes = polys()
    b = p.native.b.idaho.b
    rows = read(W / "survey")
    control = next(iter(read(BASE / "finds.json").values()))["sensitivity"]["fit"]
    results = read(D / "native.json") if (D / "native.json").exists() else {}
    for key in shortlist(rows):
        if key in results:
            continue
        g = geometry(shapes, key)
        capture = {}
        original = b.n.audit.analyse

        def collect(*args):
            value = original(*args)
            for mode in ("cat", "return_line"):
                route = value.get(mode)
                if route:
                    line = a.transform(q.edge.xy, sh.LineString(route["polyline"]))
                    capture[mode] = {
                        i: line.intersection(shapes[i]).length for i in key.split("+")
                    }
            save(W / (key + ".track"), capture)
            return value

        with patch.object(b.n.audit, "analyse", collect):
            b.replay(
                (
                    key,
                    dict(extension=False, county="block", fit=control),
                    sh.geometry.mapping(g),
                )
            )
        z = read(W / "results" / key)
        assert z["missing"] == 0
        m = {
            t: z[t]
            for t in [
                "return_m",
                "days",
                "steep_max_run_m",
                "pct_35p",
                "cat_clear",
                "return_line_clear",
                "road_m",
                "base_road_m",
                "required",
                "missing",
            ]
        }
        m.update(
            track_m=read(W / (key + ".track")),
            held_floor_m=control["floor_m"],
            diagnostic_only=True,
        )
        print(key, m, flush=True)
        results[key] = m
        save(D / "native.json", results)


def exposure():
    p.setup()
    shapes = polys()
    n = p.native
    results = read(D / "native.json")
    z, t, roads = n.b.idaho.b.grid("block")
    for k, r in results.items():
        g = geometry(shapes, k)
        epsg, geom, _ = a.rt.project(n.n.row(k, g))
        line = read(W / "results" / k)["line"]
        path = a.transform(n.n.w.projector(g.centroid.x)[0], sh.LineString(line))
        r["exposure"] = n.a.e.exposure(
            z, t, n.n.audit.geometry_mask([geom], z.shape, t, invert=True), path
        )
        print(k, r["exposure"]["area_m2"], flush=True)
        save(D / "native.json", results)


def role(track_m, before_road, after_road, before_days, after_days):
    if track_m > 0:
        return "track"
    if before_road > 1000 >= after_road:
        return "road_lot"
    if after_days is not None and before_days < 3 <= after_days:
        return "capacity_lot"
    return "centroid_only"


def sweet_grass():
    s = read(p.US / "sweetgrass/sweetgrass.json")
    west = a.transform(q.edge.xy, sh.geometry.shape(s["lots"]["west"]["geometry"]))
    rows = s["rows"]
    pair, trio, alt = [rows[k] for k in ("base-north", "base-north-west", "base-west")]

    def shared(row, key):
        return (
            a.transform(q.edge.xy, sh.LineString(row[key]["polyline"]))
            .intersection(west)
            .length
        )

    assert (
        alt["cat"]["polyline"][0] == trio["return_line"]["polyline"][-1]
        and alt["gates"]["transport"]["pass"]
    )
    args = pair["road_m"], trio["road_m"], pair["days"], trio["days"]
    track = shared(alt, "cat")
    save(
        D / "benchmark.json",
        dict(
            lots=[s["lots"][i]["parcel"] for i in ["base", "north", "west"]],
            before_days=pair["days"],
            after_days=trio["days"],
            before_road_m=pair["road_m"],
            after_road_m=trio["road_m"],
            main_cat_on_west_m=shared(trio, "cat"),
            main_return_on_west_m=shared(trio, "return_line"),
            capacity_alone=role(0, *args),
            alternative="base-west/cat",
            common_base=alt["cat"]["polyline"][0],
            alternate_cat_on_west_m=track,
            alternate_max_deg=alt["cat"]["max_deg"],
            role=role(track, *args),
            floor_m=trio["floor_m"],
            return_m=trio["return_m"],
            vertical_m=trio["vertical_m"],
            affiliation="unresolved",
        ),
    )


def ledger():
    rows = read(W / "survey")
    edges = read(D / "edges.json")
    fresh = read(D / "native.json")
    assert len(fresh) == 6 and all("exposure" in v for v in fresh.values())
    anchor = fresh[ROOT]
    earlier = read(BASE / "roles.json")
    prior_finds = read(BASE / "finds.json")
    coarse = read(p.US / "corners104/layouts.json")
    held = {}
    for key, values in earlier.items():
        v = prior_finds[key]
        test = v["sensitivity"]["measurement"]
        (added,) = v["sensitivity"]["added_proxy"]
        held[key] = dict(days=test["days"], return_m=test["return_m"])
        z = values[added]
        held[v["original"]] = dict(
            days=z["without_days"], return_m=z["without_return_m"]
        )
    for k, r in rows.items():
        r["lots"] = k.split("+")
        r["proxy_m"] = coarse[k]["screen"]["maximum_m"]
        r["roles"] = {}
        if k in fresh:
            r["source"] = "native.json"
        elif k in held:
            r.update(source="pilot120 fixed-floor diagnostic", diagnostic=held[k])
        else:
            r.update(
                source="10 m estimate only",
                reason="six replay limit, no new edge lot, five stations",
            )
        for i in r["lots"]:
            if i == ROOT:
                continue
            before = "+".join(j for j in r["lots"] if j != i)
            if before not in rows:
                continue
            origin = fresh.get(before, held.get(before))
            after = fresh.get(k, held.get(k))
            assert origin and origin["days"] >= 3 and anchor["base_road_m"] <= 1000
            # Test against the already available lot-28 route, including its road stop.
            track = sum(v[i] for v in fresh[k]["track_m"].values()) if k in fresh else 0
            if k in earlier:
                assert earlier[k][i]["return_on_lot_m"] == 0
            r["roles"][i] = dict(
                without=before,
                shared_m=sum(edges[i].get(j, 0) for j in before.split("+")),
                before_days=origin["days"],
                after_days=after["days"] if after else None,
                role=role(
                    track,
                    anchor["base_road_m"],
                    anchor["base_road_m"],
                    origin["days"],
                    after["days"] if after else None,
                ),
                basis=(
                    "new tracks"
                    if k in fresh
                    else "anchor route, no demonstrated additional track"
                ),
            )
        if k in earlier:
            base = prior_finds[k]["original"]
            r.update(
                sensitivity=dict(fit=r["fit"], sixth=r["sixth"]),
                effective_layout=base,
                fit=rows[base]["fit"],
                sixth=rows[base]["sixth"],
            )
        assert r["fit"]["n"] == 5 and r["fit"]["floor_m"] is None
    summarize(rows)
    sweet_grass()


def inventory():
    import xml.etree.ElementTree as et

    rows = read(BASE / "kenai.json")
    box = sh.union_all([sh.box(*v["bounds"]) for v in rows.values()]).bounds
    save(W / "bounds", list(box))
    base = "https://prd-tnm.s3.amazonaws.com/"
    for name, prefix in [
        ("opr", "StagedProducts/Elevation/OPR/Projects/AK_Kenai"),
        ("dem", "StagedProducts/Elevation/1m/Projects/AK_Kenai"),
    ]:
        xml = p.get(
            name,
            base,
            {"list-type": 2, "prefix": prefix, "delimiter": "/"},
            binary=True,
        )
        keys = [
            v.text for v in et.fromstring(xml).findall(".//{*}CommonPrefixes/{*}Prefix")
        ]
        print(name, keys)
        save(W / name, dict(url=base, prefix=prefix, keys=keys))
    for name, url, params in [
        (
            "ngs",
            "https://geodesy.noaa.gov/api/nde/bounds",
            dict(zip(["minlon", "minlat", "maxlon", "maxlat"], box)),
        ),
        (
            "dggs",
            "https://geoportal.dggs.dnr.alaska.gov/arcgis/rest/services/elevation/",
            dict(f="json"),
        ),
    ]:
        try:
            data = p.get(name, url, params)
            if name == "dggs":
                print(
                    [
                        r["name"]
                        for r in data["services"]
                        if any(
                            x in r["name"].lower()
                            for x in ["kenai", "seward", "moose", "pass", "chugach"]
                        )
                    ]
                )
            else:
                print(
                    type(data),
                    len(data),
                    (
                        list(data.keys())
                        if isinstance(data, dict)
                        else list(data[0]) if data else []
                    ),
                )
            save(W / name, data)
        except (OSError, ValueError) as exc:
            print(name, type(exc).__name__, str(exc)[:45])


def retry():
    import hashlib, subprocess
    import snowrecon_jeff_lpc as j
    from datetime import datetime

    target = D / "retry.json"
    assert not target.exists()
    v = read(BASE / "kenai.json")["03524009"]
    previous = [
        r
        for r in map(json.loads, (prior / "disk.jsonl").read_text().splitlines())
        if r.get("status") == 429
    ][-1]
    stamp = p.desk.df()["utc"]
    assert (
        datetime.fromisoformat(stamp) - datetime.fromisoformat(previous["utc"])
    ).total_seconds() > previous["retry_after"]
    record = dict(
        url=v["url"], when=stamp, status="unresolved", attempts=1, solver_run=False
    )
    save(target, record)
    try:
        data = p.get("Kenai 002603", v["url"], binary=True, cap=32 * 2**20)
    except OSError as exc:
        record.update(reason=str(exc))
        save(target, record)
        return
    p.guard()
    path = W / "tile.laz"
    path.write_bytes(data)
    meta = json.loads(subprocess.check_output([j.PDAL, "info", "--metadata", path]))[
        "metadata"
    ]
    save(
        W / "metadata",
        dict(
            url=v["url"],
            sha256=hashlib.sha256(data).hexdigest(),
            bytes=len(data),
            srs=meta["srs"]["proj4"],
            units=meta["srs"]["units"],
            count=meta["count"],
        ),
    )
    p.analyze(v)
    record.update(
        {
            k: v[k]
            for k in [
                "tile",
                "centers_3338",
                "support",
                "supported",
                "valid",
                "sampled",
                "classification",
                "unique_ground",
                "gate",
                "max_error_m",
                "reason",
            ]
        }
    )
    save(target, record)


def checks():
    from rasterio.warp import transform_bounds
    from concurrent.futures import ThreadPoolExecutor

    bbox = read(W / "bounds")
    out = dict(
        when=p.desk.df()["utc"],
        bounds=bbox,
        ngs_marks=len(read(W / "ngs")),
        ngs="https://geodesy.noaa.gov/api/nde/bounds",
        indexes=[read(W / t) for t in ["opr", "dem"]],
        surfaces={},
    )
    assert not out["ngs_marks"]
    if (D / "controls.json").exists():
        out["surfaces"] = read(D / "controls.json")["surfaces"]

    def layer(r):
        name = r["name"]
        if "bounds" in out["surfaces"].get(name, {}):
            return
        url = (
            "https://geoportal.dggs.dnr.alaska.gov/arcgis/rest/services/"
            + name
            + "/ImageServer"
        )
        row = out["surfaces"][name] = dict(url=url)
        try:
            cache = W / name.split("/")[-1]
            d = (
                read(cache)
                if cache.exists()
                else p.get("DGGS DTM", url, dict(f="json"))
            )
            e = d["extent"]
            ref = e["spatialReference"]
            wk = ref.get("latestWkid", ref.get("wkid"))
            coords = [e[i] for i in ["xmin", "ymin", "xmax", "ymax"]]
            crs = f"ESRI:{wk}" if wk and wk >= 100000 else wk
            if not wk:
                assert "NAD_1983_2011_StatePlane_Alaska_1_US_Feet" in ref["wkt2"]
                crs = 6394
                row["conversion"] = "Alaska zone 1 US survey feet to EPSG:6394 metres"
                coords = [v * 1200 / 3937 for v in coords]
            limits = transform_bounds(crs, 4326, *coords)
            row.update(
                bounds=list(limits),
                intersects=sh.box(*limits).intersects(sh.box(*bbox)),
                pixel=d["pixelSizeX"],
                wkid=wk,
            )
        except Exception as err:
            row.update(error=type(err).__name__)

    with ThreadPoolExecutor(2) as pool:
        list(
            pool.map(
                layer,
                [r for r in read(W / "dggs")["services"] if r["name"].endswith("_dtm")],
            )
        )
    save(D / "controls.json", out)
    print([r for r in out["surfaces"].values() if r.get("intersects", True)])


def summarize(rows):
    centers = {}
    for key, r in rows.items():
        full = r.get("sensitivity", r)
        fit = full["fit"]
        centers[key] = dict(audit=(round(fit["lon"], 7), round(fit["lat"], 7)))
        if key != ROOT and "sensitivity" not in r:
            assert all(x["role"] == "centroid_only" for x in r["roles"].values())
            r.update(
                sensitivity=dict(fit=fit, sixth=r["sixth"]),
                effective_layout=ROOT,
                fit=rows[ROOT]["fit"],
                sixth=rows[ROOT]["sixth"],
            )
        r["route_fit"] = rows[ROOT]["fit"]
    n = p.desk.a.nw.n
    with patch.object(n.access, "centers", return_value=centers):
        access = n.access.build(p.cache / "story/access", [])
    save(D / "travel.json", {k: n.travel(access, k) for k in centers})
    save(D / "layouts.json", rows)


def finalize_controls():
    c = read(D / "controls.json")
    assert all(x["intersects"] is False for x in c["surfaces"].values())
    old = read(BASE / "kenai.json")["03524006"]
    c.update(
        tnm=dict(
            endpoint=a.rt.TNM,
            dataset="Digital Elevation Model (DEM) 1 meter",
            urls=p.catalog(c["bounds"]),
        ),
        independent_controls=0,
        scope="002603 and 002614 only",
        previous={k: old[k] for k in ["url", "sampled", "valid", "supported"]},
        status="closed_by_data: no independent controls",
        solver_run=False,
    )
    assert not c["tnm"]["urls"]
    save(D / "controls.json", c)
    r = read(D / "retry.json")
    assert r["supported"] < 14 and not r["gate"]
    r["status"] = "incomplete ground support"
    save(D / "retry.json", r)


def finish():
    import snowrecon_ak121 as previous

    with patch.object(previous, "D", D):
        previous.finish()
