"""Comparison-only evidence for the exact US inventory leaders."""

from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import json, subprocess
from functools import lru_cache
import snowrecon_lot_flags as flags
from snowrecon_lot_flags import top, t, h, d, read, sh

OUT = Path("docs/snowrecon_us/top5-dd")
PINS = read(OUT / "top5.json")
MAIN = PINS["sha"]
C = "66e642d8d841c5f233917188dc9584270aab8a86"
ROWS = [
    dict(**r, state=st, county=co)
    for r, (st, co) in zip(
        PINS["sites"],
        [
            ("MT", "Sweet Grass"),
            ("ID", "Bonner"),
            ("OR", "Deschutes"),
            ("NV", "Elko"),
            ("MT", "Gallatin"),
        ],
    )
]
assert [r["id"] for r in ROWS] == [
    "MB-40111708101010000-40111709101010000",
    "NW-ID-RP57N03W030001A",
    "WEC-41017-1710000000103",
    "NV-ELKO-7070007-7080091",
    "W2-MT-06025623101010000",
]
NATIVE = top.parcel


def parcel(r):
    if r["state"] == "OR":
        return t.OR, "TAXLOT"
    if r["state"] == "ID":
        return top.dw.IDAHO["Bonner"][0], "pin"
    return NATIVE(r)


def prepare(root):
    with patch.object(h, "scope", lambda: {r["id"]: r for r in ROWS}), patch.object(
        top, "parcel", parcel
    ):
        return h.prepare(root)


def collect(root):
    rows, geo = prepare(root)
    work = root / "queries"
    geom = {(r["state"], l): geo[l] for r in ROWS for l in r["lots"]}
    jobs = [j for r in ROWS for j in top.jobs(r, geom)]
    with ThreadPoolExecutor(4) as pool:
        for (k, n, args), v in zip(
            jobs, pool.map(lambda j: t.query(work, *j[2]), jobs)
        ):
            if v.get("error"):
                print(k, n, v["error"], flush=True)
    for r in ROWS:
        if r["rank"] not in (1, 3):
            continue
        key = r["id"]
        if not (root / "roads" / (key + ".path")).exists():
            print(
                h.roads.route((root / "roads", key, r["state"], r["geometry"])),
                flush=True,
            )


def chains(root):
    prepare(root)
    work = root / "queries"
    for r in ROWS:
        k = r["id"]
        if r["rank"] == 4 or (root / (k + ".access")).exists():
            continue
        from_path = r["rank"] in (1, 3)
        route = (lambda key: h.approach(root, key)) if from_path else top.route
        with patch.object(top, "route", route), patch.object(
            top, "parcel", parcel
        ), patch.dict(top.PADS, OR="wa-west/OR.zip"):
            todo = [args for _, args in top.corridor(r)]
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(lambda args: t.query(work, *args), todo))
            with (
                patch.object(
                    top, "dd", lambda key: {"legal_access": {"status": "unknown"}}
                )
                if from_path
                else patch.object(top, "dd", top.dd)
            ):
                a = top.chain(work, r)
            del a["source"]
            t.save(root / (k + ".chain"), a)
            if from_path:
                a = h.winter(root, k)
            else:
                w, path = route(k)
                a["network"] = [str(top.DD / (k + ".json"))]
                a["gap_m"] = path["boundary_gap_m"]
            a["unknown_m"] = sum(
                x["length_m"] for x in a["crossings"] if x["winter"] == "unknown"
            )
            t.save(root / (k + ".access"), a)
            print(k, len(a["crossings"]), a["total_m"], a["pending_retry"], flush=True)


@lru_cache(maxsize=1)
def external():
    raw = subprocess.check_output(
        ["git", "show", C + ":docs/snowrecon_us/rule10-us34/cards.js"]
    ).decode()
    return json.loads(raw.split("export default ", 1)[1].strip().rstrip(";"))


