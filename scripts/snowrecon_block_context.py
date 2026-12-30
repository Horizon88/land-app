"""Parcel-level public evidence. Only classification survives the transient DNRC join."""

from pathlib import Path
import sys, re
from snowrecon_block_meagher import ROOT, W, OUT, n, cases, sh, MT, ID, save, read
import snowrecon_fs_edge_mt_dd as e
import snowrecon_sale_title as t
import snowrecon_subsurface as sub
from concurrent.futures import ThreadPoolExecutor
from shapely.ops import transform
import subprocess, json

D = W / "context"
D.mkdir(exist_ok=True)
e.WORK = D
geo = n.geometries()
rows = []
for k, r in cases():
    p = sh.union_all([geo[x] for x in k.split("+")])
    rows.append(
        dict(
            n.row(k, p),
            key=k,
            ids=k.split("+"),
            id=k,
            lots=k.split("+"),
            area=r["county"],
            state="MT" if r["id"] == MT else "ID",
            parent=r["id"],
        )
    )


def title():
    pages = t.public_pages()
    save(D / "pages", {u: x["http"] for u, x in pages.items()})

    def lot_check(x):
        n.guard()
        file = D / (x + ".title")
        if file.exists():
            return
        try:
            doc, _ = t.history(D, "MT", x, geo[x], "Meagher", pages)
            save(file, dict(history=doc, subsurface=sub.screen(D, "MT", x, geo[x])))
        except ValueError as err:
            raise ValueError("Incomplete public title response for " + x) from err

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lot_check, sorted({x for r in rows if r["state"] == "MT" for x in r["ids"]})))


def context():
    n.guard()
    mt = [r for r in rows if r["state"] == "MT"]
    own, raw = e.dd.ownership(mt)
    e.dd.privacy([own], raw)
    save(D / "classes", own)
    del raw
    sources, listings = t.sales(rows)
    save(OUT / "listing-sources.json", sources)
    save(D / "listing", listings)
    for r in mt:
        save(D / (r["key"] + ".pad"), e.local_pad(r))


def overlays():
    def overlay(pair):
        n.guard()
        r, k = pair
        if not (D / (r["key"] + "." + k)).exists():
            e.overlay(r, k)

    with ThreadPoolExecutor(4) as pool:
        list(
            pool.map(
                overlay,
                [
                    (r, k)
                    for r in rows
                    for k in (["state", "mlr", "pad_4_1"] if r["state"] == "MT" else ["pad_4_1"])
                ],
            )
        )


def winter():
    w = e.dd.winter
    w.WORK = D / "winter"
    w.init()
    for r in rows:
        if r["state"] != "MT":
            continue
        n.guard()
        p, bounds, fwd, inv = w.frame(r)
        info, lines = w.source("MDT", bounds)
        roads, logs = w.w.roads(bounds, fwd)
        route = w.route_for(
            roads, p, [transform(fwd, sh.geometry.shape(g)) for g in lines], info, inv
        )
        save(D / (r["key"] + ".road"), dict(sources=[info, *logs], route=route))


ROADS = "826d6ca01cc3dde7ac47e2e9ea267a09a13543b4"


def pinned(path):
    return json.loads(subprocess.check_output(["git", "show", ROADS + ":" + path]))


def segments():
    import snowrecon_county_roads as c

    assert Path(c.__file__).read_bytes() == subprocess.check_output(
        ["git", "show", ROADS + ":scripts/snowrecon_county_roads.py"]
    )
    route = read(next(D.glob("*.road")))["route"]
    assert all(read(f)["route"] == route for f in D.glob("*.road"))
    route["sources"] = read(next(D.glob("*.road")))["sources"]
    save(D / "approach.path", route)
    c.guard = n.guard
    c.targets = lambda: {"approach": dict(state="MT", county="Meagher")}
    c.missing = lambda: ["approach"]
    c.acquire(D)
    c.assess(D)


