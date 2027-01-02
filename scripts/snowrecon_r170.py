"""Assemble Run 170's no-coverage outcome offline. Stop if any source opens."""

from pathlib import Path
import hashlib, json, os, subprocess
import snowrecon_inputs as inp
from snowrecon_r170_sources import pins, read, DISTRICTS

LANE = "7df7e315e241d3dc9d3ec69ff7eeac86fb78f93d"
CENSUS = "docs/snowrecon_r167_census.json"


def held():
    old = read(inp.HOK_B71_R4_CENSUS)["towns"]
    table = read(inp.DOYU_TABLE)["districts"]
    rows = []
    for code, v in read(CENSUS)["towns"].items():
        if v["status"] != "道有林 hold":
            continue
        town = v["town"]
        ((name, district),) = [
            (name, "199%d00" % d["code"])
            for name, d in table.items()
            if any(x["name"] == town for x in d["municipalities"])
        ]
        count = old[code]["counts"]["道有林 hold"]
        assert count == v["whole"] - v["outside"] and district in DISTRICTS
        rows.append(
            dict(
                code=code,
                town=town,
                district=district,
                region=name,
                held=count,
                released=0,
                areaOverlap=None,
            )
        )
    assert len(rows) == 16
    return sorted(rows, key=lambda x: (x["district"], x["code"]))


def build(root):
    earlier = read(inp.R168)
    prior = {x["file"]: x for x in earlier["rows"]}
    rows = []
    for pin in pins():
        name = pin["url"].split("/")[-1]
        key = name[:5]
        item = prior[name]
        archive = read(root / f"archive{key}.json")
        catalogue = read(root / f"catalogue{key}.json")
        assert (
            archive["http"] == 302
            and archive["redirectClass"] == "different host"
            and catalogue["http"] == 503
        )
        rows.append(
            dict(
                id="R170-" + key,
                file=name,
                town=item["town"],
                band=item["band"],
                pin=pin,
                archive=archive,
                catalogue=catalogue,
                status="unavailable",
                reason="Different host, no direct ZIP identified. Catalogue service unavailable.",
                liveHa=item["liveHa"],
                corridorHa=item["corridorHa"],
            )
        )
    page = read(root / "pageDOP.json")
    districts = {k: read(root / f"district{k}.json") for k in DISTRICTS}
    assert page["http"] == 503 and all(
        x.get("error") == "gaierror" for x in districts.values()
    )
    towns = held()
    raw = subprocess.check_output(
        ["git", "show", LANE + ":docs/snowrecon_b71_r19.json"]
    )
    scope = json.loads(raw)["scope"]
    assert scope["intersection"] == scope["newLots169"] == 0
    return dict(
        rows=rows,
        source=earlier["source"],
        totalHa=earlier["totalHa"],
        forest=dict(
            page=page,
            districts=districts,
            towns=towns,
            held=sum(x["held"] for x in towns),
            released=0,
            reason="No complete official polygon coverage. Overlap unknown.",
        ),
        scope=dict(
            region="Hokkaido",
            lane19=LANE,
            sha256=hashlib.sha256(raw).hexdigest(),
            honshuReference=scope["lots"],
            intersection=0,
            newGeometry=0,
        ),
        redirectsFollowed=0,
        archiveChecks=len(rows),
        archiveDownloads=0,
        catalogueReads=len(rows),
        forestRequests=1 + len(districts),
        newDEM=0,
        newRoad=0,
        status="unresolved",
        census="blocked",
        terrain="untested",
        discretion="not assessed",
    )


if __name__ == "__main__":
    data = build(Path(os.environ["SNOWRECON_SCRATCH"]))
    Path(inp.R170).write_text(
        json.dumps(inp.stamped(inp.R170, data), ensure_ascii=False, indent=2) + "\n"
    )
