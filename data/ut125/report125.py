"""Present the residual survey independently of frozen reports."""

from lane125 import m, prior
from pyproj import Transformer
from report120 import flags
from snowrecon_dossiers import navigation, US, OUT, SOURCES, location_for, records
import hashlib, json
from shapely.ops import transform
import grid, shapely as sh

page = US / "ut125/index.html"


def targets():
    source = SOURCES["ut125"]
    for k, x in records("ut125", source):
        uid = hashlib.sha256((source + ":" + k).encode()).hexdigest()[:16]
        yield k, dict(id=uid, label=x["id"], geometry=location_for("ut125", x, None))


def rows():
    layouts = {v["key"]: v for v in prior("layouts")}
    for k, r in m.load("evaluation").items():
        v = layouts[k]
        yield dict(
            key=k,
            county="Anchor" if k == "IR01" else "Earlier" if v["shortlist"] else "New",
            lots=v["lots"],
            outline=sh.geometry.mapping(
                transform(grid.inv, sh.geometry.shape(v["geometry"]))
            ),
            travel=r["travel"],
            flags={i: prior("flags")[i] for i in v["lots"]},
            result=r,
        )


def sites():
    return {
        v["key"]: dict(
            id=v["key"] + " · Survey window · Iron|" + "+".join(v["lots"]),
            outline=v["outline"],
        )
        for v in rows()
    }


def details(v):
    a = v["result"]
    label = a["label"].replace("_", " ") if a["label"] else str(a["reason"])
    fit = a["fit"]
    distance = min(m.load("comparison")["lots"][i]["gap_m"] for i in a["lots"])
    return f"""<p><b>{label} · {a['short_m']:.3f} m short · Rule 10 unresolved</b></p>
 <p>Return {a['return_m']} m on native 1 m data. Start {a['start_m']} m, {a['margin_m']} m above floor.</p>
 <p>Road {a['road_m']:.2f} m · {a['days']:.3f} days · state ski boundary {distance:.2f} m away</p>
 <details><summary>Floor and route</summary>Floor {fit['floor_m']} m · {fit['n']} stations · r² {fit['r2']}. Credited lots {' + '.join(a['credited'])}. No extra floor credit for surplus land.</details>
 <details><summary>Steep terrain and avalanche exposure</summary>Above 35° · {a['steep_pct']:.3f}% · longest section {a['longest_m']:.2f} m · exposure above return {a['exposure']['area_m2']} m². Cat and descent avoid sustained steep sections.</details>"""


def build():
    t = dict(targets())
    cards = []
    for v in rows():
        k = v["key"]
        uid = t[k]["id"]
        region = v["county"]
        detail = details(v)
        trips = " · ".join(f"{name} {dist}" for name, dist in v["travel"].items())

        cards.append(
            f"""<article data-region="{region}" id="{uid}"><small>{region} · {k}</small>
  <h2>{' + '.join(v['lots'])}</h2>
  <a class="plot-open" href="../../index.html?plot=D-us-ut125-{uid}#snowrecon-dossier-us-ut125">Open on map</a>
  {detail}
  <details><summary>Lot flags and travel</summary>{flags(v)}<p>Distances in km · {trips}</p></details>
  <footer><button>Keep</button><button>Pass</button><button>Pin</button></footer></article>"""
        )
    return navigation(
        page,
        (m.D / "page.html").read_text().replace("<!-- cards -->", "\n".join(cards)),
    )


if __name__ == "__main__":
    m.save("sites", sites())
    (OUT / "us-ut125.json").write_text(
        json.dumps(list(dict(targets()).values()), separators=(",", ":")) + "\n"
    )
    page.parent.mkdir(exist_ok=True)
    page.write_text(build())
