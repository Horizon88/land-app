"""Offline report, built from anonymous observations and measured layouts."""

from control116 import *
from html import escape
from report114 import connected
from summary76 import meter
import shutil

DOC = Path("docs/snowrecon_us/report-ready")
BASE = "weber-230070012-triple"
LINK = "../../../data/ut116/"


def verdict(refs):
    if (
        any(v["outcome"] == "match" for v in refs)
        or "match" in load116("screen")["exclusions"]
    ):
        return "not a lead: resort or club land"
    return "terrain gates met; open: Rule 10, title, passage, winter service, sale and avalanche review"


def cards():
    rows = load116("layouts")
    assert len(rows) == 15 and rows[0]["lots"] == triple
    ties = [
        r
        for r in prior("layouts")
        if len(r["lots"]) > 3 and r.get("stops", {}).get("supported")
    ]
    assert len(ties) == 2
    out = []
    for r in rows[:1] + ties + rows[1:]:
        ids = r["lots"]
        key = "+".join(ids)
        assert connected(ids, prior("edges"))
        rec = dict(
            key=key,
            lots=ids,
            high=[
                k for k in ids if any(v["high"] is True for v in prior("classes")[k])
            ],
            built=[k for k in ids if any(v["built"] for v in prior("classes")[k])],
        )
        if "reason" in r:
            rec.update(reason=r["reason"])
        else:
            v = r["stops"]["supported"] or r["stops"]["inside"]
            fit = r["fit"]
            margin = v["start_m"] - fit["floor_m"]
            assert fit["n"] >= 6 and fit["r2"] >= 0.4
            reason = "Original triple"
            if margin < 0:
                reason = "Below floor · rejected stop"
            elif r in ties:
                reason = "Prior tie · #726"
            elif ids != triple:
                assert v["return_m"] <= rows[0]["stops"]["supported"]["return_m"]
                reason = (
                    "Tie · more lots"
                    if v["return_m"] == rows[0]["stops"]["supported"]["return_m"]
                    else "Shorter return"
                )
            rec.update(
                reason=reason,
                fit=fit,
                margin_m=margin,
                stop=v,
                steep_m2=r.get("steep_m2"),
                travel=(prior("travel") if r in ties else load116("travel"))[key],
            )
        out.append(rec)
    return out


