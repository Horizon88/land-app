# Utah pair audit · 1 January 2027

All distances are metres except travel. Both sites remain held. Source keys refer to the linked [source index](README.md).

## Cache neighbours

Shared edges against both originals. A dash marks self. All distances are from one SGID export.

|Parcel|16-012-0001|16-012-0004|Identity|Action|
|---|---:|---:|---|---|
|16-011-0002|1603.6813646192138|0.0|same_block|test third|
|16-011-0004|0.0|809.5543851556454|same_block|test third|
|16-011-0005|0.0|0.0|other_owner|zero edge|
|16-012-0001|—|1615.67563702613|same_block|original|
|16-012-0002|1600.9205741790906|0.0|same_block|test third|
|16-012-0003|0.0|1509.4908040422304|same_block|test third|
|16-012-0004|1615.67563702613|—|same_block|original|
|16-012-0005|0.0|1188.5006466636494|other_owner|outside block|
|16-015-0001|0.0|1209.3925487843487|other_owner|outside block|
|16-015-0002|0.0|0.0|unknown|zero edge|
|16-084-0005|2.2498999999952503|0.0|other_owner|outside block|
|16-085-0003|19.7279182036506|0.0|same_block|test third|
|16-085-0004|1613.953169426289|0.0|other_owner|outside block|

## Cache · add one lot at a time

Diagnostic only. Each linked native grid record includes its own floor fit, windows, stop counts, steep and avalanche exposure. Road columns show the gap at the best supported return and at the nearest qualifying stop.

|Third|Return|Road|Nearest|Days|Capacity change|Steep %|Longest >35°|Exposure m²|Cat + return clear|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
|Original|269.721435546875|627.4230621216215|244.09565551340071|6.1481242730061645|0|See package|See package|See package|See package|
|[16-011-0002](16-011-0002.json)|269.721435546875|627.4230621216215|244.09565551340071|7.8635120197044115|1.715387746698247|5.925088713413672|130.97056274847716|10511|True|
|[16-011-0004](16-011-0004.json)|269.721435546875|627.4230621216215|244.09565551340071|4.789909938392|-1.3582143346141642|4.7945555953538355|95.48528137423858|10511|True|
|[16-012-0002](16-012-0002.json)|269.721435546875|627.4230621216215|244.09565551340071|6.1481242730061645|0.0|2.4323973531990344|95.48528137423858|10511|True|
|[16-012-0003](16-012-0003.json)|269.721435546875|627.4230621216215|244.09565551340071|6.1481242730061645|0.0|2.4537919888046282|95.48528137423858|10511|True|
|[16-085-0003](16-085-0003.json)|269.721435546875|627.4230621216215|244.09565551340071|6.1481242730061645|0.0|5.749577218749806|195.16147160748727|10511|True|

## Cache · title, winter and travel

|Check|Observation|
|---|---|
|Recorded class|One ranch entity, complete tuple shared on both lots|
|Exchanges and title|No mapped state sale, acquisition or USFS exchange. No indexed patent hit across five sections. Deed limits and reserved rights unknown.|
|NCED, UGRC, PAD-US and county open space|0 m² mapped, hence 0 m on in-pair routes. Holder, terms and unrecorded burdens unknown.|
|Sale|Unknown. No listing within 250 m in the four snapshots below.|

|Source|Refreshed|Checked|Hits|
|---|---|---|---|
|docs/listings.json|2026-12-29|2027-01-01|0|
|docs/shards/usa.f35600fb9e64cf7231c24dc15cb9c85ae3896896618d744f0bdddba1b3d2e10d.json|2027-01-01|2027-01-01|0|
|data/raw/redfin_akmt_rest.json.gz|2026-12-30|2027-01-01|0|
|data/raw/redfin_us_rest.json.gz|2026-12-30|2027-01-01|0|

|From supported stop|Length|County within 12 m|UDOT within 12 m|Rights|Winter|
|---|---:|---:|---:|---|---|
|Private 16-012-0001 B1|627.4230621216215|0|0|unknown|unknown|
|S1400|18866.217050739848|10132.823167905266|9.448801649439657|unknown|unknown|
|S1200|33.35956509887267|33.359565098900255|33.359565098900255|unknown|unknown|

|Travel|km|
|---|---:|
|strip|8.6|
|public|28.6|
|airline|36.2|
|major|76.4|
|town|14.7|
|city50k|31.1|
|city100k|76.7|

## Summit · SGID gap and adjoining crossings

|From|To|Parcel|Length|Class|Public evidence|
|---:|---:|---|---:|---|---|
|0.0|285.5990501444915|CD-728|285.5990501444915|same_block|—|
|285.5990501444915|344.93799119261007|unmapped|59.338941048118556|unknown|—|
|344.93799119261007|353.134798781823|unmapped|8.196807589212938|unknown|state|
|353.134798781823|374.7459989222634|unmapped|21.611200140440417|unknown|—|
|374.7459989222634|754.304125640494|CD-727|379.5581267182306|same_block|—|
|754.304125640494|754.9819544624644|CD-727|0.6778288219703654|unknown|state|
|754.9819544624644|755.6619144467996|CD-727|0.6799599843352553|unknown|PAD-US USFS, state|
|755.6619144467996|776.4372393561127|CD-727|20.7753249093131|unknown|PAD-US USFS, sma, state|
|776.4372393561127|822.3593132917268|unmapped|45.922073935614094|public|PAD-US USFS, sma, state|

