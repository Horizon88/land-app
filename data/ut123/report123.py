"""Present the residual survey independently of frozen reports."""

from lane123 import m, read
from report120 import flags
from snowrecon_dossiers import navigation, US, OUT, SOURCES, location_for, records
import hashlib, json
from shapely.ops import transform
import grid, shapely as sh

page = US / "ut123/index.html"


def targets():
    source = SOURCES["ut123"]
    for k, x in records("ut123", source):
        uid = hashlib.sha256((source + ":" + k).encode()).hexdigest()[:16]
        yield k, dict(id=uid, label=x["id"], geometry=location_for("ut123", x, None))


def rows():
    yield from m.load("groups")
    review = read("data/ut81/review.json")["data"]["others"]
    for j, k in enumerate(m.load("iron")["layouts"]):
        lots = k.split("+")
        yield dict(
            key=f"I{j+1}",
            county="Iron",
            lots=lots,
            flags={i: m.load("iron-flags")[i] for i in lots},
            **review["Iron|" + k],
        )


def sites():
    points = {v["label"]: v["geometry"] for v in read(OUT / "us-discretion-ut.json")}
    out = {}
    for v in rows():
        k = v["key"]
        if v["county"] == "Iron":
            label = "Iron|" + "+".join(v["lots"])
            shape = points[label]
        else:
            label = (
                k
                + " · Survey · UT|"
                + ("San Juan|" if v["county"] == "San Juan" else "")
                + v["anchor"]
            )
            shape = sh.geometry.mapping(
                transform(grid.inv, sh.geometry.shape(v["geometry"]))
            )
        out[k] = dict(id=label, outline=shape)
    return out


def details(v):
    if v["county"] == "Iron":
        a = m.load("iron")
        return f"""<p><b>Discretion with steep review · {150-a['drop_m']} m short</b></p>
  <p>Archived return {a['drop_m']} m. Start {a['heights'][0]} m, {a['margin_m']} m above the archived floor of {a['floor_m']} m. Brian Head control and identity unresolved. Map shows archive point.</p>
  <details><summary>Steep terrain</summary>Above 35° · {v['steep_pct']}% · longest sustained section {v['longest_m']} m · avalanche exposure above return {v['exposure']['area_m2']} m². Avoids sustained steep terrain · cat {v['safe']['cat']} · return {v['safe']['return']}.</details>"""
    proxy = (
        "No cached path crosses."
        if v["proxy_median_m"] is None
        else f"Crossing path estimate {v['proxy_median_m']:.2f} m for ranking only."
    )
    ring = "".join(
        f"<li>{r['lot']} · {r['edge_m']} m shared · {r['gap_m']} m gap · {r['reason']}</li>"
        for r in v["ring"]
    )
    return f"""<p><b>{v['fit']['n']} of 6 stations · no floor</b></p><p>{proxy} Return unmeasured. Resort control unresolved.</p>
 <details><summary>{len(v['ring'])} contacts within 5 m</summary><ul>{ring}</ul></details>"""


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
  <a class="plot-open" href="../../index.html?plot=D-us-ut123-{uid}#snowrecon-dossier-us-ut123">Open on map</a>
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
    (OUT / "us-ut123.json").write_text(
        json.dumps(list(dict(targets()).values()), separators=(",", ":")) + "\n"
    )
    page.parent.mkdir(exist_ok=True)
    page.write_text(build())
