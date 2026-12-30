"""Re-run the tied Broadwater alternatives on #406's grid. No changes to live tiers."""

import json, subprocess, importlib.util, hashlib
from pathlib import Path
import requests, shapely as sh
from shapely.ops import transform
import snowrecon_sale_title as t
import snowrecon_dd_mt as mt
from concurrent.futures import ThreadPoolExecutor

PIN = "00babc0ef42e1c71c39a49273fedee172db75f46"
IDS = ["MT-" + k for k in "1390A200499FB8C7 24AF4791F228FF97 5DEFCBD7E0C6194D 924D30CBB728E855".split()]
OUT = t.ROOT / "docs/snowrecon_us/broadwater"
W = Path("/tmp/bw36")
DNRC = "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0"


def pinned(path):
    return subprocess.check_output(["git", "show", PIN + ":" + path], cwd=t.ROOT)


def select():
    ledger = json.loads(pinned("data/snowrecon_us_neighbour_evidence/layouts.json"))
    travel = json.loads(pinned("data/snowrecon_us_neighbour_evidence/travel.json"))
    for site in IDS:
        d = json.loads(pinned("data/snowrecon_us_due_diligence/" + site + ".neighbours.json"))[
            "neighbour_evidence"
        ]
        floor = str(d["floor_m"])
        best = d["best_measured"]
        (root,) = d["table"]

        def fit(k):
            return ledger[k]["fits"][floor]

        for k in d["layout_keys"]:
            if k.count("+") > 2 or abs(fit(k).get("return_m", 0) - fit(best)["return_m"]) > 5:
                continue
            yield dict(
                site=site,
                id="BW-" + hashlib.sha256((site + k).encode()).hexdigest()[:16].upper(),
                lots=k.split("+"),
                best=k == best,
                original=root,
                floor_m=float(floor),
                baseline=fit(root),
                prior_return_m=d["prior_return_m"],
                reference=fit(k),
                travel_km=travel[k],
                boundary=ledger[k]["public_depth_m"],
            )


def setup():
    W.mkdir(exist_ok=True)
    path = W / "neighbours.py"
    path.write_bytes(pinned("scripts/snowrecon_neighbour_evidence.py"))
    spec = importlib.util.spec_from_file_location("neighbours", path)
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    b.WORK = W
    return b


def acquire():
    b = setup()
    start = b.guard()
    claims = t.read(b.CLAIMS)
    lots = sorted({k for s in select() for k in s["lots"]})
    overlaps = {k: v["id"] for k, v in claims.items() if set(k.split("+")) & set(lots)}
    reserved = json.loads(pinned("data/snowrecon_us_lidar_claims.json"))
    representative = [k for k in reserved if set(k.split("+")) & set(lots)]
    t.save(W / "start", dict(start_free=start, existing=overlaps, neighbour_claims=representative))
    b.targets = lambda: {DNRC: lots}
    if not (W / "bytes").exists():
        (W / "bytes").write_text("0")
    b.footprints()
    b.guard()
    geo = b.geometries()
    assert sorted(geo) == lots
    if not (W / "block.npy").exists():
        b.download(("block", b.row("block", sh.union_all(list(geo.values())))))


STATE = "https://services.arcgis.com/qnjIrwR8z5Izc0ij/arcgis/rest/services/Montana_Cadastral_Framework/FeatureServer/0"
NCED = "https://server5.tplgis.org/arcgis5/rest/services/National/NCED_CompleteDB/MapServer/export"


def overlays():
    b = setup()
    b.guard()
    geo = b.geometries()
    area = sh.union_all(list(geo.values())).envelope.buffer(0.004)
    work = W / "overlays"
    work.mkdir(exist_ok=True)
    layers = dict(
        msl=(STATE, "OBJECTID,EaseDate,GISAcreage", "1=1"),
        pad=(t.PAD, "EHoldTyp,Date_Est,Des_Tp", "Category='Easement'"),
        fee=(b.ob.mt.west.PAD, "OBJECTID", "Own_Type <> 'PVT' OR Own_Type IS NULL"),
        state=(b.ob.mt.MT + "2", "OBJECTID", "1=1"),
    )

    def get(k):
        url, fields, where = layers[k]
        data = t.query(work, url, fields, area.bounds, where)
        print(k, len(data.get("features", [])), data.get("error"), flush=True)
        t.save(W / k, dict(url=url, data=data))

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(get, layers))
    for name, p in [("nced", area), ("control", area.buffer(0.16))]:
        resp = requests.get(
            NCED,
            params=dict(
                f="image",
                bbox=",".join(map(str, p.bounds)),
                bboxSR=4326,
                imageSR=4326,
                size="1600,1600",
                format="png32",
                transparent="true",
                layers="show:0",
            ),
            timeout=40,
        )
        (W / (name + ".png")).write_bytes(resp.content)
    t.save(W / "extent", area.bounds)


