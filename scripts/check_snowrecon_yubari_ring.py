"""Reconcile Run 125 offline, including the 3 ha census and boundary clips."""

from collections import Counter
from pathlib import Path
import math
import re
import shapely as sh
import snowrecon_yubari_ring as run
from snowrecon_yubari_ring import ROOT, TOWNS, b, c, core, require, inputs


ACCESS = {"strip", "public", "airline", "major", "centre", "50k", "100k"}


def parcel(k, v, d):
    require(v["area"] > 0 and not set(v["blocks"]) & set(v["review"]), "lot")
    for kind, (a, p, w) in v["overlaps"].items():
        require(a >= 0 and p == 100 * a / v["area"] and w >= 0, "overlap units")
        if (
            kind in ("kokuyu", "hoan", "farm", "ski")
            or kind in v["blocks"] + v["review"]
        ):
            require(kind in v["review" if w <= run.LIMIT else "blocks"], "sliver class")
    if not v["review"]:
        return
    e = d["boundaries"][k]
    lot = sh.geometry.shape(e["geometry"])
    require(
        c.digest(lot) == k
        and set(e["ref"]) == {"所在", "地番"}
        and set(e["clips"]) == set(v["review"])
        and set(e["travel"]) == ACCESS
        and e["travel"] == run.getting_there(lot, d["access_evidence"], k),
        "boundary identity",
    )
    for kind, geom in e["clips"].items():
        clip = core.to_metres(sh.geometry.shape(geom), core.local_crs(lot))
        if not clip.is_valid:
            clip = sh.make_valid(clip)
        a, p, w = v["overlaps"][kind]
        require(
            math.isclose(clip.area, a, abs_tol=1e-6) and w <= run.LIMIT, "mapped sliver"
        )
        if clip.area:
            require(
                clip.buffer(-(run.LIMIT + 0.002) / 2, quad_segs=64).is_empty,
                "wide sliver",
            )


def site(x, t, d):
    require(
        x["audit"]
        and x["cat"]
        and x["cat_grade"] <= 25
        and x["road_m"] <= 1000
        and x["floor"] == "pass"
        and x["coverage_ratio"] == 1,
        "access",
    )
    require(
        len(x["lots"]) == len(x["refs"]) <= 5 and set(x["lots"]) == set(x["roles"]),
        "members",
    )
    parts = [sh.geometry.shape(d["shapes"][k]) for k in x["lots"]]
    require(sh.union_all(parts).equals(sh.geometry.shape(x["geometry"])), "one site")
    require(
        "verify-doyu" in x["needs"]
        and ("return_graded" in x["needs"]) == (x["mode"] == "graded")
        and ("Kamikawa v2" in x["needs"]) == (x["version"] == "v2")
        and ("tbar_flag" in x["needs"]) != x["tbar"]
        and ("mesh_src=G02-22" in x["needs"]) != x["both"],
        "needs",
    )
    review = run.mid.hb.review(
        run.mid.hb.terrain(dict(x, return_mode=x["mode"])),
        floor=x["floor"],
        other_gates=True,
    )
    require(
        (not review and not x["miss"])
        or review
        and review["tier"] == "discretion"
        and review["misses"] == [x["miss"]],
        "vertical",
    )
    if x["gate"] == "eligible":
        require(
            x["audit"]
            and not x["review"]
            and all(
                not {"kokuyu", "hoan"}.intersection(t["records"][k]["overlaps"])
                for k in x["lots"]
            ),
            "lookup",
        )
    if x.get("steep", 0) >= 100:
        require(x["avoidance"]["verdict"] == "steep_warning", "steep")
    require(
        x["travel"] == run.getting_there(sh.union_all(parts), b.read("docs/snowrecon_access.json"), x["id"])
        and set(x["travel"]) == ACCESS,
        "distances",
    )
    require(set(x["view"]["margins"]) == set(d["targets"]), "rays")


