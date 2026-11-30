"""Default command wiring for fresh and cached checkouts."""

from pathlib import Path
from unittest.mock import patch

import pytest

import workflow
from research.config import settings
from research.market import connection


@pytest.mark.parametrize("cached", [False, True])
def test_default_workflow_wires_every_stage(tmp_path, cached):
    config = settings()
    config["workflow"] = {
        "source_run": str(tmp_path / "source"),
        "dcf_prices": str(tmp_path / "custom.json"),
    }
    if cached:
        (tmp_path / "source").mkdir()
        (tmp_path / "source/manifest.json").write_text("{}")
    calls = []
    with (
        patch(
            "research.cli.main",
            side_effect=lambda *a, **k: calls.append("acquire_prepare_value"),
        ),
        patch(
            "research.joint.build",
            side_effect=lambda *a, **k: calls.append("select_account"),
        ) as joint,
        patch(
            "analytics.build.build",
            side_effect=lambda *a, **k: calls.append("analytics"),
        ),
        patch(
            "analytics.publish.publish",
            side_effect=lambda *a, **k: calls.append("publish"),
        ),
        patch.object(
            workflow,
            "local_path",
            side_effect=lambda p: (
                Path(p) if Path(p).is_absolute() else tmp_path / p
            ),
        ),
        patch.object(
            workflow, "output_root", return_value=tmp_path / "outputs"
        ),
    ):
        assert workflow.execute(config) == 0
    expected = ["select_account", "analytics", "publish"]
    assert calls == (
        expected if cached else ["acquire_prepare_value"] + expected
    )
    assert joint.call_args.kwargs["dcf_prices"] == tmp_path / "custom.json"
    assert joint.call_args.kwargs["verify"] is True


def test_wrds_env_credentials_are_forwarded(monkeypatch):
    monkeypatch.setenv("WRDS_USERNAME", "example_user")
    monkeypatch.setenv("WRDS_PASSWORD", "example_password")
    with patch("research.market.wrds.Connection") as factory:
        connection()
    assert factory.call_args.kwargs["wrds_username"] == "example_user"
    assert factory.call_args.kwargs["wrds_password"] == "example_password"