def checks():
    b = setup()
    b.guard()
    geo = b.geometries()
    rows = [
        dict(
            r,
            key=r["id"],
            ids=r["lots"],
            state="MT",
            geometry=sh.geometry.mapping(sh.union_all([geo[x] for x in r["lots"]])),
        )
        for r in select()
    ]
    own, raw = mt.ownership(rows)
    clean = {k: {i: v[i] for i in ("status", "url", "result", "owners_count")} for k, v in own.items()}
    assert not any(x in json.dumps(clean) for x in raw)
    t.save(W / "classes", clean)
    print(len(clean), flush=True)
    _, sales = t.sales(rows)
    t.save(
        W / "sales",
        {
            k: {i: v[i] for i in ("result", "listed_count", "radius_m", "sources", "checked_on")}
            for k, v in sales.items()
        },
    )


def classify(b, r, cat, ret):
    tier, short = b.ob.classify(r, cat, ret)
    return dict(
        proposed_tier=tier,
        lidar_class={
            "pass": "confirmed",
            "steep terrain review": "confirmed_with_steep_review",
            "discretion": "weakened",
            "fail": "fails_on_lidar",
        }[tier],
        shortfall=short,
    )


def analyse():
    b = setup()
    a = b.audit
    b.guard()
    geo = b.geometries()
    public = []
    for key in ["state", "fee"]:
        layer = t.read(W / key)["data"]
        assert "error" not in layer
        public.extend(g for g, _ in t.features(layer))
    area = sh.union_all(list(geo.values()))
    lines = b.roads(area, area.centroid.x)
    assert lines is not None
    fwd, _, _ = b.w.projector(area.centroid.x)
    public = sh.union_all([g.intersection(area.envelope) for g in public])
    rows = list(select())
    for r in rows + [dict(x, id=x["site"], lots=[x["original"]]) for x in rows if x["best"]]:
        path = W / (r["id"] + ".result")
        if path.exists():
            continue
        b.guard()
        full = sh.union_all([geo[k] for k in r["lots"]])
        p = full.difference(public)
        poly = transform(fwd, p)
        job = dict(
            b.row(r["id"], p),
            area="Broadwater, MT",
            rule="R2",
            floor_m=r["floor_m"],
            road_m=poly.distance(lines),
        )
        # #302's R2 switch enables the on-parcel road trace only. R0 fit and gates throughout.
        grid, _ = b.window(job)
        z, tr = grid
        result = a.analyse(job, grid)
        mask = a.geometry_mask([poly], z.shape, tr, invert=True)
        slope = b.np.degrees(b.np.arctan(b.np.hypot(*b.np.gradient(z, tr.a))))
        _, sus = a.route.terrain.steep_runs(z, mask & (slope > 35), tr.a)
        cat, ret = [b.clear(result[k], sus, tr, poly, fwd) for k in ("cat", "return_line")]
        result.update(
            classify(b, result, cat, ret),
            cat_clear=cat,
            return_clear=ret,
            road_m=job["road_m"],
            excluded_m2=transform(fwd, full.intersection(public)).area,
        )
        print(
            r["id"],
            result["return_m"],
            result["proposed_tier"],
            result["road_link"]["distance_m"],
            flush=True,
        )
        t.save(path, result)


ROADS = "826d6ca01cc3dde7ac47e2e9ea267a09a13543b4"


def road_evidence(r):
    def grab(path):
        return json.loads(
            subprocess.check_output(
                ["git", "show", ROADS + ":docs/snowrecon_us/county-roads/" + path + ".json"], cwd=t.ROOT
            )
        )

    base = "https://github.com/Horizon88/land-app/blob/" + ROADS + "/docs/"
    cards = grab("cards")
    key = "MB-" + "-".join(r["lots"])
    match = key if key in cards else r["site"]
    path = "data/snowrecon_us_due_diligence/" + match + (".access.json" if match == key else ".json")
    doc = json.loads(subprocess.check_output(["git", "show", ROADS + ":" + path], cwd=t.ROOT))
    w = doc["winter_road_evidence"]
    return dict(
        approach_record=ROADS + ":" + path,
        unknown_km=w["unknown_km"],
        legal_access="unknown",
        winter_road="unknown",
        sources=grab("sources")["counties"]["Broadwater"],
        approach=match,
        scope="exact footprint" if match == key else "original lot only, added approaches unverified",
        finding=cards.get(match, w["reason"]),
        draft=base + "snowrecon_records_requests/broadwater_roads.md",
    )


def title():
    lots = {k for r in select() for k in r["lots"]}
    records = {}
    for path in sorted(t.DD.glob("MB-43*.title.json")):
        d = t.read(path)
        for row in d.get("title_history", {}).get("lots", []):
            k = row["lot"]
            if k not in lots:
                continue
            estate = next(x for x in d["subsurface"] if x["lot"] == k)
            records[k] = dict(
                source=str(path.relative_to(t.ROOT)),
                subsurface=estate,
                **{
                    f: row[f]
                    for f in (
                        "patents",
                        "section_searches",
                        "deeds",
                        "trust",
                        "usfs_decisions",
                        "exchange_history",
                    )
                },
            )
            lots.remove(k)
    assert not lots
    return records


