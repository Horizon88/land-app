# Thai distressed run · 2026-12-26

10883 Thai land and house listings tracked.

## Sources

| Step | Status | Rows | Note |
|---|---|---|---|
| propertyhub | ✅ ok | 2205 scraped / 2184 held | by province: [('Chiang Mai', 528), ('Prachuap Khiri Khan', 500), ('Surat Thani', 282), ('Nakhon Ratchasima', 275), ('Chiang Rai', 273), ('Phuket', 123), ('Krabi', 86), ('Trang', 37), ('Phang Nga', 32), ('Chumphon', 21),  |
| fazwaz-south | ✅ ok | 746 scraped / 615 held | by province: [('Phang Nga', 82), ('Songkhla', 80), ('Nakhon Si Thammarat', 80), ('Koh Samui', 63), ('Phuket', 59), ('Krabi', 56), ('Chumphon', 44), ('Koh Phangan', 36), ('Koh Lanta', 34), ('Koh Yao', 29), ('Trang', 20),  |
| dotproperty | ✅ ok | 5342 scraped / 2726 held | merged: 2733 new DotProperty rows (1077 dropped as FazWaz dupes); total 196586 / by province: [('Phuket', 852), ('Prachuap-khiri-khan', 711), ('Surat-thani', 466), ('Phangnga', 410), ('Krabi', 227), ('Nakhon-si-thammarat |
| bam | ⛔ incomplete · 12d FAILING | 206 scraped / 3241 held | FAILING FOR 12 CONSECUTIVE DAYS. not merged, kept the old rows: land: HTTP Error 403: Forbidden; commercial: HTTP Error 403: Forbidden |
| thailand-property | ⏸ off |  | its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up) |
| clean | ✅ ok |  | countries now: [('Croatia', 25932), ('UAE', 22305), ('USA', 21275), ('Japan', 21199), ('Philippines', 17927), ('Thailand', 16529), ('Paraguay', 12884), ('Uruguay', 6379), ('Italy', 6213), ('Canada', 5093), ('Cyprus', 495 |
| history | ✅ ok |  | history 2026-12-27: 213323 URLs tracked, +610 new, 11 price changes / enriched 196580 listings; distress changed on 2155 |
| companies | ✅ ok |  | th_company_lookup: nothing to look up |
| pressure | ✅ ok |  | 46 TH-DRRDS3 kanchanaburi $28,167: bank NPA (forced sale); 1715 days on the market; listed by 2 agencies / 46 TH-H2VG2C nakhon nayok $23,333: bank NPA (forced sale); 1278 days on the market; listed by 2 agencies |

## Alerts: they just blinked

- [หนองนาคำ, Khon Kaen](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-HJ0K5K) · ฿224,000 ($6,222) · 0.15 rai · pressure 20 · **pressure 0 -> 20** · bank NPA (forced sale)
- [สันกำแพง, Chiang Mai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-BTF95C) · ฿5,756,000 ($159,889) · 3.6 rai · pressure 18 · **pressure 0 -> 18** · urgent-sale wording; 53% of the area's price per m²
- [สันกำแพง, Chiang Mai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TDGHSS) · ฿1,550,000 ($43,056) · 0.27 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording

## New today

Nothing today.

## Candidates to check by hand

- [ท่าวุ้ง, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SQC01T) · ฿1,332,000 ($37,000) · 2.67 rai · pressure 63 · price cut 20%; bank NPA (forced sale); 1715 days on the market
- [ชัยบาดาล, Lopburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-98VAHK) · ฿504,000 ($14,000) · 2.0 rai · pressure 63 · price cut 21.3%; bank NPA (forced sale); 1715 days on the market
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TWMWQ8) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1715 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SZD8P0) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1715 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2B0D4K) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1715 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-20HE6Y) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1715 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2KW94M) · ฿253,000 ($7,028) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1715 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QKHHAD) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1715 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MRDVWE) · ฿248,000 ($6,889) · 1.96 rai · pressure 46 · bank NPA (forced sale); 1715 days on the market; listed by 2 agencies
- [ห้วยกระเจา, Kanchanaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DRRDS3) · ฿1,014,000 ($28,167) · 2.41 rai · pressure 46 · bank NPA (forced sale); 1715 days on the market; listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-H2VG2C) · ฿840,000 ($23,333) · 1.0 rai · pressure 46 · bank NPA (forced sale); 1278 days on the market; listed by 2 agencies
- [คลองหลวง, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-A20ZAF) · ฿6,253,000 ($173,694) · 0.99 rai · pressure 46 · bank NPA (forced sale); 1715 days on the market; listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MA7JRP) · ฿183,000 ($5,083) · 0.26 rai · pressure 46 · bank NPA (forced sale); 1715 days on the market; listed by 2 agencies
- [องครักษ์, Nakhon Nayok](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SFF03P) · ฿158,000 ($4,389) · 0.25 rai · pressure 46 · bank NPA (forced sale); 1321 days on the market; listed by 2 agencies
- [โชคชัย, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-AXVM4X) · ฿208,000 ($5,778) · 0.25 rai · pressure 46 · bank NPA (forced sale); 1715 days on the market; listed by 2 agencies
