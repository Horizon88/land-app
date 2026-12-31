# Run 141 snow protocol • frozen before analysis

Survey evidence only. No change to policy. The unit is the actual T-bar base. Use the recorded live G02-12 v1 and alternative G02-22 v1 floors for margins. For the evidence verdict use the brief’s fixed 159.41 cm. Never replace missing observations with zero.

## Station selection and estimators

Use Hokkaido AMeDAS snow stations (area codes 11–24, snow flag, matching JMA station name and position), with a numeric 1991–2020 annual maximum-depth normal. Use the existing Run 134 great-circle distance and all eligible stations within 40 km, sorted nearest first. Keep data gaps explicit.

1. Regional. Repeat Run 134 exactly. Fit depth on station altitude by ordinary least squares with at least three stations spanning at least 100 m. Shift the nearest observation by the fitted slope times the altitude difference. Use residual SE with n−2 degrees of freedom.
2. Mesh residuals. For each vintage separately take observed minus mesh and observed divided by positive mesh at each station’s cell. Apply each correction to the target mesh using the nearest three available stations, weighted by inverse distance with a 0.1 km minimum. Require three. Report all four variants separately. Use their respective out-of-sample RMSE as one prediction SE.
3. Same-side lapse. Use method 1 with a Pacific lowland exclusion. Use JMA area prefixes 18 (Nemuro), 19 (Kushiro), 20 (Tokachi), 21 (Iburi), 22 (Hidaka) below 50 m as a Pacific coastal proxy. Exclude those stations when predicting uplands or non-Pacific sites. Do not exclude them for Pacific lowland targets. This is a proxy for exposure without a fitted watershed boundary.
4. For the nearest three eligible same-side stations use JMA annual maximum depth for 1991–2020 and 2021–2026. Add the method 3 slope times the site minus station altitude. If that slope is unavailable, shift by the G02-12 target minus station mesh difference. Keep numeric, complete years only. Report hits and denominator per station and pooled station-years for each period and overall. Do not impute gaps. If historical pages cannot be pinned, report unavailable.

## Validation and decision

Leave each eligible Hokkaido station out in turn, including removal from residuals. Report coverage, RMSE and mean prediction minus observation for all available folds and common folds. Rank on common folds for paired comparison, breaking ties in method order above (older mesh first, difference before ratio). If no common coverage, report unresolved. Do not choose by site result. If all ranked RMSEs exceed 30 cm, report “station evidence cannot settle the floor here” and hand the snow question to Edmund.

Otherwise use the lowest-RMSE estimator. Supported requires estimate ≥159.41 cm and estimate minus one SE ≥149.41 cm. Below floor requires 159.41 minus estimate strictly greater than one validation RMSE. Everything else, including missing primary estimates, is indeterminate. No rounding before classification. Show seasonal frequency separately. Ancillary observations require both ≤15 km and ≤150 m elevation difference and verifiable public sources. Neither they nor seasonal counts change the decision.
