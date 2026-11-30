"""The static delivery must work beneath an arbitrary hosting subpath."""

import hashlib
import importlib.util
import json
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "webpage"


def test_static_pages_and_complete_asset_manifest():
    for name in [
        "index",
        "data_preparation",
        "tone",
        "dcf",
        "strategy",
        "backtest",
        "analytics",
        "gallery",
        "source_inventory",
        "procedure",
        "reproduce",
        "dcf_interface",
    ]:
        page = SITE / f"{name}.html"
        soup = BeautifulSoup(page.read_text(), "html.parser")
        assert soup.find("h1"), name
        assert soup.select_one('link[href*="custom.css"]'), name
    manifest = json.loads((SITE / "webbook_manifest.json").read_text())
    assert manifest["monthly_loss_charts"] == 60
    assert len(manifest["figures"]) == 139
    for path, digest in manifest["figures"].items():
        assert (
            hashlib.sha256(
                (SITE / "_static/figures" / path).read_bytes()
            ).hexdigest()
            == digest
        )
    assert (SITE / ".nojekyll").exists()


def test_webbook_links_and_named_function_documentation():
    spec = importlib.util.spec_from_file_location(
        "webbook_builder", ROOT / "webbook/build.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.check_links(SITE) > 100
    import doctest

    result = doctest.testmod(module)
    assert result.failed == 0
    assert result.attempted >= 10


def test_no_private_paths_or_raw_data_files():
    forbidden = {".parquet", ".gz", ".env", ".pkl", ".sqlite", ".zip"}
    for path in SITE.rglob("*"):
        if not path.is_file():
            continue
        assert path.suffix not in forbidden, path
        if path.suffix in {".html", ".json", ".txt"}:
            content = path.read_text()
            assert "/Users/" not in content, path
    gallery = BeautifulSoup((SITE / "gallery.html").read_text(), "html.parser")
    assert len(gallery.select("#loss-month option")) == 60
