"""Present the residual survey independently of frozen reports."""

from run122 import m, old
from report120 import flags
from snowrecon_dossiers import navigation, US, OUT, SOURCES, location_for, records
import hashlib, json
from shapely.ops import transform
import grid, shapely as sh

page = US / "ut122/index.html"


def rows():
    return old("weber") + [v for v in old("uintas") if v["key"] in m.load("catalog")]


def sites():
    out = {}
    for v in rows():
        k = v["key"]
        g = transform(grid.inv, sh.geometry.shape(v["geometry"]))
        scope = "UT|Weber|" if k.startswith("B") else "UT|"
        out[k] = dict(
            id=k + " · Survey · " + scope + " + ".join(v["lots"]),
            outline=sh.geometry.mapping(g),
        )
    return out


def targets():
    source = SOURCES["ut122"]
    for k, x in records("ut122", source):
        uid = hashlib.sha256((source + ":" + k).encode()).hexdigest()[:16]
        yield k, dict(id=uid, label=x["id"], geometry=location_for("ut122", x, None))


def weber(k):
    r = old("weber-results")[k]
    ring = m.load("rings")[k[:3]]
    s = r["endpoints"]["longest"]
    contacts = ring["contacts"][ring["ids"][1]]
    details = "".join(
        f"""<li>{v['lot']} · {v['relation']} · {v['edge_m']} m shared · {v['gap_m']} m gap · {v['role']}</li>"""
        for v in contacts
    )
    return f"""<p><b>Archived 1 m return {s['return_m']} m</b><br>{r['short_m']} m short. Start {s['start_m']} m, {abs(r['margin_m'])} m {'below' if r['margin_m']<0 else 'above'} floor. No discretion.</p>
 <p>Anchor {ring['before_m']} m · pair {ring['after_m']} m. No untried connected neighbour.</p>
 <details><summary>{len(contacts)} extension contacts</summary><ul>{details}</ul></details>
 <details><summary>Terrain and road</summary>Mapped road {s['road_m']} m · capacity {r['days']} days · steep share {r['steep_pct']}% · longest sustained section above 35° {r['longest_m']} m · avalanche exposure above return {r['exposure']['avalanche_exposure']['area_m2']} m². Avoids sustained steep terrain · cat {r['clear']['cat']} · return {r['clear']['return']}.</details>"""


def uintas(k):
    a = m.load("catalog")[k]
    if k in m.load("coverage"):
        c = m.load("coverage")[k]
        return f"""<p><b>Incomplete native grid</b></p><p>{c['valid']:,} of {c['required']:,} required cells valid. {c['missing']:,} missing. No measurement.</p>"""
    if a.get("error"):
        assert a["http"] == 504 and m.load("catalog")["U01-4"]["items"] == []
        assert sh.box(*m.load("catalog")["U01-4"]["bounds"]).covers(
            sh.box(*a["bounds"])
        )
        return "<p>HTTP 504 · direct lookup unresolved. The wider U01-4 search covered this extent and returned no products. No measurement.</p>"
    return "<p>No 1 m product returned. Terrain remains unmeasured.</p>"


def build():
    t = dict(targets())
    cards = []
    for v in rows():
        k = v["key"]
        uid = t[k]["id"]
        region = "Weber" if k.startswith("B") else "Uintas"
        detail = weber(k) if region == "Weber" else uintas(k)
        trips = " · ".join(f"{name} {dist}" for name, dist in v["travel"].items())
        fit = v["fit"]
        cards.append(
            f"""<article data-region="{region}" id="{uid}"><small>{region} · {k}</small>
  <h2>{' + '.join(v['lots'])}</h2>
  <a class="plot-open" href="../../index.html?plot=D-us-ut122-{uid}#snowrecon-dossier-us-ut122">Open on map</a>
  {detail}<p>Archived fit · {fit['n']} stations · r² {fit['r2']} · {fit['floor_m']} m</p>
  <details><summary>Lot flags and travel</summary>{flags(v)}<p>Distances in km · {trips}</p></details>
  <footer><button>Keep</button><button>Pass</button><button>Pin</button></footer></article>"""
        )
    return navigation(
        page,
        (m.D / "page.html").read_text().replace("<!-- cards -->", "\n".join(cards)),
    )


if __name__ == "__main__":
    m.save("sites", sites())
    (OUT / "us-ut122.json").write_text(
        json.dumps(list(dict(targets()).values()), separators=(",", ":")) + "\n"
    )
    page.parent.mkdir(exist_ok=True)
    page.write_text(build())
