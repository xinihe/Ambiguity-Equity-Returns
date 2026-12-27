# V4 experiment results

**Status:** completed on the local 598-stock replication panel. This is not a replication of the manuscript's 5,153,428-observation result.

## Main result

The reversal-controlled Fama--MacBeth slope is close to zero at all horizons:

| Forward horizon | ACEA slope (bp per daily cross-sectional SD) | HAC SE (bp) | p |
|---|---:|---:|---:|
| 1 session | -0.12 | 0.39 | 0.766 |
| 5 sessions | -0.43 | 1.54 | 0.778 |
| 20 sessions | -0.48 | 4.10 | 0.906 |

The baseline without return-reversal controls is also insignificant: -0.55 bp (p=.187), -2.71 bp (p=.096), and -3.63 bp (p=.430) at 1, 5, and 20 sessions. These are one-standard-deviation cross-sectional slopes, with daily intercepts and Newey--West inference on the daily slope series.

## Condition in which the slope turns positive

High-volatility dates are defined using the trailing 252-session 75th percentile of cross-sectional mean realized volatility, with the cutoff lagged one session. In the full sample, the reversal-controlled one-session slope is +1.72 bp per ACEA standard deviation in the high-volatility state (HAC SE=.82, p=.037), against -0.70 bp in the other state. The difference is +2.42 bp (p=.009 raw; Holm-adjusted p=.056 across six state contrasts). The twenty-session high-volatility slope is +14.11 bp (p=.055); its difference from the lower-volatility state is +19.21 bp (p=.012 raw; Holm p=.061). The five-session result is positive but imprecise.

This is a theoretically plausible conditional pattern, but the full-sample interaction does not cross the familywise-adjusted 5% threshold. The chronological diagnostic shows strong positive slopes in the high-volatility state in 2018--2021 (+3.14, +10.62, and +28.94 bp at 1, 5, and 20 sessions), but no positive slope in 2022--2024 (-0.35, -5.03, and -8.20 bp; all insignificant). The split is secondary and exploratory. It suggests a regime-specific hypothesis; it does not validate a stable positive premium.

## Portfolio sort

Equal-weighted daily high-minus-low ACEA spreads are negative: -15.11 bp at one session (HAC SE 1.80, p<.001), -65.66 bp at five sessions (SE 7.29, p<.001), and -174.34 bp at twenty sessions (SE 20.61, p<.001). Returns overlap at horizons above one session; inference uses a HAC bandwidth equal to the horizon. These are gross, descriptive portfolio returns, not value-weighted or factor-adjusted returns.

The divergence between the negative sorted spread and the near-zero regression slopes means the sort must not be presented as a substitute for the regression estimand. The top ACEA quintile also has positive same-day returns followed by negative next-session returns, so short-horizon reversal is a material competing explanation.

## Decision

V4 reports the conditional positive association and the full set of null/negative estimates. It does not claim that a robust positive ambiguity premium has been found. The historical positive coefficient remains unresolved until the original sample, code, and variable units can be reconciled. The current 598-stock sample is selected by a processing cap and is not a representative draw from the database.

Machine-readable files and the run log are in `work/experiments/v4/`; the manuscript draft is `work/rev_marked_v4.tex`. The experiment plan and decision criteria are in `work/v4/EXPERIMENT-DESIGN.md`.
