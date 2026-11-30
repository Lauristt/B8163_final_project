"""Default end-to-end orchestration, separate from model and CLI internals."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path

from research.config import local_path, output_root, settings, write_json


def run():
    """Acquire if needed, construct the current portfolio and create analytics.

    >>> from unittest.mock import patch
    >>> with patch('workflow.execute', return_value=0) as execute:
    ...     result = run()
    >>> result
    0
    """
    return execute(settings())


def execute(config):
    """Reuse a frozen source run or build it, then run selection and reporting.

    >>> execute({})
    Traceback (most recent call last):
    ...
    KeyError: 'workflow'
    """
    from research.cli import main as research_main
    from research.joint import build
    from analytics.build import build as analytics_build
    from analytics.publish import publish

    options = config["workflow"]
    source = local_path(options["source_run"])
    if not (source / "manifest.json").exists():
        research_main(
            [
                "run",
                "--scope",
                "full",
                "--workers",
                "2",
                "--verify-concurrency",
                "--output-dir",
                str(source),
            ]
        )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = output_root() / f"{stamp}_joint"
    injected = options.get("dcf_prices", "")
    build(
        source,
        output,
        config["joint_portfolio"],
        workers=2,
        verify=True,
        plot=True,
        dcf_prices=local_path(injected) if injected else None,
    )
    analytics = local_path("analytics/results") / stamp
    analytics_build(output, analytics)
    publish(analytics, output, local_path("reports/latest"))
    write_json(
        output_root().parent / "latest_run.json",
        {
            "portfolio": os.path.relpath(output, local_path(".")),
            "analytics": os.path.relpath(analytics, local_path(".")),
        },
    )
    print(f"Completed portfolio and analytics: {output}")
    return 0


def price_command(arguments):
    """Expose provider-based price generation without portfolio assumptions.

    >>> import contextlib, io
    >>> with contextlib.redirect_stdout(io.StringIO()):
    ...     price_command(['--help'])
    Traceback (most recent call last):
    ...
    SystemExit: 0
    """
    import argparse
    from dcf.interface import export_prices

    parser = argparse.ArgumentParser(
        description="Export DCF price interface v1"
    )
    parser.add_argument("--from-run", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--provider", default="dcf.historical:cash_price")
    args = parser.parse_args(arguments)
    count = export_prices(args.from_run, args.output, args.provider)
    print(json.dumps({"price_records": count, "output": str(args.output)}))
    return 0
