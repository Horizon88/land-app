from recovery119 import disk
from snowrecon_dossiers import navigation, US, OUT, records, location_for, SOURCES
import hashlib, json
from html import escape

page = US / "ut119/index.html"


def targets():
    source = SOURCES["ut119"]
    for key, x in records("ut119", source):
        uid = hashlib.sha256((source + ":" + key).encode()).hexdigest()[:16]
        yield key, dict(id=uid, label=x["id"], geometry=location_for("ut119", x, None))


def details(f):
    return (
        f"""<p>Centroid {f['centroid']} · n = {f['n']} · r² {f['r2']} · floor unknown</p><ol>"""
        + "".join(
            f"<li>{s['ghcn']} · {s['km']} km · {s['bearing_deg']}°</li>"
            for s in f["stations"]
        )
        + "</ol>"
    )


def card(k, r, e, t):
    uid = t[k]["id"]
    f = r["station_fit"]
    s = f["stations"][5]
    html = f"""<article id="{uid}" data-region="{k[:2]}" data-kept="{int(r['kept'])}">
 <small>{r['source']} · {r['reason']}</small><h2>{escape(k.replace('|',' · ').replace('+',' + '))}</h2>
 <a class="plot-open" href="../../index.html?plot=D-us-ut119-{uid}#snowrecon-dossier-us-ut119">Open on map</a>
 <p>Station 6 is <b>{s['km']-60:.3f} km outside</b> the radius. P90 estimate {r['p90_m']:.2f} m.</p>"""
    if e:
        c = r["native"]
        flags = lambda field: ", ".join(
            "unknown" if x is None else "yes" if x else "no" for x in c[field]
        )
        travel = " · ".join(f"{a} {b}" for a, b in c["getting_there_km"].items())
        html += f"""<p><b>{e['status']}</b> · Native return {c['return_m']} m · relief {c['relief_m']} m · road {c['road_m']} m</p>
 <p>Built {flags('built_on')} · high value {flags('high_value')} · resort control unresolved.</p>
 <p>Above 35° {c['steep_pct']}% · longest {c['steep_max_run_m']} m · avalanche exposure {c['exposure']}%. Cat and return avoid sustained steep terrain.</p>
 <p>Travel (km) · {travel}</p>"""
        if "added" in e:
            html += f"""<p>Adding {e['added']} across {e['edge_m']} m shifts the centroid {e['shift_m']} m. Return, relief and road reach are unchanged. No verified capacity gain. Station 6 remains {e['after']['stations'][5]['km']} km away.</p><details><summary>Combined footprint</summary>{details(e['after'])}</details>"""
        else:
            html += "<p>No further verified adjoining lot in this block.</p>"
    return (
        html
        + f"""<details><summary>Station distances and bearings</summary><p>Median estimate {r['median_m']} m · P90 {r['p90_m']} m</p>{details(f)}</details>
 <footer><button>Keep</button><button>Pass</button><button>Pin</button></footer></article>"""
    )


def build():
    p = disk.load("population")
    e = disk.load("extensions")
    t = dict(targets())
    cards = "\n".join(
        card(k, p[k], e.get(k), t)
        for k in sorted(
            p,
            key=lambda k: (
                k not in e,
                "added" not in e.get(k, {}),
                k[:2] != "WY",
                -p[k]["p90_m"],
            ),
        )
    )
    return navigation(
        page, (disk.D / "page.html").read_text().replace("<!-- cards -->", cards)
    )


if __name__ == "__main__":
    page.parent.mkdir(exist_ok=True)
    page.write_text(build())
    (OUT / "us-ut119.json").write_text(
        json.dumps(list(dict(targets()).values()), separators=(",", ":")) + "\n"
    )