def state_map():
    import requests
    from io import BytesIO
    from PIL import Image

    state = "https://services.arcgis.com/qnjIrwR8z5Izc0ij/arcgis/rest/services/Montana_Cadastral_Framework/FeatureServer/0"
    archive = (
        "https://server5.tplgis.org/arcgis5/rest/services/National/NCED_CompleteDB/MapServer/export"
    )
    for r in rows:
        n.guard()
        p = sh.geometry.shape(r["geometry"])
        extra = {}
        if r["state"] == "MT":
            hits, err = t.layer(D, state, "OBJECTID,EaseDate,GISAcreage", p)
            extra["msl"] = dict(
                url=state,
                status="not_checked" if err else "checked",
                error=err,
                features=len(hits) if not err else None,
            )
            if not err:
                poly, _, fwd, _ = e.dd.winter.frame(r)
                extra["msl"].update(
                    e.coverage(poly, [transform(fwd, g).intersection(poly) for g, _ in hits])
                )
        bbox = ",".join(map(str, p.buffer(0.001).bounds))
        extra["archive"] = dict(
            url=archive,
            bounds=bbox,
            status="not_checked",
            scope="Archived NCED map only. No inference of clear title.",
        )
        try:
            resp = requests.get(
                archive,
                params=dict(
                    f="image",
                    bbox=bbox,
                    bboxSR=4326,
                    imageSR=4326,
                    size="1600,1200",
                    format="png32",
                    transparent="true",
                    layers="show:0",
                ),
                timeout=24,
            )
            resp.raise_for_status()
            import rasterio, numpy as np

            alpha = np.array(Image.open(BytesIO(resp.content)).convert("RGBA").getchannel("A"))
            grid = rasterio.transform.from_bounds(*p.buffer(0.001).bounds, 1600, 1200)
            mask = rasterio.features.geometry_mask([p], alpha.shape, grid, invert=True)
            extra["archive"].update(
                status="checked",
                visible_in_envelope=bool(alpha.any()),
                marked_site_pixels=int(np.count_nonzero(alpha[mask])),
                site_pixels=int(mask.sum()),
            )
        except (requests.RequestException, OSError) as err:
            extra["archive"]["reason"] = type(err).__name__
        save(D / (r["key"] + ".extra"), extra)


def projects():
    for r in rows:
        n.guard()
        e.dd.FORESTS = [
            "https://www.fs.usda.gov/r01/"
            + ("helena-lewisclark" if r["state"] == "MT" else "idahopanhandle")
            + "/projects"
        ]
        if r["state"] == "MT":
            save(D / (r["key"] + ".projects"), e.dd.projects(dict(r, counties=[r["area"]])))


