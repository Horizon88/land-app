"""Render the Honshu packet without external imagery on the report itself."""

from snowrecon_b71_r19_page import site, table, details, dump, escape, json, Path, towns
from snowrecon_dossiers import navigation

P = Path("docs/snowrecon_b71_r22.json")


def link(h):
    return f'<a class="plot-open" href="index.html?plot=D-b71_r22-{h}#snowrecon-dossier-b71_r22">Open on map</a>'


def render(z):

    out = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Honshu 22 · A two-lot return</title>
<style>*{box-sizing:border-box}body{max-width:940px;margin:auto;padding:16px;background:#f3f6f4;color:#153938;font:16px/1.5 system-ui;overflow-wrap:anywhere}header{border-top:5px solid #15735f;padding-top:14px}h1,h2{font:600 clamp(1.65rem,5vw,2.6rem)/1.2 Georgia;margin:15px 0}h3{margin-bottom:3px}section,article{margin:14px 0;padding:14px;background:white;border:1px solid #cfddd9;border-radius:16px}article{background:#fcfdfb}a,button{color:#006657}button,nav a{display:inline-block;border:1px solid #97b7ac;border-radius:24px;font:600 14px system-ui;background:white;padding:10px;margin:2px;text-decoration:none}button[aria-pressed=false]{text-decoration:line-through;opacity:.65}svg{display:block;width:100%;max-height:415px;background:#e9f1ed;border-radius:12px}text{font:bold 14px system-ui;stroke:white;stroke-width:3;paint-order:stroke}strong{color:#943710}small{letter-spacing:.04em}table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:14px}td,th{text-align:left;vertical-align:top;border-bottom:1px solid #dde8e4;padding:8px 3px}td:first-child,th:first-child{width:30%}details{border-top:1px solid #dde8e4}summary{cursor:pointer;padding:12px 1px;font-weight:600}pre{font-size:13px;white-space:pre-wrap}.jump{position:sticky;top:0;background:#f3f6f4}#packet a{font-weight:bold}</style>
<header><small>SNOWRECON / HONSHU 22</small><h1>One lift lot, two lots for the return</h1>
<p>Uonuma · 33 assemblies converge on one pair. No new pass or verified lead.</p></header>
<nav><a href="#road">Road evidence</a><a href="#scope">Census</a><a href="#misses">Near misses</a><a href="#checks">Follow-ups</a></nav><main>"""
    t = z["pair"][0]
    out += f"""<section id="road"><h2>魚沼市 · unresolved</h2>{link(t['id'])}
<p>Both lots were already in the lane 12 search. The new alignment came from four and five-lot trials. The 413.94 m lift gains 80.93 m on one lot. The one-lot return reaches only 118.7555392968884 m. The adjoining upper lot brings the median natural return to 260.9057488222823 m and the lower quartile to 259.8929373232903 m, with 16/16 votes. The natural return starts higher than the lift top. A connecting cat route is unverified.</p>
<p>Base snow is 314 cm against 182.7093405229941 cm. A confirmed public segment is {t['upper']} m from this base and {z['pair'][1]['upper']} m from the alternate. Tile 16/58096/25432 is missing. These are upper bounds. Nearest distance, winter access and rights remain unknown.</p>
<p>25 neighbours within 5 m. The protection overlap is 1.0340670665566027 m wide and 1.0337207892675708 m deep, retained intact. No mapped building, piste, lift or development hit either lot in the cached subset. Ohara is 2,266.20 m away. Club and resort ties, subdivision status, valuation, common control and availability are unknown.</p>
<p>20.33% of valid 3 m cells exceed 35°. The longest stretch on steep ground along the reference return is 39.97 m at roughly 1 m sampling. Within 100 m, 29,403 m² of steep terrain lies higher than the nearest return point. This flags exposure. Runout, safe descent and winter operating conditions remain unresolved. Peak photo not required (not reported).</p>"""
    out += details(
        "Two alignments, exact votes, steepness and travel", dump(z["pair"]) + dump(z["detail"]["risk"])
    )
    out += """</section><section id="scope"><h2>2,321 fresh sets</h2><p>23 archive pins verified in cache and 39 absent. No restore requests or new archive copies. This bounded search uses cached permitted geometry in seven town screens. Otari lacked road tiles. No eligible geometry reached cached road corridors in Takayama or Morioka. Minamiuonuma, Nishikawa, Uonuma and Ajigasawa each contributed 28 lots. The bounded windows start on 2–18 ha lots with cached terrain and grow through shared edges, nearest to roads first. Other blocks remain outside this run.</p>
<p>Within each window we enumerated every connected one to five lot set touching a confirmed 1,000 m public road buffer. 2,625 unions minus 304 prior sets. Zero skipped at the compute cap. Missing road edges and native gaps stay unresolved.</p>
<p>595 inset span and 74 native relief bounds, 446 lift misses, 1,171 coverage holds and one short-gain hold. Of 34 lift fits, one observed return missed with coverage incomplete and 33 await road proof. Of these 33, 18 also have missing cells in the expanded terrain window. No discretion used. The two-lot replay has complete slope coverage inside the pair.</p>
<p>Ajigasawa’s best short gain was 78.20884795432607 m, short by 1.7911520456739254 m. Snow was sufficient, but the line leaves the inset and misses pitch and cross-slope. A 77.25236917993232 m alternative lacks a complete profile.</p>"""
    out += details("Gain checks", dump(z["detail"]["gainChecks"]))
    out += """<p><a href="snowrecon_b71_r22_inventory.json">Archive receipts</a> · <a href="snowrecon_b71_r22_census.json">All unions and road keys</a> · <a href="snowrecon_b71_r22.json">All results and source pins</a></p></section>
<section id="misses"><h2>20 closest complete pitch and cross-slope misses</h2><p>Ranked by relative excess over 30° pitch or 8° cross-slope. Different sets can share a line. Distances use actual trial bases. ≤ indicates the closest cached segment where missing tiles prevent exact proof.</p>
<table><tr><th>Set</th><th>Miss °</th><th>Road m</th></tr>"""
    for r in z["frontier"]:
        d = r["road"]
        distance = str(d["m"]) if d["exact"] else "≤ " + str(r["known"])
        out += f'<tr><td>{r["shape"][:8]}<br>{link(r["shape"])}</td><td>{r["reason"]} {r["margin"]}</td><td>{distance}</td></tr>'
    out += "</table>" + details("Profiles and travel", dump(z["frontier"])) + "</section>"
    out += """<section id="checks"><h2>Earlier sites</h2><p>The previous corridor control reproduced at 473.78633930745355 m. Its crossing-free mapped route still has 80.4432867145063 m and 3.410357690058023 m gaps. Ohara crossings concern a separate approach. The archived Uonuma road index points back to the known road viewer. The works notice concerns city hall. The council and Niigata road indexes establish no winter right here.</p>
<p>Ajigasawa’s archived council index and December 2025 minutes did not close the 115.85731764297863 m and 1.0740069226426643 m gaps. No refused source was retried.</p>
<p>The earlier Ajigasawa search returned five documents. Including named volcanoes selects 岩木山 (1,624.62 m), 4,762.19 m from the lift top. Two verified Commons photos are on the corrected card. The 八ッ楯山 search returned a busy error and its photo remains unknown. No named summit established for the Uonuma triple. Three verified 守門岳 photos remain on the original card.</p>"""
    out += details("Source receipts", dump(z["sources"])) + "</section>"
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

    name = "b71_r22"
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
