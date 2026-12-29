# Western assemblies

Open `index.html#snowrecon-mtidwy-assemblies` in Plot Swipe. Use `?plot=ASM-…` before the hash for an individual card. White lines include the boundaries between sections. Variants can share ground.

Of 68 seed cards with an R0 fit, 52 yielded new groups. Twelve had no new connected unit, three did not clear the private-land or county checks and one lacked an unambiguous single polygon. All 117 Bitterroot rows were excluded (92 missing fits and 25 floor failures). The combined Wyoming and Idaho backup index is pinned to the #217 revision in seeds.json. Only published rows are seeds.

The bounded search queries the seed's source in a 2 km envelope. It branches at each eligible first addition, then extends each branch greedily to at most five parcels. Each addition must share at least 20 m with one member. The search rejects public fee overlap, tribal intersections and ambiguous or disconnected shapes. It favors exact Forest Service frontage, then proximity within 50 m, shared edge length and area. Existing groups and supersets of existing passes are referenced in report.json under also_in. Repeated variants are evaluated at the first seed only.

The 525 unique groups produced 113 passes at 13 sites (transitive parcel overlap), 26 discretion, 35 near, zero unverified and 351 failures. Plot Swipe includes all non-failures and one highest-scoring rejection per seed with failures. All outcomes, member polygons and measured edges are in assemblies.json. Of 340 groups within 50 m of Forest Service land, 59 passed. Exact fee contact measured zero across these independent boundary datasets. No group met the 75% inholding test. Proximity does not establish access, winter road status or permission to operate.

The shared gates use the seed's original R0 fit, a common aligned 10 m 3DEP grid, TIGER roads and the private tracked model. Discretion requires one eligible miss of at most 5 m and all remaining gates passing. The card gives the measured value and gap. Storm estimates refer to the seed station.

Run `python scripts/snowrecon_mtidwy_assemblies.py check` offline. For a rebuild fetch the pinned commit, prepare the upstream sweep caches and run the same command with `build`. plan.json logs tile gaps at preflight. Below 5 GiB free only cached terrain is eligible. The run used in-memory crops, streamed missing tile ranges and retained no DEM mosaics. report.json records free space and scratch in bytes.
