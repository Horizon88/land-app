"""Honshu 27 mobile report with one main viewer link per trial."""

from pathlib import Path
import json
from html import escape
from snowrecon_dossiers import navigation
from snowrecon_b71_r19_page import details, dump, table

P = Path("docs/snowrecon_b71_r27.json")


def link(h, lane="b71_r27"):
    return f'<a class="plot-open" href="index.html?plot=D-{lane}-{h}#snowrecon-dossier-{lane}">Open on map</a>'


def sites(z):
    out = f"""<section id="sites"><h2>Uonuma · {len(z['newSites'])} reduced alternatives</h2>
<p>{z['results']['fit']} sets contained qualifying lift lines. Each of the {sum(z['votes'].values())} lines received a 16-frame return test. The table counts lines, including repeated routes across different land sets. No extra land earns area credit.</p>
{table(['Line outcome','Lines'],z['votes'].items())}
<p>Routes that reduce to the existing pair inherit its frozen verdict. Each other footprint appears once below. The map shows its attempted lift. A terrain witness has a mapped upper connection on the 3 m grid. Native grade spikes, access and legal checks remain open. No new pass or lead.</p>
<p><a href="snowrecon_b71_r27_returns.json.gz">Every line, return vote, shortfall and reduction</a></p>"""
    for h, x in z["newSites"].items():
        t = x.get("trial", {})
        d = x["road"]
        rd = ("" if d["exact"] else "≤ ") + str(d["upperM"])
        cat = x["cat"]
        connection = "No upper connection established on the masked 3 m grid."
        if cat.get("feasible"):
            peak = cat["native"]["peak"]
            snap = max(s["peak"] for s in cat["links"])
            connection = f"Upper connection · grid maximum {cat['max_grade']}°, native maximum {peak}°, steepest end link {snap}°. The native profile exceeds 25°. Grade remains unresolved."
        near = {j for i in x["group"] for j in z["context"]["plots"][i]["adjoining"]} - set(x["group"])
        r = x.get("exposure")
        hazard = "Unresolved where the lift or return fails on reduction."
        if r:
            y = r["segments"]["return"]
            hazard = f"Over 35° on {r['share']:.2%} of footprint cells. Longest steep run {r['longest']} m. {r['unknown']} unknown cells. Above return, {y['raw']['releaseM2']} m² of potential release terrain, {y['sustainedCells']} sustained cells on return. Edge contact {y['edge']}, void contact {y['void']}. Raw 3 m D8, 500 m buffer, no forest adjustment. Avalanche warning."
        rules = [
            (
                1,
                f"{len(near)} adjoining lots within 5 m, whole parcel cache. See gaps and eligibility below.",
            ),
            (2, "Registry grouping unknown. Route metres by lot below. No extra capacity credited."),
            (
                3,
                f"One footprint. Lift gain {x['lift'].get('gain_m','unknown')} m. Public centreline {rd} m. Upper link and return ends in trace.",
            ),
            (4, hazard),
            (
                5,
                "MLIT permitted footprint, width and depth in land records. Partial coverage remains unresolved. No waiver.",
            ),
            (6, "GSI DEM1A without fills. US rule outside scope."),
            (
                7,
                "Winter maintenance, access rights, title limits, easements, availability, valuation and capacity unknown. GSI distance alone cannot settle these.",
            ),
            (8, "No new pick. No benchmark or gate change."),
            (9, "Seven direct distances from the base in the travel record. Winter drive unknown."),
            (
                10,
                f"Cached OSM and ski polygons. Inside or development hit {x['inside']}. Mapped buildings on lots {x['buildingHits']}. Resort or club affiliation, unmapped structures and high assessment unknown.",
            ),
        ]
        out += f"""<article><small>{len(x['group'])} LOTS / {h[:8]}</small><h3>{escape(x['status'])}</h3>
<p>Public road {rd} m · Return median {t.get('median','unknown')} m · P25 {t.get('p25','unknown')} m · {t.get('votes',0)}/16 votes</p>
<p>{connection}</p>
{link(h)}{details("Rules 1–10",table(["Rule","Evidence"],rules))}
{details("Route roles, lift / descent metres and travel",dump([x.get('roles'),x['travel']]))}
{details("Grades, avalanche exposure and terrain evidence",dump(x))}</article>"""
    return out + details("Whole neighbours, land and resort checks", dump(z["context"])) + "</section>"


