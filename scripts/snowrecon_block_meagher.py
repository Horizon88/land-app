"""Recheck the pinned #406 layouts. Use the merged neighbour engine."""

import sys, threading
from pathlib import Path
from unittest.mock import patch
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / ".west/mp"
REV = "fb1337373f17740ec722faefedbc48e44254630b"


import snowrecon_neighbour_evidence as n
from snowrecon_neighbour_evidence import audit as a, read, save, sh

W = n.WORK = a.WORK = STAGE / "work"
W.mkdir(parents=True, exist_ok=True)
OUT = ROOT / "data/snowrecon_us_block_meagher"
a.guard = n.guard
a.reserve = n.locked_reserve
meter = W / "bytes"
if not meter.exists():
    meter.write_text("0")
    save(W / "start", n.guard())
MT = "MT-4F0A2806DDCABB41"
ID = "OBW-ID-D3FC52A63B4DA93F"
extra = {
    "MT-" + k
    for k in ("1390A200499FB8C7", "24AF4791F228FF97", "5DEFCBD7E0C6194D", "924D30CBB728E855")
}
plans = n.plans()
ledger = read(n.OUT / "layouts.json")


def previous(r):
    return read(n.OUT.parent / "snowrecon_us_due_diligence" / (r["id"] + ".neighbours.json"))[
        "neighbour_evidence"
    ]


def fit(k, r):
    return ledger[k]["fits"][str(r["snow"]["floor_m"])]


selected = [
    r for r in plans if previous(r)["outcome"].startswith("pending") or r["id"] in extra | {MT}
]
priority = [r for r in plans if r["id"] in (MT, ID)]


def cases():
    for r in priority:
        for k in r["plans"]:
            if (r["id"] == ID and k == n.key(r["lots"])) or (
                r["id"] == MT
                and fit(k, r)["return_m"] >= fit(previous(r)["best_measured"], r)["return_m"] - 5
            ):
                yield k, r


def targets():
    claims = read(n.CLAIMS)
    keys = {k for k, r in cases()}
    pending = {}
    for r in plans:
        for k in r["plans"]:
            if fit(k, r)["status"] == "pending_retry":
                pending.setdefault((k, r["snow"]["floor_m"]), []).append(r["id"])
                if r in selected:
                    keys.add(k)
    save(
        OUT / "claims.json",
        {k: dict(prior=claims.get(k, {}).get("id"), source=REV) for k in sorted(keys)},
    )
    save(
        OUT / "plan.json",
        [
            dict(lots=k, floor_m=f, sites=ids, retry=any(r["id"] in ids for r in selected))
            for (k, f), ids in sorted(pending.items())
        ],
    )
    with patch.object(n, "scope", lambda: priority + selected):
        n.footprints()


