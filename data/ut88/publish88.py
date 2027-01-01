"""Publish only anonymous outcomes. Keep comparison evidence out of ranking inputs."""

from measure88 import *
import hashlib
from decimal import Decimal


def last(rows):
    return dict(sorted(rows.items(), key=lambda p: p[1]["land"] == gate.EXCLUDED))


def decision(l, a, detail):
    layers = [
        {
            j: {i: b.get(i, 0) for i in ("width_m", "depth_m")}
            for j, b in detail[key]["boundaries"].items()
        }
        for key in a["parts"]
    ]
    return gate.decision(
        l["inputs"],
        a["fit"],
        native_verified=True,
        lots=layers,
        cat_clear=l["safe"]["cat"],
        descent_clear=l["safe"]["return"],
        land=a["land"],
    )


def publish():
    configure()
    rows, anchors = inventory88()
    flags = read(W / "flags")
    flags["checks"] = last({**base["flags"]["checks"], **flags["checks"]})
    new = read(W / "new")
    selected = read(W / "chosen") + new
    travel = {**read(W / "travel"), **read(W / "new_travel")}
    options = {
        **{k: base["options"][k] for k in read(W / "chosen")},
        **read(W / "options"),
    }
    distances = read(W / "distances")
    detail = {
        k: base["lots"][k]
        for k in sorted({i for k in read(W / "chosen") for i in options[k]["parts"]})
    }
    for k in sorted(screen85.allgeo()):
        f = flags["checks"][k]
        detail[k] = dict(
            read(stem(k)),
            identity=f["identity"],
            target_gap_m=distances[k],
            anchor=k in anchors,
        )
        if f["land"] == gate.EXCLUDED:
            detail[k]["land"] = gate.EXCLUDED
    evidence = read(W / "operating")
    matches = read(W / "cross")
    for k, v in evidence.items():
        detail[k]["operating"] = v
        reason = None
        if v["areas"]["area_m2"] > 0 and v["runs"]["length_m"] > 0:
            reason = f"Mapped operating area {v['areas']['area_m2']} m² with {v['runs']['length_m']} m of operating runs on the lot."
        elif matches.get(k):
            reason = (
                "Entity and full mailing tuple match a parcel crossed by operating runs · "
                + ", ".join(matches[k])
            )
        if reason:
            for a in (detail[k], flags["checks"][k]):
                a.update(land=gate.EXCLUDED, reason=reason)
    flags["checks"] = last(flags["checks"])
    for k, a in options.items():
        reasons = [
            i + " · " + detail[i]["reason"]
            for i in a["parts"]
            if detail[i]["land"] == gate.EXCLUDED
        ]
        if reasons:
            a.update(
                land=gate.EXCLUDED,
                previous=a["status"],
                status=gate.EXCLUDED,
                reason=" ".join(reasons),
            )
        if k not in selected:
            if a["status"] == "qualified":
                a["status"] = (
                    "ownership_unverified"
                    if a["basis"] == "ownership_unverified"
                    else "pending · 15-layout cap"
                )
            continue
        l = read(stem(k).with_suffix(".lidar"))
        if k in base["backup"]:
            a["initial"] = l
            l = read(stem(k).with_suffix(".exact"))
            l["status"] = decision(l, a, detail)
        if reasons:
            l.update(terrain_only=l["status"], status=gate.EXCLUDED)
        if "inputs" in l:
            assert l["status"] == decision(l, a, detail)
        a.update(lidar=l, status=l["status"], travel=travel[k])
    groups = {}
    for name in GROUPS:
        traces = [v for v in rows.values() if v["group"] == name]
        fresh = [v for v in traces if not v["prior"]]
        keys = {k for v in traces for k in v["lots"] if k in anchors}
        blocks = [k for k, v in options.items() if keys.intersection(v["parts"])]
        groups[name] = dict(
            corridors=len(fresh),
            off_public=sum(v["off"] for v in fresh),
            prior=len(traces) - len(fresh),
            anchors=sorted(keys),
            blocks=len(blocks),
            measured=sum("inputs" in options[k].get("lidar", {}) for k in blocks),
        )
    selected.sort(
        key=lambda k: (
            options[k]["land"] == gate.EXCLUDED,
            options[k]["status"] != "steep terrain review",
        )
    )
    excluded = {
        **base["excluded"],
        "Operating runs or matched parcels": [
            k for k, v in detail.items() if v["land"] == gate.EXCLUDED
        ],
    }
    blocked = {
        i
        for ids in excluded.values()
        for key in ids
        for i in key.split("|")[-1].split("+")
    }
    for v in rows.values():
        v["land"] = (
            gate.EXCLUDED
            if any(k.split("|")[-1] in blocked for k in v["lots"])
            else v.get("error")
            or (
                "public endpoint and majority"
                if not v["off"]
                else "parcel review" if v["lots"] else "no mapped parcel intersection"
            )
        )
    m = read(W / "morgan")
    for row in m["layouts"].values():
        row["shortfall_m"] = float(
            Decimal(150) - Decimal(str(row["own"]["vertical_m"]))
        )
    key = "00-0000-2111+00-0000-2129+00-0000-2426"
    high = read("data/ut85/compare.json.gz")["records"][key]
    high.update(
        key=key,
        travel=flagged()[key]["travel"],
        recovery="ownership_unverified",
        land="unknown",
    )
    manual = {
        k: "ownership_unverified"
        for k, v in flags["checks"].items()
        if v["land"] != gate.EXCLUDED
        and v["identity"] == "ownership_unverified"
        and k.split("|")[1] in ["Summit", "Grand", "Wasatch", "Morgan"]
    }
    stats = meter(W)
    before = list(map(int, (W / "before").read_text().split()))
    assert len(before) == stats["checks"] and min(before) >= 6 * 2**20
    stats.update(preflight=len(before), preflight_min_bytes=min(before) * 1024)
    write(
        D / "disk.json",
        dict(
            unit="KiB",
            before=before,
            outer_preflight=list(map(int, (W / "df").read_text().split())),
        ),
    )
    output = dict(
        date=date.today().isoformat(),
        module=base["module"],
        sha256=hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest(),
        meter=stats,
        compare_only=True,
        attention=m["layouts"],
        cross=matches,
        contacts=m["contacts"],
        higher=high,
        manual=manual,
        selected=selected,
        new=new,
        groups=groups,
        traces=last(rows),
        lots=last(detail),
        options=last(options),
        flags=flags,
        backup=read(W / "ladder"),
        near={
            k: v["fit"]
            for k, v in detail.items()
            if v["fit"]["status"] == "floor_near_miss"
        },
        rule7="Owner control, deed limits, land exchanges, easements, winter access and sale status remain unverified.",
        candidates=[],
        claims=[],
        excluded=excluded,
    )
    safe(output)
    write(D / "review.json", output)
    print(groups, stats, Counter(a["status"] for a in options.values()))


if __name__ == "__main__":
    publish()
