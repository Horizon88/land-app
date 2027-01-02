# Utah access and ownership · 2 January 2027

**No new lead or terrain label.** The [one permitted county retry](viewer.json) timed out connecting to the anonymous parcel layer. The v21.26 fallback stops the Wasatch search here. [Request log](disk.json) · [Survey cards](../../docs/snowrecon_us/ut126/index.html)

## Wasatch 00-0009-9692

The [archived SGID and LIR check](../ut114/row.json) found one mutual 99% match for the anchor and two for the external geometry. The keyless shape shares 24.10139526260382 m with 00-0003-2610 and zero with the anchor. No unique serial, entity and full postal join was established. [Ownership remains unverified](wasatch.json). Rule 10 remains [unresolved](../ut114/README.md). No floor replay, new control search, layouts or lidar followed the timeout.

The earlier native measurement was 149.646240234375 m, short by 0.353759765625 m. Its start was 139.37202887260764 m above the 24-station floor and the mapped road was 147.90903044181556 m away. These figures describe the earlier survey only. Morgan remains unresolved after the county 403. No retry there.

## Iron D-0316-0319-0000

[No same-block connector](iron.json) to the [recorded TIGER endpoint](../ut125/winter.json). The six [verified lots](../ut124/postal.json) form two pieces after [public-land cuts](../ut124/cuts.json). Even a detour within the piece containing the stop cannot reach the endpoint, which lies 156.27159620750564 m beyond it. This is a minimum geometric gap. It does not measure a traversable route or rule out access elsewhere along the road.

The straight 840.0305933062268 m line runs 117.81024945384807 m inside and 722.2203438523787 m outside on D-0318-0001-0000, a [different block](../ut124/ownership.json). All [14 prior layouts](../ut125/evaluation.json) retain that crossing. Passage rights, winter access and resort control remain unknown. No new terrain work or photo claim.

## Verification

The [70 calibration hashes](calibration.json) match #800 byte for byte. [Sweet Grass](controls.json) retains the trio and steep review. West contributes no length to the selected return or cat route and stays centroid_only for the floor. Sweet Grass and Adams remain unresolved. No scoring, gate or workflow change.

Run pytest on data/ut126 and tests/test_dossier_privacy.py with the earlier Utah dependencies, then node tests/ut126_browser.cjs. The tests replay cached geometry and snapshots without repeating the county request.
