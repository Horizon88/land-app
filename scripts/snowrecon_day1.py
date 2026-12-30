"""Day 1. Read-only Phase B dispatch and consolidated evidence.

--dry-run needs only a checkout and requirements.txt. Use --live for CKAN.
The survey host also needs the Run 122 layers, osmium, openpyxl, and #322
catalogues. --replay-local additionally needs the archived Run 83 zips and
the two Sapporo MOJ archives. It never requests missing source files.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import shapely as sh
import snowrecon_furano_rusutsu_fringe as fringe
import snowrecon_minyurin as forest
import snowrecon_niseko_coast as coast
import snowrecon_yubari_ring as whole
from snowrecon_niseko_coast import (
    ROOT,
    b,
    base,
    c,
    core,
    inputs,
    mid,
    native,
    require,
    view,
)

CACHE = base.CACHE
FIXTURE = ROOT / "tests/fixtures/day1/synthetic.zip"
PINS = ROOT / "data/snowrecon_moj2026_day1_pins.json"
LOOKUP = ROOT / "data/snowrecon_day1_lookup.csv"
REPORT = ROOT / "docs/snowrecon_day1.json"
SHARED = "scripts/snowrecon_moj2026.json"
ACCESS = ("strip", "public", "airline", "major", "centre", "50k", "100k")
LIMIT = 2 * 1024**3


def space(tmp):
    require(shutil.disk_usage("/").free > 3 * 1024**3, "disk floor")
    require(
        sum(
            p.stat().st_size
            for p in tmp.rglob("*")
            if p.is_file() and not p.is_symlink()
        )
        < LIMIT,
        "scratch cap",
    )


def footprints():
    out = {}

    def add(name, key, geom, product):
        g = sh.geometry.shape(geom)
        h = c.digest(g)
        v = out.setdefault(h, dict(town=name, geometry=geom, ids=[], sources=[]))
        require(name == v["town"], "conflicting municipality")
        if key not in v["ids"]:
            v["ids"].append(key)
        if product not in v["sources"]:
            v["sources"].append(product)

    for product in (inputs.BOOK95, inputs.CANDIDATE_BOOK, inputs.DECISIONS):
        data = b.read(product)
        for group in data.get("groups", data.get("cards")):
            for r in [group, *group.get("alternatives", [])]:
                require(r["audit"], "missing book audit")
                add(
                    r.get("town", r.get("municipality")),
                    r["id"],
                    r["map"]["base"],
                    product,
                )
    hb = b.read(inputs.HB035_TOMAMU)
    require(hb["identity"]["hash"] == hb["lots"][0]["hash"], "Tomamu lot")
    add(
        hb["identity"]["town"], "HB-035", hb["lots"][0]["geometry"], inputs.HB035_TOMAMU
    )
    return out


def regions():
    return {
        p["N03_004"]: p["N03_002"].removesuffix("振興局").removesuffix("総合")
        for f in b.scan.boundaries()
        for p in [f["properties"]]
        if p["N03_002"]
    }


def compare_forest(g, parts, a13):
    """Area by class is non-exclusive. Divide mixed stands by recorded area."""
    classes = defaultdict(list)
    types = Counter()
    cover = []
    protected = []
    for geom, rows in parts:
        clip = g.intersection(geom)
        if not clip.area:
            continue
        cover.append(clip)
        total = sum(a for a, _, _ in rows)
        for area, codes, kind in rows:
            for code in codes:
                classes[str(code)].append(clip)
                if 11 <= code <= 27:
                    protected.append(clip)
            if total:
                types[kind] += clip.area * area / total
        if not total:
            types["unknown"] += clip.area
    plan = sh.union_all(protected)
    known = sh.union_all(cover)
    mapped = g.intersection(a13)
    differences = []
    for side, geom in (
        ("register_only", plan.difference(mapped)),
        ("a13_only", mapped.intersection(known).difference(plan)),
    ):
        for piece in sh.get_parts(geom):
            if not piece.area:
                continue
            width = whole.width(piece)
            differences.append(
                dict(
                    side=side,
                    m2=piece.area,
                    width_m=width,
                    review="sliver_review" if width <= whole.LIMIT else "forest_review",
                )
            )
    total = sum(types.values())
    return dict(
        area_m2=g.area,
        covered_m2=known.area,
        unmapped_m2=g.difference(known).area,
        a13_m2=mapped.area,
        protected_m2=plan.area,
        classes_m2={k: sh.union_all(v).area for k, v in classes.items()},
        type_share={k: v / total for k, v in types.items()},
        differences=differences,
        status="forest_review"
        if differences
        else "no_coverage"
        if not known.area
        else "compared",
    )


def forest_overlay(path, targets):
    require(view.digest(forest.A13) == A13_SHA, "A13 checksum")
    import pyogrio.raw

    # Join inside the cache reader. No identifiers or raw attributes are returned.
    with zipfile.ZipFile(path) as z:
        (shp,) = [n for n in z.namelist() if n.endswith("_s.shp")]
        (book,) = [
            n
            for n in z.namelist()
            if n.endswith(".xlsx")
            and (
                n.endswith("森林簿データ.xlsx")
                or n.encode("cp437", errors="ignore")
                .decode("cp932", errors="ignore")
                .endswith("森林簿データ.xlsx")
            )
        ]
        # Read in memory to avoid encoding of the legacy Japanese subdirectories in GDAL.
        with tempfile.TemporaryDirectory(dir=SCRATCH) as folder:
            for ext in ("shp", "dbf", "shx", "prj"):
                require(z.getinfo(shp[:-3] + ext).file_size < LIMIT // 4, "scratch cap")
                Path(folder, "units." + ext).write_bytes(z.read(shp[:-3] + ext))
            meta, _, wkb, (keys,) = pyogrio.raw.read(
                Path(folder, "units.shp"), columns=["KEYCODE"], encoding="CP932"
            )
        epsg = int(meta["crs"].split(":")[1])
        require(2443 <= epsg <= 2461, "unexpected forest CRS")
        tree = sh.STRtree(sh.from_wkb(wkb))
        local = {k: core.to_metres(g, epsg, 6668) for k, g in targets.items()}
        wanted = {keys[i] for g in local.values() for i in tree.query(g)}
        rows = defaultdict(list)
        sheet = forest.cells(zipfile.ZipFile(io.BytesIO(z.read(book))), 1, "AHIJKLMNO")
        header = next(sheet)
        require(
            header["A"] == "KEYCODE"
            and header["H"] == "面積"
            and header["O"].startswith("林種")
            and all(header[k].startswith("森林種類") for k in "IJKLMN"),
            "forest schema",
        )
        for r in sheet:
            if r.get("A") not in wanted:
                continue
            codes = [int(r[k]) for k in "IJKLMN" if r.get(k) and int(r[k])]
            kind = r.get("O", "unknown")
            require(kind == "unknown" or kind.isdecimal(), "forest type code")
            rows[r["A"]].append((float(r.get("H", 0)), codes, kind))
    require(rows or not wanted, "no register join")
    bounds = sh.union_all([g.envelope.buffer(0.001) for g in targets.values()])
    a13 = sh.STRtree(
        base.bst.forest.load_kind(
            forest.A13, "hoan", bounds, simplify=False, windowed=True
        )
    )
    results = {}
    for key, g in local.items():
        src = targets[key]
        a = sh.union_all(a13.geometries.take(a13.query(src)))
        matches = [
            (sh.make_valid(tree.geometries[i]), rows[keys[i]])
            for i in tree.query(g)
            if keys[i] in rows
        ]
        results[key] = compare_forest(
            g, matches, core.to_metres(a, epsg, 6668) if not a.is_empty else a
        )
    return results


SOURCES = (
    inputs.NISEKO_COAST,
    inputs.FURANO_RUSUTSU_FRINGE,
    inputs.RING115,
    inputs.FEWLOT_FURANO,
    inputs.SAPPORO_FEWLOT_OPS,
    inputs.FURANO_FOLLOWUP,
    inputs.DISCRETION_SWEEP,
    inputs.FURANO_MIDLOT,
    inputs.NISEKO_MIDLOT,
    inputs.VERIFIED_FRINGE,
    inputs.FURANO_VERIFIED,
)

SOURCE_PINS = {
    "docs/snowrecon_niseko_coast.json": "b3b0e8796cc6332e29976e4c51c727d4e6b5abd55c5a8da3f476c39a9158a736",
    "docs/snowrecon_furano_rusutsu_fringe.json": "97875045069828b92796a1a3d96b1d0f56524d819c8f98147bde23b905ad1938",
    "docs/snowrecon_fewlot_niseko_ring.json": "d0181d0c820c784189e32fbbcfef7f04da993742ae9c167743e5a34cf0ec454f",
    "docs/snowrecon_fewlot_furano.json": "c203ce3cf33f14388bfe1034193400b362b768f048b6732750c2a44f5648a947",
    "docs/snowrecon_sapporo_fewlot_ops.json": "55c6c4982d5f2c0ffa1c8a1b290c4a089b056488f4d84cab69ed7ff89ef937d4",
    "docs/snowrecon_furano_followup.json": "4cfacaeacc00581c2f990b6c1d6c0abc12f08e4265d7a78783a3e6cc7f28a82b",
    "docs/snowrecon_discretion_sweep.json": "5eda99a6c825d4c1c8812b09e7a2b385a73eba62237e9a45727c1420e0d35256",
    "docs/snowrecon_furano_midlot.json": "92694a4b70b10df0e33baddd7b9fda8e9f137868b758b6d7f399d0b22dcb4ec3",
    "docs/snowrecon_niseko_midlot.json": "d866d5faf4c17635be98550c518e4695fd5fdfc115255c6d38c705c30753fee3",
    "docs/snowrecon_verified_fringe.json": "b32c34d8de4256f989f6cd8bd83f46c8b71ba199a6abe2383a2a42c466f0262c",
    "docs/snowrecon_furano_verified.json": "6fe520f6847b54cb240df8859cb309d65c6a7d8406ee69713937741d1314733f",
    "scripts/snowrecon_moj2026.json": "74f239931a43e64bb6262ef663deb703a00838ab7b2474017899f29a17861f60",
    "docs/snowrecon_candidate_book.json": "361ed63468317ab6e4a013b84615ea1a264a970121575e13e4be63ab33cc2845",
    "docs/snowrecon_candidate_book_v2.json": "5a132fd4db38d4dbbdd0d13dd9ed8acf4a1e78ecd08fc062bbbb18bae0cdae42",
    "docs/snowrecon_decisions.json": "1b2d73d10ea107bf186e98fcf98c1ba14c58284586fae458bba30aaefd39f346",
    "docs/snowrecon_hb035_tomamu.json": "5cb4548d928a4ec3247b2084bf530bff491339d74a8e1b6d14b3818a87352b31",
}
SCRATCH = Path("/tmp/sr130")
A13_SHA = "1bd1bb84f0840a1829a92406de21dc4fe2965170e6ae12e4778d5dc3f6475d9a"


def pending():
    """Account for the lead, variant, and survey lanes separately. Never pitch an unselected trial."""
    result = []
    sapporo = b.read(inputs.VERIFIED_FRINGE)["sapporo"]
    biei = b.read(inputs.FURANO_VERIFIED)["audits"]
    audits = {tuple(sorted(x["amx"])): x for x in sapporo}
    old = b.read(inputs.FURANO_FOLLOWUP)
    for r in old["cards"]:
        (audit,) = [x for x in biei if x["amx"] == r["hash"]]
        audits[tuple(sorted(r["lots"]))] = audit

    def add(product, path, lots, reason=None, keys=()):
        a = audits.get(tuple(sorted(lots)))
        v = dict(product=product, path=path, lots=lots, keys=keys)
        if a and a["audit"]:
            require(
                len(a["agreement"]) == len(lots) and min(a["agreement"]) >= 0.95,
                "prior match",
            )
            v.update(
                status="already_audited",
                agreement=a["agreement"],
                site=a.get("site", a.get("id")),
            )
        else:
            v["status"] = reason or "upgrade"
        result.append(v)

    for i, r in enumerate(b.read(inputs.RING115)["rows"]):
        if r.get("lane") == "pending_moj":
            add(inputs.RING115, f"rows/{i}", r["lots"], keys=r["keys"])
    for i, r in enumerate(b.read(inputs.SAPPORO_FEWLOT_OPS)["rows"]):
        add(inputs.SAPPORO_FEWLOT_OPS, f"rows/{i}", r["lots"])
        if r.get("variant"):
            add(inputs.SAPPORO_FEWLOT_OPS, f"rows/{i}/variant", r["variant"]["lots"])
    for i, r in enumerate(b.read(inputs.FEWLOT_FURANO)["rows"]):
        if r.get("gate") == "pending_moj":
            add(inputs.FEWLOT_FURANO, f"rows/{i}", r["lots"])
    for i, r in enumerate(old["cards"]):
        add(inputs.FURANO_FOLLOWUP, f"cards/{i}", r["lots"])
        for j, t in enumerate(r["trials"]):
            if t.get("gate") == "pending_moj":
                add(
                    inputs.FURANO_FOLLOWUP,
                    f"cards/{i}/trials/{j}",
                    r["lots"] + t["added"],
                    "unselected_trial",
                )
    for i, r in enumerate(b.read(inputs.FURANO_MIDLOT)["seeds"]):
        if r.get("lane") == "pending_moj":
            add(inputs.FURANO_MIDLOT, f"seeds/{i}", r["lots"], r["gate"])
    for group in ("rows", "pending"):
        for i, r in enumerate(b.read(inputs.DISCRETION_SWEEP)[group]):
            if r.get("lane") == "pending_moj":
                add(
                    inputs.DISCRETION_SWEEP,
                    f"{group}/{i}",
                    r["id"].split("+"),
                    "terrain_pending" if group == "pending" else None,
                    r.get("keys", []),
                )
    require(not b.read(inputs.NISEKO_MIDLOT)["sites"], "unexpected Niseko leads")
    return result


def work():
    shared = {Path(p["url"]).name[:5]: p for p in b.read(SHARED)}
    a = b.read(inputs.NISEKO_COAST)
    f = b.read(inputs.FURANO_RUSUTSU_FRINGE)
    queue = a["queue"]
    towns = {}
    for name, z in queue["cells"].items():
        code = coast.COAST[name]
        item = queue["archives"][code]
        pin = shared[code]
        require(
            Path(pin["url"]).name == item["filename"]
            and pin["sha256"] == item["sha256"]
            and re.fullmatch("[0-9a-f]{64}", pin["sha256"]),
            "coast checksum",
        )
        rows = a["towns"][name]["rows"]
        towns[name] = dict(
            code=code,
            run=127,
            cells=sorted(z),
            sets=len(rows),
            gaps=[],
            pin=pin,
            finds=[r for r in queue["finds"] if r["town"] == name],
            keys=sorted({k for r in rows for k in r.get("keys", [])}),
        )
    require(
        sorted({k for t in towns.values() for k in t["keys"]}) == queue["keys"],
        "coast tiles",
    )
    for name, q in f["queue"].items():
        t = f["towns"][name]
        require(
            q["code"] == f["codes"][name]
            and sorted(q["cells"]) == sorted(t["cells"])
            and q["amx_gap"] == t["amx_gap"],
            "fringe census",
        )
        towns[name] = dict(
            code=q["code"],
            run=129,
            cells=q["cells"],
            gaps=q["amx_gap"],
            sets=len(t["rows"]),
            keys=sorted(
                {k for x in [*q["finds"], *t["rows"]] for k in x.get("keys", [])}
            ),
            finds=q["finds"],
            pin=None,
        )
    require(set(towns) == set(coast.COAST) | set(fringe.TOWNS), "town roster")
    verified = b.read(inputs.VERIFIED_FRINGE)["archives"]
    require(
        all(view.digest(ROOT / p) == h for p, h in SOURCE_PINS.items()), "queue drift"
    )
    for n, q in towns.items():
        require(sorted(q["cells"]) == sorted(fringe.cells(n)), "mesh drift")
    return dict(
        towns=towns,
        prior=pending(),
        pins=SOURCE_PINS,
        sweep=dict(
            Counter(x["gate"] for x in b.read(inputs.FURANO_FOLLOWUP)["sweep"]["rows"])
        ),
        local={
            k: v
            for k, v in shared.items()
            if any(
                p["sha256"] == v["sha256"]
                for p in verified.values()
                if p["filename"].startswith("011")
            )
        },
    )


def match(parts, geometries):
    """Independent per-lot IoU followed by the shared #128 label/geometry audit."""
    tree = sh.STRtree([g for g, _ in parts])
    hits = [
        max(
            (
                (base.agreement(g, parts[i][0]), int(i))
                for i in tree.query(g, predicate="intersects")
            ),
            default=(0, None),
        )
        for g in geometries
    ]
    result = dict(agreement=[x for x, _ in hits], audit=False)
    if (
        not hits
        or min(result["agreement"]) < 0.95
        or len(set(i for _, i in hits)) != len(hits)
    ):
        return result
    selected = [parts[i] for _, i in hits]
    lots = {c.digest(g): g for g, _ in selected}
    refs = {c.digest(g): ref for g, ref in selected}
    if len(lots) == len(hits) and fringe.audit(
        list(lots), lots, refs, {base.audit.key(v): g for g, v in parts}
    ):
        result.update(
            audit=True,
            lots=list(lots),
            refs=list(refs.values()),
            geometry=sh.geometry.mapping(sh.union_all(list(lots.values()))),
        )
    return result


