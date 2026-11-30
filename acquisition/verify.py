"""Offline checks for an extracted acquisition-only delivery."""

import doctest
import importlib
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from research.config import ROOT, cache_bytes, read_cached

MODULES = (
    "acquisition.cli",
    "acquisition.external",
    "acquisition.diagnostics",
    "research.config",
    "research.market",
    "research.compustat",
    "research.sec",
)


def validate_requests(rows):
    """Reject unsafe cache paths and non-SEC URLs.

    >>> validate_requests([{'url': 'https://data.sec.gov/submissions/a.json',
    ...                     'relative': '123/a.json'}])
    1
    >>> validate_requests([{'url': 'https://example.com', 'relative': '../x'}])
    Traceback (most recent call last):
    ...
    ValueError: Invalid SEC request
    """
    paths = set()
    for row in rows:
        path = Path(row["relative"])
        if (
            path.is_absolute()
            or ".." in path.parts
            or not row["url"].startswith(
                ("https://data.sec.gov/", "https://www.sec.gov/")
            )
        ):
            raise ValueError("Invalid SEC request")
        if row["relative"] in paths:
            raise ValueError("Duplicate SEC cache path")
        paths.add(row["relative"])
    return len(paths)


def verify():
    """Run doctests with network disabled, then validate manifests and caches.

    >>> result = verify()
    >>> result["network_requests"], result["cache_integrity"]
    (0, 'passed')
    """
    failures, examples = 0, 0
    with patch(
        "requests.sessions.Session.request",
        side_effect=AssertionError("Network forbidden during tests"),
    ):
        for name in MODULES:
            result = doctest.testmod(importlib.import_module(name))
            failures += result.failed
            examples += result.attempted
        if failures:
            raise AssertionError(f"{failures} acquisition doctest failures")
        count = validate_requests(
            json.loads((ROOT / "acquisition/sec_requests.json").read_text())
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cache"
            cache_bytes(path, b"fixture", "offline test")
            assert read_cached(path) == b"fixture"
            path.write_bytes(b"corrupted")
            try:
                read_cached(path)
            except ValueError:
                pass
            else:
                raise AssertionError("Corrupt cache accepted")
    return {
        "doctest_examples": examples,
        "sec_requests": count,
        "network_requests": 0,
        "cache_integrity": "passed",
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
