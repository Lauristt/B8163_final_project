"""Build a portable ZIP from canonical source; no maintained module copies."""

import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SHARED = ("__init__.py", "config.py", "market.py", "compustat.py", "sec.py")


def members(root=ROOT):
    r"""Return source-to-archive paths without data or credentials.

    >>> entries = members()
    >>> entries['project.py'].name
    'project.py'
    >>> 'research/market.py' in entries and '.env' not in entries
    True
    """
    result = {f"research/{name}": root / "research" / name for name in SHARED}
    result.update(
        {
            f"acquisition/{p.name}": p
            for p in (root / "acquisition").glob("*.py")
            if p.name not in ("project.py", "build_package.py")
        }
    )
    for name in ("sec_requests.json", "diagnostic_queries.json"):
        result[f"acquisition/{name}"] = root / "acquisition" / name
    result.update(
        {
            "project.py": root / "acquisition/project.py",
            "README.md": root / "acquisition/README.md",
            ".env.example": root / "acquisition/.env.example",
            "pyproject.toml": root / "pyproject.toml",
            "uv.lock": root / "uv.lock",
            "config/project.toml": root / "config/project.toml",
        }
    )
    return result


def build(target=None):
    r"""Write deterministic ZIP bytes with a source checksum manifest.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     target = build(Path(folder)/'code.zip')
    ...     with zipfile.ZipFile(target) as archive:
    ...         valid = archive.testzip() is None
    ...         names = archive.namelist()
    >>> valid and 'project.py' in names and 'PACKAGE_MANIFEST.json' in names
    True
    """
    target = Path(target or ROOT / "local_data_pull.zip")
    entries = {name: path.read_bytes() for name, path in members().items()}
    entries["PACKAGE_MANIFEST.json"] = json.dumps(
        {
            "files": {
                name: hashlib.sha256(data).hexdigest()
                for name, data in entries.items()
            },
            "purpose": (
                "Acquisition only; shared modules bundled "
                "from canonical source"
            ),
        },
        indent=2,
    ).encode()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(entries.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)
    return target


if __name__ == "__main__":
    print(build())
