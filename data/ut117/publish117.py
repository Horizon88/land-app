from table117 import *
from report117 import finish, build, report, BASE, freeze


def publish():
    old = exclusions()
    rows = get117("corners")
    for r in rows:
        if r["anchor"] in old:
            assert not r["layouts"]
            r["status"] = "prior or excluded ID"
        if r["layouts"] and "extension_ring" not in r:
            r["extension_status"] = "queued · disk pause"
    save117("forest-pace", read(W / "pace")[len(get117("pace")) :])
    if not (D / "fields.json").exists():
        save117("fields", {"status": "queued · disk pause"})
    results = get117("measured")
    for v in results.values():
        if v["status"] == "pending native · RuntimeError" and (W / "stop").exists():
            v["status"] = "queued · 6 GiB disk pause, incomplete local ranges"
    save117("measured", results)
    for r in rows:
        for v in r["layouts"]:
            if v.get("key") in results:
                v["status"] = results[v["key"]]["status"]
    save117("corners", rows)
    (D / "forest.md").write_text(table())
    save117("freeze", freeze())
    for ext, text in build().items():
        (report.DOC / (BASE + "." + ext)).write_text(text)


if __name__ == "__main__":
    publish()
    if "finish" in sys.argv:
        finish()
