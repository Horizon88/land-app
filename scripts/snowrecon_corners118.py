"""Four Montana desk batches. All network operations pass through the disk log."""

from pathlib import Path
import json, datetime, subprocess, hashlib
from collections import Counter
import snowrecon_corners117 as prev
from snowrecon_corners117 import a, read, save, sh, US
from unittest.mock import patch

D = Path("data/snowrecon_us_corners118")
W = Path("/tmp/sra118-UsaA")
marker = ".lane-UsaA"
cache = Path.home() / ".cache/snowrecon"
shared = [cache.resolve(), Path(".west").resolve()]
GiB = 2**30


def df():
    return dict(
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        free=1024
        * int(subprocess.check_output(["df", "-k", "/"]).splitlines()[-1].split()[3]),
    )


def log(**kw):
    with (D / "disk.jsonl").open("a") as out:
        print(json.dumps(kw, separators=(",", ":")), file=out)


def clean(root, stage, protected=shared):
    before = df()
    base = root.resolve()
    if root.is_symlink() or any(
        base == q or q in base.parents or base in q.parents for q in protected
    ):
        raise ValueError("shared")
    token = root / marker
    if token.is_symlink() or not token.is_file() or token.read_text() != marker:
        raise ValueError("unmarked")
    paths = list(root.rglob("*"))
    if any(p.is_symlink() or base not in p.resolve().parents for p in paths):
        raise ValueError("outside")
    freed = 0
    for p in sorted(paths, key=lambda p: -len(p.parts)):
        if p == token:
            continue
        if p.is_dir():
            p.rmdir()
        else:
            freed += p.stat().st_blocks * 512
            p.unlink()
    log(
        stage=stage,
        before=before,
        after=df(),
        removed_bytes=freed,
        paths=len(paths) - 1,
    )


def batch():
    rows = prev.inventory()[25:125]
    assert prev.PINS == read(prev.D / "run.json")["pins"] and [
        v["rank"] for v in rows
    ] == list(range(546, 646))
    return rows


def start():
    D.mkdir(exist_ok=True)
    if not W.exists():
        W.mkdir(mode=0o700)
        (W / marker).write_text(marker)
    clean(W, "start")
    peaks = read(US / "edge102/peaks.json")
    old = prev.prior_ids()
    ids = {r["corner"] for r in batch()}
    files = [
        *(cache / "us/parcels/MT").rglob("*.json"),
        *(cache / "us/bigbelt-seam").glob("*dnrc.json"),
        Path(".west/MTlots"),
    ]
    matches = set()
    for file in files:
        raw = file.read_bytes()
        matches.update(k for k in ids if k.encode() in raw)
    save(
        D / "inventory.json",
        dict(
            pins=prev.PINS,
            protected=["~/.cache/snowrecon", ".west"],
            cached_parcels=sorted(matches),
            prior={r["id"]: old[r["corner"]] for r in batch() if r["corner"] in old},
            rows=[
                dict(
                    **r,
                    cell=peaks[r["corner"]]["tile"],
                    hint_only=peaks[r["corner"]]["fit"],
                )
                for r in batch()
            ],
        ),
    )
    print("desk", len(matches), read(D / "inventory.json")["prior"], flush=True)
    cal = json.loads(
        subprocess.check_output(["python", "data/s2p90/calibrate90.py"]).splitlines()[
            -1
        ]
    )
    assert cal == read(Path("data/s2p90/control.json"))
    save(D / "control.json", cal)
    clean(W, "inventory")


def records():
    return [json.loads(l) for l in (D / "disk.jsonl").read_text().splitlines()]


