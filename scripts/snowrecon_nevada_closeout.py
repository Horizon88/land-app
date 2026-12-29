"""Read pinned public summaries. Wider fit radii never change a card."""

import ast
from collections import Counter
import json
from pathlib import Path
import subprocess

if __package__:
    from . import snowrecon_us_gates as us
    from .snowrecon_discretion import decide
else:
    import snowrecon_us_gates as us
    from snowrecon_discretion import decide

OUT = Path(__file__).resolve().parents[1] / "docs/nevada/report.json"
SOURCES = {
    "nevada": "ad63d65854111895c1bc89f53d5c06ae7dbba8b7",
    "carson": "9611508b11dd8a7652cc4531ad684d48f6528022",
    "snake-schell": "4806493623b2230680f38c60ba5a04aafadf0c01",
}


def read(source, path):
    return subprocess.check_output(["git", "show", SOURCES[source] + ":" + path])


def ladder(lat, lon):
    result = []
    for radius in (us.CFG["radius_km"], 80, 100):
        fit = us.floor(lat, lon, radius)
        result.append(
            dict(
                radius_km=radius,
                diagnostic=radius != us.CFG["radius_km"],
                **{k: fit[k] for k in ("n", "r2", "floor_m", "se_m")},
            )
        )
    return dict(lat=lat, lon=lon, fits=result)


def summarize(rows):
    decisions = []
    for row in rows:
        if row["tier"] == "discretion" and any(x is None for x in row["gates"].values()):
            raise ValueError("Unverified discretion")
        # The original Nevada and Carson decks call active capacity private_days.
        tier, binding, evidence = decide(dict(row, active_capacity_days=row["private_days"]), us.CFG)
        decisions.append(dict(snowrecon_id=row["snowrecon_id"], tier=tier, binding_gate=binding, **(evidence or {})))
    return dict(
        tiers=dict(Counter(v["tier"] for v in decisions)),
        published_failures=dict(Counter(v["binding_gate"] for v in rows if v["tier"] == "fail")),
        resort_controls=sum(bool(v.get("resort_control")) for v in rows),
        binding=dict(Counter(v["binding_gate"] for v in decisions if v["binding_gate"])),
        decisions=decisions,
    )


def report():
    windows = {}
    for source, path in (
        ("nevada", "docs/nevada/index.json"),
        ("carson", "docs/snowrecon_us/carson/index.json"),
    ):
        data = json.loads(read(source, path))
        module = ast.parse(read(source, f"scripts/snowrecon_{source}.py"))
        boxes = next(
            ast.literal_eval(a.value)
            for a in module.body
            if isinstance(a, ast.Assign) and getattr(a.targets[0], "id", None) == "WINDOWS"
        )
        for name, (county, (w, s, e, n)) in boxes.items():
            if source == "carson" and county not in ("Washoe", "Douglas", "Carson City"):
                continue
            rows = [r for r in data["rows"] if r["area"].split(" · ")[0] == name]
            windows[name] = dict(
                source=source,
                county=county,
                **ladder((s + n) / 2, (w + e) / 2),
                records=data["screened"][name]["records"],
                **summarize(rows),
            )
    root = "docs/snowrecon_us/snake-schell/"
    zones = json.loads(read("snake-schell", root + "report.json"))["zones"]
    for name, f in json.loads(read("snake-schell", root + "fits.json")).items():
        windows[name] = dict(
            source="snake-schell",
            county="White Pine",
            **ladder(f["lat"], f["lon"]),
            records=zones[name]["screened"],
            **summarize([]),
        )
    for name, row in windows.items():
        if row["source"] == "snake-schell":
            row["stop"] = "No eligible parcel reached the floor minus one standard error."
        elif not row["tiers"]:
            row["stop"] = "No card survived the original terrain and publication filters."
        elif row["resort_controls"]:
            row["stop"] = "Existing Diamond Peak control only."
        elif row["tiers"].get("unverified"):
            row["stop"] = "Insufficient local snow evidence. Remaining cards failed measured gates."
        elif row["tiers"].get("pass"):
            row["stop"] = "Existing terrain pass retained. No additional site verified."
        else:
            row["stop"] = "All published cards failed measured gates."
    return dict(
        sources=SOURCES,
        conclusion="No additional passing site in the screened Ruby, Jarbidge, Independence, Toiyabe or Santa Rosa windows. Missing snow evidence remains unverified.",
        follow_up="docs/snowrecon_us/truckee/evidence.json",
        north_elko="docs/snowrecon_us/truckee/report.json",
        windows=windows,
        diagnostics={"East Humboldt": ladder(40.95, -115.17), "Santa Rosa": ladder(41.68, -117.60)},
    )


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(report(), indent=2, allow_nan=False) + "\n")
