from native76 import *


def retry():
    w = setup(2)
    intersect.WORK = lots.WORK = native.WORK = lidar.W = w
    results = read(D / "2-native.json")
    rows = read(D / "2-lots.json.gz")
    for key, r in results.items():
        if r.get("error") != "HTTP 504":
            continue
        _, k = key.split("|", 1)
        f = lots.stem("UT", k).with_suffix(".lidar")
        f.rename(f.with_suffix(".first"))
        native.run([k])
        x = read(f)
        x["first_error"] = r["error"]
        results[key] = x
        rows[key]["result"] = x["status"]
    save(D / "2-native.json", results)
    win.dump(D / "2-lots.json.gz", rows)


if __name__ == "__main__":
    retry()
