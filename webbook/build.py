"""Build the publishable ChartBook using only tracked methods and figures."""

import base64
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUTPUT = ROOT / "webpage"
CHARTS = [
    (
        "comparison",
        "The portfolio in context",
        "analytics/comparison.png",
        "Combined 75/25, standalone 100% gross sides and SPY wealth paths.",
    ),
    (
        "long_only",
        "Standalone long portfolio",
        "analytics/long_only.png",
        "100% gross long exposure using the qualifying long names.",
    ),
    (
        "short_only",
        "Standalone short portfolio",
        "analytics/short_only.png",
        "100% gross short exposure, including assumed borrow costs.",
    ),
    (
        "drawdowns",
        "Drawdown paths",
        "analytics/drawdowns.png",
        "Underwater paths include initial NAV=1 and unrecovered episodes.",
    ),
    (
        "sectors",
        "Average sector concentration",
        "analytics/sector_concentration.png",
        "Historical GICS sectors; average gross shares include absent months.",
    ),
    (
        "sector_time",
        "Concentration through time",
        "analytics/sector_concentration_time.png",
        "Largest formation-date sector share of absolute gross exposure.",
    ),
    (
        "selection",
        "Monthly selection counts",
        "portfolio/selection_counts.png",
        "Counts follow fixed rubrics; 75/25 describes capital, not counts.",
    ),
    (
        "exposure",
        "Portfolio exposures",
        "portfolio/exposures.png",
        "Gross and net exposures drift between execution-close rebalances.",
    ),
    (
        "wealth",
        "Combined wealth",
        "portfolio/cumulative_returns.png",
        "The saved independent-signal portfolio and market context.",
    ),
]


def verify_figures(directory):
    """Reject figures whose bytes no longer match the published manifest.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     _ = (p/'figure_manifest.json').write_text('{"figures": {}}')
    ...     verify_figures(p)
    {}
    """
    manifest = json.loads((directory / "figure_manifest.json").read_text())
    for name, digest in manifest["figures"].items():
        actual = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        if actual != digest:
            raise ValueError(f"Published figure changed: {name}")
    return manifest["figures"]


def chart_html(title, content):
    """Create a self-contained chart frame from an existing PNG.

    >>> 'data:image/png;base64,YWJj' in chart_html('Demo', b'abc')
    True
    """
    from html import escape

    encoded = base64.b64encode(content).decode()
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(title)}</title>"
        "<style>body{margin:0;background:white}"
        "img{width:100%;height:auto;display:block}</style></head><body>"
        f'<img alt="{escape(title)}" src="data:image/png;base64,{encoded}">'
        "</body></html>"
    )


def gallery(months):
    """Generate a keyboard-accessible month selector and chart download links.

    >>> result = gallery(['2021-01-04'])
    >>> '<option value="2021-01-04">' in result
    True
    """
    cards = []
    for _, title, path, note in CHARTS:
        stem = path.removesuffix(".png")
        cards.append(
            f'<div class="chart-card"><h3>{title}</h3>'
            f'<img loading="lazy" alt="{title}" '
            f'src="_static/figures/{path}"><p>{note}</p>'
            f'<a href="_static/figures/{stem}.png">PNG</a> · '
            f'<a href="_static/figures/{stem}.svg">SVG</a></div>'
        )
    options = "".join(f'<option value="{m}">{m}</option>' for m in months)
    first = months[0]
    return (
        "# Chart gallery\n\nExisting figures from the saved 75/25 run. "
        "Use the PNG for viewing or SVG for scalable export.\n\n"
        '<div class="chart-grid">' + "".join(cards) + "</div>\n\n"
        "## Monthly loss browser\n\nChoose an **execution date**. The chart "
        "shows that holding period’s three largest negative position "
        "contributions, including borrowing and excluding trading costs "
        "and cash interest.\n\n"
        '<div class="chart-browser"><label for="loss-month">'
        "Holding-period execution date</label>"
        f'<select id="loss-month">{options}</select>'
        f'<img id="loss-image" alt="Largest losing positions for {first}" '
        f'src="_static/figures/analytics/bleeding_by_period/{first}.png">'
        '<p id="loss-caption" aria-live="polite">'
        f"Execution date: {first}.</p>"
        f'<a id="loss-svg" href="_static/figures/analytics/'
        f'bleeding_by_period/{first}.svg">Download selected SVG</a></div>\n\n'
        "[All monthly charts as PDF](_static/figures/analytics/"
        "bleeding_all_periods.pdf)\n\n"
        "<details><summary>All monthly PNGs and SVGs (no JavaScript needed)"
        "</summary><ul>"
        + "".join(
            f'<li>{m}: <a href="_static/figures/analytics/'
            f'bleeding_by_period/{m}.png">PNG</a> · '
            f'<a href="_static/figures/analytics/bleeding_by_period/{m}.svg">'
            "SVG</a></li>"
            for m in months
        )
        + "</ul></details>\n"
    )