def metadata(label, url, params, *, boundary=False):
    cap = 32 * 2**20 if boundary else 1000000
    reserve = 7 if boundary else 6
    import requests

    for turn in range(2):
        old = records()
        if any(
            r.get("status") == 429
            or r.get("host") == url.split("/")[2]
            and r.get("status") in [401, 403]
            for r in old
        ):
            raise RuntimeError("service stopped")
        used = sum(r.get("bytes", 0) for r in old)
        if used + cap > int(0.3 * GiB):
            raise RuntimeError("meter")
        d = df()
        rec = dict(
            **d,
            kind="boundary" if boundary else "metadata",
            source=label,
            host=url.split("/")[2],
            bytes=0,
        )
        if d["free"] < reserve * GiB:
            log(**rec, status="queued_disk")
            raise RuntimeError("queued_disk")
        try:
            with requests.get(
                url,
                params=params,
                headers={"Accept-Encoding": "identity"},
                timeout=25,
                stream=True,
                allow_redirects=False,
            ) as response:
                rec["status"] = response.status_code
                if response.status_code == 504 and not turn:
                    continue
                if not response.ok:
                    raise RuntimeError("HTTP " + str(response.status_code))
                raw = response.raw.read(cap)
                rec["bytes"] = len(raw)
                if len(raw) == cap:
                    raise RuntimeError("metadata cap")
                data = json.loads(raw)
                if "error" in data:
                    raise RuntimeError(
                        "service error " + str(data["error"].get("code"))
                    )
                return data
        except requests.Timeout:
            rec["status"] = "timeout"
            if turn:
                raise
        finally:
            log(**rec)


def rings():
    import snowrecon_remainder104 as q

    assert read(D / "control.json") == read(Path("data/s2p90/control.json"))
    inventory = read(D / "inventory.json")
    for start_rank in range(0, 100, 25):
        todo = [
            r
            for r in batch()[start_rank : start_rank + 25]
            if r["id"] not in inventory["prior"]
            and not (W / ("flags" + r["corner"])).exists()
        ]
        if not todo:
            continue
        keys = [r["corner"] for r in todo]
        data = metadata(
            "DNRC corners",
            q.c.url,
            dict(
                where="PARCELID IN (" + ",".join(map(repr, keys)) + ")",
                outFields="PARCELID",
                outSR=4326,
                geometryPrecision=9,
                f="geojson",
            ),
        )
        roots = {v["properties"]["PARCELID"]: v["geometry"] for v in data["features"]}
        assert roots.keys() == set(keys)
        for row in todo:
            k = row["corner"]
            flags = {}

            def get(tag, url, method="GET", **params):
                assert method == "GET" and url == q.c.url
                params["outFields"] += ",TotalBuildingValue,TotalValue"
                d = metadata(tag, url, dict(where="1=1", **params))
                assert not d.get("exceededTransferLimit") and not d.get(
                    "properties", {}
                ).get("exceededTransferLimit")
                for v in d["features"]:
                    z = v["properties"]
                    flags[z["PARCELID"]] = dict(
                        verified=bool(
                            q.c.comparable(z["OwnerName"])
                            and z["PropType"] in ("Vacant Land", "Improved Property")
                        ),
                        built=z["PropType"] == "Improved Property"
                        or (z["TotalBuildingValue"] or 0) > 0,
                        high_value=(z["TotalValue"] or 0) >= 1000000
                        or (z["TotalBuildingValue"] or 0) >= 500000,
                    )
                return d

            print(row["rank"], flush=True)
            with patch.object(q, "query", get), patch.object(q.s, "W", W, create=True):
                q.ring(k, dict(geometry=roots[k]))
            ring = read(W / ("ring" + k))
            save(W / ("flags" + k), {i: flags[i] for i in ring["records"]})


