"""Offline report from the one-time retrieval receipts. Never fetch in a build."""

import json, os
from pathlib import Path
import snowrecon_inputs as inp
from snowrecon_r169_fetch import pins, read, UNCAPTURED


def build(root):
    earlier = read(inp.R168)
    prior = {x["file"]: x for x in earlier["rows"]}
    rows = []
    for pin in pins():
        name = pin["url"].split("/")[-1]
        item = prior[name]
        log = read(root / (name[:5] + ".json"))
        assert log["file"] == name and log["status"] == "unavailable"
        assert all(a["http"] == 302 and a["bytes"] == 0 for a in log["attempts"])
        # Preserve the historical gap. A zero-byte body says nothing about
        # whether Content-Length was present in the response.
        (attempt,) = log["attempts"]
        if "location" not in attempt:
            attempt.update(
                location=UNCAPTURED, contentLength=UNCAPTURED, redirectClass="unknown"
            )
        rows.append(
            dict(
                id="R169-" + name[:5],
                town=item["town"],
                pin=pin,
                redirectTarget=attempt["location"],
                liveHa=item["liveHa"],
                corridorHa=item["corridorHa"],
                band=item["band"],
                **log
            )
        )
    return dict(
        rows=rows,
        totalHa=earlier["totalHa"],
        source=earlier["source"],
        scope=dict(
            region="Hokkaido",
            honshu=0,
            lane19Intersection=0,
            reason="No parcel geometry obtained",
        ),
        archiveRequests=sum(len(x["attempts"]) for x in rows),
        redirectsFollowed=0,
        matched=0,
        newPins=0,
        unavailable=len(rows),
        newDEM=0,
        newRoad=0,
        status="unresolved",
        census="blocked",
        terrain="untested",
        discretion="not assessed",
    )


if __name__ == "__main__":
    data = build(Path(os.environ["SNOWRECON_SCRATCH"]))
    Path(inp.R169).write_text(
        json.dumps(inp.stamped(inp.R169, data), ensure_ascii=False, indent=2) + "\n"
    )
