from report118 import *


def ledger():
    rows = m.load("desk")
    results = m.load("results")
    cat = m.load("catalog")
    disk = m.load("disk")

    def target(k):
        return f"[Open on map](../../docs/index.html?plot=D-us-ut117-{k}#snowrecon-dossier-us-ut117)"

    lines = [
        "# Utah · six forest layouts",
        "",
        "[Phone cards](../../docs/snowrecon_us/report-ready/utah-forest-118.html) · [Source queue](../ut117/forest.md) · [Cuts and fits](desk.json) · [TNM catalog](catalog.json) · [Native evidence](results.json) · [Meter](disk.json)",
        "",
        "## Queue in the original order",
        "",
        "No qualifying stop in the measured footprints. The two unmeasured pairs and the full B04 anchor remain open. No new site was selected for reporting, peak photography or further diligence. Rule 10 remains unresolved. Report links open the unranked anchor point only.",
        "",
        "|Layout|Lots|Scope|TNM products¹|Valid / required cells|Reused / new bytes|n|r²|Floor m|Return m|Margin above floor m|Road m|Shortfall m|",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        k = r["key"]
        v = results[k]
        fit = r["fit"]
        stop = v.get("endpoints", {}).get("longest", {})
        lines.append(
            "|"
            + "|".join(
                str(x)
                for x in [
                    k + " " + target(k),
                    " + ".join(r["lots"]),
                    r["scope"],
                    len(cat[k]["tnm"]),
                    (
                        str(v["valid_required_cells"])
                        + " / "
                        + str(v["grid"]["required"])
                        if "grid" in v
                        else "unknown"
                    ),
                    str(v["cached_bytes"]) + " / " + str(v["new_bytes"]),
                    fit["n"],
                    fit["r2"],
                    fit["floor_m"],
                    stop.get("return_m", "—"),
                    v.get("margin_m", "—"),
                    stop.get("road_m", "—"),
                    v.get("short_m", "—"),
                ]
            )
            + "|"
        )
    lines += [
        "",
        "¹ Catalog queries cover available geometry plus 65 m. For incomplete footprints this is only the available anchor. TNM did not supply cell counts in these listings. Native reads checked the 1 m grid and filled required cells from eligible sources. An empty contribution never supplies a stop. Reused bytes count both repeated local ranges and any shared hits. No shared store was written.",
        "",
        "The cached GHCN fit agrees with the previous fit for each available footprint. Incomplete pairs retain the original whole-layout fit separately. Terrain uses the #689 15–25° stop search with 1,000 m mapped road reach. No mask or bottom test. A mapped road does not establish passage. Capacity and road misses are outside discretion. Below-floor starts cannot qualify. No measured return falls in the 5–10 m extension band.",
        "",
        "## Geometry and extensions",
        "",
        "The B02 addition reduces mapped connector length outside the site from 43.9805258162281 m to zero without changing the return. The B02 cached public state layer has uncovered areas. Retained areas differ from the prior cuts by +0.01922249246854335 and −0.015729987935628742 m². The B04 cached anchor lacks 1315944.2439436927 m² after cuts. Its numbers describe the partial geometry only. B05-1 reproduces the retained area. All three public layers use the shared per-lot permitted footprint routine. No new cadastral geometry was requested.",
        "",
        "|Block|Known matching extension|Positive edge m|Further contacts|",
        "|---|---|---|---|",
    ]
    for r in m.load("rings"):
        lines.append(
            f"|{r['block']} {target(r['block']+'-2')}|{r['extension']}|{r['verified_edge_m']}|queued_disk · missing cached polygon|"
        )
    lines += [
        "",
        "[Ring evidence](rings.json) retains the previously verified same-block comparisons and the timestamp of each cache check. Unknown contacts cannot create new layouts.",
        "",
        "## Field audit",
        "",
        "Schema checks only. Entity and mail columns refer to the field patterns in desk118.py. A missing pattern does not establish ownership. Earlier building and high-total warnings are preserved on the cards.",
        "",
        "|County|Layer|Entity|Mail|Building size|Total value|",
        "|---|---|---|---|---|---|",
    ]
    for c, layers in m.load("fields").items():
        for name, v in layers.items():
            lines.append(
                "|"
                + "|".join(
                    [c, name]
                    + [
                        "Present" if v[x] else "Not found"
                        for x in ["entity", "postal", "building", "total"]
                    ]
                )
                + "|"
            )
    lines += [
        "",
        "## Reproduction",
        "",
        f"{len(disk['requests'])} serial requests used {disk['bytes']} bytes. Minimum pre-request free space was {min(x['free_kib'] for x in disk['requests'])} KiB. Metadata requires 6 GiB and native ranges require 7 GiB. The meter records each request and marked cleanup. Shared stores are excluded.",
        "",
        'Use the previous lane environment with data/ut118 appended. For a fresh acquisition use an empty output directory for generated records. Run meter118, the pinned s2p90 calibration, desk118, native118 and verify118. After verification run meter118.cleanup("end"), then report118 and ledger118. Offline checks use pytest and tests/ut118_browser.cjs. No gate, ranking, workflow or Japan changes.',
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (m.D / "README.md").write_text(ledger())
