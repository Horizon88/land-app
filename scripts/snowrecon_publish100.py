"""Public evidence only, referencing earlier screens by parcel and layout."""

from collections import Counter
import re
from snowrecon_fill100 import s, prev, missing
from snowrecon_sweep100 import f, field, r, D, US, read, save


def publish():
    s.setup("mt")
    rows = read(s.W / "layouts")
    if (s.W / "measured").exists():
        rows.update(read(s.W / "measured"))
    land = read(D / "land.json")
    prior = read(prev / "lots.json")
    old = read(prev / "layouts.json")
    boundary = read(D / "boundary.json")
    citations = {i: set() for i in set(missing) | set(boundary)}
    for file in US.glob("*/*.json"):
        if file.parent == D or "request" in file.name:
            continue
        for i in set(re.findall(r"\b\d{17}\b", file.read_text())) & citations.keys():
            citations[i].add(str(file.relative_to(US)))
    for i, x in boundary.items():
        refs = set(x["previous"]) | citations[i]
        if i in prior:
            refs.update(["corners97/lots.json", *prior[i]["previous"]])
        if any(i in v["lots"] for v in old.values()):
            refs.add("corners97/layouts.json")
        x["previous"] = sorted(refs)
    save(D / "boundary.json", boundary)
    peaks = read(D / "peaks.json")
    for i, x in peaks.items():
        x["previous"] = [
            "corners97/peaks.json",
            "corners97/lots.json",
            *prior[i]["previous"],
        ]
        x["previous"] = sorted(set(x["previous"]) | citations[i])
        x["nf_m"] = prior[i]["nf_m"]
    save(D / "peaks.json", peaks)
    excluded = f.gate.EXCLUDED
    controls = field.controls()
    blocked = {i for x in controls for i in x["lots"]}
    for checks in (
        read(f.OUT / "field.json")["checks"],
        read(prev / "land.json"),
        land,
    ):
        blocked.update(i for i, x in checks.items() if x["land"] == excluded)
    for i, x in land.items():
        if i in blocked:
            x["land"] = excluded
            x["previous_control"] = "site91/field.json#" + i
            assert read(f.OUT / "field.json")["checks"][i]["full_tuple_match"]
    save(D / "land.json", land)
    blocks = read(D / "blocks.json")
    for x in blocks:
        x["land"] = excluded if blocked.intersection(x["lots"]) else "unresolved"
        x["selection"] = (
            "selected"
            if "rank" in x
            else "outside top ten" if x["known"] else "unresolved group"
        )
    save(D / "blocks.json", sorted(blocks, key=lambda x: x["land"] == excluded))
    distances = read(s.W / "travel")
    history = read(US / "site91/field.json")["layouts"]
    gaps = read(US / "site91/gaps.json")["grids"]
    for k, x in rows.items():
        code = s.edge.bid("MT", x["lots"])
        if code in history:
            x["prior"].append("site91/field.json#" + code)
        if code in gaps:
            x["prior"].append("site91/gaps.json#" + code)
        x["prior"] = sorted(set(x["prior"]))
        assert x["reason"] != "queued"
        if blocked.intersection(x["lots"]):
            assert "grid" not in x
            x["land"] = x["reason"] = excluded
        x["travel_km"] = distances[k]
        x["flags"] = {
            i: [
                tag
                for tag in ("built", "high_value", "subdivision_trigger")
                if land[i][tag]
            ]
            for i in x["lots"]
        }
        if "measurement" in x:
            x["under_150_m"] = 150 - x["measurement"]["return_m"]
    ordered = dict(
        sorted(
            rows.items(),
            key=lambda kv: (
                kv[1]["land"] == excluded,
                "measurement" not in kv[1],
                len(kv[1]["lots"]),
                kv[0],
            ),
        )
    )
    save(D / "layouts.json", ordered)
    save(
        D / "near.json",
        dict(
            floor=[
                k for k, x in ordered.items() if x["fit"]["status"] == "floor_near_miss"
            ],
            native={
                k: x["measurement"]["gates"]
                for k, x in ordered.items()
                if "measurement" in x
                and (abs(x["under_150_m"]) <= 5 or "discretion" in x["reason"])
            },
        ),
    )
    for request in r.log["requests"]:
        if "/Elevation/13/" in request["url"]:
            request["source"] = "USGS 1/3 arc-second"
    save(r.LOG, r.log)
    summary = dict(
        coverage=Counter(x["status"] for x in peaks.values()),
        blocks=len(blocks),
        layouts=len(rows),
        reasons=Counter(x["reason"] for x in rows.values()),
        screened=sum("screen" in x for x in rows.values()),
        native_attempts=sum("grid" in x for x in rows.values()),
        native=sum("measurement" in x for x in rows.values()),
        controls=controls[:2],
        benchmark="corners97/layouts.json#40111705101010000+40111707101010000+40111708101010000",
        unknown=[
            "deed terms",
            "winter access",
            "sale status",
            "easements",
            "indirect control",
        ],
    )
    print(summary)
    save(D / "summary.json", summary)


if __name__ == "__main__":
    publish()
