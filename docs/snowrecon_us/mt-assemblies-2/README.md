# Montana assemblies, wave 2

**Zero new passing sites.** All 20 passing combinations extend #240 sites. The two groups counted by `distinct_pass_sites` are connected components within this wave. `extension_sites` counts components sharing a parcel with an earlier #240 pass. `new_pass_sites` counts the rest. `extensions` maps each passing card to the matching earlier IDs for its component. The eight discretion combinations remain separate from passes.

Run `python scripts/snowrecon_mt_assemblies2.py build` with the original Clearwater Montana mask and DNRC caches. The replay checks both routed and relief-rejected counts against the original Montana run. Each regeneration hash covers the corresponding ordered replay records. A clean build deletes scratch on success.

Pool a covers previously unpublished routes. Pool b requires a single relief reject with actual USFS fee contact. Pool c covers the remaining Montana window decks and Western inholdings. The Bitterroot deck is excluded. Missing fits and floor or steepness failures cannot seed assemblies. The first wave's seeds and assembly members are excluded from seed selection. Existing combinations and supersets of prior passes are credited under `also_in`.

All additions share at least 20 m with a member of the group. Groups contain at most five private parcels from one Montana county. PAD-US 4.0 non-private fee overlap and TIGER AIANNH intersections exclude parcels. Shared frontage measures boundary length on fee polygons. Nearby polygons within 50 m are flagged separately. Inholding requires 75% public frontage. No winter access is assumed.

The card deck includes every non-failure and at most one rejected example per seed. See the assembly audit for all measured groups. Site counts collapse passes that share parcels.
