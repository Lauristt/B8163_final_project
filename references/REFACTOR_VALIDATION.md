# Refactor validation — 2026-11-30

The strategy settings remain 75% long / 25% short, with independent tone and
valuation thresholds and no tone adjustment to growth.

- `python project.py` completed portfolio construction, analytics and figure
  publication using the existing frozen source run.
- All 15,490 frozen valuation records matched the pre-refactor results exactly,
  including the exclusions.
- Both the default saved-price adapter and the independently exported/injected
  cash-price provider reproduced the original signals, orders, trades, monthly
  selection counts, daily accounting and summary statistics exactly.
- The combined total return remained 33.68333635405012%; the run produced 4,673
  holding-period records and 180 monthly top-loss records.
- 304 pytest/doctest checks passed locally. All 191 named application functions
  have collected executable documentation, containing 400 individual examples.
  Test functions and the professor's original notebooks are outside that count.
- Flake8 passed across the entrypoints, application packages and tests.
- The ZIP was extracted independently, its pinned environment installed with
  `uv sync --locked`, and its no-network plan and offline verification passed.
  ZIP source checksums and deterministic rebuilding are tested.
- `.github/checks.yml.example` provides a CI template for tests, style,
  acquisition verification and the tracked-ZIP rebuild check. It is inactive:
  the current GitHub OAuth authorization lacks the `workflow` scope needed to
  create Actions workflows. The private frozen-reference regression skips
  when its data is absent.

Live SEC probing returned 403 for the generic public-project identification and
200 for the configured private contact. The shared package contains no personal
email. A collaborator may need `SEC_USER_AGENT` in addition to WRDS credentials.
A 403 now stops a bulk pull immediately and records the access failure instead
of attempting thousands of denied requests.

The entire multi-gigabyte dataset was not redownloaded. Fresh acquisition still
requires the collaborator's WRDS entitlements, Duo where applicable, and access
to SEC and the public dictionary/Treasury sources. Fresh/cached orchestration is
covered with mocked acquisition boundaries; the completed local end-to-end run
used frozen inputs. This distinction matters when evaluating “out of the box.”
