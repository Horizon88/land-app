"""Assemble one Ravalli card from frozen stops and the read-only rank comparisons."""

import json, subprocess, re, shutil, sys
from snowrecon_ravalli113 import (
    D,
    R,
    W,
    read,
    save,
    keys,
    labels,
    polys,
    sh,
    transform,
    xy,
    edge,
    prior,
    patch,
    base,
)
from snowrecon_publish_ravalli112 import render, table, release


def close():
    assert W == base.meter.ROOT / ".west/ravalli113" and not W.is_symlink()
    with patch.object(release, "D", D):
        release.logs()
    total = sum(x["reserved"] for x in read(D / "requests.json").values()) + sum(
        int(p.read_text()) for p in W.rglob("bytes")
    )
    assert total < 2**30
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


def evidence():
    source = json.loads(
        subprocess.check_output(
            ["git", "show", "ed9ecff1:docs/snowrecon_us/queue112/stops.json"]
        )
    )
    save(
        D / "variants.json",
        {
            k: dict(
                terrain=v["terrain"],
                overlay=v["routes"]["overlay"],
                **{
                    j: v["sweep"][j]
                    for j in ["travel", "lots", "fit", "endpoints", "within"]
                },
            )
            for k, v in source.items()
            if k in ("plus70", "plus56")
        },
    )
    graph = {**read(prior / "outer.json"), **read(prior / "neighbours.json")}
    names = dict(labels)
    nordic = transform(xy, sh.Point(read(R / "como.json")["point"]))
    gap = transform(xy, sh.LineString(read(D / "site.json")["connector"]))
    result = {}
    for k in keys:
        if labels[k] not in ["Q01", "Q03", "Q04", "Q10"]:
            continue
        p = transform(xy, transform(edge.ll, polys[k]))
        adj = {}
        for j, v in graph[k].items():
            names.setdefault(j, "X" + str(len(names) + 1))
            adj[names[j]] = {
                a: v[a]
                for a in ["shared_m", "status", "gap_m", "block", "connected"]
                if a in v
            }
        result[labels[k]] = dict(
            block=read(R / "flags.json")[k]["block"],
            neighbours=adj,
            nordic_m=p.distance(nordic),
            connector_m=p.intersection(gap).length,
            rights="no_record_found",
        )
    print(
        [
            (k, v["nordic_m"], v["connector_m"], len(v["neighbours"]))
            for k, v in result.items()
        ]
    )
    save(D / "crossings.json", result)


def validate(i, row):
    v = read(D / f"stop-{i}.json")
    assert row["lots"] == v["lots"] and 1 <= len(v["lots"]) <= 5
    assert (
        read(D / "basin/native.json")[0]["info"]["sha256"]
        == read(R / "basin/native.json")[0]["info"]["sha256"]
    )
    assert (
        row.get("sensitivity", row)["terrain"] == v["terrain"]
        and row["floor_m"] == v["route_floor_m"]
    )
    assert v["longest"]["drop_m"] == v["terrain"]["return_m"]
    return v


def figure():
    tracks = read(D / "route-8.json")["paths"]
    lines = [
        transform(xy, sh.LineString(c))
        for c in [
            read(D / "site.json")["connector"],
            tracks["cat"]["polyline"],
            tracks["descent"]["polyline"],
        ]
    ]
    frame = sh.union_all(lines).envelope.buffer(85).envelope
    x, y, X, Y = frame.bounds

    def path(line):
        return "M" + " ".join(f"{a-x:.2f},{Y-b:.2f}" for a, b in line.coords)

    svg = f'<figure><svg role="img" aria-label="North up. Return and cat route on Q03, connector into Q10." viewBox="0 0 {X-x} {Y-y}" style="display:block;width:100%;max-height:460px">'
    for name, color in [("Q03", "#cae5dd"), ("Q10", "#d8ddb7"), ("Q04", "#ecd4ad")]:
        p = sh.geometry.shape(read(D / "basin/retained.json")[name])
        for g in sh.get_parts(transform(xy, transform(edge.ll, p)).intersection(frame)):
            if g.geom_type == "Polygon":
                svg += f'<path d="{path(g.exterior)}Z" fill="{color}" stroke="#59766c" stroke-width="2"/>'
    for line, color, width, dash in zip(
        lines, ["#594364", "#006b61", "#cf511c"], [6, 14, 7], ["16 10", "none", "9 6"]
    ):
        svg += f'<path d="{path(line)}" stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash}" fill="none"/>'
    return (
        svg
        + '<path d="M25 40h100" stroke="#163831" stroke-width="5"/><text x="25" y="76" font-size="26">100 m</text></svg><figcaption>Alternative · north up, route detail. Teal cat track and orange descent overlap on Q03. Purple shows the straight gap north into Q10, not a surveyed road. The wider block extends beyond this view.</figcaption></figure>'
    )


