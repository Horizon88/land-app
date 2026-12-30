# Thai distressed run · 2026-12-29

13244 Thai land and house listings tracked.

## Sources

| Step | Status | Rows | Note |
|---|---|---|---|
| propertyhub | ✅ ok | 2199 scraped / 2171 held | by province: [('Chiang Mai', 527), ('Prachuap Khiri Khan', 497), ('Surat Thani', 284), ('Nakhon Ratchasima', 275), ('Chiang Rai', 274), ('Phuket', 120), ('Krabi', 86), ('Trang', 36), ('Phang Nga', 32), ('Chumphon', 21),  |
| fazwaz-south | ✅ ok | 746 scraped / 618 held | by province: [('Phang Nga', 82), ('Songkhla', 80), ('Nakhon Si Thammarat', 80), ('Koh Samui', 63), ('Phuket', 62), ('Krabi', 58), ('Chumphon', 44), ('Koh Phangan', 36), ('Koh Lanta', 34), ('Koh Yao', 29), ('Trang', 20),  |
| dotproperty | ✅ ok | 5341 scraped / 3756 held | merged: 3764 new DotProperty rows (1504 dropped as FazWaz dupes); total 210785 / by province: [('Prachuap-khiri-khan', 1122), ('Phuket', 1032), ('Surat-thani', 651), ('Phangnga', 476), ('Krabi', 302), ('Nakhon-si-thammar |
| bam | ⛔ incomplete · 15d FAILING | 0 scraped / 3242 held | FAILING FOR 15 CONSECUTIVE DAYS. not merged, kept the old rows: land: HTTP Error 403: Forbidden; commercial: HTTP Error 403: Forbidden; condominium: HTTP Error 403: Forbidden |
| thailand-property | ⏸ off |  | its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up) |
| clean | ✅ ok |  | countries now: [('Croatia', 30059), ('Thailand', 24057), ('UAE', 22305), ('Japan', 21223), ('USA', 21205), ('Philippines', 18051), ('Paraguay', 12884), ('Italy', 7272), ('Uruguay', 6379), ('Canada', 5093), ('Cyprus', 496 |
| history | ✅ ok |  | history 2026-12-30: 227959 URLs tracked, +21 new, 1 price changes / enriched 210777 listings; distress changed on 2152 |
| companies | ✅ ok |  | th_company_lookup: nothing to look up |
| pressure | ✅ ok |  | 46 TH-DRRDS3 kanchanaburi $28,167: bank NPA (forced sale); 1718 days on the market; listed by 2 agencies / 46 TH-H2VG2C nakhon nayok $23,333: bank NPA (forced sale); 1281 days on the market; listed by 2 agencies |

## Alerts: they just blinked

- [หัวหิน ประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TTR3SZ) · ฿120,000,000 ($3,333,333) · 40.33 rai · pressure 31 · **pressure 6 -> 31; price cut 20%** · price cut 20%; 306 days on the market
- [เมืองร้อยเอ็ด, Roi Et](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-BCSGJ3) · ฿2,000,000 ($55,556) · 5.0 rai · pressure 18 · **pressure 0 -> 18** · urgent-sale wording; 45% of the area's price per m²
- [เขตหนองจอก, Bangkok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-WFWFSS) · ฿1,900,000 ($52,778) · 1.5 rai · pressure 18 · **pressure 0 -> 18** · urgent-sale wording; 15% of the area's price per m²
- [เขตประเวศ, Bangkok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-396V1W) · ฿4,900,000 ($136,111) · 0.15 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording
- [เมืองขอนแก่น, Khon Kaen](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-4V0DJC) · ฿11,940,000 ($331,667) · 3.0 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording
- [ธัญบุรี, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-VG2R4T) · ฿4,000,000 ($111,111) · 1.0 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording
- [เขตตลิ่งชัน, Bangkok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-FE6HCS) · ฿4,000,000 ($111,111) · 0.25 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording

## New today

Nothing today.

## Candidates to check by hand

- [ท่าวุ้ง, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SQC01T) · ฿1,332,000 ($37,000) · 2.67 rai · pressure 63 · price cut 20%; bank NPA (forced sale); 1718 days on the market
- [ชัยบาดาล, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-98VAHK) · ฿504,000 ($14,000) · 2.0 rai · pressure 63 · price cut 21.3%; bank NPA (forced sale); 1718 days on the market
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TWMWQ8) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1718 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SZD8P0) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1718 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2B0D4K) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1718 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-20HE6Y) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1718 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2KW94M) · ฿253,000 ($7,028) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1718 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QKHHAD) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1718 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MRDVWE) · ฿248,000 ($6,889) · 1.96 rai · pressure 46 · bank NPA (forced sale); 1718 days on the market; listed by 2 agencies
- [ห้วยกระเจา, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DRRDS3) · ฿1,014,000 ($28,167) · 2.41 rai · pressure 46 · bank NPA (forced sale); 1718 days on the market; listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-H2VG2C) · ฿840,000 ($23,333) · 1.0 rai · pressure 46 · bank NPA (forced sale); 1281 days on the market; listed by 2 agencies
- [คลองหลวง, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-A20ZAF) · ฿6,253,000 ($173,694) · 0.99 rai · pressure 46 · bank NPA (forced sale); 1718 days on the market; listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MA7JRP) · ฿183,000 ($5,083) · 0.26 rai · pressure 46 · bank NPA (forced sale); 1718 days on the market; listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SFF03P) · ฿158,000 ($4,389) · 0.25 rai · pressure 46 · bank NPA (forced sale); 1324 days on the market; listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-AXVM4X) · ฿208,000 ($5,778) · 0.25 rai · pressure 46 · bank NPA (forced sale); 1718 days on the market; listed by 2 agencies
