"""Evidence only. Private grouping keys exist exclusively in process memory."""

from datetime import date
from concurrent.futures import ThreadPoolExecutor
import sys, json
from shapely.ops import transform
import shapely as sh
import snowrecon_review84 as v
from snowrecon_review84 import read, save, b, gate, rb, idaho, US, ROOT, DATA
import snowrecon_subsurface as sub
from snowrecon_sweetgrass import EASEMENTS
from snowrecon_lidar_ept_path import TNM

W = ROOT / ".west/site87"
OUT = US / "site87"
grass = read(v.OUT / "grass.json")
close = read(US / "sweetgrass/close.json")
reviews = {k: x for k, x in grass["layouts"].items() if x["decision"] == "review"}
base = close["layouts"]["base-east"]["lots"][0]
day = str(date.today())


def start(name):
    global work
    work = W / name
    work.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(exist_ok=True)
    b.W = work
    b.init()


def lots(ids):
    from snowrecon_dd_mt import classify

    rows = v.a.post(
        "MT",
        where="PARCELID IN (" + ",".join(map(repr, sorted(ids))) + ")",
        outFields="PARCELID,OwnerName",
        geometryPrecision=9,
        outSR=4326,
        f="geojson",
    )["features"]
    classes = {}
    blocks = {}
    groups = {}
    geo = {}
    for f in rows:
        a = f["properties"]
        i = a["PARCELID"]
        token = v.edge.ob.normalize(a["OwnerName"] or "")
        classes[i] = classify(a["OwnerName"] or "")
        assert token
        groups[i] = blocks.setdefault(token, len(blocks) + 1)
        geo[i] = sh.make_valid(sh.geometry.shape(f["geometry"]))
    assert set(geo) == set(ids)
    save(work / "classes", classes)
    return groups, geo


