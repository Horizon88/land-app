"""Exact footprint replay. No change to the site screen or claim registry."""

from pathlib import Path
from measure68 import TEMP, OUT, D, refit, read, save, RANKS, n
from source68 import eligible
from floors66 import alaska
from publish66 import select
from snowrecon_rank_mt58 import distances
from snowrecon_us_gates import CFG

CARD = Path("docs/snowrecon_us/follow68.json")
SITES = {s["rank"]: s for s in read(OUT / "replay.json")["sites"]}


def verdict(gates, clear):
    if not (clear["cat"] and clear["return"]):
        return "fail"
    misses = [k for k, g in gates.items() if k != "steep" and g["pass"] is not True]
    if not misses:
        return "steep_review" if gates["steep"]["pass"] is False else "pass"
    if len(misses) == 1 and misses[0] in ("floor", "vertical", "intermediate"):
        v = gates[misses[0]]
        if (
            v.get("ski_ac", 1) > 0
            and v["margin"] is not None
            and -CFG["discretion_margin_m"] <= v["margin"] < 0
        ):
            return "discretion"
    return "fail"


def build(r):
    original = read(D / "outcomes.json")[str(r)]
    lots = read(D / f"{r}.json")["lots"]
    travel = read(D / "travel.json")
    rows = {}
    for key, (g, f) in refit(r).items():
        ids = key.split("+")
        assert all(lots[i]["rule10"] == "unresolved" for i in ids)
        item = original[key] if len(ids) <= 3 else read(TEMP / key)
        assert item["fit"] == f
        if f["floor_m"] is None:
            assert item["status"] == "no_R0_floor" and "days" not in item
        else:
            assert not item["missing"] and item["assessment"] == verdict(
                item["gates"], item["clear"]
            )
            if item["assessment"] in ("pass", "steep_review"):
                raise RuntimeError("Hold for cadastral, IRS and operating area checks")
        rows[key] = dict(
            **item,
            centroid=list(g.centroid.coords[0]),
            travel_km=travel[key],
            source="#532" if len(ids) <= 3 else "same 1 m grid, expanded layout",
        )
    best = select(rows)
    outcome = (
        "discretion_only"
        if rows[best]["assessment"] == "discretion"
        else "no_same_owner_recovery"
    )
    return dict(rank=r, best=best, outcome=outcome, layouts=rows)


def source():
    info = read(OUT / "source389.json")
    assert not info["dem"] and all("MT_Statewide_Phase6_D24" in x for x in info["lpc"])
    assert {v["ProjName"] for v in info["tiles"]} == {"POWELL_2019_PowellCo"}
    state, phase = sorted(info["msl"], key=lambda a: a["CollectionStatus"])
    assert (
        state["QualityLevel"] == 2 and state["ProjectName"] == "POWELL_2019_Powellcnty"
    )
    assert (
        phase["ProjectDownload"] is None and phase["CollectionStatus"] == "In Progress"
    )
    controls = read(D.parent / "snowrecon_us_rank_mt61/deerlodge.json")["msl"][
        "projects"
    ]["POWELL"]["controls"]
    assert not eligible("QL2", controls)
    return dict(
        status="no_1m_source (exact)",
        native_tiles=len(info["dem"]),
        native_pixel_check="no tile",
        state_tiles=len(info["tiles"]),
        powell_controls=controls,
        phase6_clouds=len(info["lpc"]),
        phase6="in progress, no downloadable DEM",
        accepted_cells=0,
    )


def build_ak():
    out = {}
    for r, s in SITES.items():
        if s["tab"] != "alaska":
            continue
        f = alaska(s)
        assert f["floor_m"] is None
        out[s["id"]] = dict(
            rank=r,
            n=f["n"],
            r2=f["r2"],
            stations=f["stations"],
            status="AK-0 unverified",
        )
    return out


def cards():
    access = read("docs/snowrecon_access.json")
    out = {}
    for k, v in build_ak().items():
        out[k] = [
            f'Rank {v["rank"]} · AK-0 unverified. {v["n"]} of 37 GHCN stations within 60 km · r² {v["r2"]}, below 0.4. No snow floor or lidar measurement.',
            distances(n.travel(access, k)),
        ]
    for r in RANKS:
        site = read(OUT / f"{r}.json")
        rows = site["layouts"]
        best = rows[site["best"]]
        if r == 356:
            assert all(v["return_m"] == best["return_m"] for v in rows.values())
            line = f'Five-lot follow-up · all {len(rows)} options return {best["return_m"]} m, {abs(best["margin_m"])} m short. Discretion only. Rank 151 touches at a corner on 230110010 and has a different recorded block.'
        if r == 370:
            line = f'Five-lot follow-up · {len(rows)} options. The limiting gate is the 15–25° return. Best {best["return_m"]} m, {abs(best["margin_m"])} m short. No same-owner recovery.'
        if r == 396:
            line = f'Only {site["best"]} retains a floor. Capacity {best["days"]} days. Neither the other single nor the pair qualifies for measurement. No same-owner recovery.'
        out[SITES[r]["id"]] = [line]
    src = source()
    out[SITES[389]["id"]] = [
        f'No qualifying 1 m source · zero USGS DEM tiles. Powell QL2 passed only one of two controls. The second return differed by {src["powell_controls"][1]["delta"]["return_m"]} m. Phase 6 has no published DEM.'
    ]
    return out


if __name__ == "__main__":
    for r in RANKS:
        save(OUT / f"{r}.json", build(r))
    save(OUT / "ladder.json", source())
    save(OUT / "alaska.json", build_ak())
    save(CARD, cards())
