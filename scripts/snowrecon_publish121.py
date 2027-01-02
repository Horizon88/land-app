"""Release the audit with viewer links and route-free survey locations."""

from snowrecon_blocks121 import *
from snowrecon_id83 import travel
import snowrecon_dossiers as dossiers
from html import escape


def locations():
    shapes = read(W / "shapes")
    pins = {}
    geo = {}
    rows = read(W / "rows")
    layouts = read(W / "layouts")
    for r in rows + layouts:
        k = r["key"]
        f = r.get("fit")
        if not f and not r.get("corner"):
            continue
        point = [f["lon"], f["lat"]] if f else r["corner"]
        pin = pins[k] = dict(
            id=r["id"] + "-" + k if "id" in r else r["lots"][0] + "-" + k, corner=point
        )
        if f:
            g = (
                sh.from_wkb(shapes[k])
                if k in shapes
                else sh.union_all([sh.from_wkb(shapes[a]) for a in r["lots"]])
            )
            geo[k] = transform(fs.ll, g)
            if g.area >= 1:
                pin["outlines"] = {
                    k: sh.geometry.mapping(transform(fs.ll, g.simplify(0.5)))
                }
        else:
            geo[k] = sh.Point(*point)
    save(D / "locations.json", pins)
    import snowrecon_access as access

    origin = access.origin
    with patch.object(
        access,
        "origin",
        lambda g: tuple(g["coordinates"]) if g["type"] == "Point" else origin(g),
    ):
        save(D / "travel.json", travel(geo))
    dossiers.build_us()


def publish():
    rows = read(W / "rows")
    layouts = read(W / "evaluated")
    pins = read(D / "locations.json")
    trips = read(D / "travel.json")
    deck = {r["label"]: r["id"] for r in read(dossiers.OUT / "us-recovery121.json")}
    assert len(deck) == len(pins)
    for r in rows + layouts:
        if r["result"] == "recovered_floor":
            top = (r.get("cell") or r["estimate"])["high_m" if "cell" in r else "max_m"]
            r["upper_deficit_m"] = r["fit"]["floor_m"] - top
            assert r["upper_deficit_m"] > 5
            r["terrain"] = "estimated high below floor"
    save(D / "observations.json", rows)
    save(D / "layouts.json", layouts)
    counts = dict(
        positions=Counter(r["result"] for r in rows[:33]),
        archived=Counter(r["result"] for r in rows[33:]),
        comparisons=Counter(r["result"] for r in layouts if r["added"]),
        roles=Counter(r["classification"] for r in layouts if r["added"]),
        native=0,
        leads=0,
    )
    save(D / "summary.json", counts)

    def fmt(f):
        if not f:
            return "No retained footprint"
        sixth = f["stations"][5]["km"]
        return f"""{f['n']} stations · r² {f['r2'] if f['r2'] is not None else 'unknown'} · sixth {sixth:.6f} km ({sixth-60:+.6f} km from cutoff) · floor {str(f['floor_m'])+' m' if f['floor_m']is not None else 'unavailable'}"""

    def article(r):
        k = r["key"]
        s = f"<article><h3>{k} · {escape(r.get('county',r.get('parent','Idaho')))} · {r['result'].replace('_',' ')}</h3>"
        if r.get("hold"):
            s += f"<strong>{escape(r['hold'])}</strong>"
        if "archive_fit" in r:
            s += f"<p>Original observation · {fmt(r['archive_fit'])}</p>"
        if r.get("fit"):
            s += f"<p>Retained union · {r['area_m2']:.6f} m² · {fmt(r['fit'])}</p>"
        elif r["original"].get("stations"):
            s += f"<p>Earlier position · {fmt(r['original'])}</p>"
        else:
            s += f"<p>Archived n = {r['original']['n']} · r² {r['original']['r2']} · coordinates unknown</p>"
        if "upper_deficit_m" in r:
            s += f"<strong>Estimated high {r['upper_deficit_m']:.6f} m below the floor</strong>"
        if "roles" in r:
            s += f"<p>{r['classification']} · {len(r['lots'])} lots</p>"
            for v in r["roles"]:
                s += f"<p>{v['role']} · shared edge {v['edge_m']:.4f} m"
                if "upper_gain_m" in v:
                    s += f" · estimated upper gain {v['upper_gain_m']:+.4f} m · return gain {v['return_gain_m']:+.4f} m"
                s += "</p>"
        if k in pins:
            t = trips[k]
            u = deck[pins[k]["id"]]
            x, y = pins[k]["corner"]
            s += (
                "<p>km · "
                + " · ".join(
                    f"{a} {t[b]}"
                    for a, b in zip(
                        ["strip", "public", "airline", "major", "town", "50k", "100k"],
                        [
                            "strip",
                            "public",
                            "airline",
                            "major",
                            "town",
                            "city50k",
                            "city100k",
                        ],
                    )
                )
                + "</p>"
            )
            s += f'<a class="plot-open" href="../../index.html?plot=D-us-recovery121-{u}#snowrecon-dossier-us-recovery121">Open on map</a><footer data-key="{k}"><button>Keep</button><button>Pass</button><a href="https://maps.google.com/maps?q={y},{x}">Pin ↗</a></footer>'
        return s + "</article>"

    (best,) = [r for r in layouts if r["result"] == "recovered_floor"]
    page = D / "index.html"
    page.write_text(
        f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Idaho and Oregon · Geometry recovery</title>
 <style>body{{background:#eff4f0;color:#173f38;font:16px/1.5 system-ui;max-width:48rem;margin:auto;padding:1rem;overflow-wrap:anywhere}}article,header{{background:white;border-radius:14px;padding:1rem;margin:1rem 0}}h1,h3{{line-height:1.15}}strong{{color:#963b11}}summary,a,button{{color:#075c54;font-weight:650;padding:.7rem 0}}button{{font:inherit;padding:.5rem 1rem;margin:.6rem .5rem 0 0}}button[aria-pressed=true]{{background:#074d44;color:white}}</style><body><main>
 <header>SNOWRECON · IDAHO AND OREGON<h1>One extension reached six stations. Its terrain is too low.</h1>
 <p>The Bannock pair adds an estimated 27.93 m of return. Its highest estimated point is 1,938.35 m, below the 2,087.35 m floor. Two other qualifying fits lack comparable records and also fall below their floors.</p>
 <p>All 33 positions and 275 archived observations are accounted for. No layout warranted native lidar. No new lead.</p>
 <a href="README.md">Sources and limits</a> · <a href="observations.json">Observations</a> · <a href="layouts.json">Layouts</a> · <a href="disk.json">Fetch log</a></header>
 {article(best)}
 <details><summary>33 earlier positions</summary>{''.join(map(article,rows[:33]))}</details>
 <details><summary>275 archived observations</summary>{''.join(map(article,rows[33:]))}</details>
 <details><summary>Other block checks</summary>{''.join(article(r)for r in layouts if r!=best)}</details></main>
 <script>for(const f of document.querySelectorAll('footer')){{const k='recovery121.'+f.dataset.key;for(const b of f.querySelectorAll('button')){{b.onclick=()=>{{localStorage.setItem(k,b.textContent);sync()}}}}function sync(){{for(const b of f.querySelectorAll('button'))b.setAttribute('aria-pressed',String(localStorage.getItem(k)===b.textContent))}}sync()}}</script></body></html>"""
    )
    dossiers.install(page)


if __name__ == "__main__":
    locations()
    publish()
