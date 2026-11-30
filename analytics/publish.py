"""Publish selected report figures without committing private input caches."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]


def figure_files(directory):
    """Select presentation files, omitting internal QA renders.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     root = Path(folder)
    ...     _ = (root/'chart.svg').write_text('<svg/>')
    ...     _ = (root/'chart_grayscale.png').write_bytes(b'preview')
    ...     names = [p.name for p in figure_files(root)]
    >>> names
    ['chart.svg']
    """
    return sorted(
        p
        for p in directory.rglob("*")
        if p.is_file()
        and p.suffix in {".png", ".svg", ".pdf"}
        and "qa" not in p.relative_to(directory).parts
        and "_grayscale" not in p.name
    )


def publish(analytics, joint, destination):
    """Copy reviewable figures and record hashes of the originating runs.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     root = Path(folder)
    ...     a, j = root/'a', root/'j'
    ...     (a/'figures').mkdir(parents=True)
    ...     j.mkdir()
    ...     _ = (a/'figures/test.svg').write_text('<svg/>')
    ...     _ = (j/'test.png').write_bytes(b'fixture')
    ...     result = publish(a, j, root/'published')
    >>> len(result['figures'])
    2
    """
    destination.mkdir(parents=True, exist_ok=True)
    sources = {"analytics": analytics / "figures", "portfolio": joint}
    records = {}
    for group, source in sources.items():
        for path in figure_files(source):
            relative = Path(group) / path.relative_to(source)
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            records[relative.as_posix()] = hashlib.sha256(
                target.read_bytes()
            ).hexdigest()
    manifests = {}
    for name, source in [("analytics", analytics), ("portfolio", joint)]:
        path = source / "manifest.json"
        if path.exists():
            manifests[name] = {
                "run": source.name,
                "manifest_sha256": hashlib.sha256(
                    path.read_bytes()
                ).hexdigest(),
                "spec": json.loads(path.read_text())["spec"],
            }
    result = {"sources": manifests, "figures": records}
    (destination / "figure_manifest.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--analytics",
        type=Path,
        default=ROOT / "analytics/results/joint-75-25",
    )
    parser.add_argument(
        "--joint", type=Path, default=ROOT / "outputs/research/joint-75-25"
    )
    parser.add_argument("--output", type=Path, default=ROOT / "reports/latest")
    args = parser.parse_args()
    report = publish(args.analytics, args.joint, args.output)
    print(f"Published {len(report['figures'])} figures to {args.output}")
