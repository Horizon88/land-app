"""Map registration and capacity tables for Baker."""

from snowrecon_baker_native122 import *
import snowrecon_dossiers as dossiers
from snowrecon_id83 import travel
from html import escape


def assemble():
    ps = shapes()
    opts = read(D / "desk.json")
    measured = read(D / "attribution.json")
    best = max(measured, key=lambda k: measured[k]["days"])
    added = measured[best]["reachable_ski_cells"]
    assert not added["B04405"]
    records = read(D / "contacts.json")
    bases = read(D / "precheck.json")["sites"]
    rings = {}
    for key in BASE:
        lots = key.split("-")
        rings[key] = {
            j: {
                k: records[k]["neighbors"][j]
                for k in lots
                if j in records[k]["neighbors"]
                and records[k]["neighbors"][j]["same"]
                and records[k]["neighbors"][j]["edge_m"] > 0
            }
            for j in sorted(set(records) - set(lots))
        }
        rings[key] = {k: v for k, v in rings[key].items() if v}
    assert not rings[BASE[1]]
    save(D / "neighbors.json", rings)
    # Use only counts in existing measurements to flag substitutions for future replays.
    alt = {}
    for k in ("B02061", "B02050"):
        lots = [j for j in added if j != "B04405"] + [k]
        ref = next(x for x in measured if x.endswith("B02031-" + k))
        f = fit(union(ps, lots))
        cells = measured[ref]["reachable_ski_cells"][k]
        assert f["floor_m"] == bases[BASE[0]]["fit"]["floor_m"]
        alt["-".join(lots)] = dict(
            lots=lots,
            source=ref,
            fit=f,
            source_cells=cells,
            source_ac=cells * 9 / us.ACRE,
            status="unmeasured substitution",
        )
    save(D / "alternatives.json", alt)
    locations = {}
    geo = {}
    for key in BASE + [r["id"] for r in opts] + list(alt):
        ks = key.split("-")
        geo[key] = transform(fs.ll, union(ps, ks))
        locations[key] = dict(
            id="OR · " + " + ".join(ks),
            outlines={
                k: sh.geometry.mapping(transform(fs.ll, ps[k].simplify(1))) for k in ks
            },
        )
    save(D / "locations.json", locations)
    save(D / "travel.json", travel(geo))
    dossiers.build_us()


