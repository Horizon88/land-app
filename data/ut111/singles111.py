"""Check the actual three queued historical singles, preserving prior misses."""

from refs111 import *


def singles():
    out = {}
    for key, v in read("data/ut110/population.json").items():
        if not v["status"].startswith("historical single"):
            continue
        _, c, i = key.split("|")
        try:
            sgid = one(s.us72.LIR.replace("Cache", c), "PARCEL_ID", i, "PARCEL_ID")
            record = webref(i) if c == "Weber" else ("", "")
            out[key] = dict(
                status="ownership_unverified",
                sgid=bool(sgid),
                complete=all(record),
                reason="No verified adjoining block in historical source",
                source="SGID LIR"
                + (
                    " and Weber viewer"
                    if c == "Weber"
                    else " and #664 partial Wasatch coverage"
                ),
                prior=v["observations"][-1],
            )
        except Exception as ex:
            out[key] = dict(
                status="ownership_unverified",
                error=error(ex),
                prior=v["observations"][-1],
            )
    return out


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        write(D / "singles.json", singles())
