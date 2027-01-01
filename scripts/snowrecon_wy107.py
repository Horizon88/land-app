"""Wyoming five-station evidence. Never supply a diagnostic to the search gates."""

from pathlib import Path
from collections import Counter
from unittest.mock import patch
import json
import snowrecon_overlap105 as prior
from snowrecon_overlap105 import read, save, sh, edge, transform, nw, gate, old, b, u, wy

us = gate.us
sl = us.sl
D = Path("data/snowrecon_us_wy107")
DOC = Path("docs/snowrecon_us/near-miss-wy")
W = Path("/tmp/wy107")
LABEL = "R1/R2 diagnostic — not adopted — not a pass"
SNOW = "SNODAS diagnostic — not R0 — not a pass"
NATIVE = {k: v for k, v in read(prior.D / "native.json").items() if v["region"] == "WY"}
BEST = "41171510003300"


def cached(key, url):
    return (sl.CACHE / key).read_text()


def audit():
    rows = read(prior.D / "WY-diff.json")
    released = [
        k[4:] for k, x in rows.items() if k.startswith("661:") and x["change"] == "newly eligible"
    ]
    assert len(released) == 259 and BEST not in released
    groups = {}
    register = []
    stations = {}
    with patch.object(sl, "fetch", cached):
        sites = sl.snotel_sites()
        inv = us.inventory()
        for key in released + [BEST]:
            row = rows["661:" + key]
            f = row["fit"]
            point = f["lat"], f["lon"]
            ladder = us.station_ladder(*point, "WY", "tetons")
            r = ladder["R0"]
            assert r["n"] == 5 and r["r2"] == f["r2"] and r["floor_m"] is None
            ids = [s["id"] for s in r["stations"]]
            group = "+".join(ids)
            model = sl.fit(r["stations"])
            crossing = (us.D_STAR - model["intercept"]) / model["slope"]
            groups[group] = dict(
                ids=ids,
                n=5,
                r2=r["r2"],
                floor_m=None,
                diagnostic_crossing_m=crossing,
                slope=model["slope"],
                intercept=model["intercept"],
                target=us.D_STAR,
            )
            audit = []
            for st in sites:
                k = st["stationTriplet"]
                km = sl.distance(point, (st["latitude"], st["longitude"]))
                if km > 70:
                    continue
                a = us.annual(k) if k in inv else None
                if not a:
                    raise ValueError("Review incomplete station " + k)
                stations[k] = dict(
                    ghcn=a["ghcn_id"],
                    seasons=a["years"],
                    elev_m=a["elev_m"],
                    snow_days=a["snow_days"],
                )
                assert (k in ids) == (km <= 60)
                audit.append(dict(id=k, km=km, reason="included" if km <= 60 else "> 60 km"))
            audit.sort(key=lambda x: x["km"])
            sixth = audit[5]
            assert sixth["km"] > 60
            c = row["coarse"]
            register.append(
                dict(
                    key=key,
                    centroid=point,
                    group=group,
                    audit=audit,
                    sixth=sixth,
                    n=r["n"],
                    r2=r["r2"],
                    floor_m=None,
                    status="floor_near_miss",
                    candidate=False,
                    diagnostics={
                        t: {a: ladder[t][a] for a in ("n", "r2", "floor_m")} for t in ("R1", "R2")
                    },
                    coarse=c,
                    boundary="within tolerance",
                    depth_m=row["depth_m"],
                    width_m=row["width_m"],
                    native=key in NATIVE,
                )
            )
    best = register.pop()
    register.sort(key=lambda x: (-(x["coarse"]["drop_m"] or -1), x["key"]))
    save(
        D / "register.json",
        dict(label=LABEL, groups=groups, stations=stations, rows=register, prior_near_miss=best),
    )
    print(
        groups,
        Counter(x["sixth"]["id"] for x in register),
        min(x["sixth"]["km"] for x in register),
        max(x["sixth"]["km"] for x in register),
    )


