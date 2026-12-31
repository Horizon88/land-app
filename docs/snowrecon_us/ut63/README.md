# Utah follow-up, 31 December 2026

The six Plot Swipe panels report evidence only. They do not change scores, claims or tiers. The handoff file lists outstanding county questions for the next batch. No inquiry was sent.

## Weber, rank 151

The county comparison repeated the 77-reference screen and separately tested the Powder Mountain control. The three lots have one normalized recorded identity and full mailing unit. The fresh adjacent-parcel query returned the same ten keys as the prior ledger, including the three subject lots. Each contact retains the original lengths, depths and areas. The layout references point to the exact 1 m measurements in the parent PR. Among the three independently measured options the single 230110005 uses the fewest lots clearing terrain and mapped road reach. A mapped connection does not establish a legal crossing or winter service.

Neither exact identity nor complete mailing unit matched the county references or the 178 selected Utah IRS records. Selection covers subsection 07, NTEE N68 and names matching operating ski areas or operators. One exact name in the broader 13,283-row file falls under subsection 03 with no corresponding unit match. It establishes neither identity nor ski affiliation. The Ogden Valley zoning query gave no intersecting features. Neither a blank subdivision field nor distance from a mapped operating area clears a site.

The county improvement counts and clipped Microsoft footprints conflict with the state house indicators. Keep the warnings until verified. The valuation comparison uses positive market dollars per hectare in the same county and property class. Two totals trigger the absolute warning despite all ratios being below 3×.

The GLO extract is limited. Follow the two section searches to check original grants and reservations, then obtain title and access instruments. The federal mineral layer intersects the single and the intersecting oil and gas record is closed. The access ledger reports crossing classes in route order. No county priority line was within 5 m. The terminal UDOT segment carries a seasonal exception. No current sale was verified from the dated inventory.

## Rich, Wasatch and Sevier

The single Rich retry with system trust failed. See the dated error and separate parcel groups in handoff.json. Rich zoning applies only to the prior trimmed footprint. The Wasatch map services timed out and the state layers lacked the fields needed to compare identities. Subdivision counts are building indicators across records with the same subdivision label. Resort affiliation remains unknown.

All four new ranks missed the R0 fit requirement before terrain work. In particular the Wasatch fit stays below 0.4 at full precision. No new lidar, substitute resolution or inherited terrain result was used.

## Reproduction

Run `node scripts/snowrecon_ut63.cjs` to replay the pinned ranking and `python -m pytest -q tests/test_ut63.py` for offline checks. Run `node tests/ut63_browser.cjs` with Playwright and Chrome for both viewport sizes. For a new authorized acquisition set SNOW_NEIGHBOUR_WORK to a fresh private scratch directory and run `python scripts/snowrecon_ut63.py collect` on macOS. This includes one certificate-verified Rich attempt. Use `publish` to reuse that run without repeating the request. Retain shared tiles. Run totals and disk samples are in run.json.
