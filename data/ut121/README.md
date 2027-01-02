# Utah forest corners · v21.21

**No verified lead.** This is a bounded survey of the Wasatch Plateau, Tushars and Markagunt–Aquarius county group from ut85. Coverage gaps and unverified ownership remain open. Sweet Grass and Adams remain unresolved.

## Prior sites

[Part 0](prior.json) records zero qualifying layouts on #768. Four Weber layouts were measured. Of 20 Uintas layouts, 15 were shortlisted, eight measured, six lacked a product and one had partial coverage.

[Earlier work](backlog.json) includes the two Iron pairs and both three-lot extensions. Each cached native return was 149.181396484375 m, short by 0.818603515625 m. Ownership is still unverified. The two previous Eagle Point exclusions stand. Across the eleven ut94 anchors there were 97 adjoining contacts.

A broader service search located Sevier's public tax layer. We compared normalized entities and complete mailing tuples in memory against the [nine prior rings](prior-ring.json). All nine anchors had usable records. Of 19 matching contacts, some were reciprocal. The [54 anchor-based pair and trio attempts](prior-blocks.json) used a common SGID export. Nineteen lacked a positive retained edge and 35 failed their own snow fit. None advanced to a new native check.

## Corner search

The [inventory](inventory.json) covers 2,867 records retrieved within 10 m of a 3 m simplified PAD-US USFS edge. We checked distance against the original line. Garfield timed out on the first extent and returned 1,015 parcel keys across four smaller requests. All coordinates in county extent files are EPSG:32612.

| County | Records | 10 m estimates | Five stations | Anchors | Contacts | Layouts | Native shortlist |
|---|---:|---:|---:|---:|---:|---:|---:|
| Sanpete | 198 | 70 | 0 | 4 | 5 | 4 | 3 |
| Sevier | 870 | 144 | 13 | 6 | 31 | 34 | 9 |
| Piute | 55 | 16 | 0 | 3 | 6 | 3 | 0 |
| Beaver | 128 | 28 | 51 | 5 | 113 | 5 | 0 |
| Iron | 601 | 21 | 1 | 8 | 111 | 8 | 2 |
| Garfield | 1,015 | 41 | 107 | 4 | 31 | 4 | 1 |

We set aside 1,111 prior or excluded records, 99 without usable IDs and 147 beyond 5 m of the edge. Of 1,510 discovery fits, 422 qualified, 913 failed and 175 were near misses. All 172 five-station positions have the sixth-station distance in km. We used cached terrain first and filled up to 16 missing windows per county by qualified fit and area. The 1,190 remaining coverage gaps are unresolved. No R0 mask or return-bottom floor cutoff was used.

[Blocks](groups.json) start with the top three proxies per county (five in Sevier) prioritizing a qualifying fit and a high point at the floor, plus the strongest raw proxy. Three sampled Iron identifiers describe the same footprint. They remain visible and unresolved. We also checked the nearest eligible parcels to operating runs or lifts at both mountains and the largest three eastern Iron parcels east of 113° W.

Of 297 contacts within 5 m, 18 matched, ten differed, three matched only in part, 36 were another land class and 230 lacked a verified comparison. SGID classification alone gives no ownership link. The other county catalog searches did not establish comparable current entity and postal records. We retained single lots and added only positive-edge matches, checking each lot with permitted_footprint() before fitting the retained union. Public strips within the width and depth tolerance stay in place. Wider or deeper parts are trimmed individually.

[Layouts](layouts.json) contains 30 singles, 12 pairs and 16 trios. Each includes a retained outline, own fit, proxy, lot flags and seven travel distances in km. The proxy ranks checks only. Thirty-two failed the fit, three were near misses and 23 qualified on fit alone. We took up to one single and one multi-lot layout per anchor, ordered by the proxy with a cap of 15. The [native results](results.json) use the USGS project index and original 1 m cells, TIGER roads and #689 stop enumeration. The two initial sparse TIFF header failures are retained in attempt.json and attempt2.json. Reading the remote image directory at its actual offset allowed the affected checks to continue.

All 15 native windows had complete required coverage. The longest return was 118.660400390625 m in Iron, 31.339599609375 m short. Its start was 425.7125083773799 m below the site floor. No measured layout had a qualifying stop or discretion case. None of the four measured Sevier pairs increased the return over its original lot.

| Layout | Longest return (m) | Shortfall (m) | Start minus floor (m) |
|---|---:|---:|---:|
| U01-1 | 12.462158203125 | 137.537841796875 | -323.1890498937755 |
| U02-1 | 60.672607421875 | 89.327392578125 | -404.56493426004226 |
| U02-2 | 60.672607421875 | 89.327392578125 | -404.56493426004226 |
| U03-1 | 25.847900390625 | 124.152099609375 | -524.3726462487875 |
| U03-2 | 25.847900390625 | 124.152099609375 | -524.3726462487875 |
| U04-1 | 50.934326171875 | 99.065673828125 | -285.92635718628753 |
| U04-2 | 50.934326171875 | 99.065673828125 | -285.92635718628753 |
| U05-1 | 34.306396484375 | 115.693603515625 | -421.6978389562755 |
| U05-2 | 34.306396484375 | 115.693603515625 | -421.6978389562755 |
| U07-1 | 91.2236328125 | 58.7763671875 | -610.5149742337644 |
| U08-1 | 80.236572265625 | 69.763427734375 | -310.2119957181394 |
| U09-1 | 78.54541015625 | 71.45458984375 | -437.2237144681394 |
| U20-1 | 52.316162109375 | 97.683837890625 | -714.8358726898255 |
| U28-1 | 118.660400390625 | 31.339599609375 | -425.7125083773799 |
| U29-1 | 96.648681640625 | 53.351318359375 | -454.6617271273799 |

## Land and access

OpenSkiMap proximity triggers inspection. We checked SGID polygons against 71 operating runs and 13 lifts at Brian Head and 46 runs and five lifts at Eagle Point. Two Beaver lots sort last as **not a lead: resort or club land**. Lot 0100040003 crosses 22 Eagle Point runs and a lift. Lot 0100040013 crosses one run. No absence of intersection clears a boundary. Other operating control, parent and development entities, club affiliations, owner type, deed limits, easements, legal winter access and sale status remain unresolved. No site was presented to or picked by Edmund in this run.

## Reproduction

Use the ut120 environment with data/ut121 on PYTHONPATH. For a fresh run use an empty output directory and the shared caches. Run lane121, the s2p90 calibration and control121, then services121, schema121, owners121 and blocks121. Run search121 collect and use backup only for a timed-out Garfield extent. Run rank121, fill121, corners121 run, corners121 run Iron Beaver focus, select121, then clean marked scratch with m.cleanup('corners'). Run native121 serially, m.cleanup('end'), report121 and node scripts/dossier_targets.mjs. The archived disk.json includes the schema and block requests, including the block-meter subset. Public inputs may change.

Use pytest on data/ut121 and node tests/ut121_browser.cjs offline. The cached controls include 70 identical hashes, S2 and S2-P, the #757 pair and trio and Yellowstone Club. M1 remains on, M1b and #411 off. No module, workflow, scoring, tier or Japan changes. The existing repository-wide Japan stop at docs/snowrecon_b71_r16.html is outside this lane.
