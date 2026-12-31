from native78 import *
from measure import n as travel
import subprocess, hashlib
from summary76 import meter

PIN = "0105f9648868dce15ed3caf315d675a05dd22e5d"
MODULE = "scripts/snowrecon_search_gate2.py"


def publish(file, **data):
    raw = Path(MODULE).read_bytes()
    assert raw == subprocess.check_output(["git", "show", PIN + ":" + MODULE])
    write(
        D / file,
        dict(
            discretion_with_steep_review=True,
            pin=PIN,
            sha256=hashlib.sha256(raw).hexdigest(),
            **data
        ),
    )


def backup():
    rows = read("data/gate76d/kenai.json.gz")
    assert (
        read("data/gate76d/catalog.json")["Kenai"]["products"] == []
        and read("data/gate76d/dggs.json")["dtm"] == []
    )
    table = {
        k: dict(
            n=a["fit"]["n"],
            r2=a["fit"]["r2"],
            floor_m=a["fit"]["floor_m"],
            usgs=0,
            dggs=0,
            status="AK-0 unverified",
        )
        for k, a in rows.items()
        if gate.floor_status(a["fit"]) == "qualified"
    }
    assert len(table) == 1281
    publish(
        "kenai.json.gz",
        inventory=table,
        source="gate76d/catalog.json + gate76d/dggs.json",
    )


def refresh_cache():
    """Apply the same ring and affiliation checks to the archived terrain run."""
    from blocks78 import cache_groups, cache_land

    ledger = read(D / "lots.json.gz")
    report = read(D / "report.json")
    checks = read(W / "cache")
    checks = dict(sorted(checks.items(), key=lambda pair: pair[1]["confirmed_match"]))
    for result in checks.values():
        result["land"] = cache_land([result])
    for key, row in ledger["lots"].items():
        if not key.startswith("UT|Cache|"):
            continue
        pid = key.split("|")[-1]
        row["flags"].update({k: v for k, v in checks[pid].items() if k != "land"})
        for edge in row["neighbours"]:
            if edge["county"] == "Cache" and edge["parcel"] in checks:
                edge["land"] = checks[edge["parcel"]]["land"]
        row["neighbours"].sort(key=lambda edge: edge.get("land") == gate.EXCLUDED)
        row["land"] = cache_land([checks[pid]])
        if row["land"] == "unresolved" and (
            row["ski_gap_m"] <= 5 or row["flags"].get("plat_signal")
        ):
            row["land"] = gate.land_status(near=True)
        if key in report["cards"]:
            report["cards"][key] = row
    groups = cache_groups(ledger["lots"], ledger["cache_extensions"], checks)
    ledger.update(cache_extensions=groups, cache_checks=checks)
    report["cache_review"] = dict(
        controls=read(W / "control-count"),
        groups=list(groups),
        meter=meter(W),
        excluded=[i for i, v in checks.items() if v["land"] == gate.EXCLUDED],
    )
    for file, data in [("lots.json.gz", ledger), ("report.json", report)]:
        publish(
            file,
            **{
                k: v
                for k, v in data.items()
                if k not in ("pin", "sha256", "discretion_with_steep_review")
            }
        )


