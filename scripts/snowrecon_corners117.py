"""Broadwater closeout and continuation of the pinned Montana strip order."""

import hashlib, json
from pathlib import Path
from unittest.mock import patch
import snowrecon_broadwater116 as y
from snowrecon_broadwater116 import read, save, a, x, sh

W = Path("/tmp/sra117")
D = Path("data/snowrecon_us_corners117")
US = Path("docs/snowrecon_us")
PINS = {
    "edge102/blocks.json": "02dba564f54820e834416575cd0fa8706ce418e93bbe3b91273acc1bbf2b27da",
    "corners104/ranking.json": "ab960f519933d56cf5abf382de3adc5dbe608619b6e320e3997bb2cb17698bf8",
}
BATCH = 25
query = dict(
    where="CSE_TYPE_NR='232113'",
    outFields="CSE_TYPE_NR,BLM_PROD",
    returnDistinctValues="true",
    returnGeometry="false",
    f="json",
)


def init():
    y.W = W
    y.init()
    D.mkdir(exist_ok=True)


def replay():
    init()
    save(W / "domain", x.fetch(y.url, dict(f="json")))
    save(W / "blmtypes", x.fetch(y.url + "/query", query))
    x.setup()
    y.s.grid()
    with patch.object(y.s, "layouts", lambda: [y.primary["id"]]):
        y.s.measure()


def freeze():
    init()
    import urllib.parse

    v = read(W / "layout0")
    for k in ["id", "fit", "days", "vertical_m", "return_m", "exposure"]:
        assert v[k] == y.primary[k]
    assert v["stops"]["best"]["road_m"] == y.primary["stop_road_m"]
    info = read(W / "block.info")
    assert info["sha256"] == read(y.D / "run.json")["native"]
    d = read(W / "blmtypes")
    (item,) = d["features"]
    assert item["attributes"]["CSE_TYPE_NR"] == "232113"
    old = read(y.D / "evidence.json")
    conditions = {
        "EDW": "The road layer becomes readable for this crossing.",
        "MVUM": "A published motor vehicle designation covers the approach.",
        "Clearinghouse": "A current forest transport inventory becomes available.",
        "GLO": "The interactive search exposes a public document for a checked section.",
        "Patent and withdrawal": "The instrument or reservation text addresses these private lots.",
        "Access": "A recorded right covers the complete connector and onward route.",
        "Winter": "The road authority publishes winter service for the missing segments.",
        "Sale": "A dated public listing matches the parcel identifiers.",
        "Avalanche": "An authoritative path map or site review covers the return.",
        "Resort or club": "A public record resolves indirect control or operating boundaries.",
    }
    logs = [json.loads(r) for r in (W / "requests").read_text().splitlines()]
    save(
        D / "freeze.json",
        dict(
            status="free_sources_exhausted",
            items={
                k: dict(
                    status="unresolved",
                    reopen_if=t,
                    attempts_utc=[
                        p["date"]
                        for p in old["services"].get(k, {}).get("attempts", [])
                    ],
                )
                for k, t in conditions.items()
            },
            code=item["attributes"],
            source=y.url + "/query?" + urllib.parse.urlencode(query),
            checked=[r for r in logs if r["host"] == "nlsdbpubgis.blm.gov"][-1]["date"],
            metadata=y.url + "?f=json",
            definition=read(W / "domain")["description"].splitlines()[0],
            patented_land="unknown",
            native=info["sha256"],
            control=dict(
                days=v["days"],
                return_m=v["return_m"],
                road_m=v["stops"]["best"]["road_m"],
            ),
        ),
    )


def tables(section, paragraph, table):
    d = read(D / "freeze.json")
    section("Broadwater · free_sources_exhausted")
    paragraph(
        f"BLM’s public product table pairs 232113 with “{d['code']['BLM_PROD']}”. The layer description reads “{d['definition']}”"
    )
    paragraph(
        "The code identifies the withdrawal category. Its application to patented land remains unknown. GLO returned an interactive page only. The three road services timed out on all three attempts. Each issue below stays unresolved."
    )
    table(
        ["Issue", "Reopen if", "Timeouts UTC"],
        [
            [k, v["reopen_if"], " · ".join(v["attempts_utc"]) or "—"]
            for k, v in d["items"].items()
        ],
    )


