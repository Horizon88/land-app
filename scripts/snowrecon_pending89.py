"""Montana inventory reconciliation and fail-closed FSE-19 recovery review."""

from collections import Counter
import subprocess
import fiona
import shapely as sh
from shapely.ops import transform
from snowrecon_review84 import b, idaho, edge, US, ROOT, read, save, us, DATA84, r

OUT = US / "pending89"
SITE = "FSE-19-MT-5C0A3CA49977601A"


def free():
    return 1024 * int(
        subprocess.check_output(["df", "-k", str(ROOT)]).splitlines()[-1].split()[3]
    )


def coverage():
    path = ROOT / ".west/live89/region/screened"
    scanned = read(path) if path.exists() else {}
    old = read(us("gate74/coverage.json"))["windows"]
    audit = read(b.OUT / "windows.json")
    recent = read(DATA84 / "windows.json")
    with fiona.open("zip://" + str(edge.mt.CACHE / "tl_2025_us_county.zip")) as src:
        counties = {
            f.properties["NAME"]: transform(edge.xy, sh.geometry.shape(f.geometry))
            for f in src
            if f.properties["STATEFP"] == "30"
        }
    state = sh.union_all(list(counties.values()))
    sh.prepare(state)
    tree = b.public_edges()
    out = {}
    for x in range(int(state.bounds[0] // 12000), int(state.bounds[2] // 12000) + 1):
        for y in range(
            int(state.bounds[1] // 12000), int(state.bounds[3] // 12000) + 1
        ):
            k = f"{x}_{y}"
            box = sh.box(x * 12000, y * 12000, (x + 1) * 12000, (y + 1) * 12000)
            if not state.intersects(box):
                continue
            if k in old:
                row = dict(status="full scan", source="gate74")
            elif k in audit and k not in recent:
                row = dict(status="full scan", source="audit82")
            elif k in recent and "kept" in recent[k]:
                row = dict(status="full scan", source="review84")
            elif k in recent and "max_terrain_m" in recent[k]:
                row = dict(status="upper-terrain exclusion", source="review84")
            else:
                core = box.intersection(state)
                names = sorted(n for n, g in counties.items() if g.intersects(box))
                gap = core.distance(tree.geometries[tree.nearest(core)])
                border = k in recent
                row = dict(
                    status="pending",
                    source="site87" if border else "prior scope omission",
                    counties=names,
                    mt_core_m2=core.area,
                    pad_usfs_blm_gap_m=gap,
                    reason=(
                        "n50w111 HTTP 404. TNM index and GET checked 2027-01-01."
                        if border
                        else "Awaiting buffered scan."
                    ),
                )
                row["within_5m"] = gap <= 5
                row["missing_buffer_tiles"] = [
                    t
                    for t in edge.terrain_files(
                        transform(edge.ll, box.buffer(3000).envelope)
                    )
                    if not r.source(t).exists()
                ]
                if not border and k in scanned:
                    row.pop("missing_buffer_tiles")
                    row.pop("reason")
                    row.update(status="full scan", **scanned[k])
                if not core.area:
                    row.update(status="outside_scope", reason="No Montana core area")
            out[k] = row
    print(
        len(out),
        Counter(v["status"] for v in out.values()),
        Counter(v["source"] for v in out.values()),
        flush=True,
    )
    assert len(out) == 2787
    save(OUT / "windows.json", out)


if __name__ == "__main__":
    coverage()
