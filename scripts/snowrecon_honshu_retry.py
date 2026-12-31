"""Revisit unresolved Honshu coverage. Only --scan can fetch tiles or ski geometry."""

from collections import Counter, defaultdict
import json
import sys
import hashlib
import numpy as np
import shapely as sh
import requests

import snowrecon_honshu_rules as rules
from snowrecon_honshu_rules import c, inputs, ledger, read
from snowrecon_honshu_retry_archives import ROOT, guard, get

corridor = c.corridor
OUT = "docs/snowrecon_honshu_retry.json"
PINS = "scripts/snowrecon_honshu_retry_sources.json"


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024**2), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(name, url, sources):
    path = ROOT / name
    if name in sources:
        v = sources[name]
        if "sha256" not in v:
            return None
        if digest(path) != v["sha256"]:
            raise ValueError(name)
        return path
    guard()
    if not path.exists():
        with requests.get(url, timeout=120, stream=True) as r:
            if r.status_code == 404:
                sources[name] = dict(url=url, status=404)
                return None
            r.raise_for_status()
            tmp = path.with_suffix(".part")
            with tmp.open("wb") as f:
                for chunk in r.iter_content(1024**2):
                    guard()
                    f.write(chunk)
            tmp.replace(path)
    sources[name] = dict(url=url, status=200, sha256=digest(path))
    return path


def ground(g, z, sources):
    corridor.DIR = ROOT
    samples = []
    tiles = []
    missing = 0
    for x, y in c.belt.tiles(g, z):
        xx, yy = corridor.xy(x + (np.arange(256) + 0.5) / 256, y + (np.arange(256) + 0.5) / 256, z)
        mask = sh.contains_xy(g, xx[None, :], yy[:, None])
        if not mask.any():
            continue
        key = z, x, y
        name = corridor.tile_name(key)
        url = corridor.lidar.dem.GSI.format(layer=corridor.LAYERS[z], z=z, x=x, y=y)
        p = fetch(name, url, sources)
        values = corridor.load_tile(key)[mask] if p else np.full(mask.sum(), np.nan)
        count = int(np.count_nonzero(~np.isfinite(values)))
        missing += count
        tiles.append(dict(id=name, pixels=int(mask.sum()), missing=count))
        samples.extend(values[np.isfinite(values)])
    result = dict(layer=corridor.LAYERS[z], tiles=tiles, missing=missing)
    if samples and not missing:
        result.update(
            min_m=float(min(samples)),
            max_m=float(max(samples)),
            span_m=float(max(samples) - min(samples)),
        )
    return result


def groups(g, closed):
    seed = next(s for s in closed["seeds"] if s["id"] == g["site"])
    ids = {i for a in g["attempts"] for i in a["lots"]}
    found = {}
    offset = 0
    for code in sorted(set(seed["towns"]) - set(g["missing_municipalities"])):
        for labels, gs in c.lot_stream(code):
            for i in ids:
                if offset <= i < offset + len(gs):
                    lot = g["lots"][str(i)]
                    assert ledger.identity(code, labels[i - offset]) == ledger.identity(lot["code"], lot)
                    found[i] = gs[i - offset]
            offset += len(gs)
    assert found.keys() == ids
    return found


def measure(sources):
    closed = read(c.OUT)
    out = []
    for g in read(rules.OUT)["growth"]:
        if not any(a["first_stop"] == "dem5a_gap" for a in g["attempts"]):
            continue
        shapes = groups(g, closed)
        for a in g["attempts"]:
            if a["first_stop"] != "dem5a_gap":
                continue
            poly = sh.union_all([shapes[i] for i in a["lots"]])
            checks = []
            for z in (15, 17, 14):
                m = ground(poly, z, sources)
                checks.append(m)
                if "span_m" in m:
                    break
            span = m.get("span_m")
            stop = (
                "no_dem"
                if span is None
                else (
                    "relief"
                    if span < ledger.RETURN_MIN - ledger.DISCRETION_MARGIN_M
                    else "full_dem1a_required"
                )
            )
            out.append(
                dict(
                    site=g["site"],
                    lots=a["lots"],
                    surfaces=checks,
                    relief_m=span,
                    provisional=z == 14,
                    first_stop=stop,
                    shortfall_m=None if span is None else max(0, ledger.RETURN_MIN - span),
                )
            )
            print(g["site"], z, span, flush=True)
    return out


