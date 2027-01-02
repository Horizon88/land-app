"""Honshu 28 mobile report with one main viewer link per trial."""

from pathlib import Path
import json
from html import escape
from snowrecon_dossiers import navigation
from snowrecon_b71_r19_page import details, dump, table

P = Path("docs/snowrecon_b71_r28.json")


def link(h, lane="b71_r28"):
    return f'<a class="plot-open" href="index.html?plot=D-{lane}-{h}#snowrecon-dossier-{lane}">Open on map</a>'


def sites(z):
    out = """<section id="sites"><h2>Seven Uonuma alternatives</h2>
<p>All seven close the loop within the original lots. The native search used eight neighbouring pixel centres, checked both endpoint links and tested every chord at intervals no longer than one metre. Maximum absolute grade 25°. No smoothing or waiver.</p>
<p>Each map traces the lift, cat connection and descent. Public road distances marked ≤ are upper bounds. The sites share land. These are alternative survey passes with checks open. No verified lead.</p>"""
    for h, x in z["newSites"].items():
        t = x.get("trial", {})
        d = x["road"]
        rd = ("" if d["exact"] else "≤ ") + str(d["upperM"])
        cat = x["cat"]
        trace = cat["trace"]
        before = x.get("original")
        connection = (
            (
                f"Previous path peaked at {before['peak']}° with {before['overM']} m above 25°."
                if before
                else "No previous upper path."
            )
            + f" Native route {trace['m']} m. Maximum {trace['peak']}°. Zero metres over 25°. Both endpoint gaps 0 m."
        )
        if "option" in x:
            opt = x["option"]["trace"]
            connection += f" Optional third lot shortens the connection to {opt['m']} m at {opt['peak']}°. No extra lot needed."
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
        out += f"""<article><small>{len(x['group'])} LOTS / {h[:8]}</small><h3>Cat route feasible · {escape(x['status'])}</h3>
<p>Public road {rd} m · Return median {t.get('median','unknown')} m · P25 {t.get('p25','unknown')} m · {t.get('votes',0)}/16 votes</p>
<p>{connection}</p>
{link(h)}{details("Rules 1–10",table(["Rule","Evidence"],rules))}
{details("Route roles, lift / descent / cat metres and travel",dump([x.get('roles'),x['travel']]))}
{details("Grades, avalanche exposure and terrain evidence",dump(x))}</article>"""
    return out + details("Whole neighbours, land and resort checks", dump(z["context"])) + "</section>"


def render(z):
    out = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Honshu 28 · Native cat routes</title>
