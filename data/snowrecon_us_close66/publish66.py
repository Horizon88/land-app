"""Display-only annotations. All route decisions belong to exact lot sets."""

from floors66 import read, save, SITES, D
from pathlib import Path
from snowrecon_rank_mt58 import distances
import snowrecon_neighbour_evidence as n
import os

CARD = Path("docs/snowrecon_us/close66.json")
ORDER = [370, 396, 356, 389]


def summarize():
    work = Path(os.environ["SG_WORK"])
    out = {}
    for rank in ORDER:
        d = read(D / f"{rank}.json")
        for k, v in d["layouts"].items():
            if v["status"] == "no_R0_floor":
                continue
            if rank == 389:
                v["status"] = "pending_lidar"
                continue
            if k.count("+") >= 3:
                v["status"] = "reserve (4–5 lots)"
                continue
            result = read(work / f"compare{rank}" / k)
            assert v["fit"] == result["fit"]
            routes = result.pop("routes")
            result["clear"] = {j: a["clear"] for j, a in routes.items()}
            v.update(result)
        out[str(rank)] = d["layouts"]
    save(D / "outcomes.json", out)
    handoff = []
    for rank, rows in out.items():
        parent = read(D / f"{rank}.json")["roots"]
        for key, v in rows.items():
            added = sorted(set(key.split("+")) - set(parent))
            if added and v.get("assessment") in ("discretion", "pass", "steep_review"):
                handoff.append(
                    dict(
                        rank=int(rank),
                        layout=key,
                        added=added,
                        reason=v["assessment"],
                        travel=read(D / "travel.json")[key],
                        pending="Title, winter service, sale, legal access and resort affiliation unresolved",
                    )
                )
    save(D / "handoff.json", handoff)


def select(rows):
    def order(k):
        v = rows[k]
        return (
            {"pass": 0, "steep_review": 0, "discretion": 1, "fail": 2}[v["assessment"]],
            -v["return_m"],
            k.count("+"),
            -v["days"],
            k,
        )

    return min(
        (k for k, v in rows.items() if v["status"] == "measured"),
        key=order,
        default=None,
    )


def text_for(v):
    exposure = v["exposure"]["avalanche_exposure"]
    return f'Return {v["return_m"]} m · capacity {v["days"]} days · road gap {v["road_m"]} m. Above 35° {v["steep_pct"]}% · longest stretch {v["steep_max_run_m"]} m · avalanche exposure above return {exposure["area_m2"]} m².'


def render():
    fits = read(D / "fits.json")
    outcomes = read(D / "outcomes.json")
    travel = read(D / "travel.json")
    access = read("docs/snowrecon_access.json")
    flags = read(D / "flags.json")
    mapped = read(D / "maps.json")["results"]
    lines = {}
    for rank, s in SITES.items():
        k = s["id"]
        f = fits[k]
        floor = f["floor_m"]
        fit = "No R0 floor" if floor is None else f"R0 floor {floor} m"
        result = lines[k] = [
            f'Rank {rank} · {fit} at the ranked point. {f["n"]} GHCN stations within 60 km · r² {f["r2"]}.'
        ]
        if rank == 350:
            result.append(
                "AK-0 unverified · terrain context only. The fit falls below 0.4."
            )
        if rank in (338, 357, 349, 365, 356, 370, 396, 389):
            d = read(D / f"{rank}.json")
            ids = d["roots"]
            nearest = min(mapped[str(rank)][i]["nearest_m"] for i in ids)
            note = (
                "No Yellowstone Club, operating parcel or IRS match."
                if rank not in (349, 365, 356)
                else (
                    "Owner not checked."
                    if rank != 356
                    else "No match to the 77 Weber references."
                )
            )
            result.append(
                f"Resort or club unresolved · {note} Nearest mapped operating footprint {nearest} m. Distance cannot clear a boundary."
            )
            for field, label in [
                ("built_flag", "Building indicator"),
                ("high_value", "High assessed value"),
            ]:
                warnings = [i for i in ids if flags[str(rank)][i].get(field) is True]
                if warnings:
                    result.append(label + " · " + ", ".join(warnings) + ".")
        if rank in ORDER:
            rows = outcomes[str(rank)]
            best = select(rows)
            if rank == 389:
                result.append(
                    "Five lots split across three blocks. All 102 connected subsets await 1 m lidar. No USGS 1 m DEM tile returned."
                )
            else:
                v = rows[best]
                if rank == 370:
                    result.append(
                        f'MT-U19 · all 19 layouts miss. Best return is {abs(v["margin_m"])} m short, beyond 5 m discretion. The pair keeps that return with the fewest lots.'
                    )
                if rank == 396:
                    pair = rows["+".join(ids)]["fit"]
                    result.append(
                        f'MT-U08 · the pair has no floor at its own centroid ({pair["n"]} stations, r² {pair["r2"]}). The single has {v["vertical_m"]} m above the floor and fails capacity.'
                    )
                if rank == 356:
                    result.append(
                        f'Discretion only · all 17 returns fall {abs(v["margin_m"])} m short. Different recorded block from rank 151 (#515). No lead decision.'
                    )
                result.append(best + " · " + text_for(v))
                result.append(distances(travel[best]))
            for i, a in d["lots"].items():
                if a["reason"] == "boundary review":
                    widths = ", ".join(
                        f'{name} {v["width_m"]} m' for name, v in a["layers"].items()
                    )
                    result.append(
                        f"Boundary review · {i} held out. Overlap widths · {widths}."
                    )
            result.append(
                "Legal crossing, winter service, deed restrictions and sale status unknown."
            )
        if rank not in ORDER or rank == 389:
            result.append(distances(n.travel(access, k)))
    for k in read(D.parent / "snowrecon_us_ak64/floors.json")["sites"]:
        lines[k] = [
            "AK-0 unverified · none of the ten block centroids qualifies. Recheck when a US-hosted runner can reach AWDB for the 51 matched stations. Actions billing is pending."
        ]
    return lines


if __name__ == "__main__":
    summarize()
    save(CARD, render())