def local_match(plan):
    rows = [r for r in plan["prior"] if r["status"] in ("upgrade", "terrain_pending")]
    shapes = b.read(inputs.RING115)["shapes"]
    parts = []
    for pin in plan["local"].values():
        path = CACHE / Path(pin["url"]).name
        require(view.digest(path) == pin["sha256"], "local MOJ pin")
        parts.extend(b.whole_lots(whole.fringe.stream(path)))
    return {
        r["path"]: match(parts, [sh.geometry.shape(shapes[k]) for k in r["lots"]])
        for r in rows
    }


CKAN = "https://www.geospatial.jp/ckan/api/3/action/"


def allowed(url):
    p = urllib.parse.urlparse(url)
    require(
        p.scheme == "https"
        and p.netloc in ("geospatial.jp", "www.geospatial.jp")
        and p.path.startswith("/ckan/"),
        "network denied",
    )


def api(action, **params):
    url = CKAN + action + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=35) as f:
        require(f.status == 200, "CKAN response")
        data = json.load(f)
        require(data["success"], "CKAN action")
        return data["result"]


def resolve(task):
    if task.get("url"):
        return task["url"]
    if task["kind"] == "forest":
        resources = api("package_show", id="2014minyurinshp")["resources"]
        matches = {
            r["url"]
            for r in resources
            if task["region"] in r["name"] and r["url"].lower().endswith(".zip")
        }
    else:
        results = api("package_search", q=task["town"] + " 登記所", rows=100)["results"]
        matches = {
            r["url"]
            for group in results
            for r in group["resources"]
            if re.fullmatch(task["code"] + r"-\d+-2026\.zip", Path(r["url"]).name)
        }
    require(len(matches) == 1, "resource_unavailable")
    return matches.pop()


