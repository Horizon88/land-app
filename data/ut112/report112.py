"""Rebuild the public tables from anonymous observations only."""

from pathlib import Path
import json, shutil, sys

D = Path("data/ut112")
HOLD = "rule10_unresolved_free_sources_exhausted"


def load(k):
    return json.loads((D / (k + ".json")).read_bytes())


def connected(v):
    return (
        not v["member"]
        and v["identity"] == "same_block"
        and max(v["shared_m"].values()) > 0
        and v.get("retained_edge_m", 0) > 0
    )


def best(a, b):
    return max(a, b)


def outcome(rows, confirmed=False):
    return (
        "not a lead: resort or club land"
        if confirmed or any(r["outcome"] == "match" for r in rows)
        else HOLD
    )


def easement(area, route):
    return dict(area_m2=area, route_m=route, flag=bool(area or route), terms="unknown")


def report():
    cards = load("../ut111/cards")
    lines = [
        "# Utah pair audit · 1 January 2027",
        "",
        "All distances are metres except travel. Both sites remain held. Source keys refer to the linked [source index](README.md).",
        "",
    ]
    cache = cards[0]
    old = cache["after"]
    closest = load("../ut110/stops")[cache["key"]]["closest"]["road_m"]
    contacts = load("contacts")
    lines += [
        "## Cache neighbours",
        "",
        "Shared edges against both originals. A dash marks self. All distances are from one SGID export.",
        "",
        "|Parcel|16-012-0001|16-012-0004|Identity|Action|",
        "|---|---:|---:|---|---|",
    ]
    for i, r in contacts.items():
        edges = r["shared_m"]
        action = (
            "original"
            if r["member"]
            else (
                "zero edge"
                if not max(edges.values())
                else "test third" if connected(r) else "outside block"
            )
        )
        lines.append(
            f"|{i}|{edges.get('16-012-0001','—')}|{edges.get('16-012-0004','—')}|{r['identity']}|{action}|"
        )
    lines += [
        "",
        "## Cache · add one lot at a time",
        "",
        "Diagnostic only. Each linked native grid record includes its own floor fit, windows, stop counts, steep and avalanche exposure. Road columns show the gap at the best supported return and at the nearest qualifying stop.",
        "",
        "|Third|Return|Road|Nearest|Days|Capacity change|Steep %|Longest >35°|Exposure m²|Cat + return clear|",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        f"|Original|{old['return_m']}|{old['road_m']}|{closest}|{cache['days']}|0|See package|See package|See package|See package|",
    ]
    cache["extensions"] = []
    for i, r in contacts.items():
        if not connected(r):
            continue
        v = load(i)
        a = v["stops"]["supported"]
        b = v["stops"]["closest"]
        days = v["days"]
        clear = v["clear"]["cat"] and v["clear"]["return"]
        exposure = v["exposure"]["avalanche_exposure"]["area_m2"]
        lines.append(
            f"|[{i}]({i}.json)|{a['return_m']}|{a['road_m']}|{b['road_m']}|{days}|{days-cache['days']}|{v['steep_pct']}|{v['longest_m']}|{exposure}|{clear}|"
        )
        cache["extensions"].append(
            dict(
                lot=i,
                days=days,
                retained_m=best(old["return_m"], a["return_m"]),
                measured_m=a["return_m"],
                road_m=a["road_m"],
                nearest_m=b["road_m"],
                flags=load("flags")[i],
            )
        )
    lines += [
        "",
        "## Cache · title, winter and travel",
        "",
        "|Check|Observation|",
        "|---|---|",
        "|Recorded class|One ranch entity, complete tuple shared on both lots|",
        "|Exchanges and title|No mapped state sale, acquisition or USFS exchange. No indexed patent hit across five sections. Deed limits and reserved rights unknown.|",
        "|NCED, UGRC, PAD-US and county open space|0 m² mapped, hence 0 m on in-pair routes. Holder, terms and unrecorded burdens unknown.|",
        "|Sale|Unknown. No listing within 250 m in the four snapshots below.|",
        "",
        "|Source|Refreshed|Checked|Hits|",
        "|---|---|---|---|",
    ]
    for v in load("sale"):
        lines.append("|{file}|{refreshed}|{checked_on}|{listed_count}|".format(**v))
    assert not any(load("../ut94/review")["pair"]["checks"]["easements"].values())
    assert load("Cache")["layers"]["Open_Space_Bond_Project_new/9"]["count"] == 0
    cache["easements"] = easement(0, 0)
    cache["segments"] = load("approach")["segments"]
    lines += [
        "",
        "|From supported stop|Length|County within 12 m|UDOT within 12 m|Rights|Winter|",
        "|---|---:|---:|---:|---|---|",
        f"|Private 16-012-0001 B1|{old['road_m']}|0|0|unknown|unknown|",
    ]
    for v in cache["segments"]:
        lines.append(
            "|{kind}|{length_m}|{plow_within12_m}|{UDOT_within12_m}|{rights}|{winter}|".format(
                **v
            )
        )
    lines += ["", "|Travel|km|", "|---|---:|"] + [
        f"|{k}|{v}|" for k, v in cache["travel"].items()
    ]
    gap = load("gap")
    lines += [
        "",
        "## Summit · SGID gap and adjoining crossings",
        "",
        "|From|To|Parcel|Length|Class|Public evidence|",
        "|---:|---:|---|---:|---|---|",
    ]
    for v in gap["chain"]:
        lines.append(
            "|{start_m}|{end_m}|{lot}|{length_m}|{status}|".format(**v)
            + (", ".join(v["public_layers"]) or "—")
            + "|"
        )
    lines += [
        "",
        "### Alternate county geometry within the gap",
        "",
        "Overlapping editions are independent observations. Do not add the lengths.",
        "",
        "|Layer|Parcel|Metres|Identity|",
        "|---|---|---:|---|",
    ]
    for label, v in gap["alternates"].items():
        for hit in v.get("hits", []):
            lines.append(f"|{label}|{hit['lot']}|{hit['length_m']}|{hit['status']}|")
        if v.get("hits") == []:
            lines.append(f"|{label}|no intersection|0|unknown|")
        if "error" in v:
            lines.append(f"|{label}|unknown|unknown|{v['error']}|")
    for card in cards:
        c = card["key"].split("|")[1]
        card["status"] = outcome(card["comparisons"])
        card["distance"] = {
            k: min(v["distance_m"].values()) for k, v in load(c)["operating"].items()
        }
        lines += [
            "",
            f'## {c} · {card["status"]}',
            "",
            "|Area|County|Observation|Original sources|Missing evidence|a · planning|b · filings and permits|c · geometry|Result|",
            "|---|---|---:|---|---|---|---|---|---|",
        ]
        for row in card["comparisons"]:
            row.update(
                a=c
                + ".json + "
                + c
                + "Notices.json + "
                + (
                    "boundaries.json + whisper.json + weber.json + ocr.json"
                    if c == "Cache"
                    else "summitPlans.json"
                ),
                b=("permit.json" if c == "Cache" else "summitPermit.json")
                + " + "
                + ("EDGAR 403" if c == "Summit" else "no listed parent identified")
                + " + NEPA 403",
                c=c + ".json operating + Utah ski areas, permit unknown",
                result=card["status"],
            )
            lines.append(
                "|{area}|{county}|{observation}|{source}|{reason}|{a}|{b}|{c}|{result}|".format(
                    **row
                )
            )
    return (
        sorted(cards, key=lambda c: c["status"].startswith("not a lead")),
        "\n".join(lines) + "\n",
    )


def finish():
    from summary76 import meter

    W = Path(".west/nv90")
    write = lambda p, d: p.write_text(json.dumps(d))
    logs = {k: (W / k).read_text().split() for k in ("root", "before", "df")}
    m = meter(W)
    assert (
        len(logs["root"]) == len(logs["before"]) == len(logs["df"])
        and min(map(int, logs["before"])) >= 6 * 2**20
        and m["acquired_bytes"] < 2**30
    )
    print(m)
    write(D / "disk.json", dict(**logs, **m))
    if (
        not (W / "ut112-scratch").is_file()
        or W.is_symlink()
        or W.resolve().parent != Path.cwd() / ".west"
    ):
        raise RuntimeError("scratch mismatch")
    shutil.rmtree(W)


if __name__ == "__main__":
    cards, table = report()
    (D / "ledger.md").write_text(table)
    (D / "cards.json").write_text(json.dumps(cards, separators=(",", ":")))
    if "finish" in sys.argv:
        finish()