def validate(data):
    d = run.unpack(data)
    require(
        d["overlap_groups"] == run.overlap_groups(run.configurations(d)),
        "overlap groups",
    )
    require(
        inputs.stamped(inputs.YUBARI_RING_CARDS, run.cards(d))
        == b.read(inputs.YUBARI_RING_CARDS),
        "Plot Swipe evidence",
    )
    require(d["order"] == list(TOWNS), "town order")
    require(
        d["rules"] == run.RULES
        and d["prior"] == {k: list(v) for k, v in run.PINNED.items()},
        "sources",
    )
    pins = {
        Path(p["url"]).name: p["sha256"]
        for p in b.read("scripts/snowrecon_moj2026.json")
    }
    require(
        set(d["archives"]) == set(TOWNS.values()) and set(d["towns"]) == set(TOWNS),
        "scope",
    )
    require(
        len(d["downloaded"]) <= 6000
        and all(
            v == "404" or re.fullmatch("[a-f0-9]{64}", v)
            for v in d["manifest"].values()
        ),
        "tile pins",
    )
    if d["preflight"]:
        require(
            {k: d["manifest"][k] for k in d["controls"]}
            == b.read(inputs.FEWLOT_FURANO)["controls"],
            "preflight",
        )
    total = 0
    sites = []
    for name, code in TOWNS.items():
        pin = d["archives"][code]
        require(
            pin["filename"].startswith(code)
            and pins[pin["filename"]] == pin["sha256"]
            and pin["match"] == (pin["sha256"] == pin["actual"]),
            "archive",
        )
        t = d["towns"][name]
        require(t["cells"] == run.cells(name), "floor cells")
        if not d["preflight"] or not pin["match"]:
            require(not t.get("rows"), "unavailable")
            continue
        records = t["records"]
        graph = t["edges"]
        for k, v in records.items():
            parcel(k, v, d)
        require(
            set(graph) == {k for k, v in records.items() if not v["blocks"]},
            "lot screen",
        )
        require(all(k in graph[j] for k, ns in graph.items() for j in ns), "adjacency")
        for k, adj in t["adjoining"].items():
            require(
                k in records
                and k not in adj
                and set(adj) <= d["adjacent"].keys()
                and set(adj) <= d["shapes"].keys(),
                "adjacent lot references",
            )
            for edge in adj.values():
                require(
                    0 <= edge["gap_m"] <= 30
                    and (edge["gap_m"] > 0 or edge["edge_m"] > 0),
                    "adjoining distance",
                )
        rows = t["rows"]
        require(len(rows) == len({tuple(x["lots"]) for x in rows}), "unique sets")
        require(
            {tuple(x["lots"]) for x in rows if len(x["lots"]) <= 3}
            == set(run.candidates(records, graph)),
            "3 ha census",
        )
        require(
            t["closest"]
            == [
                x["lots"]
                for x in sorted(
                    [x for x in rows if x["gate"] != "eligible"], key=run.closest
                )[:5]
            ],
            "closest five",
        )
        counts = {str(n): Counter() for n in range(1, 6)}
        for x in rows:
            keys = x["lots"]
            require(
                1 <= len(keys) <= 5
                and keys == sorted(set(keys))
                and x["gate"] != "native",
                "finished",
            )
            reached = {keys[0]}
            for _ in keys:
                reached.update(
                    set(keys).intersection(set().union(*(graph[k] for k in reached)))
                )
            require(reached == set(keys), "connected")
            require(
                x["review"] == [k for k in keys if records[k]["review"]]
                and x["status"] == run.status(x)
                and x["shortfalls"] == run.shortfalls(x),
                "status",
            )
            if x.get("id"):
                require(
                    all(k in t["adjoining"] and k in d["shapes"] for k in keys),
                    "neighbours",
                )
            if keys in t["closest"]:
                require(
                    all(set(d["labels"][k]) == {"所在", "地番"} for k in keys),
                    "closest references",
                )
                lot = sh.union_all([sh.geometry.shape(d["shapes"][k]) for k in keys])
                require(
                    d["travel"][x["id"]] == run.getting_there(lot, d["access_evidence"], x["id"]), "closest distances"
                )
            if x.get("missing"):
                require(
                    all(d["manifest"].get(k, "404") == "404" for k in x["missing"]),
                    "missing tiles",
                )
            if x.get("avoidance"):
                paths = x["avoidance"]["paths"]
                clear = not paths["cat"]["touches"] and any(
                    not v["touches"] for k, v in paths.items() if k != "cat"
                )
                require(
                    clear == (x["avoidance"]["verdict"] == "steep_warning"),
                    "route entry",
                )
            if x["gate"] in ("eligible", "sliver_review"):
                site(x, t, d)
                sites.append(x)
            counts[str(len(keys))][x["status"]] += 1
        require(counts == t["census"], "ledger census")
        total += len(rows)
    for k, v in d["rejudged"]["parcels"].items():
        parcel(k, v, d)
    require(
        [x["id"] for x in sorted(sites, key=run.rank)] == d["sites"]
        and len(set(d["sites"])) == len(sites),
        "rank",
    )
    for suffix, fn in [
        ("", run.packet),
        ("_review", run.reviews),
        ("_ledger", run.ledger),
    ]:
        require(
            (ROOT / f"data/snowrecon_yubari_ring{suffix}.csv").read_text() == fn(d),
            "packet " + suffix,
        )
    print(
        total,
        "sets,",
        len(sites),
        "configurations,",
        len(run.packet(d).splitlines()) - 1,
        "lookup rows,",
        len(run.reviews(d).splitlines()) - 1,
        "review rows",
    )


if __name__ == "__main__":
    validate(b.read(inputs.YUBARI_RING))
