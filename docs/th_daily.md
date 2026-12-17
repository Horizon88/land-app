# Thai distressed run · 2026-12-16

6565 Thai land and house listings tracked.

## Sources

| Step | Status | Rows | Note |
|---|---|---|---|
| propertyhub | ✅ ok | 2193 scraped / 1761 held | by province: [('Chiang Mai', 520), ('Prachuap Khiri Khan', 494), ('Surat Thani', 279), ('Chiang Rai', 276), ('Nakhon Ratchasima', 276), ('Phuket', 119), ('Krabi', 85), ('Trang', 37), ('Phang Nga', 32), ('Chumphon', 25),  |
| fazwaz-south | ✅ ok | 746 scraped / 605 held | by province: [('Songkhla', 81), ('Nakhon Si Thammarat', 80), ('Phang Nga', 79), ('Koh Samui', 61), ('Krabi', 59), ('Phuket', 57), ('Chumphon', 44), ('Koh Phangan', 35), ('Koh Lanta', 28), ('Koh Yao', 27), ('Trang', 19),  |
| dotproperty | ✅ ok | 5318 scraped / 309 held | merged: 2656 new DotProperty rows (1142 dropped as FazWaz dupes); total 81070 / by province: [('Phuket', 790), ('Prachuap-khiri-khan', 707), ('Surat-thani', 465), ('Phangnga', 408), ('Krabi', 219), ('Nakhon-si-thammarat' |
| bam | ⛔ incomplete · 2d FAILING | 206 scraped / 0 held | FAILING FOR 2 CONSECUTIVE DAYS. not merged, kept the old rows: land: HTTP Error 403: Forbidden; commercial: HTTP Error 403: Forbidden |
| thailand-property | ⏸ off |  | its scraper reads at most 500 listings a run, so it can't give a complete snapshot to replace the old rows (follow-up) |
| clean | ✅ ok |  | countries now: [('USA', 20904), ('Japan', 20757), ('Thailand', 11197), ('Canada', 5097), ('Costa Rica', 4286), ('Cyprus', 3982), ('Austria', 3234), ('Portugal', 2244), ('Malaysia', 2145), ('Chile', 1854), ('Poland', 1349 |
| history | ✅ ok |  | history 2026-12-17: 94821 URLs tracked, +4283 new, 54 price changes / enriched 81063 listings; distress changed on 2133 |
| companies | ✅ ok |  | th_company_lookup: nothing to look up |
| pressure | ✅ ok |  | 36 TH-01N8PS nakhon ratchasima $694,444: 756 days on the market; urgent-sale wording; 58% of the area's price per m² / 36 TH-5TWB11 krabi $505,000: 1146 days on the market; urgent-sale wording; 27% of the area's price pe |

## Alerts: they just blinked

- [Kathu, Phuket](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-DQE5N5) · ฿4,800,000 ($133,333) · 0.17 rai · pressure 18 · **pressure 0 -> 18; price cut 12.7%** · price cut 12.7%
- [Thalang, Phuket](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-S68N2S) · ฿10,800,000 ($300,000) · 1.75 rai · pressure 16 · **pressure 0 -> 16; price cut 5%** · price cut 5%; 39% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-K28NPK) · ฿4,800,000 ($133,333) · 1.43 rai · pressure 33 · **pressure 21 -> 33** · company-held (offers company ownership / share transfer); 588 days on the market; 47% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-PQ1QCV) · ฿24,000,000 ($666,667) · 3.26 rai · pressure 20 · **pressure 8 -> 20** · 557 days on the market; listed by 2 agencies
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-ENDHHD) · ฿105,000,000 ($2,916,667) · 8.0 rai · pressure 20 · **pressure 8 -> 20** · 588 days on the market; listed by 2 agencies
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-RX1D8C) · ฿16,500,000 ($458,333) · 10.41 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 21% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-N5MJ1J) · ฿80,000,000 ($2,222,222) · 22.0 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 51% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-1AG903) · ฿90,000,000 ($2,500,000) · 25.0 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 50% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MQABF6) · ฿100,000,000 ($2,777,778) · 25.0 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 54% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MNDBTS) · ฿95,000,000 ($2,638,889) · 20.0 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 67% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-BMC1TA) · ฿31,500,000 ($875,000) · 7.21 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 59% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-5HR1JM) · ฿35,000,000 ($972,222) · 7.0 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 68% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-B8RZ56) · ฿35,000,000 ($972,222) · 7.71 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 64% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-FSKWMD) · ฿8,750,000 ($243,056) · 3.47 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 35% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-E6YHKG) · ฿14,700,000 ($408,333) · 3.06 rai · pressure 18 · **pressure 6 -> 18** · 506 days on the market; 67% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-6HG134) · ฿15,000,000 ($416,667) · 3.0 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 68% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-Q6K74J) · ฿4,200,000 ($116,667) · 1.0 rai · pressure 18 · **pressure 6 -> 18** · 382 days on the market; 56% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-9Q7X6Y) · ฿3,900,000 ($108,333) · 1.12 rai · pressure 18 · **pressure 6 -> 18** · 382 days on the market; 46% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-QSNRQ0) · ฿5,500,000 ($152,778) · 1.35 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 55% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-MY4Y9T) · ฿11,000,000 ($305,556) · 2.5 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 62% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TTXTNN) · ฿9,237,500 ($256,597) · 1.85 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 68% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-Q9SWN7) · ฿9,800,000 ($272,222) · 2.0 rai · pressure 18 · **pressure 6 -> 18** · 588 days on the market; 69% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-Z4QG7R) · ฿25,600,000 ($711,111) · 625.0 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-53P1EA) · ฿73,500,000 ($2,041,667) · 12.25 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-KSQ39P) · ฿69,000,000 ($1,916,667) · 12.24 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-EAVKHJ) · ฿40,235,625 ($1,117,656) · 4.47 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-ZVX3C5) · ฿40,000,000 ($1,111,111) · 4.16 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-5SS6TH) · ฿58,000,000 ($1,611,111) · 3.9 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-91PBXK) · ฿13,040,000 ($362,222) · 1.63 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-0S04R2) · ฿85,000,000 ($2,361,111) · 4.5 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-HJYD31) · ฿25,000,000 ($694,444) · 1.36 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-VVM1Q5) · ฿17,500,000 ($486,111) · 1.35 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-H03SEB) · ฿6,500,000 ($180,556) · 1.01 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-RHGMW0) · ฿12,900,000 ($358,333) · 2.0 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-45RBQP) · ฿8,800,000 ($244,444) · 1.22 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-AYS2HF) · ฿6,000,000 ($166,667) · 0.75 rai · pressure 12 · **pressure 0 -> 12** · 382 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-TFB6H5) · ฿8,900,000 ($247,222) · 1.0 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-23E3EX) · ฿16,100,000 ($447,222) · 2.3 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-J05M4Q) · ฿18,000,000 ($500,000) · 2.25 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-0P0P09) · ฿22,280,000 ($618,889) · 1.39 rai · pressure 12 · **pressure 0 -> 12** · 588 days on the market

