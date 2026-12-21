# Thai distressed run · 2026-12-20

10625 Thai land and house listings tracked.

## Sources

| Step | Status | Rows | Note |
|---|---|---|---|
| propertyhub | ✅ ok | 2191 scraped / 2167 held | by province: [('Chiang Mai', 521), ('Prachuap Khiri Khan', 491), ('Surat Thani', 282), ('Nakhon Ratchasima', 275), ('Chiang Rai', 273), ('Phuket', 123), ('Krabi', 86), ('Trang', 37), ('Phang Nga', 32), ('Chumphon', 22),  |
| fazwaz-south | ✅ ok | 743 scraped / 594 held | by province: [('Songkhla', 81), ('Nakhon Si Thammarat', 80), ('Phang Nga', 79), ('Koh Samui', 60), ('Phuket', 59), ('Krabi', 56), ('Chumphon', 44), ('Koh Phangan', 35), ('Koh Lanta', 28), ('Koh Yao', 27), ('Trang', 19),  |
| dotproperty | ✅ ok | 5328 scraped / 2653 held | merged: 2656 new DotProperty rows (1145 dropped as FazWaz dupes); total 127522 / by province: [('Phuket', 782), ('Prachuap-khiri-khan', 708), ('Surat-thani', 466), ('Phangnga', 414), ('Krabi', 219), ('Nakhon-si-thammarat |
| bam | ⛔ incomplete · 6d FAILING | 0 scraped / 3231 held | FAILING FOR 6 CONSECUTIVE DAYS. not merged, kept the old rows: land: HTTP Error 403: Forbidden; commercial: HTTP Error 403: Forbidden; condominium: HTTP Error 403: Forbidden |
| thailand-property | ⏸ off |  | its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up) |
| clean | ✅ ok |  | countries now: [('Japan', 21286), ('USA', 21273), ('Thailand', 16263), ('Philippines', 6677), ('Croatia', 6126), ('UAE', 6089), ('Paraguay', 5294), ('Canada', 5115), ('Cyprus', 4990), ('Uruguay', 4521), ('Costa Rica', 44 |
| history | ✅ ok |  | history 2026-12-21: 142583 URLs tracked, +2527 new, 8 price changes / enriched 127515 listings; distress changed on 2104 |
| companies | ✅ ok |  | th_company_lookup: nothing to look up |
| pressure | ✅ ok |  | 44 TH-J1Z2BC chiang rai $268,528: bank NPA (forced sale); 1708 days on the market; 2% of the area's price per m² / 44 TH-KCNKJP nakhon si thammarat $508,278: bank NPA (forced sale); 1708 days on the market; 5% of the are |

## Alerts: they just blinked

- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-5BER3G) · ฿10,000,000 ($277,778) · 1.0 rai · pressure 24 · **pressure 6 -> 24; price cut 16.7%** · price cut 16.7%; 213 days on the market
- [Thalang, Phuket](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-F1T4MA) · ฿45,000,000 ($1,250,000) · 6.0 rai · pressure 16 · **pressure 6 -> 16; price cut 8.2%** · price cut 8.2%; 47% of the area's price per m²
- [เมืองนครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-3QT9X4) · ฿23,898,000 ($663,833) · 1.25 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording
- [เมืองนครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-81PHDV) · ฿23,898,000 ($663,833) · 1.25 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording
- [เมืองนครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-9MMGX2) · ฿23,898,000 ($663,833) · 1.25 rai · pressure 12 · **pressure 0 -> 12** · urgent-sale wording

## New today

- [ถลาง ภูเก็ต, Phuket](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-JN36NP) · ฿1,363,000,000 ($37,861,111) · 247.88 rai · pressure 24 · 842 days on the market; 35% of the area's price per m²
- [หัวหิน ประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-E6WAZH) · ฿22,400,000 ($622,222) · 14.0 rai · pressure 24 · 842 days on the market; 46% of the area's price per m²
- [พนม สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-1XVMW1) · ฿4,500,000 ($125,000) · 13.62 rai · pressure 24 · 842 days on the market; 5% of the area's price per m²
- [กุยบุรี ประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-EVRZCW) · ฿18,000,000 ($500,000) · 10.0 rai · pressure 24 · 842 days on the market; 51% of the area's price per m²
- [เกาะสมุย สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-5GMCAM) · ฿28,000,000 ($777,778) · 7.78 rai · pressure 24 · 842 days on the market; 53% of the area's price per m²

## Candidates to check by hand

- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TWMWQ8) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-SZD8P0) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2B0D4K) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-20HE6Y) · ฿251,000 ($6,972) · 1.99 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2KW94M) · ฿253,000 ($7,028) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QKHHAD) · ฿254,000 ($7,056) · 2.01 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [ชนแดน, Phetchabun](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MRDVWE) · ฿248,000 ($6,889) · 1.96 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [คลองหลวง, Pathum Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-A20ZAF) · ฿6,253,000 ($173,694) · 0.99 rai · pressure 46 · bank NPA (forced sale); 1708 days on the market; listed by 2 agencies
- [หนองหาน, Udon Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-2HX30A) · ฿49,000,000 ($1,361,111) · 189.34 rai · pressure 44 · bank NPA (forced sale); 1095 days on the market; 33% of the area's price per m²
- [แม่จัน, Chiang Rai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J1Z2BC) · ฿9,667,000 ($268,528) · 232.12 rai · pressure 44 · bank NPA (forced sale); 1708 days on the market; 2% of the area's price per m²
- [หัวไทร, Nakhon Si Thammarat](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-KCNKJP) · ฿18,298,000 ($508,278) · 217.83 rai · pressure 44 · bank NPA (forced sale); 1708 days on the market; 5% of the area's price per m²
- [วัฒนานคร, Sa Kaeo](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J7PNT9) · ฿11,583,000 ($321,750) · 153.2 rai · pressure 44 · bank NPA (forced sale); 1708 days on the market; 11% of the area's price per m²
- [เขาย้อย, Phetchaburi](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-7792KY) · ฿32,078,000 ($891,056) · 152.75 rai · pressure 44 · bank NPA (forced sale); 1708 days on the market; 22% of the area's price per m²
- [เมืองอุดรธานี, Udon Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-G71PJ9) · ฿14,856,000 ($412,667) · 70.74 rai · pressure 44 · bank NPA (forced sale); 1636 days on the market; 27% of the area's price per m²
- [เมืองประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-YJ1BMD) · ฿26,600,000 ($738,889) · 92.01 rai · pressure 44 · bank NPA (forced sale); 1451 days on the market; 8% of the area's price per m²