def layer(job):
    name, (url, fields) = job
    dest = work / name
    if dest.exists():
        return
    for attempt in range(3):
        try:
            data = idaho.m.post(
                url,
                f="geojson",
                geometry=",".join(map(str, extent)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                outSR=4326,
                spatialRel="esriSpatialRelIntersects",
                outFields=fields,
                geometryPrecision=9,
            )
            save(dest, data["features"])
            print(name, len(data["features"]), flush=True)
            return
        except Exception as e:
            print(name, type(e).__name__, flush=True)


def acquire():
    global extent
    start("land")
    ids = (
        {i for row in reviews.values() for i in row["lots"]}
        | set(close["layouts"]["base-east"]["lots"])
        | set(close["layouts"]["base-north-west"]["lots"])
    )
    groups, geo = lots(ids)
    save(work / "groups", groups)
    save(work / "geo", {k: sh.geometry.mapping(x) for k, x in geo.items()})
    extent = sh.union_all(list(geo.values())).bounds
    layers = dict(
        lease=(sub.FED["oil_gas"], "CSE_DISP"),
        mineral=sub.ESTATE["MT"],
        state=(close["sources"]["state"]["url"], "OBJECTID"),
        legacy=(EASEMENTS["state"], "OBJECTID"),
        mlr=(EASEMENTS["mlr"], "OBJECTID"),
        pad=(close["sources"]["pad"]["url"], "Des_Tp"),
        exchange=(close["sources"]["exchange"]["url"], "FID"),
        acq=(close["sources"]["acq"]["url"], "OBJECTID"),
        plss=(close["sources"]["plss"]["url"], "FRSTDIVID"),
    )
    save(work / "sources", {k: x[0] for k, x in layers.items()})
    with ThreadPoolExecutor(5) as ex:
        list(ex.map(layer, layers.items()))


def classification(groups):
    return (
        "same_owner_alternative" if len(set(groups)) == 1 else "multi_owner_assemblage"
    )


def dossier():
    from snowrecon_easement_labels import label

    start("land")
    sources = read(work / "sources")
    groups = read(work / "groups")
    classes = read(work / "classes")

    def project(p):
        return transform(sub.PROJECT, sh.segmentize(p, 0.0001))

    geo = {i: sh.geometry.shape(g) for i, g in read(work / "geo").items()}
    layers = {
        k: [
            (sh.make_valid(sh.geometry.shape(x["geometry"])), x["properties"])
            for x in read(work / k)
        ]
        for k in sources
    }
    projected = {
        k: [(project(g), a) for g, a in arr]
        for k, arr in layers.items()
        if k != "mineral"
    }
    ledger = {}
    for i, p in geo.items():
        q = project(p)

        def area(k, condition=lambda a: True):
            return q.intersection(
                sh.union_all(
                    [g for g, a in projected[k] if condition(a) and g.intersects(q)]
                )
            ).area

        lease = area("lease", lambda a: a["CSE_DISP"] == "Authorized")
        mineral = sub.estate("MT", p, layers["mineral"], sources["mineral"])
        section = max(projected["plss"], key=lambda item: q.intersection(item[0]).area)[
            1
        ]["FRSTDIVID"]
        cited = close["title"]["glo"].get(i)
        if cited:
            assert cited["section"] == section
        ledger[i] = dict(
            block=groups[i],
            recorded_class=classes[i],
            same_as_base=groups[i] == groups[base],
            area_m2=q.area,
            authorized_m2=lease,
            lease_share=lease / q.area,
            case_status="Authorized" if lease else "no mapped authorized overlap",
            federal_mineral_share=mineral["share"],
            codes=mineral["codes"],
            section=section,
            glo=(
                cited["status"]
                if cited
                else "unknown · PLSS section only, GLO patent unverified"
            ),
            mlrs_acquisition_m2=area("acq"),
            usfs_archive_m2=area("exchange"),
            easement_m2={k: area(k) for k in ["state", "legacy", "mlr"]}
            | dict(pad=area("pad", lambda a: a["Des_Tp"] == "HCAE")),
            flags=grass["checks"][i],
        )
    exposure = read(DATA / "snowrecon_us_exposure/measurements.json")["alternatives"][
        "MT-4794AFC2C63919B1"
    ]
    rows = {}
    for k in ["base-north-west", "base-east", *reviews]:
        alt = k in reviews
        row = reviews[k] if alt else close["layouts"][k]
        m = row["measurement"] if alt else row
        ids = row["lots"]
        area_sum = sum(ledger[i]["area_m2"] for i in ids)
        e = label(
            {
                l: dict(
                    pct=100 * sum(ledger[i]["easement_m2"][l] for i in ids) / area_sum,
                    holder_class="unknown",
                )
                for l in ledger[base]["easement_m2"]
            },
            True,
        )
        blocks = {groups[i] for i in ids}
        rows[k] = dict(
            lots=ids,
            blocks=sorted(blocks),
            count=len(blocks),
            same_as_base=blocks == {groups[base]},
            classification=classification(blocks) if alt else "cited #404",
            lease_share=sum(ledger[i]["authorized_m2"] for i in ids) / area_sum,
            easement=e,
            exposure=(
                row["exposure"]
                if alt
                else exposure["+".join(sorted(ids))]["avalanche_exposure"]
            ),
            **{
                x: m[x]
                for x in [
                    "return_m",
                    "vertical_m",
                    "days",
                    "road_m",
                    "pct_35p",
                    "steep_max_run_m",
                ]
            }
        )
        if alt:
            assert row["land"] == "unresolved" and row["boundary_ok"]
            rows[k].update(
                hold="Unresolved resort or club affiliation. Manual property cards and mapped distance remain with Edmund.",
                rule10="Sweet Grass alternative, rule 10 pending (Edmund)",
                fit=row["fit"],
                boundary_ok=row["boundary_ok"],
                travel=row["travel_km"],
                cat_clear=m["cat_clear"],
                descent_clear=m["return_line_clear"],
                base_road_m=m["base_road_m"],
                same_return_line_as_east=row["return_line"]
                == close["layouts"]["base-east"]["return_line"]["polyline"],
                neighbours={
                    i: grass["ledger"][i]["neighbours"] for i in row["objects"]
                },
                sale="unknown",
                legal="unknown",
                winter="unknown",
                deeds="unknown",
                promote=False,
            )
    d = dict(
        checked=day,
        sources=sources,
        ledger=ledger,
        layouts=rows,
        prior=close["checked_on"],
        listing=close["title"]["listing"],
        road_reference={
            k: close["route"][k]
            for k in [
                "winter",
                "legal",
                "total_m",
                "nearest_published_plowed_m",
                "evidence",
            ]
        },
        chain=[
            {k: x[k] for k in ["jurisdiction", "length_m", "winter"]}
            for x in close["route"]["segments"]
        ],
        roads={k: close["sources"][k]["url"] for k in ["county", "MDT", "plow"]},
    )
    save(OUT / "sites.json", d)
    for k, x in rows.items():
        print(
            k,
            x["classification"],
            x["lease_share"],
            x["easement"]["percentage"],
            x.get("same_return_line_as_east"),
        )


def gaps():
    from unittest.mock import patch

    start("grids")
    reg = read(b.DOC / "regional.json")
    rows = read(v.OUT / "field.json")["layouts"]
    index = {}
    for k, r in rows.items():
        if "attempted_grid" in r:
            name = r["attempted_grid"]
            index.setdefault(name, []).append(k)
            reg["missing_grids"][name] = r["grid_info"]
            reg["layouts"][name] = r
    v.W = work
    if not (work / "coverage").exists():
        with patch.object(v, "read", return_value=reg):
            v.ladder()
    data = read(work / "coverage")
    for name, keys in index.items():
        item = data.pop(name)
        for k in keys:
            data["#609/" + k] = dict(
                item,
                lots=rows[k]["lots"],
                travel=rows[k]["travel_km"],
                shared_grid=name,
            )
    for x in data.values():
        x["reason"] = (
            "Only the incomplete Phase 5 DEM is indexed. Phase 6 point clouds and state alternatives lack two independent controls."
        )
        x["flags"] = {
            lot: rows[key]["property_flags"][lot]
            for key in index.get(x.get("shared_grid"), [])
            if rows[key]["lots"] == x["lots"]
            for lot in x["lots"]
        }
        if not x["flags"]:
            x["flags"] = {
                lot: {t: reg["checks"][lot][t] for t in ("built", "high_value")}
                for lot in x["lots"]
            }
    tag = "n50w111"
    url = read(v.DATA84 / "bounds.json")["tiles"][tag]["url"]
    import requests

    rb.disk()
    response = requests.head(url, timeout=35)
    dataset = "National Elevation Dataset (NED) 1/3 arc-second"
    params = dict(
        bbox="-110.99999,49.00001,-110.00001,49.99999",
        datasets=dataset,
        max=500,
        outputFormat="JSON",
    )
    j = rb.checked(TNM, params=params, timeout=45).json()
    print(str(j)[:280], flush=True)
    assert j["total"] == len(j["items"])
    matches = sorted({i["downloadURL"].split("/")[-1] for i in j["items"]})
    save(
        OUT / "gaps.json",
        dict(
            checked=day,
            grids=data,
            tile=tag,
            url=url,
            http=response.status_code,
            index=TNM,
            params=params,
            products=matches,
            windows=[
                k
                for k, x in read(v.DATA84 / "windows.json").items()
                if x.get("missing_tiles")
            ],
        ),
    )


def recovery():
    start("recovery")
    audit = read(v.OUT / "review.json")
    (item,) = audit["attention"].values()
    src = read(ROOT / item["source"])
    parent_ids = set(item["lots"])
    additions = {
        k: r for k, r in src["layouts"].items() if parent_ids < set(k.split("+"))
    }
    groups, geo = lots(set(src["graph"]))
    out = {}
    for k, x in additions.items():
        ids = k.split("+")
        fit = gate.site_fit(sh.union_all([geo[i] for i in ids]))
        assert x["status"] == "measured" and x["connected"] and len(ids) == 5
        assert x["windows"] == item["labels"] and len({groups[i] for i in ids}) == 1
        vertical = (
            max(
                0,
                min(
                    x["gates"]["vertical"]["value"],
                    x["vertical_m"] + src["floor_m"] - fit["floor_m"],
                ),
            )
            if fit["status"] == "qualified"
            else None
        )
        out[k] = dict(
            lots=ids,
            grouping=classification([groups[i] for i in ids]),
            fit=fit,
            vertical_m=vertical,
            previous_m=x["vertical_m"],
            restored=vertical is not None and vertical >= 150,
            return_m=x["return_m"],
            days=x["days"],
            travel=x["travel_km"],
            cat=x["cat_clear"],
            descent=x["return_clear"],
            run_m=x["steep_max_run_m"],
            pct_35p=x["pct_35p"],
            road_m=x["road_m"],
            windows=x["windows"],
            boundary={i: src["neighbours"][i]["overlap"] for i in ids},
        )
        print(k, vertical, fit["floor_m"], out[k]["grouping"])
    save(
        OUT / "recovery.json",
        dict(
            checked=day,
            parent=item,
            old_fit=audit["fits"][str(item["old"])],
            own_fit=audit["fits"][str(item["own"])],
            source=src["source"],
            graph=src["graph"],
            additions=out,
            shortfall_m=-item["margin_m"],
            promote=False,
        ),
    )


def east():
    import numpy as np, rasterio as rio, requests
    from rasterio.features import geometry_mask
    from rasterio.windows import Window

    start("east")
    proof = read(v.DATA84 / "bounds.json")
    tasks = proof["windows"]

    def tile(t):
        dest = work / t
        if dest.exists():
            return
        url = (
            proof["tiles"][t]["url"]
            .replace("/13/", "/1/")
            .replace("USGS_13_", "USGS_1_")
        )
        for attempt in range(3):
            try:
                rb.disk()
                with requests.get(url, stream=True, timeout=60) as res:
                    res.raise_for_status()
                    size = int(res.headers["Content-Length"])
                    v.n.locked_reserve(size)
                    buf = res.content
                    assert len(buf) == size
                break
            except requests.RequestException:
                if attempt == 2:
                    raise
        peaks = {}
        with rio.MemoryFile(buf) as mem, mem.open() as src:
            for k, x in tasks.items():
                if t not in x["tiles"]:
                    continue
                i, j = map(int, k.split("_"))
                polygon = transform(
                    v.edge.ll,
                    sh.segmentize(
                        sh.box(i * 12000, j * 12000, (i + 1) * 12000, (j + 1) * 12000),
                        250,
                    ),
                )
                w = src.window(*polygon.bounds)
                l, h = max(0, int(w.col_off)), max(0, int(w.row_off))
                width = min(src.width, int(w.col_off + w.width) + 1) - l
                height = min(src.height, int(w.row_off + w.height) + 1) - h
                if min(width, height) <= 0:
                    continue
                w = Window(l, h, width, height)
                a = src.read(1, window=w, masked=True).filled(-np.inf)
                tr = src.window_transform(w)
                a[geometry_mask([polygon], out_shape=a.shape, transform=tr)] = -np.inf
                if np.isfinite(a.max()):
                    y, x = np.unravel_index(a.argmax(), a.shape)
                    peaks[k] = [float(a.max()), *tr * (x + 0.5, y + 0.5)]
        save(dest, dict(url=url, peaks=peaks))
        print(t, len(peaks), flush=True)

    tags = sorted({t for x in tasks.values() for t in x["tiles"]})
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(tile, tags))
    sources = {t: read(work / t) for t in tags}
    rows = {}
    for k, x in tasks.items():
        points = [
            (sources[t]["peaks"][k], t) for t in x["tiles"] if k in sources[t]["peaks"]
        ]
        if not points:
            rows[k] = dict(reason="no valid core sample")
            continue
        (z, lon, lat), t = max(points)
        f = gate.site_fit(sh.Point(lon, lat))
        rows[k] = dict(
            high_m=z,
            source=t,
            fit=f,
            reason=(
                "floor_triage: n=" + str(f["n"])
                if f["n"] < 5
                else "S2 upper bound #609"
            ),
            bound=x,
        )
    save(
        OUT / "east.json",
        dict(sources={t: x["url"] for t, x in sources.items()}, windows=rows),
    )