def diligence():
    from PIL import Image

    assert Image.open(W / "nced.png").convert("RGBA").getchannel("A").getbbox() is None
    assert Image.open(W / "control.png").convert("RGBA").getchannel("A").getbbox()
    layers = {}
    for key in ["msl", "pad"]:
        d = t.read(W / key)
        assert d["data"]["features"] == []
        layers[key] = dict(url=d["url"], status="checked", hits=0)
    layers["nced"] = dict(
        url=NCED,
        status="checked",
        layer=0,
        visible_pixels=0,
        control_nonempty=True,
        scope="archived raster, 1600 x 1600, not a recording index",
    )
    records = title()
    for r in select():
        own = t.read(W / "classes")[r["id"]]
        assert own["owners_count"] == 1
        data = dict(
            id=r["id"],
            source_site=r["site"],
            parcels=r["lots"],
            checked_on="2026-12-30",
            owner_type=own,
            getting_there_km=r["travel_km"],
            resort_or_club="pending (owned elsewhere)",
            access=road_evidence(r),
            listing_match=t.read(W / "sales")[r["id"]],
            sale_status="unknown",
            deed_limits="unknown",
            title={k: records[k] for k in r["lots"]},
            easements=dict(
                layers=layers,
                bounds=t.read(W / "extent"),
                easement_pct=0,
                original_pct=0,
                type="unknown",
                holder_class="unknown",
                terms="terms_not_public",
                draft="docs/snowrecon_us/broadwater/README.md#recorder-draft",
            ),
        )
        t.save(t.DD / (r["id"] + ".json"), data)


def note(m):
    s = m.get("shortfall")
    if not s:
        return m["proposed_tier"]
    return (
        f"{m['proposed_tier']} · {s['gate']} {s['value']} m, {-s['margin']} m under {s['threshold']} m"
    )


def publish():
    b = setup()
    OUT.mkdir(exist_ok=True, parents=True)
    rows = sorted(select(), key=lambda r: (r["site"], not r["best"], r["lots"]))
    cards = {}
    for r in rows:
        m = t.read(W / (r["id"] + ".result"))
        r["measurement"] = m
        original = t.read(W / (r["site"] + ".result"))
        r["original_measurement"] = {
            k: original[k] for k in ("return_m", "road_m", "steep_max_run_m", "days", "vertical_m")
        }
        dd = t.read(t.DD / (r["id"] + ".json"))
        assert dd["owner_type"]["result"] == "ranch_entity" and dd["owner_type"]["owners_count"] == 1
        assert m["cat_clear"] and m["return_clear"] and m["road_link"]["private_cat_connection"]
        added = " + ".join(k for k in r["lots"] if k != r["original"])
        split = [k for k, v in dd["title"].items() if v["subsurface"]["verdict"] == "split_estate"]
        risk = "Federal mineral overlap on " + ", ".join(split) if split else "Mineral title unknown"
        travel = r["travel_km"]
        lines = cards.setdefault(r["site"], [])
        if r["best"]:
            lines.extend(
                [
                    f"Broadwater alternative · add {added} · lidar proposal {note(m)} · published tier unchanged",
                    f"Original → block · return {original['return_m']} → {m['return_m']} m · sustained steep {original['steep_max_run_m']} → {m['steep_max_run_m']} m",
                    f"Road gap {original['road_m']} → {m['road_m']} m · private connection {m['road_link']['distance_m']} m · mapped easement 0% → 0%",
                    f"Above R0 floor {m['vertical_m']} m · {m['days']} days · cat and return avoid sustained steep cells",
                    f"One ranch entity · {risk} · deed and exchange limits, legal access, winter service and sale unknown · resort screen pending",
                    f"Getting there for block (km) · strip {travel['strip']} · public {travel['public']} · airline {travel['airline']} · major {travel['major']} · town {travel['town']} · 50k {travel['city50k']} · 100k {travel['city100k']}",
                ]
            )
        else:
            lines.append(
                f"Tied alternative · add {added} · {m['return_m']} m return · {note(m)} · {risk}"
            )
        for lot, depth in r["boundary"].items():
            if max(depth.values()):
                lines.append(
                    f"{lot} · excluded public strip · PAD-US {depth['pad']} m · state {depth['state']} m"
                )
    t.save(OUT / "cards.json", cards)
    t.save(
        OUT / "audit.json",
        dict(
            source=PIN,
            dem=t.read(W / "block.info"),
            meter_bytes=int((W / "bytes").read_text()),
            end_free=b.guard(),
            layouts=rows,
            **t.read(W / "start"),
        ),
    )


if __name__ == "__main__":
    acquire()
    overlays()
    checks()
    analyse()
    diligence()
    publish()
