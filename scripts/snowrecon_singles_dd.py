"""Read-only comparison evidence for the Utah singles and Elko road options."""

import sys
from urllib.parse import urlsplit
from collections import defaultdict
import requests

from pathlib import Path
from unittest.mock import patch
import snowrecon_handoff_dd as h
from snowrecon_handoff_dd import top, t, pinned, read

UT = "c77b827c4171866870232ee3d5cb6d3e12da88e3"
NV = "ba90998453acf7dbf787cf3d04aa3e8459677bc8"
BASE = "5ffbf2f8fa13bb0a8df6190c56a3d53c41dccfcd"
LABEL = "c74845401bb102c5230d96699a67d87d4005f02b"
PAIR = "OBW-UT-320BEED9961412A3"
ELKO = "NV-ELKO-7070007-7080091"
OUT = Path("docs/snowrecon_us/singles-dd")


def scope():
    out = {}
    prior = pinned(BASE, str(h.OUT / "inputs.json"))
    for x in pinned(UT, "data/snowrecon_us_ut_blocks_finish/handoff.json"):
        k = x["parent"]
        if k in prior and prior[k]["lots"] == x["lots"]:
            continue
        county = "Rich" if k.startswith("FSE-") else "Cache"
        out[k] = dict(
            id=k,
            parent=k,
            county=county,
            state="UT",
            lots=x["lots"],
            expected=x["travel_km"],
            metrics=x["metrics"],
        )
    nv = pinned(NV, "data/snowrecon_us_nv_mt_lidar/results.json")["layouts"]
    for added in ("7080092", "7080117"):
        k = ELKO + "-" + added
        lots = ["7070007", "7080091", added]
        out[k] = dict(
            id=k,
            parent=ELKO,
            county="Elko",
            state="NV",
            lots=lots,
            expected=nv["+".join(lots)]["travel_km"],
            metrics=nv["+".join(lots)],
        )
    return out


def collect(root, step):
    history = t.history

    def records(work, state, *args):
        doc, cases = history(work, state, *args)
        if state == "NV":
            doc.setdefault("trust", [])  # Utah SITLA does not cover Nevada.
        return doc, cases

    with patch.object(h, "scope", scope), patch.object(t, "history", records):
        getattr(h, step)(root)


ELKO_VIEWER = "https://www.elkocountynv.net/departments/assessor/"
PAIR_LOTS = ["12-21-000-0003", "12-22-000-0001"]


def ownership(county, lots):
    url = ELKO_VIEWER if county == "Elko" else h.SOURCES[county]
    sources = [url]
    if county == "Rich":
        sources.extend(["https://www.richcounty.gov/assessor/", h.RICH_LAYER])
    elif county == "Elko":
        sources.append(top.parcel(dict(state="NV"))[0])
    values = {}
    reason = "no usable class"
    try:
        if county == "Elko":
            h.public(url)
        else:
            values = h.identities(county, lots)
    except (requests.RequestException, KeyError, ValueError) as e:
        reason = "pending_retry (" + urlsplit(url).hostname + ") · " + type(e).__name__
    # Raw identities and equality keys never leave this call.
    count = len(set(values.values())) if set(values) == set(lots) else None
    kinds = {h.classify(v) for v in values.values()}
    kind = next(iter(kinds)) if count and len(kinds) == 1 else "unknown"
    assert kind in top.dw.TYPES
    return dict(
        owner_type=kind,
        owners_count=count,
        block=(
            "ownership_unverified"
            if count is None
            else "single_block" if count == 1 else "multiple_blocks"
        ),
        status=(
            "checked"
            if kind != "unknown"
            else "not_checked (" + urlsplit(url).hostname + ")"
        ),
        reason=None if kind != "unknown" else reason,
        sources=sources,
    )


def coverage(layers):
    layer, source = top.easement_source(layers)
    p = layer["pct"]
    # #432 requires a checked state layer even if national layers are clear.
    label = (
        "not_verifiable"
        if layers["state"]["status"] != "checked"
        else (
            "near_total"
            if p >= 95
            else (
                "majority"
                if p >= 50
                else "partial" if p >= 5 else "edge" if p > 0 else "none_mapped"
            )
        )
    )
    return dict(percentage=p, source=source, label=label, terms_verified=False)


