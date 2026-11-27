# Data access verification

Verified on 2026-11-27 with the account configured locally for this checkout.
Each collaborator must rerun the checks with their own credentials and
subscriptions. Credentials, sample extracts and personal contact details are
not included in this report or in Git.

| Check | Result |
| --- | --- |
| WRDS authenticated connection | Passed |
| Compustat annual financials and cash-flow/accrual inputs | Passed |
| Compustat quarterly financials and YTD cash flows | Passed |
| CRSP daily prices, returns, volume and shares | Passed |
| Historical S&P 500 membership intervals | Passed |
| Security history, CRSP/Compustat links and CIK mapping | Passed |
| Delisting returns and daily risk-free observations | Passed |
| WRDS original 10-K/10-Q filing index | Passed |
| SEC submissions metadata and companyfacts XBRL | Passed |
| SEC original 10-K document download | Passed |
| SEC original 10-Q document download | Passed |
| Official Loughran-McDonald CSV download and checksum | Passed |

Financial probes use a small Apple sample, principally in 2024. The final
annual probe returned one row; the quarterly probe returned four, with the
selected financial fields nonmissing. Other queries return at most five rows.
The SEC document probes retrieved accessions `0000320193-24-000123` (10-K)
and `0000320193-24-000081` (10-Q). No MD&A extraction or scoring is claimed.

The dictionary contains 86,553 entries, including 347 active positive words
and 2,345 active negative words. Its pinned version is `1993-2025`, published
in March 2026 by the
[official source](https://sraf.nd.edu/loughranmcdonald-master-dictionary/).
Its SHA-256 is
`e2d1328682bab7d2187684fb9f5420bb730401c9eefc00daf835edd203f4859d`.
Historical dictionary availability remains a research-design decision.

Reproduce the checks with:

```sh
python project.py --download-dictionary
python project.py --check-wrds --check-sec --check-dictionary
```

The detailed, timestamped local report is
`outputs/data_access_report.json`, ignored by Git. This snapshot establishes
access to the required data categories, not complete sample coverage or
point-in-time correctness. At this initial access-check stage no DCF, tone
signal or backtest had been run. Subsequent lecture-baseline DCF validation
is recorded in [DCF_BASELINE.md](DCF_BASELINE.md).
