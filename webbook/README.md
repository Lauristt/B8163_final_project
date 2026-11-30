# Research webbook

ChartBook 0.5.1 builds this documentation into the repository's `/docs`
folder. The environment is intentionally separate from the research/acquisition
lockfile, so website tooling does not change the data-pull package.

From the repository root:

```sh
uv sync --project webbook --locked
uv run --project webbook python webbook/build.py
python -m http.server 8000 --directory docs
```

Visit `http://localhost:8000`. Deploy the **contents of `docs/`** with your
static host, retaining `.nojekyll` and all underscore-prefixed asset folders.
No hosting is activated by the build. For GitHub Pages, select **Deploy from
a branch**, branch **main**, folder **/docs** under Settings → Pages.
The original method documents now live under `../references/`.

## Editing and evidence

- `chapters/*.md`: six research chapters, overview and supporting appendices.
- `chartbook.toml`: native ChartBook chart catalog and figure-index metadata.
- `static/custom.css`, `static/book.js`: local book styling and monthly browser.
- `build.py`: verifies published figure hashes, prepares ChartBook sources,
  renders HTML, adds the reviewed local assets and checks relative links.
- `../reports/latest`: canonical tracked figures; all 139 figure files are
  copied byte-for-byte. The gallery offers all 60 monthly loss charts.
- `../docs/webbook_manifest.json`: published figure checksums and build checks.

`source_inventory.md` adapts the local November 29 inventory for publication.
`procedure.md` combines the current portfolio and analytics method documents;
`dcf_interface.md` preserves the price contract. These are editable publication
copies: update them alongside the canonical documents after a method change.
Figures are refreshed automatically from `reports/latest` on each build;
prose/numerical summaries need review if the research results change.

ChartBook requires each native chart to name a dataframe. Here the linked
`figure_index` is explicitly a publication catalog (paths and SHA-256), **not**
the numeric data underlying each chart. The security-level source tables remain
local and are documented in the Analytics chapter. No vendor data extraction,
model calculation or notebook execution is performed to build the website.

## Check the build

```sh
uv run --project webbook python -m doctest webbook/build.py
# Main project environment, after building the static site:
uv run python -m pytest tests/test_webbook.py -q
uv run python -m flake8 webbook/build.py tests/test_webbook.py
```

The build uses a portable `C` subprocess locale because unsupported inherited
macOS locale values can prevent Sphinx from starting. ChartBook runs in its
restricted rendering mode. Its skipped SVGs and custom styles/scripts are
copied only from the verified published figures and this reviewed source.

ChartBook documentation: https://backofficedev.github.io/chartbook/
