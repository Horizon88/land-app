"""Render the Honshu packet without external imagery on the report itself."""

from snowrecon_b71_r19_page import site, table, details, dump, escape, json, Path, towns
from snowrecon_dossiers import navigation

P = Path("docs/snowrecon_b71_r24.json")


def link(h):
    return f'<a class="plot-open" href="index.html?plot=D-b71_r24-{h}#snowrecon-dossier-b71_r24">Open on map</a>'


def render(z):

    out = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Honshu 24 · Road corridors</title>
<style>*{box-sizing:border-box}body{max-width:940px;margin:auto;padding:16px;background:#f3f6f4;color:#153938;font:16px/1.5 system-ui;overflow-wrap:anywhere}header{border-top:5px solid #15735f;padding-top:14px}h1,h2{font:600 clamp(1.65rem,5vw,2.6rem)/1.2 Georgia;margin:15px 0}h3{margin-bottom:3px}section,article{margin:14px 0;padding:14px;background:white;border:1px solid #cfddd9;border-radius:16px}article{background:#fcfdfb}a,button{color:#006657}button,nav a{display:inline-block;border:1px solid #97b7ac;border-radius:24px;font:600 14px system-ui;background:white;padding:10px;margin:2px;text-decoration:none}button[aria-pressed=false]{text-decoration:line-through;opacity:.65}svg{display:block;width:100%;max-height:415px;background:#e9f1ed;border-radius:12px}text{font:bold 14px system-ui;stroke:white;stroke-width:3;paint-order:stroke}strong{color:#943710}small{letter-spacing:.04em}table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:14px}td,th{text-align:left;vertical-align:top;border-bottom:1px solid #dde8e4;padding:8px 3px}td:first-child,th:first-child{width:30%}details{border-top:1px solid #dde8e4}summary{cursor:pointer;padding:12px 1px;font-weight:600}pre{font-size:13px;white-space:pre-wrap}.jump{position:sticky;top:0;background:#f3f6f4}#packet a{font-weight:bold}</style>
<header><small>SNOWRECON / HONSHU 24</small><h1>Uonuma · the return connects</h1>
<p>Confirmed public road within 183 m. Winter access and affiliation unresolved. No verified lead.</p></header>
<nav><a href="#road">Routes</a><a href="#scope">Census</a><a href="#misses">Near misses</a><a href="#checks">Earlier plots</a></nav><main>"""
    out += """<section id="road"><h2>魚沼市 · two layouts on one pair</h2>
<p>The natural descent ends at the lift base. It starts about 561 m beyond the lift top. A modelled 779 m cat route connects the two high points inside the permitted footprint. Maximum model grades are 24.95° above and 20.29° below. The upper route includes short links from grid centres to the endpoints. Their grades are unresolved.</p>
<p>Both lots carry the descent. The lift lot alone returns 118.7555392968884 m. The second lot carries 557.7260338726453 m of the return. All 25 adjoining lots were screened. A 142.94692138389104 m² protection overlap on the lift lot is 1.0340670665566027 m wide and 1.0337207892675708 m deep. It stays intact. Other mapped conservation overlaps are zero.</p>
<p><strong>Exposure warning.</strong> 20.33% of this terrain exceeds 35°. Longest sustained section 96.21 m on the site and 39.97 m along the reference descent. Run 143 A4 traces steep terrain into the routes. The tree adjustment is sensitive to forest cover and provides no safety clearance. One missing perimeter tile is listed in each record.</p>"""
    for h, x in z["newSites"].items():
        t = x["trial"]
        out += f"""<h3>Layout {1+int(h[-1])} · {x['road']['m']} m to GSI 国道</h3>{link(h)}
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
    out += """<h3>Winter access remains unresolved</h3>
<p>Niigata’s restriction table (source22, row 2) lists Route 252 from 大白川 to 六十里越トンネル. The spring clearance notice (2), district plowing record (5), prefectural plan (7) and road map index (15) do not establish maintenance at the measured point, permission or winter rights. The municipal timeout and archive redirects remain unknown.</p>
<h3>Resort and development checks</h3><p>No mapped piste or lift intersects the site or modelled approach. No mapped development or building on site. Six buildings within 500 m. Four mapped ski areas within 15 km including seasonal operations. Scheduling remains unresolved. Former areas have point evidence only from lane 6. Both GSI imagery layers responded. No boundary inferred.</p>
<p>Common control, title type, deed restrictions, resort or club affiliation, subdivision status, assessed value and sale status are unknown. No registry check. Peak photos are outside scope for this unreported pair.</p>"""
    out += details(
        "Areas, former sites and neighbours",
        dump([z[k] for k in ("context", "former", "members", "land", "neighbours")]),
    ) + details("Source receipts", dump([z[k] for k in ("sources", "roadTile", "worldCover")]))
    out += """</section><section id="scope"><h2>1,449,723 connected sets</h2>
<p>23 cached archives verified before and after screening. No restores. 47,243 records match prior work or another union. 1,402,480 fresh sets. G02-22 v2 uses 182.7093405229941 cm at cell elevation. Hectares below cover passing cells clipped to N03 boundaries. Zero passing cells does not resolve missing snow observations.</p>
<table><tr><th>Town</th><th>Passing cells</th><th>Unknown</th><th>Pass ha</th><th>Fresh sets</th></tr>"""
    for k, a in z["towns"].items():
        out += f"<tr><td>{a['name']}</td><td>{a['passing']}</td><td>{a['unknown']}</td><td>{a['hectares']:,.2f}</td><td>{a['counts'][0]:,}</td></tr>"
    out += "</table>" + details("Exact hectares, road coverage and exclusions", dump(z["towns"]))
    out += """<p>Only witnessed GSI public roads count. Missing road coverage is unresolved. The full Chubu extract was unavailable. Only hashes with prior building and piste evidence entered the graph there. The census covers evidenced corridors, with incomplete coverage outside them.</p>
<p>The first 60,000 ranked searches all fall in Uonuma. 862,766 remain untested at the cap. Missing DEM1A samples were never filled. An incomplete low relief bound cannot exclude a set. A missing valid corridor start is unresolved. A pitch, clearance or cross-slope miss describes only the valid sampled lines. No discretion applied. No failed lift earns footprint credit.</p>
<p>None of the 60,000 sets produced a qualifying lift. The closest gain miss was 14.1001314564121 m below the 80 m requirement. The best failed clearance was 9.745055556216908 m against 10 m. The closest length miss was 2.6786250536299008 m. These misses cannot use vertical discretion.</p>"""
    out += "<table><tr><th>Search result</th><th>Sets</th></tr>"
    for reason, count in z["results"].items():
        out += f"<tr><td>{escape(reason)}</td><td>{count:,}</td></tr>"
    out += "</table>"
    out += details(
        "Bounds and search outcomes", dump(z["bounds"]) + dump(z["results"]) + dump(z["format"])
    )
    for ext, label in [
        ("census.json.gz", "Municipalities and lot index"),
        ("groups.bin.gz", "Frozen groups (51 MiB)"),
        ("native.json.gz", "Per-lot bounds and DEM pins"),
        ("ledger.bin.gz", "Bound outcomes"),
        ("search.json.gz", "Search results and role masks"),
    ]:
        out += f'<p><a href="snowrecon_b71_r24_{ext}">{label}</a></p>'
    out += """</section>
<section id="misses"><h2>20 closest replayed pitch and cross-slope misses</h2><p>Ranked by the first failed profile gate, using relative excess over 30° pitch or 8° cross-slope. The closest pitch miss reaches 30.092952800510332° and also has 16.833903915641443° cross-slope. The 20 sets share two distinct lines. All 20 base distances are proven. Each replay uses a complete profile. Missing pixels elsewhere on a site remain unresolved. Distances use actual trial bases.</p>
<table><tr><th>Set</th><th>First miss °</th><th>Road m</th></tr>"""
    for r in z["frontier"]:
        d = r["road"]
        distance = str(d["m"]) if d["exact"] else "≤ " + str(r["known"])
        out += f'<tr><td>{r["shape"][:8]}<br>{link(r["shape"])}</td><td>{r["reason"]} {r["margin"]}<br>Cross {r["attempt"]["cross_deg"]}°</td><td>{distance}</td></tr>'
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

    name = "b71_r24"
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
