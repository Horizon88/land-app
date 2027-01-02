"""One site with six native comparisons and the separate Q03 floor audit."""

from snowrecon_o19_114 import (
    D,
    W,
    read,
    save,
    rows,
    shapes,
    b,
    sys,
    sh,
    transform,
    xy,
    patch,
)
from snowrecon_publish_ravalli112 import render, table
from snowrecon_publish_ravalli112 import base, release
import snowrecon_search_gate2 as gate
import re


def close():
    if W.exists():
        assert W.name == "o19_114"
        import shutil

        with patch.object(release, "D", D):
            release.logs()
        total = sum(x["reserved"] for x in read(D / "requests.json").values()) + sum(
            int(p.read_text()) for p in W.rglob("bytes")
        )
        assert (
            total < 2**30
            and not W.is_symlink()
            and W == base.meter.ROOT / ".west/o19_114"
        )
        before = shutil.disk_usage(W).free
        shutil.rmtree(W)
        save(
            D / "disk.json",
            dict(
                metered=total,
                before=before,
                after=shutil.disk_usage(D).free,
                removed=not W.exists(),
            ),
        )


def verified(grid):
    return bool(
        grid
        and not grid["info"]["missing"]
        and grid["tests"]
        and all(
            t["valid"] and t["resolution_m"] == 1 and not t["different"]
            for t in grid["tests"]
        )
    )


def classify(grid, v, route, high):
    if not verified(grid):
        return "historical_unconfirmed"
    if v["fit"]["status"] != "qualified":
        return "unresolved floor"
    if v["best"]["start_m"] < v["fit"]["floor_m"]:
        return "start_below_floor"
    if not route["clear"] or not high["summit"]:
        return "route unresolved"
    t = v["terrain"]
    models = gate.us.capacity(high["ski_ac_above_floor"], high["vert_above_floor_m"])
    assert models["private_tracked"]["days_without_refill"] == t["days"]
    result = gate.us.evaluate(
        dict(
            models=models,
            steep_sustained=t["sustained_m"] >= 100,
            transport=t["peak_reachable"],
            return_15_25_m=t["return_m"],
            road_m=t["road_m"],
            drop=t["relief_m"],
            vert_above_floor_m=high["vert_above_floor_m"],
            ski_ac_above_floor=high["ski_ac_above_floor"],
        )
    )
    missing = [k for k, x in result["gates"].items() if not x["pass"]]
    return (
        "terrain gates met (steep review)"
        if missing == ["steep"]
        else "review: " + ", ".join(missing)
    )


def compare():
    grid = read(D / "basin/native.json")[0]
    slopes = read(D / "summits.json")
    anchor = b.prev.fit(shapes()["15"])
    save(D / "route-fit.json", anchor)
    out = {}
    for i, (_, h) in enumerate(rows, 1):
        v = read(D / f"stop-{i}.json")
        route = read(D / f"route-{i}.json")
        high = slopes[str(i)]
        assert v["best"] == v["longest"] and v["fit"]["stations"] == anchor["stations"]
        label = classify(grid, v, route, high)
        assert verified(grid)
        t = v["terrain"]
        historical = dict(
            floor_m=h["fit"]["floor_m"],
            return_m=h["return_m"],
            road_m=h["road_m"],
            supported_m=h["prior_vertical_m"],
            days=h["prior_days"],
            steep_pct=h["prior_steep_pct"],
            sustained_m=h["prior_longest_steep_m"],
            cat=h["prior_cat_clear"],
            descent=h["prior_descent_clear"],
            D8_m2=h["prior_exposure_m2"],
        )
        native = dict(
            floor_m=v["fit"]["floor_m"],
            return_m=t["return_m"],
            road_m=t["road_m"],
            supported_m=t["vertical_m"],
            days=t["days"],
            steep_pct=t["steep_pct"],
            sustained_m=t["sustained_m"],
            cat=bool(high["summit"] and route["clear"]),
            descent=route["clear"],
            D8_m2=route["exposure"]["area_m2"],
        )
        assert (
            h["travel"] == v["travel"] and high["vert_above_floor_m"] == t["vertical_m"]
        )
        out[i] = dict(
            label=label,
            lots=v["lots"],
            historical=historical,
            native=native,
            delta={k: x - historical[k] for k, x in native.items()},
            travel=v["travel"],
            margin_m=v["best"]["start_m"] - v["fit"]["floor_m"],
            within=v["above_within"],
            stops=v["endpoints"],
        )
    save(D / "comparison.json", out)


