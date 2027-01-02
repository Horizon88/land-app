from park import *


P = E.parent / "report-ready/park-49025917"


def drawing():
    x, y, X, Y = g.bounds

    def pt(a, b):
        return f"{(a-x)*300/(X-x)+14:.2f},{(Y-b)*300/(Y-y)+14:.2f}"

    def coords(shape):
        return " ".join(pt(*v) for v in shape.coords)

    high = xy(*read(D / "reproduction.json")["high"]["point"])
    return f"""<svg viewBox="0 0 328 328" role="img" aria-label="Retained lot, native high cell and two mapped routes. North is up.">
<polygon fill="#e1ebe1" stroke="#436b59" stroke-width="1.4" points="{coords(g.exterior)}"/>
<polyline fill="none" stroke="#126d92" stroke-width="3" points="{coords(paths['cat'])}"/>
<polyline fill="none" stroke="#bd5310" stroke-width="2" points="{coords(line)}"/>
<g transform="translate({pt(*high)})"><circle r="4" fill="#203e32"/><text x="9" y="5" font-size="12">2,531.77 m</text></g>
<text x="290" y="38" font-size="12">N ↑</text></svg>"""


def detail():
    data = read(D / "evidence127.json")
    roads = []
    for v in data["chain"]:
        status = {
            "unknown": "Unknown",
            "not_winter_maintained": "No winter service · 4897",
        }.get(v["winter"], "Second priority")
        roads.append(
            f"<tr><td>{v['segment']}</td><td>{v['length_m']:,.2f}</td><td>{status}</td></tr>"
        )
    bands = []

    def span(s, key):
        x = s[key]
        return f"{x[0]:.1f}–{x[1]:.1f}" if x else "—"

    for s in data["avalanche_segments"]:
        bands.append(
            f"<tr><td>{s['start_m']:.0f}–{s['end_m']:.0f}</td><td>{s['area_m2']}</td><td>{span(s,'slope_deg')}</td><td>{span(s,'entry_drop_m')}</td></tr>"
        )
    return f"""<section><h2>Field evidence</h2>
<details><summary>Winter service by segment</summary>
<p>Follow the return stop toward US 89. The numbers identify TIGER road segments. County feature 4897 covers two of them. Winter service alone does not establish a public right.</p>
<table><thead><tr><th>Segment</th><th>Metres</th><th>Service</th></tr></thead><tbody>{''.join(roads)}</tbody></table></details>
<details><summary>Overhead terrain along the return</summary>
<p>Distance starts at the return head. Drop is from the potential source to first entry into a 50 m buffer. A zero drop means the source is already inside the buffer.</p>
<table><thead><tr><th>Path m</th><th>Area m²</th><th>Slope °</th><th>Drop m</th></tr></thead><tbody>{''.join(bands)}</tbody></table></details></section>"""


