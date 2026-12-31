from pathlib import Path
import json
from iron_return import shortfall

D = Path(__file__).parent


def load(name):
    return json.loads((D / (name + ".json")).read_text())


mt = load("montana")
cards = {
    k: [
        "Subdivision field empty in Montana DNRC. Rule 10 unresolved pending plat confirmation, official boundaries and corporate review."
    ]
    for k in mt["layouts"]
    if k != "control"
}
ut = load("iron")
assert all(r["coverage"]["percentage"] == 0 for r in ut["layouts"].values())
values = {v["value"] for v in ut["flags"]["D-0316-0319-0000"]["assessment_rows"]}
assert len(values) == 1
cards["UT-IRON-D-0316-0319-0000"] = [
    f"Ownership and resort affiliation unverified. Parent flagged at ${values.pop():,} assessed value. Both layouts have 0% mapped easement across NCED, UGRC and PAD-US. Deed terms, road rights, winter service and sale unknown."
]
assert all(v == "unresolved" for k, v in mt["layouts"].items() if k != "control")
terrain = json.loads(Path("docs/snowrecon_us/rank-w-mt-ut/UT-IRON-D-0316-0319-0000.json").read_text())["layouts"]
for k, r in ut["layouts"].items():
    travel = r["travel"]
    assert terrain[k]["return_m"] == r["return_m"]
    cards["UT-IRON-D-0316-0319-0000"].extend(
        [
            f"{k} · {r['return_m']} m return"
            + shortfall(r["return_m"], terrain[k]["gates"])
            + f" · mapped road gap {r['crossing']['gap_m']} m.",
            f"Distances in km · strip {travel['strip']}, public {travel['public']}, airline {travel['airline']}, major {travel['major']}, town {travel['town']}, city 50k {travel['city50k']}, city 100k {travel['city100k']}.",
        ]
    )
cards["UT-WEBER-230440009--230440010"] = [
    load("weber")["route"]
    + " · three ownership blocks, not a lead as a single site. Separate block review pending."
]
wa = load("wa")["rows"]
for site in sorted({v["parent"] for v in wa.values()}):
    rows = [v for v in wa.values() if v["parent"] == site]
    cards[site] = [
        f"{len(rows)} extensions · due diligence deferred. "
        + (
            "Each returns 139.5 m, 10.5 m short. Eight also overlap public land by 778.5669425685808 m."
            if site.startswith("PNW-53061")
            else "All await missing 1 m lidar cells. Ownership unverified."
        )
    ]
Path("docs/snowrecon_us/mt-subdiv.json").write_text(
    json.dumps(cards, ensure_ascii=False, separators=(",", ":")) + "\n"
)