def package():
    refs = load116("references")
    assert len(refs) == 41 and sum(r["keyed"] for r in refs) == 33
    title = verdict(refs)
    assert not title.startswith("not a lead")
    md = ["# Weber · " + title, ""]
    html = []

    def heading(text):
        md.extend(["## " + text, ""])
        html.append("<h2>" + escape(text) + "</h2>")

    def para(text):
        md.extend([text, ""])
        html.append("<p>" + escape(text) + "</p>")

    def table(cols, rows):
        md.extend(
            ["|" + "|".join(cols) + "|", "|" + "|".join(["---"] * len(cols)) + "|"]
        )
        html.append(
            '<div class="scroll"><table><thead><tr>'
            + "".join("<th>" + escape(k) + "</th>" for k in cols)
            + "</tr></thead><tbody>"
        )
        for row in rows:
            cells = [str(x) for x in row]
            md.append("|" + "|".join(cells) + "|")
            html.append(
                "<tr>" + "".join("<td>" + escape(x) + "</td>" for x in cells) + "</tr>"
            )
        md.append("")
        html.append("</tbody></table></div>")

    def links(items):
        md.extend([" · ".join("[" + k + "](" + LINK + v + ")" for k, v in items), ""])
        html.append(
            "<p>"
            + " · ".join(
                '<a href="' + LINK + v + '">' + escape(k) + "</a>" for k, v in items
            )
            + "</p>"
        )

    para(
        "230070012 + 230070013 + 230070039. The 174.94580078125 m return finishes 405.71623984849856 m from a mapped road. Three intervening private parcels break continuous same-block access. The triple clears the terrain thresholds without discretion. Reporting remains on hold."
    )
    para(
        "Start 2445.88037109375 m, 266.23983891276293 m above its own 2179.640532180987 m floor. 17 stations, r² 0.7459187352706773. Supported vertical 341.14877445963793 m, relief 850.9259033203125 m and 21.298694211060592 days. Both mapped routes avoid sustained slopes above 35°. Native share 1.020609932630367%, longest steep section 48 m."
    )
    heading("Rule 10 · unresolved")
    counts = Counter(r["outcome"] for r in refs)
    para(
        f"172 earlier complete comparisons differed. The 41 rechecked observations include 33 keyed records and eight keyless observations. Of these, {counts['unresolved']} remain unresolved. All five established Weber exclusions differ. No direct parent, developer, club or operating-name signal. Indirect control and permit coverage remain unknown."
    )
    para(
        "OpenSkiMap triggers only. Nearest operating run 9459.59249258066 m, lift 9511.584719427687 m, area 12262.609613435172 m. State boundary 13654.485170265585 m. The public ski permit index returned no polygons in the 60 km search envelope. Distance to a verified local permit is unknown."
    )
    para(
        "One recorded private entity across all three lots. SGID class Vacant - Agricultural on each. Retain all three built flags. The mapped footprint on 230070039 is 2159.8490716530127 m from the return and 1967.115230905636 m from the cat route. Zero footprint coverage on the other two does not resolve their building flags."
    )
    table(
        ["Lot", "Built flag", "High total", "Footprint m²"],
        [
            (
                i,
                "Yes",
                "Yes" if prior("classes")[i][0]["high"] is True else "Unknown",
                load116("layers")["footprints"]["lot_m2"][i],
            )
            for i in triple
        ],
    )
    para(
        "Planning exhibits were checked by parcel ID in text and OCR. No signal on readable pages. Missing text and scan quality prevent clearance."
    )
    table(
        ["Document", "Pages", "Searchable", "OCR readable", "Possible ID pages"],
        [
            (
                k,
                v["pages"],
                v["text_pages"],
                v["ocr"]["pages_with_text"],
                len(v["ocr"]["possible_hit_pages"]),
            )
            for k, v in zip(
                ["Development agreement", "January 5 packet", "December 10 packet"],
                load116("documents"),
            )
        ],
    )
    links(
        [
            ("Exhibits", "documents.json"),
            ("Control", "screen.json"),
            ("Recovery counts", "counts.json"),
            ("Map distances", "../ut115/maps.json"),
        ]
    )
    heading("Rule 7 · title and passage")
    para(
        "BLM historic sales show one Federal Land Policy and Management Act status record, case type 271000. It overlaps all three lots and neither route. This is a title-search flag. The GLO portal returned 401 and the limited extract had no matching patent number. No verified patent image. Current deed restrictions, exchanges, reservations, survey and legal rights remain unknown."
    )
    table(
        ["Source", "230070012 m²", "230070013 m²", "230070039 m²", "Return m", "Cat m"],
        [
            (
                k,
                *[load116("layers")[k]["lot_m2"][i] for i in triple],
                *[load116("distances")[k][v]["overlap_m"] for v in ("return", "cat")],
            )
            for k in [
                "BLM historic",
                "BLM acquisition",
                "USFS",
                "NCED",
                "UGRC",
                "county agreements",
            ]
        ],
    )
    para(
        "The USFS layer covers indexed NEPA exchange projects through 2020. No county easement inventory was verified. Development agreements are a separate check. NCED and UGRC also show 0 m on the connector. Unmapped interests and terms remain unknown."
    )
    para(
        "402.92725497880656 m outside the triple. No UDOT snow-route features in the 30 m search envelope or county priority roads in the 3 km search envelope. No segment has verified winter service or recorded passage. Straight connector distances do not establish a drivable route."
    )
    table(
        ["Lot", "Length m", "Relation", "Road of record", "Winter"],
        [
            (
                r["lot"],
                r["length_m"],
                r.get("current", "unknown"),
                r["road_of_record"],
                r["winter"],
            )
            for r in load116("road")["segments"]
        ],
    )
    links(
        [
            ("Road segments", "road.json"),
            ("BLM record", "title.json"),
            ("Layer checks", "layers.json"),
            ("Route distances", "distances.json"),
            ("County catalog", "county.json"),
        ]
    )
    heading("For sale · unknown")
    para(
        "1 January 2027. Exact parcel ID screen of public pages only. A readable page without a hit cannot establish availability. Four earlier repository listing sources had no hit within 250 m."
    )
    table(
        ["Page", "HTTP", "Result"],
        [
            (
                v["url"],
                v.get("status", v.get("error")),
                (
                    "No exact ID"
                    if v.get("status") == 200
                    and not v["challenge"]
                    and not v["id_hits"]
                    else "Unknown"
                ),
            )
            for v in load116("pages") + load116("public")
            if v["kind"] == "sale"
        ],
    )
    heading("Avalanche review: unresolved")
    para(
        "The Utah Avalanche Center Ogden forecast zone covers the triple in the public avalanche.org feed. The direct Ogden page returned 403. No site path map verified. D8 traces 14,047 m² of potential source terrain to the 50 m return corridor. 13,876 m² enters along the last 93.32 m. Slope stability remains unknown."
    )
    para(
        "Segments begin at the top. Aspect is circular mean downslope bearing clockwise from north. Canopy is mean sampled USFS tree cover at about 30 m resolution. Drops are maxima to first corridor entry and to the nearest route point respectively. The source band is 30–50° on native pixels."
    )
    table(
        [
            "From m",
            "To m",
            "Source m²",
            "Slope °",
            "Aspect °",
            "Canopy %",
            "Entry drop m",
            "Route drop m",
        ],
        [
            (
                v["start_m"],
                round(v["end_m"], 3),
                v["area_m2"],
                f"{v['slope_min']:.2f}–{v['slope_max']:.2f}",
                *[
                    round(v[k], 2)
                    for k in [
                        "aspect_deg",
                        "canopy_pct",
                        "entry_drop_m",
                        "route_drop_m",
                    ]
                ],
            )
            for v in load116("segments")
        ],
    )
    links(
        [
            ("Exact segments", "segments.json"),
            ("Routes", "routes.json"),
            ("Canopy", "tree.json"),
            ("Forecast zones", "zones.json"),
        ]
    )
    heading("Getting there · km")
    table(
        ["Airstrip", "Public", "Airline", "Major", "Town", "City 50k", "City 100k"],
        [list(load116("travel")["+".join(triple)].values())],
    )
    heading("Block comparison")
    para(
        "Each row adds lots to 230070012 + 230070013. The original pair remains in discretion review at 147.423583984375 m, exactly 2.576416015625 m short. The triple remains primary. Eight new ties add steep land. Three new maxima start below the floor. The control used one of twelve replays, leaving three combinations pending. Below-floor maxima cannot qualify. No screen estimates are presented as measurements."
    )
    rows = cards()
    table(
        [
            "Added lots",
            "Floor m",
            "Start margin m",
            "Return m",
            "Road m",
            "Steep m²",
            "Finding",
        ],
        [
            (
                " + ".join(r["lots"][2:]),
                r.get("fit", {}).get("floor_m", "—"),
                r.get("margin_m", "—"),
                r.get("stop", {}).get("return_m", "—"),
                r.get("stop", {}).get("road_m", "—"),
                r.get("steep_m2") if r.get("steep_m2") is not None else "—",
                r["reason"],
            )
            for r in rows
        ],
    )
    links(
        [
            ("Native windows", "native.json"),
            ("Layouts", "layouts.json"),
            ("Travel", "travel.json"),
            ("Masks", "lots.json"),
            ("Contacts", "../ut115/ring.json"),
            ("Checks", "README.md"),
        ]
    )
    heading("Anonymous operating-run checks")
    para(
        "One observation per row. SGID geometry and per-parcel county records were checked in memory. Spatial substitutions require a unique 99% two-way overlap. No complete tuple means unresolved. The supplemental Weber serial check left 24 unresolved. A later SGID request returned 429. The table retains the first complete run. Repeated keyless observations may cover the same land."
    )
    table(
        ["Row", "County", "Key", "Outcome", "Date", "Sources"],
        [
            (
                j,
                r["county"],
                "Yes" if r["keyed"] else "Missing",
                r["outcome"],
                r["date"],
                " · ".join(r["sources"]),
            )
            for j, r in enumerate(refs, 1)
        ],
    )
    return title, "\n".join(md), "\n".join(html), rows