def build():
    url = "../../../index.html?plot=D-us-ends123-ee562611ab30baa4#snowrecon-dossier-us-ends123"
    (P / "index.html").write_text(
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Park County · 49025917401010000</title>
<style>
*{box-sizing:border-box}body{max-width:870px;margin:auto;padding:24px 20px 56px;background:#faf9f4;color:#213d33;font:16px/1.52 system-ui}a{color:#135f73}header{display:flex;flex-wrap:wrap;align-items:center;gap:12px;justify-content:space-between}header a{background:#164934;color:white;font-weight:650;padding:11px 18px;border-radius:7px;text-decoration:none}h1{font:600 clamp(27px,4vw,42px)/1.15 Georgia;margin:22px 0}h2{font:600 23px Georgia;margin:18px 0 8px}small{font-size:13px}figure{margin:0}svg{display:block;width:100%;max-width:370px}section{border-top:1px solid #bdcbbf;margin:22px 0}p{margin:8px 0}strong{color:#793509}.columns{display:grid;grid-template-columns:1fr 1.2fr;gap:20px;align-items:center}.status{font:13px monospace;overflow-wrap:anywhere}figcaption{font-size:14px} @media(max-width:640px){.columns{display:flex;flex-direction:column}figure{width:100%}}
summary{cursor:pointer;font-weight:600;color:#135f73;padding:12px 0}table{width:100%;border-collapse:collapse;font:13px/1.4 system-ui;font-variant-numeric:tabular-nums}td,th{padding:7px 3px;border-bottom:1px solid #bdcbbf;text-align:left}th{background:#e1ebe1}</style>
<header><small>Park County, Montana<br>49025917401010000 · 2 Jan 2027</small><a class="plot-open" href='"""
        + url
        + """'>Open on map ↗</a></header>
<h1>Terrain and capacity met on 1 m lidar (steep review)</h1>
<p><strong>Open:</strong> legal passage, winter access, title restrictions, permits, sale status, indirect resort or club ties and avalanche exposure.</p>
<p class="status">report_ready_with_stated_unknowns</p>
<div class="columns"><figure>"""
        + drawing()
        + """<figcaption>Retained boundary · <b style="color:#126d92">cat route</b> · <b style="color:#bd5310">return</b>. The high point is inside the northwest corner.</figcaption></figure>
<div><h2>One lot, 29 qualifying stops</h2>
<p>The return drops 153.73 m. Its start is 257.17 m above the 2,119.18 m snow floor from nine stations (r² 0.8351). Supported vertical is 410.66 m, with 3.86 modeled days.</p>
<p>Four edges and four corners were checked. None of the adjoining parcels matched the recorded group. A 6.497 m public overlap was trimmed and a 0.965 m overlap retained.</p></div></div>
<section><h2>Winter access breaks down near the lot</h2>
<p>The stop is 386.13 m from Quaking Ash Road. No right of passage was found across that gap. The mapped chain continues 13.42 km to US 89. Park County identifies a section as unmaintained for winter travel. Farther down, Cinnabar Basin Road has second-priority winter maintenance. The gap lies on land recorded to a ranch entity. Two later segments cross mapped federal rights-of-way for 705.48 m and 64.76 m. Neither crossing establishes a public right over the gap.</p></section>
<section><h2>Avalanche review · unresolved</h2>
<p>8.71% exceeds 35°, with a longest sustained section of 176.70 m. Both routes avoid sustained steep ground. Of 500 m² of potential overhead source terrain, 272 m² flows toward the 250–300 m section measured from the return head. This screening does not predict runout. The <a href="https://www.mtavalanche.com/">Gallatin National Forest Avalanche Center</a> covers this lot in its Southern Gallatin Range zone.</p></section>
<section><h2>Land and resort checks</h2>
<p>One ranch entity record. No subdivision, survey certificate, improvement or high-value flag. The closest mapped operating run is 28.42 km away. Direct entity and mailing comparisons found no match. Permit boundaries, leases and indirect control remain unresolved.</p>
<p>No mapped conservation easement appeared in the checked envelopes. A federal forest withdrawal covers the lot and both routes. An inventoried roadless area overlaps 3,200.41 m² of the lot and neither route. These maps do not resolve title or permitted use. The two East Crazy exchange layers had no match. Patent reservations, unrecorded easements and sale status remain unknown.</p></section>
<section><h2>Summit evidence</h2>
<p>Prepared (not yet reported). The nearest higher GNIS summit is 1,732 m southwest of the native high cell, at 2,869 m. Mans Foot Mountain rises 337.16 m above the high cell, but nearer terrain blocks the modeled sightline. None of eight mapped summits within 10 km was both higher and clearly visible. Dome Mountain is a borderline case. Summit identity and photo availability remain unknown.</p></section>
<section><h2>Getting there</h2>
<p>Straight-line distances in km. Airstrip 15.0 · public airport 15.0 · airline service 52.9 · major airport 459.4 · town 55.4 · population 50,000+ 62.0 · population 100,000+ 196.9.</p></section>"""
        + detail()
        + """</html>
"""
    )


if __name__ == "__main__":
    build()