## New today

- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-GYJJJT) · ฿95,400,000 ($2,650,000) · 53.0 rai · pressure 36 · 750 days on the market; urgent-sale wording; 54% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-01N8PS) · ฿25,000,000 ($694,444) · 13.12 rai · pressure 36 · 756 days on the market; urgent-sale wording; 58% of the area's price per m²
- [เมืองเชียงใหม่ เชียงใหม่, Chiang Mai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-C0N0NR) · ฿3,300,000 ($91,667) · 0.24 rai · pressure 33 · company-held (offers company ownership / share transfer); urgent-sale wording; 353 days on the market
- [หัวหิน ประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-6EVXP3) · ฿7,500,000 ($208,333) · 3.0 rai · pressure 32 · 779 days on the market; listed by 2 agencies; 67% of the area's price per m²
- [ท่าฉาง สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-B3JY7Y) · ฿27,000,000 ($750,000) · 27.0 rai · pressure 30 · 391 days on the market; urgent-sale wording; 14% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-4WZBQ2) · ฿49,000,000 ($1,361,111) · 29.0 rai · pressure 30 · 446 days on the market; urgent-sale wording; 51% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-CPD7P9) · ฿44,232,000 ($1,228,667) · 27.64 rai · pressure 30 · 563 days on the market; urgent-sale wording; 48% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-C57EV1) · ฿49,000,000 ($1,361,111) · 29.0 rai · pressure 30 · 511 days on the market; urgent-sale wording; 51% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-YZCKAC) · ฿43,160,000 ($1,198,889) · 52.08 rai · pressure 30 · 498 days on the market; urgent-sale wording; 25% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-NRFT9R) · ฿58,000,000 ($1,611,111) · 29.0 rai · pressure 30 · 488 days on the market; urgent-sale wording; 60% of the area's price per m²
- [ไชยา สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-JW2JWW) · ฿36,000,000 ($1,000,000) · 14.29 rai · pressure 30 · 379 days on the market; urgent-sale wording; 34% of the area's price per m²
- [ตะกั่วป่า พังงา, Phang Nga](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-Q7Q6D4) · ฿7,000,000 ($194,444) · 7.5 rai · pressure 30 · 602 days on the market; urgent-sale wording; 37% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-CC8HZR) · ฿23,415,000 ($650,417) · 23.41 rai · pressure 30 · 677 days on the market; urgent-sale wording; 30% of the area's price per m²
- [กาญจนดิษฐ์ สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-EMWM8S) · ฿2,990,000 ($83,056) · 2.88 rai · pressure 30 · 389 days on the market; urgent-sale wording; 14% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-5JB7PF) · ฿14,208,750 ($394,688) · 9.47 rai · pressure 30 · 701 days on the market; urgent-sale wording; 45% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-GMWFBB) · ฿15,000,000 ($416,667) · 10.0 rai · pressure 30 · 688 days on the market; urgent-sale wording; 45% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-AEPPBE) · ฿7,500,000 ($208,333) · 5.0 rai · pressure 30 · 563 days on the market; urgent-sale wording; 45% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-Y9GKR6) · ฿11,000,000 ($305,556) · 3.94 rai · pressure 30 · 802 days on the market; urgent-sale wording
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-RMN3FJ) · ฿8,400,000 ($233,333) · 3.0 rai · pressure 30 · 924 days on the market; urgent-sale wording
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-CEBZKW) · ฿8,800,000 ($244,444) · 4.0 rai · pressure 30 · 498 days on the market; urgent-sale wording; 67% of the area's price per m²

