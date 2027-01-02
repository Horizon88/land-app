"""Self-contained phone report. No tracking or remote data dependencies."""

from snowrecon_b71_r17_page import plan, table, dump, details
from pathlib import Path
from html import escape
from collections import Counter
import json

P = Path("docs/snowrecon_b71_r18.json")


def travel(t):
    return table(
        ["Place", "Direct km", "Mapped km"],
        [
            (
                k + " · " + v["place"],
                round(v["km"], 2),
                round(v["mapped"] / 1000, 2) if v["mapped"] is not None else "Unknown",
            )
            for k, v in t.items()
        ],
    ) + details("Exact distances, connectors and missing paths", dump(t))


def terrain(f):
    stats = f["stats"]
    out = f'<p>Largest steep share across trials · {max(t["share"] for t in stats)*100:.2f}% above 35°. Longest sustained section {max(t["longest"] for t in stats):.2f} m. The cat route peaks at {f["cat"]["max_grade"]}°. The cat and descent avoid sustained steep sections. Steep ground still carries a penalty and avalanche exposure.</p>'
    out += f'<p>Release area reaching each segment, in m², before and after the WorldCover tree adjustment. This is a model, not a safety clearance. {len(f["missingKeys"])} missing terrain tiles in the search window. No cells filled.</p>'
    out += table(
        ["Segment", "Raw", "Adjusted", "Void cells on path"],
        [
            (
                k,
                v["raw"]["releaseM2"],
                v["open"]["releaseM2"] if v["open"] is not None else "Unknown",
                v["missing"],
            )
            for k, v in f["segments"].items()
        ],
    )
    return out + details(
        "Steep shares, lengths and catchment flags",
        dump(f["stats"])
        + dump(
            {
                k: {n: v[n] for n in ["edge", "void", "sustained", "missing"]}
                for k, v in f["segments"].items()
            }
        ),
    )


def proof(a):
    return details(
        "Exact measurements and road proof", dump({k: v for k, v in a.items() if k != "proof"})
    )


def rules(t, a):
    access = t["flow"]["segments"]["access"]
    return details(
        "Rules 1–10 · survey checks",
        table(
            ["Rule", "Finding"],
            [
                ("1 · Neighbours", f"{len(t['neighbours'])} within 5 m. See the lot list below."),
                ("2 · Grouping", "Title links unknown. Adjacency only."),
                (
                    "3 · Shape",
                    f"{a['lift']['gain_m']:.2f} m lift gain over {a['lift']['length_m']:.2f} m. The base, return and access are shown together.",
                ),
                (
                    "4 · Exposure",
                    f"Approach has {access['sustained']} cells on sustained steep slopes and {access['missing']} missing samples. See terrain and runout.",
                ),
                ("5 · Margins", f"Return shortfall {a['gap']} m. Road distance {a['distance']} m."),
                ("6 · US lidar", "US only. Native DEM1A here, without filling gaps."),
                (
                    "7 · Japan checks",
                    "US rule. See land layers and crossings. No document confirms plowing, road rights or title.",
                ),
                ("8 · Picks", "Existing controls retained. No ranking change."),
                ("9 · Travel", "Seven destinations below. Missing paths stay unknown."),
                (
                    "10 · Resort or club",
                    "No mapped intersection or mapped building on the site. Seasonal status, former boundaries, leases and affiliations unresolved.",
                ),
            ],
        ),
    )


