"""Ship reference coordinates, audit counts and native measurements, never imagery."""

from snowrecon_b71_r21_replay import *
from snowrecon_b71_r21_peaks import reported
import re


def build():
    setup20()
    plan, jobs, trials, misses = census21()
    layer = read(U / "groups")
    screen = read(U / "screen")
    fit = read(U / "fit")
    for h, r in fit.items():
        screen[h]["trial"] = r
    groupRows = []
    keys = list(screen)
    index = {h: i for i, h in enumerate(keys)}
    lots = list(layer["land"])
    for members, shapes in layer.pop("rows"):
        assert len(members) <= 5
        outcomes = []
        for h in shapes:
            r = screen[h]
            r = screen[r["same"]] if "same" in r else r
            outcomes.append(r.get("trial", r)["reason"])
        verdict = (
            "terrain miss"
            if any(x in ("cross", "pitch", "gain", "length") for x in outcomes)
            else "unresolved corridor" if "no cached corridor start" in outcomes else "no start"
        )
        groupRows.append(
            [
                [lots.index(h) for h in members],
                [index[h] for h in shapes],
                sorted(set(outcomes)),
                verdict,
            ]
        )
    layer.update(
        groups=groupRows,
        shapes=screen,
        reach=read(U / "reach"),
        routes=read(U / "routes"),
        pins=read(U / "gridpins"),
    )
    native = {}
    for u in sorted({u for q in jobs.values() for u in q["keys"]}):
        f = locate20(u)
        native[u] = hashfile(f) if f.is_file() else None
    summary = {}
    for i, (belt, hs) in plan["rows"].items():
        summary[i] = dict(belt=belt, parts=hs, verdict="unresolved (no void-free route)")
    for h, r in trials.items():
        r.update(group=jobs[h]["group"], town=jobs[h]["k"])
    baseline = load20()
    sites = {h: d for h, (k, d) in reported().items()}
    sites.update({h: d for h, d in baseline["sites"].items() if d["source"] == 20})
    for d in sites.values():
        d["town"] = next(
            (k for k, t in product19()["packet"].items() if d["id"] in {r["id"] for r in t["drawings"]}),
            "15225",
        )
    scope = "79ff8355d251e32b7c0d7176a9b5ac574141bb3b"
    raw = subprocess.check_output(["git", "show", scope + ":docs/snowrecon_r172.json"])
    north = json.loads(raw)
    local = set(layer["land"]) | set(layer["routes"]["screened"]) | set(sites) | set(trials)
    for d in sites.values():
        local.update(d["lots"])
        local.update(d["neighbours"])
    for k in {q["k"] for q in jobs.values()}:
        assert not k.startswith("01")
        local.update(ledger15(k)["members"].values())
    assert not local.intersection(re.findall(r"[a-f0-9]{64}", raw.decode()))
    assert not local.intersection(read("docs/snowrecon_r167_census.json")["ids"])
    scope = dict(
        commit=scope,
        pin=sha(raw),
        idsCompared=len(local),
        intersection=0,
        remoteCount=len(north["rows"]),
    )
    receipts = read(U / "photos")
    for r in receipts:
        if r.get("sha256"):
            assert r["sha256"] == hashfile(U / r["key"])
        if r["key"].startswith("commons"):
            r["error"] = read(U / r["key"])["error"]["code"]
    data = dict(
        scope=scope,
        sites=sites,
        approach=product19()["approach"],
        peaks=read(U / "peaks"),
        sources=receipts,
        corridor=layer,
        sets=summary,
        trials=trials,
        native=native,
        frontier=read(U / "front"),
        schema=dict(
            groups="Lot indexes into land, component indexes into shapes, distinct component outcomes and one group verdict. Indexes are zero-based in file order. All trials fail or remain unresolved.",
            reach="Longitude, latitude, distance to proven road segment, base gap, road gap in metres, directed crossing-free connectivity. Trial starts index these rows. Uncached road edges unproven.",
            void="Shares over all touched pixels, including missing cache as void. Parts identify native islands, not new parcel IDs. Untested sets zero in every belt.",
        ),
    )
    data["approach"] = {h: t for h, t in data["approach"].items() if h in sites}
    write(Path("docs/snowrecon_b71_r21.json"), data)


if __name__ == "__main__":
    build()
