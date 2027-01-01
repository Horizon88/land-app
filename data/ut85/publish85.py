from native85 import *
from check_snowrecon_story import safe
from summary76 import meter
from datetime import date
import hashlib


def publish():
    rows, anchors = inventory()
    geo = allgeo()
    flags = read(W / "flags")
    flags["pending"] = {
        "Summit": "pending_retry (www.summitcountyutah.gov HTTP 404)",
        "Grand": "ownership_unverified (no comparable source)",
    }
    options = read(W / "options")
    travel = read(W / "travel")
    selected = read(W / "chosen")
    distances = read(W / "distances")
    detail = {}
    for k in geo:
        r = read(stem(k))
        r.update(
            identity=flags["checks"][k]["identity"],
            target_gap_m=distances[k],
            anchor=k in anchors,
        )
        detail[k] = r
    groups = {}
    for group in GROUPS:
        allrows = [v for v in rows.values() if v["group"] == group]
        subset = [v for v in allrows if not v["prior"]]
        keys = {i for v in allrows for i in v.get("lots", []) if i in anchors}
        blocks = [k for k, v in options.items() if keys.intersection(v["parts"])]
        groups[group] = dict(
            corridors=len(subset),
            off_public=sum(v["off"] for v in subset),
            prior=len(allrows) - len(subset),
            lookups=sum(v["off"] for v in allrows),
            anchors=sorted(keys),
            blocks=len(blocks),
            measured=sum(
                k in selected and "inputs" in read(stem(k).with_suffix(".lidar"))
                for k in blocks
            ),
        )
    for k, a in options.items():
        if k not in selected:
            if a["status"] == "qualified":
                a["status"] = "pending · 15-layout cap"
            continue
        result = read(stem(k).with_suffix(".lidar"))
        a.update(lidar=result, status=result["status"], travel=travel[k])
        if "inputs" in result:
            layers = [
                {
                    j: dict(width_m=v.get("width_m", 0), depth_m=v.get("depth_m", 0))
                    for j, v in detail[i]["boundaries"].items()
                }
                for i in a["parts"]
            ]
            assert a["status"] == gate.decision(
                result["inputs"],
                a["fit"],
                native_verified=True,
                lots=layers,
                cat_clear=result["safe"]["cat"],
                descent_clear=result["safe"]["return"],
                land=a["land"],
            )
    revised = read(D / "compare.json.gz")
    legacy = {
        k: v["fit"]
        for k, v in read("data/gate74d/ranks.json").items()
        if k.startswith("UT-WASATCH-") and v["fit"]["status"] == "floor_near_miss"
    }
    excluded = {
        **revised["excluded"],
        "confirmed comparison": [
            k for k, v in flags["checks"].items() if v["land"] == gate.EXCLUDED
        ],
    }
    blocked = {i.split("|")[-1] for ids in excluded.values() for i in ids}
    for r in rows.values():
        if any(i.split("|")[-1] in blocked for i in r.get("lots", [])):
            r["land"] = gate.EXCLUDED
        elif any(i.startswith("UT|Summit|") for i in r.get("lots", [])):
            r["land"] = flags["pending"]["Summit"]
        elif not r["off"]:
            r["land"] = "public endpoint and majority"
        elif not r.get("lots"):
            r.setdefault("land", "no mapped parcel intersection")
        else:
            r["land"] = "parcel review"
    rows = dict(sorted(rows.items(), key=lambda p: p[1]["land"] == gate.EXCLUDED))
    flags["checks"] = dict(
        sorted(flags["checks"].items(), key=lambda p: p[1]["land"] == gate.EXCLUDED)
    )
    audit_rows = flagged()
    output = dict(
        date=date.today().isoformat(),
        module="0105f9648868dce15ed3caf315d675a05dd22e5d",
        sha256=hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest(),
        discretion_with_steep_review=True,
        meter=meter(W),
        counts=revised["counts"],
        attention={
            k: dict(revised["records"][k], travel=audit_rows[k]["travel"],
                    land=audit_rows[k].get("land") or "unknown")
            for k in revised["attention"]
        },
        groups=groups,
        traces=rows,
        flags=flags,
        lots=detail,
        options=options,
        selected=selected,
        backup=read(W / "backup"),
        near={
            **legacy,
            **{
                k: v["fit"]
                for k, v in detail.items()
                if v["fit"]["status"] == "floor_near_miss"
            },
        },
        rule7="Verify owner class and control, title, exchanges, minerals, mapped easements, winter rights and dated sale evidence before reporting.",
        candidates=[],
        claims=[],
        excluded=excluded,
    )
    safe(output)
    safe(revised)
    write(D / "review.json", output)
    print(groups, output["meter"], Counter(a["status"] for a in options.values()))


if __name__ == "__main__":
    publish()