def inventory():
    for p, h in PINS.items():
        assert hashlib.sha256((US / p).read_bytes()).hexdigest() == h
    rows = read(US / "edge102/blocks.json")
    order = read(US / "corners104/ranking.json")["order"]
    assert [r["corner"] for r in rows[20:]] == order
    assert [r["rank"] for r in rows] == list(range(1, 5977))
    return rows[520:]


def prior_ids():
    import re

    refs = {}
    for folder in [
        "report-ready/mt96",
        "corners97",
        "park101",
        "mt96",
        "mtqueue111",
        "queue111a",
        "queue112",
        "queue113",
        "mtfinish",
        "report-ready/o19",
        "report-ready/ravalli",
        "edge102",
        "corners104",
    ]:
        for p in (US / folder).glob("*.json"):
            if p.stem not in {
                "layouts",
                "options",
                "replayed",
                "comparison",
                "handoff",
                "inventory",
                "windows",
                "montana",
                "queue",
                "results",
                "benchmark",
                "measurements",
                "control",
                "upper-options",
            }:
                continue
            for k in re.findall(r"(?<!\d)\d{17}(?!\d)", p.read_text()):
                refs.setdefault(k, str(p.relative_to(US)))
    for group in read(a.D / "endpoints.json"):
        refs.update(dict.fromkeys(group.split("+"), "#702 endpoint ledger"))
    refs.update(dict.fromkeys(x.aliases, "Broadwater #730"))
    return refs


def acquire():
    import snowrecon_remainder104 as q

    init()
    assert (D / "freeze.json").exists()
    assert json.loads((W / "cal").read_text().splitlines()[-1])["hashes"] == 70
    skipped = prior_ids()

    def get(tag, url, method="GET", **params):
        assert method == "GET"
        return x.fetch(url, dict({"f": "json", "where": "1=1"}, **params))

    with patch.object(q, "query", get), patch.object(q.s, "W", W, create=True):
        for row in inventory()[:BATCH]:
            i = row["corner"]
            if i in skipped or (W / ("ring" + i)).exists():
                continue
            print(row["rank"], flush=True)
            data = get(
                "root",
                q.c.url,
                where=f"PARCELID='{i}'",
                outFields="PARCELID",
                outSR=4326,
                geometryPrecision=9,
                f="geojson",
            )
            (root,) = data["features"]
            assert root["properties"]["PARCELID"] == i
            q.ring(i, dict(geometry=root["geometry"]))


def layers():
    init()
    folder = W / "lots"
    for row in inventory()[:BATCH]:
        p = W / ("ring" + row["corner"])
        if not p.exists():
            continue
        records = read(p)["records"]
        for i, z in records.items():
            if (folder / i).exists():
                assert read(folder / i) == z["geometry"]
            save(folder / i, z["geometry"])
        print("rank", row["rank"], flush=True)
        a.layers(list(records))


def attributes():
    import snowrecon_remainder104 as q

    init()
    for row in inventory()[:BATCH]:
        k = row["corner"]
        file = W / ("ring" + k)
        if not file.exists():
            continue
        dest = W / ("checks" + k)
        if dest.exists():
            continue
        lots = read(file)["records"]
        d = x.fetch(
            q.c.url,
            dict(
                f="json",
                where="PARCELID IN (" + ",".join(map(repr, lots)) + ")",
                returnGeometry="false",
                outFields="PARCELID,OwnerName,PropType,TotalBuildingValue,TotalValue",
            ),
        )
        rec = {v["attributes"]["PARCELID"]: v["attributes"] for v in d["features"]}
        assert rec.keys() == lots.keys() and len(rec) == len(d["features"])
        key = q.c.comparable(rec[k]["OwnerName"])
        save(
            dest,
            {
                i: dict(
                    verified=bool(
                        key
                        and key == q.c.comparable(v["OwnerName"])
                        and v["PropType"] in ["Improved Property", "Vacant Land"]
                    ),
                    built=v["PropType"] == "Improved Property"
                    or (v["TotalBuildingValue"] or 0) > 0,
                    high_value=(v["TotalValue"] or 0) >= 1000000
                    or (v["TotalBuildingValue"] or 0) >= 500000,
                )
                for i, v in rec.items()
            },
        )


