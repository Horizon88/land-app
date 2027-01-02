# Baker County · evidence notes · 2027-01-02

This is one loop with three options. The four-lot option is primary. The public package uses the existing three registered Plot Swipe cards from #792. Its single outcome describes the state of the report. It establishes neither legal access nor safety.

## Reproduction and scope

The three cached native summaries were byte-checked against 4010d424a86f91567ce765d0f5e351bd59774c8c. The recorded sample hashes are carried through, not recomputed from the deleted samples. No elevation tiles were downloaded. The route-only eight-station fit sets all floors. A removal bound holds vertical constant while counting remaining connected cells. The larger B02050 option adds surplus capacity, so removing B02067 recovers the independently measured four-lot option. With B02061 instead, B02067 is needed for connectivity.

Positive-edge distances use the county geometry at EPSG 5070 with two decimal places, matched to the pinned anonymous edge lengths. Fifty directed contacts include reciprocal edges. The unresolved contacts are B02155 and B02172. Outside the six measured lots the closest additional same-group edge neighbour is 840.8525414996958 m from the tracks. None touches the mapped approach or 50 m exposure corridor. This does not exclude an unrelated descent elsewhere.

## Interpretation

- Rule 10. The operating-area, lift and run distances use NAD83 UTM 11N. #792’s different nearest distance used EPSG 5070. No boundary hit or direct company, contract or complete postal match. The Oregon active registry returned three direct rows, not three independent firms. Indirect ties and recorded subdivision status are unknown. The permit sample covers only five polygons. County documents are indexed individually in pages.json. Text matches are search cues only.
- Title. Eight PLSS section references are search areas, not grants. The first GLO request was denied before document retrieval. Its section parameter initially included the trailing subdivision digit. The corrected criteria in patents.json were not sent after the 401. No reservation or patentee inference. The USFS project page denied access. The state inventory check covers a 2 km buffer around the retained lots, not every remote portion of large neighbours. County easement evidence is unknown.
- Access. inventory.json records the short gap to the ODOT All Public Roads inventory. access.json follows the separate TIGER network from the nearest local line to a highway-class line using shared vertices. The 0.000027 m difference from the pinned gap is from reprojection. Agency proximity within 20 m can overlap at junctions. No segment has a documented public right or verified winter service. EDW and MVUM timed out twice each. The county policy excludes private drives. Sale pages were blocked, redirected or unavailable. No readable property-level listing could be verified by exact identifier. No retry after throttling.
- Avalanche. WAC's Elkhorns zone covers both tracks. There is no verified path clearance. The 1,820 m² D8 result is for the descent. Canopy means sample the 50 m corridor in 100 m sections using the USFS tree cover image service. They cannot recover source-level aspect, slope or entry drop from an aggregate. The 16.914794921875 m figure refers to the highest source, not necessarily the greatest drop.
- Summit. The summary contains a maximum but no georeferenced high cell. The route head is lower. The GNIS shortlist cannot establish the uphill summit. No photo is verified. The US peak loader is absent from this pinned base. The new-files-only package therefore prepares the unknown record locally and leaves the existing map cards unchanged.

## Checks

Run from the repository root in the project Python and Playwright environments.

```sh
PYTHONPATH=scripts python -m pytest -q data/snowrecon_us_baker125/test_baker.py tests/test_eor123.py tests/test_baker122.py
node data/snowrecon_us_baker125/browser.cjs
```

build.py contains the staged audit functions. audit() rechecks the three cached summaries offline. The dated HTTP log preserves every attempt without query values. The acquisition functions use a single session, anonymous comparison outputs and local scratch. They are not part of the offline tests. publish() uses the last JSON line of the cached S2/S2-P calibration in .west/usac-scratch/cal.log. The archived controls retain the Sweet Grass trio and the Yellowstone Club exclusion. No workflow or shared module change.
