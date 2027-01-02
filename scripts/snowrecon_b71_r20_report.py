"""Replay the nearest misses and reconcile the fixed parent queue."""

from snowrecon_b71_r20_queue import *
import snowrecon_b71_r19_report as prior


def ledger20():
    setup20()
    jobs = read(J / "jobs")
    data = {}
    front = []
    for q in jobs:
        h = q["shape"]
        d = read(J / ("new" + h))
        data[h] = dict(q, **compact(d), verdict=d["verdict"])
        if d["verdict"] == "fail":
            front.append((d["relative"], h, q))
    near = []
    pools = facilities()
    for i, (_, h, q) in enumerate(sorted(front)[:20]):
        d = read(J / ("new" + h))
        item = dict(q, **data[h])
        if i < 10:
            item["replay"] = replay15(q, d)
        points(d)
        base = d["votes"][d["selected"]]["base"] if "selected" in d else d["reference"]
        b = d.get("review", {}).get("snow") or base
        item.update(
            snow=b,
            travel=travel(b["point"], pools),
            basis="measured base" if "selected" in d or "review" in d else d["basis"],
        )
        near.append(item)

    write(J / "ledger", dict(measured=data, frontier=near))


def finish():
    import base64
    from snowrecon_b71_r19_packet import trim, rules

    setup20()
    z = read(J / "ledger")
    old = product19()
    proof = read(J / "proofs")
    z["proofs"] = proof
    for h in proof["roots"]:
        z["measured"][h]["verdict"] = proof["results"][h]["verdict"]
    with patch.object(prior, "selected", pending):
        z["outcomes"] = prior.reconcile("pending keys", z["measured"])
    z["ranked"] = old["queue"]["ranked"]
    z["receipts"] = {u: info(locate20(u)) for u in used("17")}
    z["roadLog"] = used("16")
    keys = set(z["roadLog"])
    for a in proof["results"].values():
        for r in a["roads"]:
            keys.update(r["tested"])
    z["roadPins"] = {u: hashfile(locate20(u)) for u in sorted(keys)}
    z["disk"] = [json.loads(line) for line in (J / "disk.jsonl").read_text().splitlines()]
    z["public"] = read(J / "public/log.json")
    z["previous"] = [
        r
        for n, names in [
            (13, ["closures", "snow", "winter"]),
            (15, ["ref116"]),
            (17, ["townNotice", "winter"]),
        ]
        for r in read(f"docs/snowrecon_b71_r{n}.json")["public"]
        if r["name"] in names
    ]
    for r in z["public"]:
        if "sha256" in r:
            assert hashfile(J / "public" / r["name"]) == r["sha256"]
    z["peaks"] = {
        k: dict(
            pin=x["pin"],
            summit=x["near"][0],
            jpeg=base64.b64encode((J / "public" / ("peak" + k)).read_bytes()).decode(),
        )
        for k, x in read(J / "peaks").items()
    }
    z["access"] = read(J / "access")
    for t in z["access"]["features"]:
        t.update(
            area="Uonuma City Ohara",
            status="unknown",
            inventory=z["access"]["area"]["properties"]["status"],
        )
    z["sites"] = {k: v["drawings"][0] for k, v in old["packet"].items()}
    z["sites"]["alternate"] = next(
        d for d in old["packet"]["15225"]["drawings"] if d["id"].startswith("ed600674")
    )
    z["approach"] = {
        d["id"]: old["approach"][d["id"]] for d in z["sites"].values() if d["id"] in old["approach"]
    }
    site = read(J / "newSite")
    z["layers"] = site["pins"]
    z["screen"] = site["accessScreen"]
    for h, a in proof["results"].items():
        t = site["variants"][h]
        assert not t["mapped"]["inside"] and not t["mapped"]["buildings"][0]
        d = dict(
            id=h,
            source=20,
            lots=t["lots"],
            neighbours={
                i: dict(gap=m, clips=site["lots"][i]["clips"]) for i, m in t["neighbours"].items()
            },
            land={i: site["lots"][i] for i in t["lots"]},
            risk=trim(t["flow"]),
            **{k: t[k] for k in ("mapped", "travel", "route", "descent")},
            **{
                k: a[k] for k in ("lift", "median", "p25", "votes", "base", "gap", "distance", "penalty")
            },
        )
        d["rules"] = rules(d)
        d["unknown"] = sum(r["status"] == "unknown" for r in d["rules"])
        d["verdict"] = "road review · no lead"
        z["sites"][h] = d
        z["approach"][h] = t["crossed"]
    ref = "d6f43f0620e510ee44403274ef58db35bad85b55"
    raw = subprocess.check_output(["git", "show", ref + ":docs/snowrecon_r170.json"])
    assert sha(raw) == "c1a499c0c3d85115d16556c780ef3af5a27a79c4afc6018b1ce176522337819f"
    b = json.loads(raw)
    assert b["_inputs"]["docs/snowrecon_r167_census.json"] == old["scope"]["prior"]
    assert not set(site["lots"]).intersection(read("docs/snowrecon_r167_census.json")["ids"])
    z["scope"] = dict(
        commit=ref,
        sha256=sha(raw),
        baseline=old["scope"]["prior"],
        additional=sorted(site["lots"]),
        run170=b["scope"],
    )
    write(Path("docs/snowrecon_b71_r20.json"), z)


if __name__ == "__main__":
    if "finish" in sys.argv:
        finish()
    else:
        ledger20()
