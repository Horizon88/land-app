"""Build a static mobile report from the anonymous ledgers."""

from pathlib import Path
import json
from html import escape

D = Path(__file__).resolve().parent
P = Path("docs/snowrecon_us/report-ready/carbon-172")


def read(k):
    return json.loads((D / (k + ".json")).read_text())


def table(headers, rows):
    return (
        '<div class="scroll"><table><thead><tr>'
        + "".join("<th>" + escape(x) + "</th>" for x in headers.split("|"))
        + "</tr></thead><tbody>"
        + "".join(
            "<tr>" + "".join("<td>" + escape(str(x)) + "</td>" for x in row) + "</tr>"
            for row in rows
        )
        + "</tbody></table></div>"
    )


def verdict(match, terms):
    if match:
        return "ruled_out (resort or club land)"
    if terms == "terms_published_restricts":
        return "ruled_out (easement restricts use)"
    return "report_ready_with_stated_unknowns"


def road_status(documented):
    return "public_right_found" if documented else "no_record_found"


def photo_status(found, complete):
    return "verified" if found else "no photo found" if complete else "unknown"


def build():
    n = read("native")
    a = read("access")
    segments = read("exposure")["segments"]
    pages = read("pages")
    original = json.load(open("docs/snowrecon_us/carbon116/carbon.json"))
    areas = read("operating")["areas"]
    assert not any(x["entity"] or x["mail"] for x in areas)
    assert not read("permits")["features"]
    h = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Carbon · Wyoming | 172.34 m</title><style>