def publish():
    def load(n):
        return read(D / (n + ".json"))

    bases = load("precheck")["sites"]
    attrs = load("attribution")
    deck = {x["label"]: x["id"] for x in read(dossiers.OUT / "us-baker122.json")}
    loc = load("locations")
    trips = load("travel")

    def card(k, text):
        uid = deck[loc[k]["id"]]
        xy = sh.union_all(
            [sh.geometry.shape(g) for g in loc[k]["outlines"].values()]
        ).centroid
        km = " · ".join(
            label + " " + str(trips[k][j])
            for label, j in zip(
                ("strip", "public", "airline", "major", "town", "50k", "100k"),
                ("strip", "public", "airline", "major", "town", "city50k", "city100k"),
            )
        )
        return f"""<article><h3>{' + '.join(k.split('-'))}</h3>{text}<p class="km">Straight line, km · {km}</p>
<a class="plot-open" href="../../index.html?plot=D-us-baker122-{uid}#snowrecon-dossier-us-baker122">Open on map</a>
<footer data-key="{k}"><button>Keep</button><button>Pass</button><a href="https://maps.google.com/maps?q={xy.y},{xy.x}">Pin ↗</a></footer></article>"""

    def diagnostic(r):
        t = r["terrain"]
        p = r["endpoint"]
        x = r.get("exposure") or r["route"]["exposure"]
        return f"""<p>Return {t['return_m']:.6f} m · road {t['road_m']:.6f} m<br>Start {p['start_m']:.6f} m · floor {r['fit']['floor_m']:.6f} m · margin +{p['margin_m']:.6f} m</p>
<p>{t['steep_pct']:.4f}% over 35° · longest section {t['sustained_m']:.4f} m. Potential avalanche exposure above the return covers {x['area_m2']:,} m² with up to {x['drop_m']:.2f} m of rise. Safety unresolved.</p>"""

    def measured(k):
        r = load(k)
        a = attrs[k]
        n = r["components"][0]
        return card(
            k,
            f"""<strong>{a['days']:.9f} days · {r['shortfall_days']:.9f} short</strong>
<p>Up {a['gain']:.6f} days from 1.940426487. All {n['endpoints']} eligible stops reach the same {n['ski_ac_above_floor']:.4f} skiable acres above the floor.</p>
{diagnostic(r)}<p>The mapped cat route and descent avoid sustained slopes above 35°.</p><a href="{k}.json">Tracks and native measurements</a>""",
        )

    order = sorted(attrs, key=lambda k: -attrs[k]["days"])
    original = ""
    for k, v in bases.items():
        ns = load("neighbors")[k]
        lines = "".join(
            f"<li>{j} · "
            + ", ".join(
                f"{i} {x['edge_m']:.4f} → {x['retained_m']:.4f} m"
                for i, x in links.items()
            )
            + "</li>"
            for j, links in ns.items()
        )
        original += card(
            k,
            f"<strong>{v['terrain']['days']:.9f} days</strong>"
            + diagnostic(v)
            + (
                "<p>Same-block neighbours · original → retained shared edge</p><ul>"
                + lines
                + "</ul>"
                if ns
                else "<b>No additional same-block neighbour shares an edge.</b>"
            ),
        )
    desk = "".join(
        card(
            x["id"],
            f"<p>{x['added_ski_ac']:.6f} added skiable acres before reach checks. "
            + (
                "At least one addition has zero qualifying cells."
                if x["screen"] == "no ski cells"
                else "Below the eight selected by area."
            )
            + " Capacity unmeasured.</p>",
        )
        for x in load("desk")
        if x["screen"] != "replay"
    )
    other = "".join(
        card(
            k,
            f"<p>Unmeasured. {v['lots'][-1]} supplied {v['source_ac']:.4f} reachable acres in a different layout. The substituted loop needs its own connectivity and capacity test.</p>",
        )
        for k, v in load("alternatives").items()
    )
    page = D / "index.html"
    page.write_text(
        f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Baker · Three-day capacity check</title>
<style>body{{max-width:46rem;margin:auto;padding:1rem;background:#eef3ef;color:#183e34;font:16px/1.5 system-ui;overflow-wrap:anywhere}}header,article{{background:white;padding:1rem;margin:1rem 0;border-radius:1rem}}h1,h2,h3{{line-height:1.15}}strong{{color:#993f10;font-size:1.08rem}}summary,a{{color:#00665d;font-weight:650;padding:.65rem 0}}button{{font:inherit;margin:1rem .6rem 0 0;padding:.5rem 1rem}}button[aria-pressed=true]{{background:#004d45;color:white}}.km{{font-size:.92rem;color:#3e5a50}}</style></head><body><main>
<header>BAKER COUNTY · OREGON<h1>2.942 days on the strongest measured loop</h1>
<p>Eight extensions improved capacity. None reached three days. The best added B02031 and B02049 to the original triple. The second site had no further adjoining lot with a matching record.</p>
<p>All 41 connected options keep eight stations and the same floor. County records showed no resort keyword, improvement or high-value flag. Parent affiliations, club boundaries, subdivision status and winter access remain unresolved. No new lead.</p>
<a href="README.md">Method and limits</a> · <a href="desk.json">41 comparisons</a> · <a href="contacts.json">Neighbour evidence</a></header>
{measured(order[0])}
<h2>Original sites</h2>{original}
<h2>Other native checks</h2>{''.join(measured(k)for k in order[1:])}
<h2>Two unmeasured substitutions</h2><p>B04405 supplied no reachable ski cells across eight replays. Removing it leaves the same floor and frees a fifth slot. These alternatives have no measured capacity.</p>{other}
<details><summary>33 remaining comparisons</summary>{desk}</details></main>
<script>for(const f of document.querySelectorAll('footer')){{const k='baker122.'+f.dataset.key;for(const b of f.querySelectorAll('button'))b.onclick=()=>{{localStorage.setItem(k,b.textContent);sync()}};function sync(){{for(const b of f.querySelectorAll('button'))b.setAttribute('aria-pressed',String(localStorage.getItem(k)===b.textContent))}}sync()}}</script></body></html>"""
    )
    dossiers.install(page)


if __name__ == "__main__":
    assemble()
    publish()
