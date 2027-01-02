# Utah · six forest layouts

[Phone cards](../../docs/snowrecon_us/report-ready/utah-forest-118.html) · [Source queue](../ut117/forest.md) · [Cuts and fits](desk.json) · [TNM catalog](catalog.json) · [Native evidence](results.json) · [Meter](disk.json)

## Queue in the original order

No qualifying stop in the measured footprints. The two unmeasured pairs and the full B04 anchor remain open. No new site was selected for reporting, peak photography or further diligence. Rule 10 remains unresolved. Report links open the unranked anchor point only.

|Layout|Lots|Scope|TNM products¹|Valid / required cells|Reused / new bytes|n|r²|Floor m|Return m|Margin above floor m|Road m|Shortfall m|
|---|---|---|---|---|---|---|---|---|---|---|---|---|
|B02-2 [Open on map](../../docs/index.html?plot=D-us-ut117-B02-2#snowrecon-dossier-us-ut117)|15-019-0001 + 15-018-0002|cached replay|7|645381 / 645381|393216 / 9059224|8|0.9137881306596529|2166.6505211484814|95.593505859375|68.2276526796436|109.12141867334239|54.406494140625|
|B04-1 [Open on map](../../docs/index.html?plot=D-us-ut117-B04-1#snowrecon-dossier-us-ut117)|160040001|partial diagnostic|5|1277031 / 1277031|524288 / 10893038|15|0.7452740503089954|2181.5287238659334|93.375|-193.43314281124594|291.7074570768456|56.625|
|B02-1 [Open on map](../../docs/index.html?plot=D-us-ut117-B02-1#snowrecon-dossier-us-ut117)|15-019-0001|cached replay|7|323269 / 323269|6852291 / 0|8|0.9137881306596529|2166.6505211484814|95.593505859375|68.2276526796436|109.12141867334239|54.406494140625|
|B05-1 [Open on map](../../docs/index.html?plot=D-us-ut117-B05-1#snowrecon-dossier-us-ut117)|170910035|cached replay|2|175128 / 175128|524288 / 2165888|14|0.7437229721592994|2179.227800007289|101.973388671875|90.7548660083362|755.5322617474752|48.026611328125|
|B05-2 [Open on map](../../docs/index.html?plot=D-us-ut117-B05-2#snowrecon-dossier-us-ut117)|170910035 + 170910027|missing_cache|2|unknown|0 / 0|14|0.7437229721592994|2179.227800007289|—|—|—|—|
|B04-2 [Open on map](../../docs/index.html?plot=D-us-ut117-B04-2#snowrecon-dossier-us-ut117)|160040001 + 160010004|missing_cache|5|unknown|0 / 0|15|0.7452740503089954|2181.5287238659334|—|—|—|—|

¹ Catalog queries cover available geometry plus 65 m. For incomplete footprints this is only the available anchor. TNM did not supply cell counts in these listings. Native reads checked the 1 m grid and filled required cells from eligible sources. An empty contribution never supplies a stop. Reused bytes count both repeated local ranges and any shared hits. No shared store was written.

The cached GHCN fit agrees with the previous fit for each available footprint. Incomplete pairs retain the original whole-layout fit separately. Terrain uses the #689 15–25° stop search with 1,000 m mapped road reach. No mask or bottom test. A mapped road does not establish passage. Capacity and road misses are outside discretion. Below-floor starts cannot qualify. No measured return falls in the 5–10 m extension band.

## Geometry and extensions

The B02 addition reduces mapped connector length outside the site from 43.9805258162281 m to zero without changing the return. The B02 cached public state layer has uncovered areas. Retained areas differ from the prior cuts by +0.01922249246854335 and −0.015729987935628742 m². The B04 cached anchor lacks 1315944.2439436927 m² after cuts. Its numbers describe the partial geometry only. B05-1 reproduces the retained area. All three public layers use the shared per-lot permitted footprint routine. No new cadastral geometry was requested.

|Block|Known matching extension|Positive edge m|Further contacts|
|---|---|---|---|
|B05 [Open on map](../../docs/index.html?plot=D-us-ut117-B05-2#snowrecon-dossier-us-ut117)|170910027|207.83055559532474|queued_disk · missing cached polygon|
|B04 [Open on map](../../docs/index.html?plot=D-us-ut117-B04-2#snowrecon-dossier-us-ut117)|160010004|806.6199851276677|queued_disk · missing cached polygon|

[Ring evidence](rings.json) retains the previously verified same-block comparisons and the timestamp of each cache check. Unknown contacts cannot create new layouts.

## Field audit

Schema checks only. Entity and mail columns refer to the field patterns in desk118.py. A missing pattern does not establish ownership. Earlier building and high-total warnings are preserved on the cards.

|County|Layer|Entity|Mail|Building size|Total value|
|---|---|---|---|---|---|
|Cache|SGID|Not found|Not found|Not found|Not found|
|Cache|LIR|Not found|Not found|Present|Present|
|Rich|SGID|Not found|Not found|Not found|Not found|
|Rich|LIR|Not found|Not found|Present|Present|
|Weber|SGID|Not found|Not found|Not found|Not found|
|Weber|LIR|Not found|Not found|Present|Present|
|Morgan|SGID|Not found|Not found|Not found|Not found|
|Morgan|LIR|Not found|Not found|Present|Present|
|Davis|SGID|Not found|Not found|Not found|Not found|
|Davis|LIR|Not found|Not found|Present|Present|
|Summit|SGID|Not found|Not found|Not found|Not found|
|Summit|LIR|Not found|Not found|Present|Present|
|Wasatch|SGID|Not found|Not found|Not found|Not found|
|Wasatch|LIR|Not found|Not found|Present|Present|
|Duchesne|SGID|Not found|Not found|Not found|Not found|
|Duchesne|LIR|Not found|Not found|Present|Present|
|Daggett|SGID|Not found|Not found|Not found|Not found|
|Daggett|LIR|Not found|Not found|Present|Present|
|Uintah|SGID|Not found|Not found|Not found|Not found|
|Uintah|LIR|Not found|Not found|Present|Present|

## Reproduction

182 serial requests used 22563401 bytes. Minimum pre-request free space was 12504768 KiB. Metadata requires 6 GiB and native ranges require 7 GiB. The meter records each request and marked cleanup. Shared stores are excluded.

Use the previous lane environment with data/ut118 appended. For a fresh acquisition use an empty output directory for generated records. Run meter118, the pinned s2p90 calibration, desk118, native118 and verify118. After verification run meter118.cleanup("end"), then report118 and ledger118. Offline checks use pytest and tests/ut118_browser.cjs. No gate, ranking, workflow or Japan changes.
