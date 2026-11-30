"""Portable data-access checks and the modular lecture DCF entry point."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import time
import tomllib

from dotenv import load_dotenv
import requests
import wrds

ROOT = Path(__file__).resolve().parent
CONFIG = tomllib.loads((ROOT / "config/project.toml").read_text())
SAMPLE_PARAMS = {
    "gvkey": "001690",
    "permno": 14593,
    "start": "2024-01-01",
    "end": "2024-12-31",
}
SAMPLE_CIK = "0000320193"
WRDS_QUERIES = {
    "annual_fundamentals": """
        SELECT gvkey, datadate, sale, oancf, ib, dp, capx, at, act,
               che, lct, dlc, dltt
        FROM comp.funda WHERE gvkey=%(gvkey)s
        AND datadate BETWEEN %(start)s AND %(end)s
        AND indfmt='INDL' AND datafmt='STD' AND consol='C' AND popsrc='D'
        LIMIT 5""",
    "quarterly_fundamentals": """
        SELECT gvkey, datadate, fyearq, fqtr, saleq, ibq, oancfy,
               capxy, atq, actq, cheq, lctq, dlcq
        FROM comp.fundq WHERE gvkey=%(gvkey)s
        AND datadate BETWEEN %(start)s AND %(end)s
        AND indfmt='INDL' AND datafmt='STD' AND consol='C' AND popsrc='D'
        LIMIT 5""",
    "daily_returns": """
        SELECT permno, date, prc, ret, retx, shrout, vol FROM crsp.dsf
        WHERE permno=%(permno)s
        AND date BETWEEN %(start)s AND %(end)s LIMIT 5""",
    "sp500_membership": """
        SELECT permno, start, ending FROM crsp.dsp500list
        WHERE permno=%(permno)s LIMIT 5""",
    "security_history": """
        SELECT permno, namedt, nameendt, ticker, shrcd, exchcd
        FROM crsp.dsenames WHERE permno=%(permno)s LIMIT 5""",
    "crsp_compustat_links": """
        SELECT gvkey, lpermno, linkdt, linkenddt, linktype, linkprim
        FROM crsp.ccmxpf_linktable WHERE gvkey=%(gvkey)s LIMIT 5""",
    "cik_mapping": """
        SELECT gvkey, cik FROM comp.company
        WHERE gvkey=%(gvkey)s LIMIT 5""",
    "delisting_returns": """
        SELECT permno, dlstdt, dlret, dlstcd
        FROM crsp.dsedelist LIMIT 5""",
    "risk_free": """
        SELECT date, rf FROM ff.factors_daily
        WHERE date BETWEEN %(start)s AND %(end)s LIMIT 5""",
    "sec_filing_index": """
        SELECT fdate, form, cik, fname FROM wrdssec.dforms
        WHERE cik IN ('320193', '0000320193') AND form IN ('10-K', '10-Q')
        AND fdate BETWEEN %(start)s AND %(end)s LIMIT 5""",
}


def local_path(value):
    """Resolve relative paths from the checkout, independent of shell cwd.

    >>> local_path('data') == ROOT / 'data'
    True
    >>> local_path(ROOT / 'outputs') == ROOT / 'outputs'
    True
    """
    path = Path(value).expanduser()
    return path.resolve() if path.is_absolute() else (ROOT / path).resolve()


def dictionary_summary(content):
    r"""Validate the master CSV, excluding removed sentiment memberships.

    >>> sample = b'Word,Positive,Negative\nGAIN,2009,0\nLOSS,0,2009\n'
    >>> dictionary_summary(sample)['positive_words']
    1
    >>> dictionary_summary(b'Word,Positive,Negative\nOLD,-2020,0\n')[
    ...     'positive_words']
    0
    >>> dictionary_summary(b'<html>Not a dictionary</html>')
    Traceback (most recent call last):
        ...
    ValueError: Expected a master dictionary CSV with sentiment columns.
    """
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    if not {"Word", "Positive", "Negative"} <= set(reader.fieldnames or []):
        raise ValueError(
            "Expected a master dictionary CSV with sentiment columns."
        )
    rows = list(reader)
    if not rows:
        raise ValueError("Dictionary is empty.")
    return {
        "rows": len(rows),
        "positive_words": sum(int(row["Positive"]) > 0 for row in rows),
        "negative_words": sum(int(row["Negative"]) > 0 for row in rows),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def check_dictionary(download=False):
    r"""Validate a local official dictionary, optionally fetching it first.

    A structurally valid but different edition must fail its checksum check.
    >>> from unittest.mock import patch
    >>> sample = b'Word,Positive,Negative\nGAIN,2009,0\n'
    >>> with patch('pathlib.Path.read_bytes', return_value=sample):
    ...     check_dictionary()['status']
    'failed'
    """
    data_dir = local_path(os.getenv("DATA_DIR") or "data")
    default = (
        data_dir
        / "external"
        / "Loughran-McDonald_MasterDictionary_1993-2025.csv"
    )
    path = local_path(os.getenv("LM_DICTIONARY_PATH") or default)
    if download:
        response = requests.get(
            CONFIG["tone"]["dictionary_download"], timeout=60
        )
        response.raise_for_status()
        content = response.content
    else:
        content = path.read_bytes()
    summary = dictionary_summary(content)
    if summary["sha256"] != CONFIG["tone"]["dictionary_sha256"]:
        return {
            "status": "failed",
            "reason": "Dictionary checksum mismatch",
            **summary,
        }
    if download:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return {"status": "passed", **summary}


def check_wrds():
    """Read bounded samples with personal credentials and read-only SQL.

    No rows, usernames, passwords or connection URLs enter the report.
    >>> from unittest.mock import patch
    >>> with patch.dict(os.environ, {'WRDS_USERNAME': ''}):
    ...     check_wrds()
    {'status': 'failed', 'reason': 'Set WRDS_USERNAME in .env'}
    """
    username = os.getenv("WRDS_USERNAME")
    if not username:
        return {"status": "failed", "reason": "Set WRDS_USERNAME in .env"}
    connect_args = {
        "sslmode": "require",
        "connect_timeout": 120,
        "options": (
            "-c statement_timeout=30000 " "-c default_transaction_read_only=on"
        ),
    }
    results = {}
    with wrds.Connection(
        wrds_username=username,
        wrds_password=os.getenv("WRDS_PASSWORD") or None,
        wrds_connect_args=connect_args,
    ) as db:
        for name, sql in WRDS_QUERIES.items():
            try:
                frame = db.raw_sql(sql, params=SAMPLE_PARAMS)
                results[name] = {
                    "status": "passed" if len(frame) else "failed",
                    "rows": len(frame),
                    "columns": list(frame.columns),
                    "non_null_counts": {
                        key: int(value)
                        for key, value in frame.notna().sum().items()
                    },
                }
            except Exception as exc:
                results[name] = {
                    "status": "failed",
                    "error_type": type(exc).__name__,
                }
    return {"status": aggregate_status(results), "checks": results}


def sec_get(session, url):
    """Throttle and check a single SEC response; no retries on rejection.

    >>> from unittest.mock import Mock
    >>> session = Mock()
    >>> session.get.return_value.status_code = 403
    >>> sec_get(session, 'https://data.sec.gov/test')
    Traceback (most recent call last):
        ...
    ValueError: SEC HTTP 403
    """
    time.sleep(0.25)
    response = session.get(url, timeout=30)
    if response.status_code != 200:
        raise ValueError(f"SEC HTTP {response.status_code}")
    return response


def check_sec():
    """Check SEC metadata, XBRL and actual original 10-K/10-Q documents.

    The issuer and year are access probes, not the research universe.
    >>> from unittest.mock import patch
    >>> with patch.dict(os.environ, {'SEC_USER_AGENT': ''}):
    ...     check_sec()['status']
    'failed'
    """
    user_agent = os.getenv("SEC_USER_AGENT", "")
    if "@" not in user_agent:
        return {
            "status": "failed",
            "reason": "Set SEC_USER_AGENT with your contact email",
        }
    results = {}
    with requests.Session() as session:
        session.headers.update({"User-Agent": user_agent})
        response = sec_get(
            session,
            f"https://data.sec.gov/submissions/" f"CIK{SAMPLE_CIK}.json",
        )
        recent = response.json()["filings"]["recent"]
        results["submissions"] = {"status": "passed"}
        response = sec_get(
            session,
            "https://data.sec.gov/api/xbrl/companyfacts/"
            f"CIK{SAMPLE_CIK}.json",
        )
        facts = response.json()["facts"]
        results["companyfacts"] = {
            "status": "passed" if facts.get("us-gaap") else "failed"
        }
        for form in CONFIG["project"]["filing_forms"]:
            matches = [
                i
                for i, value in enumerate(recent["form"])
                if value == form and recent["filingDate"][i].startswith("2024")
            ]
            if not matches:
                results[form] = {
                    "status": "failed",
                    "reason": "Probe filing absent from recent",
                }
                continue
            index = matches[0]
            accession = recent["accessionNumber"][index]
            document = recent["primaryDocument"][index]
            url = (
                f"https://www.sec.gov/Archives/edgar/data/"
                f'{int(SAMPLE_CIK)}/{accession.replace("-", "")}/'
                f"{document}"
            )
            response = sec_get(session, url)
            valid = b"<html" in response.content[:10000].lower()
            results[form] = {
                "status": "passed" if valid else "failed",
                "accession": accession,
                "bytes": len(response.content),
                "sha256": hashlib.sha256(response.content).hexdigest(),
            }
    return {"status": aggregate_status(results), "checks": results}


def aggregate_status(results):
    """Require every requested check to pass.

    >>> aggregate_status({'a': {'status': 'passed'}})
    'passed'
    >>> aggregate_status({'a': {'status': 'failed'}})
    'failed'
    >>> aggregate_status({})
    'not_run'
    """
    if not results:
        return "not_run"
    return (
        "passed"
        if all(r["status"] == "passed" for r in results.values())
        else "failed"
    )


def main(argv=None):
    """Run access checks, lecture DCF or the historical research pipeline.

    >>> from unittest.mock import patch
    >>> with patch('workflow.run', return_value=0):
    ...     main([])
    0
    """
    arguments = list(sys.argv[1:] if argv is None else argv)
    if not arguments:
        from workflow import run

        return run()
    if arguments[:1] == ["dcf-prices"]:
        from workflow import price_command

        return price_command(arguments[1:])
    if arguments[:1] == ["dcf"]:
        from dcf.cli import main as dcf_main

        return dcf_main(arguments[1:])
    if arguments[:1] == ["research"]:
        from research.cli import main as research_main

        return research_main(arguments[1:])
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Commands: python project.py dcf --help or research --help",
    )
    parser.add_argument("--check-wrds", action="store_true")
    parser.add_argument("--check-sec", action="store_true")
    parser.add_argument("--check-dictionary", action="store_true")
    parser.add_argument("--download-dictionary", action="store_true")
    args = parser.parse_args(arguments)
    load_dotenv(ROOT / ".env", override=False)
    checks = {}
    actions = [
        ("wrds", args.check_wrds, check_wrds),
        ("sec", args.check_sec, check_sec),
        (
            "dictionary",
            args.check_dictionary or args.download_dictionary,
            lambda: check_dictionary(args.download_dictionary),
        ),
    ]
    for name, requested, action in actions:
        if requested:
            print(f"Checking {name}...", flush=True)
            try:
                checks[name] = action()
            except Exception as exc:
                checks[name] = {
                    "status": "failed",
                    "error_type": type(exc).__name__,
                }
            print(f'{name}: {checks[name]["status"]}', flush=True)
    if not checks:
        print(
            "Setup ready. Choose --check-wrds, --check-sec "
            "or --check-dictionary."
        )
        print("Research: python project.py research run --scope pilot --plot")
        print("DCF baseline: python project.py dcf --demo")
        return 0
    report = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "small access probes, not sample coverage validation",
        "status": aggregate_status(checks),
        "checks": checks,
    }
    output_dir = local_path(os.getenv("OUTPUT_DIR") or "outputs")
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "data_access_report.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )
    print("Saved data_access_report.json in the configured output directory.")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
