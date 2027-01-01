"""Publish partial regional evidence and route diagnostics. No scoring writes."""

from collections import Counter

from snowrecon_blocks91 import (
    GROUPS,
    D,
    W,
    edge,
    g,
    gate,
    r,
    read,
    save,
    sh,
    transform,
    u,
    where,
)
from snowrecon_private91 import PIN


def access():
    shapes = {}
    original = {p.stem: read(p) for p in W.glob("*.geo91")}
    for region in GROUPS:
        if region == "Salmon":
            continue
        for v in read(where(region) / "corridors.json"):
            shapes[region + str(v["rank"])] = transform(
                edge.ll, sh.LineString(v["line"])
            ).buffer(0.000001)
    for key, row in read(W / "plans").items():
        shapes[key] = sh.union_all(
            [sh.geometry.shape(original[row["county"]][i]) for i in row["ids"]]
        )
    save(W / "travel", g.prev.travel(shapes))


def comparison():
    prior = Counter()
    shapes = u.counties()
    for source in ["id74", "gate74-cascades"]:
        for v in read(D.parent / source / "corridors.geojson")["features"]:
            start = sh.Point(v["geometry"]["coordinates"][0])
            group = next(
                (
                    k
                    for k, names in GROUPS.items()
                    if any(shapes[n][1].covers(start) for n in names)
                ),
                "outside",
            )
            prior[group] += 1
    return prior


def citations(rows):
    # Reference prior hits as well as exact layouts in the claims registry.
    ids = {i for row in rows.values() for i in row["ids"]}
    sources = {i: [] for i in ids}
    for path in (
        "id73/index",
        "id74/sites",
        "id76/regional-blocks",
        "bitterroot80/report",
        "floor86/adjacency",
        "gaps88/wa",
        "idwy-assemblies-2/report",
        "orwa-assemblies-2/seeds",
        "us70/triage",
    ):
        file = D.parent / (path + ".json")
        contents = file.read_text()
        for i in ids:
            if i in contents:
                sources[i].append(str(file.relative_to(g.ROOT)))
    for x in rows.values():
        for i in x["ids"]:
            if sources[i]:
                x["previous"][i] = sorted(set(x["previous"].get(i, []) + sources[i]))


def report():
    rows = read(W / "plans")
    citations(rows)
    travel = read(W / "travel")
    prior = comparison()
    summary = {
        "groups": {},
        "prior_outside": prior["outside"],
        "private_module": PIN,
        "calibration": read(g.ROOT / "data/s2p90/control.json"),
        "controls": read(r.D / "summary.json")["controls"],
    }
    grids = {}
    sites = {}
    for region in GROUPS:
        meta = summary["groups"][region] = {
            "previous": prior[region],
            "sha256": read(r.D / "unions.json")["groups"][region]["sha256"],
        }
        if region == "Salmon":
            meta.update(
                status="coverage gap · Custer and Lemhi lack open parcel geometry",
                selected=None,
            )
            continue
        dest = where(region)
        coverage = read(dest / "coverage.json")
        corr = read(dest / "corridors.json")
        data = read(dest / "contacts.json")
        windows = coverage["windows"]
        meta.update(
            selected=len(corr),
            status="partial",
            windows=len(windows),
            missing=sum(v["valid"] == 0 for v in windows.values()),
            bottoms=coverage["distinct_bottoms"],
            top_m=corr[0]["drop_m"],
        )
        for county, d in data.items():
            path = W / (county + ".totals")
            if path.exists():
                for i, flag in read(path).items():
                    d["flags"][i]["high_value"] = d["screen"][i]["high_value"] = flag
            for i, v in d["screen"].items():
                if not v["affiliation_checked"]:
                    v["operating_name"] = None
                    v["irs_club"] = None
                if not d["groups"][i]:
                    v["public"] = None if not v["public"] else True
        save(dest / "contacts.json", data)
        layouts = {k: v for k, v in rows.items() if v["region"] == region}
        for k, x in layouts.items():
            x["travel"] = travel[k]
            d = data[x["county"]]
            if x["land"] != gate.EXCLUDED and any(
                d["screen"][i]["land"] == "operating land review" for i in x["ids"]
            ):
                x["land"] = "operating land review"
            x["ownership"] = "same record" if len(x["ids"]) > 1 else "single"
            if "grid" not in x:
                continue
            j = x["grid"]
            grids[j] = {
                "info": read(W / (j + ".info")),
                "identity": read(W / (j + ".identity"))
                if (W / (j + ".identity")).exists()
                else [],
            }
            t = read(W / (k + ".result"))
            x["terrain"] = t
            x["lot_checks"] = {i: d["screen"][i] for i in x["ids"]}
            if not t["missing"]:
                t["shortfall_m"] = 150 - t["return_m"]
            if t["missing"]:
                continue
            checks = grids[j]["identity"]
            assert checks and all(
                v["different"] == 0 and v["resolution_m"] == 1 for v in checks
            )
            t.update(
                cat_clear=t["routes"]["cat"]["clear"],
                return_clear=t["routes"]["return"]["clear"],
            )
            x["status"] = gate.decision(
                r.f.inputs(t),
                x["fit"],
                native_verified=True,
                lots=[d["flags"][i]["layers"] for i in x["ids"]],
                cat_clear=t["cat_clear"],
                descent_clear=t["return_clear"],
                land=x["land"],
            )
            assert x["status"] != "pass"
        meta["layouts"] = Counter(v["status"] for v in layouts.values())
        save(
            dest / "layouts.json",
            dict(
                sorted(
                    layouts.items(), key=lambda item: item[1]["land"] == gate.EXCLUDED
                )
            ),
        )
        for row in corr:
            rank = row["rank"]
            key = region + str(rank)
            refs = [k for k, v in layouts.items() if rank in v["ranks"]]
            lots = {
                i: d["screen"][i]
                for d in data.values()
                for i in d["traces"].get(str(rank), {}).get("share", {})
            }
            sites[key.replace(" ", "-")] = {
                "region": region,
                "rank": rank,
                "line": row["line"],
                "drop_m": row["drop_m"],
                "upper_m": row["upper"]["upper_m"],
                "travel": travel[key],
                "lots": lots,
                "excluded": any(x["land"] == gate.EXCLUDED for x in lots.values()),
                "outcomes": Counter(layouts[k]["status"] for k in refs),
                "native": {
                    k: layouts[k]
                    for k in refs
                    if "grid" in layouts[k] and layouts[k]["outside_m"][str(rank)] == 0
                },
            }
    summary.update(
        bytes=int((W / "bytes").read_text()),
        free_bytes=[int(l.split()[0]) for l in (W / "df").read_text().splitlines()],
        layouts=Counter(x["status"] for x in rows.values()),
    )
    assert summary["bytes"] <= 2**31 and min(summary["free_bytes"]) >= 6 * 2**30
    save(D / "summary.json", summary)
    save(D / "grids.json", grids)
    save(
        D / "sites.json",
        dict(
            sorted(
                sites.items(),
                key=lambda item: (item[1]["excluded"], not item[1]["native"]),
            )
        ),
    )


if __name__ == "__main__":
    if not (W / "travel").exists():
        access()
    report()