def layout_inputs():
    import snowrecon_remainder104 as q

    old = prev.prior_ids()
    old.update({k: "521-545" for r in read(prev.D / "screen.json") for k in r["flags"]})
    rows = []
    polygons = {}
    for r in batch():
        k = r["corner"]
        if k in old:
            rows.append(dict(rank=r["rank"], id=r["id"], excluded=old[k]))
            continue
        v = read(W / ("ring" + k))
        flags = read(W / ("flags" + k))
        for i, rec in v["records"].items():
            g = q.c.geometry(rec)
            if i in polygons:
                assert polygons[i].equals(g)
            polygons[i] = g
        ids = {i: r["id"] if f["verified"] else None for i, f in flags.items()}
        graph = {
            i: {
                j
                for j, c in links.items()
                if j in flags and c["reason"] == "same group"
            }
            for i, links in v["links"].items()
        }
        layouts = []
        for group in a.gate.same_owner(graph, ids, [k]):
            if len(group) > 3:
                continue
            p = sh.union_all([polygons[i] for i in group])
            fit = a.gate.site_fit(a.transform(q.edge.ll, p))
            reason = (
                "ownership_unverified"
                if not a.same_block(group, ids)
                else "prior scope" if any(i in old for i in group) else None
            )
            layouts.append(dict(lots=group, parcel_fit=fit, excluded=reason))
        rows.append(
            dict(
                rank=r["rank"],
                id=r["id"],
                corner=k,
                flags=flags,
                links=v["links"],
                layouts=layouts,
            )
        )
    return rows, polygons


def desk():
    rows, polygons = layout_inputs()
    save(W / "footprints", {k: p.wkb_hex for k, p in polygons.items()})
    save(W / "desk", rows)
    print(
        len(polygons),
        Counter(v["parcel_fit"]["status"] for r in rows for v in r.get("layouts", [])),
        flush=True,
    )
    print([r["rank"] for r in rows if r.get("excluded")], flush=True)


def public_ids():
    import snowrecon_remainder104 as q

    geom = {k: sh.from_wkb(p) for k, p in read(W / "footprints").items()}
    for tag, url, where in [
        ("sma", q.u.SMA, "ADMIN_AGENCY_CODE NOT IN ('PVT','UNK','UND')"),
        ("state", q.a.b.STATE, "1=1"),
    ]:
        size = 10 if tag == "sma" else 4
        for i in range(0, len(geom), size):
            file = W / f"{tag}-{i}"
            if file.exists():
                continue
            rings = [
                list(sh.ops.orient(p, sign=-1).exterior.coords)
                for p in sh.get_parts(
                    sh.union_all(
                        [g.envelope for g in list(geom.values())[i : i + size]]
                    )
                )
            ]
            d = metadata(
                tag + " IDs",
                url + "/query",
                dict(
                    f="json",
                    geometry=json.dumps(dict(rings=rings), separators=(",", ":")),
                    inSR=5070,
                    geometryType="esriGeometryPolygon",
                    spatialRel="esriSpatialRelIntersects",
                    where=where,
                    returnIdsOnly="true",
                ),
            )
            save(file, d["objectIds"] or [])
        print(
            tag,
            len(set(n for file in W.glob(tag + "-*") for n in read(file))),
            flush=True,
        )


def recover_boundaries():
    import snowrecon_remainder104 as q

    geom = read(W / "footprints")
    for tag, url in [("state", q.a.b.STATE), ("sma", q.u.SMA)]:
        ids = sorted(
            {
                v
                for i in range(0, len(geom), 10 if tag == "sma" else 4)
                for v in read(W / f"{tag}-{i}")
            }
        )
        print(tag, len(ids), flush=True)
        for j in range(0, len(ids), 1 if tag == "sma" else 6):
            dest = W / f"bound-{tag}-{j}"
            if dest.exists():
                continue
            chunk = ids[j : j + (1 if tag == "sma" else 6)]
            d = metadata(
                tag + " public boundary",
                url + "/query",
                dict(
                    objectIds=",".join(map(str, chunk)),
                    outFields="OBJECTID",
                    outSR=5070,
                    returnZ="false",
                    returnM="false",
                    f="geojson",
                ),
                boundary=True,
            )
            assert not d.get("exceededTransferLimit") and not d.get(
                "properties", {}
            ).get("exceededTransferLimit")
            assert {v["properties"]["OBJECTID"] for v in d["features"]} == set(chunk)
            save(
                dest, [sh.geometry.shape(v["geometry"]).wkb_hex for v in d["features"]]
            )


