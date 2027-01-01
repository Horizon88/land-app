from pathlib import Path
import json

D = Path(__file__).parent


def roads(d):
    lines = [
        "# Summit · held (rule 10)",
        "",
        "Every layout uses one 2024 recorded entity. Figures are in metres unless indicated. The road test uses the mapped return end. The closest column considers only returns of at least 150 m starting at or above the layout floor. A dash means none. Terrain review carries no land clearance.",
        "",
        "Lots | Terrain | Road | Return | Closest | Vertical above floor | Days | Over 35° (%) | Longest | Exposure (m²) | Cat and return clear",
        "---|---|---:|---:|---:|---:|---:|---:|---:|---:|---",
    ]
    for k in d["chosen"]:
        r = d["options"][k]
        l = r["lidar"]
        x = l["inputs"]
        lines.append(
            " | ".join(
                map(
                    str,
                    [
                        k.split("|")[-1],
                        r["terrain"],
                        x["road_m"],
                        x["return_15_25_m"],
                        (r["audit"]["closest"] or {}).get("road_m", "—"),
                        x["vert_above_floor_m"],
                        l["gates"]["capacity"]["value"],
                        l["steep_pct"],
                        l["longest_m"],
                        l["exposure"]["avalanche_exposure"]["area_m2"],
                        l["safe"]["cat"] and l["safe"]["return"],
                    ],
                )
            )
        )
    lines += [
        "",
        "CD-729 + CD-738 + CD-739 disconnects after clipping. Corner contacts alone never connect lots.",
        "",
        "## Lot boundaries",
        "",
        "Widths in metres. Zero means no area overlap. Check width and depth separately on each source.",
        "",
        "Lot | PAD-US | SMA | State | Maximum depth | Within 5 m",
        "---|---:|---:|---:|---:|---",
    ]
    for k, v in d["lots"].items():
        b = v["boundaries"]
        lines.append(
            " | ".join(
                map(
                    str,
                    [
                        k.split("|")[-1],
                        *[b[j].get("width_m", 0) for j in ("pad", "sma", "state")],
                        max(a.get("depth_m", 0) for a in b.values()),
                        v["boundary_ok"],
                    ],
                )
            )
        )
    return "\n".join(lines) + "\n"


def gaps(d):
    lines = [
        "# Nevada · 113 residual windows",
        "",
        "Classify the residual area per window, including margins, without summing across windows. Slivers are smaller than one 10 m cell (100 m²). This area test makes no width assumption. A real gap requires parcel geometry before block review. Prior alternate layers have already been subtracted.",
        "",
        "Window | Range | Residual m² | Classification | Alternate layers already checked",
        "---|---|---:|---|---",
    ]
    for q in d["nv"]["windows"]:
        a = q["remaining_m2"]
        if not a:
            continue
        lines.append(
            " | ".join(
                map(
                    str,
                    [
                        q["index"],
                        q["range"],
                        a,
                        "sliver" if a < 100 else "no_open_parcel_geometry",
                        ", ".join(q["sources"]) or "none covering window",
                    ],
                )
            )
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (D / "roads.md").write_text(roads(json.loads((D / "review.json").read_text())))
    (D / "gaps.md").write_text(
        gaps(json.loads((D.parent / "ut97/review.json").read_text()))
    )
