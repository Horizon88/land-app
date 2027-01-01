from queue113 import D, json


def load(key):
    return json.loads((D / (key + ".json")).read_bytes())


def freeze():
    assert load("whisper") == load("../ut112/whisper")
    rows = {}
    for c, n in [("Cache", 20), ("Summit", 24)]:
        rows[c] = dict(
            status="rule10_unresolved_free_sources_exhausted",
            remaining=n,
            rescored=[],
            control="unknown",
            reopen_if=[
                "Free parcel-level operating-area references with complete entity and mailing records",
                "Published development or parent-control exhibit identifying a pair lot",
                "Current signed permit boundary or operator terrain polygon covering the relevant parcel identifiers",
            ],
        )
    rows["Cache"]["reopen_if"].append(
        "Cache or Weber conditional-use exhibit identifying the Whisper Ridge parcel or current leased terrain limits"
    )
    rows["Cache"]["terrain"] = [
        dict(
            source="Cache Planning/Whisper_Ridge/MapServer/0",
            metric="operator_terrain_overlap",
            overlap_m=None,
            reason="legacy planning parcel only",
            measurement=load("whisper"),
        ),
        dict(
            source="OpenSkiMap operating areas, runs and lifts",
            metric="operator_terrain_overlap",
            overlap_m=0,
            reason="trigger only",
            distances=load("../ut112/Cache")["operating"],
        ),
        dict(
            source="Operator map and county packet searches",
            metric="operator_terrain_overlap",
            overlap_m=None,
            reason="no authoritative operating geometry obtained",
        ),
    ]
    return rows


if __name__ == "__main__":
    (D / "freeze.json").write_text(json.dumps(freeze(), indent=2) + "\n")