def local_layers():
    import snowrecon_remainder104 as q

    edge = q.edge
    meta, _, geos, cols = edge.pyogrio.raw.read(
        f"/vsizip/{cache/'us/bigbelt-seam/mt.zip'}/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Fee_State_MT",
        columns=["Own_Type"],
    )
    trees = dict(pad=q.u.index(sh.from_wkb(geos[cols[0] != "PVT"])))
    with edge.fiona.open("zip://" + str(cache / "us/tl_2025_us_aiannh.zip")) as src:
        trees["tribal"] = q.u.index(
            [
                a.transform(edge.xy, sh.geometry.shape(x.geometry))
                for x in src.filter(bbox=(-117, 44, -104, 50))
            ]
        )
    for tag in ["state", "sma"]:
        raw = [g for file in W.glob("bound-" + tag + "-*") for g in read(file)]
        assert len(raw) == len(
            set(i for file in W.glob(tag + "-*") for i in read(file))
        )
        trees[tag] = q.u.index(sh.from_wkb(raw))
    out = {}
    for k, wkb in read(W / "footprints").items():
        p = sh.from_wkb(wkb)
        layers = {
            tag: edge.clip(tree, p.envelope.buffer(10).envelope)
            for tag, tree in trees.items()
        }
        kept, checks = q.permitted_footprint(p, layers)
        out[k] = dict(kept=kept.wkb_hex, checks=checks)
    save(W / "retained", out)


def prefilter(f):
    if f["n"] == 5 or 0.38 <= (f["r2"] or 0) < 0.4:
        return "floor_near_miss"
    if f["n"] >= 6 and (f["r2"] or 0) >= 0.4 and f["floor_m"] is not None:
        return "qualified"
    return "floor_fail"


def screen():
    import snowrecon_batch104 as proxy

    rows = read(W / "desk")
    source = read(W / "retained")
    proxy.W = W

    def local(tile, shapes):
        f = cache / "us/dem" / ("USGS_13_" + tile + ".tif")
        if not f.exists():
            raise FileNotFoundError(tile)
        return f

    for row in rows:
        if row.get("excluded"):
            continue
        row["boundary"] = {k: source[k]["checks"] for k in row["flags"]}
        for v in row["layouts"]:
            keys = v["lots"]
            if v["excluded"]:
                v["status"] = v["excluded"]
                continue
            parts = {i: sh.from_wkb(source[i]["kept"]) for i in keys}
            p = sh.union_all(list(parts.values()))
            v["area_m2"] = p.area
            graph = {
                i: {
                    j
                    for j in keys
                    if j != i and parts[i].intersection(parts[j]).length > 0
                }
                for i in keys
            }
            if not p.area or tuple(keys) not in a.gate.same_owner(
                graph, dict.fromkeys(keys, row["id"]), [row["corner"]]
            ):
                v["status"] = "no positive edge or empty after trim"
                continue
            fit = v["fit"] = a.gate.site_fit(a.transform(proxy.edge.ll, p))
            v["status"] = v["prefilter"] = prefilter(fit)
            if v["status"] != "qualified":
                continue
            try:
                with patch.object(proxy.paths, "source", local):
                    result = proxy.check(p, fit["floor_m"])
            except FileNotFoundError as exc:
                v.update(status="missing_cache", tile=str(exc))
                continue
            drop = result["maximum_m"]
            v.update(
                proxy=result,
                r_median=None if drop is None else drop * proxy.paths.ratio["median"],
                r_p90=None if drop is None else drop * proxy.paths.ratio["p90"],
                status=(
                    "shortlist"
                    if "best" in result
                    else (
                        "upper terrain short"
                        if result["starts"]
                        else "below proxy threshold"
                    )
                ),
            )
        print(row["rank"], Counter(v["status"] for v in row["layouts"]), flush=True)
    save(D / "screen.json", rows)


def eligible(v):
    return (
        not v.get("excluded")
        and v["status"] == "shortlist"
        and prefilter(v["fit"]) == "qualified"
        and bool(v.get("proxy", {}).get("best"))
    )


