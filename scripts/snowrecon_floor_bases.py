"""Recover the actual floor sample cells from pinned XML and DEM1A replays."""
from collections import Counter
import json

import snowrecon_batch as b
import snowrecon_bst as bst
import snowrecon_components as c
import snowrecon_inputs as inputs
import snowrecon_tbar_decision as lift

# Reserved identifiers from the Run 86 book, checked against each whole-lot fingerprint.
ID_REV = "66fdd1db7e1ac95aaf1446bd55960331e0cd6fe0"
ID_BOOK = {
    "HB-031": "f2a884e29062fec45bb3514ed5eb05670a7ce8427c06b59ca250ce9a1b7ac495",
    "HB-032": "4cd0689158d6a1986d8305dee288655dffced79896346f7d10b93e4ff2418cbf",
    "HB-033": "749275eb35619535b982795da581fcab488802003f65ecfc2df21d3ec5be1929",
    "HB-034": "9f750e063224cc6eb872bffc3ae4405f9ba8bc6515fc79f67c944a959b63ae8b"
}


def rebuild():
    history = [r for r in inputs.cached_payload(inputs.RETURN_SCALE)["history"] if r["stop"] == "floor"]
    found = {}
    def save(key, row, details):
        m = details["metrics"]
        if m["dem1a_sha256"] != row["dem"] or m["coverage_ratio"] != 1:
            raise ValueError("changed terrain " + key)
        code = b.climate.mesh_code(*details["low"][::-1])
        found[key] = dict(cell=code, dem=row["dem"])
        print(key, code, flush=True)

    for run in (73, 76, 80):
        wanted = {(r["town"], r["row"]): r for r in history if r["run"] == run}
        def capture(name, ordinal, lower, upper, indices, pistes):
            row = wanted.pop((name, ordinal), None)
            if not row:
                return
            stats, review = Counter(), {}
            bst.evaluate(name, lower, upper, indices, pistes, stats, review=review,
                         road_tiles={} if run == 80 else None)
            if c.reason(stats) != "floor":
                raise ValueError("changed gate")
            save(f"{run}/{name}/{ordinal}", row, review)
        bst.run({73:b.NORTHERN, 76:b.BELT_TOWNS, 80:bst.PROVEN}[run],
                audit=capture, northern=run == 73, resumed=run != 73)
        if wanted:
            raise ValueError("missing bases")

    study, = [r for r in history if r["run"] == 78 and r["kind"] == "study"]
    trim, = [r for r in history if r["run"] == 78 and r["kind"] == "trim"]
    for name, rows, seeds, indices, public, pistes in c.source_data(list(c.windows([study["town"]]))):
        work = c.inventory(rows, indices, public, pistes)[1]
        item, = [r for r in c.search_area(rows, work, indices[-1], c.neighbourhood(name,seeds))
                 if c.digest(r[2]) == study["row"]]
        _, group, geom = item[:3]
        metrics, info = c.measure(geom, c.Budget(), graded=True)
        if metrics["dem1a_sha256"] != study["dem"]:
            raise ValueError("changed parent")
        ids = next(c.trims([rows[i][0] for i in group], indices[-1], c.corridor(geom,info), b.core.local_crs(geom)))
        base = [rows[group[i]] for i in ids]
        stats, review = Counter(), {}
        bst.evaluate(name, base, [], indices, pistes, stats, review=review, component=dict(graded=True))
        if c.digest(review["geometry"]) != trim["row"] or c.reason(stats) != "floor":
            raise ValueError("changed trim")
        save(trim["row"],trim,review)
        # Run 82 copied the terminal trim gate to its study record.
        found[study["row"]] = dict(found[trim["row"]], parent_of=trim["row"])

    targets, pins, _ = lift.inventory()
    report = inputs.cached_payload(inputs.TBAR_DECISION)
    keys = {k for s in report["scenarios"] for k in s["added"]}
    items = dict(lift.restore({k: targets[k] for k in keys}, {k: pins[k] for k in keys}))
    mask = c.sh.union_all([item[-1].envelope.buffer(.05) for item in items.values()])
    c.sh.prepare(mask)
    indices, pistes = b.layers(mask), b.ski_index()
    for key, (name, lower, upper, _) in items.items():
        review = {}
        bst.evaluate(name, lower, upper, indices, pistes, Counter(), component=dict(graded=True), review=review)
        save(key, targets[key], review)
    (inputs.ROOT / inputs.FLOOR_BASES).write_text(json.dumps(found, sort_keys=True, indent=1, ensure_ascii=False)+"\n")


if __name__ == "__main__":
    rebuild()
