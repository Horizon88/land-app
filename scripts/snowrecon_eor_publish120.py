"""Publish map targets, anonymous survey cards and evidence."""

from snowrecon_eor_native120 import *
from snowrecon_dossiers import build_us, install, OUT
from collections import Counter
from html import escape


def locations():
    pins = {}
    distances = {}
    for code in COUNTIES:
        raw = {k: sh.from_wkb(v) for k, v in read(W / ("geometry" + code)).items()}
        for i, r in enumerate(load("inventory", code)):
            key = code + "-I" + str(i)
            pins[key] = dict(id=key + " · " + " + ".join(r["lots"]), corner=r["corner"])
        for name in ["reported", "sets"]:
            for r in load(name, code):
                key = "-".join(r["lots"])
                if key in pins:
                    continue
                keys = r["lots"]
                g = landmap(code)
                if any(g[j].is_empty for j in keys):
                    g = raw
                outlines = {
                    j: sh.geometry.mapping(transform(fs.ll, g[j].simplify(3)))
                    for j in keys
                }
                pins[key] = dict(id="OR · " + " + ".join(keys), outlines=outlines)
                distances[key] = transform(fs.ll, sh.union_all([g[j] for j in keys]))
    save(D / "locations.json", pins)
    save(D / "travel.json", travel(distances))
    assert df()["free"] > 6 * 2**30
    build_us()


def routes(row):
    g = polygon(row)
    detail = read(D / (row["id"] + ".json"))
    x, y, X, Y = g.bounds

    def line(coords):
        return " ".join("%.2f,%.2f" % (a - x, Y - b) for a, b in coords)

    polys = "".join(
        '<polygon points="' + line(part.exterior.coords) + '"/>'
        for part in sh.get_parts(g)
        if part.geom_type == "Polygon"
    )
    tracks = ""
    for k, color, w in [("cat", "#b55020", 8), ("descent", "#005778", 4)]:
        path = transform(fs.xy, sh.LineString(detail["route"]["paths"][k]["polyline"]))
        tracks += f'<polyline fill="none" stroke="{color}" stroke-width="{w}" vector-effect="non-scaling-stroke" points="{line(path.coords)}"/>'
    return f'<svg viewBox="-25 -25 {X-x+50} {Y-y+50}" role="img" aria-label="Retained ground and measured tracks, north up"><g fill="#dae7d7" stroke="#68806a" stroke-width="3">{polys}</g>{tracks}</svg><small>North up · orange cat route · blue descent and return</small>'


