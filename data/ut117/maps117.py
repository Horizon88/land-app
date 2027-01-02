"""Public survey anchors only. Keep dossier targets separate from ranked decks."""

from forest117 import *
from snowrecon_dossiers import OUT
from report117 import report, build, BASE


def save(name, rows):
    (OUT / (name + ".json")).write_text(json.dumps(rows, separators=(",", ":")) + "\n")


def generate():
    routes = load116("routes")
    save(
        "us-weber117",
        [
            dict(
                id="-".join(triple),
                label="Return trace · UT|Weber|" + " + ".join(triple),
                geometry=dict(
                    type="MultiLineString",
                    coordinates=[routes["return"], routes["cat"]],
                ),
            )
        ],
    )
    rows = []
    for r in get117("corners"):
        g = cached(r["county"])[r["anchor"]]
        point = sh.geometry.mapping(transform(grid.inv, g.representative_point()))
        for v in r["layouts"] or [dict(key=r["block"], lots=[r["anchor"]])]:
            rows.append(
                dict(
                    id=v["key"],
                    label=v["key"]
                    + " · Survey · UT|"
                    + (r["county"] + "|" if r["county"] not in ("Daggett", "Uintah") else "")
                    + " + ".join(v["lots"])
                    + (" · Record" if r["block"] == "B09" else ""),
                    geometry=point,
                )
            )
    save("us-ut117", rows)
    for name, pages in [(report.BASE, report.build()), (BASE, build())]:
        for ext, text in pages.items():
            (report.DOC / (name + "." + ext)).write_text(text)


if __name__ == "__main__":
    generate()
