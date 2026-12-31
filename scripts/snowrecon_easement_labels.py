"""Display-only conservation evidence and same-record Montana alternatives."""

import sys
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from unittest.mock import patch

import requests
import shapely as sh
import snowrecon_mt_fs_blocks as mt
import snowrecon_top_leads as top
from pyproj import CRS
from shapely.ops import transform
from snowrecon_mt_fs_blocks import ce, n, read, save

W = mt.W
OUT = mt.DOC.parent / "easement-labels"
ASM = "ASM-MT-BC680900DA48F490"
SWEET = "MT-4794AFC2C63919B1"
PARK = mt.IDS[3]
HEAVY = [mt.IDS[4], PARK, ASM, mt.IDS[2], mt.IDS[6], mt.IDS[5]]
WA = "fe9ed3f080877bd8610a3152826910472e94ac7f"
SOURCES = {
    "NCED": (ce.NCED, "unique_id,eholdtype"),
    "MT": (ce.STATE, "OBJECTID"),
    "UT": (top.UT_CE, "OBJECTID"),
}


def scope():
    return {
        r["id"]: r
        for r in top.pinned(top.RULE, "data/snowrecon_us_rule6.json")["sites"]
    }


def shape(raw):
    return sh.make_valid(sh.geometry.shape(raw))


def neighbours():
    for k, note in read(mt.DOC.parent / "neighbour-evidence.json").items():
        if "Best measured terrain" in note:
            yield (
                k,
                read(top.DD / (k + ".neighbours.json"))["neighbour_evidence"][
                    "best_measured"
                ],
            )


def footprints():
    originals = list(original_footprints())
    yield from originals
    existing = {n.key(lots) for _, _, lots, _ in originals}
    parts = {}
    for r in top.t.inventory():
        for lot, part in zip(r["lots"], r["parts"]):
            if part:
                parts.setdefault(lot, (r["state"], part))
    for key in sorted({x for _, x in neighbours()} - existing):
        lots = key.split("+")
        yield (
            "layout-" + key,
            parts[lots[0]][0],
            lots,
            sh.union_all([shape(parts[i][1]) for i in lots]),
        )


def original_footprints():
    sites = scope()
    for r in top.t.inventory():
        yield r["id"], r["state"], r["lots"], shape(r["geometry"])
    for path in [
        "fs-edge/wa-south",
        "fs-edge/wa-north",
        "owner-blocks/west/wa/layouts",
        "fs-edge/id-counties",
        "fs-edge/mt",
    ]:
        file = mt.DOC.parent / (path + ".json")
        data = (
            read(file)
            if file.exists()
            else top.pinned(WA, str(file.relative_to(n.ROOT)))
        )
        for r in data.get("improvements", []) if path == "fs-edge/mt" else data["rows"]:
            k = r["snowrecon_id"]
            if (
                k in sites
                and sites[k]["state"] == "WA"
                or k.startswith("FSE-291-ID-")
                or path == "fs-edge/mt"
            ):
                yield (
                    k,
                    r["area"][-2:],
                    [x.split(":")[-1] for x in r["lots"]],
                    shape(r["geometry"]),
                )
    for k in mt.IDS:
        d = read(mt.OUT / (k + ".json"))
        key = d["best_high_corner"]
        if not key or key == n.key(d["parent_lots"]):
            continue
        lots = key.split("+")
        file = W / (k + ".footprint")
        if not file.exists():
            with patch.object(requests, "get", mt.metered):
                geom = {
                    a["PARCELID"]: p
                    for a, p in n.w.raw(
                        n.ob.co.DNRC,
                        ["PARCELID"],
                        "PARCELID IN ('" + "','".join(lots) + "')",
                    )
                }
            assert set(geom) == set(lots)
            save(file, sh.geometry.mapping(sh.union_all(list(geom.values()))))
        yield k + "@corner", "MT", lots, shape(read(file))


