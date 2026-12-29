# Idaho R2 evidence and Alaska validation

[Open the Idaho cards in Plot Swipe](../../index.html?plot=R2-ID-49N05W177100#snowrecon-r2-shadow) and select ID in the state filter. Each card includes a downloadable dossier.

## AK unchanged: not_validated

The [#284 handoff](https://github.com/Horizon88/land-app/blob/9d92351adb6b47be8d5154e6f007224e8bcefe15/data/snowrecon_us_nrcs_refit.json) reports no refit. The [workflow run](https://github.com/Horizon88/land-app/actions/runs/52542098700) produced no station observations. Southcentral, Chugach, Interior and Southeast retain their earlier unvalidated verdicts. No Alaska parcel was queried or promoted.

## What R2 would change

The [#226 screen](../mtid-gaps/shadow.json) has 20 hypothetical Idaho passes in 13 groups linked by shared parcels. Each group contributes its shortest parcel list, breaking ties by longest measured return and then parcel IDs. The 12 visible cards show ten singles, one pair and one triple. A group can contain more parcels than its selected layout.

All 13 leads meet the three-day private tracked model under R2. Only Boise County parcel RP06N04E190650 reaches five days, with 6.98 days modeled. Its R0 fit has just five stations. ID-12 shares both Bonner parcels RP57N03W011502A and RP57N03W020301A with the live R0 pass [NW-ID-RP57N03W011502A-RP57N03W017200A-RP57N03W020301A](../../index.html?plot=NW-ID-RP57N03W011502A-RP57N03W017200A-RP57N03W020301A#snowrecon-west-us). Its dossier remains in the archive and is excluded from the visible cards and R2 additions. The other twelve leads lack qualified R0 floors. No live decision changes.

The 15–25° return follows the original whole-parcel fall line in 30 m horizontal steps. R2 governs vertical and skiable acreage above the floor and the resulting capacity. It does not guarantee continuous snow along a route. The Idaho reporting service counts nearby records only. Published plowing distance and winter access remain unknown for every lead.

## Replay

Run `python scripts/snowrecon_r2_dossiers_id.py` with the original #226 caches and shared station observations. The phases are `reconstruct`, `winter` and `publish`. Each 3DEP replay must match the original relief and return. The generator requires at least 5 GiB free. The [disk log](id-summary.json) records the run. Publication paused during a shared disk dip and resumed above the guard. No new parcel inventory was acquired.
