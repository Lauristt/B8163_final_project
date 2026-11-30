"""Standalone acquisition only. Run --plan before downloading."""

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

from research.config import ROOT, data_root, settings, write_json
from research.market import prepare_market, load_frame
from research.compustat import acquire
from research.sec import SecClient
from .external import external, legacy_dictionary


def pull_sec(config, mode):
    r"""Fetch recorded requests or discovered filings; report failures.

    >>> from unittest.mock import patch, MagicMock
    >>> with patch(__name__ + '.SecClient') as client, \
    ...      patch(__name__ + '.json.loads', return_value=[]), \
    ...      patch(__name__ + '.write_json') as report:
    ...     pull_sec({}, 'manifest')
    ...     report.call_args.args[1]['failures']
    []
    """
    failures, completed = [], 0
    client = SecClient()
    try:
        if mode == "manifest":
            requests = json.loads(
                (ROOT / "acquisition/sec_requests.json").read_text()
            )
            for entry in requests:
                try:
                    client.get(entry["url"], entry["relative"])
                    completed += 1
                except PermissionError:
                    failures.append(
                        {"error": "SEC access denied; see console"}
                    )
                    raise
                except Exception as exc:
                    failures.append(
                        {"relative": entry["relative"], "error": str(exc)}
                    )
                if (completed + len(failures)) % 100 == 0:
                    print(
                        f"SEC: {completed} complete, {len(failures)} failed",
                        flush=True,
                    )
        else:
            spec = config["research"]
            ciks = sorted(load_frame("universe_full").cik.unique())
            for cik in ciks:
                try:
                    filings, _ = client.issuer(
                        cik, spec["warmup_start"], spec["end"]
                    )
                except PermissionError:
                    failures.append({"cik": cik, "error": "SEC access denied"})
                    raise
                except Exception as exc:
                    failures.append({"cik": cik, "error": str(exc)})
                    continue
                for filing in filings:
                    try:
                        client.document(filing)
                        completed += 1
                    except PermissionError:
                        failures.append(
                            {"cik": cik, "error": "SEC access denied"}
                        )
                        raise
                    except Exception as exc:
                        failures.append(
                            {
                                "cik": cik,
                                "accession": filing["accessionNumber"],
                                "error": str(exc),
                            }
                        )
                print(f"SEC issuer {cik}: {completed} documents", flush=True)
    finally:
        client.close()
        write_json(
            data_root() / "acquisition_sec_status.json",
            {"completed": completed, "failures": failures, "mode": mode},
        )
    if failures:
        raise RuntimeError(
            f"{len(failures)} SEC requests failed. Rerun to resume."
        )


def main(argv=None):
    r"""Run acquisition stages, with an explicit no-network plan mode.

    >>> import contextlib, io
    >>> output = io.StringIO()
    >>> with contextlib.redirect_stdout(output):
    ...     result = main(['--plan'])
    >>> result, json.loads(output.getvalue())['network_requests']
    (0, 0)
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage",
        nargs="?",
        default="all",
        choices=[
            "all",
            "market",
            "financials",
            "sec",
            "external",
            "diagnostics",
        ],
    )
    parser.add_argument(
        "--plan",
        action="store_true",
        help="Describe requests without credentials or network",
    )
    parser.add_argument(
        "--sec-mode", choices=["manifest", "all-filings"], default="manifest"
    )
    parser.add_argument("--include-diagnostics", action="store_true")
    parser.add_argument("--include-pilot", action="store_true")
    args = parser.parse_args(argv)
    load_dotenv(Path(__file__).parent / ".env", override=False)
    config = settings()
    if args.plan:
        requests = json.loads(
            (ROOT / "acquisition/sec_requests.json").read_text()
        )
        print(
            json.dumps(
                {
                    "stage": args.stage,
                    "data_root": str(data_root()),
                    "period": config["research"],
                    "sec_mode": args.sec_mode,
                    "sec_manifest_requests": len(requests),
                    "include_diagnostics": args.include_diagnostics,
                    "include_pilot": args.include_pilot,
                    "network_requests": 0,
                },
                indent=2,
            )
        )
        return 0
    if args.stage in ("all", "market"):
        prepare_market(config["research"], scope="full")
        if args.include_pilot:
            prepare_market(config["research"], scope="pilot")
    if args.stage in ("all", "financials"):
        acquire(config["research"], scope="full")
    if args.stage in ("all", "external"):
        external(config)
    if args.stage in ("all", "sec"):
        pull_sec(config, args.sec_mode)
    if args.stage == "diagnostics" or args.include_diagnostics:
        from .diagnostics import diagnostic_financials, short_access_probe

        diagnostic_financials()
        short_access_probe()
        legacy_dictionary(config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
