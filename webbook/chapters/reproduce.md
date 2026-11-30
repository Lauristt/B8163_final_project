# Reproduce and publish

## Build the webbook without a data subscription

The webbook has its own pinned ChartBook environment, separate from the
research runtime. From the repository root:

```sh
uv sync --project webbook --locked
uv run --project webbook python webbook/build.py
python -m http.server 8000 --directory docs
```

Open `http://localhost:8000`. The build reads tracked chapters, method documents
and published figures. It does not download data or connect to WRDS. ChartBook
0.5.1 renders the searchable documentation and chart catalog; the build adds
the local theme and verifies relative links and image references.

Editable sources live under `webbook/`. Ready-to-serve HTML, images, styles and
search assets live under **`docs/`**. The generated `.nojekyll` file preserves
underscore-prefixed Sphinx asset directories on GitHub Pages. Keep the entire
folder together; links work under a repository subpath as well as a domain root.

## Publish the static output

Use **`docs` as the publish/output directory** on a static host, or upload its
contents as the site artifact. No backend, credentials or build-time WRDS access
is needed. This repository update does not activate hosting.

For GitHub Pages, open the repository's **Settings → Pages**, choose
**Deploy from a branch**, then select **main** and **/docs**, and save.
The existing `.nojekyll` preserves ChartBook's underscore-prefixed assets.
No custom Actions workflow is required for this branch-based setup.

The original repository method documents have moved to **`references/`**;
`docs/` contains only the generated website. Hosting remains for you to activate.

## Run the research pipeline

In the main repository environment:

```sh
uv sync --locked
source .venv/bin/activate
cp .env.example .env
# Fill private credentials; approve Duo where required.
python project.py
```

This reuses the configured frozen source when available. Otherwise it acquires,
prepares and values the full universe before forming the portfolio and building
analytics. `outputs/latest_run.json` records the local result locations. Rebuild
the webbook after refreshing published figures, and review prose/result summaries
when changing strategy assumptions.

## Acquisition-only delivery

The tracked
[code-only acquisition ZIP](https://github.com/Lauristt/B8163_final_project/blob/main/local_data_pull.zip)
contains its own `.env.example`, `pyproject.toml`, `uv.lock` and `project.py`.
After extraction and dependency setup:

```sh
python project.py --plan
python project.py
```

Each collaborator uses their own WRDS account and entitlements. Fresh SEC access
may require a personal `SEC_USER_AGENT` contact setting: the generic project
identifier returned 403 in the recorded access check, while the private contact
succeeded. No credentials or personal contact are shipped in the webbook.

## Validation boundaries

The November 30 refactor passed 304 pytest/doctest checks, including doctests on
all 191 named application functions then counted, plus flake8. Both the saved
price adapter and the injected historical cash-price provider exactly matched
the saved portfolio. Those are recorded checks for that code revision, not a
claim that future model changes have already passed them.

The static site is a presentation of the saved run. It does not rerun valuations
in the visitor's browser. Security-level datasets and portfolio DataFrames remain
local; their definitions and published charts are documented here.