def alternative(h, a, t, site):
    names = " + ".join(site["lots"][x]["lot"] for x in t["lots"])
    road = next(q for q in a["roads"] if q["index"] == a["best"])
    s = dict(land=t, descent=t["descent"], flow=t["flow"])
    graph = (
        plan(dict(site=s), a, road)
        .replace("Route 30", "Road")
        .replace('id="g', 'id="map' + h + "g")
        .replace('aria-controls="g', 'aria-controls="map' + h + "g")
    )
    label = "Lots " + names if len(t["lots"]) > 1 else "Lot " + names
    out = f'<h3>{label}</h3><p>{a["median"]:.2f} m return · {a["distance"]:.2f} m to public road · {len(t["neighbours"])} neighbours within 5 m.</p>'
    if a["gap"]:
        out += f'<p><strong>Return discretion · {a["gap"]} m.</strong> Median {a["median"]} m, p25 {a["p25"]} m, {a["votes"]} votes. Base snow {a["base"]["cm"]} cm exceeds {a["base"]["required"]} cm. The strict alternative returns 150.65099130508008 m at 761.3376707749981 m from the road.</p>'
    gate = t["route"]
    out += (
        graph
        + rules(t, a)
        + proof(a)
        + f'<p>Mapped approach {gate["metres"]:.2f} m. Unmapped gaps {gate["connectors"][0]:.2f} m and {gate["connectors"][1]:.2f} m. Legal use and winter clearing remain unknown.</p>'
    )
    out += details(
        "Access and crossings",
        dump(gate["segments"])
        + dump(
            {
                k: dict(
                    unplaced=v["unplaced"],
                    lots=[[site["lots"][i]["lot"], m] for i, m in v["lots"].items()],
                )
                for k, v in t["crossed"].items()
            }
        ),
    )
    out += details("Terrain and runout", terrain(t["flow"])) + details(
        "Getting there", travel(t["travel"])
    )
    out += details(
        "Resorts and buildings",
        table(["Mapped operating area", "Metres"], [(name, m) for m, name in t["mapped"]["areas"]])
        + dump(t["mapped"]),
    )
    return out + details(
        "Lots and neighbours · m², depth, width",
        "".join(
            details(
                site["lots"][i]["lot"]
                + (" · site" if i in t["lots"] else f' · {t["neighbours"][i]} m gap'),
                dump(site["lots"][i]),
            )
            for i in t["lots"] + list(t["neighbours"])
        ),
    )


def render(data):
    from snowrecon_dossiers import navigation

    return navigation(P.with_suffix(".html"), _render(data))


def _render(z):
    site = z["site"]
    l = site["land"]
    checks = site["checks"]
    out = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Honshu 18 · Roads in winter</title>