## Candidates to check by hand

- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-GYJJJT) · ฿95,400,000 ($2,650,000) · 53.0 rai · pressure 36 · 750 days on the market; urgent-sale wording; 54% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-01N8PS) · ฿25,000,000 ($694,444) · 13.12 rai · pressure 36 · 756 days on the market; urgent-sale wording; 58% of the area's price per m²
- [Trat](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-4VQ056) · 2,930,000 (FazWaz: currency unverified, check the listing) · 37.21 rai · pressure 33 · company-held (offers company ownership / share transfer); 495 days on the market; 67% of the area's price per m²
- [สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-K28NPK) · ฿4,800,000 ($133,333) · 1.43 rai · pressure 33 · company-held (offers company ownership / share transfer); 588 days on the market; 47% of the area's price per m²
- [เมืองเชียงใหม่ เชียงใหม่, Chiang Mai](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-C0N0NR) · ฿3,300,000 ($91,667) · 0.24 rai · pressure 33 · company-held (offers company ownership / share transfer); urgent-sale wording; 353 days on the market
- [หัวหิน ประจวบคีรีขันธ์, Prachuap Khiri Khan](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-6EVXP3) · ฿7,500,000 ($208,333) · 3.0 rai · pressure 32 · 779 days on the market; listed by 2 agencies; 67% of the area's price per m²
- [ท่าฉาง สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-B3JY7Y) · ฿27,000,000 ($750,000) · 27.0 rai · pressure 30 · 391 days on the market; urgent-sale wording; 14% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-4WZBQ2) · ฿49,000,000 ($1,361,111) · 29.0 rai · pressure 30 · 446 days on the market; urgent-sale wording; 51% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-CPD7P9) · ฿44,232,000 ($1,228,667) · 27.64 rai · pressure 30 · 563 days on the market; urgent-sale wording; 48% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-C57EV1) · ฿49,000,000 ($1,361,111) · 29.0 rai · pressure 30 · 511 days on the market; urgent-sale wording; 51% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-YZCKAC) · ฿43,160,000 ($1,198,889) · 52.08 rai · pressure 30 · 498 days on the market; urgent-sale wording; 25% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-NRFT9R) · ฿58,000,000 ($1,611,111) · 29.0 rai · pressure 30 · 488 days on the market; urgent-sale wording; 60% of the area's price per m²
- [ไชยา สุราษฎร์ธานี, Surat Thani](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-JW2JWW) · ฿36,000,000 ($1,000,000) · 14.29 rai · pressure 30 · 379 days on the market; urgent-sale wording; 34% of the area's price per m²
- [ตะกั่วป่า พังงา, Phang Nga](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-Q7Q6D4) · ฿7,000,000 ($194,444) · 7.5 rai · pressure 30 · 602 days on the market; urgent-sale wording; 37% of the area's price per m²
- [ปากช่อง นครราชสีมา, Nakhon Ratchasima](https://raw.githack.com/Horizon88/land-app/main/docs/index.html#TH-CC8HZR) · ฿23,415,000 ($650,417) · 23.41 rai · pressure 30 · 677 days on the market; urgent-sale wording; 30% of the area's price per m²
