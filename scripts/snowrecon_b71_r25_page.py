"""Render the Honshu packet without external imagery on the report itself."""

from snowrecon_b71_r19_page import site, table, details, dump, escape, json, Path, towns
from snowrecon_dossiers import navigation

P = Path("docs/snowrecon_b71_r25.json")


def link(h):
    return f'<a class="plot-open" href="index.html?plot=D-b71_r25-{h}#snowrecon-dossier-b71_r25">Open on map</a>'


def render(z):

    out = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Honshu 25 · Road corridors</title>
<style>*{box-sizing:border-box}body{max-width:940px;margin:auto;padding:16px;background:#f3f6f4;color:#153938;font:16px/1.5 system-ui;overflow-wrap:anywhere}header{border-top:5px solid #15735f;padding-top:14px}h1,h2{font:600 clamp(1.65rem,5vw,2.6rem)/1.2 Georgia;margin:15px 0}h3{margin-bottom:3px}section,article{margin:14px 0;padding:14px;background:white;border:1px solid #cfddd9;border-radius:16px}article{background:#fcfdfb}a,button{color:#006657}button,nav a{display:inline-block;border:1px solid #97b7ac;border-radius:24px;font:600 14px system-ui;background:white;padding:10px;margin:2px;text-decoration:none}button[aria-pressed=false]{text-decoration:line-through;opacity:.65}svg{display:block;width:100%;max-height:415px;background:#e9f1ed;border-radius:12px}text{font:bold 14px system-ui;stroke:white;stroke-width:3;paint-order:stroke}strong{color:#943710}small{letter-spacing:.04em}table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:14px}td,th{text-align:left;vertical-align:top;border-bottom:1px solid #dde8e4;padding:8px 3px}td:first-child,th:first-child{width:30%}details{border-top:1px solid #dde8e4}summary{cursor:pointer;padding:12px 1px;font-weight:600}pre{font-size:13px;white-space:pre-wrap}.jump{position:sticky;top:0;background:#f3f6f4}#packet a{font-weight:bold}</style>
<header><small>SNOWRECON / HONSHU 25</small><h1>Uonuma · survey pass</h1>
<p><strong>Survey pass, pre-report items open: affiliation, winter access, rights and valuation.</strong> No verified lead.</p></header>
<nav><a href="#road">Routes</a><a href="#scope">Census</a><a href="#misses">Near misses</a><a href="#checks">Earlier plots</a></nav><main>"""
    out += """<section id="road"><h2>魚沼市 · two layouts on one pair</h2>
<p>The natural descent ends at the lift base. It starts about 561 m beyond the lift top. A modelled 779 m cat route connects the two high points inside the permitted footprint. Maximum model grades are 24.95° above and 20.29° below. The upper route includes short links from grid centres to the endpoints. The short links pass the 24.95° screen. On the complete upper route the finer native profile reaches 34.48537480366665°. This is a warning and penalty. It exceeds the modelled grade and is below 35°.</p>
<p>Both lots carry the descent. The lift lot alone returns 118.7555392968884 m. The second lot carries 557.7260338726453 m of the return. All 25 adjoining lots were screened. A 142.94692138389104 m² protection overlap on the lift lot is 1.0340670665566027 m wide and 1.0337207892675708 m deep. It stays intact. The additional planning overlays are shown below.</p>
<p><strong>Exposure warning.</strong> 20.33% of this terrain exceeds 35°. Longest sustained section 96.21 m on the site and 39.97 m along the reference descent. Run 143 A4 traces steep terrain into the routes. The tree adjustment is sensitive to forest cover and provides no safety clearance. One missing perimeter tile is listed in each record.</p>"""
    for h, x in z["newSites"].items():
        t = x["trial"]
        out += f"""<h3>Layout {1+int(h[-1])} · {x['road']['m']} m to GSI 国道</h3>{link(h)}
<p>Endpoint maximum grades {x['snaps'][0]['peak']}° and {x['snaps'][1]['peak']}°. Native profile {x['native']['m']} m with {x['native']['samples']} samples at intervals up to 1 m and no voids.</p>
<p>Lift gain {x['lift']['gain_m']} m. Median descent {t['median']} m, lower quartile {t['p25']} m, {t['votes']}/16 votes. Base snow {t['base']['cm']} cm. Return endpoint gap {x['endGap']} m. Top gap {x['topGap']} m before the cat connection.</p>
<p>Unmapped access gaps of {x['route']['gate']['connectors'][0]} m from the base and {x['route']['gate']['connectors'][1]} m to the GSI line flank a 7.11 m mapped trunk segment. Neither gap is a proven route.</p>
<table><tr><th>Runout target</th><th>Raw release m²</th><th>After tree discount m²</th><th>Max source °</th></tr>"""
        for name, a in x["flow"]["segments"].items():
            out += f"<tr><td>{name}</td><td>{a['raw']['releaseM2']}</td><td>{a['open']['releaseM2']}</td><td>{a['raw']['maxSlope'] or '—'}</td></tr>"
        out += (
            "</table>"
            + details(
                "Seven destinations · direct km and mapped route evidence",
                dump(x["travel"]) + dump(x["route"]),
            )
            + details("Lift, descent, lot roles and exposure", dump(x))
        )
    out += """<h3>Access · no continuous mapped approach</h3>
<p>The archived municipal works page (13 May 2026) points to route notices. The prefectural ledger page (1 September 2026) describes how to request drawings. Neither supplies a right across the gap. The city’s 2022–25 council indexes do not establish recognition. No application made.</p>
<p>The Niigata winter notice (lane 14, route252) gives 19 November 2026 at 15:00 as the closure start from 末沢 to the Fukushima border at 六十里越 and anticipates partial reopening in late April. The 2011 prefectural storm report (storm) records an avalanche blocking about 60 m of Route 252 in 大白川. The historical reports, MLIT winter and road records, and municipal disaster notices do not locate plowing or a closure at this exact approach.</p>
<p>Winter status is unknown for the base gap, mapped trunk, final gap and GSI point. The public road gate passes independently. Legal access, title type, deed, swap and lease limits, common control, availability and assessed value are unknown.</p>
<h3>Resort and land checks</h3>
<p>No mapped piste, lift or development intersects the pair. No mapped piste or lift crosses the modelled approach. Zero mapped buildings on site and six within 500 m. Affiliation and subdivision status remain unresolved. The seasonal screen includes the four areas below. The municipal Suhara page confirms ski use. Daily operation is unknown.</p>"""
    for distance, name in next(iter(z["context"].values()))["areas"]:
        out += f"<p>{escape(name)} · {distance} m</p>"
    out += """<p>Axiom and Nakamine have abandoned point tags only. Municipal tourism pages did not establish closure boundaries. GSI gazo2 and gazo3 returned 404. Lane 24 confirmed gazo1 and seamless imagery availability. No resort polygon inferred. No new peak photos required for this unreported pair. The existing 守門岳 credit remains on its original plot.</p>
<p>The protection overlap below uses the whole site after projection. The earlier per-lot figure above differs by about 0.0001 m². Forest plan and agricultural region are distinct overlays and cannot be added together.</p><table><tr><th>Overlay</th><th>Overlap m²</th></tr>"""
    for a in z["zone"]:
        out += f"<tr><td>{a['layer']}</td><td>{a['m2']}</td></tr>"
    out += """</table><p>None of the 12 official 2026 land-price points in Uonuma shares the pair’s district. Valuation stays unknown.</p>"""
    out += (
        details("Official reference point check", dump(z["price"]))
        + details(
            "Areas, former sites and neighbours",
            dump([z[k] for k in ("context", "former", "land", "neighbours")]),
        )
        + details("Pinned checks", dump(z["zone"]) + dump(z["sources"]))
    )
    out += """</section><section id="scope"><h2>3,702 fresh sets · no qualifying lift</h2>
<p>Of the 862,766 untested groups in lane 24, 859,064 are in Uonuma and outside this continuation. All other groups were searched. None remain at the cap in any belt. Eleven additional GSI native tiles completed coverage after 3,121 cached trials. No archive restores or changes to the protected cache.</p>
<p>Free-base Run 140 used valid DEM1A samples within 1,000 m of confirmed roads. Five sets lack a valid corridor start and remain unresolved. No line reached the return test. The closest gain shortfall is 24.047887181434646 m. No discretion or footprint credit applied.</p>
<table><tr><th>First limit</th><th>南魚沼市<br>Former resorts</th><th>信濃町<br>Deep snow</th></tr>"""
    for reason in sorted(set().union(*z["counts"].values())):
        out += f"<tr><td>{escape(reason)}</td><td>{z['counts']['15226'].get(reason,0)}</td><td>{z['counts']['20583'].get(reason,0)}</td></tr>"
    out += (
        '</table><p><a href="snowrecon_b71_r25_search.json.gz">All 3,702 outcomes, exact figures and lot roles (gzip)</a></p>'
        + details("Tile receipts and overlap", dump([z[k] for k in ("dem", "roads", "overlap")]))
        + "</section>"
    )
    out += """<section id="misses"><h2>20 nearest profile misses per belt</h2><p>Sorted within each belt by relative excess at the first failed pitch or cross-slope gate. Sets can share an attempted line. All distances use its actual trial base. Minamiuonuma distances marked ≤ are upper bounds because GSI tile 16/58056/25465 returned 404. Shinano distances are proven. Attempted metres by lot are in the profiles below.</p>
<table><tr><th>Set</th><th>First miss °</th><th>Road m</th></tr>"""
    for r in z["frontier"]:
        d = r["road"]
        distance = str(d["m"]) if d["exact"] else "≤ " + str(r["known"])
        out += f'<tr><td>{r["k"]} · {r["shape"][:8]}<br>{link(r["shape"])}</td><td>{r["reason"]} {r["margin"]}<br>Cross {r["attempt"]["cross_deg"]}°</td><td>{distance}</td></tr>'
    out += "</table>" + details("Profiles and travel", dump(z["frontier"])) + "</section>"
    out += """<section id="checks"><h2>Earlier sites</h2><p>The previous corridor control reproduced at 473.78633930745355 m. Its crossing-free mapped route still has 80.4432867145063 m and 3.410357690058023 m gaps. Ohara crossings concern a separate approach. The archived Uonuma road index points back to the known road viewer. The works notice concerns city hall. The council and Niigata road indexes establish no winter right here.</p>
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

    name = "b71_r25"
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