def save(path, obj):
    tmp = path.with_suffix(".part")
    tmp.write_text(
        json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    )
    tmp.replace(path)


def fetch(url, dest, tmp):
    allowed(url)
    with urllib.request.urlopen(url, timeout=120) as f, dest.open("wb") as target:
        require(f.status == 200, "resource_unavailable")
        while block := f.read(1024**2):
            space(tmp)
            require(target.tell() + len(block) <= LIMIT, "archive size")
            target.write(block)
    return view.digest(dest)


def obtain(task, tmp, cache, pins, download=fetch):
    key = task["key"]
    saved = pins.get(key, {})
    expected = task.get("sha256") or saved.get("sha256")
    url = saved.get("url") or resolve(task)
    if task.get("url"):
        require(url == task["url"], "resource identity")
    allowed(url)
    name = Path(urllib.parse.urlparse(url).path).name
    require(name.lower().endswith(".zip"), "archive filename")
    dest = cache / saved.get("filename", name)
    if expected and dest.is_file() and view.digest(dest) == expected:
        return dict(
            status="ready",
            url=url,
            filename=name,
            sha256=expected,
            bytes=dest.stat().st_size,
            cached=True,
            repeat=saved.get("repeat"),
        )
    with tempfile.TemporaryDirectory(dir=cache) as scratch:
        part = Path(scratch) / name
        first = download(url, part, tmp)
        result = dict(
            url=url,
            filename=name,
            bytes=part.stat().st_size,
            sha256=first,
            cached=False,
        )
        if expected:
            if first != expected:
                return dict(result, status="pin_mismatch", expected=expected)
            if saved:
                result["repeat"] = saved["repeat"]
        else:
            second = download(url, part, tmp)
            result["repeat"] = second
            if first != second:
                return dict(result, status="pin_mismatch")
        if not zipfile.is_zipfile(part):
            return dict(
                result,
                status="forest_source_unusable"
                if task["kind"] == "forest"
                else "resource_unavailable",
            )
        with zipfile.ZipFile(part) as z:
            if task["kind"] == "forest" and not all(
                any(n.endswith(ext) for n in z.namelist())
                for ext in ("_s.shp", ".xlsx")
            ):
                return dict(result, status="forest_source_unusable")
        # Do not overwrite a different cached snapshot or follow an existing symlink.
        if dest.exists() or dest.is_symlink():
            dest = cache / (first + "-" + name)
            result["filename"] = dest.name
        if dest.exists() or dest.is_symlink():
            require(dest.is_file() and view.digest(dest) == first, "cache collision")
        else:
            part.replace(dest)
        if not expected:
            pins[key] = dict(result)
        return dict(result, status="ready")


