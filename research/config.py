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
    path = Path(value).expanduser()
    return path.resolve() if path.is_absolute() else (ROOT / path).resolve()


def settings():
    load_dotenv(ROOT / ".env", override=False)
    config = tomllib.loads((ROOT / "config/project.toml").read_text())
    return config


def data_root():
    return local_path(os.getenv("DATA_DIR") or "data") / "research"


def output_root():
    return local_path(os.getenv("OUTPUT_DIR") or "outputs") / "research"


def digest(content):
    return hashlib.sha256(content).hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(value, indent=2, allow_nan=False, default=str) + "\n"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content)
    temporary.replace(path)


def now():
    return datetime.now(timezone.utc).isoformat()


def cache_bytes(path, content, source):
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
    content = path.read_bytes()
    meta = json.loads(path.with_suffix(path.suffix + ".meta.json").read_text())
    if digest(content) != meta["sha256"]:
        raise ValueError(f"Cache checksum mismatch: {path.name}")
    return content
