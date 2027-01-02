"""Present the residual survey independently of frozen reports."""

from lane127 import m, read, load
from snowrecon_dossiers import navigation, US, OUT, SOURCES, location_for, records
import hashlib, json

page = US / "ut127/index.html"


def targets():
    source = SOURCES["ut127"]
    for k, x in records("ut127", source):
        uid = hashlib.sha256((source + ":" + k).encode()).hexdigest()[:16]
        yield k, dict(id=uid, label=x["id"], geometry=location_for("ut127", x, None))


from residue127 import traces
from report126 import sites as prior_sites


def sites():
    lines = traces()
    rows = {}
    for k, v in sorted(
        load("layouts").items(), key=lambda p: p[1]["variants"][0]["pre"]["sixth_km"]
    ):
        rows[k] = dict(
            id=f"{k} · Return trace · MT|{v['block']}", outline=lines[v["trace"]]
        )
    rows["W01"] = prior_sites()["W01"]
    return json.loads(json.dumps(rows))


def build():
    cards = []
    layouts = load("layouts")
    for k, t in targets():
        uid = t["id"]
        if k == "W01":
            title = "Wasatch · ownership unverified"
            travel = read("data/ut113/cards.json")[0]["travel"]
            detail = """<p>County link unavailable on 2 January 2027. No parcel requests. Reopen if the county viewer returns or the LIR key becomes unique.</p>
<p>Earlier 1 m return 149.646240234375 m · 0.353759765625 m short. No label. High value on 00-0009-9692. Building flagged on 00-0003-1273. Both smaller lots have subdivision flags and unknown high-value status. The map shows a straight road connector.</p>"""
        else:
            v = layouts[k]
            e = load("ends")[v["trace"]]
            title = f"{e['range']} · rank {e['rank']}"
            travel = load("travel")[k]
            base = v["variants"][0]["pre"]
            extra = []
            for row in v["variants"][1:]:
                roles = " · ".join(
                    i + " " + ", ".join(tags)
                    for i, tags in row["roles"].items()
                    if i not in v["block"].split("+")
                )
                extra.append(
                    f"<li>{roles} · sixth station {row['pre']['sixth_km']:.6f} km</li>"
                )
            detail = f"""<p><strong>{base['n']} stations within 60 km</strong><br>Sixth station {base['sixth_km']:.6f} km away. No qualifying floor.</p>
<p>10 m return estimate {e['median_m']:.2f} m · no native measurement. Building and high-value flags unknown.</p>"""
            if extra:
                detail += f"<details><summary>Additional layouts ({len(extra)})</summary><ul>{''.join(extra)}</ul></details>"
        trips = " · ".join(f"{name} {dist}" for name, dist in travel.items())
        cards.append(
            f"""<article id="{uid}"><small>{t['label'].split('|')[-1]}</small><h2>{title}</h2>
<a class="plot-open" href="../../index.html?plot=D-us-ut127-{uid}#snowrecon-dossier-us-ut127">Open on map</a>
{detail}<p>Rule 10 unresolved · no lead</p><details><summary>Travel distances in km</summary>{trips}</details></article>"""
        )
    return navigation(
        page,
        (m.D / "page.html").read_text().replace("<!-- cards -->", "\n".join(cards)),
    )


if __name__ == "__main__":
    m.save("sites", sites())
    (OUT / "us-ut127.json").write_text(
        json.dumps(list(dict(targets()).values()), separators=(",", ":")) + "\n"
    )
    page.parent.mkdir(exist_ok=True)
    page.write_text(build())