<style>*{box-sizing:border-box}body{margin:auto;padding:18px;max-width:990px;color:#173b39;background:#f5f6f0;font:16px/1.52 system-ui;overflow-wrap:anywhere}header{border-top:6px solid #076c59;padding:18px 0}small{letter-spacing:.15em;font-weight:700}h1,h2{font:600 clamp(1.7rem,4vw,2.5rem)/1.2 Georgia;margin:12px 0}h3{margin-bottom:6px}section{padding:16px;background:white;border-radius:16px;border:1px solid #d2e2dc;margin:12px 0}nav{display:flex;gap:8px;flex-wrap:wrap}nav a,button{background:white;color:#106253;border-radius:24px;padding:10px;border:1px solid #bdd3cc;text-decoration:none}svg{width:100%;max-height:480px;background:#ecf2ed;border-radius:12px}text{font:bold 13px system-ui;stroke:white;stroke-width:3;paint-order:stroke}button,summary{font:600 15px system-ui;cursor:pointer}button{margin:3px}button[aria-pressed=false]{text-decoration:line-through;opacity:.65}details{border-top:1px solid #d9e5df}summary{padding:14px 2px}table{width:100%;table-layout:fixed;border-collapse:collapse;font-size:14px}td,th{text-align:left;vertical-align:top;border-bottom:1px solid #d9e5df;padding:7px 2px}pre{white-space:pre-wrap;font-size:13px}strong{color:#913a16}a{color:#006952}.map p,footer{font-size:14px}footer{padding:16px 0}.hero>*{min-width:0}@media(min-width:760px){.hero{display:grid;gap:24px;grid-template-columns:1fr 1.15fr;align-items:center}}</style>
<header><small>SNOWRECON / HONSHU 18</small><h1>Can we reach the snow?</h1><nav><a href="#a">鰺ヶ沢</a><a href="#n">西川</a><a href="#u">魚沼</a><a href="#roads">Road proofs</a><a href="#keys">Search log</a></nav></header><main>
<section id=a><div class=hero><div><h2>鰺ヶ沢 · Ajigasawa</h2><strong>Survey pass, rule-10 registry check pending</strong>
<p>Lots 42, 43 and 1-5 give a 184 m return near Aomori Spring. A public road is 899 m away, but the mapped approach starts 116 m from the base. A winter closure affects Route 30 nearby. Neither the junction’s winter status nor the right to cross the gaps is established.</p>
<p>One site · 28 survey passes and 126 road reviews across 154 variants. No discretion applied.</p>"""
    out += (
        proof(dict(site["primary"], roadEvidence=site["proof"]))
        + details("Single lot · road review", dump(site["single"]))
        + "</div>"
        + plan(z, site["primary"], site["proof"])
        + "</div>"
    )

    def note(key):
        a = checks[key]
        return (
            "<p>" + escape(a["finding"]) + "</p><small>" + escape(" · ".join(a["sources"])) + "</small>"
        )

    out += details("Closure section", note("Winter closure") + note("Snow clearing"))
    out += details(
        "Access status",
        note("Legal access")
        + note("Forest and farm roads")
        + "<p>1,973.48 m of mapped geometry. Public labels apply to the mapped prefectural road only.</p>"
        + table(
            ["Segment", "Metres", "Legal", "Winter"],
            [
                (t.get("way", t.get("label")), round(t["metres"], 2), t["legal"], t["winter"])
                for t in site["segments"]
            ],
        )
        + dump(site["segments"])
        + dump(
            {
                k: dict(
                    lots=[[l["lots"][i]["lot"], m] for i, m in t["lots"].items()], unplaced=t["unplaced"]
                )
                for k, t in l["crossed"].items()
            }
        ),
    )
    lots = site["parcels"]
    out += details(
        "Forest and 保安林",
        note("Land status")
        + "<p>Areas in m² on each original lot. Narrow public overlaps up to 5 m in both dimensions stay intact. Wider parts are cut before testing connected land. Layers overlap and must not be added together.</p>"
        + table(
            ["Lot", "Forest plan", "保安林", "A45"],
            [
                (
                    t["lot"],
                    round(t["areas"]["forest plan"], 2),
                    t["areas"]["protection"],
                    round(t["areas"]["A45"], 2),
                )
                for t in lots.values()
            ],
        )
        + "".join(
            details(t["lot"] + (" · site" if t["site"] else " · approach"), dump(t))
            for t in lots.values()
        )
        + dump(l["pins"]),
    )
    out += details(
        "Aomori Spring context",
        note("Resort and club")
        + table(["Seasonal resort", "Metres"], [(name, m) for m, name in site["mapped"]["areas"]])
        + "<p>No mapped buildings, lifts, pistes or development on the site or in its 500 m ring. Registry ties remain unknown.</p>"
        + note("Former areas")
        + dump(site["former"]),
    )
    out += (
        details("Getting there", travel(l["travel"]))
        + details("Terrain and runout", terrain(site["flow"]))
        + details(
            "20 neighbours within 5 m",
            dump([a for a in l["lots"].values() if a["state"] not in ("selected", "access only")]),
        )
        + "</section>"
    )
    for k, anchor, stage, title, text in [
        (
            "06322",
            "n",
            "original",
            "西川町 · Nishikawa",
            "The 17 passing sets share lot 242-5. Two lots give a 181 m return with no discretion. The higher alternative returns 389 m, but eight missing samples leave its approach exposure unresolved. The two-lot approach is almost entirely unmapped.",
        ),
        (
            "15225",
            "u",
            "more",
            "魚沼市 · Uonuma",
            "Lot 887-456 alone gives a 164 m return. Two larger sets passed in the ranked search. The single lot leaves a 744 m gap to the mapped road network. Forest-adjusted exposure is unknown where the required WorldCover data was absent.",
        ),
    ]:
        s = z["surveys"][k]
        rows = z["groups"][stage]["results"]
        out += f"<section id={anchor}><h2>{title}</h2><strong>Survey pass, rule-10 registry check pending</strong><p>{text}</p>"
        out += "<p>Seasonal operations are included in the mapped checks. No operating-area intersection was found. Registry ties, title type, deed limits, easements, value, sale status, winter service and crossing rights remain unknown. No former or lease boundary was inferred.</p>"
        refs = z["priorEvidence"]["13" if k == "06322" else "16"]
        out += details(
            "Winter, legal and resort evidence",
            "<p>Earlier road notices and resort checks cannot establish access to these bases. Crossings along straight gaps are screening lines only. Mapped counts cover each whole lot and its 500 m ring. No lease, development or former boundary confirmed.</p>"
            + "".join(
                f'<a href="{escape(r["url"])}">{escape(r["name"])}</a> · {r.get("status","unknown")}<br>'
                for r in refs
                if "url" in r
            )
            + dump({s["lots"][i]["lot"] + " · " + i: x for i, x in s["accessScreen"].items()}),
        )
        for j, h in enumerate(s["picks"]):
            a = alternative(h, rows[h], s["variants"][h], s)
            out += (
                a
                if not j
                else details(
                    "Alternate " + str(j) + " · " + str(round(rows[h]["median"])) + " m return", a
                )
            )
        out += (
            details(
                "All site and access lots · layers and source pins", dump(s["lots"]) + dump(s["pins"])
            )
            + "</section>"
        )
    out += "<section id=roads><h2>Road proofs</h2><p>All 36 Nishikawa sets are accounted for across 32 connected shapes. 17 sets meet the gates and 19 need road review. The 1,000 m limit applies to a confirmed public road. Road review is never a lead. Its penalty is the exact excess in metres.</p>"
    a = z["groups"]["original"]["results"]
    out += details(
        "Three older bounds",
        table(
            ["Shape", "Distance m", "Penalty m"],
            [(h[:8], a[h]["distance"], a[h]["penalty"]) for h in z["older"]],
        ),
    )
    out += (
        details(
            "Nishikawa · 16/58258/25169 and 16/58259/25170",
            table(
                ["Shape", "Verdict", "Metres"],
                [
                    (h[:8], a[h]["verdict"], a[h]["distance"])
                    for h in z["groups"]["original"]["roots"]
                    if h not in z["older"]
                ],
            )
            + dump(z["roadLog"]),
        )
        + "</section>"
    )
    out += "<section id=keys><h2>Native terrain search</h2><p>800 new DEM1A keys, including catchment checks. 3,348 of 6,416 sets have complete response lists. Empty responses cannot supply elevations. The earlier 5,863 void holds remain unresolved.</p>"
    out += table(["Outcome", "Sets"], Counter(t["verdict"] for t in z["outcomes"].values()).items())
    out += details(
        "Key log · 2,453 remaining",
        "<p>777 ranked keys covered. First 20 outstanding keys with immediate completions and demand</p>"
        + dump(z["queue"]["ranked"][:20]),
    )
    out += "<h3>20 nearest measured misses</h3><p>Discretion requires the base above the snow floor, only one vertical gate short and both return quantiles within 5 m. Pitch misses, including 0.003233041377612267°, never qualify.</p>"
    for t in z["frontier"]:
        out += details(f"{t['k']} · {t['reason']} · {t['margin']} {t['unit']}", dump(t))
    out += "</section><section><h2>Sources</h2><p>30 new requests. No retries after refusal. The previous Uonuma survey still lacks winter, access and title evidence. Shared layers and earlier checks are pinned in the audit.</p>"
    out += details(
        "Earlier survey controls", dump(z["controls"]["uonuma"]) + dump(z["five"]) + dump(z["north"])
    )
    for a in z["public"] + z["priorPublic"]:
        if "start" not in a:
            out += f'<a href="{escape(a["url"])}">{escape(a["name"])}</a> · {a.get("status","unavailable")}<br>'
    return (
        out
        + """</section></main><footer><a href="snowrecon_b71_r18.json">All measurements and source hashes</a> · <a href="snowrecon_b71_r17.html">Previous survey</a><p>Unresolved items are listed with the sources tried.</p></footer><script>document.querySelectorAll('button').forEach(b=>b.onclick=()=>{const on=b.getAttribute('aria-pressed')==='true';b.setAttribute('aria-pressed',String(!on));document.getElementById(b.getAttribute('aria-controls')).style.display=on?'none':''})</script></html>"""
    )


if __name__ == "__main__":
    P.with_suffix(".html").write_text(render(json.loads(P.read_bytes())))
