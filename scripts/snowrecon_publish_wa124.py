"""Publish the Washington evidence without personal records."""

from snowrecon_wa124 import D, UID, load, sh, read
import snowrecon_dossiers as dossiers


def publish():
    loc = load("locations")
    deck = {x["label"]: x["id"] for x in read(dossiers.OUT / "us-wa124.json")}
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
        return f"""<article id="{k}"><h3>{k.replace('+',' + ')}</h3>{text}
<p class="km">Straight line, km · {trip}</p><a class="plot-open" href="../../index.html?plot=D-us-wa124-{uid}#snowrecon-dossier-us-wa124">Open on map</a>
<footer data-key="{k}"><button>Keep</button><button>Pass</button><a href="https://maps.google.com/maps?q={y},{x}">Pin ↗</a></footer></article>"""

    native = load("native")
    routes = load("routes")
    guards = load("guard")
    overlays = load("overlays")
    cuts = load("cuts")
    pierce = load("pierce")
    peak = load("peak")
    rows = load("layouts")
    hits = [r for r in native.values() if r.get("stops")]

    def layout(r):
        k = r["id"]
        text = ""
        if "fit" in r:
            f = r["fit"]
            text += f"<p>n {f['n']} · r² {f['r2']} · " + (
                f"floor {f['floor_m']:.4f} m"
                if f["floor_m"] is not None
                else "no usable floor"
            )
            if "sixth_km" in f:
                text += f" · sixth station {f['sixth_km']:.6f} km"
            text += "</p>"
        a = r.get("estimate", {})
        if "return_m" in a:
            text += f"<p>10 m estimate only · {a['return_m']:.6f} m return. Calibrated median {a['r_median']:.6f} m · p90 {a['r_p90']:.6f} m. High minus floor {a['margin_m']:+.6f} m.</p>"
        if k in guards:
            role = guards[k]
            f = role["route_fit"]
            explanation = f"Route-only estimate uses {f['n']} stations. "
            if f["status"] == "qualified":
                explanation += f"Floor {f['floor_m']:.6f} m."
            else:
                explanation += f"Floor near miss. Sixth station {f['sixth_km']:.6f} km. Coverage diagnostic only."
            if role["centroid_only"]:
                explanation += (
                    " No proven role for " + ", ".join(role["centroid_only"]) + "."
                )
            text += f"<p>{explanation}</p>"
        flags = [
            j + " " + flag
            for j in r["lots"]
            for flag in ("built", "high_value")
            if cuts[j]["flags"].get(flag)
        ]
        if flags:
            text += "<p>Assessment flags · " + ", ".join(flags) + "</p>"
        if k in native:
            evidence = overlays[k]
            if evidence["pad_m2"] > 0:
                text += f"<p>Mapped easement {evidence['pad_m2']:,.2f} m². Terms unknown.</p>"
            if evidence["operating_m"] == 0:
                text += "<p>Forest Road 18 crosses this site as a backcountry Nordic route. No linked ski area. Control unresolved.</p>"
            v = native[k]
            s = v.get("stops")
            why = v["result"].replace("_", " ") if s else "pending lidar"
            if k in routes:
                why = routes[k]["reason"]
            text = (
                f"<strong>{why}</strong><p>Native coverage · {v['valid']:,} / {v['cells']:,} cells</p>"
                + text
            )
            if s and s["longest"]:
                b = s["longest"]
                text += f"<p>Longest native return {b['drop_m']:.6f} m · gap to 150 m {150-b['drop_m']:+.6f} m. Start {b['start_m']:.6f} m · margin {b['margin_m']:+.6f} m. Road {b['road_m']:.6f} m.</p>"
        else:
            text = f"<strong>{r['status']}</strong> · {r['area_m2']:.4f} m²" + text
        return card(k, text)

    source = pierce["source"]
    intro = card(
        UID,
        f"""<strong>Pending lidar · 2 January 2027</strong>
<p>{source['valid']:,} valid cells of {source['required']:,} on the original footprint. The USGS King County tile contains no usable samples here. The state portal previously returned HTTP 403. No alternative survey cleared the two-control requirement.</p>
<p>19 stations · r² {source['fit']['r2']:.6f} · floor {source['fit']['floor_m']:.6f} m. The historical 159.32 m estimate remains unverified. No measured return, capacity, steepness or avalanche result.</p>
<p>Nearest mapped operating feature {pierce['nearest_operating_m']/1000:.3f} km away. No mapped ski permit or conservation easement overlaps. Ownership, indirect club ties, title, exchange restrictions, easement terms, winter service and availability remain unknown.</p>
<p>Nearest named summit to the coarse high point · {peak['summit']} (GNIS {peak['gnis']}), {peak['from_high_m']/1000:.3f} km away, estimated elevation {peak['elevation_10m']:.1f} m. Ridge connection unverified. Photo unknown after a search error.</p><a href="pierce.json">Five lots, contacts and 25 smaller alternatives</a>""",
    )
    page = D / "index.html"
    page.write_text(
        f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Washington · Pierce and the Cascades</title>
<style>body{{max-width:46rem;margin:auto;padding:1rem;background:#edf3ee;color:#193b34;font:16px/1.5 system-ui;overflow-wrap:anywhere}}header,article{{padding:1rem;margin:1rem 0;background:white;border-radius:1rem}}strong{{color:#933e15}}button,summary,a{{font:inherit;color:#075b54;font-weight:650;padding:.6rem 0}}button{{padding:.6rem 1rem;margin:1rem .5rem 0 0}}button[aria-pressed=true]{{background:#064d42;color:white}}.km,small{{color:#476055;font-size:.9rem}}h1,h2,h3{{line-height:1.2}}</style></head><body><main>
<header>WASHINGTON · 21.24<h1>Pierce still lacks lidar coverage</h1>
<p>No verified lead. The Cascades search checked 272 blocks and 669 layouts. Of 12 native checks, {len(hits)} produced complete measurements and {12-len(hits)} remain unresolved.</p>
<a href="README.md">Method and limits</a> · <a href="inventory.json">Included and excluded blocks</a> · <a href="cuts.json">Boundary checks</a> · <a href="neighbors.json">Contacts</a> · <a href="native.json">Native evidence</a></header>
{intro}<h2>Cascades · 12 native checks</h2>
{''.join(layout(r)for r in native.values())}
<details><summary>657 other layouts</summary>{''.join(layout(r)for r in rows if r['id']not in native)}</details></main>
<script>for(const f of document.querySelectorAll('footer')){{const k='wa124.'+f.dataset.key;for(const b of f.querySelectorAll('button'))b.onclick=()=>{{localStorage.setItem(k,b.textContent);sync()}};function sync(){{for(const b of f.querySelectorAll('button'))b.setAttribute('aria-pressed',String(localStorage.getItem(k)===b.textContent))}}sync()}}</script></body></html>"""
    )
    dossiers.install(page)


if __name__ == "__main__":
    publish()
