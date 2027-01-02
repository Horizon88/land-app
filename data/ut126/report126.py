"""Present the residual survey independently of frozen reports."""

from lane126 import m, read, load, fallback
from snowrecon_dossiers import navigation, US, OUT, SOURCES, location_for, records
import hashlib, json
from shapely.ops import transform
import grid, shapely as sh

page = US / "ut126/index.html"


def targets():
    source = SOURCES["ut126"]
    for k, x in records("ut126", source):
        uid = hashlib.sha256((source + ":" + k).encode()).hexdigest()[:16]
        yield k, dict(id=uid, label=x["id"], geometry=location_for("ut126", x, None))


def sites():
    w = read("data/ut113/cards.json")[0]
    assert w["inside"]["return_m"] == read("data/ut114/row.json")["return_m"]

    def site(key, county, lots, xy):
        line = transform(grid.inv, sh.LineString(xy))
        return dict(
            id=f"{key} · Survey window · {county}|{lots}",
            outline=json.loads(json.dumps(sh.geometry.mapping(line))),
        )

    return dict(
        W01=site("W01", "Wasatch", w["key"].split("|")[-1], w["inside"]["connector"]),
        IR01=site(
            "IR01",
            "Iron",
            "D-0316-0319-0000",
            read("data/ut125/winter.json")["geometry"]["coordinates"],
        ),
    )


def build():
    iron = load("iron")
    r = read("data/ut114/row.json")
    assert load("wasatch") == fallback()
    info = {
        "W01": (
            "Wasatch · ownership unverified",
            read("data/ut113/cards.json")[0],
            f"""<p>The county viewer timed out again. Two matching external shapes remain. No terrain label or new block search.</p>
<p>Earlier 1 m return {r['return_m']} m · {r['short_m']} m short. Start {r['margin_m']:.3f} m above the archived floor. Mapped road {r['road_m']:.2f} m away.</p>
<p>High value on 00-0009-9692. Building indicated on 00-0003-1273. Both smaller lots have subdivision flags and unknown high-value status.</p>""",
        ),
        "IR01": (
            "Iron · private crossing",
            read("data/ut125/evaluation.json")["IR01"],
            f"""<p>No connector to this endpoint within the verified block. The six lots form two pieces. The piece containing the stop ends at least {iron['endpoint_gap_m']:.2f} m from the road point.</p>
<p>Of {iron['road_m']:.2f} m straight to the road, {iron['inside_m']:.2f} m lies on the anchor and {iron['outside_m']:.2f} m crosses another private block. High value on the anchor. No building flagged.</p>""",
        ),
    }
    cards = []
    for k, t in targets():
        title, v, detail = info[k]
        uid = t["id"]
        travel = " · ".join(f"{name} {dist}" for name, dist in v["travel"].items())
        cards.append(
            f"""<article id="{uid}"><small>{t['label'].split('|')[-1]}</small><h2>{title}</h2>
<a class="plot-open" href="../../index.html?plot=D-us-ut126-{uid}#snowrecon-dossier-us-ut126">Open on map</a>
{detail}<details><summary>Travel distances in km</summary>{travel}</details></article>"""
        )
    return navigation(
        page,
        (m.D / "page.html").read_text().replace("<!-- cards -->", "\n".join(cards)),
    )


if __name__ == "__main__":
    m.save("wasatch", fallback())
    m.save("sites", sites())
    (OUT / "us-ut126.json").write_text(
        json.dumps(list(dict(targets()).values()), separators=(",", ":")) + "\n"
    )
    page.parent.mkdir(exist_ok=True)
    page.write_text(build())