def query(row):
    k, st, _, poly = row
    if k in top.IDS or k == SWEET:
        return
    for layer in ["NCED"] + ([st] if st in ("MT", "UT") else []):
        url, fields = SOURCES[layer]
        file = W / (k + "." + layer)
        if file.exists():
            continue
        try:
            ce.query(
                file.name,
                url,
                fields,
                geometry=",".join(map(str, poly.bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                where="1=1",
            )
        except (ValueError, requests.RequestException) as exc:
            print(k, layer, type(exc).__name__, flush=True)


def collect():
    ce.W = W
    rows = list(footprints())
    print("footprints", len(rows), set(scope()) - {r[0] for r in rows}, flush=True)
    with patch.object(requests, "get", mt.metered), ThreadPoolExecutor(6) as pool:
        list(pool.map(query, rows))


def block(k):
    return read(W / (k + ".plan")) if k == ASM else read(mt.OUT / (k + ".json"))


def add_nced():
    ce.W = W
    for k in HEAVY:
        lots = block(k)["graph"]
        if not (W / (k + ".gross")).exists():
            with patch.object(requests, "get", mt.metered):
                geom = {
                    a["PARCELID"]: sh.geometry.mapping(p)
                    for a, p in n.w.raw(
                        n.ob.co.DNRC,
                        ["PARCELID"],
                        "PARCELID IN ('" + "','".join(lots) + "')",
                    )
                }
            assert set(geom) == set(lots)
            save(W / (k + ".gross"), geom)
        g = sh.union_all([shape(v) for v in read(W / (k + ".gross")).values()])
        with patch.object(requests, "get", mt.metered):
            ce.query(
                k + ".block",
                ce.NCED,
                "unique_id,eholdtype",
                geometry=",".join(map(str, g.bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                where="1=1",
            )
        print(k, len(lots), flush=True)


def prepare():
    # Use the exact #431 one-ring search and repeat it for the assembly.
    s = scope()[ASM]
    mt.rows[ASM] = {
        "lots": s["lots"],
        "floor_m": next(r["snow"]["floor_m"] for r in comparisons() if r["id"] == ASM),
    }
    with patch.object(mt, "IDS", [PARK, ASM]):
        mt.collect()
        mt.overlay()
        mt.plans()
    add_nced()
    for k in [PARK, ASM]:
        layouts = block(k)["layouts"]
        candidates = [
            key for key, v in layouts.items() if max(v["state_pct"], v["pad_pct"]) < 5
        ]
        if not candidates:
            continue
        if k == PARK:
            save(W / (k + ".json"), block(k)["source"]["products"])
        n.download((k, mt.job_for(k, list(block(k)["graph"]))))
        for key in candidates:
            mt.run((k, key))


def comparisons():
    return top.pinned(top.RULE, "data/snowrecon_us_lead_verdicts.json")["sites"]


def coverage(poly, hits):
    # Same densified EPSG:5070 calculation as the #428 parcel-union reconstruction.
    v = top.ce_check(poly, hits)
    return {"pct": min(100, v["pct"]), "holder_class": v["holder_class"] or ["unknown"]}


def label(layers, verified):
    name = max(layers, key=lambda x: layers[x]["pct"])
    pct = layers[name]["pct"]
    value = (
        "not_verifiable"
        if not verified
        else "near_total"
        if pct >= 95
        else "majority"
        if pct >= 50
        else "partial"
        if pct >= 5
        else "edge"
        if pct > 0
        else "none_mapped"
    )
    return {
        "easement_label": value,
        "percentage": pct,
        "layer": name,
        "holder_class": layers[name]["holder_class"],
        "terms_verified": False,
        "checked_layers": layers,
        "open_items": ["easement_terms"] if pct >= 50 else [],
    }


def evidence(k, st, p):
    if k in top.IDS:
        layers = read(top.OUT / (k + ".json"))["easements"]
        return {
            {"nced": "NCED", "state": st, "pad": "PAD-US"}[name]: {
                "pct": v["pct"],
                "holder_class": v["holder_class"] or ["unknown"],
            }
            for name, v in layers.items()
            if v["status"] == "checked"
        }
    if k == SWEET:
        d = read(mt.DOC.parent / "sweetgrass/close.json")["easements"]
        assert d["state_1km_hits"] == 0
        return {
            "MT": {"pct": 0, "holder_class": ["unknown"]},
            "PAD-US": {"pct": d["easement_pct"], "holder_class": [d["holder_class"]]},
        }
    return {
        name: coverage(p, top.t.features({"features": read(W / (k + "." + name))}))
        for name in SOURCES
        if name == "NCED" or (name == st and (W / (k + "." + name)).exists())
    }


def classify_holder(row):
    k, st, _, p = row
    if st != "MT" or k in top.IDS or k == SWEET:
        return
    file = W / (k + ".class")
    if file.exists():
        return
    layers = evidence(k, st, p)
    if st in layers and layers[st]["pct"] > 0:
        n.guard()
        # #428 caps each in-memory response at 4 MiB. Reserve the full cap.
        n.locked_reserve(4 * 1024**2)
        save(file, top.holder_classes(ce.STATE, p))


def holders():
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(classify_holder, footprints()))


def avoid(k):
    d = block(k)
    lots = {key: shape(v) for key, v in read(W / (k + ".gross")).items()}
    hits = list(top.t.features({"features": read(W / (k + ".block"))}))
    ledger = {}
    for key, v in d["layouts"].items():
        p = sh.union_all([lots[i] for i in key.split("+")])
        pct = coverage(p, hits)["pct"]
        layers = {"NCED": pct, "MT": v["state_pct"], "PAD-US": v["pad_pct"]}
        entry = {
            "layers": layers,
            "pct": max(layers.values()),
            "status": "at least 5% mapped",
        }
        if entry["pct"] < 5:
            result = read(W / (key + ".result")) if k == PARK else v
            assert result["status"] == "measured" and k in result["windows"]
            entry.update(
                {
                    f: result[f]
                    for f in (
                        "assessment",
                        "gates",
                        "vertical_m",
                        "return_m",
                        "days",
                        "road_m",
                        "steep_max_run_m",
                        "pct_35p",
                        "cat_hits",
                        "return_hits",
                        "cat_clear",
                        "return_clear",
                        "shortfall",
                    )
                }
            )
            entry["status"] = "measured"
            if result["assessment"] != "fail":
                raise ValueError(
                    "Qualifying footprint needs separate evidence before publication"
                )
        ledger[key] = entry
    measured = [e for e in ledger.values() if e["status"] == "measured"]
    out = {
        "outcome": "no_easement_free_layout",
        "layouts_tried": len(ledger),
        "min_pct": min(v["pct"] for v in ledger.values()),
        "under_5": len(measured),
        "best_return_m": max((v["return_m"] for v in measured), default=None),
        "layouts": ledger,
    }
    if k == ASM:
        out.update(neighbours=d["neighbours"], graph=d["graph"])
    if measured:
        out.update(
            source=read(W / (k + ".info")) if k == PARK else d["source"],
            floor_m=d["floor_m"],
        )
    return out


def line(r):
    v = r["easement_label"].replace("_", "-")
    layer = {"MT": "Montana layer", "UT": "Utah layer"}.get(r["layer"], r["layer"])
    text = f"Mapped conservation easement · {v} ({r['percentage']}%, {layer}) · holder class {', '.join(r['holder_class'])} · terms unverified"
    if r["open_items"]:
        text += (
            " — may restrict building, subdivision or lifts. Resolve before pursuing."
        )
    if v == "not-verifiable":
        text += " · statewide coverage unverified."
    return text + " Checked " + ", ".join(r["checked_layers"]) + "."


PINS = {
    "WA": "65f7ca923fa51697e4fa748c4c6738206214b673a0d2595b98c9427716732381",
    "OR": "af38fc4d1878a56695508d0da620202a86071ee31b4dd735165ce59fb21a3e72",
    "MT": "6c7040d89474d609dd3368e83347c870529b24db29d329516d9410776b98ecf0",
    "ID": "955f4e2d388a6869223eddfb9a0dea8a5207a6dc4139be494bd6adaf2495a2ad",
    "NV": "4b3d3c3226cf4a895011ff4f8a08efba60f0c105bf699940a7d56015d7ea177a",
    "UT": "e07fffe91c6033a41d13ef6648276b6d5563c76896e17d9064180ee6c26fa9d0",
}


@lru_cache(None)
def archive(st):
    n.guard()
    if st == "UT":
        if not (W / "UT.zip").exists():
            n.locked_reserve(181 * 2**20)
            top.archive(W)
        path = W / "UT.zip"
    else:
        path = top.dw.CACHE / (top.PADS.get(st) or "wa-west/" + st + ".zip")
    if mt.edge.us.file_digest(path) != PINS[st]:
        raise ValueError(f"PAD-US 4.0 checksum {st}")
    return "/vsizip/" + str(path.resolve()) + "/PADUS4_0_State" + st + ".gdb"


def pinned_pad(st, p):
    poly = transform(top.sub.PROJECT, p)
    parts = []
    classes = set()
    with top.fiona.open(
        archive(st), layer="PADUS4_0Easement_State_" + st, include_fields=["EHoldTyp"]
    ) as ds:
        assert CRS(ds.crs).equals(CRS(5070))
        for feat in ds.filter(bbox=poly.bounds):
            clip = shape(feat.geometry).intersection(poly)
            if not clip.area:
                continue
            parts.append(clip)
            code = feat.properties.get("EHoldTyp")
            classes.add(
                code
                if code in ("NGO", "FED", "STAT", "LOC", "TRIB", "PVT", "JNT")
                else "unknown"
            )
    area = sh.union_all(parts).area
    return {
        "pct": min(100, 100 * area / poly.area),
        "overlap_m2": area,
        "area_m2": poly.area,
        "holder_class": sorted(classes) or ["unknown"],
    }


def publish(refresh=False):
    previous = read(OUT / "labels.json") if refresh else {}

    n.guard()
    rows = {}
    for k, st, lots, p in footprints():
        layers = previous[k]["checked_layers"].copy() if refresh else evidence(k, st, p)
        layers.pop("PAD-US 4", None)
        layers["PAD-US"] = pinned_pad(st, p)
        if st in layers and (W / (k + ".class")).exists():
            layers[st]["holder_class"] = read(W / (k + ".class"))
        if k.endswith("@corner"):
            b = block(k.split("@")[0])["layouts"][n.key(lots)]
            layers["MT cadastral union"] = {
                "pct": b["state_pct"],
                "holder_class": layers.get("MT", {}).get("holder_class", ["unknown"]),
            }
        rows[k] = dict(lots=sorted(lots), state=st, **label(layers, st in layers))
    base = {x["id"]: x for x in comparisons()}
    assert set(base) <= set(rows)
    inputs = {}
    cards = {}
    for k, r in rows.items():
        prior = base.get(k, {}).get("open_items", [])
        inputs[k] = {
            "lots": r["lots"],
            "easement_pct": r["percentage"],
            "easement_label": r["easement_label"],
            "open_items": list(dict.fromkeys(prior + r["open_items"])),
        }
        if k.startswith("layout-"):
            continue
        parent = k.split("@")[0]
        if parent != k:
            inputs[parent].setdefault("alternatives", []).append(k)
        cards.setdefault(parent, []).append(
            (
                "Forest-edge alternative · " + " + ".join(r["lots"]) + " · "
                if "@" in k
                else ""
            )
            + line(r)
        )
    index = {n.key(r["lots"]): k for k, r in rows.items()}
    for k, lots in neighbours():
        target = index[lots]
        inputs[k].setdefault("alternatives", []).append(target)
        cards[k].append("Neighbour alternative · " + lots + " · " + line(rows[target]))
    for k, item in base.items():
        for alt in item["alternatives"]:
            lots = sorted(i.split(":")[-1] for i in alt["lots"])
            matches = [
                a
                for a, r in rows.items()
                if a.startswith(("FSE-34-MT-", "FSE-41-MT-")) and r["lots"] == lots
            ]
            assert len(matches) == 1
            alt_id = matches[0]
            inputs[k].setdefault("alternatives", []).append(alt_id)
            cards[k].append(
                "Alternative · " + " + ".join(lots) + " · " + line(rows[alt_id])
            )
    for k in HEAVY:
        result = read(OUT / (k + ".json")) if refresh else avoid(k)
        for target in [k] + ([k + "@corner"] if k in [PARK, mt.IDS[4]] else []):
            rows[target]["avoid_search"] = k
        print(
            k,
            result["layouts_tried"],
            result["min_pct"],
            result["under_5"],
            result["best_return_m"],
        )
        msg = f"No qualifying layout below 5% mapped · {result['layouts_tried']} connected sets · minimum {result['min_pct']}% · {result['under_5']} below 5%."
        if result["under_5"]:
            msg += f" Best lidar return {result['best_return_m']} m."
            if k == PARK:
                best = max(
                    (
                        v
                        for v in result["layouts"].values()
                        if v["status"] == "measured"
                    ),
                    key=lambda v: v["return_m"],
                )
                msg += f" Road gap {best['road_m']} m and capacity {best['days']} days miss their gates."
        cards[k].append(msg)
        OUT.mkdir(exist_ok=True)
        save(OUT / (k + ".json"), result)
    save(OUT / "labels.json", rows)
    save(OUT / "cards.json", cards)
    save(OUT / "inputs.json", inputs)
    save(
        OUT / "audit.json",
        {
            "comparison": top.RULE,
            "wa": WA,
            "checked_on": "2026-12-30",
            "sources": {k: v[0] for k, v in SOURCES.items()},
            "meter_bytes": int((W / "bytes").read_text()),
            "limit": n.LIMIT,
            "pad_sha256": PINS,
            "start_free": int((W / "disk").read_text().splitlines()[-1].split()[3])
            * 1024,
            "end_free": n.guard(),
        },
    )


if __name__ == "__main__":
    n.WORK = W
    W.mkdir(exist_ok=True)
    if not (W / "bytes").exists():
        (W / "bytes").write_text("0")
    if not (W / "disk").exists():
        (W / "disk").write_text(f"start disk available {n.guard() // 1024}")
    {
        "refresh-pad": lambda: publish(True),
        "holders": holders,
        "collect": collect,
        "prepare": prepare,
        "publish": publish,
    }[sys.argv[1]]()
