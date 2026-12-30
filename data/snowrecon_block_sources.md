# Extending connected-parcel searches beyond Montana

[Field inventory](snowrecon_block_sources.json) · [Archived loss audit](https://github.com/Horizon88/land-app/blob/7a757beadf923e102bd7891a174239252a0162d7/data/snowrecon_us_loss_audit.md)

The metadata scan found potential recorded-name columns on 25 of 57 ArcGIS layers. Another 27 had no field matching the narrow naming pattern and five did not return readable field definitions. Null means unknown. The scan covers literal parcel, cadastral, taxlot and land-record service URLs in the Python builders. Dynamic URLs and download-only county archives are outside it. No feature values were requested. A column can be empty, redacted or refer to a different role. Confirm the definition and permitted use before comparing any values.

|State|Where to investigate|
|---|---|
|Idaho|Bonner, Boundary and Shoshone all have candidate columns, as do the statewide public parcels layer and some county feeds. No match on the Kootenai layer.|
|Wyoming|The 2026 parcel service exposes two candidate fields. The older download layer has no clear match.|
|Oregon|Examples include Jefferson, Lake and selected county taxlot feeds. Check individual schemas. A taxpayer field alone was not accepted.|
|Colorado|Pitkin, Gunnison and San Juan have candidate fields. Mailing-only fields were disregarded.|
|Alaska|Fairbanks, Kenai and the Mat-Su opt-out layer have candidate fields. Redaction can make matching impossible.|
|Washington, California and Nevada|No clear match on Washington Current Parcels, the California public statewide view or Nevada's county parcel service. Local services may differ.|

## Previous combination and boundary filters

In scripts/snowrecon_swmt.py the pair and component merge cap is 2,000,000 m². The direct callers in bigbelt, clearwater, colorado, garnet, mt_assemblies2, mtid_gaps, or_gaps, r2_dossiers_id, r2_dossiers_mt, swan, wy_ranch, wy_ranch_rescreen and wy_sweep inherit it when calling mt.assemblies. The panhandle builder applies its own equivalent multi-lot cap. Check the specific call path before attributing losses to a later deck that replaced the generator.

The swmt, bigbelt, clearwater, colorado, garnet, panhandle, swan and wy_ranch builders also filter by a window centroid. Some require the entire parcel within an inset grid. A county lookup by centroid is different. The Montana replay measures pairs for which no checked window contains both centroids. Its cap counter requires at least 20 m of common edge. The two counters overlap. These are possible exclusions before land and terrain checks, not proven lost ski sites.

The pinned western loss audit documents at least **39** previously eligible over-cap combinations in Idaho, including 35 at Schweitzer and two each at Selkirk and Pine Creek. Same-name counts there remain unknown. The 16 outside-grid records in three Pacific Northwest cells were counted before private status, so they give no defensible count of lost private groups. Where discarded parcel links are absent, the number of affected groups is unknown. Existing tiers are unchanged.
