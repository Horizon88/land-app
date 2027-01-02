"""Join separately metered ranges and classify the SGID ID batches with their request extent."""

from run120 import m


def finish():
    d = m.load("disk")
    for name in ["ancillary", "range-meter"]:
        if (m.D / (name + ".json")).exists():
            a = m.load(name)
            d["requests"].extend(a["requests"])
            d["bytes"] += a["bytes"]
    d["requests"].sort(key=lambda r: r["at"])
    for i, r in enumerate(d["requests"]):
        if r["kind"] != "SGID":
            continue
        if isinstance(r["extent"], str):
            r["extent"] = list(map(float, r["extent"].split(",")))
        if r["county"] == "_Dec_31__2025_":
            r.update(kind="county comparison", county="Duchesne")
            continue
        if r["county"] == "Weber":
            continue
        a = m.load(r["county"] + "-extents")[0]
        if r["extent"] == a["extent"]:
            r["kind"] = "SGID index"
            batch = d["requests"][i + 1]
            assert batch["host"] == r["host"] and batch["status"] == 200
            batch.update(
                kind="SGID polygons",
                county=r["county"],
                epsg=32612,
                extent=r["extent"],
                features=a["features"],
            )
    assert sum(v["bytes"] for v in d["requests"]) == d["bytes"] < 2**30
    m.save("disk", d)
    m.save("sgid", [v for v in d["requests"] if v["kind"].startswith("SGID")])
    for name in ["ancillary", "range-meter"]:
        (m.D / (name + ".json")).unlink(missing_ok=True)


if __name__ == "__main__":
    finish()
