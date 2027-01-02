"""Render only from published evidence. Each map target is a measured lift."""

from snowrecon_b71_r19_page import table, details, dump, site, towns, escape, json, math, Path
from snowrecon_dossiers import navigation

P = Path("docs/snowrecon_b71_r20.json")
notes = {
    "15225": "Ohara is 1,102.1348679988441 m from the single lot. No mapped operating-area hit on the site. The ski directory (ref116) omits Ohara. The resort site failed TLS and the city sitemap did not establish current operation. Neither omission proves closure. Crossing rights, grade separation, club ties and winter use are unknown.",
    "06322": "The prefectural restrictions describe 志津 to the district boundary (6,500 m) and 姥沢 to 志津 (5,400 m). The town snow notice and avalanche plan do not establish clearing here. September and December council minutes did not identify a recognized access route. December pp. 12–14 cover storm damage and plow dispatch. Junction status, winter access and rights remain unknown.",
    "02321": "Route 30 closes for 6.9 km from 鰺ヶ沢町芦萢町 to 鰺ヶ沢町長平町, 30 Nov 2026 at 17:00 through 20 Apr 2027 at noon. Junction inclusion is unknown. The November reopening notice concerns storm repairs on 中村長平線. Municipal maintenance and hazard pages do not verify the 115.85731764297863 m and 1.0740069226426643 m gaps. The Aomori Spring map shows no site hit (624.1580166313023 m away). Shuttle and facility pages do not establish boundaries or control.",
    "review": "One Uonuma hill, two drawings. Neither qualifies for a normal pass. The nearest mapped ski area is Ohara, 3,924.962096051069 m away. No mapped building or resort hit on either set. Winter use, title, easements, club ties, assessed value and sale status are unknown.",
}


def crossing(z):
    a = z["access"]
    d = z["sites"]["15225"]
    paths = [("Access", d["route"]["line"], "#176595"), ("Lift", d["lift"]["line"], "#007456")]
    colors = {"unknown": "#aa5100", "operating": "#a81d4b", "disused": "#606970"}
    for t in a["features"]:
        paths.append((t["kind"], t["line"], colors[t["status"]]))
    b = d["base"]["point"]
    end = d["route"]["target"]

    def loc(p):
        return ((p[0] - b[0]) * math.cos(math.radians(b[1])), b[1] - p[1])

    x, y = zip(*(loc(p) for _, line, _ in paths for p in line), loc(b), loc(end))
    scale = 346 / max(max(x) - min(x), max(y) - min(y))

    def path(seq):
        return "M" + " L".join(
            "%.3f %.3f" % (27 + (i - min(x)) * scale, 27 + (j - min(y)) * scale)
            for i, j in map(loc, seq)
        )

    out = '<svg viewBox="0 0 400 400" role="img" aria-label="Ohara infrastructure and mapped approach, north up">'
    buttons = ""
    for k, title in [
        ("Access", "Approach"),
        ("Lift", "Site lift"),
        ("downhill", "Pistes"),
        ("chair_lift", "Chairs"),
    ]:
        out += f'<g id="ski{k}" fill="none" stroke-width="3">'
        for name, line, color in paths:
            if name == k:
                out += f'<path d="{path(line)}" stroke="{color}"/>'
                if k == "Access":
                    out += f'<path d="{path([b,line[0]])} {path([line[-1],end])}" stroke="{color}" stroke-dasharray="4 4"/>'
        out += "</g>"
        buttons += f'<button aria-pressed="true" aria-controls="ski{k}">{title}</button>'
    return (
        out
        + "</svg>"
        + buttons
        + "<p>North up · Blue approach with dashed gaps · Green site lift · Amber ski features with unknown individual operating status.</p>"
        + table(
            ["Ohara · OSM way", "Feature", "Status"],
            [(t["way"], t["kind"], t["status"]) for t in a["features"]],
        )
    )


def photo(z, k):
    q = z["peaks"][k]
    s = q["summit"]
    url = next(t["url"] for t in z["public"] if t["name"] == "peak" + k)
    return f"""<figure><a href="{url}"><img width="256" height="256" alt="{s['name']} aerial photograph" src="data:image/jpeg;base64,{q['jpeg']}"></a><figcaption>{s['name']} · {s['m']:.1f} m from the first lift top to the nearest named OSM peak. Summit vicinity only. Ground view and visibility unknown. <a href="https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html">GSI · 地理院タイル 全国最新写真（シームレス）</a></figcaption></figure>"""


def render(z):
    out = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Honshu 20 · Winter access</title>