def ski_index(sources, lots):
    # Keep #407's operating/closed areas, mapped clubs and OSM ways, then add
    # OpenSkiMap runs and lifts with the same 30 m corridor for linework.
    rules.WORK.mkdir(exist_ok=True, parents=True)
    old = rules.ski_index()
    parts = list(old.geometries)
    # Bound the extract by the actual footprints plus the line corridor.
    inverse = rules.Transformer.from_crs(32654, 4326, always_xy=True).transform
    regions = [rules.transform(inverse, rules.metres(lot).buffer(30).envelope) for lot in lots.values()]
    japan = sh.box(*sh.total_bounds(regions))
    for kind in ("runs", "lifts"):
        name = kind + ".geojson"
        path = fetch(name, "https://tiles.openskimap.org/geojson/" + name, sources)
        with path.open("rb") as stream:
            assert b"FeatureCollection" in next(stream)
            for line in stream:
                if line.strip() == b",":
                    continue
                if line.strip() == b"]}":
                    break
                item = json.loads(line.rstrip(b",\r\n"))
                if not item["geometry"]:
                    continue
                g = sh.force_2d(sh.geometry.shape(item["geometry"]))
                if not g.intersects(japan):
                    continue
                g = rules.metres(sh.make_valid(g))
                parts.append(g.buffer(30) if sh.get_dimensions(g) < 2 else g)
            else:
                raise ValueError("truncated extract")
        print(name, len(parts), flush=True)
    return sh.STRtree(parts)


def lots_file(code):
    for d in [c.CACHE, rules.P1, c.OLD / "gassan" / "inputs"]:
        p = d / (code + ".lots")
        if p.exists():
            return p


def wanted():
    targets = {a["key"] for a in read(rules.OUT)["groups"]["alternatives"] if a["missing_footprints"]}
    keys = read(inputs.KOKUYU_2025)["ledger"]
    return {
        a["key"]: (a["code"], keys[a["key"]])
        for a in read(inputs.HONSHU_LEDGER)["alternatives"]
        if a["key"] in targets
    }


def recover(sources):
    required = defaultdict(set)
    for code, keys in wanted().values():
        required[code].update(keys)
    found = {}
    for row in read(inputs.HONSHU_LEDGER)["rows"] + read("docs/snowrecon_honshu_mojgaps.json")["rows"]:
        for lot in row["parcels"]:
            key = ledger.fingerprint(row["code"], [lot])
            if key in required.get(row["code"], ()):
                found[key] = ledger.geometry(lot)
    for code, keys in sorted(required.items()):
        path = lots_file(code)
        if path:
            pin = digest(path)
            if pin not in (
                read(c.PINS)["moj"].get(code, {}).get("lots_sha256"),
                *read("scripts/snowrecon_kokuyu2025_sources.json")["prior"].values(),
            ):
                raise ValueError(path)
            sources[path.name] = dict(sha256=pin)
            matches = defaultdict(list)
            with path.open() as f:
                for line in f:
                    p, wkb = json.loads(line)
                    key = ledger.fingerprint(code, [p])
                    if key in keys:
                        matches[key].append(wkb)
            for key, parts in matches.items():
                if key not in found and len(set(parts)) == 1:
                    found[key] = sh.from_wkb(parts[0])
        print(code, len(keys - found.keys()), "of", len(keys), flush=True)
    return found


def mapped(sources):
    lots = recover(sources)
    index = ski_index(sources, lots)
    return {k: rules.share(rules.metres(g), index) for k, g in lots.items()}


def status(fractions):
    if any(rules.resort_land(v) for v in fractions if v is not None):
        return "resort_land"
    if not fractions or None in fractions:
        return "footprint_unmapped"
    return "clear_of_mapped_resort"


def archives(history):
    from datetime import datetime

    previous = read(c.PINS)["moj"]
    expected = {code for code, meta in previous.items() if "error" in meta}
    if set(history) != expected:
        raise ValueError("incomplete archive census")
    out = {}
    for code, h in history.items():
        attempts = [v for v in h if v["kind"] == "catalogue"]
        times = [datetime.fromisoformat(v["utc"]) for v in attempts]
        if any((b - a).total_seconds() < 600 for a, b in zip(times, times[1:])):
            raise ValueError("spacing")
        if any("sha256" in v for v in h):
            raise ValueError("new ZIP requires coverage and growth before publishing outage report")
        if [a["attempt"] for a in attempts] != [1, 2, 3]:
            raise ValueError("retry pending")
        if previous[code]["error"] == "not_zip" and not any(
            v["url"] == previous[code]["url"] for v in h
        ):
            raise ValueError("direct URL missing")
        out[code] = dict(status="archive_unavailable", original=previous[code]["error"], history=h)
    return out


