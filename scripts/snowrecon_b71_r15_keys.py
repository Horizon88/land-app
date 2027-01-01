"""Rank missing native keys by original set, counting shared pieces once."""

from snowrecon_b71_r15_native import *
import re

B72 = "6673cc0d6353ff64dfac7d0166179a297edcbb5d"


def separation():
    raw = subprocess.check_output(["git", "show", B72 + ":docs/snowrecon_r163_ledger.json"])
    d = json.loads(raw)
    universe = [d["members"], list(d["lots"])]
    b = set(re.findall("[a-f0-9]{64}", json.dumps(universe)))
    inherited = subprocess.check_output(["git", "show", B72 + ":docs/snowrecon_r162_ledger.json"])
    b.update(json.loads(inherited)["evidence"])
    a = {h for k in base15()["pins"] for h in ledger15(k)["members"].values()}
    count = len(a)
    a.update(members("05207").values())
    a.update(members("15225").values())
    assert b and not a & b
    return dict(
        method=B72,
        scope=sha(raw),
        inherited=sha(inherited),
        hashes=sorted(b),
        honshu=count,
        withControls=len(a),
        excluded=len(b),
        intersection=0,
    )


def missing15(k):
    known = {}
    pending = defaultdict(set)
    for q in read(W / ("cases" + k))["queue"]:
        for key in q["keys"]:
            if key not in known:
                p = current(key)
                known[key] = p.exists() or p.with_suffix(".error").exists()
            if not known[key]:
                pending[q["row"]].add(key)
    write(W / ("needs" + k), {r: sorted(u) for r, u in pending.items()})
    print(k, len(known), len(pending), flush=True)


def belt(k):
    if k in (K, "15225"):
        return "alternates"
    if k in fourteen()["meta"]["former"]:
        return "former"
    if k[:2] == "03":
        return "Iwate"
    if k[:2] in ("02", "05", "06"):
        return "north"
    return "deep"


def plan15():
    first = fourteen()["corrected"][:61]
    todo = {u["key"] for u in first}
    y = {h: q for h, q in fourteen()["rows"].items() if q["k"] == "05207"}
    assert (
        len(y) == 65
        and len(todo) == 61
        and todo == {u for q in y.values() for u in q["keys"] if not current(u).exists()}
    )
    land = inspect("05207", {i for q in y.values() for i in q["group"]})
    assert all(x["whole"] for x in land.values())
    write(W / "yuzawa", dict(rows=y, land=land))
    rows = {}
    need = {}
    for k in base15()["pins"]:
        for i, keys in read(W / ("needs" + k)).items():
            rows[k + "/" + i] = dict(keys=keys, belt=belt(k))
            need.update(dict.fromkeys(set(keys) - todo, ["never requested"]))
    log = first + picks(rows, need, {}, 1439)
    bykey = defaultdict(list)
    for row, r in rows.items():
        for u in r["keys"]:
            bykey[u].append(row)
    remaining = {i: len(x["keys"]) for i, x in rows.items()}
    for item in log:
        u = item["key"]
        for i in bykey[u]:
            remaining[i] -= 1
        item["censusCompleted"] = sum(remaining[i] == 0 for i in bykey[u])
        item["censusDemand"] = len(bykey[u])
    write(W / "order", log)
    print(len(log), sum(x["censusCompleted"] for x in log), flush=True)


def request15(keys, z):
    configure15()
    guard = W / ("used" + z)
    used = read(guard) if guard.exists() else []
    new = [u for u in dict.fromkeys(keys) if u not in used]
    assert len(new) + len(used) <= {"17": 1500, "16": 100}[z]
    for i in range(0, len(new), 100):
        group = new[i : i + 100]
        assert all(
            u.startswith(z + "/")
            and not locate15(u).exists()
            and not locate15(u).with_suffix(".error").exists()
            and not current(u).with_suffix(".error").exists()
            for u in group
        )
        subprocess.run(["df", "-h", "."], check=True)
        disk()
        used.extend(group)
        write(guard, used)
        n.tiles.acquire(group)
        print(z, len(used), flush=True)


def supplemental():
    configure15()
    for h, q in read(W / "yuzawa")["rows"].items():
        g = geom(q)
        assert v.m.few.c.digest(g) == h
        dest = W / ("test" + h)
        if not dest.exists():
            write(dest, native(q, g))


if __name__ == "__main__":
    import snowrecon_b71_r12_permit as permit

    if "prepare" in sys.argv:
        write(W / "separation", separation())
        with patch.object(permit, "T", W):
            follow(missing15, "needs", lambda k: (W / ("cases" + k)).exists(), 2)
        plan15()
    if "fetch" in sys.argv:
        assert all((W / ("pre" + k)).exists() for k in base15()["pins"])
        request15([q["key"] for q in read(W / "order")], "17")
        supplemental()
