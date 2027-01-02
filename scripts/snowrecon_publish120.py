"""US peak evidence and exact viewer aliases. No changes to rank or tiers."""

from pathlib import Path

from snowrecon_cells120 import us
from snowrecon_rule120 import summary
from snowrecon_sources120 import W, mtids, read, save, utlots

D = Path("docs/snowrecon_us/peaks120")


def references(i):
    targets = read("docs/dossiers/targets.json")["parcels"]
    keys = {
        1: "43N07E010200+44N07E350200+44N07E360200",
        2: "RP46N01E044800+RP46N01E051800",
        3: "RP38N14E270010A",
        5: "6510019",
        6: "19820210000500",
        7: "19820210000500+19821140000800",
        19: "3022109001",
    }
    keys.update({j: "+".join(ids) for j, ids in mtids().items()})
    keys.update(utlots())
    refs = [targets["PK118-" + str(i)]]
    if i in keys:
        for key in {keys[i], keys[i].split("|")[-1]}:
            if key in targets:
                refs.append(targets[key])
    if 10 <= i <= 18:
        refs.append(["dossier-us-idwa111", "D-us-idwa111-" + str(i - 9)])
    if i in [8, 22]:
        name = {8: "mt96", 22: "mt-43159405-163"}[i]
        refs.append(
            [
                "dossier-us-" + name,
                "D-us-"
                + name
                + "-"
                + read("docs/dossiers/us-" + name + ".json")[0]["id"],
            ]
        )
    if i in [9, 22, 41]:
        refs.append(
            [
                "owner-blocks",
                {
                    9: "MT-4794AFC2C63919B1",
                    22: "MB-43159405101010000-43169529101010000-43169532101010000",
                    41: "MB-25033610101010000-25033611101010000-25033614101010000",
                }[i],
            ]
        )
    return sorted({tuple(r) for r in refs})


def photo_status(photos, outcomes):
    if photos:
        return "photo_link"
    return (
        "no_public_photo_found"
        if all(
            outcomes.get(k) == "no verified match"
            for k in ("commons", "summitpost", "peakbagger", "flickr", "nps", "agency")
        )
        else "unknown"
    )


def results(n, logs):
    evidence = {}
    for source in ("commons", "summitpost", "peakbagger", "flickr", "nps", "agency"):
        key = source + "-" + n["gnis"]
        log = logs.get(key)
        if not log:
            evidence[source] = "unknown · no completed search"
        elif log["code"] != 200 or not (W / key).exists():
            evidence[source] = "unknown · " + str(log["code"])
        else:
            d = read(W / key)
            if source == "commons" and "error" in d:
                evidence[source] = "unknown · service error"
            elif source == "nps":
                evidence[source] = "unknown · index only"
            else:
                evidence[source] = "no verified match"
    return evidence


def build():
    import json

    logs = read(W / "log") + (read(W / "demlog") if (W / "demlog").exists() else [])
    if (W / "browser").exists():
        logs.extend(
            json.loads(line)
            for line in (W / "browser").read_text().splitlines()
            if line.startswith("{")
        )
    index = {r["key"]: r for r in logs}
    old = us("peaks118/peaks")
    heights = {v["nearest"]["gnis"]: v["nearest"]["elevation_m"] for v in old}
    image = read(W / "elk")["query"]["pages"]["23442550"]["imageinfo"][0]
    assert image["extmetadata"]["LicenseShortName"]["value"] == "CC BY 2.0"
    rows = read(W / "selected")
    rule = summary()
    plots = {}
    audit = {}
    aliases = {}
    for i, prior in enumerate(old, 1):
        row = rows[str(i)]
        n = row["peak"]
        assoc = n["association"]
        n["elevation_m"] = heights.get(n["gnis"], n["profile"]["ground_m"])
        n["elevation_source"] = (
            "USGS EPQS" if n["gnis"] in heights else n["profile"]["source"]
        )
        photos = []
        evidence = results(n, index)
        if n["gnis"] == "1588237":
            photos = [dict(prior["photos"][0], thumbnail=image["thumburl"])]
            evidence["commons"] = "verified source page 23442550"
        reason = {
            "possible": "Higher named point with a clear sampled terrain line. Actual visibility is unknown.",
            "coincident": "GNIS point within 30 m. Elevation differences near the summit may reflect grid resolution.",
            "unresolved": "Closest named point only. The terrain check did not establish an uphill view.",
        }[assoc]
        if i == 41:
            reason += " Yellowstone Club pick excluded from leads."
        if i == 9:
            row["rule10"] = "Sweet Grass resort and club affiliation unresolved."
        row.update(
            label=prior["label"],
            record=prior["id"],
            basis=(
                "3DEP 10 m screen"
                if row["origin"]["source"].startswith("dem")
                else (
                    "Terrarium z12 screen"
                    if row["origin"]["source"].startswith("t-")
                    else row["origin"]["source"]
                )
            ),
            reason=reason,
            association=assoc,
            excluded=i == 41,
            inventory="picked" if i in (9, 41) else "reported",
            evidence="snowrecon_us_picks"
            if i in (9, 41)
            else ("provenance115" if i <= 21 else prior["source"]),
            photos=photos,
            search=evidence,
            status=photo_status(photos, evidence),
            viewer=references(i),
        )
        pid = next(r[1] for r in row["viewer"] if r[0] == "dossier-us-peaks118")
        audit[pid] = {"origin": row["origin"], "alternatives": row.pop("alternatives")}
        plots[pid] = row
        for tab, key in row["viewer"]:
            if key != pid:
                assert key not in aliases
                aliases[key] = pid
    save(D / "peaks.json", {"plots": plots, "aliases": aliases})
    save(D / "summits.json", audit)
    save(D / "checks.json", {"sites": rule, "permit_sources": read(W / "usfs")[:3]})
    save(D / "requests.json", sorted(logs, key=lambda r: r["epoch"]))
    if (W / "oregon").exists():
        save(D / "oregon.json", read(W / "oregon"))


if __name__ == "__main__":
    build()