def attempt(fn):
    try:
        return fn()
    except urllib.error.HTTPError as e:
        return dict(status="resource_unavailable", http=e.code)
    except (Exception, SystemExit) as e:
        if (
            "disk floor" in str(e)
            or "scratch cap" in str(e)
            or getattr(e, "errno", None) == 28
        ):
            raise
        return dict(status="resource_unavailable", error=type(e).__name__)


def acquire_all(tasks, status, tmp, cache, pins, download=fetch, checkpoint=None):
    out = {}
    for task in tasks:
        if status != 200:
            result = dict(status="ckan_down", http=status)
        else:
            result = attempt(lambda: obtain(task, tmp, cache, pins, download))
            if checkpoint:
                checkpoint(pins)
        out[task["key"]] = result
    return out


def tasks(plan, areas):
    for n, v in plan["towns"].items():
        yield dict(key=n, kind="moj", town=n, code=v["code"], **(v["pin"] or {}))
    for reg in sorted(set(areas)):
        code = next((k for k, v in forest.ZONES.items() if v[0] == reg), None)
        yield dict(
            key="forest/" + reg,
            kind="forest",
            region=reg,
            **({"url": inputs.MINYURIN_SOURCES[code][0]} if code else {}),
        )


def route_inputs():
    """The coast adapter reads current merged cards instead of a removed pre-squash branch."""
    hashes = set()

    def walk(v):
        if isinstance(v, dict):
            if v.get("type") in ("Polygon", "MultiPolygon") and "coordinates" in v:
                hashes.add(c.digest(sh.geometry.shape(v)))
            else:
                for child in v.values():
                    walk(child)
        elif isinstance(v, list):
            for child in v:
                walk(child)

    for path in (
        *coast.ring.EXCLUDE,
        inputs.SAPPORO_VERIFIED,
        inputs.HB035_TOMAMU,
        inputs.DISCRETION_SWEEP,
        inputs.VERIFIED_FRINGE,
        inputs.FURANO_VERIFIED,
        inputs.SWEETGRASS_NISEKO,
        inputs.LIFT_GROWTH,
        inputs.LOT_MIN,
        inputs.SKITHROUGH_PREVIEW,
        inputs.YUBARI_RING_CARDS,
    ):
        walk(b.read(path))
    return hashes


