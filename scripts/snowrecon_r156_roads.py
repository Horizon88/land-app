"""Classified distance from each original base, after offline lookup."""

from snowrecon_r156_native import *


def roads(data, online=False):
    rep.DEST = replay.DEST = ROOT / "r156"
    rep.DEST.mkdir(exist_ok=True)
    path.cache_clear()
    manifest = data["pins"]

    def guard():
        guard154()
        if len(list(rep.DEST.glob("16-*"))) >= 200:
            raise RuntimeError("road budget")

    with patch.object(belt, "guard", guard):
        for row in data["rows"].values():
            row["road"] = rep.road(row["line"][0], manifest, online)
    data["newRoads"] = sorted(f.name for f in rep.DEST.glob("16-*"))
    print(
        len(data["newRoads"]),
        Counter(x["road"]["exact"] for x in data["rows"].values()),
    )
    dump(T / "roads", data)


if __name__ == "__main__":
    roads(read(T / "measured"), True)
