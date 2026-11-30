"""Run offline examples, cached snapshots, or current Yahoo inputs."""

import argparse
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import importlib.metadata
import os
import time
import uuid

from dotenv import load_dotenv
import pandas as pd

from .batch import run_batch
from .fixtures import demo_companies
from .models import Assumptions, ValuationTask
from .storage import ROOT, load_inputs, project_path, save_inputs, write_json


def build_parser():
    """Provide mutually exclusive data sources and explicit model settings.

    >>> build_parser().parse_args(['--demo', '--workers', '2']).workers
    2
    """
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true")
    source.add_argument("--from-json")
    source.add_argument("--tickers", nargs="+")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--verify-concurrency", action="store_true")
    parser.add_argument("--capm-start")
    parser.add_argument("--capm-end")
    parser.add_argument("--benchmark", default="^GSPC")
    parser.add_argument(
        "--capex-policy",
        default="historical",
        choices=["historical", "lecture_nvda"],
    )
    parser.add_argument(
        "--grid",
        default="lecture_scaled",
        choices=["lecture_scaled", "lecture_solution"],
    )
    parser.add_argument("--growth", type=float)
    parser.add_argument("--wacc", type=float)
    parser.add_argument("--terminal-growth", type=float, default=0.04)
    parser.add_argument("--risk-free", type=float, default=0.04)
    parser.add_argument("--output-dir")
    parser.add_argument("--plot", action="store_true")
    return parser


def write_outputs(directory, results):
    """Write separate, numbered per-company files to avoid ticker collisions.

    >>> from tempfile import TemporaryDirectory
    >>> from pathlib import Path
    >>> with TemporaryDirectory() as folder:
    ...     write_outputs(Path(folder), [])
    ...     (Path(folder) / 'summary.csv').read_text().splitlines()[0]
    'key,ticker,status,share_price,market_price,wacc,growth,reason'
    """
    columns = [
        "key",
        "ticker",
        "status",
        "share_price",
        "market_price",
        "wacc",
        "growth",
        "reason",
    ]
    with (directory / "summary.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for index, result in enumerate(results):
            row = {
                key: result.get(key, "")
                for key in ("key", "ticker", "status", "reason")
            }
            if result["status"] == "ok":
                row.update(
                    share_price=result["valuation"]["share_price"],
                    market_price=result["market_price"],
                    wacc=result["wacc_used"],
                    growth=result["growth_used"],
                )
                folder = directory / f"company-{index + 1:03d}"
                write_json(folder / "forecast.json", result["forecast"])
                write_json(folder / "sensitivity.json", result["sensitivity"])
            writer.writerow(row)


def main(argv=None):
    """Use serial acquisition, parallel pure calculations and parent writes.

    >>> main(['--demo', '--workers', '0'])
    Traceback (most recent call last):
        ...
    ValueError: workers must be between 1 and 61
    """
    args = build_parser().parse_args(argv)
    if not 1 <= args.workers <= 61:
        raise ValueError("workers must be between 1 and 61")
    if args.verify_concurrency and args.workers < 2:
        raise ValueError("Concurrency verification requires 2+ workers")
    load_dotenv(ROOT / ".env", override=False)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_id += "-" + uuid.uuid4().hex[:8]
    default = project_path(os.getenv("OUTPUT_DIR") or "outputs") / "dcf"
    directory = (
        project_path(args.output_dir)
        if args.output_dir
        else (default / run_id)
    )
    directory.mkdir(parents=True, exist_ok=False)
    acquisition_errors = []
    if args.demo:
        companies = demo_companies()
    elif args.from_json:
        companies = load_inputs(project_path(args.from_json))
    else:
        from .yahoo import fetch_yahoo

        end = (
            args.capm_end
            or pd.Timestamp.now(tz="America/New_York").date().isoformat()
        )
        start = (
            args.capm_start
            or (pd.Timestamp(end) - pd.DateOffset(years=5)).date().isoformat()
        )
        print(
            "Fetching current Yahoo inputs serially; "
            "these are not historical filing snapshots.",
            flush=True,
        )
        try:
            companies, acquisition_errors = fetch_yahoo(
                args.tickers, start, end, args.benchmark
            )
        except Exception as exc:
            companies = ()
            acquisition_errors = [
                {
                    "key": ticker,
                    "ticker": ticker,
                    "status": "error",
                    "error_type": type(exc).__name__,
                    "reason": str(exc),
                }
                for ticker in args.tickers
            ]
    save_inputs(directory / "inputs.json", companies)
    assumptions = Assumptions(
        capex_policy=args.capex_policy,
        sensitivity_profile=args.grid,
        growth_override=args.growth,
        wacc_override=args.wacc,
        terminal_growth=args.terminal_growth,
        risk_free_annual=args.risk_free,
    )
    tasks = tuple(ValuationTask(c.ticker, c, assumptions) for c in companies)
    started = time.perf_counter()
    results = run_batch(tasks, workers=args.workers)
    elapsed = time.perf_counter() - started
    verification = "not_requested"
    if args.verify_concurrency:
        if len(tasks) < 2:
            verification = "not_tested_insufficient_companies"
        else:
            sequential = run_batch(tasks, workers=1)
            if sequential != results:
                raise AssertionError("Sequential and parallel results differ")
            verification = "exact_match"
    all_results = results + acquisition_errors
    versions = {
        name: importlib.metadata.version(name) for name in ("numpy", "pandas")
    }
    if args.tickers:
        versions["yfinance"] = importlib.metadata.version("yfinance")
    report = {
        "stage": "lecture_baseline_not_full_research_strategy",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "assumptions": asdict(assumptions),
        "package_versions": versions,
        "execution": {
            "workers_requested": args.workers,
            "calculation_seconds": elapsed,
            "sequential_comparison": verification,
        },
        "results": all_results,
    }
    write_json(directory / "results.json", report)
    write_outputs(directory, all_results)
    if args.plot:
        from .plots import plot_sensitivity

        for index, result in enumerate(all_results):
            if result["status"] == "ok":
                folder = directory / f"company-{index + 1:03d}"
                plot_sensitivity(result, folder)
    for result in all_results:
        if result["status"] == "ok":
            print(
                f'{result["ticker"]}: baseline calculated; '
                f'CAPM observations={result["capm"]["observations"]}'
            )
        else:
            print(f'{result["ticker"]}: failed — {result["reason"]}')
    print(f"Results: {directory}")
    print(f"Sequential/parallel verification: {verification}")
    passed = bool(all_results) and all(
        r["status"] == "ok" for r in all_results
    )
    verified = not args.verify_concurrency or verification == "exact_match"
    return 0 if passed and verified else 1