def render(z):
    out = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Honshu 27 · Former ski towns</title>
<style>
*{box-sizing:border-box}body{background:#f4f7f5;color:#172f36;max-width:920px;margin:auto;padding:14px;font:16px/1.5 system-ui;overflow-wrap:anywhere}
header{border-top:5px solid #027060;padding:1.3rem 0}small{letter-spacing:.1em;font-size:12px;font-weight:bold}h1,h2{font:600 2rem/1.15 Georgia;margin:.45em 0}h2{font-size:1.55rem}
section{border:1px solid #cfddda;border-radius:14px;background:white;margin-bottom:16px;padding:15px}a{color:#006758}
table{width:100%;table-layout:fixed;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}td,th{border-bottom:1px solid #d8e4df;text-align:left;padding:10px 3px;vertical-align:top}
summary{cursor:pointer;padding:10px 0;font-weight:600}pre{white-space:pre-wrap;font:13px/1.45 monospace}
main .plot-open,nav a{display:inline-block;border-radius:9px;background:#e6f3ee;padding:10px 8px;margin:4px 0;text-decoration:none;font-weight:600}strong{color:#963f16}article{padding:10px 0;border-top:1px solid #d8e4df}article h3{margin:6px 0}article p{margin:5px 0}
</style><header><small>SNOWRECON / HONSHU 27</small><h1>Former ski towns</h1>
<p>80,000 new lift searches across the frozen inventory. <strong>No new verified lead.</strong> The existing Uonuma pair remains frozen.</p>
<nav><a href="#sites">Reduced routes</a> <a href="#towns">Town ledger</a> <a href="#misses">20 misses</a> <a href="#north">Tohoku</a></nav></header><main>"""
    out += sites(z)
    t = z["summary"]["15225"]["counts"]
    out += f"""<section id="towns"><h2>1,447,872 frozen rows</h2>
<p>{z['gainSets']} sets fell within 5 m of the 80 m lift gain threshold. All {z['gainLines']} lines in this band also failed pitch and cross-slope. The closest gain shortfall was {z['closestGain']} m. See the ledger for every line and base snow check.</p>
<p>Only 魚沼市 had untested sets after previous results and holds were accounted for. These are separate trials from the frozen pair. {t['untested at cap']:,} sets remain at the search cap.</p>
<p>Searches used the permitted footprint, a 300 m minimum inset span and a base within 1,000 m of confirmed public roads. The lowest observed corridor cell had to pass G02-22 at 172 + 10.709340522994108 cm. A relief bound below 140 m excludes a set only with complete native coverage. No grade waiver, vertical discretion or footprint credit applied. The pitch and cross-slope tests concern the lift. Steep terrain alone remains a warning.</p>
<p>{z['missingNative']} of {z['nativeKeys']} native keys were unavailable. {z['partial']:,} trials had incomplete coverage in a member or its halo. Sampled failures leave unsampled terrain unresolved. No DEM gaps were filled.</p>
<table><tr><th>Town</th><th>Base m</th><th>Rows</th><th>At cap</th></tr>"""
    for k, x in z["summary"].items():
        elevation = "unknown" if x["baseM"] is None else f"{x['baseM']:.2f}"
        out += f"<tr><td>{escape(x['name'])}<br>{k}</td><td>{elevation}</td><td>{x['rows']:,}</td><td>{x['counts']['untested at cap']:,}</td></tr>"
    out += "</table><p>Order follows highest recorded former base, relief, preference for 15–25° bound lines and fewer lots. View was unknown throughout. The ledger retains unrounded heights.</p>"
    for k, x in z["summary"].items():
        out += details(x["name"] + " · dispositions and land checks", dump(x))
    out += details("Measured first limits, including partial coverage", dump(z["results"]))
    out += '<p><a href="snowrecon_b71_r27_search.json.gz">Trial margins and lot roles</a> · <a href="snowrecon_b71_r24_ledger.bin.gz">Prior status bytes</a> · <a href="snowrecon_b71_r24_native.json.gz">Native bounds</a></p></section>'
    out += """<section id="misses"><h2>20 nearest profile misses</h2><p>Ordered by excess relative to the 8° cross-slope or 30° pitch limit, then union hash. Map links show attempted lift lines. Different sets can share a line. Distances marked ≤ are upper bounds. Attempted line lengths give no lot credit.</p>"""
    for j, x in enumerate(z["frontier"], 1):
        d = x["road"]
        rd = str(d["m"]) if d["exact"] else "≤ " + str(x["known"])
        name = "Cross-slope" if x["reason"] == "cross" else "Pitch"
        out += f"""<article><small>TRIAL {j:02} / {x['shape'][:8]}</small><h3>{name} miss · {x['margin']}°</h3>
<p>Pitch {x['attempt']['min_deg']}° to {x['attempt']['max_deg']}° · Cross-slope {x['attempt']['cross_deg']}°</p>
<p>{x["coverage"]} · Road {rd} m · {len(x['group'])} lots · {x['snow']['cm']} cm base snow</p>
{link(x['shape'])}{details("Profile, attempted metres, road proof and travel",dump(x))}</article>"""
    out += '</section><section id="north"><h2>Yamagata · coverage holds</h2><p>Neither archive has a confirmed corridor in the available road data. No connected set could be established. Missing road coverage remains unresolved.</p>'
    for k, x in z["other"].items():
        out += f"""<h3>{x['name']}</h3><p>{x['passing']} passing cells · {x['ha']['pass']:,.2f} ha. {x['flags']['no cached public corridor']:,} lots held. {x['missingKeys']:,} missing road tiles.</p>"""
    out += '<p><a href="snowrecon_b71_r27_census.json.gz">Cell atlas and road inventory</a></p><h2>Northern archives</h2><p>460,763.14 ha passed the snow screen. All 23 pins are absent. Morioka is skipped with zero passing cells. No northern parcel counts. Restore not run: gate closed.</p>'
    out += details("All three conditions and restore order", dump([z["conditions"], z["restoreOrder"]]))
    out += (
        '</section><section id="frozen"><h2>Existing survey pair</h2><p>'
        + escape(z["freeze"])
        + ". Affiliation, winter maintenance and rights remain unknown. No new checks.</p>"
        + link(z["frozenID"], "b71_r26")
    )
    out += details("Source pins, archive scope and overlap", dump([z["scope"], z["pins"], z["overlap"]]))
    out += "</section></main><footer>GSI · MLIT · MOJ · © OpenStreetMap contributors<br>Unresolved items are listed with the sources tried.</footer></html>"
    return navigation(P.with_suffix(".html"), out)


if __name__ == "__main__":
    from snowrecon_dossiers import OUT, SOURCES, honshu20, install

    name = "b71_r27"
    rows = honshu20(SOURCES[name])
    (OUT / (name + ".json")).write_text(json.dumps(rows, separators=(",", ":")) + "\n")
    p = OUT / "reports.json"
    p.write_text(json.dumps({name: name, **json.loads(p.read_text())}, indent=2) + "\n")
    p = OUT / "targets.json"
    data = json.loads(p.read_text())
    for row in rows:
        data["targets"]["D-" + name + "-" + row["id"]] = "dossier-" + name
    p.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
    page = P.with_suffix(".html")
    page.write_text(render(json.loads(P.read_bytes())))
    install(page)
