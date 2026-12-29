# Thai distressed run · 2026-12-28

12999 Thai land and house listings tracked.

## Sources

| Step | Status | Rows | Note |
|---|---|---|---|
| propertyhub | ✅ ok | 2197 scraped / 2172 held | by province: [('Chiang Mai', 524), ('Prachuap Khiri Khan', 498), ('Surat Thani', 283), ('Nakhon Ratchasima', 275), ('Chiang Rai', 274), ('Phuket', 120), ('Krabi', 86), ('Trang', 37), ('Phang Nga', 32), ('Chumphon', 21),  |
| fazwaz-south | ✅ ok | 746 scraped / 617 held | by province: [('Phang Nga', 82), ('Songkhla', 80), ('Nakhon Si Thammarat', 80), ('Koh Samui', 63), ('Phuket', 60), ('Krabi', 58), ('Chumphon', 44), ('Koh Phangan', 36), ('Koh Lanta', 34), ('Koh Yao', 29), ('Trang', 20),  |
| dotproperty | ✅ ok | 5339 scraped / 2727 held | merged: 3762 new DotProperty rows (1504 dropped as FazWaz dupes); total 203814 / by province: [('Prachuap-khiri-khan', 1121), ('Phuket', 1032), ('Surat-thani', 648), ('Phangnga', 475), ('Krabi', 305), ('Nakhon-si-thammar |
| bam | ⛔ incomplete · 14d FAILING | 206 scraped / 3242 held | FAILING FOR 14 CONSECUTIVE DAYS. not merged, kept the old rows: land: HTTP Error 403: Forbidden; commercial: HTTP Error 403: Forbidden |
| thailand-property | ⏸ off |  | its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up) |
| clean | ✅ ok |  | countries now: [('Croatia', 28913), ('UAE', 22305), ('USA', 21266), ('Japan', 21223), ('Thailand', 19110), ('Philippines', 18018), ('Paraguay', 12884), ('Italy', 6707), ('Uruguay', 6379), ('Canada', 5093), ('Costa Rica', |
| history | ✅ ok |  | history 2026-12-29: 220756 URLs tracked, +1158 new, 35 price changes / enriched 203806 listings; distress changed on 2148 |
| companies | ✅ ok |  | th_company_lookup: nothing to look up |
| pressure | ✅ ok |  | 46 TH-DRRDS3 kanchanaburi $28,167: bank NPA (forced sale); 1717 days on the market; listed by 2 agencies / 46 TH-H2VG2C nakhon nayok $23,333: bank NPA (forced sale); 1280 days on the market; listed by 2 agencies |

## Alerts: they just blinked

- [เฉลิมพระเกียรติ นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-FC44NT) · ฿4,973,250 ($138,146) · 5.24 rai · pressure 16 · **pressure 6 -> 16; price cut 6.2%** · price cut 6.2%; 229 days on the market
- [Mueang Krabi, Krabi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-5YM1KY) · ฿2,000,000 ($55,556) · 0.21 rai · pressure 0 · **price cut 20.1%**
- [เหนือคลอง, Krabi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-ZWSZF8) · ฿2,064,000 ($57,333) · 0.78 rai · pressure 26 · **pressure 0 -> 26** · bank NPA (forced sale); 61% of the area's price per m²
- [ศรีสัชนาลัย, Sukhothai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TC5K8P) · ฿1,749,000 ($48,583) · 0.46 rai · pressure 20 · **pressure 0 -> 20** · bank NPA (forced sale)
- [หาดใหญ่, Songkhla](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-6ZQCWT) · ฿4,444,000 ($123,444) · 0.17 rai · pressure 20 · **pressure 0 -> 20** · bank NPA (forced sale)
- [บางละมุง, Chonburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-V1K1DP) · ฿99,647,625 ($2,767,990) · 25.81 rai · pressure 18 · **pressure 0 -> 18** · urgent-sale wording; 67% of the area's price per m²
- [Hua-hin, Prachuap-khiri-khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-EZ70ZB) · ฿24,000,000 ($666,667) · 13.01 rai · pressure 14 · **pressure 0 -> 14** · listed by 2 agencies; 53% of the area's price per m²
- [หัวหิน ประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-CVNF0Q) · ฿800,000 ($22,222) · 0.25 rai · pressure 14 · **pressure 0 -> 14** · listed by 2 agencies; 180 days on the market
- [เขตตลิ่งชัน, Bangkok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-C94A4T) · ฿128,025,000 ($3,556,250) · 7.11 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording
- [เมืองมหาสารคาม, Maha Sarakham](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-CAG9X2) · ฿2,600,000 ($72,222) · 5.0 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording
- [เมืองลำพูน, Lamphun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-Z1X502) · ฿2,300,000 ($63,889) · 2.08 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording
- [เขตบางพลัด, Bangkok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-28WA2H) · ฿30,000,000 ($833,333) · 0.88 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording
- [เขตสวนหลวง, Bangkok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-HBTPAF) · ฿7,990,000 ($221,944) · 0.37 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording
- [เขตตลิ่งชัน, Bangkok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-JY2ZR7) · ฿4,590,000 ($127,500) · 0.13 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording
- [เขตบางเขน, Bangkok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MR1DGS) · ฿3,800,000 ($105,556) · 0.16 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording
- [เมืองสุพรรณบุรี, Suphan Buri](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-BTK9XA) · ฿2,800,000 ($77,778) · 0.23 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording

## New today

Nothing today.

## Candidates to check by hand

- [ท่าวุ้ง, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SQC01T) · ฿1,332,000 ($37,000) · 2.67 rai · pressure 63 · price cut 20%; bank NPA (forced sale); 1717 days on the market
- [ชัยบาดาล, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-98VAHK) · ฿504,000 ($14,000) · 2.0 rai · pressure 63 · price cut 21.3%; bank NPA (forced sale); 1717 days on the market
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TWMWQ8) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1717 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SZD8P0) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1717 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2B0D4K) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1717 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-20HE6Y) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1717 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2KW94M) · ฿253,000 ($7,028) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1717 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QKHHAD) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1717 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MRDVWE) · ฿248,000 ($6,889) · 1.96 rai · pressure 46 · bank NPA (forced sale); 1717 days on the market; listed by 2 agencies
- [ห้วยกระเจา, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DRRDS3) · ฿1,014,000 ($28,167) · 2.41 rai · pressure 46 · bank NPA (forced sale); 1717 days on the market; listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-H2VG2C) · ฿840,000 ($23,333) · 1.0 rai · pressure 46 · bank NPA (forced sale); 1280 days on the market; listed by 2 agencies
- [คลองหลวง, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-A20ZAF) · ฿6,253,000 ($173,694) · 0.99 rai · pressure 46 · bank NPA (forced sale); 1717 days on the market; listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MA7JRP) · ฿183,000 ($5,083) · 0.26 rai · pressure 46 · bank NPA (forced sale); 1717 days on the market; listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SFF03P) · ฿158,000 ($4,389) · 0.25 rai · pressure 46 · bank NPA (forced sale); 1323 days on the market; listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-AXVM4X) · ฿208,000 ($5,778) · 0.25 rai · pressure 46 · bank NPA (forced sale); 1717 days on the market; listed by 2 agencies
