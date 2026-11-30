"""Retrieve a pre-sample dictionary artifact without importing vendor code."""

import io
import os
import zipfile

import requests

from .config import cache_bytes, data_root, digest, local_path
from .text import dictionary


def load_lexicon(config, offline=False):
    r"""Execute load lexicon with explicit inputs.

    >>> load_lexicon({})
    Traceback (most recent call last):
    ...
    KeyError: 'historical_dictionary'
    """
    definition = config["historical_dictionary"]
    path = (
        local_path(os.environ["LM_RESEARCH_DICTIONARY_PATH"])
        if os.getenv("LM_RESEARCH_DICTIONARY_PATH")
        else data_root() / "external" / definition["filename"]
    )
    if not path.exists():
        if offline:
            raise FileNotFoundError("Pre-sample dictionary cache is missing")
        response = requests.get(definition["archive_url"], timeout=60)
        response.raise_for_status()
        content = response.content
        if digest(content) != definition["archive_sha256"]:
            raise ValueError("Historical dictionary archive checksum mismatch")
        archive = zipfile.ZipFile(io.BytesIO(content))
        content = archive.read(definition["archive_member"])
        if digest(content) != definition["sha256"]:
            raise ValueError("Historical dictionary member checksum mismatch")
        cache_bytes(path, content, definition)
    content = path.read_bytes()
    lexicon = dictionary(content, definition["sha256"])
    return lexicon, {
        "version": definition["version"],
        "sha256": digest(content),
        "source": definition["publication_evidence"],
        "available_by": definition["uploaded_at"],
        "historical_vintage_verified": True,
        "verification": "PyPI release archive and extracted CSV hashes",
        "study_label": "pre_sample_dictionary",
        "positive_words": len(lexicon["Positive"]),
        "negative_words": len(lexicon["Negative"]),
        "upstream_edition_year": "Not asserted; identify by dated artifact",
        "vendor_tokenizer_used": False,
    }
