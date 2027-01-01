# Honshu gate audit 15

Registered against 03d11df0 before computation. Honshu only. Exclude Run 163
by member hash. Preserve the lane 12 municipal file order and group identities.
For each stop and case record the prior and final state, controlling gate and
reason, exact figures or missing key list. Gates in order are area and inset
span, native relief, Run 140 lift, CR-B return, live snow, minimal subset,
confirmed road and permitted land. Apply #668 to each lot before geometry.
Keep strips at most 5 m in depth and width and subtract only wider or deeper
sources. Disconnected pieces must not be joined across excluded ground.
A terminal fail, survey pass or road review is complete. Otherwise mark
runnable offline or needs keys. Record missing or empty DEM1A and road data
as unresolved. One vertical allowance through 5 m only with all other gates
clear. A road-only excess over 1,000 m is road review, never a lead.
No policy changes or DEM5A gates.

Offline inputs first. Use the first 61 corrected lane 14 keys verbatim for
Yuzawa, then maximize immediately completed sets per key, breaking ties by
demand and key within former resort, Iwate, north, deep snow and alternate
belts. Do not repeat recorded empty keys. Caps are 1,500 new native keys,
100 road keys, two simultaneous GSI requests and 40 distinct new public
requests with disk checks and a 6 GiB floor. No repeat of a prior URL,
no retries on refusal, no purchases, restricted maps, contact or G空間.

Check untried Niigata Route 70 notices, MLIT road pages, Uonuma municipal
winter plans, bulletins, road certificates, ordinances and minutes, Suhara
and seasonal operator pages, tourism history and additional GSI historic
image series for presence only. Pin responses. Keep access, winter service,
title and club ties unresolved without evidence. Survey only.

## Replay

Use the lane 14 scratch and the pinned input cache, including the frozen pre-lane
tile tree. Set SNOWRECON_SCRATCH, SNOWRECON_DEM_CACHE and the same public
archive paths used in lanes 12–14. Do not mix in later cache acquisitions.
The lane15 directory and hok-b71-r15 tile folder are separate from the old
inputs. The verifier and phone report use committed products alone.

Run the following Python scripts from scripts/ with the repo as working
directory, in this order (prefix snowrecon_b71_r15_ except for controls).
Only the explicit fetch steps and the free public evidence collector make
requests. With the original logs and cached responses, skip requests.

1. Run snowrecon_b71_r14_controls.py. Compare checks14 against the committed
   controls before publication. Preserve wholeN and prior source manifests.
2. geometry.py, cases.py, native.py, roads.py shrink and keys.py prepare.
   Member ordinals refer to each town's lane 12 graph. Use the full forest
   window for A13 projection even when a forest parcel was fully removed.
   The component number is zero based in the micrometre-grid union.
3. keys.py fetch (or call supplemental() with a complete cache), native.py post.
   Rerun shrink15(k) for each town with newly measured shapes. Run roads.py
   fetch until the nearest-road proof or budget stop, then dossier.py.
   The 61-key Yuzawa list is additional to the census. Count demand by
   original row, including multiple pieces only once.
4. Keep the 39 pinned free responses and log under lane15/public. Do not
   repeat any historic request. For the municipal notices check November 10
   page 5 and the December 25 supplement. Compare Suhara's January 2 notice
   with the temporary suspension. Check imagery by HTTP status alone.
5. report.py, page.py, scripts/check_snowrecon_b71_r15.py and the lane 15
   and 10 browser tests. Keep unresolved native windows in the ledger when
   GSI returns no coverage. No inferred parcel connection or winter access.

The phone view embeds a small extract of the JSON so that visiting it does
not require fetching the full municipal audit. The JSON schema explains
how to look up a specific combination, gate, margin and needed keys.
