"""Cross-check the early Iwate batch against the final full-scope greedy order."""

from snowrecon_b71_r14_frontier import *
from snowrecon_b71_r13_report import hashes
from snowrecon_b71_r14_sources import log, public, seen
from snowrecon_b71_r14_discretion import inputs


def publish():
    configure14()
    plan()
    d = read(T / "plan")
    used = read(T / "used17")
    assert used == d["redo"] + [t["key"] for t in d["log"]]
    assert all(u not in seen for u in [t["url"] for t in log])
    for t in log:
        if t.get("status") == 200:
            assert hashfile(public / t["name"]) == t["sha256"]
    d["responses"] = {u: info(current(u)) for u in used}
    f = read(T / "frontier")
    d.update(f)
    d.update(
        public=log,
        sites=read(T / "sites14"),
        controls=read(T / "checks14"),
        vertical=read(T / "vertical"),
    )
    delta = read(T / "verticalDelta")
    assert delta.keys().isdisjoint(d["vertical"])
    d["vertical"].update(delta)
    masks14()
    d["land"] = {p.name[-5:]: read(p) for p in sorted(T.glob("mask0*"))}
    d["roads"] = read(T / "used16")
    tested = set(d["roads"])
    for h in f["top"]:
        tested.update(f["results"][h]["road"]["tested"])
    d["roadPins"] = {u: hashfile(current(u)) for u in sorted(tested)}
    d["remainingVoids"] = {
        x["shape"]: dict(k=x["k"], reason=x["reason"], source=x["source"])
        for x in prev()["rows"]
        if x["verdict"] == "unresolved" and x["reason"] != "native budget"
    }
    assert len(d["remainingVoids"]) == 919
    remaining = Counter()
    new = Counter()
    bytown = {}
    for h, r in d["rows"].items():
        pending = [
            u for u in r["keys"] if u not in d["responses"] and d["before"][u][0] == "never requested"
        ]
        remaining.update(pending)
        assert bool(pending) == (h not in f["results"])
        if len(pending) == 1:
            new.update(pending)
        classes = Counter(d["responses"].get(u, d["before"][u])[0] for u in r["keys"])
        r["after"] = (
            "never requested"
            if pending
            else "empty or partial" if classes["partial"] or classes["empty"] else "complete"
        )
        if not pending:
            r["reason"] = f["results"][h]["reason"]
        else:
            r["reason"] = "native key budget"
        k = r["k"]
        bytown.setdefault(k, dict(name=census()["towns"][k]["name"], counts=Counter()))["counts"][
            r["after"]
        ] += 1
    d["towns"] = bytown
    d["remainingKeys"] = [
        [u, n, new[u]] for u, n in sorted(remaining.items(), key=lambda a: (-a[1], a[0]))
    ]
    selected = set()
    for k in towns():
        assert not k.startswith("01")
        selected.update(members(k).values())
    for k in ("15225", "02204", "20583"):
        selected.update(ten()["members"][k].values())
    assert not selected.intersection(hashes(T / "run161") | hashes(T / "scope161"))
    assert prev()["scope"]["pins"] == [hashfile(T / u) for u in ("run161", "scope161")]
    d["run161"] = dict(prev()["scope"], members=len(selected), intersection=0)
    sources = [OLD + s + ".json" for s in ("", "_ledger", "_growth", "_forest")] + [
        P + ".json",
        inp.B71_R10,
        inp.B71_R10_LEDGER,
        CENSUS,
        "docs/snowrecon_b71_r10_free.json",
        "docs/snowrecon_r159.json",
        *[f"docs/snowrecon_b71_r{i}.json" for i in (6, 7, 8, 9)],
        "scripts/snowrecon_access_sources.json",
        "scripts/snowrecon_b71_r10_snow.py",
    ]
    d["pins"] = {str(p): hashfile(Path(p)) for p in sources}
    d["snow"] = census()["snow"]
    d["field102"] = hashfile(Path(__file__).with_name("snowrecon_field102.py"))
    d["minimumFreeBytes"] = min(map(int, (T / "disk").read_text().split()))
    print(
        "coverage",
        Counter(t["before"] for t in d["rows"].values()),
        Counter(t["after"] for t in d["rows"].values()),
        "remaining keys",
        len(remaining),
    )
    print(
        "responses",
        Counter(x[0] for x in d["responses"].values()),
        "initial",
        Counter(x[0] for x in d["before"].values()),
    )
    print("roads", sum(f["results"][h]["road"]["exact"] for h in f["top"]))
    write(P14 + ".json", d)


if __name__ == "__main__":
    publish()
