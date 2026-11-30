"""Portable configuration and reproducible local artifacts."""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import tomllib

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]


def local_path(value):
    r"""Execute local path with explicit inputs.

    >>> local_path('data') == ROOT / 'data'
    True
    """
    path = Path(value).expanduser()
    return path.resolve() if path.is_absolute() else (ROOT / path).resolve()


def settings():
    r"""Execute settings with explicit inputs.

    >>> settings()['joint_portfolio']['long_weight']
    0.75
    """
    load_dotenv(ROOT / ".env", override=False)
    config = tomllib.loads((ROOT / "config/project.toml").read_text())
    return config


def data_root():
    r"""Execute data root with explicit inputs.

    >>> from unittest.mock import patch
    >>> with patch.dict(os.environ, {'DATA_DIR': 'example'}):
    ...     data_root() == ROOT / 'example/research'
    True
    """
    return local_path(os.getenv("DATA_DIR") or "data") / "research"


def output_root():
    r"""Execute output root with explicit inputs.

    >>> from unittest.mock import patch
    >>> with patch.dict(os.environ, {'OUTPUT_DIR': 'example'}):
    ...     output_root() == ROOT / 'example/research'
    True
    """
    return local_path(os.getenv("OUTPUT_DIR") or "outputs") / "research"


def digest(content):
    r"""Execute digest with explicit inputs.

    >>> digest(b'abc')
    'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'
    """
    return hashlib.sha256(content).hexdigest()


def write_json(path, value):
    r"""Execute write json with explicit inputs.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)/'nested/result.json'
    ...     write_json(p, {'x': 3})
    ...     json.loads(p.read_text())
    {'x': 3}
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(value, indent=2, allow_nan=False, default=str) + "\n"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content)
    temporary.replace(path)


def now():
    r"""Execute now with explicit inputs.

    >>> datetime.fromisoformat(now()).utcoffset().total_seconds()
    0.0
    """
    return datetime.now(timezone.utc).isoformat()


def cache_bytes(path, content, source):
    r"""Execute cache bytes with explicit inputs.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)/'item'
    ...     cache_bytes(p, b'abc', 'fixture')
    ...     read_cached(p)
    b'abc'
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(content)
    temporary.replace(path)
    write_json(
        path.with_suffix(path.suffix + ".meta.json"),
        {
            "source": source,
            "retrieved_at": now(),
            "sha256": digest(content),
            "bytes": len(content),
        },
    )


def read_cached(path):
    r"""Execute read cached with explicit inputs.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)/'item'
    ...     cache_bytes(p, b'abc', 'fixture')
    ...     _ = p.write_bytes(b'changed')
    ...     read_cached(p)
    Traceback (most recent call last):
    ...
    ValueError: Cache checksum mismatch: item
    """
    content = path.read_bytes()
    meta = json.loads(path.with_suffix(path.suffix + ".meta.json").read_text())
    if digest(content) != meta["sha256"]:
        raise ValueError(f"Cache checksum mismatch: {path.name}")
    return content
