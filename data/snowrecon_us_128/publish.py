"""Rebuild the public review and ledger from dated, anonymous evidence."""

import json
from hashlib import sha256

import snowrecon_dossiers as nav

from .decision import disposition, eligible
from .ends import US, D, W, cache, rank, read, save, sh

P = US / "ends128"
B = US / "report-ready/baker-186"


def archive():
    lots = read(W / "lots")
    blocks = read(D / "blocks.json")
    prior = read(D / "excluded.json")
    for k in blocks:
        ids = k.split("+")
        assert set(ids) != {"Bannock-9015", "Bannock-9477"}
        assert not any({lots[i]["lot"] for i in ids} == set(v) for v in prior.values())
    P.mkdir(exist_ok=True)
    save(
        P / "locations.json",
        {
            k: {
                "id": "ID · "
                + k.replace("Bear Lake-", "BL-").replace("Caribou-", "CB-"),
                "outline": sh.geometry.mapping(sh.from_wkb(w)),
            }
            for k, w in reversed(list(read(W / "shapes").items()))
        },
    )


def ledger():
    rows = rank()
    traces = read(D / "traces.json")
    blocks = read(D / "blocks.json")
    for r in rows:
        i = r["rank"]
        if str(i) in traces:
            t = traces[str(i)]
            r.update(
                status="block review",
                original_trace=t["status"],
                layouts={k: v["status"] for k, v in blocks.items() if i in v["ranks"]},
            )
            for k in r["layouts"]:
                if k in read(D / "native.json"):
                    r["layouts"][k] = "native measured"
        else:
            assert r["upper_margin_m"] < 0
    assert not any(v["bottom_ranks"] for v in read(D / "covered.json").values())
    save(
        D / "bottoms.json",
        {
            "distinct": cache["distinct_bottoms"],
            "selected": 40,
            "unselected": 1332,
            "blocked": {
                "count": cache["below_cut"],
                "reason": "below_cut count only in #651. Coordinates, coverage and fit unknown.",
            },
            "ranked": rows,
        },
    )


def baker():
    p = B / "evidence.json"
    e = read(p)
    e["road_review"] = read(D / "baker.json")
    assert e["outcome"] == e["road_review"]["outcome"]
    p.write_text(json.dumps(e, separators=(",", ":")) + "\n")


def diligence():
    d = read(D / "review.json")
    a = read(D / "native.json")["Bear Lake-5702"]
    assert disposition(d) == "unresolved" and eligible(
        a["measurement"]["best"], a["measurement"]["fit"]["floor_m"]
    )
    missing = [
        "mailing",
        "parents",
        "private_club",
        "built_out_subdivision",
        "improved",
        "high_assessment",
        "deed",
        "swap",
        "sale",
        "winter_service",
        "public_passage",
        "avalanche",
    ]
    save(
        P / "review.json",
        {
            "site": "Bear Lake-5702",
            "date": "2027-01-02",
            "status": "terrain only",
            "resort_or_club": disposition(d),
            "evidence": d,
            "unknowns": {k: "unknown" for k in missing},
            "travel_km": a["travel"],
            "permit_limit": "Five distant polygons only. No local completeness.",
            "county": "Public county snowplow application is not a site permit. Assessor, planning, clerk and treasurer pages establish no lot-specific rights or sale status.",
            "sources": [
                v["url"]
                for v in read(D / "http.json") + read(D / "meter.json")
                if v["tag"]
                in (
                    "reference",
                    "bearcounty",
                    "clerk",
                    "id-treasurer",
                    "id-assessor",
                    "id-planning-and-zoning",
                    "permit sample",
                )
            ],
        },
    )