def build():
    rows = read(D / "evaluation.json")
    stops = {i: validate(i, row) for i, row in rows.items()}
    chosen = rows["8"]
    assert chosen["label"] == "start_below_floor" and chosen["margin_m"] == -2.0390625
    versions = read(D / "variants.json")
    path = "ravalli/alternative/"
    pieces = [
        "# terrain gates met (steep review; easement-dependent) / alternative: start_below_floor by 44.985198910878125 m, 2.0390625 m under 150 m; open: easement terms, floor sensitivity, legal access, winter service, avalanche review, indirect control, title and sale",
        "Ravalli County · Montana · Q6 · 1 January 2027",
        "Two lots give the full 163.6060791015625 m return, but both tracks cross a conservation easement. Three lots allow a separate 147.9609375 m return outside it. Both tracks stay on Q03. The six-station route floor governs, so there is no discretion.",
        "[Base pin](https://www.google.com/maps?q=46.05909826386282,-114.11510856518763) · [Alternative stop](https://www.google.com/maps?q=46.0415867201872,-114.13707533712152) · [Alternative start](https://www.google.com/maps?q=46.04314694568244,-114.13253551095278)",
        "## One site, two routes",
        "The original two lots suffice for the smaller loop. Adding lots raises modeled private capacity without changing either track. Before M38, ranks 70 and 56 returned 144.5655517578125 m. M labels follow [the #706 comparison](ravalli/alternative/variants.json) at ed9ecff1. Q labels index the [15 retained lots](ravalli/alternative/basin/retained.json) in cadastral sort order.",
    ]
    layouts = []
    travel = []
    for label, s in [
        ("51 · two", read(R / "stop-100.json")),
        ("70 + M38", versions["plus70"]),
        ("56 + M38", versions["plus56"]),
        ("51 · five", read(R / "stop-105.json")),
        ("Alternative", stops["8"]),
    ]:
        t = s["terrain"]
        lots = " + ".join(labels.get(k, k) for k in s["lots"])
        layouts.append(
            [
                label + " · " + lots,
                f"{t['return_m']} / {t['road_m']}",
                (
                    "Sensitivity only"
                    if s is stops["8"]
                    else f"{t['days']} / {t['vertical_m']}"
                ),
                f"{t['steep_pct']} / {t['sustained_m']}",
            ]
        )
        travel.append(
            [
                label,
                " / ".join(
                    str(s["travel"][k]) for k in ["strip", "public", "airline", "major"]
                ),
                " / ".join(
                    str(s["travel"][k]) for k in ["town", "city50k", "city100k"]
                ),
            ]
        )
    pieces.extend(
        [
            table(
                [
                    "Layout",
                    "Return / gap (m)",
                    "Days / supported m",
                    "Over 35° (%) / longest m",
                ],
                layouts,
            ),
            "Each original layout has 45 stops meeting both limits. The common descent crosses 142.48215089948712 m of easement and the cat track crosses 138.76176804651283 m. The two-lot slope screen finds 14,537 m² of potential source terrain. The best avoiding stop inside the five lots gives 144.5655517578125 m, short by 5.4344482421875 m. [Original site checks and route](ravalli-163.html).",
            "## Alternative · Q03 + Q04 + Q10",
            "Both [tracks](ravalli/alternative/route-8.json) lie entirely on Q03. It has 27.29282768073029% below 15° for potential staging, versus 11.12% on the original lower lot. Like the [Sweet Grass trio](mt96/benchmark.json), the block combines a gentler base with high terrain. In the seven-station sensitivity only, Q10 adds the high point and 233.34778935398091 skiable acres above the floor. Q04 adds 51.746832143802024 acres. Q01 adds zero in the competing trio. The chosen trio supports more days but has more steep ground. Capacity models connected terrain for four people without refill, not six days on one line.",
            "The [neighbour checks](ravalli/alternative/crossings.json) show Q03 shares 834.099733921243 m with Q10, which shares 1074.3331055824478 m with Q04. All are Q6. Point contacts do not connect. The [retained edges](ravalli/alternative/edges.json) use #668 width and depth per source per lot, retaining overlaps up to 5 m and trimming only larger parts. Conservation areas were overlaid separately, never clipped.",
            "The [144 connected footprints](ravalli/alternative/choices.json) include every one-to-five-lot combination around this path in the 15-lot search. Of these, 76 clear only the lower diagnostic floor. We replayed the solo control and all such sets through three lots. Larger sets cannot improve the union ceiling on this route. Other neighbours outside that search are shown separately in the [additional pair checks](ravalli/alternative/pairs/checks.json).",
            "The result depends on station selection. Q03 alone and Q03 + Q10 fit six stations (r² 0.5660574679814926). The start at 1563.4564208984375 m falls 44.985198910878125 m below that floor. Adding Q04 brings in station 735 (seven stations, r² 0.4529313103559222). The start clears the new floor by 38.56458348510114 m. The line itself does not improve. The governing floor is 1608.4416198093156 m. Both Q01 and Q04 change the fit without carrying either track. The lower floor of 1524.8918374133364 m is a sensitivity only, a drop of 83.54978239597926 m.",
            "The [2019 native 1 m grid](ravalli/alternative/basin/native.json) matches #704 in both source windows. Each replay gives 147.9609375 m of 15–25° return, a mapped gap of 961.1790221366665 m and 0 m on the easement for both tracks. The [route evaluation](ravalli/alternative/evaluation.json) rules out M1 review. Supported metres and days for rows 1, 5, 6 and 8 below are seven-station sensitivities only. Road and capacity limits remain strict.",
            table(
                [
                    "Replay · lots",
                    "Route R0 / start margin m",
                    "Supported m / days",
                    "Over 35° % / sustained m",
                    "Result",
                ],
                [
                    [
                        f"[{i}]({path}stop-{i}.json) " + " + ".join(v["lots"]),
                        f"{v['floor_m']} / {v['start_margin_m']}",
                        f"{stops[i]['terrain']['vertical_m']} / {stops[i]['terrain']['days']}",
                        f"{stops[i]['terrain']['steep_pct']} / {stops[i]['terrain']['sustained_m']}",
                        v["label"],
                    ]
                    for i, v in rows.items()
                ],
            ),
            "The 422.04372260139553 m cat route peaks at 24.924320831207638°. The 427.3158005400376 m descent peaks at 24.919562556914524°. Neither has a sustained section over 35°. The block has 546.5887451171875 m of relief. D8 flow within 50 m identifies 1,354 m² of 30–50° terrain above the return, reaching 46.46807098388672° with 9.590576171875 m drop. This screen cannot establish runout or stability. Avalanche review: unresolved.",
        ]
    )
    pieces.extend(
        [
            "## Easement terms · terms_unknown (sources)",
            table(
                ["Free source", "Result for the original route and the alternative"],
                [
                    [
                        "[NCED and state cadastral](ravalli/alternative/plats.json)",
                        "NCED returns no feature, so purpose, access, area, year and holder are unknown there. MSDI shows 2528010.976423928 m² on the original five lots and zero on all four alternative lots checked.",
                    ],
                    [
                        "[Montana conservation layer](ravalli/extended.json)",
                        "Nonprofit holder. Mapped conservation status alone cannot establish permission to ski, clear trees, run machinery or build a road.",
                    ],
                    [
                        "[Montana Managed Areas](ravalli/alternative/managed.json)",
                        "Federal ranger district and national forest administrative polygons cover parts of Q04 and Q10. These are neither deed terms nor evidence of fee ownership. MTNHP index redirected.",
                    ],
                    [
                        "[FWP Habitat Montana](https://fwp.mt.gov/conservation/landowner-programs/habitat-montana)",
                        "Program overview only. No site terms established. The nonprofit public conservation page returned 403.",
                    ],
                    [
                        "[County planning and plats](ravalli/alternative/plats.json)",
                        "No subdivision or amended plat in the search area. Planning page 404. County easement area 2528121.222596344 m² on the original five, zero on the alternative. [County instrument](ravalli/attachment.json) previously returned 403. Neither denial was retried.",
                    ],
                ],
            ),
            "## Control, title and access",
            "The [four-lot screen](ravalli/alternative/control.json) found one private ranch entity across the alternatives. No direct operating, entity, mailing, IRS, subdivision, built-on or high-value flag. The same Q10 identity was compared with the [exempt Nordic parcel](ravalli/como.json). The Lake Como point is 5700.826765994695 m from the chosen trio and 5726.408948791497 m from the other trio. No operating lift or run was mapped within 25 km of the original site. USFS ski permit boundary distance in metres is unknown. No applicable geometry surfaced and the previous permit page returned 403. Trail base, indirect club control, parents, affiliates and unrecorded development links remain unresolved.",
            "The [land screen](ravalli/alternative/primary/title.json) found historic patent signals but no mapped exchange, acquisition or right of way. Deed restrictions, reservations and legal access are unknown. [Listing snapshots](ravalli/alternative/primary/listings.json) and the [Darby index check](ravalli/alternative/sale.json) on 1 January 2027 yielded no confirming match. Sale status unknown.",
            table(
                [
                    "Alternative crossing",
                    "Mapped evidence",
                    "Public passage and winter service",
                ],
                [
                    [
                        "Q03 · Q6",
                        "573.5757974996702 m of straight gap",
                        "no_record_found · winter unknown",
                    ],
                    [
                        "Q10 · Q6",
                        "387.6032246367882 m of straight gap",
                        "no_record_found · winter unknown",
                    ],
                    [
                        "Local approach",
                        "9034.027297169716 m, including 1655.0734208478098 m near private ranch roads",
                        "Continuous right unknown. County maintenance proximity covers only 833.014825456286 m. Winter unknown.",
                    ],
                    [
                        "Highway",
                        "27.939409176273404 m",
                        "MDT published service on this segment only. No extension of rights to the private gap.",
                    ],
                ],
            ),
            "The road margin is 38.8209778633335 m. The [county inventory](ravalli/alternative/rights.json) shows private ranch road proximity along 77.69746585264016 m. Proximity confers no right. Grade, construction and passage are unresolved. USFS and MVUM layers were unavailable. [Approach segments](ravalli/alternative/roads.json) · [Source log](ravalli/alternative/requests.json).",
            "## Getting there · straight-line kilometres",
            table(
                ["Layout", "Airstrip / public / airline / major", "Town / 50k / 100k"],
                travel,
            ),
            "The [paired extensions](ravalli/alternative/pairs/checks.json) outside the original search, X17 and X20, both leave the Q03 start 44.985198910878125 m below their own floors. The [second three-lot replay](ravalli/alternative/stop-6.json) retains all seven travel fields and its own snow fit.",
        ]
    )
    note = R.parent / "ravalli-113.md"
    note.write_text("\n\n".join(pieces) + "\n")
    template = (R.parent / "mt96-template.html.in").read_text()
    template = (
        re.sub("<figure>.*?</figure>", "", template)
        .replace("Gallatin 96 · Short return and access", "Ravalli · Two returns")
        .replace("MT96 &nbsp; · &nbsp; 04 + 09", "RAVALLI &nbsp; · &nbsp; Q6")
        .replace("mt96:04+09", "ravalli:163")
        .replace(
            "</style>",
            "table{table-layout:fixed}tr:nth-child(even){background:#eef2ec}</style>",
        )
    )
    blocks = list(map(render, pieces))
    note.with_suffix(".html").write_text(
        template.replace("<!--intro-->", "\n".join(blocks[:4])).replace(
            "<!--body-->", "\n".join(blocks[4:10] + [figure()] + blocks[10:])
        )
    )
    from snowrecon_dossiers import install

    install(note.with_suffix(".html"))


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