def public_checks(root):
    import requests
    from bs4 import BeautifulSoup

    urls = [
        "https://www.deschutescounty.gov/530/Records-Research",
        "https://recordings.deschutes.org/",
        "https://www.deschutes.org/road/page/snow-and-ice",
        "https://tripcheck.com/",
        "https://www.oregon.gov/dsl/lands/",
        "https://www.idl.idaho.gov/",
        "https://lands.nv.gov/",
    ]
    c = external()
    urls.extend(
        c[r["id"]]["lots"][l]["assessor"]["url"] for r in ROWS[2:4] for l in r["lots"]
    )
    # Do not revisit forbidden responses. No third-party record text is retained.
    log = {
        u: "HTTP 403"
        for u in [
            "https://tax.nv.gov/",
            "https://www.elkocountynv.net/departments/recorder/",
            d.ELKO_VIEWER,
            "https://www.dot.nv.gov/",
        ]
    }

    def probe(u):
        h.guard()
        try:
            resp = requests.get(u, timeout=15)
            log[u] = "HTTP " + str(resp.status_code)
            if resp.ok and "Records-Research" in u:
                print(
                    [
                        x.get("href", "").split("?")[0]
                        for x in BeautifulSoup(resp.content, "html.parser").select(
                            "a[href]"
                        )
                        if "index" in x.text.lower() or "recording" in x.text.lower()
                    ][:8]
                )
            if resp.ok and "elko-search" in u:
                node = BeautifulSoup(resp.content, "html.parser").select_one(
                    ".ownership div"
                )
                return (u, next(node.stripped_strings).upper()) if node else None
        except requests.RequestException as e:
            log[u] = (
                "pending_retry (" + h.urlsplit(u).hostname + ") " + type(e).__name__
            )

    with ThreadPoolExecutor(5) as pool:
        answers = list(pool.map(probe, urls))
    vals = {u: v for answer in answers if answer for u, v in [answer]}
    t.save(
        root / "online",
        dict(
            attempts=log,
            elko_count=len(set(vals.values())) if len(vals) == 2 else None,
            classes={u: h.classify(v) for u, v in vals.items()},
        ),
    )
    print(read(root / "online"))


def title_maps(root):
    import hashlib

    rows, geo = prepare(root)
    work = root / "queries"
    geom = {(r["state"], l): geo[l] for r in ROWS for l in r["lots"]}
    for k, r in rows.items():
        old = read(top.DD / (k + ".title.json"))
        history = {x["lot"]: x for x in old["title_history"]["lots"]}
        minerals = {x["lot"]: x for x in old["subsurface"]}
        assert set(r["lots"]) == history.keys() == minerals.keys()
        jobs = {(x, n): t.query(work, *args) for x, n, args in top.jobs(r, geom)}
        facts = {}
        for lot in r["lots"]:
            v = history[lot]
            v.setdefault("trust", [])
            facts[lot] = top.title(
                lot, geo[lot], dict(title_history=v, subsurface=minerals[lot]), jobs
            )
            facts[lot]["patent_scope"] = (
                "section evidence only" if v["patents"].get("records") else "unverified"
            )
            facts[lot]["glo_http"] = v["patents"].get("http")
        st = r["state"]
        with patch.dict(top.PADS, OR="wa-west/OR.zip"):
            poly = sh.geometry.shape(r["geometry"])
            layers = top.easements(work, r, poly, jobs)
            for rec in layers.values():
                rec.pop("holder_class", None)
            pad = top.dw.CACHE / top.PADS[st]
            layers["pad"]["sha256"] = hashlib.sha256(pad.read_bytes()).hexdigest()
            layers["pad"][
                "url"
            ] = "https://www.sciencebase.gov/catalog/item/652d4f80d34e44db0e2ee45c"
            layers["pad"]["archive"] = "PAD-US 4.0 " + st
        if st == "OR":
            layers["state"]["url"] = "https://www.oregon.gov/dsl/lands/"
        print(k, [(n, v.get("pct")) for n, v in layers.items()], flush=True)
        t.save(
            root / (k + ".title"),
            dict(lots=facts, layers=layers, coverage=d.coverage(layers)),
        )