def finish():
    rows = read(D / "screen.json")
    layouts = [v for r in rows for v in r["layouts"]]
    assert not any(
        eligible(v) for v in layouts
    ), "Shortlisted layouts need a TNM validity check"
    clean(W, "footprint and coarse screen")
    save(
        D / "validity.json",
        dict(
            products=[],
            measurements=[],
            reason="No qualifying footprint with an available proxy reached the threshold.",
            valid_cells=None,
        ),
    )
    clean(W, "close")
    (W / marker).unlink()
    W.rmdir()


def travel():
    centers = {}
    for row in read(D / "screen.json"):
        for v in row["layouts"]:
            f = v["fit"]
            centers["+".join(v["lots"])] = dict(
                audit=(round(f["lon"], 7), round(f["lat"], 7))
            )
    with patch.object(a.nw.n.access, "centers", return_value=centers):
        access = a.nw.n.access.build(cache / "story/access", [])
    save(D / "travel.json", {k: a.nw.n.travel(access, k) for k in centers})


def render():
    from snowrecon_dossiers import install

    rows = read(D / "screen.json")
    directory = US / "corners118"
    directory.mkdir(exist_ok=True)
    places = read(D / "travel.json")
    stats = Counter(v["status"] for r in rows for v in r["layouts"])
    hits = read(D / "validity.json")
    assert not hits["products"] and not hits["measurements"]
    requests = [r for r in records() if r.get("kind")]
    archive = []
    cards = []
    labels = {
        "floor_near_miss": "Five stations",
        "floor_fail": "Weak snow fit",
        "missing_cache": "Grid unavailable",
        "below proxy threshold": "Below proxy threshold",
    }
    for r in rows:
        for v in r["layouts"]:
            key = "+".join(v["lots"])
            f = v["fit"]
            uid = hashlib.sha256(("+screen:" + key).encode()).hexdigest()[:16]
            archive.append(
                dict(
                    id=uid,
                    label=f"MT {r['rank']} · " + " + ".join(v["lots"]),
                    geometry=dict(type="Point", coordinates=[f["lon"], f["lat"]]),
                )
            )
            flags = [r["flags"][i] for i in v["lots"]]
            built = sum(b["built"] for b in flags)
            high = sum(b["high_value"] for b in flags)
            details = "Station filter stopped this layout."
            if "proxy" in v:
                details = (
                    f"Median {v['r_median']:.3f} m · P90 {v['r_p90']:.3f} m"
                    if v["proxy"]["maximum_m"] is not None
                    else "No connected return in the slope band."
                )
            elif "tile" in v:
                details = "Missing 10 m grid · " + v["tile"]
            floor = "unknown" if f["floor_m"] is None else str(f["floor_m"]) + " m"
            km = places[key]
            cards.append(
                f"""<article data-layout="{key}" data-state="{v['status']}">
<small>Rank {r['rank']} · {r['id']}</small><h2>{labels[v['status']]}</h2>
<div>{' + '.join(v['lots'])}</div>
<p>{f['n']} stations · r² {f['r2']}<br>Snow floor {floor}</p>
<p>{details}</p><p>{built} improved · {high} high value</p>
<details><summary>Getting there · km</summary>Airstrip {km['strip']} · public {km['public']} · airline {km['airline']} · major {km['major']}<br>Town {km['town']} · city 50k {km['city50k']} · city 100k {km['city100k']}</details>
<nav></nav></article>"""
            )
    save(US.parent / "dossiers/us-corners118.json", archive)
    summary = dict(
        first=rows[0]["rank"],
        last=rows[-1]["rank"],
        next_rank=rows[-1]["rank"] + 1,
        remaining=5976 - rows[-1]["rank"],
        blocks=len(rows),
        layouts=len(cards),
        statuses=stats,
        shortlisted=0,
        measured=0,
        excluded=read(D / "inventory.json")["prior"],
        requests=len(requests),
        bytes=sum(r["bytes"] for r in requests),
        minimum_free=min(r["free"] for r in requests),
        scratch_bytes=sum(r.get("removed_bytes", 0) for r in records()),
    )
    save(D / "summary.json", summary)
    html = Path("scripts/corners118.html.in").read_text()
    page = directory / "index.html"
    page.write_text(html.replace("<!--cards-->", "\n".join(cards)))
    install(page)
