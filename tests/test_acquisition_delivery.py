"""Delivery checks independent of live vendor availability."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
import zipfile

from acquisition import cli
from acquisition.build_package import build


def test_default_entrypoint_runs_all_stages_in_order():
    order = []
    with (
        patch.object(
            cli,
            "prepare_market",
            side_effect=lambda *a, **k: order.append("market"),
        ),
        patch.object(
            cli,
            "acquire",
            side_effect=lambda *a, **k: order.append("financials"),
        ),
        patch.object(
            cli,
            "external",
            side_effect=lambda *a, **k: order.append("external"),
        ),
        patch.object(
            cli, "pull_sec", side_effect=lambda *a, **k: order.append("sec")
        ),
    ):
        assert cli.main([]) == 0
    assert order == ["market", "financials", "external", "sec"]


def test_zip_is_deterministic_and_runs_without_parent_repository(tmp_path):
    first, second = build(tmp_path / "first.zip"), build(
        tmp_path / "second.zip"
    )
    assert first.read_bytes() == second.read_bytes()
    extracted = tmp_path / "isolated"
    with zipfile.ZipFile(first) as archive:
        assert archive.testzip() is None
        assert ".env" not in archive.namelist()
        assert not any(n.startswith("data/") for n in archive.namelist())
        archive.extractall(extracted)
    manifest = json.loads((extracted / "PACKAGE_MANIFEST.json").read_text())
    for name, expected in manifest["files"].items():
        assert hashlib.sha256((extracted / name).read_bytes()).hexdigest() == (
            expected
        )
    plan = subprocess.run(
        [sys.executable, "project.py", "--plan"],
        cwd=extracted,
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(plan.stdout)["network_requests"] == 0
    verified = subprocess.run(
        [sys.executable, "-m", "acquisition.verify"],
        cwd=extracted,
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(verified.stdout)["sec_requests"] == 10500


def test_all_published_figures_match_manifest():
    root = Path(__file__).resolve().parents[1] / "reports/latest"
    manifest = json.loads((root / "figure_manifest.json").read_text())
    assert len(manifest["figures"]) == 139
    for name, expected in manifest["figures"].items():
        assert (
            hashlib.sha256((root / name).read_bytes()).hexdigest() == expected
        )


def test_sec_denial_stops_bulk_pull_and_records_failure(tmp_path):
    import pytest

    with (
        patch.object(cli, "SecClient") as client,
        patch.object(
            cli.json,
            "loads",
            return_value=[
                {"url": "https://data.sec.gov/a", "relative": "a"},
                {"url": "https://data.sec.gov/b", "relative": "b"},
            ],
        ),
        patch.object(cli, "data_root", return_value=tmp_path),
        patch.object(cli, "write_json") as report,
    ):
        client.return_value.get.side_effect = PermissionError("SEC 403")
        with pytest.raises(PermissionError, match="SEC 403"):
            cli.pull_sec({}, "manifest")
        assert client.return_value.get.call_count == 1
        assert client.return_value.close.call_count == 1
        assert len(report.call_args.args[1]["failures"]) == 1
