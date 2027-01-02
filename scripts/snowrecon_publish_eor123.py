"""Publish the eastern Oregon evidence without personal records."""

from snowrecon_eor123 import D, W, load123 as load, sh, patch, read
import snowrecon_dossiers as dossiers
import snowrecon_eor_publish120 as maps


def publish():
    loc = load("locations")
    deck = {x["label"]: x["id"] for x in read(dossiers.OUT / "us-eor123.json")}
    trips = load("travel")

    def card(k, text):
        uid = deck[loc[k]["id"]]
        g = loc[k]
        if "corner" in g:
            x, y = g["corner"]
        elif "outline" in g:
            x, y = g["outline"]["coordinates"][-1]
        else:
            p = sh.union_all(
                [sh.geometry.shape(v) for v in g["outlines"].values()]
            ).centroid
            x, y = p.x, p.y
        trip = " · ".join(
            f"{n} {trips[k][j]}"
            for n, j in zip(
                ("Strip", "Public", "Airline", "Major", "Town", "50k", "100k"),
                ("strip", "public", "airline", "major", "town", "city50k", "city100k"),
            )
        )
        return f"""<article id="{k}"><h3>{k.replace('-',' + ')}</h3>{text}
<p class="km">Straight line, km · {trip}</p><a class="plot-open" href="../../index.html?plot=D-us-eor123-{uid}#snowrecon-dossier-us-eor123">Open on map</a>
<footer data-key="{k}"><button>Keep</button><button>Pass</button><a href="https://maps.google.com/maps?q={y},{x}">Pin ↗</a></footer></article>"""

    def polygon(r):
        return sh.union_all([sh.from_wkb(read(W / "land41001")[k]) for k in r["lots"]])

    def baker(k):
        r = load(k)
        t = r["terrain"]
        v = load("attribution")[k]
        p = r["endpoint"]
        a = r["route"]["exposure"]
        roles = ", ".join(j + " " + x["role"] for j, x in v["roles"].items())
        with patch.multiple(maps, D=D, polygon=polygon):
            svg = maps.routes(r)
        return card(
            k,
            f"""<strong>{t['days']:.9f} days · terrain checks met, held for review</strong>
<p>B02035 carries the route. {roles}. All 868 eligible stops share one component.</p>
{svg}<p>1 m lidar · {t['return_m']:.6f} m return · {t['vertical_m']:.6f} m vertical · {t['road_m']:.6f} m to mapped road. Start {p['start_m']:.6f} m, floor {r['fit']['floor_m']:.6f} m.</p>
<p>{t['steep_pct']:.5f}% above 35°. Longest section {t['sustained_m']:.4f} m. Both mapped tracks avoid sustained steep slopes. Above the return, {a['area_m2']} m² of potential avalanche exposure rises {a['drop_m']:.6f} m. Safety unresolved.</p>
<a href="{k}.json">All measurements and route coordinates</a>""",
        )

    def end(r):
        lots = " · ".join(f"{j} {v:.4f} m" for j, v in r["crossings"].items())
        links = " · ".join(f'<a href="#{j}">{j}</a>' for j in r["layouts"])
        return card(
            "R" + str(r["order"]),
            f"""10 m estimate only · drop {r['drop_m']:.6f} m · calibrated median {r['r_median']:.6f} m · p90 {r['r_p90']:.6f} m<p>{lots}</p>{r['outcome']} {links}""",
        )

    def layout(r):
        f = r["fit"]
        six = f" · sixth station {f['sixth_km']:.6f} km" if f["n"] == 5 else ""
        return card(r["id"], f"{r['status']} · n {f['n']} · r² {f['r2']:.9f}{six}")

    def corner(r):
        why = (
            "not a lead: resort or club land"
            if r["status"] == "resort or club land"
            else "ownership_unverified"
        )
        return card(
            r["id"],
            f"<strong>{why}</strong><p>{r['source']} [{r['index']}] · {r['matches']} matching records · {r['contacts']} contacts. Mailing comparison only · {', '.join(r['mail_group']) if r['mail_present'] else 'unavailable or excluded'}.</p>",
        )

    rows = sorted(load("ends41061") + load("ends41063"), key=lambda x: x["order"])
    sets = {**load("sets41061"), **load("sets41063")}
    page = D / "index.html"
    page.write_text(
        f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Eastern Oregon · Baker and the Wallowas</title>
<style>body{{max-width:46rem;margin:auto;padding:1rem;background:#edf3ee;color:#193b34;font:16px/1.5 system-ui;overflow-wrap:anywhere}}header,article{{padding:1rem;margin:1rem 0;background:white;border-radius:1rem}}svg{{display:block;width:100%;max-height:26rem}}strong{{color:#933e15}}button,summary,a{{font:inherit;color:#075b54;font-weight:650;padding:.6rem 0}}button{{padding:.6rem 1rem;margin:1rem .5rem 0 0}}button[aria-pressed=true]{{background:#064d42;color:white}}.km,small{{color:#476055;font-size:.9rem}}h1,h2,h3{{line-height:1.2}}</style></head><body><main>
<header>EASTERN OREGON · 21.23<h1>Four Baker lots support 3.026 days</h1>
<p>One loop, three layouts. Replacing B04405 and dropping B02067 still clears three days. The route alone sets the same eight-station floor. The other Baker site has no further same-block edge.</p>
<p>Company record. No improvement or high-value flag. The nearest mapped operating area is 10.195 km away. No direct entity or mailing match, ski permit or mapped easement overlap. Indirect ties, subdivision status, winter access, deed and exchange limits, availability and avalanche safety remain unresolved. No verified lead.</p>
<a href="README.md">Sources and limits</a> · <a href="neighbors.json">Adjoining lots</a> · <a href="attribution.json">Capacity by lot</a> · <a href="excluded.json">Exclusions</a></header>
{''.join(baker(k) for k in load('ranking'))}
<h2>50 Wallowas returns</h2><p>43 reached comparable private land. Seven crossed public or unverified land only. None qualified for a new native check. R74 crosses W07886, within 30 m of a mapped run or lift. Club status unresolved.</p>
<details><summary>50 traces and crossed lots</summary>{''.join(map(end,rows))}</details>
<details><summary>67 connected layouts and snow fits</summary>{''.join(map(layout,sets.values()))}</details>
<h2>Umatilla</h2><p>115 provisional mailing groups cover 138 corners. Mailing records alone cannot verify ownership. No groups advanced.</p><details><summary>236 corner checks</summary>{''.join(map(corner,load('umatilla')))}</details></main>
<script>for(const f of document.querySelectorAll('footer')){{const k='eor123.'+f.dataset.key;for(const b of f.querySelectorAll('button'))b.onclick=()=>{{localStorage.setItem(k,b.textContent);sync()}};function sync(){{for(const b of f.querySelectorAll('button'))b.setAttribute('aria-pressed',String(localStorage.getItem(k)===b.textContent))}}sync()}}</script></body></html>"""
    )
    dossiers.install(page)
    page.write_text("\n".join(line.rstrip() for line in page.read_text().splitlines()) + "\n")


if __name__ == "__main__":
    publish()
