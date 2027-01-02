"""Offline terrain profiles, travel and overlay checks for the Park update."""

from park import D, read, save, geo, mt, r, sh, transform, ll, xy, g, paths, lot
from pathlib import Path
import numpy as np
import rasterio
from probe127 import W, log
import json
from pyproj import Geod
from contextlib import ExitStack


def profiles():
    peak = read(D / "peak.json")
    o = peak["origin"]
    geod = Geod(ellps="WGS84")
    out = []
    with ExitStack() as stack:
        dem = {
            i: stack.enter_context(
                rasterio.open(
                    Path.home() / f".cache/snowrecon/us/dem/USGS_13_n46w{i}.tif"
                )
            )
            for i in [111, 112]
        }
        for p in read(D / "gnis.json"):
            n = int(np.ceil(p["distance_m"] / 10))
            pts = geod.npts(*o["point"], *p["point"], n - 1) + [p["point"]]
            z = np.array(
                [
                    next(dem[112 if x < -111 else 111].sample([(x, y)]))[0]
                    for x, y in pts
                ],
                float,
            )
            assert np.all((z > 0) & (z < 5000))
            end = (
                peak["peak"]["elevation_m"]
                if p["gnis"] == peak["peak"]["gnis"]
                else z[-1]
            )
            start = o["elevation_m"]
            d = p["distance_m"] * np.arange(1, n + 1) / n
            # Compare intervening terrain slopes to the summit angle, excluding endpoint pixel.
            angles = np.degrees(np.arctan2(z - start, d))
            angle = np.degrees(np.arctan2(end - start, d[-1]))
            j = angles[:-1].argmax()
            out.append(
                dict(
                    **p,
                    elevation_m=end,
                    angle_deg=angle,
                    horizon_deg=angles[j],
                    horizon_m=d[j],
                    visible=bool(angle >= angles[j]),
                    rise_m=end - start,
                )
            )
    return out


def travel():
    mt.b.W = W
    save(W / "shapes", {"park": r["outline"]})
    mt.b.travel()
    v = read(W / "travel")["park"]
    assert v == r["travel"]
    return v


def features(k):
    data = read(W / k)
    assert "features" in data and not data.get("exceededTransferLimit")
    return [
        (
            transform(xy, sh.make_valid(sh.geometry.shape(f["geometry"]))),
            f["properties"],
        )
        for f in data["features"]
    ]


def measure(h, roads):
    return dict(
        lot_m2=h.intersection(g).area,
        lot_gap_m=h.distance(g) if not h.is_empty else None,
        route_m={k: o.intersection(h).length for k, o in paths.items()},
        approach_m=[o.intersection(h).length for k, o in roads],
    )


def overlay():
    import desk

    roads = desk.roads(True)
    ids = {v["LINEARID"]: v["MTFCC"] for _, v in desk.tiger()}
    classes = read(W / "tenure.json")
    table = read(D / "winter.json")["chain"]
    layers = {
        k: features(k)
        for k in [
            "Withdrawals",
            "mining",
            "Mining_Claims_Closed",
            "ROW",
            "trust",
            "managed",
            "FS",
        ]
    }
    unions = {k: sh.union_all([h for h, v in vals]) for k, vals in layers.items()}
    status = {
        v["attributes"]["OBJECTID"]: v["attributes"]
        for v in read(W / "classes")["features"]
    }
    for (k, o), v in zip(roads, table):
        assert k == v["segment"] and abs(o.length - v["length_m"]) < 1e-5
        v.update(
            tiger_class=ids.get(k),
            parcel_classes_m=classes[k],
            row_intersection_m=o.intersection(unions["ROW"]).length,
            fs_gap_m=o.distance(unions["FS"]),
            winter=(
                "not_winter_maintained"
                if "not maintained for winter travel" in v["winter_service"]
                else v["winter_service"]
            ),
        )
    return dict(
        chain=table,
        union={k: measure(h, roads) for k, h in unions.items()},
        withdrawals=[
            dict(**status[v["OBJECTID"]], **measure(h, roads))
            for h, v in layers["Withdrawals"]
        ],
        managed=[dict(**v, **measure(h, roads)) for h, v in layers["managed"]],
    )


