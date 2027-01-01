"""Build both crossing tables and the anonymous comparison ledger."""

from pathlib import Path
import json, shutil, sys
from collections import Counter

D = Path("data/ut111")


def load(name):
    return json.loads((D / (name + ".json")).read_bytes())


def package(rows):
    if any(r["outcome"] == "match" for r in rows):
        return "not a lead: resort or club land"
    # No comparison outcome alone clears indirect control or official limits.
    return "unresolved"


def report():
    refs = load("comparisons")
    assert Counter((r["area"], r["county"]) for r in refs) == {
        ("Park City Mountain Resort", "Summit"): 19,
        ("Deer Valley Resort", "Summit"): 5,
        ("Powder Mountain", "Cache"): 1,
        ("Powder Mountain", "Weber"): 8,
        ("Snowbasin", "Weber"): 11,
    }
    cards = []
    table = [
        "# Utah · 1 January 2027",
        "",
        "Local numbers apply within each operation and county. An exact SGID key confirms only a parcel lookup. No entity plus complete postal match was found. [Common controls and limits](README.md).",
        "",
    ]
    for key, r in load("replay").items():
        c = key.split("|")[1]
        access = load(c)
        legs = load("gap")["chain"] if c == "Summit" else access["parts"]
        rows = [a for a in refs if (a["county"] == "Summit") == (c == "Summit")]
        cards.append(
            dict(key=key, legs=legs, comparisons=rows, status=package(rows), **r)
        )
        table += [
            "## " + c,
            "",
            "|From stop, m|To, m|Lot|Metres|Classification|Public layers|",
            "|---:|---:|---|---:|---|---|",
        ]
        for v in legs:
            table.append(
                "|{}|{}|{}|{}|{}|{}|".format(
                    v["start_m"],
                    v["end_m"],
                    v["lot"],
                    v["length_m"],
                    v["status"] + " " + (v.get("block") or ""),
                    ", ".join(v.get("public_layers", [])) or "—",
                )
            )
        table += [
            "",
            "|Operation|County|No.|Outcome|Reason|Sources|Exact SGID key|",
            "|---|---|---:|---|---|---|---|",
        ]
        for a in rows:
            table.append(
                "|{area}|{county}|{observation}|{outcome}|{reason}|{source}|".format(
                    **a
                )
                + ("yes" if a.get("exact_sgid_key") else "unconfirmed")
                + "|"
            )
        table += [""]
    cards.sort(key=lambda c: c["status"].startswith("not a lead"))
    return cards, "\n".join(table)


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
        not (W / "ut111-scratch").is_file()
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
