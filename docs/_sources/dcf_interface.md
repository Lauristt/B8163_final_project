# Independent DCF prices

The current historical valuation arithmetic is in `dcf/historical.py`.
`parameters()` estimates growth, WACC and margins; `value()` projects and discounts
cash flows; `cash_price(snapshot, risk, spec)` returns the USD common-share value.
It imports neither tone logic nor portfolio construction. The lecture-compatible
single-company engine in the rest of `dcf/` remains available unchanged.

`research/valuation.py` is a compatibility adapter for the archived four-variant
experiment. The active joint strategy consumes only the independent cash price.
It never adjusts growth for tone. `research/joint.py` computes price/market-price
minus one and applies the independent tone and valuation rubrics.

## Replace the model

Implement an importable callable, for example `my_model.py` with
`def price(snapshot, risk, spec): ...`, returning one finite USD share price.
Use normalized frozen financial inputs in `snapshot`, dated market inputs in
`risk`, and estimation settings in `spec`. Monetary financial inputs and shares
are in dollars and shares, not Compustat millions. Avoid future information.
The provider must use the decision-date split-adjusted share basis. `ValueError`
may explicitly exclude an unusable valuation; programming errors propagate.

```sh
python project.py dcf-prices --from-run outputs/research/full-wrds --output outputs/custom_prices.json --provider my_model:price
```

The default provider is `dcf.historical:cash_price`. The exporter does no data
acquisition or portfolio selection. To apply the exported file, set:

```toml
[workflow]
source_run = "outputs/research/full-wrds"
dcf_prices = "outputs/custom_prices.json"
```

Then run `python project.py`. Alternatively:

```sh
python project.py research joint --from-run outputs/research/full-wrds --dcf-prices outputs/custom_prices.json --workers 2 --verify-concurrency --plot
```

Leaving `dcf_prices` empty adapts the saved cash valuations, preserving the
current run. Editing a provider does not silently rewrite those saved results:
export new prices and explicitly configure their injection.

## Price file contract, version 1

JSON uses `{"schema_version": 1, "prices": [...]}`. CSV uses these columns:

| Field | Contract |
| --- | --- |
| `decision` | ISO date of the formation snapshot |
| `permno` | Integer CRSP security ID; together with decision, the unique key |
| `available_on` | ISO date when the estimate could be known; no later than decision |
| `price_basis_date` | Must equal decision; per-share split basis matches that date |
| `currency` | `USD` |
| `status` | `ok` or `excluded` |
| `dcf_price` | Finite number for `ok`; null/empty for `excluded` |
| `model_id` | Nonempty model/version identifier |
| `reason` | Required for exclusions; otherwise may be empty |

Provide exactly one record for every task in the source `inputs.json`, including
explicit exclusions. Missing, extra and duplicate keys fail validation. Negative
prices are valid model outputs but remain ineligible under the unchanged
positive-price portfolio rule. Each run saves the accepted price records and
their checksum. Injected runs do not require the old `valuations.json`.

The exporter stamps availability and share basis with each frozen decision date;
this is a declared model contract, not an independent audit of external code.
A collaborator must not introduce future data or a different split basis. For
externally computed files, the same responsibility applies.

Upstream financial/tone/risk eligibility remains unchanged. This interface lets
you replace valuation for existing eligible snapshots; expanding the input
universe requires a separate upstream change.