def front():
    import zipfile
    from park import rows

    f = transform(xy, sh.geometry.shape(rows[11]["outline"]))
    projects = []
    tiles = features("inventory")
    for h, v in features("projects"):
        a = {
            k: v[k]
            for k in [
                "ProjectName",
                "CollectionStatus",
                "ProjectDownload",
                "QualityLevel",
                "NativeVerticalDatum",
                "NativeVerticalUnits",
                "BeDEM",
            ]
        }
        parts = [
            (o, t["Tile_ID"])
            for o, t in tiles
            if t["ProjName"] == v["ProjectName"]
            or ("/" + t["ProjName"] + "/" in (v["ProjectDownload"] or ""))
        ]
        projects.append(
            dict(
                **a,
                overlap_m2=f.intersection(h).area,
                missing_m2=f.difference(h).area,
                tiles={k: o.intersection(f).area for o, k in parts},
                tile_gap_m2=f.difference(sh.union_all([o for o, k in parts])).area,
            )
        )
    return dict(
        footprint_m2=f.area,
        projects=projects,
        archive_members=[
            i.filename
            for i in zipfile.ZipFile(W / "quad").infolist()
            if i.filename.endswith("HFDEM.tif")
        ],
        ngs=read(W / "ngs"),
    )


def prepare():
    from bs4 import BeautifulSoup

    old = read(D / "peak.json")
    entries = {e["key"]: e for e in map(json.loads, log.read_text().splitlines())}
    candidates = profiles()
    assert not any(x["visible"] and x["rise_m"] > 0 for x in candidates)
    photos = {k: old["sources"][k] for k in ("peakbagger", "summitpost")}
    photos["usfs"] = read(D / "diligence.json")["sources"]["forest"]
    for key in ["usgs", "blm", "mt", "commons", "flickr"]:
        photos[key] = entries[key]
    assert (
        "No results found"
        in BeautifulSoup((W / "usgs").read_bytes(), "html.parser").get_text()
    )
    save(
        D / "prepared_peaks.json",
        [
            dict(
                viewer=old["viewer"],
                inventory=old["inventory"],
                origin=old["origin"],
                search_radius_m=10000,
                gnis=old["sources"]["gnis"],
                osm=entries["osm"],
                candidates=candidates,
                result="no_named_summit in sampled GNIS view; OSM unresolved",
                association="unknown",
                method="WGS84 geodesics at <=10 m intervals, bare earth from cached USGS 1/3 arc-second n46w111 and n46w112. Ground-level sightline from native high cell. USGS EPQS endpoint for Mans Foot, DEM estimates elsewhere. No vegetation, refraction or curvature adjustment.",
                ambiguity="Mans Foot is nearest uphill but screened. Dome is marginal at DEM resolution. No confirmed association.",
                photo_query="Mans Foot Mountain (context only)",
                photo_log=photos,
                photos=[],
                status="unknown",
                reason="Peakbagger, SummitPost and USFS 403 retained. USGS zero results. BLM and MT 404. Commons 403, coordinate follow-up stopped. Flickr CC returned broad results, no verified image and licence for a qualifying summit.",
            )
        ],
    )
    table = overlay()
    av = read(D / "avalanche.json")
    for i, seg in enumerate(av["segments"]):
        cells = [c for c in av["cells"] if c["segment"] == i]
        assert len(cells) == seg["area_m2"]
        for k in [
            "slope_deg",
            "aspect_deg",
            "canopy_pct",
            "entry_drop_m",
            "route_drop_m",
        ]:
            values = [c[k] for c in cells]
            seg[k] = [min(values), max(values)] if values else None
    for k in ["operating", "identity", "neighbors"]:
        assert read(W / (k + ".json")) == read(D / (k + ".json"))
    pages = {
        k: entries[k] for k in entries if k.startswith("sale_") or k in ["hall", "swan"]
    }
    for k, event in pages.items():
        if event["status"] == 200:
            text = " ".join(
                BeautifulSoup((W / k).read_bytes(), "html.parser").stripped_strings
            )
            event.update(
                visible_chars=len(text), exact_identifier_matches=text.count(lot)
            )
    table.update(
        date="2027-01-02",
        travel_km=travel(),
        avalanche_segments=av["segments"],
        sale_pages=pages,
        rechecked=["operating.json", "identity.json", "neighbors.json"],
        catalogue={
            key: dict(
                total=read(W / key)["total"],
                titles=[x["title"] for x in read(W / key)["results"]],
            )
            for key in ["mvum_index", "exchange_index", "permit_index"]
        },
        sources="requests127.jsonl and diligence.json. No repeat of denied services.",
        trust_ring={
            k: "no mapped trust tract at contact"
            for k in read(D / "neighbors.json")["directed"]
        },
        unknowns=[
            "title and reservations",
            "withdrawal effect",
            "unrecorded easements",
            "winter passage",
            "ski permit distance",
            "indirect control",
            "sale",
            "avalanche",
        ],
    )
    assert not features("trust")
    save(D / "evidence127.json", table)


def exchange_counts():
    a = read(D / "evidence127.json")
    a["exchange_envelope"] = [
        dict(layer=v["name"], id=v["id"], **read(W / ("change_" + str(v["id"]))))
        for v in read(W / "change_meta")["layers"]
    ]
    save(D / "evidence127.json", a)