def terrain():
    import numpy as np
    from snowrecon_dd_west import classify

    prior.W = W
    w = prior.setup("WY")
    lots = sorted({i for key in NATIVE for i in key.split("+")})
    shapes = prior.export(w, b.URL, "parcelnb", lots)
    records = old.fetch_attrs(w, lots)
    verified = read(prior.D / "WY.json")
    owners = {}
    for i, g in shapes.items():
        assert prior.sp.source_hash(g) == verified[i]["sha256"] and not verified[i]["over"]
        save(w / "verify" / (i + ".private"), g.wkb_hex)
        names = {b.identity(a)[0] for a in records[i]}
        if len(names) == 1 and all(names):
            token = next(iter(names))
            owners[i] = dict(count=len(token), category=classify(" ".join(token)))
        else:
            owners[i] = dict(count=None, category="ownership_unverified")
    save(w / "owners", owners)
    save(w / "verified", verified)
    crossing = next(iter(read(D / "register.json")["groups"].values()))["diagnostic_crossing_m"]
    for k, v in NATIVE.items():
        folder = w / "survey" / "native" / k
        folder.mkdir(exist_ok=True, parents=True)
        save(folder / "catalog", dict(items=[dict(downloadURL=a["url"]) for a in v["proofs"]]))
    original = nw.measure

    def capture(folder, key, g, z, t, roads):
        r = original(folder, key, g, z, t, roads)
        assert not r["missing"] and r["fit"]["floor_m"] is None
        small = np.empty((z.shape[0] // 3, z.shape[1] // 3), dtype="float32")
        t3 = t * nw.a.Affine.scale(3)
        epsg = NATIVE[key]["grid"]["epsg"]
        nw.e.reproject(
            z,
            small,
            src_transform=t,
            src_crs=epsg,
            dst_transform=t3,
            dst_crs=epsg,
            src_nodata=np.nan,
            dst_nodata=np.nan,
            resampling=nw.e.Resampling.bilinear,
        )
        diag = nw.a.analyse(
            dict(nw.n.row(key, g), rule="diagnostic", road_m=r["road_m"], floor_m=crossing),
            (small.astype(float), t3),
        )
        assert diag["return_m"] == r["return_m"] == NATIVE[key]["measurement"]["return_m"]
        save(
            folder / "diagnostic",
            {
                k: diag[k]
                for k in ("vertical_m", "days", "reachable_ac", "reachable_vertical_m", "return_m")
            },
        )
        return r

    with patch.object(wy, "OUT", old.OUT), patch.object(nw, "measure", capture), patch.object(
        sl, "fetch", cached
    ):
        wy.lidar(sorted(NATIVE))


def land():
    from snowrecon_carbon83 import NCED, CLASS
    from pyproj import Transformer

    w = W / "WY"
    lots = {f.stem: sh.from_wkb(read(f)) for f in (w / "verify").glob("*.private")}
    area = sh.union_all(list(lots.values()))
    archive = edge.mt.CACHE / "wy-ranch/PADUS4_0_State_WY_GDB.zip"
    path = f"/vsizip/{archive}/PADUS4_0_StateWY.gdb"
    pad = []
    for name, _ in edge.pyogrio.list_layers(path):
        if "Easement" in name and "Comb" not in name:
            meta, _, raw, _ = edge.pyogrio.raw.read(path, layer=name, columns=[], bbox=area.bounds)
            project = Transformer.from_crs(meta["crs"], 5070, always_xy=True).transform
            pad.append(transform(project, sh.union_all(sh.make_valid(sh.from_wkb(raw)))))
    assert pad
    box = transform(edge.ll, area.envelope.buffer(30)).bounds
    nced = sh.union_all([transform(edge.xy, g) for _, g in nw.query(w, NCED, CLASS, bounds=box)])
    result = {}
    for k, g in lots.items():
        result[k] = dict(
            pad_easement_m2=g.intersection(sh.union_all(pad)).area,
            nced_m2=g.intersection(nced).area,
        )
    save(w / "easements", result)


def snow():
    import requests, tarfile
    import numpy as np
    import snowrecon_snodas as sn
    import snowrecon_cal74 as cal
    from datetime import date

    url = sn.url(date(2024, 1, 1))
    # Inspect archive member headers only, never download the daily grids.
    headers = read(W / "headers") if (W / "headers").exists() else []
    offset = sum(512 + 512 * ((h["size"] + 511) // 512) for h in headers)
    for _ in range(24):
        if all(
            any(product in h["name"] and h["name"].endswith(".dat.gz") for h in headers)
            for product in ["11034", "11036"]
        ):
            break
        before = u.guard()
        with requests.get(
            url, headers={"Range": f"bytes={offset}-{offset+511}"}, stream=True, timeout=30
        ) as response:
            block = response.raw.read(512)
            with (W / "log").open("a") as f:
                print(
                    json.dumps(dict(before=before, bytes=len(block), http=response.status_code)),
                    file=f,
                )
            if response.status_code != 206:
                break
            if not any(block):
                break
            member = tarfile.TarInfo.frombuf(block, "utf-8", "strict")
            headers.append(dict(name=member.name, size=member.size))
            save(W / "headers", headers)
            offset += 512 + 512 * ((member.size + 511) // 512)
            if all(
                any(product in h["name"] and h["name"].endswith(".dat.gz") for h in headers)
                for product in ["11034", "11036"]
            ):
                break
        save(W / "headers", headers)
    g = sh.geometry.shape(read(cal.sg.OUT)["card"]["geometry"])
    floor = next(iter(read(D / "register.json")["groups"].values()))["diagnostic_crossing_m"]
    points = {k: (v["fit"]["lat"], v["fit"]["lon"], floor) for k, v in NATIVE.items()}
    points["Sweet Grass Base+North+West"] = (
        g.centroid.y,
        g.centroid.x,
        gate.site_fit(g)["floor_m"],
    )
    for x in read(wy.DOC / "summary.json")["native"][:2]:
        f = x["fit"]
        assert f["n"] >= 6 and f["r2"] >= 0.4
        points[x["id"]] = (f["lat"], f["lon"], f["floor_m"])
    counts = sn.counts()
    results = {}
    get = requests.get

    def measured(*args, **kw):
        before = u.guard()
        r = get(*args, **kw)
        with (W / "log").open("a") as f:
            print(json.dumps(dict(before=before, bytes=len(r.content), http=r.status_code)), file=f)
        return r

    for key, (lat, lon, level) in points.items():
        r, c = sn.pixels(lat, lon)
        with patch.object(requests, "get", measured):
            height = sn.elevations(r, c)
        x = counts[r, c]
        keep = (height >= level) & np.isfinite(x)
        results[key] = dict(
            lat=lat,
            lon=lon,
            level_m=level,
            pixels=int(keep.sum()),
            context_days=float(x[keep].mean()) if keep.any() else None,
            median_peak_swe_mm=None,
            full_season_days=None,
        )
        save(
            W / "snow",
            dict(
                label=SNOW,
                url=url,
                headers=headers,
                years=sn.YEARS,
                rows=results,
                status="snodas: not_checked (noaadata.apps.nsidc.org, 2027-01-01) — full-season depth and SWE unavailable as spatial windows",
            ),
        )


def title():
    import requests
    import snowrecon_sale_title as sales
    from snowrecon_carbon86 import SOURCES

    w = W / "WY"
    wy.W = w
    lots = {k: wy.geometry(k) for k in NATIVE}
    subjects = [
        dict(id=k, state="WY", lots=k.split("+"), geometry=sh.geometry.mapping(g))
        for k, g in lots.items()
    ]
    sources, matched = sales.sales(subjects)
    result = {
        k: dict(
            sources=len(sources),
            as_of=r["checked_on"],
            inside=r["listed_count"],
            within_250m=len(r["matches"]),
        )
        for k, r in matched.items()
    }
    save(w / "sales", result)
    box = sh.union_all(list(lots.values())).bounds
    for label, url in [("acquisitions", sales.MLRS), ("historic_sales", sales.HIST)]:
        try:
            hits = list(nw.query(w, url, "OBJECTID", bounds=box))
            for k, g in lots.items():
                result[k][label] = sum(h.intersects(g) for _, h in hits)
        except (RuntimeError, requests.RequestException, ValueError, KeyError) as e:
            for k in lots:
                result[k][label] = type(e).__name__
        save(w / "sales", result)
    urls = dict(
        GLO=sales.GLO,
        MLRS=sales.MLRS,
        historic=sales.HIST,
        exchange=SOURCES["exchange"],
        state=SOURCES["state"],
        WYDOT=SOURCES["roads"],
        county="https://www.tetoncountywy.gov/",
        MVUM="https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_MVUM_02/MapServer?f=json",
    )
    summary = {}
    for label, url in urls.items():
        if label in ("MLRS", "historic"):
            continue
        before = u.guard()
        rec = dict(url=url, bytes=0)
        try:
            with requests.get(url, timeout=12, stream=True, allow_redirects=False) as resp:
                rec["http"] = resp.status_code
                raw = resp.raw.read(1500000)
                rec["bytes"] = len(raw)
                rec["literal_lot_matches"] = [i for i in read(w / "owners") if i.encode() in raw]
        except requests.RequestException as e:
            rec["error"] = type(e).__name__
        with (W / "log").open("a") as f:
            print(json.dumps(dict(before=before, bytes=rec["bytes"])), file=f)
        summary[label] = rec
        save(w / "pages", summary)


def publish():
    w = W / "WY"
    data = read(D / "register.json")
    bykey = {r["key"]: r for r in data["rows"] + [data["prior_near_miss"]]}
    snowdata = read(W / "snow")
    assert len(snowdata["rows"]) == 7
    save(D / "snow.json", snowdata)
    pages = read(w / "pages")
    assert "MVUM" in pages
    save(D / "sources.json", pages)
    control = json.loads((W / "cal").read_text().splitlines()[-1])
    assert control == read(Path("data/s2p90/control.json"))
    save(D / "control.json", control)
    checks = read(old.OUT / "checks.json")
    plans = read(old.OUT / "planning.json")["results"]
    rings = read(old.OUT / "rings.json")
    layouts = read(old.OUT / "layouts.json")
    cards = []
    for card in read(prior.DOC / "summary.json")["cards"]:
        k = card["id"]
        if k not in NATIVE:
            continue
        row = bykey[k]
        folder = w / "survey" / "native" / k
        x = read(folder / "outcome")
        assert x["proofs"] == NATIVE[k]["proofs"] and x["fit"] == NATIVE[k]["fit"]
        m = x["measurement"]
        assert m["missing"] == 0 and m["exposure"] == NATIVE[k]["measurement"]["exposure"]
        diag = read(folder / "diagnostic")
        level = data["groups"][row["group"]]["diagnostic_crossing_m"]
        sixth = row["sixth"]["km"]
        contacts = rings[layouts[k]["root"]]["contacts"]
        parcels = {}
        notes = []
        for i in k.split("+"):
            a = read(w / "owners")[i]
            e = read(w / "easements")[i]
            ops = checks["affiliation"]["comparisons"][i]
            assert ops == dict(complete=True, match=False) and checks["lots"][i]["irs"] is None
            zone = plans["Tetonzoning"][i]["codes"]
            subs = plans["Tetonsubdivisions"][i]["intersections"]
            layers = card["layers"][i]
            assert all(max(s["depth_m"], s["width_m"]) <= 5 for s in layers.values())
            parcels[i] = dict(
                contacts=contacts[i], party=a, easements=e, zone=zone, subdivisions=subs
            )
            source = ", ".join(
                f"{name} {v['depth_m']} / {v['width_m']} m" for name, v in layers.items()
            )
            flags = checks["lots"][i]
            notes.append(
                f"""- {i} has {len(contacts[i])} recorded contacts. Recorded party count {a['count']}, class {a['category']}. Depth / width by source is {source}. No clipping.
  - OpenSkiMap distance {card['operating'][i]['distance_m']} m. County zoning {', '.join(zone)}, mapped subdivision intersections {subs}. Built on {'flagged' if flags['built_on'] else 'unknown'}, high value {'flagged' if flags['high_value'] else 'unknown'}.
  - Mapped easement intersection is {e['pad_easement_m2']} m² in PAD-US and {e['nced_m2']} m² in NCED. Unmapped restrictions remain unknown."""
            )
        sale = read(w / "sales")[k]
        card.update(
            diagnostic=diag,
            crossing_m=level,
            sixth_km=sixth,
            parcels=parcels,
            sale_check=sale,
            context_days=snowdata["rows"][k]["context_days"],
        )
        cards.append(card)
        routes = m["routes"]
        av = m["exposure"]["avalanche_exposure"]
        travel = card["getting_there_km"]
        title = f"floor near miss (R0 n = 5; r² {row['r2']}): terrain {m['return_m']} m return, {m['relief_m']} m relief; diagnostic only, not a candidate"
        stationlines = "\n".join(
            f"- {s['id']} ({data['stations'][s['id']]['ghcn']}), {s['km']} km, {s['reason']}"
            for s in row["audit"]
        )
        summary = "\n".join(notes)
        (DOC / (k + ".md")).write_text(
            f"""# {title}

## {k}

Station 506:WY:SNTL is {sixth} km away, outside 60 km by {sixth-60} km. A sixth qualifying GHCN SNTL within 60 km is required. No adopted floor. No discretion.

{stationlines}

{LABEL}. See the [station seasons and fits](../../../data/snowrecon_us_wy107/register.json).

## USGS native 1 m

All {m['required']} required cells are present. Road gap {m['road_m']} m. Cat ascent {routes['cat']['line']['length_m']} m and descent {routes['return']['line']['length_m']} m both avoid sustained slopes above 35°. Tracked alternative unconfirmed. Return margin against 150 m is {m['margin_m']} m. Steep share {m['steep_pct']}%, longest run {m['steep_max_run_m']} m. The #453 flow screen finds {av['area_m2']} m² ({av['share_pct']}%) above the return, up to {av['steepest_deg']}°. This is an exposure warning.

At the five-station diagnostic crossing of {level} m, vertical is {diag['vertical_m']} m and capacity {diag['days']} days. Both remain unknown under R0. {SNOW}. Full-season depth and peak SWE unresolved.

## Forest corner and adjoining lots

[Adjoining ledger](../../../data/snowrecon_us_wy99/rings.json) · [Layout alternatives](../../../data/snowrecon_us_wy99/layouts.json)

Only shared edges join matching recorded parties. A point cannot connect parcels. The strongest single is 41171510003300. Adding 41171520003600 to 41171510003100 across 184.61670663619242 m of shared edge leaves the same 95.8763427734375 m return, so prefer the single. The other two anchors have no same-party extension.

{summary}

## Operating land and public records · 1 January 2027

Rule 10 unresolved. No operating footprint intersection, operating parcel tuple match or IRS eo_wy.csv club hit. Indirect control and developed resort subdivision status remain unknown. Proximity alone cannot clear the review.

Rule 7 unresolved. MLRS acquisition intersections {sale['acquisitions']}, historic sales intersections {sale['historic_sales']}. GLO returned 401 and the BLM exchange page returned 404. Patent reservations, deed limits, BLM and state board exchanges remain unknown. WYDOT 511, county and MVUM checks do not establish legal access, plowing or winter operation. The {sale['sources']} listing sources checked on {sale['as_of']} have {sale['inside']} inside and {sale['within_250m']} matches within 250 m. Sale status unknown. Packet unsent.

## Getting there · straight-line km

Airstrip {travel['strip']}, public airport {travel['public']}, airline airport {travel['airline']}, major airport {travel['major']}, town {travel['town']}, city ≥50k {travel['city50k']}, city ≥100k {travel['city100k']}.
"""
        )
    assert len(cards) == 4
    save(DOC / "summary.json", dict(cards=cards, snow=snowdata["rows"]))
    entries = [
        json.loads(line)
        for f in W.rglob("*")
        if f.name in ["log", "transfer"]
        for line in f.read_text().splitlines()
    ]
    meter = dict(
        bytes=sum(x["bytes"] for x in entries),
        minimum_before=min(x["before"] for x in entries),
        after=u.guard(),
        requests=len(entries),
        grids_remaining=len(list(W.rglob("*.tif"))) + len(list(W.rglob("*.npy"))),
    )
    assert (
        meter["bytes"] <= 2**30
        and meter["minimum_before"] >= 6 * 2**30
        and not meter["grids_remaining"]
    )
    save(D / "disk.json", meter)


if __name__ == "__main__":
    import sys

    W.mkdir(exist_ok=True)
    DOC.mkdir(exist_ok=True, parents=True)
    D.mkdir(exist_ok=True, parents=True)
    for stage in sys.argv[1:]:
        dict(audit=audit, terrain=terrain, land=land, snow=snow, title=title, publish=publish)[
            stage
        ]()
