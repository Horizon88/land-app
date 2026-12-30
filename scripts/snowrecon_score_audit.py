"""Compare BEFORE AFTER [MAIN] research_inventory.cjs --score-snapshot files."""
import json
import sys
from collections import Counter
from pathlib import Path


def index(rows):
    result = {row["id"]: row for row in rows}
    assert len(result) == len(rows)
    return result


def groups(deck):
    result = {tuple(sorted(g)): g[0] for g in deck["groups"]}
    assert len(result) == len(deck["groups"])
    return result


def classify(a, b):
    if a["id"] != b["id"]:
        return "leader"
    x, y = a["fields"], b["fields"]
    changed = {k for k in x.keys() | y.keys() if x.get(k) != y.get(k)}
    assert changed <= {"road", "vertical", "back", "steep", "run", "mix", "days", "cat"}, changed
    if changed & x.keys() & y.keys():
        return "conflict"
    if changed - y.keys():
        return "withdrawn"
    return "added"


def measure(pairs):
    counts = Counter()
    for a, b in pairs:
        counts["all"] += 1
        delta = round(10 * (b["score"] - a["score"]))
        if delta:
            counts["up" if delta > 0 else "down"] += 1
            counts[classify(a, b)] += 1
            counts[sum(abs(delta) >= t for t in (10, 50, 100))] += 1
        if bool(a["blocked"]) != bool(b["blocked"]):
            counts["blocked" if b["blocked"] else "released"] += 1
    return counts


def cells(counts):
    return " | ".join("/".join(str(counts[k]) for k in keys) for keys in [
        ["all", "up", "down"], range(4), ["blocked", "released"],
        ["conflict", "withdrawn", "added", "leader"]])


def survey_report(after):
    print("""## Lidar outcomes by country

Count each list appearance, including hidden options. A land takes the status of its ranked leader. This table counts all current groups, including reformed ones. A completed lidar screen can still be blocked by another gate. Passed includes explicit steep-route reviews. A weakened result stays discretionary. A partial survey supplies measurements without a complete pass/fail verdict. No check means no usable exact-layout lidar measurement.

Country | Unit | Passed | Failed | Discretion | Measurements only | No check | Total
---|---|---|---|---|---|---|---""")
    for country in ("USA", "Japan"):
        for unit in ("options", "lands"):
            counts = Counter()
            for deck in after.values():
                rows = index(deck["options"])
                selected = rows.values() if unit == "options" else [rows[g[0]] for g in deck["groups"]]
                for row in selected:
                    if row["country"] == country:
                        counts[row["survey"]["status"]] += 1
            keys = ("passed", "failed", "review", "partial", "none")
            assert set(counts) <= set(keys)
            print(country, unit, *(counts[k] for k in keys), sum(counts.values()), sep=" | ")
    print()


def report(before, after, main=None):
    assert before.keys() == after.keys()
    print("""# Score audit against c375d114

All list appearances, including hidden options. Land cards match on the full set of option IDs within each list. Compare leaders, even if the lead changed. Reformed groups are counted separately.

Each row shows total / up / down, absolute point changes in bins (0,1), [1,5), [5,10), ≥10, then newly blocked / released. Causes partition score changes in priority order. A leader switch comes first, then conflicting numeric evidence (including mixed changes), withdrawal of unsupported credit, then newly measured evidence. Comparisons use displayed tenths. A release means no hard block, with review requirements still applicable.
""")
    if main is not None:
        assert before.keys() == main.keys()
        for name, deck in before.items():
            a, b = index(deck["options"]), index(main[name]["options"])
            assert a.keys() == b.keys() and groups(deck) == groups(main[name]), name
            for pid, row in a.items():
                assert row["score"] == b[pid]["score"] and bool(row["blocked"]) == bool(b[pid]["blocked"]), pid
        print("The unmodified main snapshot has the same memberships, leaders, scores and eligibility as c375d114. No displayed score or eligibility changes below came from main alone.\n")
    survey_report(after)
    print("## Measurement changes across all options")
    print("\nField | Higher | Lower | Now unknown | Newly measured")
    print("---|---|---|---|---")
    for field in ("vertical", "back", "road", "mix", "steep", "run", "days", "cat"):
        counts = Counter()
        for name, deck in before.items():
            new = index(after[name]["options"])
            for row in deck["options"]:
                x = row["fields"].get(field)
                y = new[row["id"]]["fields"].get(field)
                if x != y:
                    counts["added" if x is None else "lost" if y is None else
                           "up" if y > x else "down"] += 1
        print(field, *(counts[k] for k in ("up", "down", "lost", "added")), sep=" | ")
    print()
    for kind in ("Options", "Land cards"):
        print("##", kind)
        print("\nList | N/↑/↓ | Magnitudes | Block/release | Conflict/withdrawn/added/leader")
        print("---|---|---|---|---")
        total, shown, deltas, reform = Counter(), Counter(), [], []
        for name, old in before.items():
            new = after[name]
            x, y = index(old["options"]), index(new["options"])
            assert x.keys() == y.keys()
            if kind == "Options":
                a = b = {(k,): k for k in x}
            else:
                a, b = groups(old), groups(new)
                if a.keys() != b.keys():
                    reform.append((name, len(a.keys()-b.keys()), len(b.keys()-a.keys())))
            pairs, visible = [], []
            for key in sorted(a.keys() & b.keys()):
                first, last = x[a[key]], y[b[key]]
                pairs.append((first, last))
                if any(not y[k]["hidden"] for k in key):
                    visible.append((first, last))
                delta = round(last["score"] - first["score"], 1)
                if delta:
                    deltas.append((delta, name, first["id"], last["id"], first["score"], last["score"]))
            c = measure(pairs)
            print(name, "|", cells(c))
            total += c
            shown += measure(visible)
        print("**All matched** |", cells(total))
        print("**Default matched** |", cells(shown))
        for name, old, new in reform:
            print(f"\n{name} had {old} unmatched groups before and {new} after.")
        print("\nLargest changes in each direction\n")
        for sign in (1, -1):
            for delta, name, first, last, start, end in sorted(
                    (r for r in deltas if sign*r[0] > 0), key=lambda r: -sign*r[0])[:5]:
                label = first if first == last else first + " → " + last
                print(f"- {name} · {label} · {start} → {end} ({delta:+.1f})")
        if kind == "Options":
            print()


if __name__ == "__main__":
    report(*(index(json.loads(Path(p).read_bytes())) for p in sys.argv[1:]))
