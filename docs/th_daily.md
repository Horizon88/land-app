# Thai distressed run · 2027-01-01

13368 Thai land and house listings tracked.

## Sources

| Step | Status | Rows | Note |
|---|---|---|---|
| propertyhub | ✅ ok | 2185 scraped / 2162 held | by province: [('Chiang Mai', 508), ('Prachuap Khiri Khan', 499), ('Surat Thani', 286), ('Chiang Rai', 274), ('Nakhon Ratchasima', 271), ('Phuket', 126), ('Krabi', 86), ('Trang', 36), ('Phang Nga', 31), ('Chumphon', 21),  |
| fazwaz-south | ✅ ok | 745 scraped / 619 held | by province: [('Phang Nga', 82), ('Songkhla', 80), ('Nakhon Si Thammarat', 80), ('Koh Samui', 63), ('Phuket', 58), ('Krabi', 56), ('Chumphon', 44), ('Koh Phangan', 36), ('Koh Lanta', 34), ('Koh Yao', 29), ('Trang', 20),  |
| dotproperty | ✅ ok | 5344 scraped / 3781 held | merged: 3779 new DotProperty rows (1492 dropped as FazWaz dupes); total 212823 / by province: [('Prachuap-khiri-khan', 1121), ('Phuket', 1042), ('Surat-thani', 650), ('Phangnga', 479), ('Krabi', 306), ('Nakhon-si-thammar |
| bam | ⛔ incomplete · 18d FAILING | 0 scraped / 3255 held | FAILING FOR 18 CONSECUTIVE DAYS. not merged, kept the old rows: land: HTTP Error 403: Forbidden; commercial: HTTP Error 403: Forbidden; condominium: HTTP Error 403: Forbidden |
| thailand-property | ⏸ off |  | its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up) |
| clean | ✅ ok |  | countries now: [('Croatia', 31721), ('Thailand', 24192), ('UAE', 22305), ('Japan', 21239), ('USA', 20202), ('Philippines', 18393), ('Paraguay', 12884), ('Italy', 7352), ('Uruguay', 6379), ('Canada', 5093), ('Cyprus', 508 |
| history | ✅ ok |  | history 2027-01-02: 231506 URLs tracked, +155 new, 3 price changes / enriched 212815 listings; distress changed on 2174 |
| companies | ✅ ok |  | th_company_lookup: nothing to look up |
| pressure | ✅ ok |  | 46 TH-MRDVWE phetchabun $6,889: bank NPA (forced sale); 1720 days on the market; listed by 2 agencies / 46 TH-DRRDS3 kanchanaburi $28,167: bank NPA (forced sale); 1720 days on the market; listed by 2 agencies |

## Alerts: they just blinked

- [พาน เชียงราย, Chiang Rai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-3GK91N) · ฿2,890,000 ($80,278) · 3.06 rai · pressure 51 · **pressure 26 -> 51; price cut 27.7%** · price cut 27.7%; 550 days on the market; listed by 2 agencies
- [หนองเสือ, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-V74V0J) · ฿789,000 ($21,917) · 1.01 rai · pressure 34 · **pressure 0 -> 34** · bank NPA (forced sale); listed by 2 agencies; 28% of the area's price per m²
- [พนมสารคาม, Chachoengsao](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-33HDD6) · ฿3,887,000 ($107,972) · 15.62 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 4% of the area's price per m²
- [เมืองราชบุรี, Ratchaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-7M6EN9) · ฿650,000 ($18,056) · 0.25 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording

## New today

- [เมืองนครราชสีมา นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-JRFRHX) · ฿915,000 ($25,417) · 0.92 rai · pressure 20 · urgent-sale wording; listed by 2 agencies

## Candidates to check by hand

- [ท่าวุ้ง, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SQC01T) · ฿1,332,000 ($37,000) · 2.67 rai · pressure 63 · price cut 20%; bank NPA (forced sale); 1720 days on the market
- [ชัยบาดาล, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-98VAHK) · ฿504,000 ($14,000) · 2.0 rai · pressure 63 · price cut 21.3%; bank NPA (forced sale); 1720 days on the market
- [พาน เชียงราย, Chiang Rai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-3GK91N) · ฿2,890,000 ($80,278) · 3.06 rai · pressure 51 · price cut 27.7%; 550 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TWMWQ8) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SZD8P0) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2B0D4K) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-20HE6Y) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2KW94M) · ฿253,000 ($7,028) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QKHHAD) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MRDVWE) · ฿248,000 ($6,889) · 1.96 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ห้วยกระเจา, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DRRDS3) · ฿1,014,000 ($28,167) · 2.41 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-H2VG2C) · ฿840,000 ($23,333) · 1.0 rai · pressure 46 · bank NPA (forced sale); 1283 days on the market; listed by 2 agencies
- [หนองเสือ, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-4JPZ34) · ฿853,000 ($23,694) · 1.01 rai · pressure 46 · bank NPA (forced sale); 525 days on the market; listed by 2 agencies
- [คลองหลวง, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-A20ZAF) · ฿6,253,000 ($173,694) · 0.99 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MA7JRP) · ฿183,000 ($5,083) · 0.26 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
