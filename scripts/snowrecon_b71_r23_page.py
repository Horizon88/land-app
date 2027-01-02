"""Render the Honshu packet without external imagery on the report itself."""

from snowrecon_b71_r19_page import site, table, details, dump, escape, json, Path, towns
from snowrecon_dossiers import navigation

P = Path("docs/snowrecon_b71_r23.json")


def link(h):
    return f'<a class="plot-open" href="index.html?plot=D-b71_r23-{h}#snowrecon-dossier-b71_r23">Open on map</a>'


def render(z):

    out = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Honshu 23 · Road corridors</title>
<style>*{box-sizing:border-box}body{max-width:940px;margin:auto;padding:16px;background:#f3f6f4;color:#153938;font:16px/1.5 system-ui;overflow-wrap:anywhere}header{border-top:5px solid #15735f;padding-top:14px}h1,h2{font:600 clamp(1.65rem,5vw,2.6rem)/1.2 Georgia;margin:15px 0}h3{margin-bottom:3px}section,article{margin:14px 0;padding:14px;background:white;border:1px solid #cfddd9;border-radius:16px}article{background:#fcfdfb}a,button{color:#006657}button,nav a{display:inline-block;border:1px solid #97b7ac;border-radius:24px;font:600 14px system-ui;background:white;padding:10px;margin:2px;text-decoration:none}button[aria-pressed=false]{text-decoration:line-through;opacity:.65}svg{display:block;width:100%;max-height:415px;background:#e9f1ed;border-radius:12px}text{font:bold 14px system-ui;stroke:white;stroke-width:3;paint-order:stroke}strong{color:#943710}small{letter-spacing:.04em}table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:14px}td,th{text-align:left;vertical-align:top;border-bottom:1px solid #dde8e4;padding:8px 3px}td:first-child,th:first-child{width:30%}details{border-top:1px solid #dde8e4}summary{cursor:pointer;padding:12px 1px;font-weight:600}pre{font-size:13px;white-space:pre-wrap}.jump{position:sticky;top:0;background:#f3f6f4}#packet a{font-weight:bold}</style>
<header><small>SNOWRECON / HONSHU 23</small><h1>Four familiar routes in Nishikawa</h1>
<p>Every surviving group contains an earlier survey site. No new survey pass or verified lead.</p></header>
<nav><a href="#road">Routes</a><a href="#scope">Census</a><a href="#misses">Near misses</a><a href="#checks">Earlier plots</a></nav><main>"""
    out += """<section id="road"><h2>西川町 · four existing subsets</h2>
<p>2,076 larger groups reduce to three pairs and one triple. Each smaller site was replayed on its own permitted footprint, with the lift base inside the 1,000 m public road corridor. A larger group gets no independent pass or area credit. Where several earlier subsets fit, counts use the first pair in lane 12 order before the triple.</p>
<p>These are survey controls. A mapped road does not establish winter access. Common control, resort or club ties, development, valuation and availability remain unresolved. No new plots reported. Distances are from the measured lift base.</p>"""
    for h, x in z["newSites"].items():
        t = x["vote"]
        out += f"""<h3>{h[:8]} · {len(z['controls'][h]['group'])} lots · {x['sets']} groups</h3>{link(h)}
<p>{t['road']['m']} m to a public road. Median return {t['median']} m, lower quartile {t['p25']} m. {t['votes']}/16 votes. Base snow {t['base']['cm']} cm against {t['base']['required']} cm.</p>"""
        out += details("Lift, return, road and travel", dump(x))
    out += """</section><section id="scope"><h2>10,395 fresh sets</h2>
<p>9,817 lot records from 20 products in 46 municipalities yield 4,431 unique outlines. All have a town archive pin. 262 stop at land checks, 2,959 lack complete evidence and 1,210 clear the screen. The graph joins permitted edges or narrow overlaps. Missing neighbours remain unknown.</p>
<p>257,900 connected groups of one to five lots touch a cached public road corridor. 10,729 were seen before, including five matches to original untrimmed outlines. 236,776 remain on hold for missing Chubu building or piste evidence. No Hokkaido overlap.</p>
<p>5,886 fall short of a 300 m inset span, 1,241 miss lift requirements and 23 have incomplete coverage. Of 3,245 lift fits, 2,076 reduce to earlier sites. For another 1,100 even allowing a station at every terrain node and ignoring boundary restrictions on chords leaves the median below 145 m. This ceiling can only rule a return out. No such chord qualifies as a route.</p>
<p>The remaining 69 fail full CR-B replay. The strongest median is 136.96408378306893 m against 150 m. No discretion applied. 51 unavailable DEM1A keys are marked null in the results. No fill, downloads or compute-cap omissions. Archive restore not run (gate closed).</p>"""
    out += details("Municipalities and source counts", dump(z["towns"]) + dump(z["sources"]))
    out += """<p><a href="snowrecon_b71_r23_census.json.gz">Frozen census and road tiles (gzip)</a> · <a href="snowrecon_b71_r23.json">All outcomes, aliases and terrain pins</a></p></section>
<section id="misses"><h2>20 closest complete pitch and cross-slope misses</h2><p>Ranked by relative excess over 30° pitch or 8° cross-slope. Different sets can share a line. Distances use actual trial bases. ≤ indicates the closest cached segment where missing tiles prevent exact proof.</p>
<table><tr><th>Set</th><th>Miss °</th><th>Road m</th></tr>"""
    for r in z["frontier"]:
        d = r["road"]
        distance = str(d["m"]) if d["exact"] else "≤ " + str(r["known"])
        out += f'<tr><td>{r["shape"][:8]}<br>{link(r["shape"])}</td><td>{r["reason"]} {r["margin"]}</td><td>{distance}</td></tr>'
    out += "</table>" + details("Profiles and travel", dump(z["frontier"])) + "</section>"
    out += """<section id="checks"><h2>Earlier sites</h2><p>Sixteen misses have exact road proofs. Four show confirmed upper bounds. The previous corridor control reproduced at 473.78633930745355 m. Its crossing-free mapped route still has 80.4432867145063 m and 3.410357690058023 m gaps. Ohara crossings concern a separate approach. The archived Uonuma road index points back to the known road viewer. The works notice concerns city hall. The council and Niigata road indexes establish no winter right here.</p>
<p>Ajigasawa’s archived council index and December 2025 minutes did not close the 115.85731764297863 m and 1.0740069226426643 m gaps. No refused source was retried.</p>
<p>The earlier Ajigasawa search returned five documents. Including named volcanoes selects 岩木山 (1,624.62 m), 4,762.19 m from the lift top. Two verified Commons photos are on the corrected card. The 八ッ楯山 search returned a busy error and its photo remains unknown. No named summit established for the Uonuma triple. Three verified 守門岳 photos remain on the original card.</p>"""
    out += details("Inherited summit evidence", dump(z["peaks"])) + "</section>"
    for h, d in z["sites"].items():
        out += (
            f'<section id="p{h[:8]}"><h2>{towns[d["town"]]}</h2>'
            + site(d, z).replace("b71_r19", "b71_r21")
            + "</section>"
        )
    out += """</main><footer>GSI · MLIT · MOJ · OpenSkiMap · © OpenStreetMap contributors · Geofabrik<br>Unresolved items are listed with the sources tried.</footer><script>document.querySelectorAll('button').forEach(b=>b.onclick=()=>{const on=b.getAttribute('aria-pressed')==='true';b.setAttribute('aria-pressed',String(!on));document.getElementById(b.getAttribute('aria-controls')).style.display=on?'none':''})</script></html>"""
    return navigation(P.with_suffix(".html"), out)


if __name__ == "__main__":
    from snowrecon_dossiers import OUT, SOURCES, honshu20

    name = "b71_r23"
    rows = honshu20(SOURCES[name])
    (OUT / (name + ".json")).write_text(json.dumps(rows, separators=(",", ":")) + "\n")
    p = OUT / "reports.json"
    p.write_text(json.dumps({name: name, **json.loads(p.read_text())}, indent=2) + "\n")
    p = OUT / "targets.json"
    data = json.loads(p.read_text())
    for row in rows:
        data["targets"]["D-" + name + "-" + row["id"]] = "dossier-" + name
    p.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    P.with_suffix(".html").write_text(render(json.loads(P.read_bytes())))
