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


def build():
    url = "../../../index.html?plot=D-us-ends123-ee562611ab30baa4#snowrecon-dossier-us-ends123"
    (P / "index.html").write_text(
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Park County · 49025917401010000</title>
<style>
*{box-sizing:border-box}body{max-width:870px;margin:auto;padding:24px 20px 56px;background:#faf9f4;color:#213d33;font:16px/1.52 system-ui}a{color:#135f73}header{display:flex;flex-wrap:wrap;align-items:center;gap:12px;justify-content:space-between}header a{background:#164934;color:white;font-weight:650;padding:11px 18px;border-radius:7px;text-decoration:none}h1{font:600 clamp(27px,4vw,42px)/1.15 Georgia;margin:22px 0}h2{font:600 23px Georgia;margin:18px 0 8px}small{font-size:13px}figure{margin:0}svg{display:block;width:100%;max-width:370px}section{border-top:1px solid #bdcbbf;margin:22px 0}p{margin:8px 0}strong{color:#793509}.columns{display:grid;grid-template-columns:1fr 1.2fr;gap:20px;align-items:center}.status{font:13px monospace;overflow-wrap:anywhere}figcaption{font-size:14px} @media(max-width:640px){.columns{display:flex;flex-direction:column}figure{width:100%}}
</style>
<header><small>Park County, Montana<br>49025917401010000 · 2 Jan 2027</small><a class="plot-open" href='"""
        + url
        + """'>Open on map ↗</a></header>
<h1>Terrain and capacity met on 1 m lidar (steep review)</h1>
<p><strong>Open:</strong> legal passage, winter access, title restrictions, sale status, indirect resort or club ties and avalanche exposure.</p>
<p class="status">report_ready_with_stated_unknowns</p>
<div class="columns"><figure>"""
        + drawing()
        + """<figcaption>Retained boundary · <b style="color:#126d92">cat route</b> · <b style="color:#bd5310">return</b>. The high point is inside the northwest corner.</figcaption></figure>
<div><h2>One lot, 29 qualifying stops</h2>
<p>The return drops 153.73 m. Its start is 257.17 m above the 2,119.18 m snow floor from nine stations (r² 0.8351). Supported vertical is 410.66 m, with 3.86 modeled days.</p>
<p>Four edges and four corners were checked. None of the adjoining parcels matched the recorded group. A 6.497 m public overlap was trimmed and a 0.965 m overlap retained.</p></div></div>
<section><h2>Winter access breaks down near the lot</h2>
<p>The stop is 386.13 m from Quaking Ash Road. No right of passage was found across that gap. The mapped chain continues 13.42 km to US 89. Park County identifies a section as unmaintained for winter travel. Farther down, Cinnabar Basin Road has second-priority winter maintenance. The mapped connection does not establish public access.</p></section>
<section><h2>Avalanche review · unresolved</h2>
<p>8.71% exceeds 35°, with a longest sustained section of 176.70 m. Both routes avoid sustained steep ground. Of 500 m² of potential overhead source terrain, 272 m² flows toward the 250–300 m section measured from the return head. This screening does not predict runout. The <a href="https://www.mtavalanche.com/">Gallatin National Forest Avalanche Center</a> covers this lot in its Southern Gallatin Range zone.</p></section>
<section><h2>Land and resort checks</h2>
<p>One ranch entity record. No subdivision, survey certificate, improvement or high-value flag. The closest mapped operating run is 28.42 km away. Direct entity and mailing comparisons found no match. Permit boundaries, leases and indirect control remain unresolved.</p>
<p>No mapped conservation easement appeared in the checked envelopes. Patent reservations and deed or exchange limits are unknown. The sale checks did not verify a listing.</p></section>
<section><h2>Mans Foot Mountain</h2>
<p>Prepared (not yet reported). The nearest higher GNIS summit is 1,732 m southwest of the native high cell, at 2,869 m. The ridge connection remains unverified. Photo availability is unknown because several public searches failed.</p></section>
<section><h2>Getting there</h2>
<p>Straight-line distances in km. Airstrip 15.0 · public airport 15.0 · airline service 52.9 · major airport 459.4 · town 55.4 · population 50,000+ 62.0 · population 100,000+ 196.9.</p></section></html>
"""
    )


if __name__ == "__main__":
    build()
