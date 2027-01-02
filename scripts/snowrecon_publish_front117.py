"""Offline publication of MT-O19's freeze, the Boise Front queue and eastern OR groups."""

from collections import Counter, defaultdict
import re, shutil, sys
from snowrecon_front117 import D, US, K, W, log, read, save, patch, prior, selected
from snowrecon_publish_block115 import table, release
from snowrecon_publish_ravalli112 import render


def close():
    assert W == prior.base.meter.ROOT / ".west/o19_117" and not W.is_symlink()
    assert (D / "east.json").exists() and all(
        (D / f"route-{i}.json").exists() for i in selected()
    )
    with patch.object(release, "D", log):
        release.logs()
    total = sum(v["reserved"] for v in read(log / "requests.json").values()) + sum(
        int(p.read_text()) for p in W.rglob("bytes")
    )
    before = shutil.disk_usage(W).free
    assert total <= 2**29 and before >= 6 * 2**30
    shutil.rmtree(W)
    save(
        log / "disk.json",
        dict(
            metered=total,
            limit=2**29,
            before=before,
            after=shutil.disk_usage(D).free,
            removed=not W.exists(),
        ),
    )


def freeze():
    result = read(log / "result.json")
    route = "o19/block/freeze/"
    data = read(log.parent / "onward/steep.json") + result["rows"]
    rows = []
    for i, x in enumerate(data):
        n = x.get("replay")
        url = (
            f"{route}stop-{n}.json"
            if n
            else ("o19/block/stop-2.json" if i == 3 else f"o19/stop-{i+1}.json")
        )
        rows.append(
            [
                f"[{' + '.join(x['lots'])}]({url})",
                x["days"],
                x["steep_pct"],
                x["steep_m2"],
                x["sustained_m"],
            ]
        )
    return [
        "## Frozen · free_sources_exhausted",
        "Vehicle passage and season remain unknown. The [Bitterroot and Lolo winter pages](o19/block/freeze/winter.json) each returned 403 on 1 January 2027. No district winter travel PDF was available to verify an OSVUM or MVUM designation on the 177.4670637777222 m Forest Service portion or onward segments 1 and 3. No denied page or timed-out map service was retried.",
        "Reopen only with documented access or route designations, new survey, title, sale or resort evidence, or site-specific winter service or avalanche evidence. [Freeze record and reopen_if](o19/block/freeze/result.json).",
        "## All measured small layouts versus five lots",
        "We tested all seven remaining small layouts. Every row has a 172.4990234375 m return, gap of 179.29998685675005 m to a mapped route and 184 m² of D8 exposure. The start clears each floor by 90.30957410746123 m. The short tracks avoid sustained steep slopes. Steep area counts 9 m² per cell above 35° on the analysis grid. The single lot misses three days by 0.11278647738812486 days. Capacity has no discretion.",
        table(["Lots", "Days", "Steep %", "Steep m²", "Longest steep m"], rows),
        "The best small option by capacity remains 11 + 14 + 15. The 10 + 11 + 15 alternative has a shorter sustained steep section and 7.122790303176785 days. The [39 remaining estimates](o19/block/freeze/queue.json) all have four or five lots. [Native checks](o19/block/freeze/basin/native.json) · [Idaho continuation](../front117/index.html).",
    ]


def group():
    e = read(D / "east.json")
    graph = defaultdict(set)
    for x in e["rows"]:
        for k in x.get("same_edges", []):
            graph[x["key"]].add(k)
            graph[k].add(x["key"])
    groups = []
    while graph:
        todo = [min(graph)]
        seen = set()
        while todo:
            k = todo.pop()
            if k in seen:
                continue
            seen.add(k)
            todo.extend(graph.pop(k))
        groups.append(sorted(seen))
    save(D / "groups.json", groups)
    return groups


