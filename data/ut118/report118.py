from pathlib import Path
from html import escape
import meter118 as m
from snowrecon_dossiers import navigation, US

page = US / "report-ready" / "utah-forest-118.html"


def link(k):
    return f'<a class="plot-open" href="../../index.html?plot=D-us-ut117-{k}#snowrecon-dossier-us-ut117">Open on map</a>'


def flags(r, name):
    return (
        ", ".join(i for i, v in r["flags"].items() if any(x[name] is True for x in v))
        or "unknown"
    )


def card(r, result):
    k = r["key"]
    fit = r["fit"]
    text = [
        f'<article id="{k}"><small>{k} · {"Cache" if k.startswith("B02") else "Weber"}</small>',
        "<h2>" + " + ".join(r["lots"]) + "</h2>",
        link(k),
    ]

    def line(a):
        text.append("<p>" + escape(a) + "</p>")

    if r["scope"] == "missing_cache":
        line(
            "Queued · extension geometry missing from the cache. No measurement of this pair."
        )
    elif r["scope"] == "partial diagnostic":
        line(
            "Partial anchor only · the cached footprint lacks "
            + str(-next(iter(r["cuts"].values()))["delta_m2"])
            + " m² of the earlier anchor. The full layout stays queued."
        )
    else:
        line("Cached footprint · " + result["status"].replace("_", " "))
    if "endpoints" in result:
        v = result["endpoints"]
        stop = v["supported"] or v["longest"]
        line(
            f"Return {stop['return_m']} m · road gap {stop['road_m']} m. Start {stop['start_m']} m, margin {stop['start_m']-fit['floor_m']} m. {v['above_within']} supported stops."
        )
    elif "grid" in result:
        line(
            f"Native coverage incomplete · {result['grid']['missing']} required cells missing."
        )
    line(f"Own floor {fit['floor_m']} m · {fit['n']} stations · r² {fit['r2']}.")
    text.append(
        f'<p class="warning">Built flags · {flags(r,"built")}<br>High total · {flags(r,"high")}</p><details><summary>Terrain, coverage and travel</summary>'
    )
    if r["r_median_m"] is None:
        line("10 m proxy unavailable · incomplete coverage.")
    else:
        line(f"10 m estimates · median {r['r_median_m']} m · p90 {r['r_p90_m']} m.")
    if "steep_pct" in result:
        line(
            f"Above 35° · {result['steep_pct']}%, longest {result['longest_m']} m. Cat clear {result['clear']['cat']}, return clear {result['clear']['return']}. Avalanche source area {result['exposure'].get('avalanche_exposure',{}).get('area_m2','unknown')} m². Stability unknown."
        )
        line(f"Vertical {result['vertical_m']} m · {result['days']} days.")
    if "grid" in result:
        line(
            f"Valid cells {result['valid_required_cells']} of {result['grid']['required']} required. Signed shortfall {result.get('short_m','unknown')} m."
        )
    if k.startswith("B02"):
        line(
            f"Mapped connector outside the layout · {result['endpoints']['longest']['outside_m']} m. Legal passage unknown."
        )
    if r["key"].startswith("B02"):
        line(
            "Cached state polygons have gaps. The retained lot areas differ by less than 0.02 m² per lot from #740. Treat this as a terrain check only."
        )
    line(
        f"Native ranges · {result['cached_bytes']} bytes reused · {result['new_bytes']} new."
    )
    line("Distances in km · " + " · ".join(f"{x} {d}" for x, d in r["travel"].items()))
    text.append(
        '</details><div class="actions"><button>Keep</button><button>Pass</button><button>Pin</button></div></article>'
    )
    return "".join(text)


def build():
    rows = m.load("desk")
    results = m.load("results")
    assert len(results) == 6 and not any(
        x.get("endpoints", {}).get("supported") for x in results.values()
    )
    cards = "".join(card(r, results[r["key"]]) for r in rows)
    rings = "".join(
        f"<p>{r['block']} · {r['verified_edge_m']} m verified shared edge within the same block. Further neighbours unknown because the extension polygon is missing. {link(r['block']+'-2')}</p>"
        for r in m.load("rings")
    )
    fields = m.load("fields")
    assert len(fields) == 10 and all(
        not v["entity"] and not v["postal"] for c in fields.values() for v in c.values()
    )
    msg = "Across ten counties, the SGID and LIR schemas lacked the checked entity and mailing fields. The earlier in-memory matches remain the only verified grouping evidence."
    count = sum("endpoints" in v for v in results.values())
    return navigation(
        page,
        (m.D / "page.html")
        .read_text()
        .replace("CARDS", cards)
        .replace("FIELDS", msg)
        .replace("RINGS", rings)
        .replace(
            "STATUS",
            f"No qualifying return in {count} native checks. Three layouts were replayed, one was checked in part and two await parcel geometry.",
        ),
    )


if __name__ == "__main__":
    page.write_text(build())
