# Wyoming high ground

[Wyoming results](report.json) · [R0 fits](fits.json) · [Idaho backup](idaho/report.json) · [Candidates](index.json)

## Results

Wyoming returned 1,706 distinct usable IDs. One was already in wave2. Of 1,536 screened parcels, 745 survived the land checks. The sweep routed 41 options. The return gate ruled out 33, sustained steepness ruled out five and capacity ruled out two. Sublette County parcel 30142030001000 qualifies for discretion only. Its 147.09299096422637 m return falls 2.90700903577363 m short. Its measured vertical above the floor is 275.45166015625 m.

Idaho returned 283 distinct usable IDs. A cached inventory recheck found two Teton IDs already published by id-sweep, leaving 281 new IDs. The report records both in `also_in` and `prior_after_screen`. The duplicate rejected example is excluded from Plot Swipe. Screening and routing counts below describe the original run before that recheck. Of 260 screened parcels, 69 survived the land checks. All ten routed options failed on return. Neither state produced a pass.

## Coverage

The 221-point Wyoming grid starts at 41° N, 111° W and advances 0.32° north and 0.40° east. The search clips the rectangles around those points to TIGER 2025 Wyoming county boundaries. Cells with an unverified R0 fit have no mask. All 63 qualifying rectangles intersect Wyoming. The eastern and northern edges beyond the specified grid are outside this screen.

The separate Idaho grid covers Bear Lake, Camas, Oneida, Teton, Nez Perce, Gooding, Lincoln, Jerome, Minidoka and Ada counties only. The two reports distinguish cells outside the county clip from cells without verified fits. A rectangle can be in both lists. Fourteen Idaho rectangles qualify within the clip. No Utah parcels are included.

## How to read the results

- The query mask uses 3DEP at 1/3 arc-second, the center fit plus 150 m and the state or county clip. Every non-PVT PAD-US 4.0 fee class and TIGER 2025 AIANNH area contributes to the exclusion mask. Two pixels of erosion preserve border candidates. The final polygon screen rejects any positive-area public overlap and any tribal intersection, including the Wind River Reservation.
- Each masks/N.bin file holds the actual query pixels. Inflate with zlib and unpack bits most significant first, row-major. Each report gives the shape, NAD83 affine coefficients, SHA-256, original high pixel count and remaining query pixel count. The stamped reports also list SHA-256 for the source elevation tiles. The slope overlay is for display.
- Parcel sources are Wyoming Parcels for 2026, layer 0, and Public Idaho Parcels, layer 7. Each mask batch must reconcile the feature count, object IDs and returned geometry count. Parcel area comes from projected geometry in square metres. The source landgrossa unit was not established and is unused.
- Features count the returned records after exact duplicates within each cell are removed. Invalid IDs and returned polygons that miss the exact pixel mask are counted separately. One Idaho feature missed the mask. Records count distinct well-formed IDs across cells. An ID is assigned once to the first intersecting cell in string order. Prior IDs appear only in also_in, with source decks. Lincoln's shorter formatted IDs are compared against the first 12 digits. Multiple distinct fragments, multipart polygons, invalid shapes and missing county matches are excluded. A physical parcel can extend beyond the returned fragment. Classification is a screen for likely private land. Title and availability are unverified.
- Singles and adjacent two- and three-parcel combinations use the shared Montana assembly rules within each acquisition group. The sweep cannot find combinations spanning cells or relying on parcels entirely outside the query mask. Neighbor outlines only cover returned records. Distinct pass sites collapse rows sharing a parcel.
- The shared model refits the snow line at each centroid, then checks above-floor vertical, 15–25° return, sustained steepness, transport, road distance and three-day capacity for four guests. Discretion is a single eligible miss within 5 m with all other gates verified. Plot Swipe shows the exact discretion measurement and up to one new rejected example per routed cell. A binding_ count includes every non-pass decision. A bind_ count includes failures only.
- Roads use TIGER 2025. Winter maintenance, rights of access, permits and operational safety remain unverified. An adjoining public parcel grants no access.

## Reproduction

Run `python scripts/snowrecon_wy_sweep.py build` with the US station cache. Individual stages are fits, masks, fetch, screen and publish. Source tiles normally use the shared dem cache. With SWEEP_IN_MEMORY=1 missing tiles are hashed in memory and terrain windows can be read again by range from the same USGS source. The request cache is under ~/.cache/snowrecon/us/parcels/WY and ID. Use a fresh parcel cache when changing data vintages.

For the Montana regression, run `python scripts/snowrecon_wy_sweep.py replay-mt` with the #211 acquisition cache. The 255 grid rows, 63 qualifying centers inside Montana, candidate rows, all sweep counts and eight pass sites reproduced the run at 973a77fe. SHA-256 of the compact sorted-key JSON pair of Montana counts and Montana sites is 3c0afeb3ae4d571f0fbba310fa23ef8f737187d169034a24fe0efa68acd6e8a7.
