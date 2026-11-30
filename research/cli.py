"""Reproducible research commands; all outputs and downloads remain local."""

import argparse
from datetime import datetime, timezone

from .config import local_path, output_root, settings
from .market import load_frame, prepare_market
from .pipeline import evaluate, prepare_filings


def main(argv=None):
    r"""Execute main with explicit inputs.

    >>> import contextlib, io
    >>> from unittest.mock import patch
    >>> with patch('sys.argv', ['project', '--help']), \
    ...      contextlib.redirect_stdout(io.StringIO()):
    ...     main(['--help'])
    Traceback (most recent call last):
    ...
    SystemExit: 0
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=[
            "market",
            "financials",
            "prepare",
            "backtest",
            "run",
            "replay",
            "joint",
            "joint-replay",
        ],
    )
    parser.add_argument("--scope", choices=["pilot", "full"], default="pilot")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--verify-concurrency", action="store_true")
    parser.add_argument(
        "--limit",
        type=int,
        help="Prepare only the first N issuers in this scope; diagnostic only",
    )
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--output-dir")
    parser.add_argument("--plot", action="store_true")
    parser.add_argument("--financial-source", choices=["sec", "wrds"])
    parser.add_argument("--dcf-prices", help="Version-1 DCF price JSON/CSV")
    parser.add_argument("--long-weight", type=float)
    parser.add_argument("--short-weight", type=float)
    parser.add_argument("--tone-threshold", type=float)
    parser.add_argument("--dcf-threshold", type=float)
    parser.add_argument("--borrow-rate", type=float)
    parser.add_argument(
        "--from-run", help="Saved research run for offline replay"
    )
    args = parser.parse_args(argv)
    if args.action == "financials" and args.scope != "full":
        parser.error(
            "financials requires --scope full; its cache also "
            "supports pilot preparation"
        )
    config = settings()
    if args.action in ("joint", "joint-replay"):
        if not args.from_run:
            parser.error("joint / joint-replay requires --from-run")
        from .joint import build, replay

        if args.action == "joint-replay":
            print(
                replay(
                    local_path(args.from_run),
                    args.workers,
                    args.verify_concurrency,
                )
            )
            return 0
        spec = dict(config["joint_portfolio"])
        for key in (
            "long_weight",
            "short_weight",
            "tone_threshold",
            "dcf_threshold",
            "borrow_rate",
        ):
            if getattr(args, key) is not None:
                spec[key] = getattr(args, key)
        # A single capital-budget override implies the complementary side.
        if args.long_weight is not None and args.short_weight is None:
            spec["short_weight"] = 1 - spec["long_weight"]
        if args.short_weight is not None and args.long_weight is None:
            spec["long_weight"] = 1 - spec["short_weight"]
        output = (
            local_path(args.output_dir)
            if args.output_dir
            else (
                output_root()
                / (
                    datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                    + "_joint"
                )
            )
        )
        build(
            local_path(args.from_run),
            output,
            spec,
            args.workers,
            args.verify_concurrency,
            args.plot,
            local_path(args.dcf_prices) if args.dcf_prices else None,
        )
        print(f"Saved joint portfolio: {output}", flush=True)
        return 0
    if args.financial_source:
        config["research"]["financial_source"] = args.financial_source
    if args.action == "replay":
        if not args.from_run:
            parser.error("replay requires --from-run")
        from .replay import replay_run

        print(
            replay_run(
                local_path(args.from_run),
                args.workers,
                args.verify_concurrency,
            )
        )
        return 0
    if args.action in ("market", "run"):
        if args.offline:
            selected = load_frame(f"universe_{args.scope}")
        else:
            selected, _ = prepare_market(config["research"], args.scope)
    else:
        selected = load_frame(f"universe_{args.scope}")
    if args.action == "financials" or (
        args.action == "run"
        and args.scope == "full"
        and config["research"].get("financial_source") == "wrds"
    ):
        if args.offline:
            for kind in ("annual", "quarterly"):
                load_frame(f"compustat_pit_{kind}_full")
        else:
            from .compustat import acquire

            acquire(config["research"], scope="full")
    if args.action in ("prepare", "run"):
        prepare_filings(selected, config, args.limit, args.offline, args.scope)
    if args.action in ("backtest", "run"):
        if args.limit:
            parser.error(
                "--limit is for preparation diagnostics; "
                "prepare the full scope before backtesting"
            )
        output = (
            local_path(args.output_dir)
            if args.output_dir
            else output_root()
            / (
                datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                + "_"
                + args.scope
            )
        )
        output.mkdir(parents=True, exist_ok=False)
        frames, summary = evaluate(
            config,
            args.scope,
            output,
            args.workers,
            args.verify_concurrency,
            args.offline,
        )
        if args.plot:
            from .plots import plot_portfolios

            plot_portfolios(frames, output, config["research"], args.scope)
        print(f"Saved research artifacts: {output}", flush=True)
    return 0
