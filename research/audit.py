"""Coverage and extraction artifacts, separate from portfolio selection."""

from collections import Counter
import html
import json

import pandas as pd

from .config import write_json
from .lexicon import load_lexicon
from .text import tone


def audit_prepared(config, selected, output, prepared_dir):
    r"""Execute audit prepared with explicit inputs.

    >>> audit_prepared({}, None, None, None)
    Traceback (most recent call last):
    ...
    KeyError: 'historical_dictionary'
    """
    lexicon, _ = load_lexicon(config, offline=True)
    reports, issues, text_rows, previews = [], Counter(), [], []
    financial_failures = Counter()
    for cik in sorted(set(selected.cik)):
        path = prepared_dir / f"{cik}.json"
        if not path.exists():
            issues["Issuer preparation missing"] += 1
            continue
        prepared = json.loads(path.read_text())
        reports.append(prepared["summary"])
        for event in prepared["events"]:
            for field in {
                row["field"] for row in event.get("failed_requirements", [])
            }:
                financial_failures[field] += 1
            if event["status"] != "ok":
                reason = event["reason"].split(" at ")[0]
                issues[reason] += 1
        for accession, section in prepared["sections"].items():
            full = tone(section["sentences"], lexicon, 100, 5)
            changed = prepared["new_text"].get(accession, {})
            text_rows.append(
                {
                    "cik": cik,
                    "accession": accession,
                    "whole_mda_tone": full["tone"],
                    "whole_mda_words": full["words"],
                    "new_tone": changed.get("tone"),
                    "new_words": changed.get("words"),
                    "new_sentences": changed.get("sentences"),
                    "matched_sentences": len(
                        changed.get("matched_offsets", [])
                    ),
                    "source_sha256": section["document_sha256"],
                }
            )
        # First/last extracted sections per issuer, without selection
        # based on tone, valuation or subsequent returns.
        keys = sorted(prepared["sections"])
        for accession in keys[:1] + keys[-1:]:
            section = prepared["sections"][accession]
            text = section["text"]
            previews.append(
                f"<article><h2>{html.escape(cik)} / "
                f"{html.escape(accession)}</h2>"
                f"<p>{section['words']:,} words</p>"
                f"<p><b>Beginning:</b> {html.escape(text[:600])}</p>"
                f"<p><b>End:</b> {html.escape(text[-600:])}</p></article>"
            )
    pd.DataFrame(reports).to_csv(output / "issuer_coverage.csv", index=False)
    pd.DataFrame(text_rows).to_csv(
        output / "text_diagnostics.csv", index=False
    )
    write_json(output / "filing_exclusions.json", dict(issues.most_common()))
    write_json(
        output / "overlapping_financial_exclusions.json",
        dict(financial_failures.most_common()),
    )
    (output / "extraction_review.html").write_text(
        '<!doctype html><html><meta charset="utf-8">'
        "<title>MD&amp;A review</title>"
        "<style>body{max-width:1000px;margin:40px auto;"
        "font:16px/1.6 sans-serif;"
        "color:#171717}article{border-top:1px solid #ddd;padding:20px 0}"
        "h2{font-size:18px}</style>"
        "<h1>Deterministic MD&amp;A boundary sample</h1>"
        "<p>These previews support manual review; generation is not proof "
        "that every extraction is correct.</p>" + "".join(previews) + "</html>"
    )
    return {
        "prepared_issuers": len(reports),
        "issuers_with_usable_events": sum(
            r["usable_events"] > 0 for r in reports
        ),
        "total_events": sum(r["events"] for r in reports),
        "issuers_with_financial_events": sum(
            r["financially_usable_events"] > 0 for r in reports
        ),
        "financially_usable_events": sum(
            r["financially_usable_events"] for r in reports
        ),
        "usable_events": sum(r["usable_events"] for r in reports),
        "extracted_sections": len(text_rows),
        "main_exclusions": dict(issues.most_common(10)),
    }
