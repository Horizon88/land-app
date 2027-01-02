"""Retry unavailable metadata once, preserving the original failure record."""

from run120 import m, requests, metered
from zipfile import ZipFile


def run():
    for code in ["49047", "49009"]:
        name = "tl_2025_" + code + "_roads.zip"
        try:
            r = requests.get(
                "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + name
            )
            assert r.content.startswith(b"PK")
            (m.W / name).write_bytes(r.content)
            with ZipFile(m.W / name) as z:
                assert z.testzip() is None
            print(code, len(r.content), flush=True)
        except Exception as e:
            print(code, type(e).__name__, flush=True)
    cat = m.load("uintas-catalog")
    item = cat["U01-1"]
    if item.get("error"):
        try:
            d = requests.get(
                "https://tnmaccess.nationalmap.gov/api/v1/products",
                params=dict(
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    bbox=",".join(map(str, item["bounds"])),
                    max=100,
                    outputFormat="JSON",
                ),
            ).json()
            assert d["total"] == len(d["items"])
            for v in cat.values():
                if v.get("error"):
                    v.update(
                        source="TNM combined extent retry",
                        tnm=[
                            dict(
                                url=i["downloadURL"],
                                valid_cells=i.get("validCellCount"),
                            )
                            for i in d["items"]
                        ],
                    )
            m.save("uintas-catalog", cat)
            print("catalog", d["total"])
        except Exception as e:
            print(type(e).__name__)


if __name__ == "__main__":
    with metered():
        run()


def verify_partial(key):
    cat = m.load("uintas-catalog")
    q = cat[key]
    try:
        d = requests.get(
            "https://tnmaccess.nationalmap.gov/api/v1/products",
            params=dict(
                datasets="Digital Elevation Model (DEM) 1 meter",
                bbox=",".join(map(str, q["bounds"])),
                max=100,
                outputFormat="JSON",
            ),
        ).json()
        assert d["total"] == len(d["items"])
        q["checked"] = len(d["items"])
        for row in d["items"]:
            if not any(v["url"] == row["downloadURL"] for v in q["tnm"]):
                q["tnm"].append(
                    dict(url=row["downloadURL"], valid_cells=row.get("validCellCount"))
                )
    except Exception as ex:
        q["error"] = type(ex).__name__
    m.save("uintas-catalog", cat)
    print(key, q.get("checked"), len(q["tnm"]))