body{font:17px/1.52 system-ui;color:#172f35;background:#f7f8f4;margin:30px auto;padding:0 16px 4rem;max-width:960px;overflow-wrap:anywhere}h1,h2{line-height:1.17}h1{font-size:1.7rem}h2{margin-top:2em;border-top:1px solid #adc4bf;padding-top:.7em}a{color:#065f58}nav a{display:inline-block;padding:.7em;background:#07574f;color:white;margin:.2em;border-radius:6px}table{border-collapse:collapse;background:white;font-size:.92rem;font-variant-numeric:tabular-nums}td,th{padding:8px;border-bottom:1px solid #cbdad8;text-align:left;white-space:nowrap}th{background:#d9ebe5}.scroll{overflow:auto}summary{cursor:pointer;padding:.6em 0;color:#07574f}aside{padding:12px;background:#ffedc9}</style>
<main><b>CARBON COUNTY · WYOMING / 2 JAN 2027</b>
<h1>terrain and capacity met on 1 m lidar (steep-avoided); open: easement terms, lawful winter access, title, corporate ties, subdivision, sale and avalanche exposure</h1>
<nav><a class="plot-open" href="../../../index.html?plot=D-us-discretion-wy-7f02d6365d694e37#snowrecon-dossier-us-discretion-wy">Open on map · A</a>
<a class="plot-open" href="../../../index.html?plot=D-us-discretion-wy-24f2685a79b9fb06#snowrecon-dossier-us-discretion-wy">Open on map · A+B</a></nav>
<p><b>A alone is primary.</b> The 172.336669921875 m return and the entire link to the mapped track are under a perpetual conservation easement. No published instrument established whether commercial recreation or grooming is allowed. Winter passage is unverified.</p>
<aside><b>B offers a second descent outside mapped easements.</b> Discretion review — 2.734619140625 m under 150 m. The 147.265380859375 m return runs 417.073159852918 m entirely on B. The straight 437.9801862556429 m track connection stays on B with zero mapped easement overlap. A straight connection does not establish a usable road or a right. Separate cat route, capacity, hazards and legal access remain unknown.</aside>
<h2>Native replay and lot roles</h2>
<p>All four selected routes use A. Each starts at 2678.309814453125 m, 139.81109144875154 m above 2538.4987230043735 m (six stations, r² 0.8006402793054568). Each avoids sustained slopes over 35° on both cat and descent paths. The longest steep section refers to the footprint. Native 1 m elevations feed the pinned 3 m routing grid.</p>"""
    h += table(
        "Layout|Return m|Days|Over 35° %|Longest m|Track m|D8 m²",
        [
            [
                r["layout"],
                *[
                    r["terrain"][i]
                    for i in ["return_m", "days", "steep_pct", "sustained_m", "road_m"]
                ],
                r["routes"]["exposure"]["area_m2"],
            ]
            for r in n
        ],
    )
    h += table(
        "Remove|Remaining|Role on primary route|Floor treatment",
        [
            [
                "B",
                "A · 7.357668670381147 days",
                "Surplus for capacity and road",
                "centroid_only",
            ],
            ["A", "B · 147.265380859375 m", "A carries entire route", "A required"],
            ["N1", "A or A+B", "No improvement to selected stop", "Exclude N1"],
            ["N2", "A or A+B", "No supported extension", "Exclude N2"],
        ],
    )
    h += "<p>B matters only for its own second route. Its start at 2752.3369140625 m clears its own six-station floor of 2538.1310525100625 m by 214.20586155243745 m. No station from B is needed for A. Other outside stops on B are retained below.</p>"
    h += table(
        "B return m|Short m|Track m|County m|CE on route / link m",
        [
            [
                r["drop_m"],
                150 - r["drop_m"],
                r["road_m"],
                r["county_m"],
                str(r["covered_m"]) + " / " + str(r["gap_covered_m"]),
            ]
            for r in read("avoidance")["A+B"]["outside"]["alternatives"]
        ],
    )
    h += "<h2>Connected neighbours</h2><p>9 directed contacts around A and B, 34 through N1 and N2. Public classification uses agency text. Each lot retains permitted slivers. Only N2 needed trimming, at fee depth / width 37.15234625442339 / 36.36061145297357 m and surface-management depth / width 46.75243611913297 / 45.633308128091585 m. Conservation stays in the primary footprint. Each fitted polygon contains A and all requested lots.</p>"
    h += table(
        "Connected part|n|Sixth km|r²|Floor m|County edge gap m",
        [
            [
                r["requested"],
                r["n"],
                r["sixth_km"],
                r["r2"],
                r["floor"] or "No floor",
                r["county_m"],
            ]
            for r in read("extensions")
            if "n" in r
        ],
    )
    h += "<p>N2 combinations lack a sixth station inside 60 km. Descent and connection unknown. The nearest footprint edge is on A in every case. A parcel edge is not a return stop.</p>"
    h += table(
        "Layout|Best outside m|Stops ≥145 m, full|Closest county line from those stops m",
        [
            [
                k,
                v["outside"]["max_return_m"],
                v["full"]["ends_145"],
                v["full"]["county_min_m"],
            ]
            for k, v in read("avoidance").items()
        ],
    )
    h += "<p>N1 brings stops closer to county linework but none outside the easement. Its longest return, 234.4580078125 m, is 1594.9275455761813 m from the mapped track. Road review, 594.9275455761813 m beyond the limit. N1 alone adds no outside route to A. The outside-only diagnostic excludes every cell touching any mapped easement without changing the floor.</p>"
    h += (
        "<details><summary>34 contacts · improved and high-value flags</summary>"
        + table(
            "From|To|Class|Edge m|Gap m|Overlap m²|Improved|High",
            [
                [
                    r[k]
                    for k in [
                        "anchor",
                        "lot",
                        "group",
                        "edge_m",
                        "gap_m",
                        "overlap_m2",
                        "improved",
                        "high",
                    ]
                ]
                for r in read("contacts")
            ],
        )
        + "<p>Anonymous contact labels follow query order. N12 and N13 swapped order from the prior survey. Both are point contacts. N18 is improved and touches N2 only.</p></details>"
    )
    h += (
        "<details><summary>Disconnected remnants · excluded before fitting</summary>"
        + table(
            "Requested|Members|m²|Reason",
            [
                [r["requested"], "+".join(r["present"]), r["m2"], r["reason"]]
                for r in read("extensions")
                if "reason" in r
            ],
        )
        + "</details>"
    )
    h += """<h2>Operating land and development</h2>
<p>No direct match found. OpenSkiMap has zero triggers within 25 km across seven operating areas and 109 linked runs or lifts screened within 100 km. Nearest 30548.642533557773 m from A, Snowy Range 44610.355613067295 m. Three usable county intersections gave zero entity and zero full-mailing matches. Snowy Range lacks a usable tuple. The prior state screen found no match. No local permit distance established. The available ski boundary service covers Oregon, and EDW timed out twice. SOS returned 503. Parent and developer ties remain unknown.</p>
<p>County RAM agricultural classification on both, 2025 assessments $61,116 and $96,915 respectively. Neither has a positive improvement, mapped building area or high-value flag. Physical condition and subdivision unknown. Planning and plat pages unavailable.</p>
<h2>Rights and availability</h2>
<p>One ranch entity group in each of county and state records. The two sources disagree on entity text, so current title is unknown. GLO returned 401. Zero patent documents readable, reservations unknown for both lots. MLRS returned a shell. Prior overlap was 0 m² per lot. Exchange inventory unavailable, deed restrictions and swap history unknown. The state land pages do not establish permission over the older 312.7524492248758 m state-board crossing.</p>
<p><b>terms_unknown</b> · 2 January 2027. NCED reports 21,081 acres (GIS 20565.6593834032), nonprofit holder, private land, environmental purpose, 1998, perpetual. “XA = Closed. Closed to public access.” PAD-US records both closed and unknown. Wyoming 2019 says “Permanent Easement”, 20383.9586537 acres, no baseline or notes. The public conservation layer says “CE” and “Unknown” for access, 1998, 20565.68079 acres. Unlisted purpose, access or holder fields remain unknown by source. Acreages describe the wider interest. NCED intersects 9253173.654409988 m² and 3710.9924373837903 m of A’s boundary. No applicable use clause found on the holder’s public project or protected-property pages. Access codes and purpose cannot establish private use terms.</p>
<p>Under every mapped interest, descent 516.8528137431324 m, cat 516.8528137473118 m, connection 213.84014163389713 m before coordinate conversion. County linework is 4986.568890823059 m from the connection.</p>
<p>For sale unknown. Six individual listing pages checked. One readable response had zero exact identifier hits for A and B. Four denied access and one rate-limited the check. No inference of availability.</p>
<h2>Winter approach</h2><p>From the stop, a straight link reaches a TIGER track. Following the connected graph to the first vertex within 5 m of county linework takes 6617.415088855175 m. The remaining gap is 1.544772492744381 m. No USFS, BLM or state-board overlap on this trace. Road of record and plowing unknown throughout. WYDOT district conditions do not document local plowing. County routes unavailable. MVUM timed out twice and forest winter pages denied access. No recorded public right was established.</p>"""
    chain = [
        ["Straight link", n[0]["terrain"]["road_m"]],
        *[[r["classification"], r["length_m"]] for r in a["segments"]],
        ["County line gap", a["county_gap_m"]],
    ]
    h += table(
        "Segment|m|Jurisdiction|Right|Winter",
        [
            [
                str(i + 1) + " " + k,
                v,
                "County inventory" if k == "County line gap" else "unknown",
                road_status(False),
                "unknown",
            ]
            for i, (k, v) in enumerate(chain)
        ],
    )
    h += "<p>Separate #86 trace from a different parcel-edge start to Pass Creek Road, 3668.0020327779043 m plus a 1.1201255174142872 m gap. It includes the state-board crossing. It cannot be spliced onto this stop.</p><h2>avalanche review: unresolved</h2><p>A and A+B share 584 identical native source cells. First D8 entry to the 50 m corridor is assigned to the nearest point on the return. Drop compares source elevation to that route point. Aspects are counts clockwise from north in 45° sectors. Canopy uses the USFS 2024 layer. The public forecast feed returned zero intersecting zones. Snowy Range and Sierra Madre coverage and mapped avalanche paths remain unknown.</p>"
    h += table(
        "From m|To m|m²|Slope °|Aspect counts|Canopy %|Drop m",
        [
            [
                r["start"],
                r["end"],
                r["cells"],
                r.get("slope_deg", "—"),
                r.get("aspect_N_clockwise", "—"),
                r.get("canopy_pct", "—"),
                r.get("drop_m", "—"),
            ]
            for r in segments
        ],
    )
    h += "<h2>Getting there · #322 straight-line km</h2>" + table(
        "Layout|Strip|Public|Airline|Major|Town|50k|100k",
        [[r["lots"], *r["travel_km"].values()] for r in original["replays"]],
    )
    h += """<h2>Elk Mountain · prepared (not yet reported)</h2><p>From A’s native high cell (2747.760009765625 m), GNIS 1588237 is 4092.2575798638977 m away at 102.34471380443166°, elevation 3397.870117188 m. The previous sampled profile has an 86.83903980024206 m obstruction. The summit association remains unresolved. The viewer uses the prior coarse origin and shows the <a href="https://commons.wikimedia.org/w/index.php?curid=23442550">oblique aerial by Doc Searls</a> under <a href="https://creativecommons.org/licenses/by/2.0/">CC BY 2.0</a> as context. Other photos PHOTO_STATUS.</p>"""
    h += (
        "<details><summary>Public checks · 2 January 2027</summary>"
        + table(
            "Page|HTTP|Exact lot hits A / B",
            [
                [
                    k,
                    v["status"],
                    (
                        v.get("identifier_hits", "unknown")
                        if k.startswith("listing")
                        else "—"
                    ),
                ]
                for k, v in pages.items()
            ],
        )
        + "".join(
            f'<p><a href="{escape(url)}">{escape(k)}</a></p>'
            for k, url in {
                **original["sources"],
                **{k: v["url"] for k, v in pages.items()},
                "Permit scope": read("permits")["url"],
                "USFS canopy": read("exposure")["source"],
            }.items()
        )
        + "</details>"
    )
    h += (
        '<p><a href="../../carbon116/README.md">Prior source notes</a></p><aside>'
        + verdict(False, "terms_unknown")
        + "</aside></main></html>"
    )
    from snowrecon_dossiers import navigation

    target = Path("docs/snowrecon_us/report-ready/carbon-172/index.html")
    (P / "index.html").write_text(
        navigation(target, h.replace("PHOTO_STATUS", photo_status(False, False)))
    )


if __name__ == "__main__":
    build()
