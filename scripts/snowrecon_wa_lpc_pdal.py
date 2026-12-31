"""Washington same-project 1 m coverage audit. Stop at a proved coverage failure."""

import os, json, subprocess
from pathlib import Path
from pyproj import Transformer
import snowrecon_or3_wa_native as p
from snowrecon_or3_wa_native import e, sh, rio, np, ROOT, WA
from snowrecon_or3_pair import usable_lpc

W = Path(os.environ.get("WA46_WORK", "/tmp/wa46"))
PROJECTS = [
    "WA_CentralWildfire_1_D22",
    "WA_CentralWildfire_2_D22",
    "WA_KingCo_1_2021",
    "WA_PierceCounty_1_2020",
]
ROWS = p.read(p.OUT / "results.json")["washington"]
STRIP = (578550, 5165200, 579711, 5166800)


def init():
    p.W = W
    p.init()


def pdal():
    tooling = ROOT / "data/snowrecon_us_tooling.json"
    cfg = p.read(tooling if tooling.exists() else W / "tooling")["pdal"]
    path = Path(cfg["executable"]).expanduser()
    assert path == Path(cfg["prefix"]).expanduser() / "bin/pdal"
    version = subprocess.check_output([path, "--version"], text=True)
    assert "pdal " + cfg["version"] in version
    return path, cfg["version"]


def project_box(bounds, epsg=3857, pad=0):
    a, b, c, d = bounds
    return Transformer.from_crs(32610, epsg, always_xy=True).transform_bounds(
        a - pad, b - pad, c + pad, d + pad
    )


def local(key, rel, folder):
    dest = folder / rel
    dest.parent.mkdir(exist_ok=True, parents=True)
    key = folder.name + "_" + key if folder.name != PROJECTS[1] and key != folder.name else key
    for attempt in range(3):
        tag = key if not attempt else key + ".retry" + str(attempt)
        r = e.get(tag, e.S3 + folder.name + "/" + rel)
        if r.get("http") == 200 and not r.get("error") and not r.get("truncated"):
            if not dest.exists():
                os.link(W / tag, dest)
            return
        if r.get("http") in (401, 403):
            break
    raise RuntimeError(rel)


def dtm(name, bounds, label):
    init()
    # Keep index receipts separate from PDAL's local mirror.
    folder = W / "mirror" / name
    local(name, "ept.json", folder)
    x, y, _, u, v, _ = e.load(name)["bounds"]
    region = sh.box(*project_box(bounds, pad=5))
    nodes = {}
    queue = {"0-0-0-0"}
    while queue:
        node = queue.pop()
        local(node, "ept-hierarchy/" + node + ".json", folder)
        for k, n in p.read(folder / "ept-hierarchy" / (node + ".json")).items():
            level, i, j, _ = map(int, k.split("-"))
            s = (u - x) / 2**level
            if region.intersects(sh.box(x + i * s, y + j * s, x + (i + 1) * s, y + (j + 1) * s)):
                if n < 0:
                    queue.add(k)
                else:
                    nodes[k] = n
    with p.ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda k: local(k + ".laz", "ept-data/" + k + ".laz", folder), sorted(nodes)))
    binary, version = pdal()
    cfg = e.pipeline(str(folder / "ept.json"), bounds, W / (label + ".tif"), 32610)
    cfg.insert(-1, {"type": "filters.stats", "dimensions": "Classification"})
    e.guard()
    subprocess.run(
        [binary, "pipeline", "--stdin", "--metadata", W / (label + "-stats.json")],
        input=json.dumps(cfg).encode(),
        check=True,
    )
    print(len(nodes), sum(nodes.values()), version)


def header(i):
    init()
    path = W / f"native{i}.tif"
    url = ROWS[WA[i]]["products"][0]
    if not path.exists():
        h, size, tag = p.o.request(url, 0, 65535)
        tail, _, tag2 = p.o.request(url, size - 65536, size - 1)
        assert tag == tag2
        with path.open("wb") as f:
            f.write(h)
            f.seek(size - len(tail))
            f.write(tail)
        (W / f"tag{i}").write_text(tag)
    return path


def control(i):
    path = header(i)
    x, y = {2: (8, 8), 0: (15, 8)}[i]
    with rio.open(path) as d:
        off, size = [
            int(d.get_tag_item(f"BLOCK_{k}_{x}_{y}", "TIFF", bidx=1)) for k in ["OFFSET", "SIZE"]
        ]
        l, b, r, t = map(round, d.window_bounds(d.block_window(1, y, x)))
    if not (W / f"block{i}").exists():
        raw, _, tag = p.o.request(ROWS[WA[i]]["products"][0], off, off + size - 1)
        assert tag == (W / f"tag{i}").read_text()
        with path.open("r+b") as f:
            f.seek(off)
            f.write(raw)
        (W / f"block{i}").touch()
    with rio.open(path) as d:
        z = d.read(1, window=d.block_window(1, y, x), masked=True)
        print(i, z.count(), z.shape, z.min(), z.max(), flush=True)
    bounds = (l + 8, t - 248, l + 248, t - 8)
    p.save(W / f"control{i}.bounds", bounds)
    dtm(PROJECTS[1 if i == 0 else 3], bounds, "control" + str(i))