def figure():
    route = read(D / "route-1.json")["paths"]
    lines = [
        transform(xy, sh.LineString(points))
        for points in [
            read(D / "approach/site.json")["connector"],
            route["cat"]["polyline"],
            route["descent"]["polyline"],
        ]
    ]
    x, y, X, Y = sh.union_all(lines).buffer(30).bounds
    svg = f'<figure><svg role="img" aria-label="MT-O19 return detail, north up" viewBox="0 0 {X-x} {Y-y}" style="width:100%;background:#e0ebe3">'
    for line, color, width, dash in zip(
        lines, ["#795181", "#006b61", "#ea8028"], [5, 11, 6], ["10 6", "none", "6 4"]
    ):
        pts = " ".join(f"{a-x:.2f},{Y-c:.2f}" for a, c in line.coords)
        svg += f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash}"/>'
    return (
        svg
        + '<path d="M20 20h100" stroke="#193a34" stroke-width="3"/><text x="125" y="26" font-size="20">100 m</text></svg><figcaption>North up · teal ascent and orange descent on 15. Purple shows the gap west to a mapped road. No right of passage established.</figcaption></figure>'
    )


def build():
    import snowrecon_maps117 as maps
    from snowrecon_dossiers import install
    data = read(D / "comparison.json")
    pair = data["1"]
    fit = read(D / "floor.json")
    p = read(D / "stop-1.json")["best"]
    pieces = [
        "# MT-O19 · "
        + pair["label"]
        + "; open: boundary survey, legal access, winter service, avalanche review, permit boundary, indirect control, deed limits and sale",
        "Ravalli County · Montana · O19-A · 1 January 2027",
        "Frozen after free public checks. The primary layout 10 + 11 + 14 + 15 + N7 supports 11.299598532890144 modeled days. The 172.4990234375 m return and gap of 179.29998685675005 m to a mapped route are unchanged. The straight connector reaches public land. The onward approach crosses other ownership. Passage and winter service remain unknown.",
        maps.links("mt-o19-native") + " · Peak photo: n/a, not reported. · " + f"[Base pin](https://www.google.com/maps?q={p['bottom'][1]},{p['bottom'][0]}) · [Return head](https://www.google.com/maps?q={p['head'][1]},{p['head'][0]}) · [Ravalli Q03 audit](#floor) · [Block sources](o19/block/requests.json) · [Pair sources](o19/requests.json)",
        "## The smallest block and the higher-capacity triple",
        "Both short tracks are on 15. It has 12.617233908728773% below 15°, versus 5.613274587833997% on 14. Lot 14 adds the summit. As at Sweet Grass the two roles are judged together. The [prior neighbour checks](mt-o19-survey.md) found a shared edge of 808.0937028010154 m. The point contact of 14 with 10 cannot connect them by itself.",
        "The [six retained footprints](o19/basin/retained.json) are connected. All six lots matched one recorded block in memory. The [source measurements](o19/basin/upper-boundary.json) reproduce #703. On 14, PAD-US depth / width are 14.543943302286731 / 14.544010113868987 m and SMA 14.183717168605307 / 14.231906396317072 m. On 15, PAD-US reaches 6.027028977097258 / 6.0274863683827595 m. Each oversized part alone was trimmed. The smaller state overlaps and SMA on 15 remain. The survey question stays open.",
        "Each [footprint fit](o19/basin/fits.json) and [15 alone](o19/route-fit.json) use the same eight stations, r² 0.4661805576253947. The start at 1997.697509765625 m clears the 1907.3879356581638 m floor by 90.30957410746123 m. The [USGS 2019 windows](o19/basin/native.json) matched every tested 1 m centre sample. The stop search uses the standard 3 m analysis grid derived from those samples. D8 uses native cells.",
        "The pair supports 6.011474827264323 modeled private days for four people without refill. Adding 11 raises capacity to 9.015862373340758 days without lengthening the return. Its earlier cat clearance was negative. The new [summit tracks](o19/summits.json) exclude sustained steep cells before routing. The triple now has a 3556.7396077558983 m ascent peaking at 24.994779882572892°. The [short loop](o19/route-1.json) peaks at 24.81593183689832° in both directions. No sustained section over 35° on either track. The steep share remains a warning.",
        "The D8 screen finds 184 m² of potential source terrain in the 30–50° band draining within 50 m of the descent. Maximum slope 41.27516555786133°, drop 0.601806640625 m from the highest source, maximum entry drop 23.2998046875 m. Avalanche review remains unresolved. This calculation does not model runout.",
        "## Historical and native measurements",
        "Each table shows [historical figures and native changes](o19/comparison.json). A positive clearance change of 1 means a previously missing route was found. Steep share changes are percentage points. Tiny gap changes reflect projection precision.",
    ]
    trips = []
    for i, row in data.items():
        pieces.append(
            f"[{' + '.join(row['lots'])}](o19/stop-{i}.json) · {row['label']} · {row['within']} qualifying stops of {row['stops']} · [tracks](o19/route-{i}.json)"
        )
        pieces.append(
            table(
                ["Measure", "Historical", "Native", "Change"],
                [
                    [name, row["historical"][k], row["native"][k], row["delta"][k]]
                    for k, name in zip(
                        row["native"],
                        [
                            "Floor m",
                            "Return m",
                            "Gap m",
                            "Supported m",
                            "Days",
                            "Over 35° %",
                            "Sustained m",
                            "Cat clear",
                            "Descent clear",
                            "D8 m²",
                        ],
                    )
                ],
            )
        )
        trips.append(
            [
                " + ".join(row["lots"]),
                " / ".join(
                    str(row["travel"][k])
                    for k in ("strip", "public", "airline", "major")
                ),
                " / ".join(
                    str(row["travel"][k]) for k in ("town", "city50k", "city100k")
                ),
            ]
        )
    pieces.extend(
        [
            "## Earlier pair checks · 1 January 2027",
            table(
                ["Pair check", "Finding"],
                [
                    [
                        "[Cadastral class](o19/class.json)",
                        "Timber or resource company suggested. Legal form and beneficial control unknown.",
                    ],
                    [
                        "[Operating screen](o19/control.json)",
                        "No direct entity, reference mailing, IRS, resort polygon, subdivision, built or high-value flag. [OpenSkiMap](o19/ski.json) has one area and 18 runs within 25 km. Nearest run 21540.246815239065 m. Nearest lift 56230.46996172695 m.",
                    ],
                    [
                        "[Point comparison](o19/operator-check.json)",
                        "No entity or mailing match to the operating point parcel at 22171.985790400253 m. Actual base, affiliate and club control unknown. [Permit search](o19/permits.json) did not establish a boundary distance.",
                    ],
                    [
                        "[Land and reservations](o19/title.json)",
                        "No mapped federal exchange, acquisition, historic patent or right-of-way intersection found. Title, deed limits and reservations unknown.",
                    ],
                    [
                        "Easement maps",
                        "NCED, Montana conservation and PAD-US easement layers each intersect zero square metres. Unmapped restrictions unknown.",
                    ],
                    [
                        "[Sale snapshots](o19/listings.json)",
                        "No point within 250 m of either lot in four snapshots. Current availability unknown.",
                    ],
                    [
                        "[Crossing rights](o19/crossing.json)",
                        "The gap starts on 15 for 1.820503316096562 m. Public parcels outside O19-A account for two crossings of 173.8147806646506 and 3.664702875437441 m. No public right found on any of the three. Winter passage unknown.",
                    ],
                ],
            ),
            "## Two distinct winter approaches",
            "The [historical triple](o19/original/roads.json) started the approach on a different road. Its 16241.50146694703 m without confirmed winter service replays at 16241.501455927595 m. The straight [separation from the stop](o19/original/site.json) is 2152.980106283864 m. That point cannot stand in for the pair’s nearest road.",
            "From the [actual stop connector](o19/approach/site.json), 177.47948354008807 m lies outside the pair on public parcels. Beyond the connector, the [TIGER approach](o19/approach/roads.json) has 23708.873941649468 m without confirmed service before MDT coverage. The first segment has 4961.527840086892 m near a seasonal classification. County maintenance proximity does not establish winter service. USFS roads and MVUM timed out for [both the original](o19/original/rights.json) and [the new approach](o19/approach/rights.json).",
            table(
                ["Approach", "TIGER", "Metres", "Winter"],
                [
                    [name, s["class"], s["length_m"], s["winter"]]
                    for name in ["original", "approach"]
                    for s in read(D / name / "roads.json")["segments"]
                ],
            ),
            "## Getting there · straight-line km",
            "All seven fields reproduced for every layout.",
            table(
                ["Lots", "Strip / public / airline / major", "Town / 50k / 100k"], trips
            ),
            "## Ravalli Q03 · start_below_floor",
            "Separate site · [Corrected route card](ravalli-113.html). Both tracks stay on Q03. The six-station route floor governs. The start at 1563.4564208984375 m is 44.985198910878125 m below that floor. No discretion. Adding Q04 changes the fit without changing either track.",
            table(
                ["Footprint", "Centre lat / lon", "n / r²", "Floor / start margin m"],
                [
                    [
                        title,
                        f"{fit[k]['lat']} / {fit[k]['lon']}",
                        f"{fit[k]['n']} / {fit[k]['r2']}",
                        f"{fit[k]['floor_m']} / {fit[margin]}",
                    ]
                    for title, k, margin in [
                        ("Q03 · governing", "route", "margin_m"),
                        ("Q03 + Q04 + Q10 · sensitivity", "full", "sensitivity_m"),
                    ]
                ],
            ),
            "The [pinned GHCN cache and hashes](o19/floor.json) reproduce the seven stations at the retained trio centroid. All qualifying SNTL records within 60 km were included automatically. Station 638 failed the annual data requirement. Omitting 735 reproduces the route floor. These omissions are diagnostics only. The table shows first and last valid snow depths and the fit after omitting each station. Omitting 727 puts r² below 0.4, so no floor qualifies.",
            table(
                ["Station / GHCN", "km", "SNWD span", "Omit r² / floor m"],
                [
                    [
                        s["id"] + " / " + s["ghcn"],
                        s["km"],
                        s["first"] + " to " + s["last"],
                        str(s["r2"]) + " / " + str(s["floor_m"] or "unqualified"),
                    ]
                    for s in fit["stations"]
                ],
            ),
            "## Q04 and Q10 · same-day evidence from #709",
            table(
                ["Check", "Q04", "Q10"],
                [
                    [
                        "[Recorded class](ravalli/alternative/control.json)",
                        "One private ranch entity, Q6",
                        "Same Q6 block",
                    ],
                    [
                        "[Exchange and title](ravalli/alternative/primary/title.json)",
                        "No mapped exchange. Patent signals, terms unknown.",
                        "No mapped exchange. Patent signals, terms unknown.",
                    ],
                    [
                        "[Easements](ravalli/alternative/plats.json)",
                        "County, MSDI, PAD-US and NCED zero.",
                        "County, MSDI, PAD-US and NCED zero.",
                    ],
                    [
                        "[Connector](ravalli/alternative/crossings.json)",
                        "0 m. Q03 carries 573.5757974996702 m.",
                        "387.6032246367882 m. No public right found on either crossing.",
                    ],
                    [
                        "[Sale · 1 January 2027](ravalli/alternative/primary/listings.json)",
                        "No listing hit, unknown.",
                        "No listing hit, unknown.",
                    ],
                ],
            ),
            "The 961.1790221366665 m straight connector has no confirmed winter service. The [inventory](ravalli/alternative/rights.json) shows private ranch road proximity along 77.69746585264016 m. The next [local segment](ravalli/alternative/roads.json) spans 9034.027297169716 m with service unknown. Only the final 27.939409176273404 m has published MDT service.",
        ]
    )
    from snowrecon_publish_block115 import blocks as block_sections

    additions = block_sections()
    pieces[4:4] = additions
    note = D.parent / "mt-o19-native.md"
    note.write_text("\n\n".join(pieces) + "\n")
    html = (D.parent / "mt96-template.html.in").read_text()
    html = (
        re.sub("<figure>.*?</figure>", "", html)
        .replace("Gallatin 96 · Short return and access", "MT-O19 · Native lidar")
        .replace("MT96 &nbsp; · &nbsp; 04 + 09", "MT-O19 &nbsp; · &nbsp; RAVALLI")
        .replace("mt96:04+09", "mt-o19:14+15")
        .replace(
            "</style>",
            "table{table-layout:fixed}tr:nth-child(even){background:#eef2ec}summary{cursor:pointer;padding:12px 0;color:#116456;font-weight:650}details{margin-top:1.2em}table:has(th:nth-child(2):last-child) th:first-child{width:27%}</style>",
        )
    )
    blocks = list(map(render, pieces))
    start = pieces.index("## All crossing intervals")
    blocks[start : start + 3] = [
        "<details><summary>All crossing intervals · 100 records</summary>"
        + "".join(blocks[start + 1 : start + 3])
        + "</details>"
    ]
    note.with_suffix(".html").write_text(
        html.replace("<!--intro-->", "\n".join(blocks[:4]))
        .replace("<!--body-->", figure() + "\n".join(blocks[4:]))
        .replace("<h2>Ravalli Q03", '<h2 id="floor">Ravalli Q03')
    )
    install(note.with_suffix(".html"))

if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