def chunk(method, url, headers, count, expected):
    assert method == "GET"
    left, right = map(int, headers["Range"][6:].split("-"))
    buf, total = x.fetch(url, span=(left, right))
    assert len(buf) == count and (
        not expected or expected == f"bytes {left}-{right}/{total}"
    )
    return {"Content-Range": f"bytes {left}-{right}/{total}"}, buf


def scan():
    import snowrecon_remainder104 as q
    import snowrecon_batch104 as batch
    import snowrecon_fill100 as fill

    init()
    batch.W = W
    old = prior_ids()
    with patch.object(fill.s, "W", W, create=True), patch.object(
        fill.native, "chunk", chunk
    ):
        for row in inventory()[:BATCH]:
            k = row["corner"]
            dest = W / str(row["rank"])
            if dest.exists():
                continue
            if k in old:
                save(dest, dict(**row, skip=old[k]))
                continue
            if not (W / ("checks" + k)).exists():
                continue
            ring = read(W / ("ring" + k))
            flags = read(W / ("checks" + k))
            if not all((W / "layer" / i).exists() for i in flags):
                continue
            layers = {i: read(W / "layer" / i) for i in flags}
            graph = {
                i: {
                    j
                    for j, c in links.items()
                    if j in flags and c["reason"] == "same group"
                }
                for i, links in ring["links"].items()
            }
            ids = {i: row["id"] if v["verified"] else None for i, v in flags.items()}
            layouts = []
            for group in a.gate.same_owner(graph, ids, [k]):
                if len(group) > 3:
                    continue
                item = dict(lots=group)
                layouts.append(item)
                if not a.same_block(group, ids):
                    item["reason"] = "ownership_unverified"
                    continue
                if any(i in old for i in group):
                    item["reason"] = "prior scope"
                    continue
                if not a.continuous(group):
                    item["reason"] = "no positive edge after trim"
                    continue
                p = sh.union_all([sh.from_wkb(layers[i]["kept"]) for i in group])
                if p.is_empty:
                    item["reason"] = "empty after trim"
                    continue
                fit = a.gate.site_fit(a.retained("+".join(group)))
                t = batch.check(p, fit["floor_m"])
                drop = t["maximum_m"] or 0
                reason = (
                    fit["status"]
                    if fit["status"] != "qualified"
                    else (
                        "below proxy threshold"
                        if not t["starts"]
                        else "upper terrain short" if not t.get("best") else "shortlist"
                    )
                )
                item.update(
                    fit=fit,
                    screen=t,
                    r_median=drop * q.paths.ratio["median"],
                    r_p90=drop * q.paths.ratio["p90"],
                    reason=reason,
                )
            print(
                row["rank"],
                [(v["reason"], v.get("r_p90")) for v in layouts],
                flush=True,
            )
            save(
                dest,
                dict(
                    **row,
                    flags=flags,
                    boundary={i: r["checks"] for i, r in layers.items()},
                    links=ring["links"],
                    layouts=layouts,
                ),
            )


def shortlist():
    for file in sorted(W.glob("5[0-9][0-9]")):
        for v in read(file).get("layouts", []):
            if v.get("screen", {}).get("best"):
                yield file.name, v


def job(v):
    key = "+".join(v["lots"])
    g = a.retained(key)
    return a.nw.n.row(key, g)


def catalog():
    init()
    ranks = [rank for rank, _ in shortlist()]
    assert len(ranks) == len(set(ranks)) <= 20
    for rank, v in shortlist():
        dest = W / ("tnm" + rank)
        if dest.exists():
            continue
        epsg, p, inv = a.rt.project(job(v))
        g = a.transform(inv, p.buffer(500).envelope)
        params = dict(
            bbox=",".join(map(str, g.bounds)),
            datasets="Digital Elevation Model (DEM) 1 meter",
            max=500,
            outputFormat="JSON",
        )
        result = x.fetch(a.rt.TNM, params)
        assert result["total"] == len(result["items"])
        save(dest, sorted({r["downloadURL"] for r in result["items"]}))


