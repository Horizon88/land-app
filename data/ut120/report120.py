from run120 import m
from snowrecon_dossiers import navigation, US, OUT, SOURCES, location_for, records
from shapely.ops import transform
import grid, shapely as sh
from html import escape
import hashlib, json

page = US / "ut120/index.html"


def sites():
    out = {}
    for v in m.load("weber") + m.load("uintas"):
        k = v["key"]
        p = transform(grid.inv, sh.geometry.shape(v["geometry"]))
        label = k + " · Survey"
        if all(i.replace("-", "").isdigit() for i in v["lots"]):
            label += (" · UT|Weber|" if k.startswith("B") else " · UT|") + " + ".join(v["lots"])
        out[k] = dict(id=label, outline=sh.geometry.mapping(p))
    return out


def targets():
    source = SOURCES["ut120"]
    for k, x in records("ut120", source):
        uid = hashlib.sha256((source + ":" + k).encode()).hexdigest()[:16]
        yield k, dict(id=uid, label=x["id"], geometry=location_for("ut120", x, None))


def flags(v):
    def flag(rows, key):
        values = [x[key] for x in rows]
        return (
            "yes"
            if True in values
            else (
                "no signal" if values and all(x is False for x in values) else "unknown"
            )
        )

    return "".join(
        f"<p>{i} · built {flag(rows,'built')} · high value {flag(rows,'high')} · subdivision {flag(rows,'subdivision')}</p>"
        for i, rows in v["flags"].items()
    )


def card(v, result, uid):
    k = v["key"]
    label = "Weber" if k.startswith("B") else "Uintas"
    f = v["fit"]
    stop = (result or {}).get("endpoints", {}).get("longest")
    html = f"""<article id="{uid}" data-region="{label}" data-kept="{int(bool(stop))}">
 <small>{k} · {v.get('county',label)} · {v.get('identity','verified')} identity</small>
 <h2>{' + '.join(v['lots'])}</h2>
 <a class="plot-open" href="../../index.html?plot=D-us-ut120-{uid}#snowrecon-dossier-us-ut120">Open on map</a>
 <p>Floor {f['floor_m']} m · {f['n']} stations · r² {f['r2']}</p>"""
    if stop:
        margin = stop["start_m"] - f["floor_m"]
        short = 150 - stop["return_m"]
        html += f"""<p><b>1 m lidar · {stop['return_m']:.2f} m return</b><br>{abs(short):.3f} m {'short of' if short>0 else 'over'} 150 m · start {abs(margin):.3f} m {'below' if margin<0 else 'above'} floor</p>
  <p>{'Below the snow floor · no discretion.' if margin<0 else ''} Supported stops {result['endpoints']['above_within']} · {result['status']}.</p>
  <details><summary>Native measurements</summary>
  <p>Return {stop['return_m']} m · gap to 150 m {short} m · floor margin {margin} m · start {stop['start_m']} m · mapped road {stop['road_m']} m · vertical {result['vertical_m']} m · capacity {result.get('days') if result.get('days') is not None else 'unknown'} days</p>
  <p>Steep share {result['steep_pct']}% · longest above 35° {result['longest_m']} m · avalanche exposure {result['exposure']['avalanche_exposure']['area_m2']} m². Avoids sustained steep terrain · cat {result['clear']['cat']} · return {result['clear']['return']}.</p>
  <p>{result['valid_required_cells']} valid required cells.</p></details>"""
    elif result:
        reason = result["status"]
        if result.get("grid"):
            reason = f"{result['grid']['missing']} of {result['grid']['required']} required cells missing"
        elif reason == "no eligible native grid":
            reason = "no 1 m products returned for the combined extent"
        html += f"<p>Native check unresolved · {reason}. No measurement.</p>"
    else:
        html += (
            "<p>"
            + (
                "Outside the 15 native checks."
                if v["status"] == "estimate"
                else "Incomplete grid coverage after boundary checks."
            )
            + "</p>"
        )
    if "r_p90_m" in v:
        html += (
            f"<p>10 m P90 estimate {v['r_p90_m']} m · terrain high {v['high_m']} m</p>"
        )
    if label == "Weber":
        a = m.load("rings")[k[:3]]
        html += f"<p>Pair edge {a['edge_m']} m · retained {a['retained_edge_m']} m · {len(a['contacts'][a['ids'][1]])} extension contacts</p>"
    else:
        html += f"<p>OpenSkiMap separation {v['rule10']['gap_m']:.1f} m · 25 km check {'triggered' if v['rule10']['trigger'] else 'outside radius'}</p>"
    journey = " · ".join(f"{a} {d}" for a, d in v["travel"].items())
    return (
        html
        + f"""<details><summary>Lot flags and travel</summary>{flags(v)}<p>Distances in km · {journey}</p></details>
 <footer><button>Keep</button><button>Pass</button><button>Pin</button></footer></article>"""
    )


def build():
    t = dict(targets())
    cards = []
    for section in ["weber", "uintas"]:
        results = m.load(section + "-results")
        for v in m.load(section):
            k = v["key"]
            cards.append(card(v, results.get(k), t[k]["id"]))
    return navigation(
        page,
        (m.D / "page.html").read_text().replace("<!-- cards -->", "\n".join(cards)),
    )


if __name__ == "__main__":
    m.save("sites", sites())
    (OUT / "us-ut120.json").write_text(
        json.dumps(list(dict(targets()).values()), separators=(",", ":")) + "\n"
    )
    page.parent.mkdir(exist_ok=True)
    page.write_text(build())
