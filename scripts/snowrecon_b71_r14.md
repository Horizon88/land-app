# Honshu survey 14

Registered on bdebef54 before computation. Audit every committed lane 10–13
vertical miss through 5 m, including lift gain, relief ceiling and either
return statistic. Allow exactly one deficit with every other test confirmed.
Retain exact figures. Never waive snow, road, votes or lift geometry.
Carry missing checks as unresolved. A road-only excess is road review, never
a lead. Other verdicts are survey pass, fail with margin and unresolved.

Beyond coverage means a required z17 key was absent at the lane 13 cut.
Classify keys separately as unseen, empty, partial or complete. Record
digests and retain prior voids. Check the primary's two empty keys once.
Do not treat undated empties as older than the Run 159 coverage check.
Deduplicate across municipalities. In descending former-resort base bands,
then Iwate, northern Tohoku, deep snow (upper quartile of pinned snow
margins) and the two alternate towns, maximize cases completed immediately
per key. Break ties by shared demand then tile ID. Record completions in
all belts. Unknown snow never substitutes for a gate. Use native DEM1A,
unchanged lane 13 gates and #668 permitted_footprint on separate sources.

Use fresh MLIT regional road and closure pages, Yamagata and Niigata
restrictions, town bulletins, ordinances, minutes, winter plans, tourism
and archived resort pages, and additional GSI historical photo series
for presence only. No imagery boundaries or contact. No title, purchase,
login, restricted maps or G空間. Count attempts, including failures.
At most 1500 native keys, 100 road keys, 40 other public requests, two
concurrent GSI requests, one network retry, no bypass, 6 GiB disk floor.
No Hokkaido or Run 161 members. No changes to rankings or earlier products.

## Offline replay after the public-land correction

The request log records the actual batch. Its seed lookup omitted lane 6.
Akinomiya in 湯沢市 had 199 cm at the attempted lift base. The corrected
priority list places 61 keys for its 65 cases first. They remain missing.
The correction is a counterfactual calculation and uses no extra requests.

Run scripts/check_snowrecon_b71_r14.py from the repository root. This reads
only published files and independently checks both orders. The lane 14
browser test covers the panels. The lane 10 browser test covers Plot Swipe.

For a full private replay start with the lane 12 and 13 scratch inventories,
the pinned public response files and the original tile caches. The published
responses and roads give the ordered used17 and used16 key lists. Restore
the public array as public/log.json and retain the matching file names.
Use the snowrecon_b71_r14_ scripts in this order, without fetch options.

1. Run legacy, controls, discretion and remainders. The last step adds five
   gain misses and 145 relief misses from the corrected footprints.
2. Run queue and greedy. Plan records both the actual selection and the
   corrected schedule. Run land, native and frontier on the recorded batch.
3. Run access, photos and evidence, then report. Recheck the product hashes.
   Each failed request stays in the log. No new downloads are needed.
