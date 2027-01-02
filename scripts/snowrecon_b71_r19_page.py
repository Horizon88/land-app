"""Offline Honshu packet. Screen lines are drawn only from measured vertices."""

from snowrecon_b71_r17_page import table, details, dump
from pathlib import Path
from html import escape
from collections import Counter
import json, math

P = Path("docs/snowrecon_b71_r19.json")
towns = {"02321": "鰺ヶ沢 · Ajigasawa", "06322": "西川町 · Nishikawa", "15225": "魚沼市 · Uonuma"}


def drawing(d):
    base = d["base"]["point"]
    r = d["route"]
    line = r["line"]
    paths = [
        ("Lift", d["lift"]["line"], "#c64619"),
        ("Return", d["descent"], "#006355"),
        ("Cat", d["risk"]["cat"]["path"], "#a36600"),
        ("Access", line, "#275ea5"),
    ]

    def local(p):
        return ((p[0] - base[0]) * math.cos(math.radians(base[1])), base[1] - p[1])

    xx, yy = zip(*(local(p) for _, points, _ in paths for p in points), local(r["target"]))
    scale = 330 / max(max(xx) - min(xx), max(yy) - min(yy))

    def xy(p):
        x, y = local(p)
        return 200 + scale * (x - (max(xx) + min(xx)) / 2), 200 + scale * (y - (max(yy) + min(yy)) / 2)

    def path(seq):
        return "M" + " L".join("%.3f %.3f" % xy(p) for p in seq)

    out = '<svg role="img" aria-label="North up, terrain lines and mapped access" viewBox="0 0 400 400">'
    buttons = ""
    for name, points, color in paths:
        ref = "m" + d["id"] + name
        out += f'<g id="{ref}" stroke="{color}" stroke-width="3" fill="none"><path d="{path(points)}"/>'
        if name == "Access":
            out += f'<path stroke-dasharray="4 4" d="{path([base,line[0]])} {path([line[-1],r["target"]])}"/>'
        out += "</g>"
        buttons += (
            f'<button aria-pressed="true" aria-controls="{ref}" style="color:{color}">{name}</button>'
        )
    for p, text in [(base, "Base"), (r["target"], "Road")]:
        x, y = xy(p)
        out += f'<circle cx="{x}" cy="{y}" r="4"/><text x="{x+6 if x<310 else x-46}" y="{y-7}">{text}</text>'
    return (
        out + "</svg><div>" + buttons + "</div><small>North up · dashed lines are unmapped gaps</small>"
    )


def map_link(d):
    return f'<a class="plot-open" href="index.html?plot=D-b71_r19-{d["id"]}#snowrecon-dossier-b71_r19">Open on map</a>'


def site(d, z):
    r = d["route"]
    f = d["risk"]
    m = d["mapped"]
    out = f'<article id="s{d["id"]}"><h3>{len(d["lots"])} {"lot" if len(d["lots"])==1 else "lots"} · {d["median"]:.2f} m return</h3><strong>{d["verdict"]}</strong><p>Lane {d["source"]} · {d["id"][:10]} · {d["unknown"]} unresolved checks</p>'
    out += map_link(d) + drawing(d)
    out += f'<p>The public road is {d["distance"]:.2f} m away. The mapped approach covers {r["metres"]:.2f} m with gaps of {r["connectors"][0]:.2f} m and {r["connectors"][1]:.2f} m. Proximity does not establish access rights.</p>'
    out += details(
        "Rules 1–10",
        table(
            ["Rule", "Evidence"],
            [
                (str(t["rule"]) + " · " + t["status"], t["finding"] + " · " + t["source"])
                for t in d["rules"]
            ],
        ),
    )
    out += details(
        "Exact measurements and base snow",
        dump(
            {
                k: d[k]
                for k in ["id", "lots", "lift", "base", "median", "p25", "votes", "gap", "distance"]
            }
        ),
    )
    out += details(
        "Neighbours and conservation · m², depth and width", dump(d["land"]) + dump(d["neighbours"])
    )
    out += details(
        "Operating areas, buildings and approach",
        table(["Mapped area within 15 km", "Distance m"], [(name, m) for m, name in m["areas"]])
        + dump(m)
        + dump(r["segments"])
        + dump(z["approach"].get(d["id"], {})),
    )
    out += details(
        "Steepness and runout",
        f'<p>Up to {max(t["share"] for t in f["stats"])*100:.2f}% above 35°. Longest sustained section {max(t["longest"] for t in f["stats"]):.2f} m. Steep ground carries a penalty. The cat route and return avoid sustained steep sections. {len(f["missingKeys"])} missing window keys. Modelled release areas in m², before and after tree adjustment. Missing cells leave exposure unresolved.</p>'
        + table(
            ["Segment", "Raw", "Adjusted", "Missing cells"],
            [
                (k, t["raw"], t["adjusted"] if t["adjusted"] is not None else "Unknown", t["missing"])
                for k, t in f["segments"].items()
            ],
        )
        + dump(f["segments"]),
    )
    out += details(
        "Getting there",
        table(
            ["Destination", "Direct km", "Mapped km"],
            [
                (
                    k + " · " + t["place"],
                    round(t["km"], 2),
                    round(t["mapped"] / 1000, 2) if t["mapped"] is not None else "Unknown",
                )
                for k, t in d["travel"].items()
            ],
        )
        + dump(d["travel"]),
    )
    return out + "</article>"