def build():
    backup()
    rows = {}
    summary = {}
    leads = {}
    identity = read(W / "identity")
    gaps = read(W / "skigaps")
    utflags = read(W / "utflags")
    cache = read(W / "cache")
    jobs = []
    citations = []
    ledger = {
        r["county"] + "|" + str(r.get("parcel"))
        for r in read("data/ut71/ledger.json.gz")
    }
    for s in ["NV", "UT"]:
        data, g = inventory(s)
        assert all("lots" in r for r in data.values() if s == "UT" or r["off"])
        publish(s + ".json.gz", leaders=data)
        for r in data.values():
            a = r["area"] if s == "NV" else "Utah"
            v = summary.setdefault(
                a, dict(kept=0, queried=0, parcels=set(), blocks=0, measured=0)
            )
            v["kept"] += 1
            if "lots" in r:
                v["queried"] += 1
                v["parcels"].update(k for k in r["lots"] if k in g)
                for k in r["lots"]:
                    if k not in leads or r["rank"] > leads[k]["rank"]:
                        leads[k] = dict(area=a, rank=r["rank"], ref=r["ref"])
        if s == "NV":
            g.update({k: sh.from_wkb(v) for k, v in read(W / "additions.gz").items()})
        for key in g:
            _, c, i = key.split("|")
            f = lots.stem(s, key[3:])
            if s == "UT" and (cited(key) or key[3:] in ledger):
                citations.append(key)
            if not f.exists():
                assert key in citations
                continue
            a = read(f)
            if s == "NV":
                e = identity.get(i, {}) if c == "Elko" else {}
                a["identity"] = (
                    "checked"
                    if e.get("source") == "checked"
                    else "ownership_unverified"
                )
                a["flags"] = {
                    k: v for k, v in e.items() if k not in ["same", "operator_signal"]
                }
                a["flags"]["affiliation_signal"] = e.get("operator_signal")
                a["ski_gap_m"] = gaps[key]
                for u in a["neighbours"]:
                    j = u["parcel"]
                    u["comparison"] = (
                        ("same_owner" if j in e.get("same", []) else "different")
                        if c == u["county"] == "Elko"
                        and a["identity"] == "checked"
                        and identity.get(j, {}).get("source") == "checked"
                        else "ownership_unverified"
                    )
            else:
                a["flags"] = dict(utflags.get(key[3:], {}), **cache.get(i, {}))
                b = a.get("blocks", {})
                for u in a["neighbours"]:
                    j = u["parcel"]
                    u["comparison"] = (
                        (
                            "same_owner"
                            if b[i]["block"] == b[j]["block"]
                            else "different"
                        )
                        if c == u["county"]
                        and b.get(i, {}).get("block")
                        and b.get(j, {}).get("block")
                        else "ownership_unverified"
                    )
            a["land"] = gate.land_status(
                near=a["ski_gap_m"] <= 5
                or a["flags"].get("plat_signal")
                or a["flags"].get("affiliation_signal")
                or "ski_or_club" in a["flags"].get("irs", [])
            )
            rows[key] = a
        for k in (queue(s) + read(W / "extras") if s == "NV" else queue(s)[:10]):
            f = lots.stem(s, k)
            ids = [
                s + "|" + k.split("|")[0] + "|" + i for i in k.split("|")[1].split("+")
            ]
            root = max((leads[v] for v in ids if v in leads), key=lambda r: r["rank"])
            row = rows.setdefault(s + "|" + k, read(f))
            assert all(rows[x]["boundary_ok"] for x in ids)
            row.update(root, parts=ids, lidar=read(f.with_suffix(".lidar")))
            if s == "NV":
                row["corner"] = read(f.with_suffix(".corner"))
            assert row["lidar"]["status"] != "pass" and all(
                rows[x]["land"] == "unresolved" for x in ids
            )
            p = sh.from_wkb(f.with_suffix(".wkb").read_bytes())
            geo = transform(project(32611 if s == "NV" else 32612, 4326), p)
            assert gate.site_fit(geo) == row["fit"]
            jobs.append([s + "|" + k, None, None, sh.geometry.mapping(geo)])
            v = summary[root["area"]]
            v["blocks"] += 1
            v["measured"] += int("inputs" in row["lidar"])
    distances = travel.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("nv78", jobs)]
    )
    cards = {}
    for k, *_ in jobs:
        a = rows[k]
        a["travel"] = travel.travel(distances, k)
        cards[k] = a
    for a in summary.values():
        a["parcels"] = len(a["parcels"])
    print(summary)
    near = {
        k: a["fit"] for k, a in rows.items() if a["fit"]["status"] == "floor_near_miss"
    }
    alternatives = {}
    for k, r in rows.items():
        if not k.startswith("UT|Cache|") or not r["boundary_ok"]:
            continue
        links = [
            k[:9] + str(a["parcel"])
            for a in r["neighbours"]
            if a["connected"] and a["comparison"] == "same_owner"
        ]
        from itertools import combinations

        for size in (1, 2):
            for extra in combinations(links, size):
                ids = sorted(set([k, *extra]))
                if any(
                    i not in rows or not rows[i]["boundary_ok"] or i in citations
                    for i in ids
                ):
                    continue
                p = sh.union_all(
                    [
                        sh.from_wkb(
                            lots.stem("UT", i[3:]).with_suffix(".wkb").read_bytes()
                        )
                        for i in ids
                    ]
                )
                alternatives["+".join(i.split("|")[-1] for i in ids)] = dict(
                    fit=gate.site_fit(transform(project(32612, 4326), p)),
                    result="pending_lidar",
                    reason="ten Utah measurements allocated by corridor rank",
                )
    publish("lots.json.gz", lots=rows, cited=citations, cache_extensions=alternatives)
    publish(
        "report.json",
        ranges=summary,
        cards=cards,
        near=near,
        gap=read(W / "gap"),
        sources=read(W / "checks"),
        alternates=read(W / "verify"),
        meter=meter(W),
        claims=[],
        promotions=[],
        coverage="full on queried leaders, sampled elsewhere",
    )


if __name__ == "__main__":
    build()
    refresh_cache()
