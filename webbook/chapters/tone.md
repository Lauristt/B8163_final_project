# Tone

<p class="chapter-deck">Measure what changed in management's language using a transparent dictionary and an explicit comparison clock.</p>

## Text inputs and boundaries

Download original 10-K and 10-Q filings from EDGAR. Extract MD&A between
recognized section headings. The parser removes numerical tables and hidden
XBRL while preserving narrative layout tables and inline words. A valid bounded
section must contain 300–100,000 words. Ambiguous or missing boundaries fail
rather than falling back to the whole filing.

A review of CMS Energy exposed a premature stop at an in-prose Item 8 reference.
The repaired parser requires complete end-heading lines. That repair and other
heading variants have regression tests; sample reviews do not certify every
filing extraction.

## Novel sentences, matched fiscal periods

Let A be the latest eligible report, B its prior-year comparable report, and C
B's prior-year comparable. Form types must match; fiscal report dates must be
330–400 days apart, and the prior filing must have been filed earlier.

1. Split each saved MD&A section using the fixed sentence rule.
2. Normalize Unicode, case and whitespace for exact comparison.
3. Compare A with B and retain sentences unique to A. Deduplicate repeated
   normalized sentences within the current report.
4. Repeat B against C. This is why a change in novel-text tone normally needs
   **three comparable reports**, not just two.
5. Require at least **100 novel words and five novel sentences** for both scores.

Sentence novelty is normalized exact matching, not semantic similarity.
Small wording changes can make a sentence count as new; economically important
repeated wording can disappear from the novelty sample.

## Dictionary and score

The active historical dictionary is the checksum-pinned LM artifact embedded in
`pysentiment2` 0.1.1, published June 2, 2020. Only its CSV is used; vendor Python
code is not imported. A newer 1993–2025 LM master downloaded for access checks
is not used in the historical strategy. No BERT inference is involved.

```text
novel_tone(A | B) = (positive token count − negative token count)
                   / all word tokens in A's novel sentences

tone_change = novel_tone(A | B) − novel_tone(B | C)
```

Tokens match positive/negative dictionary memberships. The denominator is all
novel-word tokens, not only sentiment tokens. The method does not infer sarcasm,
contextual meanings or negation scope.

## An illustrative calculation

Suppose A's novel sentences contain 1,000 words, 20 positive tokens and 10
negative tokens. Its score is 0.010. Suppose B's comparable score is 0.008.
Then the tone change is +0.002, exceeding the active +0.001 long-tone threshold.
This example is synthetic; a long position still requires the independent DCF
upside test. A score exactly equal to the threshold does not qualify.

## Output and audit trail

A tone record retains section bounds, original-document hash, sentence spans,
matched/novel sentence counts and score eligibility. Financial and text
eligibility are constructed separately; neither rewrites the other's signal.
In the saved run, comparable-tone screening removes 553 company-months: 321
unbounded sections, 60 ambiguous standalone sections, and 172 unavailable or
insufficient comparable-text cases.

Source: [`research/text.py`](https://github.com/Lauristt/B8163_final_project/blob/main/research/text.py),
[`lexicon.py`](https://github.com/Lauristt/B8163_final_project/blob/main/research/lexicon.py)
and [`wrds_preparation.py`](https://github.com/Lauristt/B8163_final_project/blob/main/research/wrds_preparation.py).
[Continue to DCF](dcf.md).