def diligence():
    import gzip, hashlib
    from urllib.parse import urlsplit

    start("diligence")
    geo = {
        i: transform(sub.PROJECT, sh.geometry.shape(p))
        for i, p in read(W / "land/geo").items()
    }
    sites = {
        k: sh.union_all([geo[i] for i in row["lots"]]) for k, row in reviews.items()
    }
    fresh = {i for row in reviews.values() for i in row["lots"]} - close["title"][
        "glo"
    ].keys()
    b.resort(sorted(fresh), "result")
    checks = read(work / "result")
    labels = {x["area"] for x in grass["operating"]}
    refs = [
        idaho.reference((name, p, "MT"))
        for name, p in idaho.maps()
        if name in labels and p.area
    ]
    tuples = {pair for _, pairs in refs for pair in pairs if all(pair)}
    for f in b.fetchlots(sorted(fresh)):
        prop = f["properties"]
        pair = idaho.identity("MT", prop)
        x = checks[prop["PARCELID"]]
        x["operating_name_hit"] = x.pop("operator_match_exact")
        x.update(full_tuple_available=all(pair), full_tuple_match=pair in tuples)
        assert not x["full_tuple_match"] and x["land"] != gate.EXCLUDED
    out = []
    for path in sub.t.listing_sources():
        file = ROOT / path
        if not file.exists():
            continue
        raw = file.read_bytes()
        rows = json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw)
        hits = {k: [] for k in sites}
        count = 0
        for row in rows:
            if (
                row.get("cf") != "USA"
                or not urlsplit(row.get("u") or "").netloc
                or "google.com" in row["u"]
            ):
                continue
            count += 1
            lon, lat = [sub.t.number(row.get(i)) for i in ("lon", "lat")]
            if lon is None or lat is None or not (-112 < lon < -108 and 44 < lat < 48):
                continue
            pt = sh.Point(*sub.PROJECT(lon, lat))
            for k, g in sites.items():
                if g.distance(pt) <= 250:
                    hits[k].append(g.distance(pt))
        out.append(
            dict(
                path=path,
                sha256=hashlib.sha256(raw).hexdigest(),
                checked=day,
                records=count,
                within250_m=hits,
            )
        )
    save(
        OUT / "sources.json",
        dict(
            checked=day,
            checks=checks,
            irs=idaho.old.ut.IRS.replace("_ut.", "_mt."),
            operating=[x for x, _ in refs],
            sales=out,
        ),
    )


def stats():
    runs = {}
    for folder in sorted(W.iterdir()):
        samples = list(map(int, (folder / "disk").read_text().split()))
        runs[folder.name] = dict(
            minimum_free=min(samples),
            samples=len(samples),
            reserved=int((folder / "bytes").read_text()),
        )
    save(OUT / "runs.json", runs)


if __name__ == "__main__":
    for command in sys.argv[1:]:
        globals()[command]()