def native():
    import snowrecon_native97 as n
    import shutil

    init()

    def guard():
        free = shutil.disk_usage("/").free
        assert free >= 6 * 2**30
        return free

    n.b.W = n.b.idaho.b.W = n.b.rb.W = n.n.WORK = n.n.audit.WORK = n.a.e.WORK = W
    (W / "bytes").write_text("0")
    n.b.rb.disk = n.a.e.guard = n.n.guard = n.n.audit.guard = n.b.idaho.b.disk = guard
    for rank, v in shortlist():
        urls = read(W / ("tnm" + rank))
        if not urls:
            continue
        assert v["fit"]["floor_m"] is None
        k = "mt" + rank
        j = job(v)
        j["snowrecon_id"] = k
        save(W / "jobs", {k: j})
        save(W / (k + ".json"), urls)
        with patch.object(n.requests, "head", n.size), patch.object(
            n.n.audit, "fetch_range", chunk
        ), patch.object(n, "chunk", chunk):
            n.b.window(k)
        identity = read(W / (k + ".identity"))
        info = read(W / (k + ".info"))
        assert identity and all(
            r["different"] == 0 and r["resolution_m"] == 1 for r in identity
        )
        # Never pass a nodata mosaic to the stop solver.
        assert info["missing"] and not any(
            r["valid"] for r in identity
        ), "New coverage requires a native replay"


def publish():
    from check_snowrecon_story import safe

    init()
    prior_ids_cached = prior_ids()
    rows = [read(W / str(row["rank"])) for row in inventory()[:BATCH]]
    for row in rows:
        for i in row["flags"]:
            assert i not in prior_ids_cached
    hits = []
    for rank, v in shortlist():
        urls = read(W / ("tnm" + rank))
        epsg, p, inv = a.rt.project(job(v))
        g = a.transform(inv, p.buffer(500).envelope)
        hit = dict(
            rank=int(rank),
            lots=v["lots"],
            source=a.rt.TNM,
            bbox=list(g.bounds),
            urls=urls,
            measured=False,
            status="floor_near_miss",
            reason="pending lidar · no TNM product",
        )
        if urls:
            k = "mt" + rank
            info = read(W / (k + ".info"))
            identity = read(W / (k + ".identity"))
            assert (
                len(identity) == len(urls)
                and all(r["valid"] == 0 for r in identity)
                and info["missing"] > 0
            )
            hit.update(
                grid=info, identity=identity, reason="pending lidar · no valid cells"
            )
        hits.append(hit)
    logs = [json.loads(l) for l in (W / "requests").read_text().splitlines()]
    meter = a.records()
    assert len(logs) == len(meter) and min(z["free"] for z in logs) >= 6 * 2**30
    total = sum(r["bytes"] for r in meter)
    assert total <= 2**29
    cal = json.loads((W / "cal").read_text().splitlines()[-1])
    assert cal == read(Path("data/s2p90/control.json"))
    run = dict(pins=PINS, calibration=cal, requests=logs, bytes=total, responses=meter)
    for filename, obj in [("screen", rows), ("shortlist", hits), ("run", run)]:
        safe(obj)
        save(D / (filename + ".json"), obj)


