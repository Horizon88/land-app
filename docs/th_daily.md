# Thai distressed run · 2026-12-31

13357 Thai land and house listings tracked.

## Sources

| Step | Status | Rows | Note |
|---|---|---|---|
| propertyhub | ✅ ok | 2186 scraped / 2151 held | by province: [('Chiang Mai', 510), ('Prachuap Khiri Khan', 499), ('Surat Thani', 285), ('Chiang Rai', 274), ('Nakhon Ratchasima', 271), ('Phuket', 125), ('Krabi', 86), ('Trang', 36), ('Phang Nga', 32), ('Chumphon', 21),  |
| fazwaz-south | ✅ ok | 745 scraped / 615 held | by province: [('Phang Nga', 82), ('Songkhla', 80), ('Nakhon Si Thammarat', 80), ('Koh Samui', 63), ('Phuket', 60), ('Krabi', 56), ('Chumphon', 44), ('Koh Phangan', 36), ('Koh Lanta', 34), ('Koh Yao', 29), ('Trang', 20),  |
| dotproperty | ✅ ok | 5349 scraped / 3774 held | merged: 3786 new DotProperty rows (1490 dropped as FazWaz dupes); total 212567 / by province: [('Prachuap-khiri-khan', 1124), ('Phuket', 1046), ('Surat-thani', 652), ('Phangnga', 478), ('Krabi', 305), ('Nakhon-si-thammar |
| bam | ⛔ incomplete · 17d FAILING | 0 scraped / 3255 held | FAILING FOR 17 CONSECUTIVE DAYS. not merged, kept the old rows: land: HTTP Error 403: Forbidden; commercial: HTTP Error 403: Forbidden; condominium: HTTP Error 403: Forbidden |
| thailand-property | ⏸ off |  | its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up) |
| clean | ✅ ok |  | countries now: [('Croatia', 30824), ('Thailand', 24175), ('UAE', 22305), ('Japan', 21239), ('USA', 21059), ('Philippines', 18379), ('Paraguay', 12884), ('Italy', 7342), ('Uruguay', 6379), ('Canada', 5093), ('Cyprus', 499 |
| history | ✅ ok |  | history 2027-01-01: 230294 URLs tracked, +12 new, 3 price changes / enriched 212559 listings; distress changed on 2170 |
| companies | ✅ ok |  | th_company_lookup: nothing to look up |
| pressure | ✅ ok |  | 46 TH-DRRDS3 kanchanaburi $28,167: bank NPA (forced sale); 1720 days on the market; listed by 2 agencies / 46 TH-H2VG2C nakhon nayok $23,333: bank NPA (forced sale); 1283 days on the market; listed by 2 agencies |

## Alerts: they just blinked

- [เมืองสมุทรสงคราม, Samut Songkhram](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-9276PV) · ฿7,200,000 ($200,000) · 8.0 rai · pressure 18 · **pressure 0 -> 18** · urgent-sale wording; 28% of the area's price per m²
- [ร่อนพิบูลย์, Nakhon Si Thammarat](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-GFHQME) · ฿900,000 ($25,000) · 2.0 rai · pressure 18 · **pressure 0 -> 18** · urgent-sale wording; 23% of the area's price per m²
- [เขตทุ่งครุ, Bangkok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-3SZ5AE) · ฿45,000,000 ($1,250,000) · 2.29 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording

## New today

Nothing today.

## Candidates to check by hand

- [ท่าวุ้ง, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SQC01T) · ฿1,332,000 ($37,000) · 2.67 rai · pressure 63 · price cut 20%; bank NPA (forced sale); 1720 days on the market
- [ชัยบาดาล, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-98VAHK) · ฿504,000 ($14,000) · 2.0 rai · pressure 63 · price cut 21.3%; bank NPA (forced sale); 1720 days on the market
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TWMWQ8) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SZD8P0) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2B0D4K) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-20HE6Y) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2KW94M) · ฿253,000 ($7,028) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QKHHAD) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MRDVWE) · ฿248,000 ($6,889) · 1.96 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [ห้วยกระเจา, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DRRDS3) · ฿1,014,000 ($28,167) · 2.41 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-H2VG2C) · ฿840,000 ($23,333) · 1.0 rai · pressure 46 · bank NPA (forced sale); 1283 days on the market; listed by 2 agencies
- [คลองหลวง, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-A20ZAF) · ฿6,253,000 ($173,694) · 0.99 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MA7JRP) · ฿183,000 ($5,083) · 0.26 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SFF03P) · ฿158,000 ($4,389) · 0.25 rai · pressure 46 · bank NPA (forced sale); 1326 days on the market; listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-AXVM4X) · ฿208,000 ($5,778) · 0.25 rai · pressure 46 · bank NPA (forced sale); 1720 days on the market; listed by 2 agencies