def checks(o, rec, a, sale, ce):
    lots = rec["lots"].values()
    items = [
        ("owner type", o["owner_type"], o["sources"]),
        ("deed and exchange limits", "unknown", [v["recorder"] for v in lots]),
        (
            "conservation easements",
            ce["label"],
            [x["url"] for x in rec["layers"].values()],
        ),
        (
            "subsurface",
            "see lot measurements",
            [v["subsurface"]["estate"]["url"] for v in lots],
        ),
        ("legal access", "unknown", [a["mlrs"], a["parcel_layer"]]),
        ("winter road", "unknown", a["network"]),
        (
            "sale status",
            "unknown",
            [
                "https://github.com/Horizon88/land-app/blob/"
                + BASE
                + "/"
                + sale["sources"]
            ],
        ),
    ]
    return {
        k: dict(value=v, checked=True, sources=sorted(set(urls)))
        for k, v, urls in items
    }


def lines(e):
    c = e["comparison"]
    km = c["travel_km"]
    o = e["ownership"]
    a = e["access"]
    ce = e["coverage"]
    minerals = " · ".join(
        l
        + " "
        + ("unknown" if v["mineral_pct"] is None else str(v["mineral_pct"]) + "%")
        for l, v in e["lots"].items()
    )
    return [
        " + ".join(c["lots"]),
        f"Owner class · {o['owner_type'].replace('_',' ')} · {o['status']} · {o['block'].replace('_',' ')}.",
        f"Above floor {c['vertical_m']} m · return {c['return_m']} m · longest steep run {c['steep_run_m']} m.",
        e["steep_review"],
        f"Mapped easement · {ce['percentage']}% of this option ({ce['source']}) · {ce['label'].replace('_',' ')}. Recorded terms unknown.",
        f"Federal mineral overlap · {minerals}. Deed, patent and exchange limits unknown.",
        f"Approach {a['total_m']} m including {a['gap_m']} m unmapped. Winter service unknown on {a['unknown_m']} m. Mapped roads do not establish legal access.",
        f"Sale unknown · no listing within 250 m in checked sources on {e['sale']['checked_on']}.",
        f"Resort check · {c['resort']}. Comparison only.",
        f"Getting there · straight-line km. Airstrip {km['strip']} · public airport {km['public']} · airline {km['airline']} · major {km['major']} · town {km['town']} · 50k+ {km['city50k']} · 100k+ {km['city100k']}.",
    ]


def verify_elko(root):
    url = top.parcel({"state": "NV"})[0]
    lots = {lot for r in scope().values() if r["state"] == "NV" for lot in r["lots"]}
    clause = "County='Elko' AND APN IN (" + ",".join(map(repr, sorted(lots))) + ")"
    hits = list(t.features(t.query(root / "queries", url, "APN,County", where=clause)))
    shapes = read(root / "geometry.json")
    assert len(hits) == len(lots) and {a["APN"] for g, a in hits} == lots
    for g, a in hits:
        assert a["County"] == "Elko" and g.equals(h.sh.geometry.shape(shapes[a["APN"]]))


