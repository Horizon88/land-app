# Eight native replays · 2 January 2027

**One existing route reproduced. No new verified lead.** The primary link in the PR opens the selected Plot Swipe card. The eight outlines show the measured unions. The prior two-lot route remains the smallest supported choice.

## Ravalli County, Montana

Rank 65 plus M38 reached 163.6060791015625 m from 126.98770147974687 m above the floor. The mapped road is 359.27110475571095 m from the stop. Of 182,200 endpoints, 45 qualify. M38 carries 142.48599823314743 m of descent and 138.76520316563779 m of cat track. This is the same line as [the two-lot replay](../report-ready/ravalli/stop-100.json) in #704, with the same 1608.4416198093156 m floor. The smaller layout supplies 8.511692958363282 days. The four-lot estimate of 9.474365309533407 days gives no additional floor credit.

* Resort and club checks remain unresolved. [The parcel checks](../mtqueue111/control.json) cover all four. There is no direct operating, reference entity, mailing, subdivision, built or high-value match. The nearest [mapped ski area](../report-ready/ravalli/ski.json) in the published window was 7319.967881854982 m away. Indirect control and unmapped subdivisions remain unknown.
* The [Q6 neighbour records](../mtqueue111/neighbours.json) and [outer ring](../mtqueue111/outer.json) support a single recorded block. Legal entity type is unknown. Both tracks avoid sustained steep ground. The four lots have 2.1343249215306868% over 35°, longest stretch 76.36753236814714 m, and 16,941 m² of potential overhead source terrain. Avalanche safety is unknown.
* The [existing access and title evidence](../report-ready/ravalli-163.md) still holds. The descent crosses 142.48215089948712 m of conservation easement and the cat track 138.76176804651283 m. Permission, deed and exchange terms, passage along the private road, winter service and sale status are unknown. Travel distances in km accompany each measurement. This is a steep review with a hold.
* Rank 56 plus M42 returned 147.9609375 m, short by 2.0390625 m. It starts 44.985198910878125 m below the governing floor, so there is no discretion. The six other additions supply neither track nor a missing gate. Their original floors govern. Any extra days or changed combined fits are diagnostic only.

## Coverage and ordering

[Population](population.json) retains 3,377 source observations from the four merged regional inventories. Counts include repeat citations, exclusions and unknowns. They are not counts of distinct sites.

| Source | Observations |
| --- | --- |
| #691 | Idaho 192, Washington 130 |
| #692 | Utah 1,399 |
| #693 | Wyoming 129, Oregon 187, Nevada 13 |
| #696 | Montana 1,327 |

[Follow-ups](followups.json) retain 180 additional observations from #700, #702, #703, #706, #712, #717, #737 and #748. The latter two were read from the #771 integration. The [parent table](parents.json) gives the explicit starts and own floors from #701 and #706. The scope is the published regional queues. Unknown starts, ownership gaps and unmeasured records cannot establish eligibility. No coarse estimate is counted as a measurement.

* In Idaho, #622 already measured the matching Bonner pair and the third record differs. #700 exhausted Kootenai. Idaho County has zero shared edge on both contacts and also misses capacity. Washington's King comparisons include contact-only records and an already measured pair. Wyoming 16490302813000 also fails transport. The Oregon 11–22 queue remains pending. Elko and ownership gaps stay excluded.
* The later Utah returns include the unresolved Wasatch block, the Morgan vertical miss and the frozen Weber comparison. The five-station comparisons in #759 do not supply a floor. No Alaska, Baker, Utah ring or plateau work, new ranks, frozen package edits or final discretion reopenings.
* Of 40 Montana parents with stop evidence, 19 met the single-return screen. Four were already at five lots. Four had no documented untried one-lot addition, including the Q3 pair and trio and rank 51's existing comparisons. The remaining 11 supplied 40 untried direct additions in [the #706 graph](../queue112/blocks.json). Multi-step alternatives stay in that graph. Q6 aliases resolve against retained union centroids, then exact lot sets are compared against prior measurements. Each measured addition shares positive edge after the per-source 5 m width and depth rule.
* Preference went to the smallest verified layouts, then longer shared edge, taking one per addition with published parcel flags first. M40 lacks a complete flag row. The eight-layout cap leaves 32 direct comparisons pending, including M40. No negative inference extends beyond measured footprints.

## Controls and retries

[Guard checks](controls.json) use #765 at cfca4d54605a49179c533a87592516c6551b18a9. The two 180496 combinations reproduce 150.232666015625 m on lot 28. Lot 20 contributes zero return track and no missing road reach. Holding the hypothetical floor fixed, the pairs already supply 3.417159437465631 and 3.1433090007524584 days. Both pairs have five stations. The route alone also has five, with the sixth 60.857027 km away. Start clearance is unknown. No replay or discretion here.

Sweet Grass first, north and west remain together for the benchmark. West raises capacity from 4.742419609834572 to 7.797399069314837 days. The mapped cat, tracked and return lines have zero length on west. Road reach is unchanged. Under the clarified rule west counts in the three-lot capacity comparison but cannot change the governing floor. The pair and trio both give 2236.420707153126 m. Return 482.558837890625 m, vertical 804.4054647218741 m, steep review. Sweet Grass and Adams affiliations remain unresolved.

The [photo retry](photos.json) covers 36 reported or picked records for 23 summits. Sweet Grass is separate in #778. Previous Peakbagger and SummitPost access denials were respected. NPS returned 202. Commons proximity queries returned 206 files with no verified summit match and stopped on the second 429. All 36 remain unknown.

## Reproduction

Use the project Python environment and the existing pinned ledgers. Run the offline checks from the repository root.

```sh
python -m pytest -q tests/test_sweep122.py tests/test_mt121.py
node tests/sweep122_browser.cjs
```

For acquisition, use the marked .west/usac-scratch directory as an absolute SNOW_NEIGHBOUR_WORK and scripts on PYTHONPATH. The functions in scripts/snowrecon_sweep122.py run in order acquire(), measure(), photos(), publish(), finish(). The cached S2/S2-P calibration must populate cal.log before publication. Native TIFFs were read one at a time and released in memory. The first request identified EPSG 26911 rather than the analysis grid's 32611. It is included in the meter. The [identity audit](native.json) reproduced the #701 digest with zero differing samples and no missing required cells. The frame metadata is archival. Current disk measurements are in [the request log](log.json) and [cleanup record](disk.json). The #689 search used the aligned 3 m grid derived from those native samples, enumerating 1,376,594 endpoints across eight layouts. Shared data was retained. The known global dossier stop on snowrecon_b71_r16.html is outside this lane.