def decorate(output):
    """Add local branding and interactions without changing ChartBook content.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     decorate(Path(folder))
    """
    for path in output.rglob("*.html"):
        soup = BeautifulSoup(path.read_text(), "html.parser")
        if not soup.head or not soup.select_one(".bd-main"):
            continue
        depth = len(path.relative_to(output).parts) - 1
        prefix = "../" * depth
        # Keep the documentation usable without external CDN requests.
        for node in soup.select('script[src],link[rel="stylesheet"]'):
            url = node.get("src", node.get("href", ""))
            if url.startswith("https://cdnjs.cloudflare.com/"):
                node.decompose()
        script = soup.new_tag("script", src=prefix + "_static/book.js")
        script["defer"] = ""
        soup.head.append(script)
        meta = soup.new_tag(
            "meta",
            attrs={
                "name": "description",
                "content": "B8163 webbook: data preparation, dictionary "
                "tone, modular DCF, strategy, backtest and analytics.",
            },
        )
        soup.head.append(meta)
        for node in soup.select(".ablog-sidebar-item"):
            node.decompose()
        for link in soup.select(".bd-sidebar-primary a[href]"):
            if "cb/dataframes/" in link["href"]:
                link.clear()
                link.string = "Published figure index"
        for link in soup.select("a[href]"):
            if link["href"].startswith("#_static/"):
                link["href"] = link["href"][1:]
        brand = soup.select_one(".navbar-brand")
        if brand:
            brand.clear()
            label = soup.new_tag("span")
            label["class"] = "book-brand"
            label.string = "B8163 / Research"
            brand.append(label)
        if path.name == "index.html" and path.parent == output:
            # The theme adds generic catalog sections; chapters already give
            # the complete navigation and a deliberate research introduction.
            for node in soup.select(".cb-freshness"):
                node.decompose()
            for node in soup.select(".bd-article p"):
                if node.get_text().startswith("Last updated:"):
                    node.decompose()
            for name in ("table-of-contents", "pipeline-specs"):
                section = soup.find("section", id=name)
                if section:
                    section.decompose()
                for link in soup.select(f'a[href="#{name}"]'):
                    item = link.find_parent("li")
                    if item:
                        item.decompose()
        path.write_text(str(soup))


def check_links(output):
    """Check local links, images, styles and scripts beneath the site root.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as folder:
    ...     p = Path(folder)
    ...     _ = (p/'index.html').write_text('<a href="missing.html">x</a>')
    ...     check_links(p)
    Traceback (most recent call last):
    ...
    ValueError: Broken local links: index.html -> missing.html
    """
    failures = []
    anchors = {}
    count = 0
    for path in output.rglob("*.html"):
        soup = BeautifulSoup(path.read_text(), "html.parser")
        for node in soup.select("[href], [src]"):
            value = node.get("href", node.get("src", ""))
            parsed = urlsplit(value)
            if parsed.scheme or parsed.netloc:
                continue
            target = (
                (path.parent / unquote(parsed.path)).resolve()
                if parsed.path
                else path.resolve()
            )
            if (
                not target.is_relative_to(output.resolve())
                or not target.exists()
            ):
                failures.append(f"{path.relative_to(output)} -> {value}")
            elif parsed.fragment and target.suffix == ".html":
                if target not in anchors:
                    document = BeautifulSoup(target.read_text(), "html.parser")
                    anchors[target] = {
                        n["id"] for n in document.select("[id]")
                    }
                if unquote(parsed.fragment) not in anchors[target]:
                    failures.append(f"{path.relative_to(output)} -> {value}")
            count += 1
    if failures:
        raise ValueError("Broken local links: " + "; ".join(failures[:20]))
    return count


def build():
    """Build from public tracked inputs, never from licensed raw datasets.

    >>> OUTPUT.name, ROOT == HERE.parent
    ('webpage', True)
    """
    figures = ROOT / "reports/latest"
    hashes = verify_figures(figures)
    with (HERE / "figure_index.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["figure", "sha256"])
        writer.writerows(hashes.items())
    site = HERE / "site"
    if site.exists():
        shutil.rmtree(site)
    shutil.copytree(HERE / "chapters", site)
    static = site / "_static"
    shutil.copytree(HERE / "static", static)
    for name in hashes:
        target = static / "figures" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(figures / name, target)
    months = sorted(
        p.stem
        for p in (figures / "analytics/bleeding_by_period").glob("*.png")
    )
    (site / "gallery.md").write_text(gallery(months))
    frames = HERE / "chart_html"
    frames.mkdir(exist_ok=True)
    # ChartBook's native chart catalog embeds these self-contained frames.
    for identifier, title, path, _ in CHARTS:
        (frames / f"{identifier}.html").write_text(
            chart_html(title, (figures / path).read_bytes())
        )
    result = subprocess.run(
        [
            str(Path(sys.executable).parent / "chartbook"),
            "docs",
            "build",
            str(OUTPUT),
            "--project-dir",
            str(HERE),
            "-f",
            "--strict",
        ],
        cwd=HERE,
        check=True,
        env={**os.environ, "LC_ALL": "C", "PYTHONUTF8": "1"},
    )
    assert result.returncode == 0
    # ChartBook's restricted renderer omits SVG/JS; copy only the verified
    # presentation assets and our reviewed local interaction script.
    for name in hashes:
        target = OUTPUT / "_static/figures" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(figures / name, target)
    for name in ("book.js", "custom.css"):
        shutil.copyfile(HERE / "static" / name, OUTPUT / "_static" / name)
    # Theme build templates are not browser documents or runtime assets.
    for name in ("webpack-macros.html", "sbt-webpack-macros.html"):
        (OUTPUT / "_static" / name).unlink(missing_ok=True)
    decorate(OUTPUT)
    (OUTPUT / ".nojekyll").touch()
    links = check_links(OUTPUT)
    provenance = {
        "builder": "ChartBook 0.5.1",
        "figures": hashes,
        "local_links_checked": links,
        "monthly_loss_charts": len(months),
        "raw_data_included": False,
    }
    (OUTPUT / "webbook_manifest.json").write_text(
        json.dumps(provenance, indent=2) + "\n"
    )
    print(
        f"Built {OUTPUT.name}: {links} local references checked; "
        f"{len(hashes)} figure files; {len(months)} loss periods."
    )


if __name__ == "__main__":
    build()
