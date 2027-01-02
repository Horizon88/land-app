from group120 import *


def retry():
    groups = m.load("groups")
    shapes = grid.load(m.W / "polygons.gz")
    for g in groups:
        for r in g["layouts"]:
            if r["status"].startswith("pending proxy"):
                p = sh.from_wkb(shapes[r["key"]])
                try:
                    with local():
                        r.update(fill(p), status="estimate")
                except Exception as ex:
                    r["status"] = "pending proxy " + type(ex).__name__
                print(r["key"], r["status"], r.get("r_p90_m"), flush=True)
    m.save("groups", groups)


if __name__ == "__main__":
    with live():
        retry()
