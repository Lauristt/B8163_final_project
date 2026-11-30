"""Optional historical access/reconciliation pulls; not portfolio inputs."""

import json
from research.config import ROOT, data_root, write_json
from research.market import connection, load_frame, save_frame


def diagnostic_financials():
    r"""Acquire optional accounting checks, reusing valid cached frames.

    >>> from unittest.mock import patch, MagicMock
    >>> frame = MagicMock()
    >>> frame.gvkey.unique.return_value = ['001690']
    >>> with patch(__name__ + '.load_frame', return_value=frame), \
    ...      patch(__name__ + '.connection') as connect, \
    ...      patch(__name__ + '.data_root'):
    ...     diagnostic_financials()
    ...     connect.return_value.__enter__.return_value.raw_sql.called
    False
    """
    queries = json.loads(
        (ROOT / "acquisition/diagnostic_queries.json").read_text()
    )
    gvkeys = tuple(sorted(load_frame("universe_full").gvkey.unique()))
    with connection() as db:
        for name, entry in queries.items():
            path = data_root() / "wrds" / f"{name}.csv.gz"
            if path.exists():
                load_frame(name)
                continue
            data = db.raw_sql(entry["query"], params={"gvkeys": gvkeys})
            save_frame(name, data, {"query": entry["query"], "gvkeys": gvkeys})


def short_access_probe():
    r"""Retrieve schema and bounded samples, not a full lending panel.

    >>> from unittest.mock import patch
    >>> import pandas as pd
    >>> with patch(__name__ + '.connection') as connect, \
    ...      patch(__name__ + '.write_json') as write:
    ...     database = connect.return_value.__enter__.return_value
    ...     database.raw_sql.return_value = pd.DataFrame()
    ...     short_access_probe()
    ...     write.call_count
    3
    """
    schema = "markit_msf_analytics_eqty_amer"
    result = {}
    with connection() as db:
        columns = db.raw_sql(
            "SELECT table_name,column_name,data_type FROM "
            "information_schema.columns WHERE table_schema=%(schema)s",
            params={"schema": schema},
        )
        write_json(
            data_root() / "markit_schema.json", columns.to_dict("records")
        )
        for year in range(2020, 2026):
            table = f"{schema}.amereqty{year}"
            sample = db.raw_sql(f"SELECT * FROM {table} LIMIT 1")
            # JSON normalizes vendor dates and missing sample values.
            result[str(year)] = json.loads(
                sample.to_json(orient="records", date_format="iso")
            )
        write_json(
            data_root() / "short_subscription_read_samples.json", result
        )
        coverage = {}
        for year in range(2021, 2026):
            data = db.raw_sql(f"""SELECT isin, min(datadate) AS first_date,
                max(datadate) AS last_date, count(*) AS records,
                count(indicativefee) AS fee_records,
                count(activeavailablequantity) AS availability_records
                FROM {schema}.amereqty{year}
                WHERE isin IN ('US0378331005','US5949181045') GROUP BY isin""")
            coverage[str(year)] = json.loads(
                data.to_json(orient="records", date_format="iso")
            )
        write_json(
            data_root() / "short_subscription_sample_coverage.json", coverage
        )