def results():
    rows = []
    for i, source in selected().items():
        x = read(D / f"stop-{i}.json")
        a = x["longest"]
        t = x["terrain"]
        route = read(D / f"route-{i}.json")
        assert x["qualifying"] == 0 and a["drop_m"] < 145 and x["best"] is None
        rows.append(
            dict(
                position=i,
                lots=x["lots"],
                source_rank=source["complete_rank"],
                estimate_m=source["coarse_return_m"],
                short_m=150 - a["drop_m"],
                margin_m=a["start_m"] - x["fit"]["floor_m"],
                floor_m=x["fit"]["floor_m"],
                native=t,
                travel=x["travel"],
                exposure_m2=route["exposure"]["area_m2"],
                outcome="return below 150 m",
            )
        )
    return rows


def build():
    import snowrecon_maps117 as maps
    from snowrecon_dossiers import install
    data = results()
    groups = group()
    e = read(D / "east.json")
    checks = read(D / "16/starts.json")
    parts = []
    for row in data:
        i = row["position"]
        fit = read(D / f"stop-{i}.json")["fit"]
        t = row["native"]
        actual = checks.get(str(i), {}).get("above_in_reach") or t
        row.update(
            eligible_return_m=actual["return_m"],
            eligible_road_m=actual["road_m"],
            eligible_short_m=150 - actual["return_m"],
        )
        if row["margin_m"] < 0:
            row["outcome"] = "start_below_floor · eligible return below 150 m"
        parts.append(
            [
                f"[{i} · {' + '.join(row['lots'])}](stop-{i}.json)",
                row["estimate_m"],
                f"{t['return_m']} / {row['margin_m']:+}",
                f"{actual['return_m']} / {actual['road_m']}",
                row["eligible_short_m"],
            ]
        )
    save(D / "results.json", data)
    pins = []
    for i in (14, 16):
        coords = read(D / f"stop-{i}.json")["longest"]
        for label, k in [("Base", "bottom"), ("Return head", "head")]:
            lon, lat = coords[k]
            pins.append(f"[{label} {i}](https://www.google.com/maps?q={lat},{lon})")
    base = "../report-ready/o19/block/freeze/"
    pieces = [
        "# West Mountains · all 15 returns below 150 m",
        "Valley County, Idaho · 1 January 2027",
        "The longest native return drops 117.040771484375 m, short by 32.959228515625 m. It starts 132.8535741611597 m above the local floor and ends 160.34522267072253 m from a mapped route. No layout qualifies for discretion.",
        maps.links("front117") + " · Grant groups have no group deck row in this inventory. · " + " · ".join(pins) + " · [MT-O19 freeze](../report-ready/mt-o19-native.html)",
        "## Boise and West Mountains queue",
        table(
            ["County", "Reviewed", "Prior corridor", "Queued", "Measured"],
            [
                ["Boise", 90, 0, 90, 0],
                ["Valley", 715, 264, 436, 15],
                ["Total", 805, 264, 526, 15],
            ],
        ),
        "The [805 positions](inventory.json) follow the [Front inventory](../king101/README.md) in its native priority order. We reserved all 264 alternatives on corridors 1 and 5 because those two blocks already had measurements. Those alternatives have no new measurement. The next 15 are all Valley layouts on corridors 6 and 16. Gem had no open geometry. Lemhi, Custer, Butte and Bingham were outside this queue.",
        "The [original corridor tracks](../king101/Front/corridors.json) supply the 10 m ranking estimates. Median and 90th-percentile ratios order the screen and test potential only. No mask excluded a layout or clipped a track. Each positive-edge union has a matching recorded block in the [neighbour ledger](../king101/Front/contacts.json). Original lot boundaries retain every public overlap within 5 m on both dimensions. The largest among the twelve lots is 0.6773993696488987 m.",
        "## Native stop search",
        "The [first grid](6/native.json) and [second grid](16/native.json) have zero holes and zero mismatches in six contributing 1 m windows. A seventh window had no valid cells. The [first two fits](6/fits.json) use nine stations and the [next thirteen](16/fits.json) use eight. Floors apply to starts. The final column gives the deficit after checking starts and the road limit of 1000 m.",
        table(
            [
                "Position · lots",
                "10 m estimate",
                "Native m / start margin m",
                "Eligible m / gap m",
                "Short m",
            ],
            parts,
        ),
        "Positions 24, 27 and 28 have unrestricted starts below their own floors. The [above-floor check](16/starts.json) gives 69.259033203125 m for 24 and 61.2239990234375 m for 27 and 28. Recorded route files and D8 values describe the unrestricted descent, including those three diagnostic lines. No route reached 150 m, even without a floor or road limit.",
        "## Terrain warnings",
        table(
            ["Position", "Supported m", "Above 35° %", "Longest steep m", "D8 m²"],
            [
                [
                    v["position"],
                    v["native"]["vertical_m"],
                    v["native"]["steep_pct"],
                    v["native"]["sustained_m"],
                    f"[{v['exposure_m2']}](route-{v['position']}.json)",
                ]
                for v in data
            ],
        ),
        "Cat and descent tracks avoid sustained slopes over 35°. The D8 screen describes terrain draining toward the descent. Avalanche stability remains unknown. The [recorded flags and operating checks](parcels.json) show no improvement, high-value or operating match on these twelve lots. Indirect resort control, subdivision, deed limits, easements, passage, winter service and sale status remain unknown. Road gaps measure distance only.",
        "## Getting there · straight-line kilometres",
        table(
            ["Position", "Strip / public / airline / major", "Town / 50k / 100k"],
            [
                [
                    v["position"],
                    " / ".join(
                        str(v["travel"][k])
                        for k in ["strip", "public", "airline", "major"]
                    ),
                    " / ".join(
                        str(v["travel"][k]) for k in ["town", "city50k", "city100k"]
                    ),
                ]
                for v in data
            ],
        ),
        "## Eastern Oregon · ownership grouping only",
        "The [original corners](../eor100/corners.json) and [recovered windows](../king101/fill.json) give 1520 corner observations. The Grant County check found 126 observations with matching positive edges and "
        + str(len(groups))
        + " [connected groups](groups.json). A group describes ownership adjacency only. No site layout or lidar result is assigned. The Cascades were excluded.",
        table(
            [
                "County",
                "Matching edge",
                "No verified edge",
                "Public",
                "Unknown",
                "Excluded",
            ],
            [
                [
                    name,
                    *[
                        sum(
                            x["county"] == code and x["status"] == out
                            for x in e["rows"]
                        )
                        for out in [
                            "matching edge",
                            "no verified matching edge",
                            "public",
                            "ownership_unverified",
                            "resort or club land",
                        ]
                    ],
                ]
                for code, name in [
                    ("41023", "Grant"),
                    ("41061", "Union"),
                    ("41001", "Baker"),
                    ("41059", "Umatilla"),
                    ("41063", "Wallowa"),
                ]
            ],
        ),
        "Only Grant exposes a usable recorded field. Mailing similarity cannot establish common ownership in Umatilla. The [comparison ledger](east.json) retains unknown records and places seven resort or club exclusions last. No eastern Oregon lidar was requested.",
        f"[Methods](README.md) · [Results](results.json) · [Source log]({base}requests.json) · [Disk and meter]({base}disk.json)",
    ]
    (D / "report.md").write_text("\n\n".join(pieces) + "\n")
    template = (US / "report-ready/mt96-template.html.in").read_text()
    html = (
        re.sub("<figure>.*?</figure>", "", template)
        .replace(
            "Gallatin 96 · Short return and access",
            "West Mountains · Native comparison",
        )
        .replace("MT96 &nbsp; · &nbsp; 04 + 09", "IDAHO &nbsp; · &nbsp; WEST MOUNTAINS")
        .replace("mt96:04+09", "front117:valley")
        .replace(
            "</style>",
            "table{table-layout:fixed}tr:nth-child(even){background:#eef2ec}</style>",
        )
    )
    (D / "index.html").write_text(
        html.replace("<!--intro-->", "\n".join(map(render, pieces[:4]))).replace(
            "<!--body-->", "\n".join(map(render, pieces[4:]))
        )
    )
    install(D / "index.html")

if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
