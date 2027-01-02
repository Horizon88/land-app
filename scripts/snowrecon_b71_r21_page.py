"""Render the Honshu packet without external imagery on the report itself."""

from snowrecon_b71_r19_page import site, table, details, dump, escape, json, Path, towns
from snowrecon_dossiers import navigation

P = Path("docs/snowrecon_b71_r21.json")


def link(h):
    return f'<a class="plot-open" href="index.html?plot=D-b71_r21-{h}#snowrecon-dossier-b71_r21">Open on map</a>'


def render(z):
    cards = json.loads(P.with_name("snowrecon_peaks_honshu.json").read_bytes())
    out = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Honshu 21 · Lift tops and road access</title>
<style>*{box-sizing:border-box}body{max-width:940px;margin:auto;padding:16px;background:#f3f6f4;color:#153938;font:16px/1.5 system-ui;overflow-wrap:anywhere}header{border-top:5px solid #15735f;padding-top:14px}h1,h2{font:600 clamp(1.65rem,5vw,2.6rem)/1.2 Georgia;margin:15px 0}h3{margin-bottom:3px}section,article{margin:14px 0;padding:14px;background:white;border:1px solid #cfddd9;border-radius:16px}article{background:#fcfdfb}a,button{color:#006657}button,nav a{display:inline-block;border:1px solid #97b7ac;border-radius:24px;font:600 14px system-ui;background:white;padding:10px;margin:2px;text-decoration:none}button[aria-pressed=false]{text-decoration:line-through;opacity:.65}svg{display:block;width:100%;max-height:415px;background:#e9f1ed;border-radius:12px}text{font:bold 14px system-ui;stroke:white;stroke-width:3;paint-order:stroke}strong{color:#943710}small{letter-spacing:.04em}table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:14px}td,th{text-align:left;vertical-align:top;border-bottom:1px solid #dde8e4;padding:8px 3px}td:first-child,th:first-child{width:30%}details{border-top:1px solid #dde8e4}summary{cursor:pointer;padding:12px 1px;font-weight:600}pre{font-size:13px;white-space:pre-wrap}.jump{position:sticky;top:0;background:#f3f6f4}#packet a{font-weight:bold}</style>
<header><small>SNOWRECON / HONSHU 21</small><h1>Where the lift lines climb</h1><p>Four reported drawings, three named peaks and two verified photo sets. The search closer to a road found no new pass or lead.</p></header>
<nav><a href="#packet">Peaks</a><a href="#road">Uonuma road search</a><a href="#void">Coverage gaps</a></nav><main>
<section id="packet"><h2>Reported plots</h2><p>Follow the steepest uphill steps from the lift top on cached terrain. A summit within 10 m of the endpoint is a direct match. Otherwise use the highest named OSM peak or volcano within 5 km and 45° of the climb direction. These are geographic references. Visibility is unknown.</p>
<p>Only the previously reported plots get peak cards. The Nishikawa primary is also its complete-runout drawing. The Uonuma names come from two retained OSM shortlists. The full Chubu extract is unavailable, so other summits may be missing.</p></section>"""
    for h, d in sorted(z["sites"].items(), key=lambda x: not x[0].startswith("f226")):
        c = cards.get("D-b71_r21-" + h)
        if not c:
            continue
        p = c["peak"]
        out += f'<section id="p{h[:8]}"><small>{towns[d["town"]]} · {h[:8]}</small>'
        if p:
            el = p["published"] + " m" if p["published"] else "unknown"
            out += f'<h2>{p["name"]}</h2><p>Published elevation {el} · DEM {p["dem"]:.2f} m · {p["m"]:.1f} m from lift top. <a href="https://www.openstreetmap.org/node/{p["node"]}">OSM summit</a></p>'
        else:
            out += "<h2>Peak unknown</h2>"
        out += f'<p>{c["method"]}</p>'
        if c["photos"]:
            for t in c["photos"]:
                out += f'<p><a href="{escape(t["page"])}">{escape(t["title"])}</a> · {escape(t["credit"])} · <a href="{t["licenceUrl"]}">{t["licence"]}</a></p>'
        else:
            out += "<p>Photo unknown. No verified same-peak image available.</p>"
        out += site(d, z).replace("b71_r19", "b71_r21") + "</section>"
    out += details(
        "Photo checks and source pins",
        "<p>Commons search returned busy errors. Commons category and file metadata confirmed two views of 岩木山 and three of 守門岳. Peakbagger and SummitPost refused access. Flickr and municipal pages did not verify a match. No retries of refusals. Earlier aerial context is excluded.</p>"
        + dump(z["sources"]),
    )
    c = z["corridor"]
    dist, h, r = min(
        (t["trial"]["distance"], h, t["trial"]) for h, t in c["shapes"].items() if "trial" in t
    )
    route = next(t for t in c["routes"]["rows"] if t["point"] == r["point"])
    out += f"""<section id="road"><h2>Closer to a road, still no viable lift</h2><p>33 whole lots including every neighbour. One had no remaining permitted land. The other 32 yielded 3,671 connected sets of up to five lots. The 45 cached road tiles show 14 confirmed segments. The other 30 tile windows are unproven (no cached tile).</p>
<p>The closest lattice point to a cached public segment was 460.5234543529842 m away but lacked a valid elevation. The closest valid trial base was <strong>{route['proof']['m']} m</strong> from the road. Its set missed the 8° cross-slope limit by {r['margin']}°. {link(h)}</p>
<p>The 2,887.92 m mapped route has gaps of {route['gaps'][0]:.2f} m and {route['gaps'][1]:.2f} m. All 4,242 distinct valid starts had a connected path between snapped points avoiding mapped ski infrastructure and affected lots. This is a different hill from the five Ohara crossings. Winter access and rights remain unknown.</p>
<p>2,247 distinct trials reached corridor testing. The best available profiles missed cross-slope in 1,497, pitch in 745, gain in three and length in two. 4,237 pairs with missing profile samples were excluded, with no fills. No qualifying line reached return testing. No discretion applied.</p>"""
    out += details("Closest start · road proof, route and travel", dump(route))
    for h, d in z["sites"].items():
        if d["source"] == 20:
            out += f'<p>Road review · {d["distance"]} m · {d["penalty"]} m penalty. No lead.</p>' + site(
                d, z
            ).replace("b71_r19", "b71_r21")
    out += """</section><section id="void"><h2>6,002 unresolved sets</h2><p>139 new holds, 561 earlier Iwate sets and 5,302 earlier northern sets. No remaining former-resort or deep-snow sets in this queue. Zero untested. The 1,318 prior checks were excluded.</p>
<p>5,764 distinct footprints. 2,670 had zero valid coverage. The others were split at native gaps. Of 3,601 native island searches, 2,261 missed a gate and 1,340 lacked complete measurements. No void-free qualifying route. Missing pixels stay unknown. No terrain or road downloads.</p>
<h3>20 nearest measured misses</h3><p>Relative shortfall on distinct native pieces. Reference points only. The sole gain shortfall within 5 m shown below also misses snow and profile gates.</p><table><thead><tr><th>Shape</th><th>Gate</th><th>Measured</th><th>Miss</th></tr></thead><tbody>"""
    for t in z["frontier"]:
        out += f'<tr><td>{t["shape"][:8]}<br>{link(t["shape"])}</td><td>{t["reason"]}</td><td>{t["actual"]}</td><td>{t["margin"]} {t["unit"]}</td></tr>'
    out += "</tbody></table>" + details("Replays, other misses and getting there", dump(z["frontier"]))
    out += "<p><a href=\"snowrecon_b71_r21.json\">All outcomes, coverage shares, terrain traces and source hashes</a> · © OpenStreetMap contributors · GSI · Geofabrik · OpenSkiMap</p></section></main><footer>Unresolved items are listed with the sources tried.</footer><script>document.querySelectorAll('button').forEach(b=>b.onclick=()=>{const on=b.getAttribute('aria-pressed')==='true';b.setAttribute('aria-pressed',String(!on));document.getElementById(b.getAttribute('aria-controls')).style.display=on?'none':''})</script></html>"
    return navigation(P.with_suffix(".html"), out)


if __name__ == "__main__":
    P.with_suffix(".html").write_text(render(json.loads(P.read_bytes())))