def figure():
    pts = load116("profile")
    end = pts[-1][0]
    x = lambda d: 50 + 330 * d / end
    y = lambda v: 15 + 140 * (2450 - v) / 200
    path = " ".join(f"{x(d):.2f},{y(v):.2f}" for d, v in pts)
    grid = "".join(
        f'<text x="2" y="{y(v)+4}">{v}</text><path d="M50 {y(v)} H380" stroke="#c7d6d1"/>'
        for v in [2450, 2350, 2250]
    )
    return f'<svg viewBox="0 0 390 188" role="img" aria-label="Elevation in metres along the return. The final 93 metres have the greatest exposure." fill="#315856" font-size="14"><rect x="{x(400)}" y="15" width="{380-x(400)}" height="140" fill="#f9d6ac"/>{grid}<polyline points="{path}" stroke="#176b60" stroke-width="3" fill="none"/><text x="50" y="177">0 m</text><text x="380" y="177" text-anchor="end">{end:.2f} m</text></svg>'


def build():
    title = verdict(load116("references"))
    if title.startswith("not a lead"):
        reason = "Confirmed entity and full mailing match to a parcel inside an operating run or an established resort exclusion. Weber search stopped."
        return dict(
            md=f"# Weber · {title}\n\n{reason}\n",
            html=f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><h1>Weber · {title}</h1><p>{reason}</p>',
        )
    title, md, html, rows = package()
    page = (
        (D / "page.html")
        .read_text()
        .replace("PROFILE", figure())
        .replace("EVIDENCE", html)
        .replace("LAYOUTS", json.dumps(rows, separators=(",", ":")))
    )
    from snowrecon_dossiers import navigation
    link = "[Open on map](../../index.html?plot=D-us-weber117-" + "-".join(triple) + "#snowrecon-dossier-us-weber117)"
    return {"md": md.rstrip() + "\n\n" + link + "\n", "html": navigation(DOC / (BASE + ".html"), page)}


def finish():
    logs = {k: (W / k).read_text().split() for k in ("before", "root", "df")}
    m = meter(W)
    assert (
        len(logs["before"]) == len(logs["root"]) == m["checks"]
        and min(map(int, logs["before"])) >= 6 * 2**20
        and m["acquired_bytes"] <= 2**29
    )
    assert (
        (W / "ut116-scratch").is_file()
        and not W.is_symlink()
        and W.resolve().parent == Path.cwd() / ".west"
    )
    put("disk", dict(**logs, **m))
    print(m)
    shutil.rmtree(W)


if __name__ == "__main__":
    for ext, text in build().items():
        (DOC / (BASE + "." + ext)).write_text(text)
    if "finish" in sys.argv:
        finish()