def publish():
    diligence()
    ledger()
    baker()
    source = "us-ends128"
    deck = nav.OUT / (source + ".json")
    rows = [
        {
            "id": sha256(("locations:" + key).encode()).hexdigest()[:16],
            "label": v["id"],
            "geometry": v["outline"],
        }
        for key, v in nav.records("ends128", "locations")
    ]
    deck.write_text(json.dumps(rows, separators=(",", ":")) + "\n")
    reports = nav.OUT / "reports.json"
    save(reports, {**read(reports), source: source})
    rows = read(deck)
    html = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Bear Lake and Caribou · Idaho</title>
<style>body{margin:auto;max-width:42rem;padding:1rem;background:#f5f7f4;color:#1b3233;font:1rem/1.55 system-ui;overflow-wrap:anywhere}article{background:white;border-top:4px solid #217269;padding:1rem;margin:1.4rem 0}h1,h2{line-height:1.16}a{color:#056459}summary{font-weight:600;cursor:pointer}</style></head><body><main>
<small>SOUTHEAST IDAHO · 2 JAN 2027</small><h1>Two returns on 1 m lidar</h1>
<p>Partial coverage. Of 1,332 unselected stops, 259 retained coordinates. The other 1,073 survive as a count only. We checked 27 corridors and 99 layouts. Mapped roads do not establish access.</p>"""
    for row in rows:
        k = (
            row["label"]
            .split(" · ")[-1]
            .replace("BL-", "Bear Lake-")
            .replace("CB-", "Caribou-")
        )
        r = read(D / "native.json")[k]
        a = r["measurement"]
        f = a["fit"]
        t = r["terrain"]
        x = r["route"]["exposure"]
        bear = k == "Bear Lake-5702"
        outcome = (
            "Terrain thresholds met · diligence unresolved"
            if bear
            else "Return short by 25.581055 m"
        )
        html += f"""<article><h2>{k}</h2><strong>{outcome}</strong><p><a class="plot-open" href="../../index.html?plot=D-us-ends128-{row["id"]}#snowrecon-dossier-us-ends128">Open on map</a></p>
<p>{t["return_m"]:.6f} m return · {t["road_m"]:.6f} m to a mapped road · {t["days"]:.6f} days of capacity.</p>
<p>Start {a["longest"]["start_m"]:.6f} m · snow floor {f["floor_m"]:.6f} m ({f["n"]} stations, r² {f["r2"]:.6f}) · supported vertical {t["vertical_m"]:.6f} m.</p>
<p>{t["steep_pct"]:.4f}% over 35° · longest steep stretch {t["sustained_m"]:.3f} m. The cat route and descent avoid sustained steep terrain. D8 exposure above the return covers {x["area_m2"]} m², up to {x["steepest_deg"]:.2f}°. Avalanche safety unknown.</p>"""
        if bear:
            html += """<p>467 eligible stops share one component. The adjoining same-record lot adds no return segment or needed access or capacity. It does not lower the floor.</p>
<details open><summary>Operating land and access unresolved</summary>
<p>The closest mapped operating area is 51.34 km away and Beaver Mountain is 52.30 km away. No exact operating-name or county reference match. The five permit outlines are distant and provide no local clearance.</p>
<p>Trust or estate record. Parent, mailing, club and subdivision ties, buildings and assessed value remain unknown. PAD-US shows no mapped easement overlap. Deed limits, swaps, legal passage, winter service and sale status remain unknown.</p></details>"""
        else:
            html += "<p>Best stop within 1 km of a road returns 48.631592 m and starts below the floor. No discretion applied.</p>"
        html += (
            "<details><summary>Getting there · straight-line km</summary><p>"
            + " · ".join(
                label + " " + str(r["travel"][key])
                for key, label in [
                    ("strip", "Airstrip"),
                    ("public", "public airport"),
                    ("airline", "airline airport"),
                    ("major", "major airport"),
                    ("town", "town"),
                    ("city50k", "city 50k+"),
                    ("city100k", "city 100k+"),
                ]
            )
            + "</p></details></article>"
        )
    page = P / "index.html"
    page.write_text(html + "</main></body></html>\n")
    nav.install(page)


if __name__ == "__main__":
    publish()