def sweet_flags(root):
    r = ROWS[0]
    res = flags.parcels("MT", "Sweet Grass", r["lots"])
    groups = h.identities("MT", r["lots"])
    assert set(groups) == set(r["lots"])
    t.save(
        root / "mt-owner",
        dict(
            owners_count=len(set(groups.values())),
            classes={l: h.classify(v) for l, v in groups.items()},
        ),
    )
    records = {}
    for f in res:
        a = f["properties"]
        p = flags.cohort("MT", "Sweet Grass", a["PropType"], a["COUNTYCD"])
        records[a["PARCELID"]] = dict(
            **p,
            **flags.flags(a, flags.footprints(f["geometry"])),
            **flags.valuation(
                a["TotalValue"],
                a["TotalAcres"],
                p["median_per_ha"],
                a["TotalBuildingValue"],
            ),
            land_use=a["PropType"],
            source=t.DNRC,
        )
    t.save(root / "mt-flags", records)


def travel(root):
    rows, _ = prepare(root)
    centers, dist = h.distances(rows)
    t.save(
        root / "trip",
        {
            k: dict(origin=centers[k]["comparison"], travel_km=top.travel(dist, k))
            for k in rows
        },
    )


def exact(lots, records):
    if len(lots) != len(records) or set(lots) != set(records):
        raise ValueError("different parcel set")
    return records


def screening(root, r, online):
    k = r["id"]
    n = r["rank"]
    lots = r["lots"]
    if n in (3, 4):
        site = external()[k]
        selected = {l: site["lots"][l]["assessor"] for l in lots}
        classes = {
            l: online["classes"].get(a["url"], a["owner_class"])
            for l, a in selected.items()
        }
        count = online["elko_count"] if n == 4 else None
        return dict(
            status=site["land_status"],
            external=C,
            source="docs/snowrecon_us/rule10-us34/cards.js",
            owner=dict(
                classes=classes,
                owners_count=count,
                sources=[a["url"] for a in selected.values()],
            ),
        )
    if n == 1:
        owner = read(root / "mt-owner")
        owner["sources"] = [t.DNRC]
        rows = exact(lots, read(root / "mt-flags"))
    else:
        old = top.dd(k)
        assert set(old["parcels"]) == set(lots)
        o = old["owner_type"]
        owner = dict(
            classes={lots[0]: o.get("value", o.get("result"))},
            owners_count=o["owners_count"],
            sources=[parcel(r)[0]],
        )
        data = read(flags.OUT / "lots.json")["lots"]
        rows = {l: data[l] for l in lots}
    return dict(
        status=top.resort(k),
        source="docs/snowrecon_us/land-screen.js",
        owner=owner,
        flags=rows,
        footprints=flags.MS,
        absolute_usd=flags.ABSOLUTE,
        threshold=flags.THRESHOLD,
    )


def approach(root, r):
    k = r["id"]
    if r["rank"] == 4:
        prior = read(top.OUT / (k + ".json"))
        exact(r["lots"], prior["lots"])
        a = prior["access"]
        a["network"] = [flags.h.roads.EXTRA["NDOT"][0]]
        a["gap_m"] = top.route(k)[1]["boundary_gap_m"]
    else:
        a = read(root / (k + ".access"))
    if r["rank"] in (2, 4, 5):
        w = top.dd(k)["winter_road_evidence"]
        a["network"].extend(
            v["url"]
            for v in w["sources"].values()
            if isinstance(v, dict) and v.get("url")
        )
    if r["rank"] == 3:
        a["network"].append("https://tripcheck.com/")
    a["plowed_m"] = sum(
        x["length_m"] for x in a["crossings"] if x["winter"] == "plowed"
    )
    a["unknown_m"] = a["total_m"] - a["plowed_m"]
    return a


def packet(r):
    return r["county"].lower().replace(" ", "_") + "_roads.md"


def draft(name):
    index = read(OUT / "county-index.json")
    k = index[name]
    path = Path("docs/snowrecon_records_requests") / name
    if name in read(d.OUT / "county-index.json"):
        body = d.county_draft(name)
    elif name in read(h.OUT / "county-index.json"):
        body = h.county_draft(name)
    elif path.exists():
        body = path.read_text()
    else:
        assert name == "deschutes_roads.md"
        body = "# Deschutes County road records request\n\nDRAFT ONLY — unsent\n\nPlease provide the adopted public right-of-way, gate, winter closure and snow removal records for the approach below."
    assert "unsent" in body.lower()
    e = read(OUT / (k + ".json"))
    a = e["access"]
    return (
        body.rstrip()
        + f"\n\n## Ranked layout clarification\n\nFor {' + '.join(e['lots'])}, please identify the last maintained point and any access limits on the {a['total_m']} m mapped approach. Winter service is unverified on {a['unknown_m']} m. [Crossings](../snowrecon_us/top5-dd/{k}.json)\n"
    )


