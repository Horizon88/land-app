"""Adjoining cadastral records are compared only in memory."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import math
import re
import sys
from unittest.mock import patch
import zlib

import numpy as np
import requests
from shapely.ops import transform

from snowrecon_exposure_finish import BASE, BEN, POW, a, e, n, sh, read, save, guard
from snowrecon_ut_blocks_finish import contact, connection
import snowrecon_mt_fs_blocks as mt
import snowrecon_nv_mt_lidar_floor as nv

W = BASE / "blocks"
if __name__ == "__mp_main__":
    e.WORK = W
ID = "https://services1.arcgis.com/CNPdEkvnGl65jCX8/arcgis/rest/services/Benewah_County_Parcels/FeatureServer/0"


def collect(pid):
    is_id = pid == BEN
    url, field, name = (
        (ID, "Parcel", "DisplayNam")
        if is_id
        else (n.ob.co.DNRC, "PARCELID", "OwnerName")
    )
    roots = (
        read(e.D / "snowrecon_us_benewah_lidar.json")["lots"]
        if is_id
        else mt.roots(pid)
    )

    def fetch(where="1=1", box=None):
        for attr, p in n.w.raw(url, [field, name], where, box):
            yield str(attr[field]).strip(), p, n.ob.normalize(attr[name])

    base = list(fetch(field + " IN ('" + "','".join(roots) + "')"))
    assert sorted(i for i, p, t in base) == roots
    area = sh.union_all([p for i, p, t in base])
    seen = defaultdict(list)
    for i, g, t in fetch(box=area.buffer(0.0001).bounds):
        if not g.intersects(area):
            continue
        if not re.fullmatch("[A-Z0-9-]+" if is_id else "[0-9]{17}", i):
            i = "unidentified-" + str(len(seen))
        seen[i].append((g, t))
    assert set(roots) <= seen.keys()
    geo = {i: sh.union_all([p for p, t in parts]) for i, parts in seen.items()}
    ledger = {}
    fwd = n.w.projector(area.centroid.x)[0]
    for i, g in geo.items():
        same = all(t and t == b for _, _, t in base for _, b in seen[i])
        links = {
            j: contact(transform(fwd, p), transform(fwd, g))
            for j, p, _ in base
            if i != j
        }
        if i in roots:
            reason = "parent"
        elif not same:
            reason = "different or unknown ownership"
        elif any(x["connected"] for x in links.values()):
            reason = "eligible"
        elif all(
            x["shared_m"] == x["overlap_m2"] == x["gap_m"] == 0 for x in links.values()
        ):
            reason = "point contact only"
        else:
            reason = "gap or overlap above 5 m"
        ledger[i] = dict(contacts=links, reason=reason, block=pid if same else None)
    save(
        W / pid,
        dict(
            roots=roots,
            source=url,
            ledger=ledger,
            geometry={i: sh.geometry.mapping(g) for i, g in geo.items()},
        ),
    )
    print(pid, roots, [(i, v["reason"]) for i, v in ledger.items()])


def neighbours():
    W.mkdir(exist_ok=True)
    save(W / "start", guard())
    n.WORK = W
    if not (W / "bytes").exists():
        (W / "bytes").write_text("0")
    with patch.object(requests, "get", mt.metered):
        for pid in [BEN, POW]:
            if not (W / pid).exists():
                collect(pid)


def polygons(pid):
    d = read(W / pid)
    return {
        i: sh.geometry.shape(d["geometry"][i])
        for i, v in d["ledger"].items()
        if v["reason"] in ("eligible", "parent")
    }


def native():
    if (W / "powell.info").exists():
        return
    n.WORK = W
    if not (W / "start").exists():
        save(W / "start", guard())
    area = sh.union_all(list(polygons(POW).values()))
    epsg, p, _ = a.route.project(n.row(POW, area))
    x, y, X, Y = bounds = [
        int(fn(v / 3)) * 3
        for v, fn in zip(
            p.buffer(150).bounds, [math.floor, math.floor, math.ceil, math.ceil]
        )
    ]
    t = a.Affine(1, 0, x, 0, -1, Y)
    z = np.full((Y - y, X - x), np.nan, "float32")
    files = []
    for tile in reversed(read(e.NV / "sources.json")["tiles"]):
        if "46112c5" not in tile["id"]:
            continue
        path = W / (tile["id"].split("/")[0] + ".tif")
        if not path.exists():

            def charge(size):
                guard()
                n.locked_reserve(size)

            with patch.object(nv.e, "charge", charge):
                base = nv.body(tile)
                step = 8 * 2**20

                def chunk(i):
                    guard()
                    return nv.part(tile, base + i, min(step, tile["compressed"] - i))

                d = zlib.decompressobj(-15)
                crc = 0
                with ThreadPoolExecutor(5) as pool, path.with_suffix(".tmp").open(
                    "wb"
                ) as f:
                    for raw in pool.map(chunk, range(0, tile["compressed"], step)):
                        data = d.decompress(raw)
                        assert guard() - len(data) > 5 * 2**30
                        crc = zlib.crc32(data, crc)
                        f.write(data)
                assert d.eof and crc == tile["crc"]
                path.with_suffix(".tmp").replace(path)
        assert nv.identity(path)["sha256"] == tile["native"]["sha256"]
        with a.rio.open(path) as src:
            win = (
                src.window(*e.transform_bounds(epsg, src.crs, *bounds))
                .round_offsets()
                .round_lengths()
            )
            raw = src.read(1, window=win, masked=True, boundless=True).filled(np.nan)
            dest = np.full_like(z, np.nan)
            e.reproject(
                raw,
                dest,
                src_transform=src.window_transform(win),
                src_crs=src.crs,
                dst_transform=t,
                dst_crs=epsg,
                src_nodata=np.nan,
                dst_nodata=np.nan,
                resampling=e.Resampling.nearest,
            )
            np.copyto(z, dest, where=np.isnan(z))
            files.append(
                dict(
                    url=tile["url"], member=tile["id"], sha256=tile["native"]["sha256"]
                )
            )
            chip = path.with_suffix(".chip.tif")
            with a.rio.open(
                chip,
                "w",
                driver="GTiff",
                width=raw.shape[1],
                height=raw.shape[0],
                count=1,
                dtype="float32",
                nodata=np.nan,
                transform=src.window_transform(win),
                crs=src.crs,
            ) as dst:
                dst.write(raw, 1)
        path.unlink()
        print(tile["id"], guard(), flush=True)
    save(
        W / "powell.info",
        dict(
            bounds=bounds,
            epsg=epsg,
            free=guard(),
            windows=files,
            sha256=hashlib.sha256(z.tobytes()).hexdigest(),
        ),
    )
    np.save(W / "powell.npy", z)


def benewah():
    e.WORK = W
    e.setup()
    save(
        W / "jobs",
        {"benewah": n.row("benewah", sh.union_all(list(polygons(BEN).values())))},
    )
    save(
        W / "benewah.json",
        read(e.D / "snowrecon_us_benewah_lidar.json")["source"]["products"],
    )
    from snowrecon_exposure_finish import acquire

    acquire("benewah")


def layouts(pid):
    geo = polygons(pid)
    root = read(W / pid)["roots"][0]
    graph = {k: ({root} if k != root else set(geo) - {root}) for k in geo}
    for ids in sorted(n.ob.groups(graph, [root]), key=lambda g: (len(g), g)):
        assert len(ids) <= 5 and connection(ids, geo)["connected"]
        yield n.key(ids), sh.union_all([geo[i] for i in ids])


def compare(pid):
    folder = W / pid.split("-")[1]
    folder.mkdir(exist_ok=True)
    n.WORK = nv.W = folder
    grid = "powell" if pid == POW else "benewah"
    meta = read(W / (grid + ".info"))
    geo = polygons(pid)
    area = sh.union_all(list(geo.values()))
    roads = n.roads(area, area.centroid.x)
    assert roads is not None
    if pid == POW:
        files = [
            (t["member"], W / (t["member"].split("/")[0] + ".chip.tif"))
            for t in meta["windows"]
        ]
        nv.mosaic(grid, area, files)
        ref = read(e.NV / "results.json")["top"][pid]
        save(
            W / "parent.result",
            dict(
                e.measure(
                    grid,
                    dict(
                        n.row(pid, sh.geometry.shape(mt.rows[pid]["geometry"])),
                        line=ref["descent"]["polyline"],
                    ),
                    W,
                ),
                grid=grid,
            ),
        )
    else:
        ref = read(e.D / "snowrecon_us_benewah_lidar.json")
        x, y, X, Y = meta["bounds"]
        small = np.empty(((Y - y) // 3, (X - x) // 3), "float32")
        e.reproject(
            np.load(W / (grid + ".npy")),
            small,
            src_transform=a.Affine(1, 0, x, 0, -1, Y),
            dst_transform=a.Affine(3, 0, x, 0, -3, Y),
            src_crs=meta["epsg"],
            dst_crs=meta["epsg"],
            src_nodata=np.nan,
            dst_nodata=np.nan,
            resampling=e.Resampling.bilinear,
        )
        np.save(folder / (grid + ".npy"), small)
        save(
            folder / (grid + ".info"),
            dict(
                bounds=meta["bounds"],
                epsg=meta["epsg"],
                sha256=hashlib.sha256(small.tobytes()).hexdigest(),
            ),
        )
    for key, p in layouts(pid):
        guard()
        target = folder / (key + ".result")
        if target.exists():
            continue
        job = dict(n.row(key, p), floor_m=ref["floor_m"])
        measured = {}
        analyse = a.analyse

        def record(*args):
            measured.update(analyse(*args))
            return measured

        with patch.object(n, "roads", return_value=roads), patch.object(
            a, "analyse", record
        ):
            r = n.evaluate(job)
        if not r:
            save(target, dict(status="pending", reason="missing native coverage"))
            continue
        r["steep_pct"] = measured["pct_35p"]
        r["line"] = (measured["return_line"] or {}).get("polyline")
        r["margin_m"] = r["return_m"] - 150
        save(target, r)
        print(key, r["return_m"], r["cat_clear"], r["return_clear"], flush=True)


def distances():
    folder = n.ROOT.home() / ".cache/snowrecon/story/access"
    items = [
        [k, None, None, sh.geometry.mapping(poly)]
        for pid in (BEN, POW)
        for k, poly in layouts(pid)
    ]
    data = n.access.build(folder, [("audit", items)])
    save(W / "travel", {k: n.travel(data, k) for k in data["plots"]})


def best(rows, root):
    def rank(k):
        x = rows[k]
        return (
            x["return_m"] >= 150,
            x["cat_clear"] and x["return_clear"],
            k.count("+") < 3,
            x["return_m"],
            -k.count("+"),
            x["vertical_m"],
            x["days"],
            k,
        )

    return max(
        (k for k in rows if k != root and rows[k]["status"] == "measured"), key=rank
    )


def describe(pid, original):
    ledger = read(W / pid)
    ledger.pop("geometry")
    for record in ledger["ledger"].values():
        if record["reason"].startswith("point") and all(
            x["shared_m"] == x["gap_m"] == x["overlap_m2"] == 0
            for x in record["contacts"].values()
        ):
            record["reason"] = "point contact only"
    (root,) = ledger["roots"]
    folder = W / pid.split("-")[1]
    grid = "powell" if pid == POW else "benewah"
    travel = read(W / "travel")
    measured = {}
    shapes = dict(layouts(pid))
    for k in shapes:
        row = read(folder / (k + ".result"))
        if row["status"] == "pending":
            q = a.route.project(n.row(k, shapes[k]))[1]
            for where, step in [(W, 1), (folder, 3)]:
                m = read(where / (grid + ".info"))
                x, _, _, Y = m["bounds"]
                z = np.load(where / (grid + ".npy"), mmap_mode="r")
                need = a.geometry_mask(
                    [q.buffer(5)],
                    z.shape,
                    a.Affine(step, 0, x, 0, -step, Y),
                    invert=True,
                )
                row[str(step) + "m"] = dict(
                    required=int(need.sum()), missing=int(np.isnan(z[need]).sum())
                )
            assert row["3m"]["missing"] > 0
        measured[k] = dict(row, getting_there_km=travel[k])
    selected = best(measured, root)
    chosen = measured[selected]
    if pid == BEN:
        ref = read(e.D / "snowrecon_us_benewah_lidar.json")
        m = ref["metrics"]
        parent = dict(
            vertical_m=m["vert_above_floor_m"],
            road_m=m["gates"]["road"]["value"],
            cat_clear=m["cat_steep_cells"] == 0 and bool(m["cat"]),
            return_clear=m["return_steep_cells"] == 0 and bool(m["return_line"]),
            **{k: m[k] for k in ["return_m", "days", "steep_max_run_m"]},
        )
    else:
        ref = read(e.NV / "results.json")["top"][pid]
        parent = {
            k: ref[k]
            for k in [
                "vertical_m",
                "road_m",
                "return_m",
                "days",
                "steep_max_run_m",
                "cat_clear",
                "return_clear",
            ]
        }
    parent.update(margin_m=parent["return_m"] - 150, exposure=original)
    for k, r in measured.items():
        line = r.pop("line", None)
        if k == selected:
            assert line
            result = e.measure(grid, dict(n.row(k, shapes[k]), line=line), W)
            assert "avalanche_exposure" in result, result
            r["exposure"] = e.result(
                k, r["steep_max_run_m"], stored=dict(result, grid=grid)
            )
    outcome = (
        "block_improvement"
        if chosen["return_m"] >= 150
        else (
            "pending (incomplete native coverage)"
            if any(x["status"] != "measured" for x in measured.values())
            else "no_better_layout"
        )
    )
    cls = "timber/resource company" if pid == BEN else "unknown"
    ledger.update(
        layouts=measured,
        owner_class=cls,
        comparison_grid=read(folder / (grid + ".info")),
        best=selected,
        parent=parent,
        outcome=outcome,
        floor_m=ref["floor_m"],
    )

    def figures(x):
        return f"Vertical above floor {x['vertical_m']} m · return {x['return_m']} m ({abs(x['margin_m'])} m {'under' if x['margin_m']<0 else 'above'} 150 m) · cat {'clear' if x['cat_clear'] else 'not clear'} · descent {'clear' if x['return_clear'] else 'not clear'} · road gap {x['road_m']} m · {x['days']} days"

    distances = " · ".join(
        f"{label} {chosen['getting_there_km'][key]} km"
        for label, key in zip(
            ["airstrip", "public", "airline", "major", "town", "city 50k", "city 100k"],
            ["strip", "public", "airline", "major", "town", "city50k", "city100k"],
        )
    )
    lines = [
        f"{outcome.replace('_',' ')} · {len(ledger['ledger'])-1} neighbours checked · {len(measured)-1} connected extensions. Comparison only. No change to the published result.",
        f"Parent {root} {'· discretion only' if pid==BEN else '· below return threshold'} · "
        + figures(parent),
        f"Parent replay on the block grid · {measured[root]['return_m']} m return",
        f"Best measured extension {selected} · " + figures(chosen),
        e.display(chosen["exposure"]),
        "Getting there · " + distances,
        f"Owner type · {cls}. Extension deed limits, easements, winter access, listing, buildings, assessed value and resort or club affiliation unknown. No new lead.",
    ]
    for k, r in measured.items():
        if r["status"] == "pending":
            lines.append(
                f"{k} · pending · {r['1m']['missing']}/{r['1m']['required']} missing 1 m cells and {r['3m']['missing']}/{r['3m']['required']} missing 3 m cells including the 5 m buffer."
            )
    if (
        chosen["steep_max_run_m"] >= 100
        and chosen["cat_clear"]
        and chosen["return_clear"]
    ):
        lines.insert(
            4,
            "Steep terrain review · both mapped routes avoid sustained terrain above 35°.",
        )
    return ledger, lines


if __name__ == "__main__":
    if sys.argv[1] == "compare":
        for pid in [BEN, POW]:
            compare(pid)
        distances()
    else:
        {"neighbours": neighbours, "native": native, "benewah": benewah}[sys.argv[1]]()
