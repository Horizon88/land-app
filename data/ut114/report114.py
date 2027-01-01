"""Offline adjudication. Eligibility for review cannot confer an evaluator verdict."""

from queue114 import select, load
from pathlib import Path
import json, sys, shutil
from collections import Counter

D = Path("data/ut114")


def get(k):
    return json.loads((D / (k + ".json")).read_bytes())


def eligibility(start_margin, misses, control, connected):
    if control == "match":
        return "not a lead: resort or club land"
    if start_margin < 0:
        return "floor failure"
    if (
        len(misses) != 1
        or not set(misses) <= {"return", "vertical", "relief"}
        or not 0 < next(iter(misses.values())) <= 5
    ):
        return "outside discretion"
    if not connected:
        return "diagnostic only"
    return "M1 review only"


def connected(ids, pairs):
    found = {ids[0]}
    for _ in ids:
        for r in pairs:
            edge = {r["a"], r["b"]}
            if edge <= set(ids) and edge & found and r["edge_m"] > 0 and r["same"]:
                found.update(edge)
    return len(found) == len(ids)


def report():
    rows = []
    cards = []
    native = get("native")
    excluded_lines = []
    lines = [
        "# Utah · four anchors",
        "",
        "[Queue](queue.json) · [Wasatch check](README.md) · [Native statistics](native.json)",
        "",
        "|Layout|Return m|Road m|Start minus floor m|Prior vertical m|Stops ≥150 m within 1 km starting on snow|Block|Reason|",
        "|---|---:|---:|---:|---:|---:|---|---|",
    ]
    for index, (gap, key, a) in enumerate(select()):
        done = index < 30
        rows.append(
            dict(key=key, anchor=a, gap_m=gap, status="done" if done else "queued")
        )
        if not done:
            continue
        r = get(a + "-stops")[key]
        v = r["inside"]
        ids = key.split("|")[-1].split("+")
        b = get(a + "-block")
        joined = connected(ids, b["pairs"])
        margin = v["start_m"] - r["fit"]["floor_m"]
        misses = {
            k: x
            for k, x in [
                ("return", v["short_m"]),
                ("vertical", 150 - r["prior"]["vertical_m"]),
                ("relief", 150 - r["prior"]["relief_m"]),
                ("road", v["road_m"] - 1000),
                ("capacity", 3 - r["prior_days"]),
            ]
            if x > 0
        }
        matched = any(
            z == "same_block"
            for i in ids
            for z in (
                get(a + "-ring")["exclusion_comparisons"][i]
                if key.startswith("UT|Weber|")
                else []
            )
        )
        status = eligibility(
            margin, misses, "match" if matched else "unresolved", joined
        )
        block = (
            "verified"
            if joined
            else (
                "mixed"
                if all(b["lots"][i]["block"] for i in ids)
                else "ownership_unverified"
            )
        )
        reason = ", ".join(f"{k} short by {x} m" for k, x in misses.items())
        if status == "M1 review only":
            reason = f"discretion review · {next(iter(misses.values())):.2f} m short · {reason}"
        if matched:
            reason = (
                status + " · entity and full mailing match to excluded Weber parcel"
            )
        cards.append(
            dict(
                **r,
                key=key,
                anchor=a,
                flags={i: b["lots"][i] for i in ids},
                margin_m=margin,
                block=block,
                status=status,
                rule10="match" if matched else "unresolved",
                reason=reason,
                native=native[key],
            )
        )
        (excluded_lines if matched else lines).append(
            f"|{key.split('|')[-1]}|{v['return_m']}|{v['road_m']}|{margin}|{r['prior']['vertical_m']}|{r['above_within']}|{block}|{reason}|"
        )
    return (
        dict(
            counts=Counter(r["status"] for r in rows),
            anchors=Counter(c["anchor"] for c in cards),
            rows=rows,
        ),
        sorted(cards, key=lambda c: c["status"].startswith("not a lead")),
        "\n".join(lines + excluded_lines) + "\n",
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
        not (W / "ut114-scratch").is_file()
        or W.is_symlink()
        or W.resolve().parent != Path.cwd() / ".west"
    ):
        raise RuntimeError("scratch mismatch")
    shutil.rmtree(W)


if __name__ == "__main__":
    q, c, table = report()
    for file, obj in [("queue", q), ("cards", c)]:
        (D / (file + ".json")).write_text(json.dumps(obj, separators=(",", ":")))
    (D / "ledger.md").write_text(table)
    if "finish" in sys.argv:
        finish()
