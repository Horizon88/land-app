# Baker · native replay and public checks · 2027-01-02

This follow-up supersedes the missing-cell and missing-card notes in the previous review. All three layout hashes match the frozen eor123 summaries. All have the same unique high cell inside the retained polygon. No role, score, floor, route, land classification or coverage claim changes.

## Reading the data

- The native composite used Northeast Gaps, Malheur and Upper John Day in sequence. Verification covers the **cropped, masked native samples per layout**, not whole source TIFFs. Each tile was removed before fetching the next. The transient composite was used for extraction only after all three checks. Coordinates are pixel centres. Apply the six affine coefficients in high.json to (column + 0.5, row + 0.5) for EPSG 26911.
- Each cells.json row gives source row and column, D8 entry row and column, chainage of the nearest descent point to that entry (m), slope and downhill aspect (degrees clockwise from north for aspect), source elevation, entry elevation, nearest descent elevation, source minus descent elevation (all m), and USFS tree cover (%). Entry means first touch of the 50 m buffer, including self. Segments follow the projected descent in 100 m bins, including its endpoint. Arrays give minimum, arithmetic mean and maximum. Aspect uses a circular mean. Canopy pixels are about 30 m, sampled at 1 m cells. The 1,820 cells are a terrain screen. Forecast-zone coverage does not resolve avalanche paths.
- GNIS Oregon Summit within 10 km, ordered by WGS84 distance from the high cell. The existing z12 Terrarium profile uses a 2 m observer above modeled ground. Modeled elevations are estimates. Mount Ruth is the nearest strictly clear uphill profile. Columbia Hill's 0.199636 m obstruction is marginal. Red Mountain and Elkhorn Mountains have near-coincident coordinates and over 24 m modeled obstruction. Elkhorn Peak is farther. The displayed 2,603 m is the named OSM node elevation, distinct from the terrain sample. © OpenStreetMap contributors, ODbL. Photo status is unknown. The Commons title query returned a busy error inside HTTP 200. No named image was verified in the geographic results. Flickr CC searches included both Mount and Mt Ruth in Oregon. No substitute mountain, image file or generated view.
- Corrected GLO section 28 returned 401. No further request. MLRS acquisition and ROW searches used a 50 m buffer envelope, DSL 2 km for adjoining land. No mapped hits. The previous USFS project denial remains in force. Public catalogue searches cannot establish exchange history. No county road or easement layer identified by the service-name and item searches. Reservations, deeds, county restrictions, indirect resort control and subdivision status remain unresolved.
- winter.json keeps the independent ODOT gap separate from the TIGER chain. Agency proximity within 20 m and district coverage do not document a right, maintenance responsibility or legal road status. The long single-line query failed, so the maintenance extent was queried once and intersected locally. Unit 5301 meets the last segment only. EDW and MVUM timed out. No verified OSV designation or winter service level. Sale checks use exact in-memory codes after matching all six geometries. Page text is limited and cannot establish sale status. Requests give UTC dates, errors and backoff. Previously denied hosts were not revisited for listings.

## Checks

Run from repository root with the project environment and Chrome.

    PYTHONPATH=scripts python -m pytest -q data/snowrecon_us_baker126 data/snowrecon_us_baker125
    node data/snowrecon_us_baker126/browser.cjs

The archived acquisition functions in recover.py are separate from offline tests. Do not repeat blocked requests. With PYTHONPATH=scripts, publish() updates the existing package JSON from these ledgers. The merged dossier navigation stays registered under us-eor123.
