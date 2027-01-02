from sources import *


def retry():
    target = D / "front176.json"
    assert not target.exists()
    v = rows[11]
    src = read(E / "native.json")["grid11"]
    a = dict(
        bbox=",".join(f"{x:.5f}" for x in sh.geometry.shape(v["outline"]).bounds),
        datasets="Digital Elevation Model (DEM) 1 meter",
        max=200,
        outputFormat="JSON",
    )
    out = dict(
        date="2027-01-02",
        catalog=mt.rt.TNM,
        params=a,
        prior=src,
        valid=0,
        missing=src["info"]["missing"],
        status="pending_lidar",
        basis="last verified grid #793",
    )
    save(target, out)
    b = get("Front176", mt.rt.TNM, a)
    if b:
        d = json.loads(b)
        if d.get("total") == len(d.get("items", [])):
            urls = sorted({x["downloadURL"] for x in d["items"]})
            out.update(urls=urls)
            print(urls)
    out["http"] = next(
        x["status"]
        for x in map(json.loads, (D / "disk.jsonl").read_text().splitlines())
        if x.get("kind") == "Front176"
    )
    save(target, out)


if __name__ == "__main__":
    retry()
