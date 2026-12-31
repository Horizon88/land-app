"""Join independent field checks. No claims, ranking or publication tier writer."""

from additions72 import additions, load
from joins72 import PAIRS, footprints, transform, sh
from catalog72 import *
from grid import inv
import subprocess


def decision(t, hit=False):
    if hit:
        return "Not a lead — resort or club land"
    if not t:
        return "Pending lidar"
    safe = all(
        t["routes"][s]["clear"] and t["routes"][s]["line"] for s in ("cat", "return")
    )
    failed = {k for k, v in t["gates"].items() if not v["pass"]}
    if safe:
        failed.discard("steep")
    if safe and failed == {"intermediate"} and 0 < 150 - t["return_m"] <= 5:
        return "Discretion only"
    if failed - {"steep"}:
        return "Terrain shortfall"
    return "Hold for verification"


def trigger(row):
    return any(
        [
            row["zone_trigger"],
            row["operator_trigger"],
            *row["reference"].values(),
            *row["irs"].values(),
        ]
    )


def run():
    cards = read(D / "cards.json")
    flags = read(D / "flags.json")["counties"]
    ids = read(OUT / "affiliation.json")["lots"]
    ext = load(D / "extensions.json.gz")
    contacts = read(OUT / "contacts.json")
    out = {}
    ring = load(D / "neighbours.json.gz")
    for c, lots in footprints().items():
        k = PAIRS[c]
        t = cards[k]["terrain"]
        gaps = [
            (
                cards[c + "|" + s]["ski_gap_m"]
                if c + "|" + s in cards
                else ring[c + "|" + next(pid for pid in lots if pid != s)][s][
                    "ski_gap_m"
                ]
            )
            for s in lots
        ]
        hit = min(gaps) <= 5 or any(
            flags[c]["lots"][s]["plat_match"] or (s in ids and trigger(ids[s]))
            for s in lots
        )
        out[k] = dict(
            verdict=decision(t, hit),
            rule10="reject" if hit else "unresolved",
            contacts=len(contacts[c]),
            operating_gap_m=min(gaps),
            outlines={
                s: sh.geometry.mapping(transform(inv, p.simplify(2)))
                for s, p in lots.items()
            },
        )
    follow = {}
    for i, k in {**additions(), **pending()}.items():
        folder = WORK / str(i)
        base = ext[k] if "+" in k else cards[k]
        meta = (
            read(folder / "block.info")
            if (folder / "block.info").exists()
            else base["grid"]
        )
        if i == 19:
            controls = read(OUT / "calibration.json")
            catalog = read(OUT / "state.json")
            assert len(controls) == 2 and all(
                v["accepted"] and not v["missing"] for v in controls.values()
            )
            projects = {a["PATH"] for label in [*controls, k] for a in catalog[label]}
            assert len(projects) == 1 and "central-utah-2018/QL2/DEMs/" in next(
                iter(projects)
            )
            folder = WORK / "state19"
            meta = dict(
                source="UGRC Central Utah 2018 QL2",
                native_missing=meta["missing"],
                **read(folder / "block.info"),
                **read(OUT / "coverage.json")[k]
            )
            assert not meta["missing"]
        t = None
        if not meta["missing"]:
            t = read(folder / "result")
            assert t["fit"] == base["fit"] and not t["missing"]
            for v in t["routes"].values():
                if v["line"]:
                    v["line"] = {
                        a: b
                        for a, b in v["line"].items()
                        if a in ("polyline", "length_m", "vertical_m")
                    }
        follow[k] = dict(
            verdict=decision(t),
            grid=meta,
            fit=base["fit"],
            getting_there_km=base["getting_there_km"],
            terrain=t,
            rule10="unresolved",
        )
    save(OUT / "review.json", dict(pairs=out, follow=follow))
    save(
        OUT / "meter.json",
        dict(
            acquired_bytes=int((WORK / "bytes").read_text()),
            free_before_requests_KiB=list(map(int, (WORK / "df").read_text().split())),
            after_KiB=int(
                subprocess.check_output(["df", "-k", "."]).splitlines()[-1].split()[3]
            ),
        ),
    )


if __name__ == "__main__":
    run()