def render():
    rows = read(D / "screen.json")
    hits = read(D / "shortlist.json")
    run = read(D / "run.json")
    lines = [
        "# Montana national forest corners · ranks 521–545",
        "One 25-block batch in [the original order](../../docs/snowrecon_us/corners104/ranking.json). Both input hashes matched. The queue resumes at 546 with 5,431 blocks left. No prior block matched in this batch, so the skipped ID list is empty.",
        "## Outcome",
        "40 connected layouts from 34 lots. The 14 with qualifying snow fits fell below the coarse return threshold. Another 23 had five stations and three lacked a qualifying fit for other reasons. No new layout has a measured stop, terrain clearance, measured near miss or trigger for expansion to four or five lots. No discretion or promotion. The remaining checks on both shortlisted layouts stay pending.",
        "## Terrain shortlist",
        "The 10 m search uses the entire retained private footprint and an unmasked upper-terrain halo. No regional mask or return-bottom cutoff is applied. The table gives estimates for the longest return. Shortlisting requires a path with a 90th-percentile estimate of at least 150 m and at least 50 m of upper terrain. The qualifying path can differ from the longest path.",
        "Both shortlisted layouts have five stations. The governing floor is unknown in each case. The 1 m catalog checks are diagnostic. Neither supplied a valid native grid for the #689 stop search.",
        "| Rank | Block | Lots | Coarse qualifying drop m | Upper m | n | r² | USGS 1 m |\n|---|---|---|---:|---:|---:|---:|---|",
    ]
    for h in hits:
        r = next(r for r in rows if r["rank"] == h["rank"])
        v = next(v for v in r["layouts"] if v["lots"] == h["lots"])
        t = v["screen"]["best"]
        detail = h["reason"]
        if h["urls"]:
            detail += f" · {len(h['urls'])} products, {h['grid']['missing']:,} missing cells including 5 m buffer"
        lines.append(
            f"| {r['rank']} | {r['id']} | {' + '.join(h['lots'])} | {t['drop_m']} | {t['upper_m']} | {v['fit']['n']} | {v['fit']['r2']} | {detail} |"
        )
    text = "\n\n".join(lines[: -len(hits) - 1] + ["\n".join(lines[-len(hits) - 1 :])])
    # The frozen own-footprint fit stores the retained lot union's centroid.
    centers = {}
    points = []
    for h in hits:
        row = next(r for r in rows if r["rank"] == h["rank"])
        fit = next(v["fit"] for v in row["layouts"] if v["lots"] == h["lots"])
        key = row["id"]
        xy = (fit["lon"], fit["lat"])
        centers[key] = {"audit": tuple(round(d, 7) for d in xy)}
        points.append(
            dict(
                id=key,
                label="Survey window · " + " + ".join(h["lots"]),
                geometry=dict(type="Point", coordinates=xy),
            )
        )
    save(US.parent / "dossiers/us-corners117.json", points)
    with patch.object(a.nw.n.access, "centers", return_value=centers):
        access = a.nw.n.access.build(Path.home() / ".cache/snowrecon/story/access", [])
    text += "\n\n## Getting there · straight-line km from the retained footprint centroid\n\n| Rank | Airstrip | Public | Airline | Major | Town | City 50k | City 100k |\n|---|---:|---:|---:|---:|---:|---:|---:|\n"
    for h, key in zip(hits, centers):
        km = a.nw.n.travel(access, key)
        text += (
            f"| {h['rank']} [Open on map](../../docs/index.html?plot=D-us-corners117-{key}#snowrecon-dossier-us-corners117) | "
            + " | ".join(map(str, km.values()))
            + " |\n"
        )
    text += "\n\n## All layouts · estimates only\n\n"
    text += "Within each opaque block, letters follow sorted parcel keys. The [ledger](screen.json) gives the full lot sets, 196 directed neighbour checks, station IDs, public overlap widths and depths, and individual flags. We kept permissible overlaps and screened the remainder after larger cuts. Seventeen lots have improvements and four have high assessed values.\n\n"
    text += "| Rank | Block | Lots | Median m | P90 m | n | r² | Floor m | Built | High value | Outcome |\n|---|---|---|---:|---:|---:|---:|---:|---|---|---|\n"
    for row in rows:
        letters = {k: chr(65 + i) for i, k in enumerate(sorted(row["flags"]))}
        for v in row["layouts"]:
            f = v["fit"]

            def label(flag=None):
                return (
                    "+".join(
                        letters[i]
                        for i in v["lots"]
                        if not flag or row["flags"][i][flag]
                    )
                    or "—"
                )

            text += f"| {row['rank']} | {row['id']} | {label()} | {v['r_median']:.6f} | {v['r_p90']:.6f} | {f['n']} | {f['r2']} | {f['floor_m'] if f['floor_m'] is not None else 'unknown'} | {label('built')} | {label('high_value')} | {v['reason']} |\n"
    text += f"""
[Catalog bounds and native checks](shortlist.json) · [Pins, calibration and meter](run.json) · [Broadwater closeout](freeze.json)

## Verification

The [Broadwater package](../../docs/snowrecon_us/report-ready/mt-43159405-163.md) retains the prior primary. [BLM’s product lookup]({read(D/'freeze.json')['source']}) gives the code label. The [layer definition]({read(D/'freeze.json')['metadata']}) describes federal ownership. Applicability to private lots remains unknown.

The run used {run['bytes']:,} bytes over {len(run['requests'])} requests. Minimum pre-request space was {min(r['free'] for r in run['requests'])/2**30:.2f} GiB. Shared tiles were read only.

From the repository root with PYTHONPATH=scripts:data/gate76d, run `python -c 'import snowrecon_corners117 as c; c.render()'` and `python scripts/snowrecon_mt163.py report` for offline regeneration. Run `python -m pytest -q tests/test_corners117.py` and `node tests/mt163_browser.cjs` to verify.
"""
    (D / "README.md").write_text(text)