def dispatch(name, q, archive, tmp, env, cap, seen):
    """Call the two verified entry points without invoking their publishers."""
    pin = dict(archive, match=True, actual=archive["sha256"])
    d = dict(
        archives={q["code"]: pin},
        adjacent={},
        shapes={},
        sites=[],
        targets={
            k: v
            for k, v in base.targets_for_rays().items()
            if k in ("niseko", "rusutsu", "yotei")
        },
    )
    with (
        patch.object(base, "TMP", tmp),
        patch.object(base, "CACHE", CACHE),
        patch.object(coast, "TMP", tmp),
        patch.object(fringe, "TMP", tmp),
        patch.object(base, "space", lambda: space(SCRATCH)),
        patch.object(view, "space", lambda: space(SCRATCH)),
        patch.dict(os.environ, SNOWRECON_MOJ_CACHE=str(CACHE)),
    ):
        if q["run"] == 127:
            with (
                patch.object(whole, "TOWNS", coast.TOWNS),
                patch.object(
                    whole,
                    "cells",
                    lambda n: {
                        k: v
                        for k, v in whole.original_cells(n).items()
                        if v["version"] == "v1"
                    },
                ),
            ):
                with patch.dict(
                    base.audit.MANIFEST, {pin["sha256"]: str(CACHE / pin["filename"])}
                ):
                    t = coast.verified(name, d, whole, cap, env, seen)
                    upgrades = coast.upgrades(q["finds"], pin)
        else:
            # This entry point reads zips from its scratch directory. Link the
            # checked cache file there, without copying or editing the archive.
            alias = tmp / Path(pin["url"]).name
            alias.symlink_to((CACHE / pin["filename"]).resolve())
            d.update(
                archives={name: pin},
                towns={},
                cards={},
                queue={name: dict(finds=q["finds"])},
                listed=listed(),
            )
            fringe.phase_b(d, env, whole.Terrain(tmp), cap)
            t = d["towns"][name]
            upgrades = d["queue"][name]["finds"]
    return reconcile_town(name, q, t, d, upgrades, CACHE / pin["filename"])


def local_gates(matches, parts, env, tmp):
    for path, r in matches.items():
        if not r["audit"]:
            continue
        name = b.read(inputs.RING115)["rows"][int(path.split("/")[1])]["town"]
        g = sh.geometry.shape(r["geometry"])
        records = {k: whole.describe(parts[k], env) for k in r["lots"]}
        r.update(
            town=name,
            id=c.digest(g),
            records=records,
            gate="native",
            review=[v for rec in records.values() for v in rec["review"]],
        )
        with patch.object(base, "describe", whole.describe):
            shapes = {}
            r["neighbours"] = base.neighbours(
                [r], [(p, {}, None) for p in parts.values()], env, shapes
            )
        if any(rec["blocks"] for rec in records.values()):
            r["gate"] = "land"
        else:
            # Replay eligibility only. No new long-range view tiles for an offline audit.
            cap = mid.Budget(tmp, 0)
            r["keys"] = view.keys(g)
            cap.acquire(r["keys"])
            r.update(
                base.measure(
                    (g, g, {k: (str(cap.paths[k]), cap.verified[k]) for k in r["keys"]})
                )
            )
            if r["gate"] == "native":
                floor = b.floor

                def region(n, p, **kwargs):
                    if kwargs["version"] != "v1":
                        return "fail"
                    kwargs["region"] = "Shiribeshi"
                    return floor(n, p, **kwargs)

                with (
                    patch.object(b, "floor", region),
                    patch.object(base.lidar, "load", cap.load),
                    patch.object(base.lidar, "prefetch", lambda g: None),
                ):
                    r["gate"] = whole.decide(r, g, env, cap)
            if name not in listed() and "verify-doyu" in r.get("needs", []):
                r["needs"].remove("verify-doyu")
        fringe.access_cards(dict(cards={r["id"]: r}, shapes=shapes))
    return matches


