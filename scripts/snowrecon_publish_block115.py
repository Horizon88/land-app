"""Build the O19-A selection and the parcel walk from anonymous evidence."""

from snowrecon_o19_115 import D, W, P, read, save, patch, base, shutil, sys
from snowrecon_publish_ravalli112 import table, release
from snowrecon_publish_o19_114 import classify


def close():
    assert W == base.meter.ROOT / ".west/o19_115" and not W.is_symlink()
    with patch.object(release, "D", D):
        release.logs()
    total = sum(x["reserved"] for x in read(D / "requests.json").values()) + sum(
        int(p.read_text()) for p in W.rglob("bytes")
    )
    assert total < 2**29
    before = shutil.disk_usage(W).free
    shutil.rmtree(W)
    save(
        D / "disk.json",
        dict(
            metered=total,
            limit=2**29,
            before=before,
            after=shutil.disk_usage(D).free,
            removed=not W.exists(),
        ),
    )


def reach(parts):
    return bool(parts) and all(
        x["status"] == "public"
        or (
            x["status"] == "same_block"
            and len(x["parcels"]) == 1
            and x["parcels"][0]["block"] == "O19-A"
        )
        for x in parts
    )


def status(verified, margin, terrain):
    if not verified:
        return "ownership_unverified"
    if margin < 0:
        return "start_below_floor"
    return terrain


def select():
    grid = read(D / "basin/native.json")[0]
    flags = read(D / "ring.json")
    result = []
    for i in range(1, 13):
        s = read(D / f"stop-{i}.json")
        high = read(D / f"high-{i}.json")
        route = read(D / f"route-{i}.json")
        t = s["terrain"]
        if i == 1:
            assert t == read(P / "stop-1.json")["terrain"] and route == read(
                P / "route-1.json"
            )
        match = all(flags[k]["block"] == "O19-A" for k in s["lots"])
        margin = s["best"]["start_m"] - s["fit"]["floor_m"]
        verdict = status(match, margin, classify(grid, s, route, high))
        result.append(
            dict(
                i=i,
                lots=s["lots"],
                floor_m=s["fit"]["floor_m"],
                margin_m=margin,
                return_m=t["return_m"],
                road_m=t["road_m"],
                vertical_m=t["vertical_m"],
                days=high["days"],
                exposure_m2=route["exposure"]["area_m2"],
                label=verdict,
                travel=s["travel"],
            )
        )
    winner = max(
        (row for row in result if row["label"] == "terrain gates met (steep review)"),
        key=lambda x: (x["days"], -len(x["lots"])),
    )
    assert winner["i"] == 2 and winner["lots"] == read(D / "stop-2.json")["lots"]
    return result


