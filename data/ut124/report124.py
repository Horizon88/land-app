"""Present the residual survey independently of frozen reports."""

from geo124 import m, read, ad, layouts, sh, ids, iron
from pyproj import Transformer
from report120 import flags
from snowrecon_dossiers import navigation, US, OUT, SOURCES, location_for, records
import hashlib, json
from shapely.ops import transform
import grid, shapely as sh

page = US / "ut124/index.html"


def targets():
    source = SOURCES["ut124"]
    for k, x in records("ut124", source):
        uid = hashlib.sha256((source + ":" + k).encode()).hexdigest()[:16]
        yield k, dict(id=uid, label=x["id"], geometry=location_for("ut124", x, None))


def unsorted_rows():
    ledger = read("data/snowrecon_us_rank61/sites.json")[ad.A]
    for j, (k, z, p) in enumerate(layouts()):
        lots = k.split("+")
        if z == 32612:
            v = read("data/ut81/review.json")["data"]["others"]["Iron|" + k]
            yield dict(
                key="O%d" % (j + 1),
                county="Original",
                lots=lots,
                outline=sh.geometry.mapping(transform(grid.inv, p)),
                travel=v["travel"],
                flags={i: read("data/ut123/iron-flags.json")[i] for i in lots},
            )
        else:
            flags = {}
            for i in lots:
                a = ledger["ledger"][i][0]
                flags[i] = [
                    dict(
                        built=a["improved"],
                        high=a["high_value"],
                        subdivision=m.load("adams")["lots"][i]["plat"],
                    )
                ]
            yield dict(
                key="A%d" % (j - 3),
                county="Adams",
                lots=lots,
                outline=sh.geometry.mapping(
                    transform(
                        Transformer.from_crs(z, 4326, always_xy=True).transform, p
                    )
                ),
                travel=ledger["travel_check"][k],
                flags=flags,
            )
    for r in m.load("layouts"):
        yield dict(
            key=r["key"],
            county="Block",
            lots=r["lots"],
            outline=sh.geometry.mapping(
                transform(grid.inv, sh.geometry.shape(r["geometry"]))
            ),
            travel=m.load("travel")[r["key"]],
            flags={i: m.load("flags")[i] for i in r["lots"]},
        )


def rows():
    return sorted(
        unsorted_rows(),
        key=lambda v: v["county"] == "Original" and ids[-1] in v["lots"],
    )


def sites():
    return {
        v["key"]: dict(
            id=v["key"]
            + " · Survey window · "
            + ("Iron|" if v["county"] != "Adams" else "ID|")
            + "+".join(v["lots"]),
            outline=v["outline"],
        )
        for v in rows()
    }


def details(v):
    k = "+".join(v["lots"])
    if v["county"] == "Adams":
        s = m.load("ski")[k]
        return f"""<p><b>Resort control unresolved</b></p><p>County records match across these lots. Nearest operating run {s['runs']['gap_m']:.2f} m. Permit distance unknown. No parcel-specific plat or development clearance.</p>"""
    if v["county"] == "Original":
        r = m.load("floors")[k]
        t = r["fit"]
        note = "D-0342 receives no floor credit." if r["role"] else ""
        note2 = (
            "not a lead: resort or club land · full mailing match to 11 records intersecting the state ski boundary. Entities differ. Control remains unproven."
            if ids[-1] in v["lots"]
            else "Resort control unresolved."
        )
        return f"""<p><b>Different ownership blocks · no discretion</b> · {note2}</p><p>Archived 1 m return {r['return_m']} m · {r['short_m']} m short. Start {iron['heights'][0]} m · {r['margin_m']} m above floor. Steep review remains open.</p><p>{t['n']} stations · r² {t['r2']} · floor {t['floor_m']} m · sixth station {t['sixth'][1]} km. {note}</p>"""
    r = m.load("blocks")[v["key"]]
    if not r.get("measured"):
        return "<p>" + r["reason"] + "</p>"
    a = m.load("results")[v["key"]]
    return f"""<p><b>Resort control unresolved · no discretion</b></p><p>1 m source · {r['return_m']} m return · {r['short_m']} m short. Start {r['margin_m']} m above floor. Road {r['road_m']} m ({a["endpoints"]["longest"]["outside_m"]:.2f} m off footprint, passage unknown) · {a['days']:.2f} days. Change from anchor {r['change_m']} m.</p>
 <details><summary>Steep terrain</summary>Above 35° · {a['steep_pct']}% · longest sustained section {a['longest_m']} m · avalanche exposure above return {a['exposure']['avalanche_exposure']['area_m2']} m². Avoids sustained steep terrain · cat {a['clear']['cat']} · return {a['clear']['return']}.</details>"""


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
  <a class="plot-open" href="../../index.html?plot=D-us-ut124-{uid}#snowrecon-dossier-us-ut124">Open on map</a>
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
    (OUT / "us-ut124.json").write_text(
        json.dumps(list(dict(targets()).values()), separators=(",", ":")) + "\n"
    )
    page.parent.mkdir(exist_ok=True)
    page.write_text(build())
