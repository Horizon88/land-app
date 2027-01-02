"""Render the Grant desk table and native stops from public, anonymous records."""

from snowrecon_grant118 import D, read
from snowrecon_dossiers import OUT, install


def build():
    rows = read(D / "layouts.json")
    deck = read(OUT / "us-grant118.json")
    land = read(D / "land.json")
    measured = read(D / "measured.json")
    catalog = read(D / "tnm.json")
    desk = read(D / "desk.json")
    assert len(rows) == len(deck) == 403
    parts = [
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Grant County · Forest corners</title>
<style>
body{margin:0;background:#f2f4ef;color:#19352d;font:16px/1.55 system-ui;overflow-wrap:anywhere}main{max-width:800px;margin:auto;padding:16px}h1,h2,h3{line-height:1.15}h1{font-size:clamp(30px,6vw,48px)}a{color:#086054}article,main>details{background:white;border:1px solid #c7d4cc;border-radius:14px;padding:14px;margin:12px 0}summary,button{cursor:pointer;min-height:44px;font-weight:650}button{font-size:16px;padding:10px 20px;border:1px solid #206658;background:white;border-radius:22px;margin-right:8px}button[aria-pressed=true]{background:#12564a;color:white}small{color:#58635a}strong{color:#853a19}p{margin:8px 0}summary{padding:6px}h3{margin-top:4px}
</style><body><main>
<small>OREGON &nbsp; / &nbsp; GRANT COUNTY &nbsp; / &nbsp; 21.18</small>
<h1>Six returns fell short</h1>
<p>The best 1 m lidar result was <b>52.7890625 m</b>, short by 97.2109375 m. G1268 alone matched the larger layouts. Its start was 3.2762552485316974 m above the floor. The nearest mapped road was 197.06337304238264 m from the stop. Winter access is unknown.</p>
<p>No measured layout reached the 145 m review band. No site was selected for reporting, peak photos or further due diligence. Ownership class, deed terms, easements, sale status, avalanche safety and operating capacity remain unknown.</p>
<h2>Native results</h2><p>USGS Upper John Day 2020 supplied complete 1 m coverage. The stop search uses the same 3 m grid for all six layouts, a 15–25° descent and a hard 1,000 m road limit. Only the start must reach the layout’s own floor. Steep terrain alone cannot disqualify a layout.</p>"""
    ]

    def card(i):
        row = rows[i]
        keys = row["lots"]
        label = " + ".join(keys)
        assert label == deck[i]["label"]
        uid = deck[i]["id"]
        url = f"../../index.html?plot=D-us-grant118-{uid}#snowrecon-dossier-us-grant118"
        f = row["fit"]
        p = row["proxy"]
        status = (
            "Native measurement"
            if i < 6
            else (
                "Catalog only · below floor on 10 m estimate"
                if i < 10
                else (
                    "Outside top ten · estimate only"
                    if row["status"] == "TNM queue"
                    else row["status"]
                )
            )
        )
        text = f'<article><h3>{label}</h3><a class="plot-open" href="{url}">Open on map</a> <b>{status}</b>'
        for k in keys:
            v = land[k]
            flag = lambda x: "unknown" if x is None else "yes" if x else "no"
            text += f'<p>{k} · Built {flag(v["built"])} · High value {flag(v["high_value"])}</p>'
        if i < 6:
            x = measured[i]
            r = x["longest"]
            latlon = ",".join(map(str, r["head"][::-1]))
            text += (
                f"""<strong>Return {r["drop_m"]} m · short {x["short_m"]} m</strong>
<p>Start {r["start_m"]} m · margin +{x["start_margin_m"]} m · road {r["road_m"]} m · {x["endpoints"]} stops · relief {x["relief_m"]} m · vertical above floor {x["vertical_m"]} m</p>
<p><a href="https://www.google.com/maps?q={latlon}">Start pin</a> · <a href="https://www.google.com/maps?q={r["bottom"][1]},{r["bottom"][0]}">Stop pin</a></p>
<p>Distances in km · """
                + " · ".join(f"{k} {v}" for k, v in x["travel"].items())
                + f'</p><div data-key="{uid}"><button>Keep</button><button>Pass</button></div>'
            )
        if f:
            text += f'<p>{f["status"]} · n {f["n"]} · r² {f["r2"] if f["r2"] is not None else "unknown"} · floor {f["floor_m"] if f["floor_m"] is not None else "unknown"} m</p>'
            if p["status"] == "estimate":
                text += f'<p>10 m estimate · high {p["max_m"]} m · relief {p["relief_m"]} m · best return {p["best_m"]} m · median {p["r_median"]} m · p90 {p["r_p90"]} m</p>'
            else:
                text += "<p>10 m proxy · missing_cache</p>"
        else:
            text += "<p>G2017 lost 316579.07290007506 m² to the fee layer (depth 229.42981468468065 m, width 458.8596293693613 m). No remainder. G0870 was checked separately.</p>"
        if i < 10:
            text += (
                "<details><summary>TNM · valid cells</summary>"
                + "".join(
                    f'<p>{v["url"].split("/")[-3]} · {v["valid"]}</p>'
                    for v in catalog[i]["products"]
                )
                + "</details>"
            )
        return text + "</article>"

    parts.extend(card(i) for i in range(6))
    parts.append(
        """<h2>91 connected groups</h2>
<p>126 verified corner lots and 119 matching neighbours yielded 403 one-to-three-lot layouts. The offline inventory lacked the Grant polygons. A metered recovery from the public county service matched all 126 corner keys and the original shared-edge lengths. The first 389 came from recorded corner edges. Checking adjoining lots against each other added 14 triples. Each layout includes a verified corner. The map shows original lots simplified by 0.5 m for display.</p>
<p>59 fits qualified, 152 were near misses and 191 lacked a qualifying floor. One pair lost a whole lot. Cached 10 m coverage supported 176 estimates. The other 226 fitted layouts lack complete grids, including two with qualifying fits. The two qualified gaps are G0582 and G0582 + G0921. The mask never clips a route.</p>
<p>Within qualifying fits, high ground at or above the floor comes first, then median estimated return, retaining better subset paths. The first ten have TNM records. The catalog omitted valid counts, so we counted native cells in each footprint from byte ranges. Zero-valid products supplied no stops. No coarse estimate is a measurement.</p>
<p>Built means recorded improvements. High value starts at $1 million. OpenSkiMap flagged no layout within 5 m of an operating area or 30 m of a lift or run. Entity, mailing and subdivision checks remain unresolved.</p>
<p><a href="desk.json">Initial desk</a> · <a href="layouts.json">All fits</a> · <a href="land.json">Exact overlaps and flags</a> · <a href="../front117/east.json">Neighbour edges</a> · <a href="tnm.json">TNM</a> · <a href="measured.json">Stops and travel</a> · <a href="disk.json">Disk log</a></p>"""
    )
    for g in sorted(
        desk, key=lambda g: next(i for i, x in enumerate(rows) if x["group"] == g["id"])
    ):
        ix = [i for i, x in enumerate(rows) if x["group"] == g["id"]]
        parts.append(
            f'<details><summary>{g["id"]} · {len(ix)} layouts · first in queue {" + ".join(rows[ix[0]]["lots"])}</summary>'
            + "".join(card(i) for i in ix)
            + "</details>"
        )
    parts.append(
        """<h2>Outside the search</h2><p><a href="excluded.json">All 1,394 excluded observations</a> retain their source index and reason. 151 had no verified matching edge, 134 were public and 1,102 lacked verified ownership. The seven resort or club exclusions remain last.</p></main>
<script>for(const group of document.querySelectorAll('[data-key]')){
 const key='grant118:'+group.dataset.key;
 function render(){for(const b of group.children)b.setAttribute('aria-pressed',String(localStorage.getItem(key)===b.textContent))}
 group.onclick=e=>{if(e.target.matches('button')){localStorage.setItem(key,e.target.textContent);render()}};render()
}</script></body></html>"""
    )
    page = D / "index.html"
    page.write_text("\n".join(parts) + "\n")
    install(page)


if __name__ == "__main__":
    build()