def blocks():
    data = select()
    walk = read(D / "walk.json")
    assert reach(walk[0]["parts"]) and not reach([x for s in walk for x in s["parts"]])
    history = read(P / "comparison.json")
    rows = []
    for v in data:
        rows.append(
            [
                f"[{' + '.join(v['lots'])}](o19/block/stop-{v['i']}.json)",
                f"{v['floor_m']} / +{v['margin_m']}",
                f"{v['return_m']} / {v['vertical_m']}",
                f"{v['days']} / {v['road_m']}",
                f"[{v['exposure_m2']}](o19/block/route-{v['i']}.json)",
            ]
        )
    segs = read(P / "approach/roads.json")["segments"]
    codes = read(D / "layers.json")
    pieces = [
        "## Capacity choice · 10 + 11 + 14 + 15 + N7",
        "The five lots give the most modeled private days among the tested layouts for four people without refill. The three-lot loop remains a smaller option with the same return and road gap. On both, 15 carries the short loop and 11 supplies the summit. The [long ascent](o19/block/high-2.json) avoids sustained slopes over 35°. The five lots have 12.317153444829101% above 35° and a longest sustained section of 177.97770542341368 m. The steep ground remains a warning.",
        table(
            ["Measure", "Pair", "Triple", "Five lots"],
            [
                [label, data[0][key], history["3"]["native"][other], data[1][key]]
                for label, key, other in [
                    ("Return m", "return_m", "return_m"),
                    ("Supported m", "vertical_m", "supported_m"),
                    ("Private days", "days", "days"),
                    ("Gap m", "road_m", "road_m"),
                    ("D8 m²", "exposure_m2", "D8_m2"),
                ]
            ]
            + [
                [
                    "Floor m",
                    data[0]["floor_m"],
                    history["3"]["native"]["floor_m"],
                    data[1]["floor_m"],
                ],
                [
                    "Start margin m",
                    data[0]["margin_m"],
                    history["3"]["margin_m"],
                    data[1]["margin_m"],
                ],
                [
                    "Full relief m",
                    read(D / "stop-1.json")["terrain"]["relief_m"],
                    read(P / "stop-3.json")["terrain"]["relief_m"],
                    read(D / "stop-2.json")["terrain"]["relief_m"],
                ],
                [
                    "Above 35° %",
                    read(D / "stop-1.json")["terrain"]["steep_pct"],
                    history["3"]["native"]["steep_pct"],
                    read(D / "stop-2.json")["terrain"]["steep_pct"],
                ],
                [
                    "Longest steep m",
                    read(D / "stop-1.json")["terrain"]["sustained_m"],
                    history["3"]["native"]["sustained_m"],
                    read(D / "stop-2.json")["terrain"]["sustained_m"],
                ],
            ],
        ),
        "The chosen set has 44 qualifying stops out of 248,287. All measurements use [native USGS centre samples](o19/block/basin/native.json). The 1997.697509765625 m start clears both the route floor and the five-lot floor. Both fits use the same eight stations, r² 0.4661805576253947. No station change or discretion is involved.",
        "Getting there from the five-lot footprint, straight-line km · airstrip 7.5, public airport 17.1, airline airport 36.6, major airport 389.5, town 23.9, city of 50,000 people 30.1, city of 100,000 people 281.6. [All seven fields and gate outcomes](o19/block/results.json).",
        "## Access from the actual stop",
        "The straight gap is on O19-A and public parcels. The [recorded class checks](o19/block/witnesses.json) identify X2 and X3 as public. Together they account for 177.47948354008807 m outside the pair. The state public map covers 177.4670637777222 m of the connector. Its 0.01241976236588016 m difference does not disconnect the route. A public parcel does not establish permission for vehicles.",
        table(
            ["Crossing", "Length m", "Recorded class", "Source", "Right"],
            [
                [
                    x["parcels"][0]["lot"],
                    x["length_m"],
                    x["status"] + (" O19-A" if x["status"] == "same_block" else ""),
                    "MT DNRC",
                    x["right"],
                ]
                for x in walk[0]["parts"]
            ],
        ),
        "Across the connector and onward approach, O19-A covers 1.8205033160965618 m, public parcels 8929.577202475612 m, other recorded blocks 11055.598511569347 m and unresolved records 3915.507133919994 m. The onward approach fails the same-block check. The first unresolved crossings are X8 and X9, where the recorded comparison differs from the public map. X10 is the first confirmed other-owner crossing. The [complete crossing ledger](o19/block/walk.json) lists segment offsets, exact metres, public overlap, class and right for every interval. X43 denotes unresolved records. No continuous right of passage was found. The [historical triple approach](o19/original/roads.json) starts elsewhere.",
        table(
            ["Segment", "TIGER", "Length m", "Winter"],
            [
                [s + 1, v["class"], v["length_m"], v["winter"]]
                for s, v in enumerate(segs)
            ],
        ),
        "The [endpoint approach](o19/approach/roads.json) has 23708.873941649468 m without verified service, including 4961.527840086892 m near a seasonal classification on segment 1. Only the last 14.329422773943365 m has published MDT service. County inventory and maintenance proximity cannot establish all-season rights.",
        "## Pre-report checks · 1 January 2027",
        table(
            ["Check", "Evidence and remaining limits"],
            [
                [
                    "Recorded class and deed limits",
                    "One recorded block. Timber or resource company suggested, legal form unknown. [BLM section comparison](o19/block/patents.json) found no match in the limited GLO archive. Prior GLO 401 respected. [MLRS and USFS project layers](o19/block/title.json) show no mapped acquisition, historic sales or exchange intersection. No patent image established deed terms. Reservations unknown.",
                ],
                [
                    "Easements and rights",
                    "[Lot and route overlays](o19/block/overlay.json) give 0 m² per retained lot, 0 m on each perimeter and 0 m on the descent, cat track and summit route for NCED, MTNHP, MSDI, PAD-US, county cadastral easements and BLM ROW. Unmapped rights and restrictions unknown.",
                ],
                [
                    "Winter and passage",
                    "[USFS and MVUM](o19/block/layers.json) each timed out twice. UTC on 1 January for roads "
                    + ", ".join(v[11:19] for v in codes["USFS"]["times"])
                    + " and MVUM "
                    + ", ".join(v[11:19] for v in codes["MVUM"]["times"])
                    + ". Both static map indexes returned 403. The USFS grant layer was unavailable. BLM ROW coverage was 0 m across all eight segments. No continuous right established.",
                ],
                [
                    "For sale",
                    "[Stevensville and Florence pages](o19/block/pages.json) had no exact parcel tokens and no visible price markers. County listing search returned 429. [Four snapshots](o19/block/listings.json) had no points within 250 m of any of the five lots. Sale status unknown.",
                ],
                [
                    "Resort or club",
                    "[OpenSkiMap](o19/block/ski.json) shows two operating areas and 24 runs within 25 km. Nearest mapped features in the search window include a run at 19013.160177576257 m. Nearest area 19667.385108182287 m. Nearest lift 56230.46996172695 m. [Both reference points](o19/block/operator-check.json) differ in entity and mailing tuple. [Direct control](o19/block/control.json), IRS, subdivision, plats, built and high-value flags are negative. Actual operating bases, parent companies, development LLCs and private club control remain unknown. The [permit layer](o19/block/permit.json) covers Oregon. Local USFS permit-boundary distance in metres is unknown.",
                ],
                [
                    "Avalanche review · unresolved",
                    "[184 m² native D8 sources](o19/block/hazard.json) range from 30.003150939941406° to 41.27516555786133°. Of the 184 cells, 146 face west, 33 southwest and 5 northwest. Mean mapped canopy is 45.73913043478261% on the 2024 request. Source-to-entry drops span 0.1065673828125 to 23.2998046875 m. The highest source drops 0.601806640625 m to its own entry. This does not establish stability or runout.",
                ],
            ],
        ),
        "Survey remains open. [PAD-US widths](o19/basin/upper-boundary.json) of 7.694867581083468 m on 11, 14.544010113868987 m on 14 and 6.0274863683827595 m on 15 required trimming. The separate SMA trim on 14 remains. [N7](o19/block/extra/upper-boundary.json) retains a 4.670358239848291 m wide, 4.666927846209763 m deep overlap under the 5 m rule.",
        "## Connected sets around the return",
        "The [neighbour ring](o19/block/ring.json) adds four same-block parcels to the six. N7 meets 11 along 522.6101447964913 m. The [retained edge lengths](o19/block/edges.json) exclude point contacts. All 75 connected sets of one to five lots containing the route on 15 have [individual fits and screening figures](o19/block/candidates.json). We reproduced the pair first, reused five other native results below, then measured the eleven highest capacity estimates among untested sets. That first round left 58 estimates. The second round measured 12 more. The final round measured seven smaller layouts. Of 75 layouts, 36 now have measurements and 39 remain estimates.",
        table(
            [
                "Replay",
                "Floor / start margin m",
                "Return / supported m",
                "Days / gap m",
                "D8 m²",
            ],
            rows,
        ),
        "## All crossing intervals",
        "Distances start at zero on each segment. Segment 0 is the connector. Each entry uses the DNRC comparison and [state map](o19/block/layers.json). For every interval, no_record_found means no confirmed public passage in these sources. The last highway segment has published service but the cadastral crossing is unresolved.",
        table(
            [
                "Segment · lot",
                "From / to m",
                "Length m",
                "Public map m",
                "Status / right",
            ],
            [
                [
                    str(s["segment"]) + " · " + x["parcels"][0]["lot"],
                    f"{x['start_m']} / {x['end_m']}",
                    x["length_m"],
                    x["public_map_m"],
                    x["status"] + " / " + x["right"],
                ]
                for s in walk
                for x in s["parts"]
            ],
        ),
        "[Metered sources](o19/block/requests.json) · [Disk and scratch](o19/block/disk.json) · [Screening method](o19/block/README.md)",
    ]
    save(D / "results.json", data)
    from snowrecon_publish_onward116 import publish

    pieces.insert(
        2,
        "The preferred small layout is 11 + 14 + 15. It supports 9.015862373340758 days and contains 700290 m² above 35° versus 1091286 m² on five lots. We compare [steep share](o19/block/onward/steep.json) across footprints of different sizes. The triple has 13.694917163439623% steep ground versus 12.317153444829101% on five lots, with the same longest steep section and exposure. No measured one-to-three-lot layout reaches three days with a lower steep share. The five lots remain primary for capacity.",
    )
    index = pieces.index("## Pre-report checks · 1 January 2027")
    pieces[index:index] = publish()
    from snowrecon_publish_front117 import freeze

    pieces[4:4] = freeze()
    return pieces


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
