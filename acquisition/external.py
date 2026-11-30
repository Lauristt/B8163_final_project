"""Public Treasury and dictionary acquisition; no scoring or modeling."""

import io
import zipfile
import requests
from research.config import cache_bytes, data_root, digest, read_cached


def external(config):
    r"""Fetch FRED and the pinned dictionary, validating existing caches.

    >>> from unittest.mock import patch, MagicMock
    >>> from research.config import settings
    >>> config = settings()
    >>> with patch(__name__ + '.data_root') as root, \
    ...      patch(__name__ + '.read_cached', return_value=b'data'), \
    ...      patch(__name__ + '.digest', return_value=config[
    ...          'historical_dictionary']['sha256']):
    ...     external(config)
    """
    spec = config["research"]
    url = (
        "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"
        f"&cosd={spec['warmup_start']}&coed={spec['end']}"
    )
    path = data_root() / "external/treasury_10y.csv"
    if path.exists():
        read_cached(path)
    else:
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        cache_bytes(path, response.content, url)
    definition = config["historical_dictionary"]
    path = data_root() / "external" / definition["filename"]
    if not path.exists():
        response = requests.get(definition["archive_url"], timeout=60)
        response.raise_for_status()
        if digest(response.content) != definition["archive_sha256"]:
            raise ValueError("Dictionary archive hash mismatch")
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            content = archive.read(definition["archive_member"])
        if digest(content) != definition["sha256"]:
            raise ValueError("Dictionary member hash mismatch")
        cache_bytes(path, content, definition)
    elif digest(read_cached(path)) != definition["sha256"]:
        raise ValueError("Dictionary cache hash mismatch")


def legacy_dictionary(config):
    r"""Fetch the access-check lexicon without substituting it for research.

    >>> from unittest.mock import patch
    >>> from research.config import settings
    >>> config = settings()
    >>> with patch(__name__ + '.data_root'), \
    ...      patch(__name__ + '.read_cached', return_value=b'data'), \
    ...      patch(__name__ + '.digest', return_value='wrong'):
    ...     legacy_dictionary(config)
    Traceback (most recent call last):
    ...
    ValueError: Legacy dictionary hash mismatch
    """
    definition = config["tone"]
    # Keep the access-check artifact separate from the historical lexicon.
    url = definition["dictionary_download"]
    path = data_root() / "external/LM_1993_2025_access_check.csv"
    if path.exists():
        content = read_cached(path)
    else:
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        content = response.content
        if digest(content) != definition["dictionary_sha256"]:
            raise ValueError(
                "Legacy dictionary hash changed; do not substitute"
            )
        cache_bytes(path, content, url)
    if digest(content) != definition["dictionary_sha256"]:
        raise ValueError("Legacy dictionary hash mismatch")
