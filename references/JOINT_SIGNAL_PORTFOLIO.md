# Independent tone and DCF portfolio

The active course strategy uses two separate signals, with no tone adjustment
to DCF growth. The earlier four-variant experiment remains an archive.

## Rules and editable settings

Edit `[joint_portfolio]` in `config/project.toml`:

| Setting | Current value | Meaning |
| --- | --- | --- |
| `long_weight` | 0.75 | Long notional / portfolio NAV at rebalance |
| `short_weight` | 0.25 | Absolute short notional / NAV at rebalance |
| `tone_threshold` | 0.001 | Dictionary tone change, 0.1 percentage point |
| `dcf_threshold` | 0.15 | DCF value / market price minus one |
| `borrow_rate` | 0.02 | Assumed annual short borrowing charge |
| `cost_bps` | 10.0 | Cost per traded notional, on each buy/sell |
| `collateral_rebate_fraction` | 0.0 | Fraction of RF earned on restricted collateral |

Long when tone change **exceeds +0.001** AND DCF upside **exceeds +15%**.
Short when tone change **is below −0.001** AND DCF upside **is below −15%**.
Both signals must be finite, market price positive and estimated DCF price
positive. Nonpositive DCF values are excluded, rather than treated as shorts.
Boundary values, neutral signals and conflicting signals produce no position.
The dictionary, sentence comparison and dated financial eligibility are
inherited from the WRDS rebuild. The cash DCF variant has unadjusted growth;
no tone or combined valuation variant enters selection.

All qualifying names are held, equally weighted within each side. With L longs
and S shorts, weights are +0.75/L and −0.25/S. Counts are determined by signals,
not by the capital split. No top-ten ranking or sector cap applies. If a side
has no qualifying names, its budget stays cash. Weights must sum to 1 in
absolute target exposure; changing them never changes the signal thresholds.

## Run and reproduce

From the repository root, after producing the saved WRDS valuation run:

```sh
python project.py research joint --from-run outputs/research/full-wrds \
  --long-weight 0.75 --short-weight 0.25 \
  --tone-threshold 0.001 --dcf-threshold 0.15 --borrow-rate 0.02 \
  --workers 2 --verify-concurrency --plot \
  --output-dir outputs/research/joint-75-25
```

Use a new output directory for each experiment, or omit `--output-dir` for a
unique timestamped directory. Omit parameter overrides to use the TOML file.
Supplying only `--long-weight 0.60` automatically sets short weight to 0.40;
supplying both requires their sum to equal 1.

Replay the frozen inputs without network access or WRDS credentials:

```sh
python project.py research joint-replay \
  --from-run outputs/research/joint-75-25 --workers 2 --verify-concurrency
```

A fresh data acquisition still requires each collaborator's own credentials.
Outputs, market data and credentials stay local and are excluded from Git.
`research/signals.py` selects names; `research/long_short.py` accounts for
positions; `research/joint.py` builds and replays; `research/joint_plots.py`
exports figures. Serial and parallel selection must agree exactly.

## Timing and accounting

Signals use month-end information. Orders execute at the next trading session's
close; new positions do not earn that execution day's return. Existing holdings
earn returns before rebalancing. Unexecutable new entries remain cash, without
rescaling other names. An unexecutable held rebalance or missing held return
stops the simulation. Positions remain marked to market at the study end;
there is no final liquidation charge.

Price-only returns mark signed positions. Total return minus price-only return
is paid into cash for longs and deducted for shorts. Terminal total returns
settle a position once, without adding a second delisting return. Trading costs
apply to absolute signed changes, including closing/reversing positions.
Borrow fees accrue on prior short notional using actual calendar days / 365.

At a 75/25 rebalance, gross exposure is 100% and net exposure 50%. Accounting
cash is 50% of NAV: 25% restricted against short liabilities and 25% unrestricted.
The latter earns RF; collateral earns the configured RF fraction. Cash balance
includes short proceeds and must not be interpreted as entirely unused capital.
Exposures drift between monthly rebalances. Daily wealth identities are checked.

This is a course simulation assuming unlimited short availability, with no
recalls, broker margin calls or security-specific financing. The 2% borrowing
fee is an assumption, not observed securities-lending data. Previously viewed
historical results are exploratory; SPY is market context with different net
exposure, not an exposure-matched alpha benchmark.

## Saved 75/25 result, January 2021–December 2025

The source universe contains 444 companies. Financial, tone, market and DCF
eligibility yield 15,455 valid monthly valuations across 386 companies.
Of these, 1,633 nonpositive cash-DCF observations are excluded; 9,149 fail the
joint rubrics; 2,296 are long signals and 2,377 short signals. These are
company-month counts, not distinct companies. Across 60 formations, longs
range from 20 to 76 and shorts from 5 to 76. There are 208 distinct long issuers
and 231 distinct short issuers; an issuer can appear on both sides over time.

| Result after costs | Value |
| --- | ---: |
| Cumulative return | 33.68% |
| Annualized return | 6.00% |
| Annualized volatility | 8.61% |
| Maximum drawdown | −11.52% |
| Return with 0% assumed borrow fee | 37.05% |
| Return with 5% assumed borrow fee | 28.79% |

The 0% and 5% cases are cost sensitivity checks, not a search for the best fee.
Inspect `signal_ledger.csv` for every eligible observation and exclusion,
`monthly_selection.csv` for counts/weights, `joint_trades.csv` for executed
trades, and `joint_daily.csv` for daily performance and exposures. Source and
code hashes are in `manifest.json`; offline replay checks all daily numeric
columns and trades to 1e-12 tolerance and events exactly.