<style>*{box-sizing:border-box}body{max-width:940px;margin:auto;padding:16px;background:#f3f6f4;color:#153938;font:16px/1.5 system-ui;overflow-wrap:anywhere}header{border-top:5px solid #15735f;padding-top:14px}h1,h2{font:600 clamp(1.65rem,5vw,2.6rem)/1.2 Georgia;margin:15px 0}h3{margin-bottom:3px}section,article{margin:14px 0;padding:14px;background:white;border:1px solid #cfddd9;border-radius:16px}article{background:#fcfdfb}a,button{color:#006657}button,nav a{display:inline-block;border:1px solid #97b7ac;border-radius:24px;font:600 14px system-ui;background:white;padding:10px;margin:2px;text-decoration:none}button[aria-pressed=false]{text-decoration:line-through;opacity:.65}svg{display:block;width:100%;max-height:415px;background:#e9f1ed;border-radius:12px}text{font:bold 14px system-ui;stroke:white;stroke-width:3;paint-order:stroke}strong{color:#943710}small{letter-spacing:.04em}table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:14px}td,th{text-align:left;vertical-align:top;border-bottom:1px solid #dde8e4;padding:8px 3px}td:first-child,th:first-child{width:30%}details{border-top:1px solid #dde8e4}summary{cursor:pointer;padding:12px 1px;font-weight:600}pre{font-size:13px;white-space:pre-wrap}.jump{position:sticky;top:0;background:#f3f6f4}#packet a{font-weight:bold}figure{margin:16px 0}img{max-width:100%;height:auto;border-radius:12px}figcaption{font-size:14px}</style>
<header><small>SNOWRECON / HONSHU 20</small><h1>Five crossings on the way to Ohara</h1><p>No mapped detour clears the ski infrastructure. Across 421 queued sets, one more hill needs road review. No new passes or leads.</p></header>
<nav><a href="#t15225">Uonuma</a><a href="#t06322">Nishikawa</a><a href="#t02321">Ajigasawa</a><a href="#treview">Road review</a><a href="#keys">Key log</a></nav><main>"""
    for k in ("15225", "06322", "02321", "review"):
        out += f'<section id="t{k}"><h2>{towns.get(k,"Road review · 魚沼市")}</h2><p>{notes[k]}</p>'
        if k == "15225":
            out += (
                crossing(z)
                + """<p>OpenSkiMap lists Ohara as operating. The nearby OSM lines match its three downhill pistes and two chairs by position and counts. Their tags do not confirm current operation.</p>
<h3>Alternatives · none found</h3><p>Removing all five features and the 39 lots they touch disconnects the local OSM route. Even minimizing distinct crossings gives five on the same 2,979.525715529675 m approach across six affected lots. The single lot has gaps of 182.08982898203294 m and 1.3966562310469517 m. The three-lot base gap is 182.0898287202075 m.</p>
<p>Raw access release area is 29,385 m². With 1,031 missing samples, adjusted exposure is unknown. No terrain fills. No inferred boundary.</p>
<p>The directed OSM search uses ways meeting ±0.08° longitude and ±0.06° latitude around the base. The separate 48-tile GSI network has 1,893 segments and no continuous exact-vertex route, even including minor classes. Its nearest start is 182.93161528517732 m away. Only confirmed public roads count for the gate.</p>"""
            )
            out += details("Route and crossing evidence", dump(z["access"]))
        out += photo(z, k)
        for key, d in z["sites"].items():
            if key == k or k == "15225" and key == "alternate" or k == "review" and d["source"] == 20:
                if k == "review":
                    out += f"<p>Road {d['distance']} m · distance penalty {d['penalty']} m above 1,000 m.</p>"
                out += site(d, z).replace("b71_r19", "b71_r20")
        out += "</section>"
    out += """<section id="keys"><h2>421 sets accounted for</h2><p>277 failures, 139 unresolved native voids, two relief exclusions, two unresolved coarse gaps and one road review. No untouched sets or outstanding keys. Component counts before combining earlier evidence were 280 failures, 140 void holds and one road review. The two road drawings count once.</p>
<p>982 ranked keys in batches of at most 60, then 45 road keys. No downloads below 6 GiB. Work paused when free space fell below 5 GiB and resumed above 15 GiB. No shared data removed. No discretion applied. A sole vertical miss within 5 m requires a start above the snow floor and both return quantiles within tolerance.</p>"""
    out += (
        details("Ranked log · 982 keys", table(["Key", "Completed", "Users"], z["ranked"]))
        + details("Disk readings · UTC and bytes", dump(z["disk"]))
        + details("Road proofs and smaller sets", dump(z["proofs"]))
    )
    out += (
        "<h2>20 nearest new misses</h2><p>Sorted by relative shortfall. Values are measured against each screen, including the 145 m native relief ceiling test.</p>"
        + "<table><thead><tr><th>Shape</th><th>Screen</th><th>Measured</th><th>Miss</th></tr></thead><tbody>"
    )
    for r in z["frontier"]:
        h = r["shape"]
        out += f'<tr><td>{h[:10]}<br><a class="plot-open" href="index.html?plot=D-b71_r20-{h}#snowrecon-dossier-b71_r20">Open on map</a></td><td>{escape(r["reason"])} · {escape(r["basis"])}</td><td>{r["actual"]}</td><td>{r["margin"]} {r["unit"]}</td></tr>'
    out += "</tbody></table>"
    out += details("Frontier evidence and travel", dump(z["frontier"])) + details(
        "Source receipts", dump(z["public"] + z["previous"])
    )
    out += "<p>© OpenStreetMap contributors · Geofabrik · OpenSkiMap · GSI. <a href=\"snowrecon_b71_r20.json\">Full ledger</a> · <a href=\"snowrecon_b71_r19.html\">Earlier drawings</a></p></section></main><footer>Unresolved items are listed with the sources tried.</footer><script>document.querySelectorAll('button').forEach(b=>b.onclick=()=>{const on=b.getAttribute('aria-pressed')==='true';b.setAttribute('aria-pressed',String(!on));document.getElementById(b.getAttribute('aria-controls')).style.display=on?'none':''})</script></html>"
    return navigation(P.with_suffix(".html"), out)


if __name__ == "__main__":
    P.with_suffix(".html").write_text(render(json.loads(P.read_bytes())))
