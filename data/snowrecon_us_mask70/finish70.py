from surface70 import *
from acquire70 import AK, SERVICE
from snowrecon_ak_kenai import ROAD
import fiona, subprocess


def finish():
    rules = read(D / "rule10.json")
    owners = read(D / "kenai.json")
    for s, code in [("AK", 3338), ("NV", 32611)]:
        path = (
            W / "roads.zip"
            if s == "AK"
            else Path.home() / ".cache/snowrecon/us/tl_2025_32007_roads.zip"
        )
        if not path.exists() and s == "AK":
            path.write_bytes(get(ROAD).content)
        xy = project(4326, code)
        with fiona.open("zip://" + str(path.resolve())) as ds:
            tree = sh.STRtree(
                [
                    transform(xy, sh.geometry.shape(f.geometry))
                    for f in ds
                    if f.properties["MTFCC"]
                    in ("S1100", "S1200", "S1400", "S1500", "S1640")
                ]
            )
        measures = {}
        for k, v in read(W / (s + "-blocks"))["lots"].items():
            p = sh.geometry.shape(v)
            measures[k] = p.distance(tree.geometries[tree.nearest(p)])
        rows = read(D / (s + "-final.json"))
        for r in rows:
            k = r["parcel"]
            if s == "AK" and k in owners:
                r.update(
                    owner="private",
                    block=owners[k]["block"],
                    basis=(
                        "recorded block"
                        if owners[k]["block"]
                        else "ownership_unverified"
                    ),
                )
        save(D / (s + "-final.json"), rows)
        t = read(D / (s + "-triage.json"))
        for key, r in t.items():
            ids = key.split("+")
            r.update(
                road_m=min(measures[i] for i in ids),
                rule10=next(
                    (
                        rules[s]["lots"][i]["rule10"]
                        for i in ids
                        if rules[s]["lots"][i]["rule10"] != "unresolved"
                    ),
                    "unresolved",
                ),
                status="AK-0 unverified" if s == "AK" else "triage only",
            )
        save(D / (s + "-triage.json"), t)
    df = list(map(int, (W / "df").read_text().split()))
    save(
        D / "run.json",
        dict(
            bytes_received=int((W / "bytes").read_text()),
            limit=2**31,
            df_free_KiB=df,
            after_KiB=int(
                subprocess.check_output(["df", "-k", "."]).splitlines()[-1].split()[3]
            ),
            sources=dict(
                NV=SERVICE,
                NV_surface=SMA,
                AK_surface=AK["sma"],
                DEM=IMAGE,
                **{k: AK[k]["url"] for k in B}
            ),
        ),
    )


if __name__ == "__main__":
    finish()