<style>
*{box-sizing:border-box}body{background:#f4f7f5;color:#172f36;max-width:920px;margin:auto;padding:14px;font:16px/1.5 system-ui;overflow-wrap:anywhere}
header{border-top:5px solid #027060;padding:1.3rem 0}small{letter-spacing:.1em;font-size:12px;font-weight:bold}h1,h2{font:600 2rem/1.15 Georgia;margin:.45em 0}h2{font-size:1.55rem}
section{border:1px solid #cfddda;border-radius:14px;background:white;margin-bottom:16px;padding:15px}a{color:#006758}
table{width:100%;table-layout:fixed;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}td,th{border-bottom:1px solid #d8e4df;text-align:left;padding:10px 3px;vertical-align:top}
summary{cursor:pointer;padding:10px 0;font-weight:600}pre{white-space:pre-wrap;font:13px/1.45 monospace}
main .plot-open,nav a{display:inline-block;border-radius:9px;background:#e6f3ee;padding:10px 8px;margin:4px 0;text-decoration:none;font-weight:600}strong{color:#963f16}article{padding:10px 0;border-top:1px solid #d8e4df}article h3{margin:6px 0}article p{margin:5px 0}
</style><header><small>SNOWRECON / HONSHU 28</small><h1>Native cat routes</h1>
<p>Seven native routes and 80,000 Yamagata lift searches. <strong>No new verified lead.</strong> The existing Uonuma pair remains frozen.</p>
<nav><a href="#sites">Routes</a> <a href="#towns">Town ledger</a> <a href="#misses">20 misses</a></nav></header><main>"""
    out += sites(z)
    out += """<section id="towns"><h2>103,133 held lots</h2>
<p>GSI public centreline evidence within 1,000 m releases a lot for land screening. A closer road may exist where tiles are missing. All road distances in the corridor census are upper bounds. Two tentative exclusions were returned to unproven after checking unseen tile edges with a 2 m allowance.</p>"""
    out += table(
        ["Town", "Released", "Beyond 1 km", "Unproven"],
        [(x["name"], *x["held"]) for x in z["towns"].values()],
    )
    out += "<h2>Connected sets</h2><p>Each connected combination of up to five permitted lots with a corridor member enters once. Bound and coverage decisions are indexed by the frozen graph. Before lift testing, compare surviving unions and lot lists with earlier searches. A profile failure in incomplete data leaves the unsampled terrain unresolved.</p>"
    for k, x in z["towns"].items():
        out += f"""<h3>{x['name']}</h3><p>{x['sets']:,} combinations · {x['searches']:,} lift searches · {x['untested']:,} untested at cap</p>"""
        out += details("Outcomes and first measured limits", dump(x))
    out += f"""<p>All {z['votes']['return']:,} lift lines that reached return testing fell short. The best median drop was 134.14402031702568 m in Tsuruoka and 32.55061624279995 m in Okura. Both fall outside the 5 m discretion window below 150 m.</p>
<p>G02-22 floor 172 + 10.709340522994108 cm. Every tested base needs passing snow. A single vertical miss within 5 m can be considered only above the floor. No waiver applied. {z['gainSets']:,} sets within 5 m of lift gain, closest shortfall {z['closestGain']} m. Every additional limit appears with the line.</p>
<p>The 80,000-search budget went to the released land. All 778,941 untested former-town rows remain queued with refreshed bounds. All 81 previously unavailable DEM keys were obtained. No northern archives requested.</p>
<p><a href="snowrecon_b71_r28_census.json.gz">Road evidence and graph</a> · <a href="snowrecon_b71_r28_bounds.json.gz">Native bounds</a> · <a href="snowrecon_b71_r28_search.json.gz">Trial margins and votes</a></p>"""
    out += (
        details("Former towns and acquisition totals", dump([z["remaining"], z["budget"]]))
        + "</section>"
    )
    out += """<section id="misses"><h2>20 nearest profile misses</h2><p>Ordered by excess relative to the 8° cross-slope or 30° pitch limit, then union hash. Map links show attempted lift lines. Different sets can share a line. Distances marked ≤ are upper bounds. Attempted line lengths give no lot credit.</p>"""
    for j, x in enumerate(z["frontier"], 1):
        d = x["road"]
        rd = str(d["m"]) if d["exact"] else "≤ " + str(x["known"])
        name = "Cross-slope" if x["reason"] == "cross" else "Pitch"
        out += f"""<article><small>TRIAL {j:02} / {x['shape'][:8]}</small><h3>{name} miss · {x['margin']}°</h3>
<p>Pitch {x['attempt']['min_deg']}° to {x['attempt']['max_deg']}° · Cross-slope {x['attempt']['cross_deg']}°</p>
<p>{x["coverage"]} · Road {rd} m · {len(x['group'])} lots · {x['snow']['cm']} cm base snow</p>
{link(x['shape'])}{details("Profile, attempted metres, road proof and travel",dump(x))}</article>"""
    out += (
        '</section><section id="frozen"><h2>Existing survey pair</h2><p>'
        + escape(z["freeze"])
        + ". Affiliation, winter maintenance and rights remain unknown. No new checks.</p>"
        + link(z["frozenID"], "b71_r26")
    )
    out += details("Source pins, archive scope and overlap", dump([z["pins"], z["overlap"]]))
    out += "</section></main><footer>GSI · MLIT · MOJ · © OpenStreetMap contributors<br>Unresolved items are listed with the sources tried.</footer></html>"
    return navigation(P.with_suffix(".html"), out)


if __name__ == "__main__":
    from snowrecon_dossiers import OUT, SOURCES, honshu20, install

    name = "b71_r28"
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