### Alternate county geometry within the gap

Overlapping editions are independent observations. Do not add the lengths.

|Layer|Parcel|Metres|Identity|
|---|---|---:|---|
|ParcelService|CD-728|12.11631989198071|same_block|
|Parcels|CD-727|0.0014294790066560566|same_block|
|Parcels|unidentified|89.14551929876059|unknown|
|TaxParcels|no intersection|0|unknown|
|Parcels_for_Affordable_Housing|unidentified|89.14551747310557|unknown|
|Parcels_for_Affordable_Housing|CD-727|0.001431304661687435|same_block|
|Parcels_for_Affordable_Housing_Weighted|unidentified|89.14551747310557|unknown|
|Parcels_for_Affordable_Housing_Weighted|CD-727|0.001431304661687435|same_block|

## Cache · rule10_unresolved_free_sources_exhausted

|Area|County|Observation|Original sources|Missing evidence|a · planning|b · filings and permits|c · geometry|Result|
|---|---|---:|---|---|---|---|---|---|
|Powder Mountain|Cache|1|Cache current parcels and #659 historical check + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Powder Mountain|Weber|1|Weber GeoGizmo and parcel viewer + SGID|incomplete entity or mailing evidence|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Powder Mountain|Weber|2|Weber GeoGizmo and parcel viewer + SGID|incomplete entity or mailing evidence|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Powder Mountain|Weber|3|Weber GeoGizmo and parcel viewer + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Powder Mountain|Weber|4|Weber GeoGizmo and parcel viewer + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Powder Mountain|Weber|5|Weber GeoGizmo and parcel viewer + SGID|incomplete entity or mailing evidence|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Powder Mountain|Weber|6|Weber GeoGizmo and parcel viewer + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Powder Mountain|Weber|7|Weber GeoGizmo and parcel viewer + SGID|incomplete entity or mailing evidence|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Powder Mountain|Weber|8|Weber GeoGizmo and parcel viewer + SGID|incomplete entity or mailing evidence|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Snowbasin|Weber|1|Weber GeoGizmo and parcel viewer + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Snowbasin|Weber|2|Weber GeoGizmo and parcel viewer + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Snowbasin|Weber|3|Weber GeoGizmo and parcel viewer + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Snowbasin|Weber|4|Weber GeoGizmo and parcel viewer + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Snowbasin|Weber|5|Weber GeoGizmo and parcel viewer + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Snowbasin|Weber|6|Weber GeoGizmo and parcel viewer + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Snowbasin|Weber|7|Weber GeoGizmo and parcel viewer + SGID|incomplete entity or mailing evidence|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Snowbasin|Weber|8|Weber GeoGizmo and parcel viewer + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Snowbasin|Weber|9|Weber GeoGizmo and parcel viewer + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Snowbasin|Weber|10|Weber GeoGizmo and parcel viewer + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Snowbasin|Weber|11|Weber GeoGizmo and parcel viewer + SGID|missing mailing tuple|Cache.json + CacheNotices.json + boundaries.json + whisper.json + weber.json + ocr.json|permit.json + no listed parent identified + NEPA 403|Cache.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|

## Summit · rule10_unresolved_free_sources_exhausted

|Area|County|Observation|Original sources|Missing evidence|a · planning|b · filings and permits|c · geometry|Result|
|---|---|---:|---|---|---|---|---|---|
|Park City Mountain Resort|Summit|1|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|2|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|3|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|4|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|5|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|6|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|7|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|8|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|9|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|10|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|11|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|12|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|13|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|14|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|15|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|16|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|17|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|18|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Park City Mountain Resort|Summit|19|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Deer Valley Resort|Summit|1|Summit 2024, ParcelService, Parcels, TaxParcels and housing + SGID|missing mailing tuple|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Deer Valley Resort|Summit|2|Summit 2024 + #664 spatial audit + SGID|no serial or unique two-way polygon join|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Deer Valley Resort|Summit|3|Summit 2024 + #664 spatial audit + SGID|no serial or unique two-way polygon join|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Deer Valley Resort|Summit|4|Summit 2024 + #664 spatial audit + SGID|no serial or unique two-way polygon join|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
|Deer Valley Resort|Summit|5|Summit 2024 + #664 spatial audit + SGID|no serial or unique two-way polygon join|Summit.json + SummitNotices.json + summitPlans.json|summitPermit.json + EDGAR 403 + NEPA 403|Summit.json operating + Utah ski areas, permit unknown|rule10_unresolved_free_sources_exhausted|