def listed():
    return [
        m["name"]
        for group in b.read(inputs.DOYU_TABLE)["districts"].values()
        for m in group["municipalities"]
    ]


def qualifies(r, records):
    if not (
        r.get("audit")
        and r["gate"] == "eligible"
        and not r.get("miss")
        and not r.get("review")
        and 1 <= len(r["lots"]) <= 5
    ):
        return False
    if any(
        records[k]["blocks"]
        or records[k]["review"]
        or any(x in records[k]["overlaps"] for x in ("hoan", "kokuyu"))
        for k in r["lots"]
    ):
        return False
    return (
        r["floor"] == "pass"
        and r["cat"]
        and r["cat_grade"] <= 25
        and r["road_m"] <= 1000
        and (
            r["steep"] < 100 or r.get("avoidance", {}).get("verdict") == "steep_warning"
        )
    )


def reconcile_town(name, q, t, d, upgrades, path):
    require(sorted(t["cells"]) == sorted(q["cells"]), "dispatch cells")
    meshes = sh.STRtree([b.cell(k) for k in q["cells"]])
    gap = set(q["cells"])
    for g, _ in b.whole_lots(whole.fringe.stream(path)):
        gap.difference_update(
            q["cells"][i] for i in meshes.query(g, predicate="intersects")
        )
        if not gap:
            break
    cards = {}
    for row in t["rows"]:
        if not qualifies(row, t["records"]):
            continue
        if "geometry" not in row:
            row["refs"] = [t["records"][k]["ref"] for k in row["lots"]]
            row["geometry"] = sh.geometry.mapping(
                sh.union_all([sh.geometry.shape(d["shapes"][k]) for k in row["lots"]])
            )
        require(
            all(k in t.get("adjoining", t.get("adjacent", {})) for k in row["lots"]),
            "adjoining census",
        )
        cards[row["id"]] = row
    if cards:
        fringe.access_cards(dict(cards=cards, shapes=d["shapes"]))
    return dict(
        status="done" if t["records"] else "no_lots",
        moj_gaps=sorted(gap),
        ledger=t,
        gates=dict(Counter(r["gate"] for r in t["rows"])),
        lookups=list(cards),
        upgrades=upgrades,
        neighbours=d["adjacent"],
        shapes=d["shapes"],
    )


def fixture_travel(g):
    # Exercise the packet schema offline. Production uses #322's complete catalogues.
    import snowrecon_access as access

    points = b.read("docs/snowrecon_access.json")["points"]
    airports = [p for p in points if len(p) == 10]
    places = [p for p in points if len(p) == 6]
    groups = [
        airports,
        [p for p in airports if p[2] == "public"],
        [p for p in airports if p[5]],
        [p for p in airports if p[6]],
        places,
        *[[p for p in places if p[1] >= n] for n in (50000, 100000)],
    ]
    xy = access.origin(sh.geometry.mapping(g))
    result = {}
    for category, group in zip(ACCESS, groups):
        km, name = min(
            (access.distance(xy, p[-2:]), p[1 if len(p) == 10 else 0]) for p in group
        )
        result[category] = [name, km]
    return result


def fixture_dispatch(tmp, vertical=150):
    """Both archive readers and #128 run for real. Only terrain/environment are synthetic."""
    g, ref = next(b.whole_lots(whole.fringe.stream(FIXTURE)))
    site = dict(
        id=c.digest(g), parcels=[sh.geometry.mapping(g)], needs=["moj2026_audit"]
    )
    sha = view.digest(FIXTURE)
    pin = dict(filename=FIXTURE.name, url=str(FIXTURE), sha256=sha, match=True)
    n = "synthetic"
    mesh = b.climate.mesh_code(g.centroid.y, g.centroid.x)
    q = dict(cells=[mesh], code=n, run=129, finds=[site])

    def simulate(name, t, lots, halo, d, env, cache, cap, refs):
        keys = list(lots)
        audit = fringe.audit(keys, lots, refs, {base.audit.key(ref): g})
        miss = mid.hb.review(
            {"return": (vertical, 150)}, floor="pass", other_gates=True
        )
        r = dict(
            town=name,
            id=site["id"],
            audit=audit,
            lots=keys,
            gate=miss["tier"] if miss else "eligible",
            floor="pass",
            cat=True,
            cat_grade=0,
            road_m=0,
            steep=0,
            needs=[],
            mode="natural",
            point=list(g.centroid.coords[0]),
            median=vertical,
            p25=vertical,
            relief_1a=vertical,
            tbar=True,
        )
        t.update(
            rows=[r],
            records={
                k: dict(ref=refs[k], blocks=[], review=[], overlaps={}) for k in keys
            },
            adjacent={k: {} for k in keys},
        )
        d["shapes"].update({k: sh.geometry.mapping(lots[k]) for k in keys})

    def travel(d):
        for row in d["cards"].values():
            row["travel"] = fixture_travel(g)

    with (
        patch.object(base, "CACHE", FIXTURE.parent),
        patch.object(base, "TMP", tmp),
        patch.object(base, "space", lambda: space(tmp)),
        patch.dict(os.environ, SNOWRECON_MOJ_CACHE=str(FIXTURE.parent)),
        patch.dict(base.audit.MANIFEST, {sha: str(FIXTURE)}),
    ):
        base.stage(pin)
        require(coast.upgrades([site], pin)[0]["audit"], "coast fixture")
    with (
        patch.dict(globals(), CACHE=FIXTURE.parent),
        patch.object(fringe, "cells", lambda name: {mesh: 0}),
        patch.object(fringe, "process", simulate),
        patch.object(fringe, "access_cards", travel),
    ):
        result = dispatch(n, q, pin, tmp, None, None, set())
    require(result["upgrades"][0]["audit"] and not result["moj_gaps"], "fringe fixture")
    return result