def replay(k, phase=False):
    """Translate source windows along (column,row). Optionally move the analysis grid too."""
    info = read(n.OUT / "windows.json")["windows"][k]
    x, y, X, Y = info["bounds"]
    grid = a.Affine(3, 0, x, 0, -3, Y)
    shifts = [0] if k.startswith("471") else [-1, 0, 1]
    layers = {i: np.full(((Y - y) // 3, (X - x) // 3), np.nan, np.float32) for i in shifts}
    with a.ThreadingHTTPServer(("127.0.0.1", 0), a.Meter) as s, a.rio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MULTIRANGE="YES", GDAL_CACHEMAX=64000000
    ):
        s.urls, s.sizes, s.failure = {}, {}, None
        threading.Thread(target=s.serve_forever, daemon=True).start()
        for rec in info["windows"]:
            url = rec["url"]
            assert url.startswith("https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/")
            path = "/" + url.split("amazonaws.com/")[1]
            s.urls[path] = url
            with a.rio.open(f"/vsicurl/http://127.0.0.1:{s.server_port}" + path) as src:
                assert src.tags(ns="IMAGE_STRUCTURE")["LAYOUT"] == "COG" and src.res == (1, 1)
                left, top, w, h = rec["window"]
                outer = a.rio.windows.Window(left - 1, top - 1, w + 2, h + 2).crop(
                    src.height, src.width
                )
                block = src.read(1, window=outer, masked=True).filled(np.nan)
                for i, z in layers.items():
                    win = a.rio.windows.Window(left + i, top + i, w, h).crop(src.height, src.width)
                    r, c = int(win.row_off - outer.row_off), int(win.col_off - outer.col_off)
                    raw = block[r : r + int(win.height), c : c + int(win.width)]
                    layer = np.full_like(z, np.nan)
                    a.reproject(
                        raw,
                        layer,
                        src_transform=src.window_transform(win),
                        src_crs=src.crs,
                        src_nodata=np.nan,
                        dst_transform=a.Affine.translation(i, -i) * grid if phase else grid,
                        dst_crs=info["epsg"],
                        dst_nodata=np.nan,
                        resampling=a.Resampling.bilinear,
                    )
                    np.copyto(z, layer, where=np.isnan(z))
                print(path.split("/")[-1], meter.read_text(), flush=True)
    for i, z in layers.items():
        n.guard()
        d = W / (("grid" if phase else "") + str(i))
        save(d / (k + ".info"), info)
        np.save(d / (k + ".npy"), z)
    save(OUT / (k + ".json"), info)


def fetch():
    targets()
    for k in ("47169617101010000", "43N07E010200", "44N07E250200"):
        if not (W / "0" / (k + ".npy")).exists():
            replay(k)


def measure(phase=False):
    geo = n.geometries()
    analyse = a.analyse
    link = n.road_link
    for k, r in cases():
        if phase and r["id"] != ID:
            continue
        for shift in [-1, 0, 1] if r["id"] == ID else [0]:
            file = OUT / (k + ("_grid" if phase else "_") + str(shift) + ".json")
            record = {}

            def record_analysis(*args):
                result = analyse(*args)
                record.update(
                    {
                        x: result[x]
                        for x in (
                            "cat",
                            "tracked",
                            "return_line",
                            "pct_35p",
                            "reachable_ac",
                            "reachable_vertical_m",
                        )
                    }
                )
                return result

            def record_path(*args):
                follow = a.route.follow

                def capture(parent, end):
                    path = follow(parent, end)
                    _, _, p, t, z, *rest = args
                    record["private_road"] = a.route.describe(path[::-1], z, t, p, rest[-1])
                    return path

                with patch.object(a.route, "follow", capture):
                    return link(*args)

            p = sh.union_all([geo[x] for x in k.split("+")])
            original = n.window

            def placed(job):
                (z, t), used = original(job)
                return (z, a.Affine.translation(shift, -shift) * t if phase else t), used

            with patch.object(n, "window", placed), patch.object(
                n, "WORK", W / (("grid" if phase else "") + str(shift))
            ), patch.object(a, "analyse", record_analysis), patch.object(
                n, "road_link", record_path
            ):
                result = n.evaluate(dict(n.row(k, p), floor_m=r["snow"]["floor_m"]))
            print(k, shift, result and result.get("return_m"), flush=True)
            assert result and result["status"] == "measured"
            if shift == 0:
                assert result == fit(k, r), (result, fit(k, r))
            save(
                file,
                dict(
                    parent=r["id"],
                    lots=k.split("+"),
                    floor_m=r["snow"]["floor_m"],
                    offset_cells=shift,
                    **result,
                    **record,
                ),
            )


def acquire_pending():
    from multiprocessing import get_context

    geo = n.geometries()
    table = read(n.OUT / "adjacency.json")["lots"]
    jobs = {}
    covered = set()
    for r in selected:
        if not any(fit(k, r)["status"] == "pending_retry" for k in r["plans"]):
            continue
        for k in r["lots"]:
            if k in covered:
                continue
            group = [k] + [
                x["lot"] for x in table[k]["neighbours"] if n.eligible(x) and x["lot"] in geo
            ]
            p = sh.union_all([geo[j] for j in group])
            if p.area > 0.02:
                p = geo[k]
            covered.update(x for x in group if p.covers(geo[x]))
            info = W / (k + ".info")
            if info.exists() and read(info).get("reason") == "HTTPError" and "retry" in sys.argv:
                if not info.with_suffix(".failed").exists():
                    info.rename(info.with_suffix(".failed"))
                else:
                    info.rename(info.with_suffix(".second"))
            save(
                W / (k + ".group"),
                group if p.area <= 0.02 and all(p.covers(geo[x]) for x in group) else [k],
            )
            if not info.exists():
                jobs[k] = n.row(k, p)

    with get_context("spawn").Pool(4) as pool:
        pool.map(n.download, jobs.items(), chunksize=1)


def rerun():
    from multiprocessing import get_context

    tasks = [(x["lots"], x["floor_m"]) for x in read(OUT / "plan.json") if x["retry"]]
    geo = n.geometries()
    boxes = {}
    for file in W.glob("*.npy"):
        v = read(file.with_suffix(".info"))
        boxes.setdefault(v["epsg"], []).append(sh.box(*v["bounds"]))
    regions = {k: sh.union_all(v) for k, v in boxes.items()}
    ready = []
    for k, f in tasks:
        p = sh.union_all([geo[j] for j in k.split("+")])
        epsg, q, _ = a.route.project(n.row(k, p))
        if epsg in regions and regions[epsg].covers(q):
            dest = W / (k + "_" + str(f) + ".result")
            # Earlier, overlapping windows can change precedence after a retry.
            if dest.exists():
                old = read(dest)
                current = n.window(n.row(k, p))
                if not current or old.get("windows") != current[1]:
                    dest.unlink()
            ready.append((k, f))
    print(len(ready), "covered envelopes", flush=True)
    with get_context("spawn").Pool(4) as pool:
        pool.map(n.run_one, ready, chunksize=1)


def publish_pending():
    from collections import Counter

    windows = {p.stem: read(p) for p in W.glob("*.info")}
    for key,info in windows.items():
        if info.get("host")=="download limit":
            info.update(host="prd-tnm.s3.amazonaws.com",reason="2 GiB reservation limit during COG read",products=read(W/(key+".json")))
    table = read(n.OUT / "adjacency.json")["lots"]
    groups = {p.stem: read(p) for p in W.glob("*.group")}
    results = []
    for job in read(OUT / "plan.json"):
        if not job["retry"]:
            continue
        k, f = job["lots"], job["floor_m"]
        path = W / (k + "_" + str(f) + ".result")
        if path.exists():
            item = read(path)
        else:
            reasons = sorted(
                {
                    v.get("host", "prd-tnm.s3.amazonaws.com") + " " + v["reason"]
                    for i, v in windows.items()
                    if set(groups.get(i, [i])).intersection(k.split("+")) and v.get("reason")
                }
            )
            item = dict(
                status="pending_retry",
                reason=", ".join(reasons)
                or "prd-tnm.s3.amazonaws.com: incomplete 1 m coverage of footprint + 5 m buffer in acquired windows",
            )
        if item.get("host") == "www2.census.gov":
            item.update(reason="www2.census.gov: required TIGER 2025 roads archive unavailable")
        ledger[k]["fits"][str(f)] = item
        results.append(dict(lots=k, floor_m=f, result=item))
    report = {}
    for r in selected:
        if not previous(r)["outcome"].startswith("pending"):
            continue
        d = n.summarize(r, table, ledger)
        counts = Counter(
            fit(k, r).get("reason", fit(k, r).get("host"))
            for k in r["plans"]
            if fit(k, r)["status"] in ("pending_retry", "unverified")
        )
        d["pending_reasons"] = dict(counts)
        d["getting_there_km"] = n.travel_ledger()[n.key(r["lots"])]
        if d["best_measured"]:
            best = d["best_measured"]
            d["best_context"] = dict(
                getting_there_km=n.travel_ledger()[best],
                public_depth_m=ledger[best]["public_depth_m"],
                basis=ledger[best]["basis"],
                boundary_review=ledger[best]["boundary_review"],
            )
        d["source"] = REV + " + retries.json"
        d["travel_source"] = REV
        if d["outcome"] == "block_improvement":
            d["alternate_context"]["resort_or_club"] = "pending (owned elsewhere)"
        d["measured_original"] = fit(n.key(r["lots"]), r)
        if d["best_measured"]:
            d["best_result"] = fit(d["best_measured"], r)
        report[r["id"]] = d
        print(r["id"], d["outcome"], d["measured"], d["pending"], counts)
    save(OUT / "pending.json", report)
    notes = {}
    for uid, item in report.items():
        why = ", ".join(f"{count} × {reason}" for reason, count in item["pending_reasons"].items())
        notes[uid] = item["note"] + (" · Outstanding: " + why if why else "")
    save(ROOT / "docs/snowrecon_us/block-retries.json", notes)
    rows = [
        "# Follow-up on the 14 open sites",
        "",
        "Counts include prior measurements. A better measured layout can coexist with outstanding alternatives. The counts omit disconnected footprints. No tier changed.",
        "",
        "| Site | Outcome | Measured | Pending | Best eligible lot set | Reasons for outstanding layouts |",
        "|---|---|---:|---:|---|---|",
    ]
    for uid, d in report.items():
        reasons = ", ".join(str(v) + " × " + k for k, v in d["pending_reasons"].items())
        rows.append(
            f"| {uid} | {d['outcome']} | {d['measured']} | {d['pending']} | {d['best_measured'] or '—'} | {reasons or '—'} |"
        )
    (OUT / "pending.md").write_text("\n".join(rows) + "\n")
    save(OUT / "retries.json", results)
    retried = {(j["lots"], str(j["floor_m"])) for j in results}
    claims = read(OUT / "claims.json")
    prior = read(n.CLAIMS)
    for k, claim in claims.items():
        claim["prior"] = prior.get(k, {}).get("id")
        claim["measurements"] = {
            f: v["status"] for f, v in ledger[k]["fits"].items() if (k, f) in retried
        }
    for k, r in cases():
        claim = claims[k]
        claim["measurements"][str(r["snow"]["floor_m"])] = read(OUT / (k + "_0.json"))["status"]
    save(OUT / "claims.json", claims)
    save(
        OUT / "windows.json",
        dict(
            windows=windows,
            groups=groups,
            first_failures={p.stem: read(p) for p in W.glob("*.failed")},
            second_failures={p.stem: read(p) for p in W.glob("*.second")},
            bytes_reserved=int(meter.read_text()),
            limit=n.LIMIT,
            free_before=read(W / "start"),
            free_after=n.guard(),
        ),
    )


def phase():
    for k in ("43N07E010200", "44N07E250200"):
        if not (W / "grid0" / (k + ".npy")).exists():
            replay(k, True)
    measure(True)


if __name__ == "__main__":
    for mode, fn in [
        ("fetch", fetch),
        ("measure", measure),
        ("phase", phase),
        ("pending", acquire_pending),
        ("run", rerun),
        ("publish", publish_pending),
    ]:
        if mode in sys.argv:
            fn()