def publish():
    from snowrecon_block_meagher import ledger, fit, previous, priority, REV
    from decimal import Decimal

    dd = ROOT / "data/snowrecon_us_due_diligence"
    county = pinned("docs/snowrecon_us/county-roads/sources.json")["counties"]
    cards = {}
    for r in rows:
        k = r["key"]
        parent = r["parent"]
        site = next(x for x in priority if x["id"] == parent)
        original = n.key(site["lots"])
        mt = parent == MT
        ref = read(dd / (parent + ".json"))
        title = read(dd / (parent + ".title.json"))
        layout = "BLOCK-" + k
        metric = read(OUT / (k + "_0.json"))
        travel = n.travel_ledger()[k]

        def context(ext):
            return read(D / (k + "." + ext))

        def version(m):
            return {
                x: m[x]
                for x in (
                    "assessment",
                    "return_m",
                    "vertical_m",
                    "road_m",
                    "steep_max_run_m",
                    "road_link",
                    "days",
                    "shortfall",
                )
            }

        if mt:
            access = read(D / "approach.assessment")
            own = read(D / "classes")[k]
            histories = [read(D / (x + ".title")) for x in r["ids"]]
            record = dict(
                lots=[h["history"] for h in histories],
                subsurface=[h["subsurface"] for h in histories],
                projects=context("projects"),
            )
            easement = dict(pad=context("pad"), state=context("state"), land_trust=context("mlr"))
            pct = easement["pad"]["pad"]["percent"]
        else:
            assert sorted(ref["parcels"]) == r["ids"]
            own = ref["owner_type"]
            access = ref
            record = dict(lots=title["title_history"]["lots"], subsurface=title["subsurface"])
            easement = dict(pad=ref["easement_pct"])
            pct = ref["easement_pct"]["value"]
        easement.update(context("extra"), pad_live=context("pad_4_1"))
        assert pct == 0 and easement["archive"]["marked_site_pixels"] == 0
        if mt:
            assert easement["msl"]["percent"] == easement["state"]["percent"] == 0
        winter = access["winter_road_evidence"]
        legal = access["legal_access"]
        draft = "docs/snowrecon_records_requests/" + r["area"].lower() + "_roads.md"
        assert (ROOT / draft).is_file()
        status = re.findall(
            r'\["' + re.escape(parent) + r'", "([^"]+)",',
            (ROOT / "docs/snowrecon_us/land-screen.js").read_text(),
        )
        assert status == ["no resort or club evidence"]
        result = dict(
            id=layout,
            parent=parent,
            parcels=r["ids"],
            checked_on=t.DAY,
            assessment_only=True,
            proposed_tier=metric["assessment"],
            lidar_class="confirmed" if metric["assessment"] == "pass" else "weakened",
            measured=version(metric),
            source="data/snowrecon_us_block_meagher/" + k + "_0.json",
            comparison=dict(
                original=original,
                **version(fit(original, site)),
                easement_pct=ref["easement_pct"]["value"],
                prior_return_m=site["return_m"],
                approach_m=ref["winter_road_evidence"]["total_m"],
            ),
            neighbour_revision=REV,
            adjoining=previous(site)["table"],
            basis=ledger[k]["basis"],
            public_depth_m=ledger[k]["public_depth_m"],
            boundary_reason="Retain mapped edge overlaps ≤5 m for survey review. No access implied.",
            owner_type=own,
            legal_access=legal,
            winter_road_evidence=winter,
            county_sources=county[r["area"]],
            road_draft=draft,
            easement_pct=pct,
            easements=easement,
            easement_terms="unknown. No mapped easement on the footprint. Type and holding class unknown.",
            land_exchange_or_deed_limits="unknown",
            history=record,
            listing_match=dict(read(D / "listing")[k], sources="data/snowrecon_us_block_meagher/listing-sources.json"),
            sale_status="unknown",
            resort_or_club="pending (owned elsewhere)" if mt else status[0],
            parent_screen=status[0],
            screen_source="docs/snowrecon_us/land-screen.js",
            getting_there_km=travel,
        )
        assert not result["listing_match"]["matches"]
        if mt:
            line = f"{len(r['ids'])} lots · {k} · {metric['vertical_m']} m above floor · {metric['return_m']} m return · {metric['days']} days · longest steep run {metric['steep_max_run_m']} m · {metric['road_link']['distance_m']} m to road inside the block."
            cards.setdefault(parent, []).append(
                line
                + f" Getting there (km) · strip {travel['strip']}, public {travel['public']}, airline {travel['airline']}, major {travel['major']}, town {travel['town']}, 50k {travel['city50k']}, 100k {travel['city100k']}."
            )
        else:
            result["windows"] = {}
            for label, suffix in [("source", "_"), ("shifted_grid", "_grid")]:
                result["windows"][label] = [
                    version(read(OUT / (k + suffix + str(i) + ".json"))) for i in (-1, 0, 1)
                ]
            short = Decimal(150) - Decimal(str(metric["return_m"]))
            assert metric["assessment"] == "discretion" and 0 < short <= 5
            cards[parent] = [
                f"Three lots · lidar discretion only · return {metric['return_m']} m — {short} m under 150 m. Prior {site['return_m']} m."
            ] + [
                label
                + " (−1, 0, +1 m) · "
                + ", ".join(
                    str(v["return_m"])
                    + " m ("
                    + v["assessment"]
                    + (
                        f", {Decimal(150)-Decimal(str(v['return_m']))} m short"
                        if v["shortfall"]
                        else ""
                    )
                    + ")"
                    for v in result["windows"][key]
                )
                + "."
                for label, key in [("Source only", "source"), ("Window and grid", "shifted_grid")]
            ]
        save(dd / (layout + ".json"), result)
        if mt and len(r["ids"]) == 2:
            cards[parent].insert(
                0,
                f"Original lot · {result['comparison']['return_m']} m return, {result['comparison']['vertical_m']} m above floor, {result['comparison']['road_m']} m road gap, {result['comparison']['steep_max_run_m']} m steep run. Both alternatives touch a road. Prefer the two-lot block for the same return as three with a shorter steep run.",
            )
    for parent, owner in [
        (MT, "One ranch entity. Mapped federal mineral edge on the added lot. Verify title."),
        (ID, "One company or LLC."),
    ]:
        cards[parent].append(
            owner
            + " No mapped conservation overlap. Legal access, winter service, deed terms and sale status unknown. "
            + (
                "Resort review pending for added lots."
                if parent == MT
                else "No resort or club evidence in the published screen."
            )
            + (" Published tier unchanged." if parent == MT else " Published as discretion.")
        )
    save(ROOT / "docs/snowrecon_us/block-meagher.json", {k: " ".join(v) for k, v in cards.items()})


if __name__ == "__main__":
    for mode, fn in [
        ("title", title),
        ("context", context),
        ("overlays", overlays),
        ("winter", winter),
        ("segments", segments),
        ("state", state_map),
        ("projects", projects),
        ("publish", publish),
    ]:
        if mode in sys.argv:
            fn()
