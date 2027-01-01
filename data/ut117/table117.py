"""Offline presentation of the sample, including every skipped and queued option."""

from native117 import *


def maplink(key):
    return f"{key} [Open on map](../../docs/index.html?plot=D-us-ut117-{key}#snowrecon-dossier-us-ut117)"


def table():
    rows = get117("corners")
    results = get117("measured")
    jobs = shortlist(rows)
    lines = [
        "# Utah forest corners · 1 January 2027",
        "",
        "This is a sample of public edges, not a regional verdict. The 10 m columns are ranking estimates. Missing tiles stay queued. Each measured row uses a separate fit on its retained footprint. All control, title, winter access and sale checks outside the Weber dossier remain unresolved. No new leads.",
        "",
        "[Inventory including excluded IDs](inventory.json.gz) · [Connections, flags and individual cuts](corners.json) · [Native measurements and stop details](measured.json) · [Travel in km](distances.json) · [Field audit](fields.json)",
        "",
        "|Sample|County|Anchor|Same-block additions|Contact records|Sample outcome|",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        same = [e["lot"] for e in r["ring"] if e["relation"] == "same"]
        lines.append(
            "|"
            + "|".join(
                map(
                    str,
                    [
                        maplink(r["layouts"][0]["key"] if r["layouts"] else r["block"]),
                        r["county"],
                        r["anchor"],
                        ", ".join(same) or "—",
                        len(r["ring"]),
                        r["status"],
                    ],
                )
            )
            + "|"
        )
    lines += [
        "",
        "## Ranked layouts",
        "",
        "Priority uses the median estimate, then p90, then lot count. A missing proxy ranks last. The native columns show the longest stop, including unsupported starts, and the strongest supported stop meeting the road and return gates. A mapped road does not establish passage. A dash means unavailable.",
        "",
        "|Rank|Layout|Lots|Median m|p90 m|Floor m|Stations|r²|Longest m|Start margin m|Road m|Supported m|Result|",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for j, v in enumerate(jobs, 1):
        k = v["key"]
        r = results[k]
        f = v["fit"]
        t = r.get("stops", {})
        a = t.get("longest") or {}
        ok = t.get("supported") or {}
        lines.append(
            "|"
            + "|".join(
                str(x) if x is not None else "—"
                for x in [
                    j,
                    maplink(k),
                    " + ".join(v["lots"]),
                    v.get("r_median_m"),
                    v.get("r_p90_m"),
                    f["floor_m"],
                    f["n"],
                    f["r2"],
                    a.get("return_m"),
                    a["start_m"] - f["floor_m"] if a else None,
                    a.get("road_m"),
                    ok.get("return_m"),
                    r["status"],
                ]
            )
            + "|"
        )
    lines += [
        "",
        "## Terrain and lot warnings",
        "",
        "Flags are positive observations only. Absence of a flag leaves the condition unknown. Exposure is modeled above the mapped descent. Route clearance concerns sustained slopes above 35°, not safety.",
        "",
        "|Layout|Built flags|High total flags|Supported vertical m|Days|Steep %|Longest steep m|Exposure m²|Cat clear|Return clear|",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for v in jobs:
        k = v["key"]
        r = results[k]
        flags = next(x["flags"] for x in rows if x["block"] == k.split("-")[0])

        def marked(name):
            return (
                ", ".join(
                    i for i in v["lots"] if any(a[name] is True for a in flags[i])
                )
                or "Unknown"
            )

        lines.append(
            "|"
            + "|".join(
                str(x) if x is not None else "—"
                for x in [
                    maplink(k),
                    marked("built"),
                    marked("high"),
                    r.get("vertical_m"),
                    r.get("days"),
                    r.get("steep_pct"),
                    r.get("longest_m"),
                    r.get("exposure", {}).get("avalanche_exposure", {}).get("area_m2"),
                    r.get("clear", {}).get("cat"),
                    r.get("clear", {}).get("return"),
                ]
            )
            + "|"
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (D / "forest.md").write_text(table())