def cards(results):
    return [
        r
        for t in results.values()
        if t.get("lookups")
        for r in t["ledger"]["rows"]
        if r.get("id") in t["lookups"]
    ]


def packet(rows):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        [
            "lots",
            "town",
            "site",
            "所在",
            "地番",
            "lat",
            "lon",
            "relief_m",
            "median_m",
            "p25_m",
            "graded_3m",
            "graded_5m",
            "road_m",
            "steep_m",
            "needs",
            *[x for k in ACCESS for x in (k, k + "_km")],
        ]
    )
    for r in sorted(rows, key=lambda r: (len(r["lots"]), r["id"])):
        require(
            len(r["refs"]) == len(r["lots"]) and set(r["travel"]) == set(ACCESS),
            "lookup fields",
        )
        for ref in r["refs"]:
            require(set(ref) == {"所在", "地番"}, "parcel fields")
            writer.writerow(
                [
                    len(r["lots"]),
                    r["town"],
                    r["id"],
                    ref["所在"],
                    ref["地番"],
                    *r["point"][::-1],
                    *[
                        r.get(k)
                        for k in (
                            "relief_1a",
                            "median",
                            "p25",
                            "graded_3m",
                            "graded_5m",
                            "road_m",
                            "steep",
                        )
                    ],
                    "|".join(r["needs"]),
                    *[v for k in ACCESS for v in r["travel"][k]],
                ]
            )
    return out.getvalue()


def regional_targets(town_regions, rows):
    groups = defaultdict(dict)
    for k, v in footprints().items():
        groups[town_regions[v["town"]]][k] = sh.geometry.shape(v["geometry"])
    for row in rows:
        g = sh.geometry.shape(row["geometry"])
        groups[town_regions[row["town"]]][c.digest(g)] = g
    return groups


def historical(plan, matches, read_overlay):
    mapping = regions()
    names = (
        set(plan["towns"])
        | {v["town"] for v in footprints().values()}
        | {r["town"] for r in matches.values() if r["audit"]}
    )
    result = dict(
        regions={n: mapping[n] for n in sorted(names)},
        n03=view.digest(b.japan.N03),
        a13=A13_SHA,
        local=matches,
        forest={},
        sources={},
    )
    groups = regional_targets(mapping, [])
    for code, (region, _) in forest.ZONES.items():
        path = forest.WORK / (code + ".zip")
        sha = view.digest(path)
        require(sha == inputs.MINYURIN_SOURCES[code][1], "2014 archive")
        result["sources"][region] = dict(sha256=sha, bytes=path.stat().st_size)
        result["forest"].update(read_overlay(code, path, groups[region]))
    return result


def replay(plan, tmp):
    matches = local_match(plan)
    bounds = sh.union_all(
        [sh.geometry.shape(v["geometry"]) for v in matches.values() if v["audit"]]
    ).buffer(0.001)
    parts = {
        c.digest(g): g
        for p in plan["local"].values()
        for g, _ in b.whole_lots(whole.fringe.stream(CACHE / Path(p["url"]).name))
        if g.intersects(bounds)
    }
    with (
        patch.object(base, "TOWNS", {}),
        patch.object(core, "transformer", lru_cache(64)(core.transformer)),
    ):
        local_gates(matches, parts, base.layers(), tmp)
    return historical(
        plan, matches, lambda code, path, targets: forest_overlay(path, targets)
    )


def request_list(plan, pre):
    regions_needed = set(pre["sources"])
    regions_needed.update(
        pre["regions"][r["town"]] for r in pre["local"].values() if r.get("audit")
    )
    requests = list(tasks(plan, regions_needed))
    for task in requests:
        if task["kind"] == "forest":
            task["bytes"] = pre["sources"].get(task["region"], {}).get("bytes")
        task["copies"] = 1 if task.get("sha256") else 2
    return requests


def compare_live(groups, archives):
    result = {}
    for region, targets in groups.items():
        record = archives["forest/" + region]
        if record["status"] == "ready":
            data = attempt(lambda: forest_overlay(CACHE / record["filename"], targets))
            if "status" not in data:
                result.update(data)
                continue
            record.update(status="forest_source_unusable", error=data.get("error"))
        for k in targets:
            result[k] = dict(status=record["status"])
    return result


