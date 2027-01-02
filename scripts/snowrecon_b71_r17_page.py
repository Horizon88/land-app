"""Standalone, no remote tiles or scripts. Rebuild with the published JSON."""

import json, math
from html import escape
from pathlib import Path

P = Path("docs/snowrecon_b71_r17.json")


def details(label, body):
    return f"<details><summary>{escape(label)}</summary>{body}</details>"


def dump(d):
    return "<pre>" + escape(json.dumps(d, ensure_ascii=False, indent=2)) + "</pre>"


def table(head, rows):
    return (
        "<table><thead><tr>"
        + "".join("<th>" + escape(x) + "</th>" for x in head)
        + "</tr></thead><tbody>"
        + "".join(
            "<tr>" + "".join("<td>" + escape(str(x)) + "</td>" for x in row) + "</tr>" for row in rows
        )
        + "</tbody></table>"
    )


def plan(z, x, t):
    d = z["site"]
    l = d["land"]
    f = d["flow"]
    route = l["route"]["line"]
    base = t["base"]
    paths = {
        "Road proof": [t["geometry"]["coordinates"]],
        "Access": [route],
        "Lift": [x["lift"]["line"]],
        "Return": [d["descent"]],
        "Cat": [f["cat"]["path"]],
        "Runout": [a["longest"] for a in f["segments"].values() if a["longest"]],
    }
    colors = ["#7754c5", "#106894", "#bd4724", "#007357", "#a06700", "#b41468"]
    rings = [p["coordinates"] for p in l["permitted"]]

    def project(p):
        return (p[0] - base[0]) * math.cos(math.radians(base[1])), base[1] - p[1]

    xy = [
        project(p)
        for line in [a for paths_ in paths.values() for a in paths_]
        + [r for poly in rings for r in poly]
        for p in line
    ]
    a, b = map(min, zip(*xy))
    c, e = map(max, zip(*xy))
    scale = 350 / max(c - a, e - b)

    def pos(p):
        u, v = project(p)
        return 200 + scale * (u - (a + c) / 2), 200 + scale * (v - (b + e) / 2)

    def line(ps):
        return "M" + " L".join("%.3f %.3f" % pos(p) for p in ps)

    svg = '<svg viewBox="0 0 400 400" role="img" aria-label="North up. Permitted land and measured paths.">'
    for poly in rings:
        svg += (
            '<path fill="#c6e2c8" stroke="#618570" fill-rule="evenodd" d="'
            + "".join(line(r) + " Z" for r in poly)
            + '"/>'
        )
    buttons = ""
    for i, ((name, lines), color) in enumerate(zip(paths.items(), colors)):
        buttons += (
            f'<button aria-pressed="true" style="color:{color}" aria-controls="g{i}">{name}</button>'
        )
        svg += f'<g id="g{i}" fill="none" stroke="{color}" stroke-linecap="round" stroke-width="2.4">'
        for ps in lines:
            svg += f'<path d="{line(ps)}"/>'
        if i == 0:
            svg += f'<path stroke-width="1.5" stroke-dasharray="2 4" d="{line([base,t["point"]])}"/>'
        if i == 1:
            svg += f'<path stroke-dasharray="5 4" d="{line([base,route[0]])} {line([route[-1],t["point"]])}"/>'
        if i == 5:
            for s in f["segments"].values():
                for pt in s["raw"]["targets"]:
                    svg += '<circle cx="%.2f" cy="%.2f" r="1.4"/>' % pos(pt)
        svg += "</g>"
    for pt, label in [(base, "Base"), (t["point"], "Route 30")]:
        u, v = pos(pt)
        svg += f'<circle cx="{u}" cy="{v}" r="4"/><text x="{u+7}" y="{v-7}">{label}</text>'
    return (
        '<div class="map">'
        + svg
        + "</svg><div>"
        + buttons
        + "</div><p>North up · permitted land in green. Dots measure distance. Dashes mark gaps in access. Pink shows modelled flow paths and exposed points.</p></div>"
    )