def metrics(z, t, mask, floor):
    route = p.n.audit.route
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
    run, _ = route.terrain.steep_runs(z, mask & (slope > 35), 3)
    edges = route.links(z, mask, sh.box(*rio.transform.array_bounds(*z.shape, t)), t)
    line = route.descent(edges, z, slope, floor)
    return dict(
        vert_above_floor_m=route.us.above_floor((z, mask, slope, 9), dict(floor_m=floor))[
            "vert_above_floor_m"
        ],
        return_m=abs(float(z.flat[line[0]] - z.flat[line[-1]])) if line else 0.0,
        steep_max_run_m=float(run),
    )


def stats(label):
    s = e.load(label + "-stats.json")["stages"]["filters.stats"]["statistic"][0]
    assert s["name"] == "Classification" and (not s["count"] or s["minimum"] == s["maximum"] == 2)
    return s["count"]


def paired(i):
    from rasterio.warp import reproject, Resampling
    from scipy.ndimage import binary_erosion

    label = "control" + str(i)
    with rio.open(header(i)) as src, rio.open(W / (label + ".tif")) as d:
        window = src.window(*d.bounds).round_lengths()
        window = rio.windows.Window(round(window.col_off), round(window.row_off), 240, 240)
        native = src.read(1, window=window, masked=True)
        assert native.count() == 57600
        observed = d.read(1, masked=True)
        t = d.transform * rio.Affine.scale(3)

        def grid(a):
            z = np.empty((80, 80), dtype="float32")
            reproject(
                a.filled(np.nan),
                z,
                src_transform=d.transform,
                src_crs=d.crs,
                dst_transform=t,
                dst_crs=d.crs,
                src_nodata=np.nan,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
            return z.astype(float)

        ref, obs = map(grid, [native, observed])
        mask = binary_erosion(np.isfinite(obs))
        floor = float(ref[mask].min())
        x, y = [metrics(z, t, mask, floor) for z in [ref, obs]]
        return dict(
            bounds=list(d.bounds),
            native=ROWS[WA[i]]["products"][0],
            ground_points=stats(label),
            covered_1m=int(observed.count()),
            required_1m=57600,
            common_3m=int(mask.sum()),
            datum_m=floor,
            reference=x,
            observed=y,
            eligible=usable_lpc([2], observed.count(), 57600, x, y, True),
            **e.compare(x, y),
        )


def inventory():
    init()
    e.get("wa", e.S3, {"list-type": "2", "prefix": "WA", "delimiter": "/"})
    for name in PROJECTS:
        e.get(name, e.S3 + name + "/ept.json")
    e.get("king2", e.S3 + "WA_KingCo_2_2021/ept.json")
    for i, uid in enumerate(WA[:3]):
        b = project_box(ROWS[uid]["grid"]["bounds"], 4326)
        e.get(
            "tnm" + str(i),
            e.TNM,
            dict(
                bbox=",".join(map(str, b)),
                datasets="Lidar Point Cloud (LPC)",
                max=500,
                outputFormat="JSON",
            ),
        )


def audit(i, r):
    uid = WA[i]
    old = ROWS[uid]
    assert r["lots"] == old["lots"]
    bounds = old["grid"]["bounds"]
    route_box = sh.box(*project_box(bounds, pad=5))
    projects = {}
    for name in ([PROJECTS[0], PROJECTS[1]] if i == 0 else [PROJECTS[i + 1]]):
        x, y, _, u, v, _ = e.load(name)["boundsConforming"]
        projects[name] = dict(
            bounds_3857=[x, y, u, v], intersects=route_box.intersects(sh.box(x, y, u, v))
        )
    tnm = e.load("tnm" + str(i))
    assert tnm["total"] == len(tnm["items"])
    matches = [x for x in tnm["items"] if old["products"][0].split("/")[-3] in x["downloadURL"]]
    if i == 0:
        assert not projects[PROJECTS[0]]["intersects"]
        assert stats("strip") == 0
        with rio.open(W / "strip.tif") as d:
            assert tuple(d.bounds) == STRIP and d.read(1, masked=True).count() == 0
        possible = sh.box(*bounds).difference(sh.box(*STRIP))
        why = "Central Wildfire D22 · No ground points in the eastern test window."
    else:
        assert not any(x["intersects"] for x in projects.values())
        if i == 1:
            (tile,) = matches
            assert "WA_KingCo_2_2021" in tile["downloadURL"] and e.load("king2.meta")["http"] == 404
            b = tile["boundingBox"]
            possible = sh.box(
                *Transformer.from_crs(4326, 32610, always_xy=True).transform_bounds(
                    b["minX"], b["minY"], b["maxX"], b["maxY"]
                )
            ).buffer(5)
            why = "King County B21 · Partition 1 misses the route box. Partition 2 EPT returned HTTP 404. Even its full indexed tile envelope falls short."
        else:
            assert not matches
            possible = sh.GeometryCollection()
            why = (
                "Pierce A20 · The point cloud misses the route box. No matching TNM tile intersects it."
            )
    _, poly, _ = p.n.audit.route.project(r)
    counts = {}
    for step in [1, 3]:
        a, b, c, d = bounds
        shape = ((d - b) // step, (c - a) // step)
        t = rio.transform.from_origin(a, d, step, step)
        mask = p.n.audit.geometry_mask([poly.buffer(5)], shape, t, invert=True)
        hit = (
            p.n.audit.geometry_mask([possible], shape, t, invert=True, all_touched=True)
            if not possible.is_empty
            else np.zeros_like(mask)
        )
        total = int(mask.sum())
        maximum = int((mask & hit).sum())
        assert maximum * 100 < 99 * total
        if step == 3:
            assert total == old["required_cells"]
        counts[str(step)] = dict(required=total, at_most=maximum, missing_at_least=total - maximum)
    keys = ["lots", "basis", "adjacent", "outside_block", "outside_layout", "unidentified"]
    pair = (
        paired(i)
        if i != 1
        else dict(skipped="Partition 2 EPT unavailable. Partition 1 outside route box.")
    )
    if i == 0:
        why += f" The paired return differs by {abs(pair['delta']['return_m'])} m."
    return dict(
        status="pending_lidar",
        reason=why,
        route_box_32610=bounds,
        projects=projects,
        tnm_total=tnm["total"],
        same_project_tiles=[dict(bounds=x["boundingBox"], url=x["downloadURL"]) for x in matches],
        coverage=counts,
        control=pair,
        neighbours=dict(
            status="pending_lidar",
            reason="Coverage gate failed before block search",
            **{k: old[k] for k in keys if k in old},
        ),
    )


def publish():
    init()
    rows = {WA[i]: audit(i, r) for i, r in enumerate([*p.cards(), p.pierce()])}
    path = p.PUBLIC / "lidar-ept.json"
    notes = p.read(path)
    for uid, row in rows.items():
        alias = uid if uid != WA[2] else "PNW-53053-0718201000"
        c = row["coverage"]["1"]
        notes[alias] = notes[alias][:2] + [
            row["reason"],
            f"Ground lidar pending · At least {c['missing_at_least']} of {c['required']} required 1 m cells are missing. Neighbour layouts await coverage.",
        ]
        print(uid, row["coverage"])
    charges = [list(map(int, x.split())) for x in (W / "charges").read_text().splitlines()]
    log = dict(
        bytes=sum(x for x, _ in charges),
        min_free_bytes=min(y for _, y in charges),
        finish_free_bytes=e.guard(),
        requests=[e.load(f.name) for f in sorted(W.glob("*.meta"))],
        ranges=[json.loads(x) for x in (W / "attempts").read_text().splitlines()],
    )
    assert (
        log["bytes"]
        == int((W / "meter").read_text())
        == sum(x["size"] for x in log["requests"]) + sum(x["bytes"] for x in log["ranges"])
    )
    # Store EPT node coordinates as numbers, separate from the public directory.
    for rec in log["requests"]:
        if "/ept-data/" in rec["url"] or "/ept-hierarchy/" in rec["url"]:
            rec["directory"], leaf = rec.pop("url").rsplit("/", 1)
            node, rec["extension"] = leaf.split(".")
            rec["node"] = list(map(int, node.split("-")))
    out = ROOT / "data/snowrecon_us_wa_lpc"
    out.mkdir(exist_ok=True)
    p.save(out / "sources.json", log)
    p.save(
        out / "results.json",
        dict(pdal=pdal()[1], strip_32610=STRIP, strip_ground_points=stats("strip"), rows=rows),
    )
    p.save(path, notes)


if __name__ == "__main__":
    init()
    pdal()
    inventory()
    dtm(PROJECTS[1], STRIP, "strip")
    for i in (2, 0):
        control(i)
    publish()
