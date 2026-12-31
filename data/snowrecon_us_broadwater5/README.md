# Broadwater forest-edge comparison

[Open the existing parent in Plot Swipe](../../docs/index.html?plot=MT-24AF4791F228FF97#snowrecon-swan-bigbelt) · [Measurements and neighbour ledger](comparison.json) · [Source windows and disk log](sources.json) · [UsaD handoff](handoff.json)

## Results

All eight retries were measured. Seven clear terrain and one is discretion only. The latter pair, 43169521302010000 + 43169527302020000, returns 149.74169921875 m and misses by 0.25830078125 m. Across 29 overlapping layouts there are 20 terrain clears, one discretion, three failures and five reserves. These are not independent sites.

| Layout | Above floor (m) | Return (m) | Days | Gap to parent approach (m) |
|---|---:|---:|---:|---:|
| Parent | 341.045654296875 | 197.781494140625 | 4.384617433791871 | 0.0 |
| Parent + east | 362.1197147717585 | 287.39208984375 | 4.9178916888761925 | 0.0 |
| West alone | 462.3212890625 | 263.109375 | 3.138899656374204 | 1601.4198555336964 |
| West + parent | 462.3212890625 | 263.109375 | 6.373348852043584 | 0.0 |
| West + parent + east | 476.8008671155085 | 287.39208984375 | 6.7786069488083 | 0.0 |

The western lot 43169519101010000 clears terrain alone. Keeping the parent also reaches the mapped approach and gives the smallest parent extension meeting the forest-edge objective. Adding the eastern lot 43169521302010000 shifts the return base east and restores the longer return. None of these comparisons supersedes the original pair.

The western edge cell is 2,495.779296875 m high and 4.790368681893583 m from the PAD-US boundary. The standard cat route ends at the layout summit. An additional route from the return base reaches the 3 m cell centered 1 m from the edge cell without touching sustained steep terrain. The original winter service gap of 10,991.91706887633 m still needs verification.

## Existing lidar-confirmed leads

Both western layouts below already appear in the published deck as lidar-confirmed leads with open items. Their published figures stay authoritative on those cards. The layout comparison uses the common Broadwater window for every candidate.

| Published layout | #313 return → comparison (m) | #313 vertical → comparison (m) | #313 longest steep run → comparison (m) |
|---|---|---|---|
| MB-43169519101010000-43169520101010000 | 278.48876953125 → 263.109375 | 462.384765625 → 462.3212890625 | 78.6396103067893 → 84.85281374238572 |
| MB-43169519101010000-43169520101010000-43169529101010000 | 278.48876953125 → 263.109375 | 476.8052616467585 → 476.8008671155085 | 78.6396103067893 → 84.85281374238572 |

The [controlled replay](window-check.json) reproduced the 15.37939453125 m return decrease and 6.2132034355964265 m steep-run increase on both layouts. Vertical decreased by 0.0634765625 m on the pair and 0.00439453125 m on the triple. The replay held the #313 polygons, USGS tiles, R0 floor and evaluator fixed. Only the source and destination windows for bilinear resampling changed. That alone reproduced the discrepancy. Both methods exclude public land. The western PAD-US strip in this comparison measures 500.2793201411955 m² and 0.3111279975020106 m deep.

For the eastern pair, the [#414 audit](../../docs/snowrecon_us/broadwater/audit.json) stores two measurements. The comparison matches its common-window `measurement` at 287.39208984375 m return and 362.1197147717585 m vertical. Its separate `reference` records 287.665283203125 m return and 362.0977421155085 m vertical.

## Scope and evidence

This is one site's terrain comparison. It changes no published rank, snow rule, verdict, tier or lidar reservation. The R0 floor is inherited from the existing pair. No independent lead is created. The recorded owner class comes from the parent diligence record. The comparison checks normalized cadastral values in memory and retains only an opaque site key for equality.

Both the parent and its known eastern neighbour were queried against Montana DNRC. Contacts retain projected shared length, intersection area, overlap depth and gap in metres. A point alone never connects a lot. Eligible lots have a shared edge or positive overlap up to 5 m deep. All connected subsets of the resulting six lots through five parcels are listed, including single-lot controls. The flagged retries match the eight incomplete keys of the prior pair at its exact floor. Larger groups without a prior gap remain reserves once a smaller group qualifies.

The PAD-US fee layer names the local unit Helena National Forest. All mapped non-private fee and state land is subtracted before routing. A strip up to 5 m deep does not disqualify the remaining private terrain. The edge cell is the highest valid private 1 m center within 5 m of the mapped forest. The cat summit is measured separately. The layout must contain the edge cell and parent, clear terrain with both routes avoiding sustained steep cells and reach a mapped road. Fewest lots wins, then larger return, smaller approach gap and more capacity.

The four USGS Montana Phase 5 products are tiled 1 m COGs. The original #414 analysis grid is preserved inside its window. The eastern windows extend 1,500 m to include the previously clipped lot. The routing surface uses direct bilinear projection to 3 m and the exposure surface uses nearest sampling at 1 m. Missing heights are never filled. The shared #406 evaluator uses the existing R0 floor and the road-link switch. A sustained section above 35° calls for review when both mapped routes avoid it. The #453 D8 calculation measures slopes of 30–50° draining toward the return within its 50 m reach. These are exposure figures, not a hazard rating.

Road gaps measure proximity to TIGER roads. Approach gaps measure proximity to the parent’s mapped route toward MDT C000014E. Neither establishes legal access or winter service. The seven straight-line distances in kilometres use each private union’s center and the shared access inventory. The handoff requests exact-lot checks before any change in lead status. Nothing was sent.

## Reproduction

Run the following with the repository environment, local TIGER and travel caches, and at least 5 GiB free plus raster scratch. Files under .west/bw47 are private scratch. The control and the block search each use a separate locked meter.

```sh
.venv/bin/python scripts/snowrecon_broadwater5_control.py
.venv/bin/python scripts/snowrecon_broadwater5.py neighbours land acquire travel details measure publish
```