def content(z):
    out = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Honshu 19 · Three winter approaches</title>
<style>*{box-sizing:border-box}body{max-width:940px;margin:auto;padding:16px;background:#f3f6f4;color:#153938;font:16px/1.5 system-ui;overflow-wrap:anywhere}header{border-top:5px solid #15735f;padding-top:14px}h1,h2{font:600 clamp(1.65rem,5vw,2.6rem)/1.2 Georgia;margin:15px 0}h3{margin-bottom:3px}section,article{margin:14px 0;padding:14px;background:white;border:1px solid #cfddd9;border-radius:16px}article{background:#fcfdfb}a,button{color:#006657}button,nav a{display:inline-block;border:1px solid #97b7ac;border-radius:24px;font:600 14px system-ui;background:white;padding:10px;margin:2px;text-decoration:none}button[aria-pressed=false]{text-decoration:line-through;opacity:.65}svg{display:block;width:100%;max-height:415px;background:#e9f1ed;border-radius:12px}text{font:bold 14px system-ui;stroke:white;stroke-width:3;paint-order:stroke}strong{color:#943710}small{letter-spacing:.04em}table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:14px}td,th{text-align:left;vertical-align:top;border-bottom:1px solid #dde8e4;padding:8px 3px}td:first-child,th:first-child{width:30%}details{border-top:1px solid #dde8e4}summary{cursor:pointer;padding:12px 1px;font-weight:600}pre{font-size:13px;white-space:pre-wrap}.jump{position:sticky;top:0;background:#f3f6f4}#packet a{font-weight:bold}</style>
<header id="top"><small>SNOWRECON / HONSHU 19</small><h1>Three hills, three uncertain approaches</h1><p>All three towns have terrain that meets the survey gates. None has a verified winter approach. No leads.</p></header>
<nav><a href="#keys">Key log</a><a href="#voids">Void census</a><a href="#misses">Nearest misses</a></nav><main><section id="packet"><h2>Site packet</h2><table><tr><th>Town</th><th>Road m</th><th>Return m</th><th>Unknown</th></tr>"""
    for k, t in z["packet"].items():
        d = t["drawings"][0]
        out += f'<tr><td><a href="#t{k}">{towns[k]}</a></td><td>{d["distance"]:.2f}</td><td>{d["median"]:.2f}</td><td>{d["unknown"]} / 10</td></tr>'
    out += "</table><p>Complete drawings are ordered by fewest unknown rules, nearest public road (rounded to 0.01 m for ranking only), highest median return, fewest lots, then view. A town comparison never joins separate footprints. View is unknown where absent.</p></section>"
    notes = [
        "28 survey passes and 126 road reviews share one core. Aomori Spring is 624.1580166313023 m away. The first 116 m are unmapped.",
        "The nearest site with complete runout coverage still has a 625 m gap. The earlier 243.46110005610427 m return at 411.703177909207 m has missing terrain in its runout window. Lane 18 recorded 17 passing sets and 19 road reviews across 32 shapes, including a two-lot return of 181.1309252501173 m at 710.7987153022758 m.",
        "Four new sets share one lot that also passes alone. Ohara is 1,102 m from the site. The mapped approach is almost 3 km long, with 1,031 missing terrain samples. The forest adjustment is unknown. At centimetre precision the road distances tie. The single lot ranks first on median return. The older 887-456 site has a separate 744.4510736663456 m gap.",
    ]
    for (k, t), note in zip(z["packet"].items(), notes):
        out += f'<section id="t{k}"><a href="#top">↑ Packet</a><h2>{towns[k]}</h2><p>{note}</p><p>{z["accessNotes"][k]}</p>'
        for j, d in enumerate(t["drawings"][:3]):
            out += (
                site(d, z) if not j else details("Alternate " + str(j) + " · " + d["id"][:8], site(d, z))
            )
        for d in t["drawings"][3:]:
            if d["source"] == 19:
                out += details("Additional replay · " + d["id"][:8], site(d, z))
        out += details(
            "All ranked drawings",
            table(
                ["Hash", "Unknown", "Road m", "Median m"],
                [(d["id"][:10], d["unknown"], d["distance"], d["median"]) for d in t["drawings"]],
            ),
        )
        out += (
            details(
                "Map directory", "".join(f'<p>{d["id"][:10]} · {map_link(d)}</p>' for d in t["drawings"])
            )
            + "</section>"
        )
    out += '<section id="keys"><h2>Key log</h2><p>1,500 new DEM1A keys cover the first 1,466 ranked keys, five later keys shared with the coarse checks and 29 coarse-only keys. The log shows ranked order. The audit also preserves acquisition order. Of 3,068 queued sets, 421 await keys. 982 keys remain ranked. An empty tile supplies no elevation.</p>'
    out += table(
        ["Outcome", "Sets"],
        Counter(t["verdict"] for t in z["outcomes"]["pending keys"].values()).items(),
    )
    out += details(
        "Ranked log and remaining demand",
        dump([[u, len(a)] for u, a in z["queue"]["log"]]) + dump(z["queue"]["ranked"]),
    )
    out += details(
        "Road proofs · 1,000 m limit",
        "<p>Road review is never a lead. Penalty is exact excess in metres. Smaller variants are separate checks.</p>"
        + table(
            ["Shape", "Verdict", "Road m", "Penalty m"],
            [
                (h[:8], t["verdict"], t["distance"], t["penalty"])
                for h, t in z["proofs"]["results"].items()
            ],
        ),
    )
    out += '</section><section id="voids"><h2>Void census</h2><p>1,318 sets share 1,266 shapes. No qualifying route avoided all missing samples. All remain unresolved. The earlier 5,863 holds were untouched.</p>'
    out += details("Valid pixel shares", dump([[h, d["share"]] for h, d in z["voids"].items()]))
    out += (
        details(
            "17 coarse gaps",
            "<p>14 failed, two retain a span screen and one lacks six native pixels. Its valid-only search missed cross-slope. Observed ranges exclude missing cells.</p>"
            + dump(z["bounds"]),
        )
        + "</section>"
    )
    out += '<section id="misses"><h2>20 nearest misses</h2><p>Discretion requires the base above the snow floor and one vertical miss only. Both return measures must be within 5 m. The earlier Uonuma triple used 0.8052340839412295 m with 308 cm against 182.7093405229941 cm. A strict alternative returned 150.65099130508008 m. Pitch never qualifies.</p>'
    for t in z["frontier"]:
        out += details(f"{t['k']} · {t['reason']} · {t['margin']} {t['unit']}", dump(t))
    out += details("Baseline controls", dump(z["controls"])) + "</section><section><h2>Sources</h2>"
    for t in z["public"]:
        out += f'<a href="{escape(t["url"])}">{t["name"]} · {escape(t["url"].split("/")[2])}</a><br>'
    return (
        out
        + """<p><a href="snowrecon_b71_r18.html">Previous evidence</a> · <a href="snowrecon_b71_r19.json">Exact figures, all drawings and source pins</a></p></section></main><footer>Unresolved items are listed with the sources tried.</footer><script>document.querySelectorAll('button').forEach(b=>b.onclick=()=>{const on=b.getAttribute('aria-pressed')==='true';b.setAttribute('aria-pressed',String(!on));document.getElementById(b.getAttribute('aria-controls')).style.display=on?'none':''})</script></html>"""
    )


def render(z):
    from snowrecon_dossiers import navigation

    return navigation(P.with_suffix(".html"), content(z))


if __name__ == "__main__":
    P.with_suffix(".html").write_text(render(json.loads(P.read_bytes())))
