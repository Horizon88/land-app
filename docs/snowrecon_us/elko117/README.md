# Elko and Alaska · public data checks · 1 January 2027 UTC

[Phone cards](index.html) · [Source and disk log](sources.json) · [Transfer totals](meter.json) · [58 corners](corners.json) · [Alaska windows](windows.json)

## Elko · closed_by_access

All 58 corners remain **ownership_unverified**. The single assessor request returned HTTP 200. That changes the earlier HTTP 403 observation. It did not establish usable fields or permission to run a series of lookups. There was no second assessor request, no owner grouping, no ranking and no lidar acquisition.

| Public source | HTTP | Identity and full mailing fields | Scope |
|---|---:|---|---|
| County assessor, first retained parcel | 200 | Current response unknown | Single HTML page. Earlier [167 checks](../../../data/nv91/README.md) used the ownership section. |
| Partial county parcel layer | 200 | Neither | Five schema fields |
| Elko GIS services directory | 404 | Unknown | Directory only |
| Nevada water division parcel layer | 200 | Neither | Eleven schema fields |
| Nevada taxation landing page | 403 | Unknown | Centrally assessed list availability unknown. No retry. |
| Nevada state lands GIS index | 200 | Neither on the index | [Prior review](../../../data/snowrecon_us_overlap105/README.md) covers state lands and patents. |

The live assessor check searched for a literal owner label and found none. The response was discarded before the earlier nested markup could be checked. The [builder](../../../scripts/snowrecon_elko117.py) now checks that section for future runs. No current identity is inferred from historical success. Bulk permission was unconfirmed for every parcel source. No bulk queries were made. A shared address alone cannot establish common ownership.

Corner numbers follow the [retained list](../../../data/snowrecon_us_wy103/blocks.json) in its original order. Ruby has 11, East Humboldt 16 and Independence 31. These are high-cell selections. Their original whole-lot fits have 13 qualified floors, 14 near misses and 31 without a floor. The ledger preserves the [subsequent review](../../../data/snowrecon_us_overlap105/NV-diff.json) separately, including 26 survey-only records. All 13 prior native results are labelled as archived. No mask or terrain estimate changed the queue. Shared edges exclude point contacts. BLM surface management describes public land status only. Ski operations and guided permit areas remain unresolved. Operating permission on national forest does not establish land control.

Ruby’s historical 157.402587890625 m above-floor return remains unchanged. The later unrestricted route starts 164.99746786214428 m below its floor and receives no discretion. See the [prior audit](../provenance115/index.html).

## Alaska · closed_by_data

The catalog checks cover the rectangles enclosing the existing centres, with no borough-wide inference. All six TNM queries returned HTTP 200. Product counts are catalog totals. Point clouds can overlap, and their presence alone cannot establish usable 1 m terrain.

| Window | Centres | USGS 1 m DEM | Point clouds | ≥6 stations at every centre | Explicit parcel ownership class |
|---|---:|---:|---:|---|---|
| Kenai | 1,281 | 0 | 549 | Yes | Yes |
| Mat-Su | 2 | 0 | 6 | No | Yes |
| Anchorage | 2 | 0 | 6 | Yes | No |

[Kenai](../../../data/gate76d/kenai.json.gz) counts follow source order. Of the 1,281 centres, 97 have six stations, 26 have seven, 1,105 have eight, 51 have nine and two have ten. The two [Mat-Su and Anchorage pairs of centres](../../../data/snowrecon_us_ak64/floors.json) have zero and seven respectively. These are eligible cached GHCN USS* stations within 60 km under the pinned module. Station count alone cannot qualify a regression.

Each GIS check used layer metadata only. Kenai's redacted layer exposes OWN_TYPE_1 and the Mat-Su opt-out layer exposes GENOWN. Anchorage has a generic property class and a name field. Neither explicitly identifies ownership class. Schema presence does not show that values are populated or usable. No tile or parcel data was requested in Alaska.

## Verification

The [offline tests](../../../tests/test_elko117.py) rebuild both ledgers from frozen sources. The run used a separate scratch copy of the Sweet Grass cache and replayed S2 and S2-P against the pinned polygons. The [calibration](../../../data/s2p90/control.json) matched. The 15 logged requests used 537,677 bytes including 365,013 for Alaska. Minimum pre-request free space was 6,598,414,336 bytes. No lidar transfers.

To replay without network access, use an isolated SNOW_NEIGHBOUR_WORK with a copy of the calibration cache under cal. Reuse the recorded log to avoid any new source requests.

```sh
root="$SNOW_NEIGHBOUR_WORK"
cp docs/snowrecon_us/elko117/sources.json "$root/log"
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$root/cal.log"
python scripts/snowrecon_elko117.py publish
env -u PYTHONPATH -u SNOW_NEIGHBOUR_WORK python -m pytest -q tests/test_elko117.py tests/test_id73.py tests/test_return73.py tests/test_result95.py tests/test_site87.py tests/test_pending89.py tests/test_carbon116.py tests/test_provenance115.py tests/test_o19_114.py tests/test_mt163.py tests/test_residual114.py tests/test_queue113.py tests/test_ravalli112.py tests/test_mtfinish.py tests/test_queue112.py tests/test_mtqueue111.py tests/test_report110.py tests/test_reach109.py tests/test_idwa111.py tests/test_idwa110.py tests/test_c68.py tests/test_rescreen106.py tests/test_se103.py tests/test_edge102.py::test_permitted_slivers tests/test_corners97.py::test_sweet_grass_corner tests/test_corners97.py::test_frozen_inputs tests/test_king101.py tests/test_eor100.py tests/test_id98.py tests/test_id95.py tests/test_ranges79.py tests/test_coverage88.py tests/test_private90.py tests/test_union90.py tests/test_warners96.py tests/test_search_gate2.py tests/test_regate74.py tests/test_blocks_ut_nv_id.py::test_replay_claims_and_budget tests/test_us72.py data/s2p90/test_private.py data/gate76d/test_module.py tests/test_wa_lpc_pdal.py::test_ground_and_controls tests/test_or3_wa_native.py::test_two_control_gate tests/test_lidar69.py::test_closure_and_gates --tb=short && node tests/elko117_browser.cjs && node tests/carbon116_browser.cjs && node tests/provenance115_browser.cjs && node tests/residual114_browser.cjs && node tests/queue113_browser.cjs && node tests/queue112_browser.cjs && node tests/idwa111_browser.cjs && node tests/idwa110_browser.cjs && node tests/c68_browser.cjs && node tests/se103_browser.cjs && node tests/rescreen106_browser.cjs && python scripts/check_snowrecon_story.py
```