def publish(root):
    import rule6

    with patch.object(h, "scope", scope):
        rows, _ = h.prepare(root)
    verify_elko(root)
    centers, dist = h.distances(rows)
    _, listing = t.sales(list(rows.values()))
    original = {}
    for path in ("lead_verdicts", "rule6"):
        for x in pinned(top.RULE, "data/snowrecon_us_" + path + ".json")["sites"]:
            original.setdefault(x["id"], {}).update(x)
    OUT.mkdir(parents=True, exist_ok=True)
    cards = defaultdict(list)
    inputs = {}
    packets = defaultdict(list)
    for k, r in rows.items():
        parent = r["parent"]
        rec = read(root / (k + ".title"))
        assert set(rec["lots"]) == set(r["lots"])
        for lot, facts in rec["lots"].items():
            if lot not in rec["reused"] and facts.get("glo_http") == 401:
                facts["patent_scope"] = (
                    "section match only"
                    if facts["section_only"]
                    else "section search only · no patent verified"
                )
        for lot in rec["reused"]:
            assert rec["lots"][lot] == h.prior()[lot]
        a = read(root / (k + ".winter"))
        a["unknown_m"] = a["total_m"] - sum(
            x["length_m"] for x in a["crossings"] if x["winter"] == "plowed"
        )
        own = ownership(r["county"], r["lots"])
        sale = {
            field: listing[k][field]
            for field in ("checked_on", "result", "radius_m", "sources")
        }
        assert (
            sale["result"] == "no_listing_found_in_repo_sources"
            and sale["radius_m"] == 250
        )
        ce = coverage(rec["layers"])
        r["travel_km"] = top.travel(dist, k)
        assert r["travel_km"] == r["expected"]
        status = top.resort(parent)
        if status != top.CLUB:
            status = "owner not checked"
        inputs[k] = h.compare(
            rule6,
            original[parent],
            r,
            checks(own, rec, a, sale, ce),
            status,
            ce["percentage"],
        )
        packet = r["county"].lower() + "_roads.md"
        packets[packet].append(k)
        m = r["metrics"]
        steep = "Both routes avoid sustained slopes above 35°. Steep share and avalanche exposure unknown for this lot."
        if "steep_pct" in m:
            exposure = (
                "Steep slopes above the return within 100 m need avalanche review."
                if m["upslope_steep_within_100m"]
                else "Avalanche exposure unverified."
            )
            steep = f"Steep terrain {m['steep_pct']}%. Both routes avoid sustained slopes above 35°. {exposure}"
        evidence = dict(
            steep_review=steep,
            **rec,
            parent=parent,
            origin_lon_lat=centers[k]["comparison"],
            access=a,
            ownership=own,
            sale=sale,
            coverage=ce,
            comparison=inputs[k],
            county_packet=packet,
        )
        t.save(OUT / (k + ".json"), evidence)
        cards[parent].append(
            dict(
                key=k,
                heading=(
                    "Road option · records review"
                    if parent == ELKO
                    else "Single lot · records review"
                ),
                lines=lines(evidence),
            )
        )
    # Exact #433 layout. Keep the existing card, access chain and county entry.
    pair = pinned(BASE, str(h.OUT / (PAIR + ".json")))
    assert pair["comparison"]["lots"] == PAIR_LOTS and set(pair["lots"]) == set(
        PAIR_LOTS
    )
    own = ownership("Rich", PAIR_LOTS)
    ce = coverage(pair["layers"])
    c = pair["comparison"]
    c["checks"] = checks(own, pair, pair["access"], pair["sale"], ce)
    c["after"] = rule6.verdict({**original[PAIR], **c}, True)
    inputs[PAIR] = c
    cards[PAIR].append(
        dict(
            key=PAIR,
            heading="Rich pair · ownership recheck",
            lines=[
                " + ".join(PAIR_LOTS),
                f"Common ownership · {own['block'].replace('_',' ')} · {own['status']}.",
                f"Mapped easement · {ce['percentage']}% of this pair ({ce['source']}) · {ce['label'].replace('_',' ')}. Recorded terms unknown.",
            ],
        )
    )
    t.save(
        OUT / (PAIR + ".json"),
        dict(
            parent=PAIR,
            ownership=own,
            coverage=ce,
            comparison=c,
            evidence="../handoff-dd/" + PAIR + ".json",
            origin_lon_lat=pair["origin_lon_lat"],
        ),
    )
    t.save(OUT / "inputs.json", inputs)
    t.save(OUT / "cards.json", cards)
    t.save(OUT / "county-index.json", packets)
    for k, c in inputs.items():
        print(k, c["before"], c["after"], c["easement_pct"])


def county_draft(packet):
    prior = read(h.OUT / "county-index.json")
    draft = (
        h.county_draft(packet)
        if packet in prior
        else (Path("docs/snowrecon_records_requests") / packet).read_text()
    )
    assert "unsent" in draft.lower()
    for k in read(OUT / "county-index.json")[packet]:
        e = read(OUT / (k + ".json"))
        a = e["access"]
        draft += f"\n- {' + '.join(e['comparison']['lots'])} · verify public rights and winter service on this {a['total_m']} m approach, including {a['gap_m']} m unmapped. [Intervals](../snowrecon_us/singles-dd/{k}.json)\n"
    return draft


if __name__ == "__main__":
    if sys.argv[1] == "--draft":
        print(county_draft(sys.argv[2]))
    else:
        root = Path(sys.argv[1]).resolve()
        (root / "queries").mkdir(exist_ok=True, parents=True)
        print("free before", h.guard())
        top.archive(root)
        for step in ("inputs", "routes", "chains", "terminal", "lots_and_layers"):
            collect(root, step)
        publish(root)
        print("free after", h.guard())