def run_live(d, old, tmp):
    plan = d["work"]
    pins = json.loads(PINS.read_text()) if PINS.exists() else {}
    for k, p in pins.items():
        require(
            p["sha256"] == p["repeat"] and Path(p["filename"]).name == p["filename"],
            "unverified local pin",
        )
    CACHE.mkdir(parents=True, exist_ok=True)

    def get(todo):
        with patch.object(view, "allowed", allowed), view.guard():
            d["archives"].update(
                acquire_all(
                    todo,
                    d["probe"]["status"],
                    tmp,
                    CACHE,
                    pins,
                    checkpoint=lambda p: save(PINS, p) if p else None,
                )
            )

    with patch.object(view, "allowed", allowed), view.guard():
        d["probe"] = coast.probe()
    if d["probe"]["status"] != 200 and old.get("mode") != "live":
        d["mode"] = "dry-run"
        d["results"] = {n: dict(status="ckan_down") for n in plan["towns"]}
        get(d["requests"])
        return
    if old.get("mode") == "live" and old["work"] == json.loads(json.dumps(plan)):
        d["tiles"] = old.get("tiles", {}).copy()
        for n, r in old["results"].items():
            if r["status"] in ("done", "no_lots"):
                d["results"][n] = r
                d["archives"][n] = old["archives"][n]
    get([t for t in d["requests"] if t["key"] not in d["results"]])
    cap = mid.Budget(tmp, 5000)
    seen = route_inputs()
    env = None
    with (
        native.guarded(),
        patch.object(base, "TOWNS", plan["towns"]),
        patch.object(core, "transformer", lru_cache(64)(core.transformer)),
        patch.object(mid, "space", lambda: space(SCRATCH)),
        patch.object(coast, "space", lambda: space(SCRATCH)),
    ):
        for n, q in plan["towns"].items():
            if n in d["results"]:
                continue
            archive = d["archives"][n]
            if archive["status"] != "ready":
                d["results"][n] = dict(status=archive["status"])
            else:
                if env is None:
                    env = base.layers()
                with tempfile.TemporaryDirectory(dir=tmp) as folder:
                    d["results"][n] = attempt(
                        lambda: dispatch(n, q, archive, Path(folder), env, cap, seen)
                    )
            space(SCRATCH)
            d.setdefault("tiles", {}).update(cap.manifest)
            publish(d)
    groups = regional_targets(d["precheck"]["regions"], all_rows(d))
    extra = [
        t
        for t in tasks(plan, groups)
        if t["kind"] == "forest" and t["key"] not in d["archives"]
    ]
    if extra:
        d["requests"].extend(dict(t, copies=2) for t in extra)
        get(extra)
    d["forest"] = compare_live(groups, d["archives"])
    # A second outage must not discard earlier verified forest comparisons.
    if old.get("mode") == "live" and old["work"] == json.loads(json.dumps(plan)):
        for region, targets in groups.items():
            key = "forest/" + region
            if d["archives"][key]["status"] == "ready":
                continue
            last = old["archives"].get(key, {})
            if last.get("status") == "ready" and all(
                k in old["forest"] for k in targets
            ):
                d["archives"][key] = last
                for k in targets:
                    d["forest"][k] = old["forest"][k]
    d["cache_bytes"] = sum(
        v.get("bytes", 0) for v in d["archives"].values() if v["status"] == "ready"
    )


def all_rows(d):
    rows = cards(d["results"])
    if d["mode"] == "live":
        rows.extend(
            r
            for r in d["precheck"]["local"].values()
            if r["audit"] and qualifies(r, r["records"])
        )
    return rows


def publish(d):
    out = packet(all_rows(d))
    part = LOOKUP.with_suffix(".part")
    part.write_text(out)
    part.replace(LOOKUP)
    save(REPORT, inputs.stamped(inputs.DAY1, d))


def verify_precheck(pre):
    # The offline snapshot is evidence, never a mutable source of new positives.
    digest = hashlib.sha256(json.dumps(pre, sort_keys=True).encode()).hexdigest()
    require(
        digest == "ddf67769b97fee4e2050006d596114c7ebd2fd5563a0e8a5b416f71c645e189f",
        "local evidence changed",
    )
    require(set(pre["forest"]) == set(footprints()), "book coverage")


def build(live, tmp, old, recheck=False):
    plan = work()
    with patch.object(view, "allowed", side_effect=ValueError("offline")), view.guard():
        fixture = fixture_dispatch(tmp)
        require(
            len(packet(cards({"test": fixture})).splitlines()) == 2, "fixture lookup"
        )
        pre = replay(plan, tmp) if recheck else old["precheck"]
    verify_precheck(pre)
    d = dict(
        mode="live" if live else "dry-run",
        work=plan,
        requests=request_list(plan, pre),
        precheck=pre,
        probe=old["probe"],
        archives={},
        results={},
        forest={},
        candidates={k: v["ids"] for k, v in footprints().items()},
    )
    if live:
        run_live(d, old, tmp)
    else:
        status = "ckan_down" if d["probe"]["status"] != 200 else "queued"
        d["results"] = {n: dict(status=status) for n in plan["towns"]}
        d["archives"] = {t["key"]: dict(status=status) for t in d["requests"]}
    return d


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument(
        "--replay-local",
        action="store_true",
        help="Recompute the cached precheck from source archives, terrain and travel catalogues",
    )
    args = parser.parse_args()
    old = (
        json.loads(REPORT.read_text())
        if REPORT.exists()
        else dict(probe=dict(status=None, utc="unknown"))
    )
    SCRATCH.mkdir(exist_ok=True)
    space(SCRATCH)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as folder:
        d = build(
            args.live, Path(folder), old, args.replay_local or "precheck" not in old
        )
        if args.live or old.get("mode") != "live":
            publish(d)
        space(SCRATCH)
    try:
        SCRATCH.rmdir()
    except OSError:
        pass
    sizes = [r.get("bytes") for r in d["requests"] for _ in range(r["copies"])]
    print(
        d["mode"],
        len(d["results"]),
        "towns",
        len(d["requests"]),
        "archives",
        len(sizes),
        "cold transfers",
        sum(x or 0 for x in sizes),
        "known bytes +",
        sizes.count(None),
        "unknown sizes",
    )
    print(
        "Last CKAN observation",
        d["probe"],
        "fixture OK",
        len(all_rows(d)),
        "lookup sites",
        Counter(v["status"] for v in d["results"].values()),
    )


if __name__ == "__main__":
    main()
