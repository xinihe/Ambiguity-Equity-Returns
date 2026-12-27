# V4 experiment design and decision rules

**Purpose.** Reconcile the positive coefficient reported in the R2 manuscript with the negative quintile pattern in the 598-stock replication, and test whether any positive association is confined to an economically motivated market state. This is a predictive-association study, not a causal design.

**Inputs.** The local `work/experiments/acea_panel.csv` and `minute_panel.csv` files only. Their matched sample contains 598 stocks and 791,598 stock-date ACEA observations from 2018-01-30 through 2024-05-24. The source build report says the 598 stocks were the successful cases among the first 600 stock-code tables, not a random draw. The paper's original 5,153,428-observation data and code were not present, so the old positive estimate cannot be replicated here.

## Primary estimand

For each trading date, estimate the cross-sectional slope of the next-session log return on ACEA, scaled to one cross-sectional standard deviation. Average the daily slopes using a Fama-MacBeth procedure. Include date-specific intercepts and use Newey-West standard errors on the daily slope series. The one-session horizon is primary; five- and twenty-session cumulative log returns are secondary and use HAC bandwidths of five and twenty sessions to account for overlapping returns.

The baseline includes daily realized volatility, skewness, excess kurtosis, and turnover. The prespecified diagnostic adds the current close-to-close return, the preceding five-session cumulative return, and preceding twenty-session momentum. The sample is reconstructed on the common market calendar; a return is retained only if the target date is exactly h market sessions ahead and the stock has an observed price on that date.

## Conditional hypothesis

Ambiguity-aversion models can imply a positive compensation for ambiguity risk. A positive relation is therefore plausible in stressed markets, where the compensation channel may be stronger. Define high market stress as the date's cross-sectional mean realized volatility at or above its trailing 252-session 75th percentile; the threshold is lagged one session and requires at least 126 prior observations. The main conditional test compares the daily ACEA slope in high-stress and other dates. Also report the high-state slope itself. Test a prior-20-session sample-market decline as a secondary state.

Test horizons 1, 5, and 20 sessions for both state definitions. Apply Holm correction across these six high-minus-low state contrasts. A conditional positive result is treated as confirmatory only if the high-state slope is positive and the corresponding state contrast remains significant after the correction. The chronological split (2018-2021 vs. 2022-2024) was added after the first full-sample stress-state result appeared; it is exploratory and cannot rescue a failed full-sample test.

## Portfolio diagnostic

On each date, sort available stocks into five equal-count ACEA groups, calculate equal-weight mean forward log returns, and test the daily Q5-Q1 series with Newey-West standard errors at the return horizon. This is a descriptive, frictionless sort. It is not value weighted, factor adjusted, or evidence of an implementable strategy.

## Interpretation rules

- Do not select a specification because it produces a positive coefficient.
- Report null, negative, and adverse estimates alongside positive conditional estimates.
- Do not call an association an ambiguity premium unless it is robust to return-reversal controls and sample-period validation.
- Do not interpret a positive coefficient in this selected 598-stock sample as explaining or replacing the unreproduced R2 estimate.
- Report the stock selection, close-price proxy, and lack of the original full-sample data as limitations.

## Execution status

The script `work/experiments/v4/run_v4_experiments.py` implements the primary analysis and writes machine-readable outputs under `work/experiments/v4/`. The first full run has completed. The conditional result is suggestive but does not meet the prespecified familywise 5% rule; the period split shows that its positive sign is concentrated before 2022. The evidence supports further validation, not a claim of a robust positive ambiguity premium.
