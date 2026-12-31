# Montana Rule 10 · 31 December 2026

**Sweet Grass remains unresolved.** No official operating permit polygon was available. The nearest OpenSkiMap operating footprint is 47379.91383112787 m from the benchmark trio and 48942.54483608275 m from Base + East. No distance waiver was applied. A decision on the proposed 5 km threshold would settle only the boundary question.

[Per-lot checks and remaining work](review.json) · [Survey indicators](survey.json) · [IRS and operating footprints](ranked.json) · [Incomplete fields](fields.json) · [One unsent request](edmund.md)

## What could be verified

- The DNRC service returned empty certificate of survey and subdivision fields for the four Sweet Grass parcels and six distinct parcels covering ranks 5–9 and the rank 6 pair. There was no instrument to group for a shared-plat or development count. Empty fields cannot prove the absence of a recorded plat. All ten have positive land assessments. Only rank 8 has a positive building assessment. Existing valuation flags remain in place.
- The [#505 method](../snowrecon_us_club60/README.md) was rerun with the benchmark first. All ten candidates had no exact name or complete mailing match among 218 Montana organizations, consistent with the earlier cadastral screen. No candidate overlapped or fell within 5 m of an operating footprint. The three Yellowstone Club controls still matched and sort last. Operating polygons take precedence over the fixed 25 m run and lift buffer. Each published site uses its own parcel set. The #466 pair is also shown separately.
- T3 preview navigation to the Montana property card for 40111708101010000 failed with ERR_CONNECTION_TIMED_OUT before the app loaded. A separate browser confirmed the timeout. No JSON endpoint could be verified. The public page pattern alone is recorded. No history or transfer details were retrieved and no prior-owner comparison is claimed. The transfer matcher is tested with synthetic current and prior interests. A manual review of the four Sweet Grass parcels is requested. Officers and parents remain unverified. No SEC request, login, signup or outreach occurred.
- The Elko public card has three ownership percentage entries but only one complete mailing locality line. Separate full mailing tuples cannot be assigned to all interests. Bonner's parcel service supplies a legal description but no mailing fields. Neither incomplete case counts as a negative match.

## Replay

Start at the repository root with a fresh private SG_WORK directory. Set PYTHONPATH to scripts and the data directories snowrecon_us_history62, snowrecon_us_club60, snowrecon_us_sweetgrass_rule10 and snowrecon_us_mt_cadastral. Run scope62.py, fields62.py, refresh62.py and decisions62.py in that order. The dated browser failure is a manual observation. Stop if a new instrument, source change or match requires review. Only anonymous outcomes leave memory. Remove the temporary map extracts after the run.

Run pytest on this directory and the #505 tests, including the pinned Madison and Weber exclusions. Run browser.cjs for the eight cards, Keep, Pass and saved pins at both viewport widths.

Disk started at 37 GiB free, with 35 GiB observed during acquisition and a 5 GiB guard. The two response meters totalled 1,027,568,349 bytes including the field replay, below 2 GiB. Temporary map scratch occupied 978 MiB. Shared tiles were preserved.
