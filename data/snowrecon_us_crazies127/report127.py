"""Rebuild the phone report from the anonymised ledgers, offline."""

import json
from pathlib import Path
from snowrecon_dossiers import install

D = Path(__file__).parent
P = Path("docs/snowrecon_us/crazies127")


def read(k):
    return json.loads((D / (k + ".json")).read_text())


def build():
    roles = read("roles")
    native = read("native")
    flags = read("rule10")["lots"]
    cards = json.load(open("docs/dossiers/us-crazies127.json"))
    html = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Crazies · Road reach</title>
<style>body{background:#f2f4ee;color:#173632;font:17px/1.5 system-ui;margin:auto;max-width:44rem;padding:14px;overflow-wrap:anywhere}h1,h2{line-height:1.12}article{background:white;border-top:4px solid #297564;margin:24px 0;padding:18px;border-radius:8px}small,summary{font-size:15px}a,summary{color:#105f56;font-weight:650}section{border-top:1px solid #c6d4cf;margin-top:16px;padding-top:12px}summary{cursor:pointer;padding:10px 0}</style><body>
<main><small>MONTANA / CRAZIES · 02 JAN 2027</small><h1>No qualifying stop within road reach</h1>
<p>Of 12 ranked blocks, four lie beyond 1,000 m even at the nearest retained edge. The other eight produced 11 native 1 m layouts. None combined 150 m of return with a road within 1,000 m. The largest return within reach was 96.24 m.</p>
<p>Ranks 268 and 321 are separate crossed lots in one adjoining group. The map shows the first tested footprint for each rank. The longest return is diagnostic. A closer stop may have less drop. Steep ground warrants review. D8 exposure models upslope terrain and leaves avalanche safety unresolved.</p>
<p>County record comparisons agree within each layout. No direct ski-area match found. Indirect control, subdivision, permits, title, easements, winter passage and sale are unknown. A mapped road establishes no right of passage. No reported or picked plot here, so peak photos do not apply.</p>
<details><summary>Prior results and scope</summary>Carbon A remains report_ready_with_stated_unknowns. N1 road_reach_short (1,594.9275455761813 m). B fails return and capacity (147.265380859375 m and 2.434531705172162 days). No Carbon remeasurement. Ranks follow the 989-end inventory. Estimates only guide selection.</details>"""
    for card, row in zip(cards, json.load(open(P / "layouts.json"))):
        assert card["label"] == row["id"]
        rank = row["rank"]
        fit = row["fit"]
        variants = {k: v for k, v in roles.items() if v["rank"] == rank}
        built = sorted(
            {i for v in variants.values() for i in v["lots"] if flags[i]["built"]}
        )
        html += f"""<article><h2>Rank {rank}</h2><a class="plot-open" href="../../index.html?plot=D-us-crazies127-{card['id']}#snowrecon-dossier-us-crazies127">Open on map</a>
<p>{' + '.join(row['parcels'])}</p>First footprint · {fit['n']} stations · r² {fit['r2']:.3f} · nearest mapped road {row['road_m']:.2f} m.
<p>Built flags across options · {', '.join(built) or 'none'}. No high-value flag.</p>"""
        if not row["windows"]:
            html += f"<b>Road out of reach</b> · best edge {min(v['road_m'] for v in variants.values()):.2f} m. No native measurement."
        for tag in row["windows"]:
            x = native[tag]
            s = x["sweep"]
            g = x["guard"]
            v = g["subsets"][g["governing"]]
            t = v["terrain"]
            ex = x["route"]["exposure"]
            inside = str(s["inside"]["drop_m"]) + " m" if s["inside"] else "no stop"
            closest = (
                str(s["closest"]["road_m"]) + " m" if s["closest"] else "no such return"
            )
            html += f"""<section><small>{' + '.join(s['lots'])}</small><h3>{t['return_m']:.2f} m return · {t['road_m']:.2f} m to road</h3>
Start {s['longest']['start_m']:.2f} m · governing floor {v['fit']['floor_m']:.2f} m · {t['days']:.2f} days.
<p>Best within 1,000 m · {inside}<br>Nearest stop with ≥150 m · {closest}</p>
<details><summary>Route, exposure and travel</summary>
Governing lot {g['governing']}. Full layout floor {s['fit']['floor_m']} m. Unused lots do not govern.
<p>Steep share {t['steep_pct']:.2f}% · sustained {t['sustained_m']:.2f} m · D8 exposure across tested layout {ex['area_m2']} m². Avoidance paths clear · {x['route']['clear']}.</p>
Travel in km · {', '.join(f'{k} {distance}' for k,distance in s['travel'].items())}</details></section>"""
        html += "<details><summary>All lot options · exact figures</summary>"
        for k, v in variants.items():
            html += f"<p>{' + '.join(v['lots'])}<br>{v['reason']} · floor {v['fit']['floor_m']} m · edge to road {v['road_m']} m · forest gap {v['nf_m']} m · detached area outside route footprint {sum(v['omitted_m2'].values())} m²</p>"
        html += "</details></article>"
    page = P / "index.html"
    page.write_text(html + "</main></body></html>\n")
    install(page)


if __name__ == "__main__":
    build()
