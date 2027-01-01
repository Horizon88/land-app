"""Publish layout decisions without raw parcel attributes."""

import re, hashlib
from collections import Counter
from snowrecon_field97 import D, W, US, read, save, f, controls, sp, Path


def publish():
    rows = read(W / "layouts")
    rows.update(read(W / "measured"))
    assert not any(x["reason"] == "queued" for x in rows.values())
    distances = read(W / "travel")
    land = read(D / "land.json")
    lots = read(D / "lots.json")
    peaks = read(D / "peaks.json")
    excluded = f.gate.EXCLUDED
    blocked = {i for x in controls() for i in x["lots"]} | {
        i for i, v in land.items() if v["land"] == excluded
    }
    blocked.update(
        i
        for i, v in read(f.OUT / "field.json")["checks"].items()
        if v["land"] == excluded
    )
    for folder in [
        "ravalli75",
        "park77",
        "bitterroot80",
        "site87",
        "site93",
        "sweetgrass",
        "gate2-private",
        "pending89",
        "audit82",
        "review84",
        "site91",
    ]:
        for file in sorted((US / folder).glob("*.json")):
            for i in set(re.findall(r"\b\d{17}\b", file.read_text())) & lots.keys():
                lots[i]["previous"] = sorted(
                    set(lots[i]["previous"]) | {str(file.relative_to(US))}
                )
    save(D / "lots.json", lots)
    top = read(W / "top")
    ranks = {x["id"]: i for i, x in enumerate(top, 1)}
    summary = []
    for x in read(D / "blocks.json"):
        x["selection_rank"] = ranks.get(x["id"])
        x["land"] = excluded if blocked.intersection(x["lots"]) else "unresolved"
        x["status"] = (
            "selected"
            if x["selection_rank"]
            else (
                "no verified high cell"
                if not x["cell_verified"]
                else (
                    "no new path"
                    if not x["new_paths"]
                    else (
                        "unresolved group"
                        if not x["group_known"]
                        else (
                            x["fit"]["status"]
                            if x["fit"]["status"] != "qualified"
                            else "outside top 20"
                        )
                    )
                )
            )
        )
        summary.append(x)
    save(D / "blocks.json", sorted(summary, key=lambda x: x["land"] == excluded))
    ordered = {}
    for key, x in sorted(
        rows.items(),
        key=lambda kv: (
            kv[1]["land"] == excluded,
            "measurement" not in kv[1],
            ranks[kv[1]["block"]],
            len(kv[1]["lots"]),
            kv[0],
        ),
    ):
        assert key in distances
        x["travel_km"] = distances[key]
        x["flags"] = {
            i: [k for k in ["built", "high_value", "subdivision_trigger"] if land[i][k]]
            for i in x["lots"]
        }
        x["review"] = dict(
            tenure="unknown",
            deed="unknown",
            easement="unknown",
            winter="unknown",
            availability="unknown",
        )
        if "measurement" in x:
            m = x["measurement"]
            x["under_150_m"] = 150 - m["return_m"]
            x["shape_note"] = (
                "The return is shorter than Sweet Grass by "
                + str(482.558837890625 - m["return_m"])
                + " m. The mapped road gap at the base is "
                + str(m["base_road_m"])
                + " m."
            )
        ordered[key] = x
    save(D / "layouts.json", ordered)
    save(
        D / "near.json",
        dict(
            floor=[x["id"] for x in summary if x["fit"]["status"] == "floor_near_miss"],
            layout_floor=[
                i for i, x in ordered.items() if x["fit"]["status"] == "floor_near_miss"
            ],
            native={
                k: x["measurement"]["gates"]
                for k, x in ordered.items()
                if "measurement" in x
                and (
                    x["reason"]
                    in ("discretion", "near", "discretion_with_steep_review")
                    or abs(x["under_150_m"]) <= 5
                )
            },
        ),
    )
    logs = {}
    for file in [
        US / "sweetgrass-result/sources97.json",
        *sorted(D.glob("*requests.json")),
    ]:
        d = read(file)
        logs[file.name] = dict(
            count=len(d["requests"]),
            reserved=d["reserved"],
            min_free_bytes=min(x["free_bytes"] for x in d["requests"]),
        )
    save(
        D / "summary.json",
        dict(
            union=read(f.OUT / "union.json")["sha256"],
            private=hashlib.sha256(Path(sp.__file__).read_bytes()).hexdigest(),
            shared=hashlib.sha256(Path(f.gate.__file__).read_bytes()).hexdigest(),
            logs=logs,
            controls=controls(),
            lots=len(lots),
            adjacent=len(peaks),
            checked=sum("high_m" in x for x in peaks.values()),
            high=sum(x.get("within_5m", False) for x in peaks.values()),
            blocks=len(summary),
            ranked=sum(
                x["cell_verified"]
                and x["group_known"]
                and x["fit"]["status"] == "qualified"
                and bool(x["new_paths"])
                for x in summary
            ),
            layouts=len(rows),
            reasons=Counter(x["reason"] for x in rows.values()),
            native=sum("measurement" in x for x in rows.values()),
        ),
    )


if __name__ == "__main__":
    publish()
