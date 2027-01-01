"""Assemble hashed survey products after the recorded measurement stages."""

from snowrecon_hok_b71_r5_land import *


def build5():
    start5()
    cases = read(T / "routed")
    plots = read(T / "parcel5")
    roads = read(T / "roads5")
    snow = read(T / "snow5")
    stations = read(m.inp.SNOW_OBS_R141)["stations"]
    tabs = read(T / "subsetResults")
    controls = read(T / "controls5")
    checks = read(T / "check10")
    versions = read(CENSUS)["sources"]
    versions["hokkaido.pbf"] = dict(
        url="https://download.geofabrik.de/asia/japan/hokkaido-latest.osm.pbf",
        date="2027-01-01",
        sha256=m.digest(T / "hokkaido.osm.pbf"),
    )
    versions["fees"] = read("docs/snowrecon_r149.json")["pins"]["fees"]
    assert versions["fees"]["sha256"] == m.digest(Path.home() / ".cache/snowrecon/r144/fee2")
    versions["amx"] = m.inp.PARCEL_SOURCES["amx2024"]
    docs = {}
    for p in sorted(docs5.glob("*.pin")):
        pin = read(p)
        if "sha256" in pin:
            assert pin["sha256"] == m.digest(p.with_suffix(""))
        assert pin["status"] != 403
        docs[p.stem] = {k: pin[k] for k in ("url", "checked", "status", "sha256") if k in pin}
    assert not set(x["town"] for x in cases) & {v for _, v in m.few.b.japan.LISTED}
    # Only the original whole lots are ranked. An access intersection never adds land.
    views = read(T / "ranked")
    order = sorted(
        zip(cases, views),
        key=lambda pair: (
            pair[0]["road"]["m"],
            -pair[0]["trial"]["median"],
            not 15 <= pair[0]["grade"] <= 25,
            not pair[1]["view"]["clear"],
            -max((z for z in pair[1]["view"]["margins"].values() if z is not None), default=-math.inf),
            len(pair[0]["lots"]),
        ),
    )
    assert [x["id"] for x, v in order] == [x["id"] for x in cases]
    for w in roads["ways"].values():
        w["evidence"] = [
            k
            for k in docs
            if k.startswith(
                (
                    "council",
                    "regionWinter",
                    "sobetsu",
                    "forest",
                    "farm",
                    "plow",
                    "notice",
                    "ordinance",
                    "roads",
                    "smap",
                    "rmap",
                    "hok",
                )
            )
        ]
    short = []
    cards = []
    for i, (x, v) in enumerate(order):
        sid = x["id"]
        b = x["trial"]["base"]
        x["view"] = v["view"]
        for k, r in x["route"].items():
            if k != "gate":
                r.pop("line", None)
                r.pop("segments", None)
        short.append(
            dict(
                id=sid,
                town=x["town"],
                group=x["group"],
                m=x["road"]["m"],
                delta=x["road"]["m"] - cases[0]["road"]["m"],
                median=x["trial"]["median"],
                p25=x["trial"]["p25"],
                grade=x["grade"],
                view=x["view"],
                travel=x["travel"],
            )
        )
        if i >= 3:
            continue
        x.update(
            terrain=read(T / ("haz-" + sid)),
            parcels=plots[sid],
            resort=checks[sid],
            snow=snow["results"][sid],
            kind="clearable",
            status="road review",
            registry="rule-10 registry check pending",
        )
        assert not checks[sid]["inside"] and not any(
            plots[sid]["land"][k] for k in ("hoan", "kokuyu", "A45")
        )
        x["stations"] = {
            k: {f: stations[k].get(f) for f in ("station", "cm", "period", "elevation", "years")}
            for k in sorted(set(b["ids"]) | {a[1] for a in x["snow"]["stations"]})
        }
        cards.append(x)
    pins = {
        k: m.digest(location5(k))
        for x in tabs
        if "fit" in x
        for k in tilekeys(sh.union_all([parts5()[j] for j in x["group"]]))
    }
    for x in cards:
        pins.update(x["terrain"].pop("pins"))
    proofs = {
        x["id"]: dict(
            block=x["block"],
            group=x["group"],
            m=x["road"]["m"],
            base=x["trial"]["base"],
            status=x["status"],
            vote=controls[x["id"]],
        )
        for x in parent["covers"]
    }
    assert all(roads["data"][str(v["base"]["point"])]["m"] == v["m"] for v in proofs.values())
    new = {p.name: m.digest(p) for pat in ("16-*", "dem1a*") for p in sorted(D5.glob(pat))}
    dossier = dict(
        cards=cards,
        short=short,
        original=proofs,
        ways=roads["ways"],
        sources=docs,
        versions=versions,
        missingArchives=["01397-4334-2026.zip", "01575-4302-2026.zip"],
        crossingSource="currentRoute is partial 2026 coverage. crossings are historical AMX 2024-04-18 only.",
        misses=parent["misses"],
        bases=len(roads["data"]),
    )
    ledger = dict(
        trials=tabs,
        roads=roads,
        dem=pins,
        new=new,
        amx=read(T / "amxpins"),
        scenes=snow["scenes"],
        rule10=read(T / "rule10"),
        held=len(holdout()),
    )
    for f, d in ((m.inp.HOK_B71_R5_LEDGER, ledger), (OUT5, dossier)):
        dump(f, m.inp.stamped(f, d))


if __name__ == "__main__":
    build5()
