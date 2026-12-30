# Legal and winter access · 30 December 2026

No reviewed approach establishes both a right to cross and winter service throughout. A mapped case is a reason to request the instrument. Its polygon can describe an entire legal subdivision, including land far from the actual road.

| Site | Recorded approach | Winter evidence | What to resolve |
|---|---:|---|---|
| [Benewah](FSE-291-ID-49468D04D3066FF9.access.json) | 26.35 km | No verified plow distance along this path | Request reciprocal road case IDID105932189 and the four other authorized road files. Check exhibits, gates, transferability and permitted users. Ask ITD District 1 for SH-3's maintenance level and the road district for the local plow limit. |
| [Missoula](FSE-34-MT-26204E9DEC3F3986.json) | 22.36 km | MDT C000203N level 1 at the end. 22.34 km unknown | The county inventory covers part of the approach. Obtain acceptance records and current winter schedule for the entire route. |
| [Meagher](FSE-41-MT-8D1F445629539F15.json) | 5.60 km | MDT C000014E level 4 at the end. 5.38 km unknown | Survey the 353.07 m parcel gap and confirm rights across it. County inventory gives no usable access designation. |
| [Monte Cristo](FSE-MonteCristo-UT-17B604A7DF525E36.json) | 2.00 km | SR-39 seasonal closure, typically November to May or June. 1.99 km unknown | Check current gate locations and obtain recorded crossing rights for the private approach. The closure comes from the earlier pinned UDOT check. The live refresh returned HTTP 403. |
| [Boundary, two lots](FSE-359-ID-F3218DECFD50891F.access.json) | 22.47 km | Ends on plow assignment 3. 22.47 km unknown | Obtain the Forest Service grant and current motor-use orders, plus county confirmation of the turnaround. |
| [Boundary, one lot](FSE-359-ID-5670D8949325050E.access.json) | 16.96 km | Ends on plow assignment 6. 16.95 km unknown | Obtain grant exhibits, winter orders and evidence the road is open to third parties. |

## Reading the records

The two additional fields are `legal_access` and `winter_road_evidence`. They share a segment list so distances, road classes, section IDs, MLRS matches and winter evidence refer to the same stretch. Each source carries a URL, date and query. R2 records remain diagnostic. Existing tiers and travel distances are unchanged. The three pending Idaho records use sibling files and the pinned #377 geometry. Their lines appear when the Idaho registry lands.

* For 39 existing paths, preserve each source polyline and its length, including a separate off-network gap when reported. One disconnected path ends at the reachable stub. For the eight missing paths, use the shared TIGER 2025 graph. Boundary targets only assigned plow segments. Benewah targets SH-3 winter reporting. The five additional Idaho and Nevada paths reach a mapped highway only. Network routes are candidates for review. They do not establish passability, public access or the shortest winter trip.
* For linear inventories require at least 60 m of continuous agreement within 12 m. Split parcel and fee overlays at polygon boundaries, retain conflicting labels and prorate each source length by projected position. County inventory alone gives no right to cross. Taxable land is not conclusive proof of private ownership. PAD-US fee gaps remain unknown. Missing USFS road and MVUM responses timed out. Forest alerts returned HTTP 403. Verify maintenance levels, vehicle designations, season and district orders directly.
* Intersect each mapped segment with PLSS first divisions and road-related BLM MLRS rights-of-way and acquisitions. The section codes record the township, range and section traversed. Closed cases stay in the evidence. No case found means no relevant footprint in the queried layers. It does not rule out a separately recorded easement. No recorder or title search was performed.
* Winter priority goes from seasonal closure to documented absence of plowing to unknown to documented service. A zero unplowed distance means no stretch was positively identified as unplowed. The unknown total includes unresolved gaps. Distances on the Idaho cards in #377 are straight-line minima, distinct from these route lengths.

## Replay

Run `python scripts/snowrecon_access_rights.py /path/to/empty/scratch` from the repository with the shared TIGER and PAD-US archives and GIS dependencies. Live sources can change. The run used no elevation data. Scratch was 26 MiB including test artefacts, below the 300 MiB limit. Free space was 12 GiB at the start and 7.6 GiB during final checks.

Run `python -m pytest -q tests/test_access_rights.py` and `node tests/access_rights_browser.cjs`. The browser test uses the pinned Idaho registry for those three checks if the base lacks it. All other checks use the current checkout.
