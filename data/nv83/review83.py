"""Replay unqueried terminal leaders against local PAD-US fee geometry."""

import gzip, json, hashlib
import subprocess
from pathlib import Path
from collections import defaultdict
from datetime import date
from leaders import read, write, paths, padtrees, local, check, eligible, sh
from check_snowrecon_story import safe
import snowrecon_search_gate2 as gate

OUT = Path("data/nv83")
RANGES = ["Ruby", "Jarbidge", "Independence", "Toiyabe", "Santa Rosa"]


def free():
    n = (
        int(subprocess.check_output(["df", "-k", "."]).splitlines()[-1].split()[3])
        * 1024
    )
    assert n >= 5 * 2**30
    return n


def select(archive):
    used = set()
    for base in ["74d/NV"] + [f"76d/{i}" for i in range(12)]:
        for tile, v in read(f"data/gate{base}-windows.json.gz").items():
            if "-NV-" in tile:
                for p in v.get("probes", []):
                    if p.get("line") and p.get("upper", {}).get("keep"):
                        used.add((tile, p["rank_m"], len(p["line"]["coordinates"])))
    pool = defaultdict(list)
    for r in paths("NV"):
        original = archive[r["ref"]]
        assert all(original[k] == v for k, v in r.items() if k != "line")
        if r["area"] not in RANGES or "lots" in original or r["cited"]:
            continue
        if (r["tile"], r["rank"], len(r["line"].coords)) in used:
            continue
        pool[r["area"]].append(r)
    return {k: sorted(pool[k], key=lambda r: -r["rank"])[:40] for k in RANGES}


def measured_drops(groups):
    # Preserve the source figure without undoing a floating-point multiplication.
    refs = {r["ref"] for batch in groups.values() for r in batch}
    values = {}
    for base in sorted({ref.split(":")[0] for ref in refs}):
        with gzip.open(f"data/gate{base}-paths.jsonl.gz") as fp:
            for number, line in enumerate(fp, 1):
                ref = f"{base}:{number}"
                if ref in refs:
                    values[ref] = json.loads(line)["drop_m"]
    assert values.keys() == refs
    return values


def run():
    disk = [free()]
    prior = read("data/nv78/NV.json.gz")
    archive = prior["leaders"]
    assert sum("lots" in v for v in archive.values()) == 572
    groups = select(archive)
    drops = measured_drops(groups)
    disk.append(free())
    tree = padtrees()[0]
    rows = {}
    for area, batch in groups.items():
        assert len(batch) == 40
        for r in batch:
            line = r.pop("line")
            pad = local(tree, line.envelope.buffer(100).envelope)
            bottom, frac = check(line, pad)
            outside = line.difference(pad).length
            assert not eligible((bottom, frac)), r["ref"]
            r.update(
                bottom_off_public=bottom,
                off_fraction=frac,
                off_m=outside,
                length_m=line.length,
                return_m=drops[r["ref"]],
                reason="Bottom on public fee land and less than half the trace off public land",
            )
        print(
            area,
            max(v["off_fraction"] for v in batch),
            sum(v["off_m"] > 0 for v in batch),
            flush=True,
        )
        rows[area] = dict(
            corridors=len(batch),
            off_public=sum(
                eligible((v["bottom_off_public"], v["off_fraction"])) for v in batch
            ),
            parcels=0,
            blocks=0,
            measured=0,
            traces=batch,
        )
        disk.append(free())
    east = read("data/ut81/east.json")
    gap = read("data/nv78/report.json")["gap"]
    assert east["data"]["footprints"] == gap["footprints"] and not east["data"]["added"]
    east["laz"] = gap["checks"]
    layouts = read("data/gate76d/nevada.json")
    east["layouts"] = {}
    for key in gap["footprints"]:
        row = layouts[key]
        fit = row["fit"]
        assert gate.site_fit(sh.Point(fit["lon"], fit["lat"])) == fit
        east["layouts"][key] = {
            k: row[k] for k in ["fit", "travel", "basis", "land", "lots"]
        }
        east["layouts"][key]["status"] = gap["result"]
    east["rule7"] = (
        "Ownership, title and exchanges, easements, winter rights and sale status unverified."
    )
    east["rule10"] = (
        "Unresolved. Require operating limits, corporate and mailing checks, subdivision, building and value flags before reporting."
    )
    result = dict(
        date=date.today().isoformat(),
        pin=prior["pin"],
        sha256=hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest(),
        discretion_with_steep_review=True,
        ranges=rows,
        near_misses=[],
        candidates=[],
        east=east,
        meter=dict(acquired_bytes=0, df_bytes=disk, minimum_free_bytes=min(disk)),
    )
    safe(result)
    write(OUT / "review.json", result)


if __name__ == "__main__":
    run()
