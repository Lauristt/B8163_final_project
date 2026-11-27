"""Portable paths and atomic writes, called only by the parent process."""

from dataclasses import asdict
import json
import os
from pathlib import Path
import tempfile

from .models import company_from_dict


ROOT = Path(__file__).resolve().parents[1]


def project_path(value):
    """Resolve configured paths independently of the current shell directory.

    >>> project_path('outputs') == ROOT / 'outputs'
    True
    """
    path = Path(value).expanduser()
    return path.resolve() if path.is_absolute() else (ROOT / path).resolve()


def write_json(path, value):
    """Atomically replace JSON; reject nonstandard NaN/Infinity values.

    >>> write_json(Path('unused.json'), {'bad': float('nan')})
    Traceback (most recent call last):
        ...
    ValueError: Out of range float values are not JSON compliant: nan
    """
    content = json.dumps(value, indent=2, allow_nan=False) + '\n'
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8',
                                         dir=path.parent, delete=False) as f:
            temporary = Path(f.name)
            f.write(content)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def save_inputs(path, companies):
    """Save normalized inputs for a repeatable offline calculation.

    >>> from tempfile import TemporaryDirectory
    >>> from .fixtures import demo_companies
    >>> with TemporaryDirectory() as folder:
    ...     path = Path(folder) / 'inputs.json'
    ...     save_inputs(path, demo_companies())
    ...     load_inputs(path) == demo_companies()
    True
    """
    write_json(path, {'schema_version': 1,
                      'companies': [asdict(c) for c in companies]})


def load_inputs(path):
    """Load a versioned snapshot file; validation runs inside each task.

    >>> from tempfile import TemporaryDirectory
    >>> with TemporaryDirectory() as folder:
    ...     path = Path(folder) / 'inputs.json'
    ...     write_json(path, {'schema_version': 2, 'companies': []})
    ...     load_inputs(path)
    Traceback (most recent call last):
        ...
    ValueError: Unsupported DCF input schema
    """
    value = json.loads(Path(path).read_text())
    if value.get('schema_version') != 1:
        raise ValueError('Unsupported DCF input schema')
    return tuple(company_from_dict(c) for c in value['companies'])