def missing_lot_search():
    path = ROOT / "extras.json"
    if not path.exists():
        history = {}
        pins = c.archives()
        for code in sorted({code for code, _ in wanted().values() if not lots_file(code)}):
            history[code] = []
            get(pins[code]["url"], code, "resource", history[code], 1)
        c.write(path, history)
    history = read(path)
    if any("sha256" in a for attempts in history.values() for a in attempts):
        raise ValueError("process newly recovered lot shapes before reporting")
    return history


def scan():
    ROOT.mkdir(parents=True, exist_ok=True)
    c.guard_cache(read(c.PINS))
    src = {}
    dem = measure(src)
    shares = mapped(src)
    return dict(
        sources=src,
        dem=dem,
        shares=shares,
        archive_history=read(ROOT / "history.json"),
        missing_lot_search=missing_lot_search(),
    )


def coverage(closed):
    f = closed["funnel"]
    covered = f["numbered_low"]
    checked = f["low_archive"]
    missing = checked - covered
    total = len(closed["rows"])
    return dict(
        checked=checked,
        no_numbered_low=missing,
        unavailable=total - checked,
        windows=total,
        checked_gap=missing / checked,
        optimistic_gap=missing / total,
        checked_exceeds_70=c.gap_stop(covered, checked),
        optimistic_exceeds_70=c.gap_stop(covered + total - checked, total),
    )


def build():
    evidence = read(PINS)
    closed = read(c.OUT)
    replay = read(rules.OUT)
    history = archives(evidence["archive_history"])
    unresolved = [
        dict(
            site=row["site"],
            code=row["diagnosis"]["code"],
            missing=row["coverage"]["missing"],
            status="archive_unavailable",
        )
        for row in closed["rows"]
        if row["diagnosis"]["reason"] == "archive_unavailable"
    ]
    assert len(unresolved) == 19 and all(
        r["code"] in history and set(r["missing"]) <= history.keys() for r in unresolved
    )
    fill = {(a["site"], tuple(a["lots"])): a for a in evidence["dem"]}
    growth = []
    for w in replay["growth"]:
        rows = []
        for a in w["attempts"]:
            if a["first_stop"] == "dem5a_gap":
                update = fill.pop((w["site"], tuple(a["lots"])))
                if update["first_stop"] not in ("relief", "no_dem"):
                    raise ValueError("complete the downstream gates")
                rows.append(
                    dict(
                        a,
                        original_stop=a["first_stop"],
                        **{k: v for k, v in update.items() if k != "site"}
                    )
                )
            else:
                rows.append(
                    dict(a, relief_m=a["dem5a_relief_m"] if a["first_stop"] == "relief" else None)
                )
        growth.append(dict(w, attempts=rows))
    assert not fill and len(evidence["dem"]) == 28
    fractions = evidence["shares"]
    missing_codes = set()
    alternatives = []
    for key, (code, keys) in wanted().items():
        lots = {k: fractions.get(k) for k in keys}
        if None in lots.values():
            missing_codes.add(code)
        alternatives.append(
            dict(
                key=key,
                code=code,
                lot_fractions=lots,
                verdict=status(list(lots.values())),
                missing=sum(v is None for v in lots.values()),
            )
        )
    assert len(alternatives) == 764
    if not missing_codes <= evidence["missing_lot_search"].keys():
        raise ValueError("unexplained missing lots")
    attempts = [a for g in growth for a in g["attempts"]]
    spans = [a["relief_m"] for a in attempts if a["relief_m"] is not None]
    return dict(
        coverage=coverage(closed),
        archives=history,
        missing_lot_search=evidence["missing_lot_search"],
        unavailable_windows=unresolved,
        growth=growth,
        alternatives=alternatives,
        registry="hold",
        pref_forest="verify via registry",
        counts=dict(
            attempts=len(attempts),
            stops=dict(Counter(a["first_stop"] for a in attempts)),
            best_span_m=max(spans),
            best_filled_m=max(a["relief_m"] for a in evidence["dem"] if a["relief_m"] is not None),
            resort=dict(Counter(a["verdict"] for a in alternatives)),
            passes=0,
            discretion=0,
        ),
    )


def check(d):
    if digest(inputs.ROOT / PINS) != REVIEWED or d != build():
        raise ValueError("Unreviewed Honshu retry")


REVIEWED = "a34422e18ef1a15ff8b174602e749800e33ea6f8a2b168aa66b30b2def256d74"
if __name__ == "__main__":
    if "--scan" in sys.argv:
        data = scan()
        archives(data["archive_history"])
        c.write(inputs.ROOT / PINS, data)
    else:
        report = build()
        print(report["counts"])
        c.write(inputs.ROOT / OUT, inputs.stamped(OUT, report))
