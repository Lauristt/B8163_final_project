"""Versioned price contract separating valuation providers from portfolios."""

import csv
from datetime import date
import importlib
import json
import math
from pathlib import Path

FIELDS = (
    "decision",
    "permno",
    "available_on",
    "price_basis_date",
    "currency",
    "status",
    "dcf_price",
    "model_id",
    "reason",
)


def validate_prices(rows, expected):
    """Validate complete security/date coverage and point-in-time availability.

    >>> row = dict(zip(FIELDS, ['2021-01-29', 1, '2021-01-29',
    ...     '2021-01-29', 'USD', 'ok', 12., 'example-v1', '']))
    >>> validate_prices([row], {'2021-01-29/1'})['2021-01-29/1']['dcf_price']
    12.0
    >>> validate_prices([row, row], {'2021-01-29/1'})
    Traceback (most recent call last):
    ...
    ValueError: Duplicate DCF price: 2021-01-29/1
    """
    result = {}
    for original in rows:
        row = dict(original)
        if set(FIELDS) - row.keys():
            raise ValueError("Incomplete DCF price record")
        decision = date.fromisoformat(row["decision"])
        raw_permno = row["permno"]
        row["permno"] = int(raw_permno)
        if isinstance(raw_permno, bool) or float(raw_permno) != row["permno"]:
            raise ValueError("PERMNO must be an integer")
        key = f"{row['decision']}/{row['permno']}"
        if key in result:
            raise ValueError(f"Duplicate DCF price: {key}")
        if (
            date.fromisoformat(row["available_on"]) > decision
            or row["price_basis_date"] != row["decision"]
            or row["currency"] != "USD"
            or not row["model_id"]
        ):
            raise ValueError(
                f"Invalid DCF availability, currency or basis: {key}"
            )
        if row["status"] == "ok":
            row["dcf_price"] = float(row["dcf_price"])
            if not math.isfinite(row["dcf_price"]):
                raise ValueError(f"Nonfinite DCF price: {key}")
        elif row["status"] == "excluded" and row["reason"]:
            row["dcf_price"] = None
        else:
            raise ValueError(f"Invalid DCF status/reason: {key}")
        result[key] = row
    if set(result) != set(expected):
        raise ValueError("DCF keys must exactly match requested snapshot keys")
    return result


def load_prices(path, expected):
    """Read CSV or version-1 JSON and validate its complete join key set.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)/'prices.json'
    ...     _ = p.write_text('{"schema_version": 2, "prices": []}')
    ...     load_prices(p, set())
    Traceback (most recent call last):
    ...
    ValueError: Unsupported DCF price schema
    """
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open(newline="") as stream:
            rows = list(csv.DictReader(stream))
    else:
        payload = json.loads(path.read_text())
        if payload.get("schema_version") != 1:
            raise ValueError("Unsupported DCF price schema")
        rows = payload["prices"]
    return validate_prices(rows, expected)


def export_prices(source, target, provider="dcf.historical:cash_price"):
    """Run a pure valuation provider against frozen inputs.

    >>> export_prices(  # doctest: +ELLIPSIS
    ...     Path('/missing-input-run'), Path('unused.json'))
    Traceback (most recent call last):
    ...
    FileNotFoundError: ...
    """
    payload = json.loads((Path(source) / "inputs.json").read_text())
    module, function = provider.split(":")
    calculate = getattr(importlib.import_module(module), function)
    rows = []
    for key, snapshot, risk, spec in payload["tasks"]:
        decision, permno = key.split("/")
        row = dict(
            decision=decision,
            permno=int(permno),
            available_on=decision,
            price_basis_date=decision,
            currency="USD",
            model_id=provider,
            status="ok",
            reason="",
        )
        # Providers may explicitly exclude unusable financial inputs.
        try:
            row["dcf_price"] = float(calculate(snapshot, risk, spec))
        except (ValueError, ZeroDivisionError, OverflowError) as exc:
            row.update(status="excluded", dcf_price=None, reason=str(exc))
        rows.append(row)
    validate_prices(rows, {task[0] for task in payload["tasks"]})
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    Path(target).write_text(
        json.dumps(
            {"schema_version": 1, "prices": rows}, indent=2, allow_nan=False
        )
        + "\n"
    )
    return len(rows)
