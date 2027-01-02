"""Publish the offline audit and install the dossier map links."""

import json
from collections import Counter
from html import escape
import shapely as sh
from shapely.ops import transform
from shapely.geometry import mapping
import snowrecon_dossiers as dossiers
from snowrecon_extension119 import D, doc, fs, save, stage


def publish():
    rows = doc("extension119/population")
    checks = doc("extension119/extensions")
    missing = doc("extension119/missing")
    land = doc("grant118/land")
    locations = {}
    for r in rows + checks:
        k = r["key"]
        if k in locations:
            continue
        v = dict(id=k, corner=r["corner"])
        if all(j in land for j in r["lots"]):
            v["outlines"] = {
                j: mapping(
                    transform(fs.ll, sh.from_wkb(land[j]["shape"]).simplify(0.5))
                )
                for j in r["lots"]
            }
            v["id"] = "Grant · " + " + ".join(r["lots"]) + " · " + k
        locations[k] = v
    save(D / "locations.json", locations)
    dossiers.build_us()
    deck = json.loads((dossiers.OUT / "us-extension119.json").read_text())
    targets = {r["label"]: r["id"] for r in deck}
    assert len(deck) == len(locations)

    def link(key, label=""):
        uid = targets[locations[key]["id"]]
        return f'<a class="plot-open" href="../../index.html?plot=D-us-extension119-{uid}#snowrecon-dossier-us-extension119">{label}Open on map</a>'

    def controls(key, xy):
        return f'<footer data-key="{key}"><button>Keep</button><button>Pass</button><a href="https://maps.google.com/maps?q={xy[1]},{xy[0]}">Pin ↗</a></footer>'

    def number(v):
        return "unknown" if v is None else f"{v:.3f} m"

    def metrics(f):
        a, b = f["stations"][5:7]
        return f"""n {f['n']} · r² {f['r2']} · floor {number(f['floor_m'])}<br>6th {a['id']} · {a['km']:.6f} km at {a['bearing']:.2f}°<br>7th {b['id']} · {b['km']:.6f} km"""

    def exact(r):
        return (
            "<details><summary>Exact figures and evidence</summary><pre>"
            + escape(json.dumps(r, indent=2))
            + "</pre></details>"
        )

    def comparison(a):
        text = []
        for r in a["roles"]:
            text.append(
                f"{r['lot']} · {r['role']} · edge {number(r['edge_m'])} · upper change {number(r.get('upper_gain_m'))} · return change {number(r.get('return_gain_m'))}"
            )
        return f"""<article><h3>{' + '.join(a['original'])} → {' + '.join(a['lots'])}</h3>
  <b>{a['status'].replace('_',' ')}</b><p>{'<br>'.join(text)}</p>
  {link(a['parent'],'Original · ')}<p>{metrics(a['before'])}</p>
  {link(a['key'],'Extension · ')}<p>{metrics(a['fit'])}</p>
  Centroid shift {number(a['shift_m'])} · extension P90 estimate {number(a['terrain'].get('r_p90'))}
  {controls(a['key'],a['corner'])}{exact(a)}</article>"""

    def card(r):
        reason = (
            "not a lead: resort or club land"
            if r["reason"] == "resort or club land"
            else r["reason"].replace("_", " ")
        )
        sources = " · ".join(
            "#" + str(n) for n in sorted({ref["pr"] for ref in r["refs"]})
        )
        flags = (
            " · Check improvement or value flags"
            if "true" in json.dumps(r["flags"])
            else ""
        )
        return f"""<article><h3>{' + '.join(r['lots'])}</h3>{sources} · {r['kind']}{flags}<p><b>{reason}</b> · {'kept for edge check' if r['kept'] else 'listed only'}</p>
  {metrics(r['fit'])}<p>P90 estimate {number(r['p90'])} · archived native {number(r['native'])}</p>
  {link(r['key'])}{controls(r['key'],r['corner'])}{exact(r)}</article>"""

    checks.sort(
        key=lambda a: (a["status"] == "centroid_only", a["fit"]["stations"][5]["km"])
    )
    parts = []
    for state in ("ID", "OR", "WA", "Excluded resort or club land"):
        subset = [
            r
            for r in rows
            if (
                "Excluded resort or club land"
                if r["reason"] == "resort or club land"
                else r["state"]
            )
            == state
        ]
        subset.sort(key=lambda r: (not r["kept"], r["fit"]["stations"][5]["km"]))
        parts.append(
            f"<details><summary>{state} · {len(subset)} records</summary>"
            + "".join(map(card, subset))
            + "</details>"
        )
    page = D / "index.html"
    page.write_text(
        f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Beyond the fifth station · Inland Northwest</title>
<style>
body{{font:16px/1.5 system-ui;color:#193830;background:#f2f5f0;margin:auto;max-width:52rem;padding:1rem;overflow-wrap:anywhere}}
article,header{{background:white;border:1px solid #cfdad5;border-radius:1rem;padding:1rem;margin:.8rem 0}}
h1,h3{{line-height:1.15;margin:.5em 0}}summary,a,button{{cursor:pointer;font-weight:650;color:#085c59;padding:.6rem 0}}
button,footer a{{margin:.3rem .4rem .3rem 0;padding:.65rem 1rem;border:1px solid;border-radius:.5rem;background:white;font-size:inherit}}
footer{{display:flex;flex-wrap:wrap}}button[aria-pressed=true]{{color:white;background:#085c59}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.82rem}}
</style></head><body><main><header>SNOWRECON · ID / EASTERN OR / WA
<h1>No extension reached six stations</h1>
<p>All {len(checks)} comparisons stayed at five. The nearest sixth station was {min(a['fit']['stations'][5]['km']for a in checks):.6f} km away. The limit stays at 60 km. No new native measurements or site recommendations.</p>
<p>Grant County accounted for 124 comparisons from 23 retained originals. Five additions showed a terrain contribution. The other comparisons, including 20 historical diagnostics, lack evidence of a role beyond shifting the centroid.</p>
<a href="#originals">Browse original records ↓</a>
</header><details><summary>How the screen works and where coverage ends</summary>
<p>We replayed archived coordinates against cached qualifying USS stations. Each extension needs six stations within 60 km, r² ≥ 0.4 and its own usable floor. We checked edges for five-station sites with station six within 65 km and a calibrated estimate ≥130 m or archived native return ≥140 m. A corner point alone cannot establish a site floor.</p>
<p>Grant uses connected lots in the same block after lot-by-lot public cuts. A modeled gain of at least 10 m in high point or return drop, removing one added lot at a time, flags a possible role. Smaller changes may be grid noise. This ranking convention never changes the station count. Road and capacity benefits are unknown. Coarse estimates cannot qualify a site.</p>
<p>Historical diagnostics retain the archived fit and show no supported terrain role. Unknown edges or missing boundaries stay unresolved. All 24 unverified Washington identities remain excluded. The archived Idaho 171.4368896484375 m return has no matching adjoining record among six neighbours.</p>
<p>{len(missing)} observations lack usable archived coordinates. The station sets verify {sum(bool(x['stations'])for x in missing)} fits. Distances and bearings are unknown for all of them. No substitute map pins.</p>
<p>Full ledgers · <a href="population.json">Population</a> · <a href="extensions.json">Extensions and terrain</a> · <a href="missing.json">Missing coordinates</a> · <a href="disk.json">Disk log</a></p></details>
<h2>Extension comparisons</h2>{''.join(map(comparison,checks[:5]))}
<details><summary>Other comparisons · {len(checks)-5}</summary>{''.join(map(comparison,checks[5:]))}</details>
<h2 id="originals">Original records</h2><p>{len(set(r['id']for r in rows))} layout keys · {len(rows)} distinct archived positions. Different fits for one layout remain separate.</p>
{''.join(parts)}</main>
<script>
for(const f of document.querySelectorAll('footer')){{
 const key='extension119.'+f.dataset.key;
 const sync=()=>document.querySelectorAll('footer[data-key="'+f.dataset.key+'"] button').forEach(b=>b.setAttribute('aria-pressed',String(localStorage.getItem(key)===b.textContent)));
 for(const b of f.querySelectorAll('button')) b.onclick=()=>{{localStorage.setItem(key,b.textContent);sync()}};
 sync();
}}
</script></body></html>"""
    )
    dossiers.install(page)
    stage("publication")


if __name__ == "__main__":
    publish()