def publish():
    def getfile(name):
        return read(D / (name + ".json"))

    loc = getfile("locations")
    deck = {r["label"]: r["id"] for r in read(OUT / "us-eor120.json")}
    assert len(deck) == len(loc)
    nat = getfile("native")
    pri = getfile("priority")
    capacity = getfile("capacity")
    contacts = {k: v for code in COUNTIES for k, v in load("contacts", code).items()}
    overlays = getfile("overlay")
    travel_by = getfile("travel")
    ranking = getfile("ranking")

    def card(key, title, text, trip):
        uid = "D-us-eor120-" + deck[loc[key]["id"]]
        assert len(trip) == 7
        km = " · ".join(
            f"{a} {trip[b]}"
            for a, b in zip(
                ["Strip", "Public", "Airline", "Major", "Town", "50k", "100k"],
                ["strip", "public", "airline", "major", "town", "city50k", "city100k"],
            )
        )
        return f"""<article><h3>{escape(title)}</h3>{text}<p class="km">Straight line, km · {km}</p>
<a class="plot-open" href="../../index.html?plot={uid}#snowrecon-dossier-us-eor120">Open on map</a>
<footer data-id="{uid}"><button>Keep</button><button>Pass</button><button>Pin</button></footer></article>"""

    def flag(lots):
        return "".join(
            f"<b>{k} · {s}</b> "
            for k in lots
            for field, s in [
                ("built", "improvement recorded"),
                ("high_value", "high assessed value"),
            ]
            if contacts[k]["flags"].get(field)
        )

    def metrics(r):
        f = r["fit"]
        if not f:
            return ""
        floor = "unknown" if f["floor_m"] is None else f"{f['floor_m']:.3f} m"
        return f"Stations {f['n']} · r² {f['r2']} · floor {floor}"

    def measured(r):
        key = "-".join(r["lots"])
        best = r["stops"]["longest"]
        label = "Capacity short" if key in capacity else "Return short"
        txt = f"""<strong>{best['drop_m']:.2f} m return · {label}</strong><p>{metrics(r)}<br>Start {best['start_m']:.3f} m · margin {best['margin_m']:+.3f} m · road {best['road_m']:.3f} m</p>{flag(r['lots'])}"""
        if key in capacity:
            d = getfile(key)
            v = d["terrain"]
            s = d["route"]["exposure"]
            o = overlays[key]
            txt += f"""<p>{capacity[key][0]['endpoints']} eligible stops reach the same terrain. Capacity <b>{v['days']:.4f} days</b>, {3-v['days']:.4f} days below three. Vertical {v['vertical_m']:.2f} m. Both tracks avoid sustained slopes over 35°.</p>
   {routes(r)}<p>{v['steep_pct']:.3f}% over 35° · longest sustained section {v['sustained_m']:.2f} m. The 1 m drainage screen links {s['area_m2']:,} m² of 30–50° slopes to the return corridor from up to {s['drop_m']:.2f} m above. Avalanche exposure remains unresolved.</p>
   <p>Recorded class {getfile('comparison')[r['lots'][0]]['record_class'].replace('_',' ')}. No ski or club keyword match in entity, mailing or zone fields. Nearest operating footprint or infrastructure in the cached screen {o['operating_min_m']/1000:.2f} km. Parent affiliation and resort subdivision status unresolved. No improvement or high assessment flag.</p>
   <p>PAD-US and NCED easement overlap 0 m² in the layers checked. Deed and exchange limits, winter access, legal road rights and sale status unknown.</p><a href="{key}.json">Tracks and exposure figures</a>"""
        else:
            txt += f"<p>{150-best['drop_m']:.3f} m below 150 m.</p>"
        return card(key, " + ".join(r["lots"]), txt, r["travel"])

    totals = {}
    groups = []
    exclusions = []
    for c, name in COUNTIES.items():
        sets = load("sets", c)
        blocks = load("groups", c)
        old = load("reported", c)
        inventory = load("inventory", c)
        counts = dict(
            corners=sum("rank" not in r for r in inventory),
            prior_sites=sum("rank" in r for r in inventory),
            blocks=len(blocks),
            multi=sum(len(g) > 1 for g in blocks),
            lots=sum(map(len, blocks)),
            prior_layouts=len(old),
            layouts=len(sets),
            outcomes=dict(Counter(r["status"] for r in sets)),
            estimates=sum("estimate" in r for r in sets),
            shortlisted=sum(r["code"] == c for r in nat),
            measured=sum(r["code"] == c and "stops" in r for r in nat),
        )
        totals[c] = counts
        body = []
        for i, r in enumerate(inventory):
            outcome = r["status"]
            if "rank" in r:
                outcome = (
                    " · ".join(r["record"])
                    + " · same record "
                    + {True: "yes", False: "no", None: "unknown"}[r["same"]]
                )
            text = escape(outcome) + "<br>" + flag(r["lots"])
            if "high_gap_m" in r:
                text += (
                    f"High cell {r['max_m']:.2f} m · forest gap {r['high_gap_m']:.4f} m"
                )
            html = card(c + "-I" + str(i), name + " · " + r["id"], text, r["travel"])
            (exclusions if "not a lead" in outcome else body).append(html)
        for title, rows in [("Earlier sites", old), ("Forest corners", sets)]:
            for r in rows:
                key = "-".join(r["lots"])
                z = r.get("estimate")
                text = (
                    flag(r["lots"])
                    + escape(r["status"].replace("_", " "))
                    + "<br>"
                    + metrics(r)
                )
                if z:
                    text += (
                        f"<br>10 m estimate · P90 {z['best_p90']:.3f} m · rank {ranking.index(key)+1} · "
                        + ("shortlisted" if key in ranking[:15] else "outside first 15")
                    )
                if key in capacity:
                    text += "<br>Native check · capacity short"
                body.append(
                    card(
                        key, title + " · " + " + ".join(r["lots"]), text, travel_by[key]
                    )
                )
        groups.append(
            f"""<details><summary>{name} · {len(sets)} corner layouts</summary><p>{counts['corners']} corner records · {counts['prior_sites']} earlier sites · {counts['multi']} multi-lot blocks · {counts['lots']} lots including singles · {counts['estimates']} ranked · {counts['measured']} measured on the shortlist.</p>
  <a href="groups{c}.json">Groups</a> · <a href="contacts{c}.json">Neighbours</a> · <a href="cuts{c}.json">Public cuts</a> · <a href="sets{c}.json">Estimates</a> · <a href="reported{c}.json">Earlier layouts</a> · <a href="inventory{c}.json">Inventory</a>{''.join(body)}</details>"""
        )
    save(D / "summary.json", totals)
    page = D / "index.html"
    page.write_text(
        f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
 <title>Eastern Oregon · Forest corners</title><style>
 body{{margin:auto;padding:1rem;max-width:48rem;font:16px/1.5 system-ui;background:#f0f4ef;color:#123431;overflow-wrap:anywhere}}
 article,header{{background:white;padding:1rem;border-radius:14px;margin:1rem 0;border:1px solid #d0ddd6}}
 h1,h2,h3{{margin:.45em 0;line-height:1.12}} strong{{color:#9a441d}}summary,a,button{{cursor:pointer;color:#075b66;font-weight:bold;padding:.6rem 0}}
 svg{{display:block;width:100%;height:22rem;background:#f6f8f4}}.km,small{{font-size:.9rem;color:#3d5453}}button{{font:inherit;border:1px solid;border-radius:.6rem;background:white;margin:.4rem .35rem 0 0;padding:.65rem 1rem}}button[aria-pressed=true]{{background:#075b66;color:white}}
 </style></head><body><main><header>SNOWRECON · EASTERN OREGON
 <h1>Two returns clear 150 m. Both fall short of three days.</h1>
 <p>All 15 shortlisted layouts were measured from USGS 1 m elevation tiles. Thirteen fell short on return. The other two reached 1.94 and 0.72 days of tracked skiing. No new site qualifies.</p>
 <p>First we checked 37 previously audited sites and 345 layouts around them. One cleared the snow-floor screen. Its return was 85.18 m. All 144 previous extension comparisons stayed at five stations.</p>
 <a href="#ledger">County records and exclusions ↓</a></header>
 <h2>Native measurements</h2>{''.join(map(measured,nat[:2]))}
 <details><summary>13 shorter returns and the earlier-site check</summary>{''.join(map(measured,nat[2:]+pri))}</details>
 <h2 id="ledger">County records</h2><p>Block comparisons use published assessment snapshots. Current ownership is unknown. Only positive shared edges and matching records enter multi-lot layouts. One representative per block ranks first, prioritizing 150 m above the floor and then estimated return. The map shows simplified lot outlines or the original inventory point.</p>
 <a href="native.json">Native ledger</a> · <a href="capacity.json">All eligible stops</a> · <a href="disk.json">Disk log</a> · <a href="README.md">Sources and limits</a>
 {''.join(groups)}<details><summary>Excluded resort or club land</summary>{''.join(exclusions)}</details></main>
 <script>
 const states=new Map();
 for(const f of document.querySelectorAll("footer")){{const k="eor120."+f.dataset.id;if(!states.has(k))states.set(k,[]);states.get(k).push(f);
 for(const b of f.children) b.onclick=()=>{{let s=JSON.parse(localStorage.getItem(k)||"{{}}");if(b.textContent==="Pin")s.pin=!s.pin;else s.vote=b.textContent;localStorage.setItem(k,JSON.stringify(s));sync(k)}}}}
 function sync(k){{let s=JSON.parse(localStorage.getItem(k)||"{{}}");for(const f of states.get(k))for(const b of f.children)b.setAttribute("aria-pressed",String(b.textContent==="Pin"?!!s.pin:s.vote===b.textContent))}}
 for(const k of states.keys())sync(k)
 </script></body></html>"""
    )
    install(page)


if __name__ == "__main__":
    locations()
    publish()