def render(data):
    from snowrecon_dossiers import navigation

    return navigation(P.with_suffix(".html"), _render(data))


def _render(z):
    rank = z["ranked"]
    x = z["rows"][rank[0]]
    t = z["proofs"][dict(x["proof"])[x["best"]]]
    d = z["site"]
    l = d["land"]
    f = d["flow"]
    lots = l["lots"]
    out = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Ajigasawa · Honshu 17</title>
<style>*{box-sizing:border-box}body{margin:auto;max-width:990px;padding:18px;background:#f6f6ef;color:#163c38;font:16px/1.53 system-ui;overflow-wrap:anywhere}header{border-top:5px solid #126c55;padding-top:16px}small{font-weight:700;letter-spacing:.12em}h1{font:600 clamp(2rem,6vw,4rem)/1.1 Georgia;margin:16px 0}h2{font:600 1.5rem Georgia}section,.map{background:white;border:1px solid #d3ded5;border-radius:15px;padding:16px;margin:14px 0;min-width:0}svg{width:100%;background:#eef4f0;border-radius:10px}text{font:600 13px system-ui;stroke:white;stroke-width:3;paint-order:stroke}button,summary{cursor:pointer;font:600 15px system-ui;padding:12px 6px}button{border:1px solid;border-radius:22px;background:white;margin:4px 2px;padding:10px}button[aria-pressed=false]{text-decoration:line-through;opacity:.65}details{border-top:1px solid #d6dfd9}table{width:100%;font-size:14px;table-layout:fixed;border-collapse:collapse}td,th{padding:7px 3px;vertical-align:top;text-align:left;border-bottom:1px solid #e3ece8}pre{white-space:pre-wrap;font-size:13px}a{color:#006857}strong{color:#903c12}.map p{font-size:14px}footer{padding:24px 0}@media(min-width:740px){.hero{display:grid;grid-template-columns:1fr 1.15fr;gap:18px;align-items:center}}</style>
<header><small>SNOWRECON / HONSHU 17</small><h1>鰺ヶ沢町 · Ajigasawa</h1></header><main><div class=hero><div><strong>Survey pass, rule-10 registry check pending</strong>
<p>Three adjoining lots near Aomori Spring give a 184 m natural return. The nearest confirmed public road is 899 m away, but the mapped approach begins 116 m from the base. Route 30 has a winter closure nearby, and access rights remain unknown. This is one survey site across 154 combinations, with no acquisition lead.</p>
<p>Lots 42, 43 and 1-5 · 28 qualifying combinations · 126 road reviews. The single lot misses the road limit by 50 m.</p>"""
    out += (
        details(
            "Exact terrain and snow",
            dump(
                {
                    k: x[k]
                    for k in [
                        "lift",
                        "median",
                        "p25",
                        "votes",
                        "snow",
                        "distance",
                        "discretion",
                        "travel",
                    ]
                }
            ),
        )
        + "</div>"
        + plan(z, x, t)
        + "</div>"
    )
    out += "<section><h2>Winter access is unresolved</h2><p>The prefecture’s 2026–27 guide lists a 6.9 km closure on Route 30 岩木山環状線 from 鰺ヶ沢町芦萢町 to 鰺ヶ沢町長平町, Nov 30 at 17:00 to Apr 20 at noon (row 21). The endpoints do not locate this junction precisely. The town’s Nov 20 reopening notice for 中村町–長平町 concerns storm damage. Neither source confirms plowing here.</p>"
    out += f'<p>GSI public_rdcl · {x["distance"]} m direct. The mapped approach runs {l["route"]["metres"]} m with gaps of {l["route"]["connectors"][0]} m and {l["route"]["connectors"][1]} m. Municipal works records, assembly minutes and archive checks did not establish legal access. Route 30 is mapped as prefectural. Dedication and winter service for each approach segment remain unknown.</p>'
    out += details(
        "Road proof · 16/58302/24646 and neighbours",
        dump(t) + dump({u: z["roadPins"][u] for u in t["tested"]}),
    )
    out += details("Approach segments and way tags", dump(d["ways"]) + dump(l["route"]["segments"]))
    for name, row in l["crossed"].items():
        out += details(
            name + " · crossings in m",
            table(
                ["Lot", "Length"],
                [(lots[h]["lot"], m) for h, m in row["lots"].items()] + [("Unplaced", row["unplaced"])],
            ),
        )
    out += "</section><section><h2>One site, three choices</h2><p>Ranked by proven distance, then higher return and fewer lots. Views are unknown. No single lot passes. The original single-lot trial returned 186.21161417736135 m, p25 185.80530832330598 m, with 16/16 votes. The closest qualifying start on each shape is used below.</p>"

    def variant(h):
        a = z["rows"][h]
        return details(
            " + ".join(map(str, a["group"]))
            + " · "
            + a["verdict"]
            + " · "
            + str(round(a["distance"], 2))
            + " m",
            dump({k: v for k, v in a.items() if k != "proof"}),
        )

    out += (
        "<p>Survey indices · deltas from first choice in road metres, median metres and lot count.</p>"
        + "".join(map(variant, rank[:3]))
        + details("Other 151 combinations", "".join(map(variant, rank[3:])))
        + "</section>"
    )
    out += (
        "<section><h2>Slopes above the route</h2><p>At most %.2f%% of terrain exceeds 35° across 16 samples. The longest continuous steep stretch is %.2f m. The mapped cat route peaks at %.2f°. Steep slopes remain a risk even where the return avoids them.</p>"
        % (
            100 * max(a["share"] for a in f["stats"]),
            max(a["longest"] for a in f["stats"]),
            f["cat"]["max_grade"],
        )
    )
    out += (
        "<p>Run 143 · potential release area reaching each segment in m², before and after the WorldCover tree discount. No voids or edge truncation in the 500 m search. Forest cover cannot establish safety.</p>"
        + table(
            ["Segment", "Raw", "Open"],
            [(k, a["raw"]["releaseM2"], a["open"]["releaseM2"]) for k, a in f["segments"].items()],
        )
        + details("All steep shares and sustained lengths", dump(f["stats"]))
        + "</section>"
    )
    out += "<section><h2>Land and nearby resorts</h2><p>Seasonal operations within 15 km</p>" + table(
        ["Area", "Metres"], [(n, m) for m, n in d["mapped"]["areas"]]
    )
    out += "<p>No mapped operating boundary contains the lots. No mapped buildings, subdivisions, lifts or pistes intersect the site or 500 m ring. Club and development ties, assessed value, title type, common control, deed limits, easements and sale status are unknown. Registry checks were not requested.</p>"
    out += details(
        "Former ski areas · inventory only",
        "Historical image requests returned 404. Closure limits are unresolved. No former boundary inferred."
        + dump(d["former"]),
    )
    out += details(
        "Raw overlaps · m²",
        dump(l["overlap"])
        + "Urban layers A09 and A29 unavailable. Null means unknown. Width and depth at most 5 m remain intact. Wider exclusions were cut before testing connectivity.",
    )
    out += (
        details(
            "Selected lots, 20 neighbours and access parcel",
            "Strips have no interior after a 10 m inset."
            + "".join(details(a["lot"] + " · " + a["state"], dump(a)) for a in lots.values()),
        )
        + "</section>"
    )
    out += (
        "<section><h2>Getting there</h2><p>Distances from the base in km. Mapped lengths exclude gaps. Unknown means no directed path to the nearest mapped edge.</p>"
        + table(
            ["Destination", "Direct", "Mapped"],
            [
                (
                    k + " · " + a["place"],
                    round(a["km"], 2),
                    round(a["mapped"] / 1000, 2) if a["mapped"] else "Unknown",
                )
                for k, a in l["travel"].items()
            ],
        )
        + details("Exact km, mapped metres and gaps", dump(l["travel"]))
        + "</section>"
    )
    out += "<section><h2>Other roads</h2><p>Road review is never a lead. Only a proven distance above 1,000 m receives the measured excess. The expanded search covers all tile edges within 4 km. The 150-key limit left some bounds open.</p>"
    for key, title in [("extra", "Two other holds and one smaller option"), ("six", "Six older holds")]:
        out += "<h3>" + title + "</h3>"
        for h, a in z[key].items():
            text = str(a["distance"]) if a["distance"] else "≥ " + str(a["lower"])
            out += details(
                h[:8] + " · " + a["verdict"] + " · " + text + " m",
                dump({k: v for k, v in a.items() if k != "proof"}),
            )
    out += "<p>9a00b405 is the same single lot in both groups.</p></section><section><h2>Native terrain search</h2>"
    out += "<p>1,165 ranked keys and 35 catchment keys used the 1,200-key budget. Six catchment keys also cover later windows. Together the keys complete 20,494 response lists, including empty tiles. Another 6,416 sets need evidence across 3,230 remaining keys. No filled cells. Coarse bounds only schedule work.</p>"
    out += table(
        ["Starting group", "Outcome", "Sets"],
        [(k, s, len(ids)) for k, t in z["outcomes"].items() for s, ids in t.items()],
    )
    out += "<p>40 capped sets share 34 searches. We tested up to 3,000 fits in blocks of 200. Of 30,888 additional fits, 25,494 fell below 182.7093405229941 cm at the base. The other 5,394 missed the return test. Earlier incomplete evidence stays unresolved. Of 5,863 void holds, 30 pieces with profile or route gaps were searched around missing cells. The others still lack complete coverage.</p>"
    roadrows = {h: a for h, a in z["measured"].items() if "roads" in a}
    out += details(
        f"{len(roadrows)} new components reaching the road test",
        "The 36 Nishikawa sets share 32 components. Missing 16/58258/25169 or 16/58259/25170 leaves lower bounds only. No distance or penalty is inferred."
        + "".join(
            details(
                a["k"] + " · " + h[:8] + " · " + a["verdict"],
                dump({k: t for k, t in a.items() if k != "roads"})
                + dump([r.get("needed") for r in a["roads"]]),
            )
            for h, a in roadrows.items()
        ),
    )
    out += details("Next 20 keys · completions and uses", dump(z["queue"]["ranked"][:20]))
    out += "<h3>20 closest new misses</h3><p>Up to 5 m of discretion requires a start above the snow floor and just one vertical gate short. Return requires both median and p25 within 5 m and 12 votes. Pitch misses of 0.06453123700984544° and 0.0013504935161463652° still fail. No discretion applied to Ajigasawa.</p>"
    for a in z["frontier"]:
        out += details(f"{a['k']} · {a['reason']} · {a['margin']} {a['unit']}", dump(a))
    out += (
        "</section><section><h2>魚沼 · unchanged</h2><p>The three survey shapes share a core. The five-lot option gains 146.97567428745015 m and returns 193.4740179638953 m with a road 741.1037581603414 m away. The ten earlier documents leave access rights, winter service and title unresolved.</p>"
        + details("Previous checks", dump(z["five"]["checks"]) + dump(z["priorDocuments"]))
        + "</section>"
    )
    out += "<section><h2>Evidence</h2><p>29 public requests including two WorldCover ranges. Nishimeya pages are outside the municipality and excluded. Historical imagery was unavailable. No retry after refusal.</p>"
    for s in z["public"]:
        if "start" not in s:
            out += f'<a href="{escape(s["url"])}">{escape(s["name"])}</a> · {s.get("status","unavailable")}<br>'
    return (
        out
        + """</section></main><footer><a href="snowrecon_b71_r17.json">Full measurements, receipts and source hashes</a> · <a href="snowrecon_b71_r16.html">Previous survey</a><p>Unresolved items are listed with the sources tried.</p></footer><script>document.querySelectorAll('button').forEach(b=>b.onclick=()=>{const on=b.getAttribute('aria-pressed')==='true';b.setAttribute('aria-pressed',String(!on));document.getElementById(b.getAttribute('aria-controls')).style.display=on?'none':''})</script></html>"""
    )


if __name__ == "__main__":
    P.with_suffix(".html").write_text(render(json.loads(P.read_text())))