def notes(n):
    return {
        1: "South Crazy exchange · reported commercial development restriction except one recreation cabin. Verify the easement and 1.03-acre reservation.",
        2: "County recorder review needed. No public access confirmed.",
        3: "Capacity fails · 2.9313960213757695 days, 0.0686039786242305 days short. The adjoining pair is a different layout. Common ownership pending separate review. Historic patent section match only. Clerk index requires acceptance of a disclaimer.",
        4: "Federal acquisition overlap on 7070007 needs title review. Recorder and Nevada Taxation returned HTTP 403. The two public assessor records differ.",
        5: "County recorder review needed. Access depends on an unverified right of way.",
    }[n]


def publish(root):
    import rule6

    original = {}
    for file in ("lead_verdicts", "rule6"):
        for row in top.pinned(top.RULE, "data/snowrecon_us_" + file + ".json")["sites"]:
            original.setdefault(row["id"], {}).update(row)
    online = read(root / "online")
    t.save(
        OUT / "sources.json",
        dict(
            checked=flags.TODAY,
            attempts={
                u: ("not_checked (403 ×1)" if result == "HTTP 403" else result)
                for u, result in online["attempts"].items()
            },
            deschutes_recordings="not_checked (disclaimer)",
            nevada_parcels=parcel(ROWS[3])[0],
            ranking=MAIN,
            comparison=top.RULE,
            external=C,
        ),
    )
    trip = read(root / "trip")
    travel_data = top.pinned(MAIN, "docs/snowrecon_access.json")
    cards = {}
    inputs = {}
    for r in ROWS:
        n, k = r["rank"], r["id"]
        rec = read(root / (k + ".title"))
        facts = exact(r["lots"], rec["lots"])
        c = rec["coverage"]
        a = approach(root, r)
        s = screening(root, r, online)
        o = s["owner"]
        exact(r["lots"], o["classes"])
        owner = (
            " · ".join(l + " " + v.replace("_", " ") for l, v in o["classes"].items())
            + " · count "
            + str(o["owners_count"] or "unknown")
        )
        sale = read(top.DD / (k + ".title.json"))["listing_match"]
        assert (
            sale["result"] == "no_listing_found_in_repo_sources"
            and sale["radius_m"] == 250
        )
        km = trip[k]["travel_km"]
        assert km == top.travel(travel_data, k)
        checks = d.checks(dict(owner_type=owner, sources=o["sources"]), rec, a, sale, c)
        state_url = {
            "ID": "https://www.idl.idaho.gov/",
            "OR": "https://www.oregon.gov/dsl/lands/",
            "NV": "https://lands.nv.gov/",
        }.get(r["state"])
        if state_url:
            for lot in facts.values():
                lot["state_search"] = [
                    dict(
                        url=state_url,
                        status=online["attempts"][state_url],
                        matches=None,
                    )
                ]
            checks["deed and exchange limits"]["sources"].append(state_url)
        if n == 4:
            checks["deed and exchange limits"]["sources"].append(
                "https://www.elkocountynv.net/departments/recorder/"
            )
        checks["sale status"]["sources"] = [
            "https://github.com/Horizon88/land-app/blob/" + MAIN + "/" + sale["sources"]
        ]
        if n == 3:
            checks["deed and exchange limits"]["sources"].append(
                "https://recordings.deschutes.org/"
            )
            lidar = top.pinned(MAIN, "data/snowrecon_us_or3_wa/results.json")[
                "layouts"
            ][r["lots"][0]]
            assert (
                lidar["assessment"] == "fail"
                and lidar["gates"]["capacity"]["margin"] == -0.0686039786242305
            )
            rec["ranked_lidar"] = lidar
            base = dict(
                state="OR",
                lidar="fails_on_lidar",
                both_clear=lidar["both_clear"],
                return_m=lidar["return_m"],
                passing_improvement=False,
            )
        else:
            base = original[k]
            assert set(base["lots"]) == set(r["lots"])
        inp = {
            f: base[f]
            for f in (
                "state",
                "lidar",
                "both_clear",
                "return_m",
                "floor_verified",
                "floor_withdrawn",
                "passing_improvement",
                "neighbour_record",
                "shadow_only",
            )
            if f in base
        }
        inp.update(
            id=k,
            lots=r["lots"],
            checks=checks,
            travel_km=km,
            resort=s["status"],
            legal=a["legal"],
            winter="unknown",
            easement_pct=c["percentage"],
            terms="unknown",
            listing_checked=True,
            title_checked=False,
            sale_status="unknown",
        )
        inputs[k] = dict(
            **inp, before=base.get("aligned"), after=rule6.verdict(inp, True)
        )
        if n == 1:
            layout = next(
                v
                for v in top.pinned(
                    MAIN, "docs/snowrecon_us/owner-blocks/layouts.json"
                )["rows"]
                if v["snowrecon_id"] == k
            )
            assert layout["parcel"].split(" + ") == r["lots"]
            rec["boundary_strips"] = layout["strips"]
        t.save(
            OUT / (k + ".json"),
            dict(
                **rec,
                rank=n,
                owner_screen=s,
                access=a,
                sale=sale,
                **trip[k],
                county_packet=packet(r),
            ),
        )
        lines = [
            " + ".join(r["lots"]),
            notes(n),
            "Recorded class · " + owner + ". Resort screen · " + s["status"] + ".",
            f"Easement · {c['percentage']}% ({c['source']}) · {c['label'].replace('_',' ')}. Deed, exchange and easement terms unverified.",
            f"Winter service mapped on {a['plowed_m']} m of {a['total_m']} m. Legal access unverified.",
            f"Sale unknown · no match within 250 m in the {sale['checked_on']} snapshot.",
            f"Straight-line km · airstrip {km['strip']} · public {km['public']} · airline {km['airline']} · major {km['major']} · town {km['town']} · 50k+ {km['city50k']} · 100k+ {km['city100k']}.",
        ]
        if n == 1:
            lines.extend(flags.caption(l, v) for l, v in s["flags"].items())
        if n in (3, 4):
            lines.append("Resort affiliation and permit boundaries unresolved.")
            reviewed = external()[k]["lots"]
            for lot in r["lots"]:
                flag = reviewed[lot]["flags"]
                value = {False: "no high-value flag", True: "high value"}.get(
                    flag["high_assessed_value"], "high value unknown"
                )
                lines.append(
                    f"Nine-lot review · {lot} · {flag['footprint_m2']} m² mapped building footprint · {value}."
                )
        if a["gap_m"]:
            lines.append(f"Gap to mapped road · {a['gap_m']} m.")
        if n == 3:
            lines.append(
                "Higher steep terrain within 100 m of the return needs avalanche review. Over 35° on 0.09569245277785482% of the lot, longest run 11.485281374238571 m."
            )
        cards[k] = dict(rank=n, lines=lines)
        if n in (3, 4):
            cards[k]["external"] = (
                "https://github.com/Horizon88/land-app/blob/" + C + "/" + s["source"]
            )
        print(k, inputs[k]["before"], inputs[k]["after"], flush=True)
    t.save(OUT / "cards.json", cards)
    t.save(OUT / "inputs.json", inputs)
    t.save(OUT / "county-index.json", {packet(r): r["id"] for r in ROWS})


if __name__ == "__main__":
    import sys

    if sys.argv[1] == "--draft":
        print(draft(sys.argv[2]))
    else:
        root = Path(sys.argv[1]).resolve()
        for sub in ("roads", "queries"):
            (root / sub).mkdir(exist_ok=True, parents=True)
        for step in (
            collect,
            chains,
            title_maps,
            travel,
            sweet_flags,
            public_checks,
            publish,
        ):
            h.guard()
            step(root)
