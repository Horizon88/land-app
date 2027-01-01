from lots85 import *
from records import ut, SOURCE


def ring():
    rows, g = inventory()
    keys = set()
    for key in g:
        if not key.startswith("UT|Cache|"):
            continue
        f = lots.stem("UT", key[3:])
        if not f.exists():
            continue
        a = read(f)
        b = a.get("blocks", {})
        i = key.split("|")[-1]
        for e in a["neighbours"]:
            j = e["parcel"]
            if (
                e["county"] == "Cache"
                and e["connected"]
                and b.get(i, {}).get("block")
                and b.get(j, {}).get("block") == b[i]["block"]
            ):
                keys.add(j)
    used = prior()
    keys = sorted(
        k
        for k in keys
        if "UT|Cache|" + k not in g
        and "UT|Cache|" + k not in used
        and k not in exclude("UT")
    )
    print(keys, flush=True)
    if keys:
        data = edges.query(
            "Cache",
            where=ut.clause(keys),
            outFields="PARCEL_ID",
            outSR=32612,
            returnGeometry="true",
            geometryPrecision=4,
        )
        extras = {
            "UT|Cache|"
            + f["attributes"]["PARCEL_ID"]: sh.make_valid(geometry(f["geometry"]))
            for f in data["features"]
        }
        assert len(extras) == len(keys)
        write(W / "extras", {k: p.wkb_hex for k, p in extras.items()})
        checks(extras)


if __name__ == "__main__":
    ring()


def weber():
    flags = read(W / "flags")["checks"]
    anchors = inventory()[1]
    ids = {
        j
        for k in anchors
        if k.startswith("UT|Weber|")
        for j in flags[k]["same"]
        if "UT|Weber|" + j not in anchors
    }
    ids = sorted(
        j for j in ids if j not in exclude("UT") and "UT|Weber|" + j not in prior()
    )
    if not ids:
        return
    d = edges.query(
        "Weber",
        where=ut.clause(ids),
        outFields="PARCEL_ID",
        outSR=32612,
        returnGeometry="true",
        geometryPrecision=4,
    )
    extras = {
        "UT|Weber|"
        + f["attributes"]["PARCEL_ID"]: sh.make_valid(geometry(f["geometry"]))
        for f in d["features"]
    }
    assert len(extras) == len(ids)
    checks(extras)
    write(
        W / "extras",
        {**read(W / "extras"), **{k: p.wkb_hex for k, p in extras.items()}},
    )
