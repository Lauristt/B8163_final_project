"""Inspectable MD&A boundaries, exact sentence novelty and dictionary tone."""

from collections import Counter
import csv
import io
import re
import unicodedata
import warnings

from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

from .config import digest

WORDS = re.compile(r"[A-Za-z]+")
MDA_TITLE = (
    r"Management[’\x27s ]{0,4}\s*(?:Financial\s+)?Discussion"
    r"\s*(?:and|&)\s*Analysis"
)
MDA_SUFFIX = (
    r"(?:\s+of\s+(?:Financial\s+Condition,?\s+and\s+Results\s+of\s+Operations"
    r"|Results\s+of\s+Operations\s+and\s+Financial\s+Condition))?"
    r"(?:[ \t]*\([^()\n]{1,120}\))?\s*[.\-:–—]?\s*$"
)
HEADING_END = r"(?:[ \t]*\([^()\n]{1,120}\))?\s*[.\-:–—]?\s*$"


def heading_table(table):
    r"""Item numbers in small layout tables are not numerical data.

    >>> heading_table(BeautifulSoup(
    ...     '<table>Item 7. Management Discussion</table>', 'lxml').table)
    True
    """
    text = normalize(table.get_text("", strip=False))
    compact = re.sub(r"\s+", "", text)
    return (
        len(text) < 700
        and bool(
            re.match(r"(?:part[iv]+)?item(?:7a?|[2348])[.\-:–—]?", compact)
        )
        and any(
            word in compact
            for word in ("management", "quantitative", "financial", "controls")
        )
    )


def normalize(value):
    r"""Execute normalize with explicit inputs.

    >>> normalize('  Profit   GROWTH  ')
    'profit growth'
    """
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def extract_mda(content, form):
    r"""Execute extract mda with explicit inputs.

    >>> extract_mda(b'<p>No section boundaries.</p>', '10-K')
    Traceback (most recent call last):
    ...
    ValueError: No bounded MD&A section with sufficient narrative
    """
    with warnings.catch_warnings():
        # EDGAR inline-XBRL is often XHTML; HTML parsing is intentional.
        warnings.simplefilter("ignore", XMLParsedAsHTMLWarning)
        soup = BeautifulSoup(content, "lxml")
    for node in soup.find_all(["script", "style", "ix:header", "ix:hidden"]):
        node.decompose()
    # Remove numerical tables, while retaining narrative layout tables.
    for table in list(soup.find_all("table")):
        if table.parent is None:
            continue
        if heading_table(table):
            continue
        text = table.get_text(" ", strip=True)
        cells = table.find_all(["td", "th"])
        numeric = sum(bool(re.search(r"\d", c.get_text())) for c in cells)
        if cells and numeric / len(cells) > 0.25:
            long_cells = sum(
                len(c.get_text(" ", strip=True).split()) > 60 for c in cells
            )
            if long_cells == 0:
                table.decompose()
    # Preserve block boundaries so prose references to an item cannot become
    # section headings. Inline spans remain on the same logical line.
    for node in soup.find_all(
        ["p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr"]
    ):
        node.insert_before("\n")
        node.insert_after("\n")
    for node in soup.find_all("br"):
        node.replace_with("\n")
    for node in soup.find_all(["td", "th"]):
        node.insert_before(" ")
        node.insert_after(" ")
    # Separators inside inline spans corrupt words such as It<span>em</span>.
    text = unicodedata.normalize("NFKC", soup.get_text("", strip=False))
    text = text.replace("\u200b", "").replace("\ufeff", "")
    lines = [" ".join(line.split()) for line in text.splitlines()]
    counts = Counter(lines)
    kept = []
    for line in lines:
        if not line or re.fullmatch(r"\d{1,4}", line):
            continue
        if line.casefold() in ("table of contents", "continues on next page"):
            continue
        if re.search(
            r"\|\s*\d{4}\s*Form\s*10-[KQ]\s*\|\s*\d+\s*$", line, re.I
        ):
            continue
        if (
            counts[line] >= 3
            and len(WORDS.findall(line)) <= 12
            and not re.search(r"item|management|discussion", line, re.I)
        ):
            continue
        kept.append(line)
    text = "\n".join(kept)
    item = "7" if form == "10-K" else "2"
    starts = list(
        re.finditer(
            rf"^\s*Item\s*{item}\s*[.\-:–—]?\s*" + MDA_TITLE,
            text,
            re.I | re.M,
        )
    )
    # Numbered MD&A titles can include a registrant name or units. Reject
    # trailing TOC page numbers without excluding those legitimate variants.
    starts = [
        m
        for m in starts
        if not re.search(r"\s\d{1,4}\s*$", text[m.end() :].split("\n", 1)[0])
    ]
    if form == "10-K":
        end_pattern = (
            r"^\s*Item\s*(?:7\s*A\s*[.\-:–—]?\s*Quantitative"
            r"\s+and\s+Qualitative\s+Disclosures?"
            r"(?:\s+About\s+Market\s+Risks?)?"
            r"|8\s*[.\-:–—]?\s*(?:Consolidated\s+)?Financial\s*Statements"
            r"(?:\s+and\s+Supplementary\s+(?:Financial\s+)?Data)?)"
            + HEADING_END
        )
    else:
        end_pattern = (
            r"^\s*Item\s*(?:3\s*[.\-:–—]?\s*Quantitative"
            r"\s+and\s+Qualitative\s+Disclosures?"
            r"(?:\s+About\s+Market\s+Risks?)?"
            r"|4\s*[.\-:–—]?\s*Controls\s+and\s+Procedures)" + HEADING_END
        )
    # End headings must be complete lines. A page-break cross-reference such
    # as "Item 8. Financial Statements—Notes ..." is still MD&A narrative.
    ends = list(re.finditer(end_pattern, text, re.I | re.M))

    candidates = bounded(text, starts, ends)
    mode = "numbered_items"
    if not candidates:
        # Complete, standalone headings only: never an in-prose reference.
        standalone = list(
            re.finditer(
                r"^\s*" + MDA_TITLE + MDA_SUFFIX,
                text,
                re.I | re.M,
            )
        )
        finish = list(
            re.finditer(
                r"^\s*(?:Quantitative\s+and\s+Qualitative\s+Disclosures"
                r"\s+About\s+Market\s+Risk|Controls\s+and\s+Procedures"
                r"|(?:Consolidated\s+)?Financial\s+Statements"
                r"(?:\s+and\s+Supplementary\s+Data)?"
                r"|Risk\s+Factors(?:\s+Summary)?|Report\s+of\s+Management"
                r"|(?:Consolidated\s+)?(?:Statements?\s+of\s+"
                r"(?:Income|Operations|Comprehensive\s+Income)"
                r"|Balance\s+Sheets?)"
                r"|Reports?\s+of\s+Independent\s+Registered\s+Public"
                r"\s+Accounting\s+Firms?)\s*[.\-]?\s*$",
                text,
                re.I | re.M,
            )
        )
        candidates = bounded(
            text, standalone, sorted(ends + finish, key=lambda m: m.start())
        )
        disjoint = {c[2] for c in candidates}
        if len(disjoint) > 1:
            raise ValueError("Multiple standalone MD&A sections need review")
        mode = "standalone_headings"
    if not candidates:
        raise ValueError("No bounded MD&A section with sufficient narrative")
    _, start, end, section = max(candidates)
    return {
        "text": section,
        "document_start": start,
        "document_end": end,
        "words": len(WORDS.findall(section)),
        "document_sha256": digest(content),
        "extraction": "preserved_heading_tables_inline_words_v3",
        "boundary_mode": mode,
    }


def sentences(text):
    r"""Fixed rule splitter; spans index the saved normalized MD&A string.

    >>> prose = 'Sales rose this year. Costs also rose.'
    >>> [r['text'] for r in sentences(prose)]
    ['Sales rose this year.', 'Costs also rose.']
    """
    protected = re.sub(
        r"\b(?:U\.S|U\.K|Mr|Mrs|Dr|Inc|Corp|Co|Ltd)\.",
        lambda m: m.group().replace(".", "\u2024"),
        text,
    )
    result = []
    for match in re.finditer(
        r".+?(?:[.!?](?=\s+[A-Z0-9(\"“])|$)", protected, re.S
    ):
        begin, end = match.span()
        value = text[begin:end].strip()
        if value and len(WORDS.findall(value)) >= 3:
            result.append(
                {
                    "start": begin,
                    "end": end,
                    "text": value,
                    "normalized": normalize(value),
                }
            )
    return result


def new_sentences(current, previous):
    r"""Execute new sentences with explicit inputs.

    >>> rows = sentences('Sales rose this year. Costs also rose.')
    >>> added, matched = new_sentences(rows, rows[:1])
    >>> [r['text'] for r in added], len(matched)
    (['Costs also rose.'], 1)
    """
    prior = {row["normalized"]: row for row in previous}
    seen = set()
    added, matched = [], []
    for row in current:
        key = row["normalized"]
        if key in seen:
            continue
        seen.add(key)
        if key in prior:
            matched.append(
                {
                    "current_start": row["start"],
                    "prior_start": prior[key]["start"],
                }
            )
        else:
            added.append(row)
    return added, matched


def dictionary(content, expected_hash):
    r"""Execute dictionary with explicit inputs.

    >>> dictionary(b'wrong edition', 'expected')
    Traceback (most recent call last):
    ...
    ValueError: Dictionary checksum does not match pinned version
    """
    if digest(content) != expected_hash:
        raise ValueError("Dictionary checksum does not match pinned version")
    rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    return {
        name: frozenset(
            row["Word"].upper() for row in rows if int(row[name]) > 0
        )
        for name in ("Positive", "Negative")
    }


def tone(rows, lexicon, min_words=100, min_sentences=5):
    r"""Execute tone with explicit inputs.

    >>> tone([{'text': 'gain gain loss'}],
    ...      {'Positive': {'GAIN'}, 'Negative': {'LOSS'}}, 1, 1)['tone']
    0.3333333333333333
    """
    counts = Counter(
        w.upper() for row in rows for w in WORDS.findall(row["text"])
    )
    words = sum(counts.values())
    positive = sum(counts[w] for w in lexicon["Positive"])
    negative = sum(counts[w] for w in lexicon["Negative"])
    valid = words >= min_words and len(rows) >= min_sentences
    return {
        "words": words,
        "sentences": len(rows),
        "positive": positive,
        "negative": negative,
        "tone": (positive - negative) / words if valid else None,
        "status": "ok" if valid else "insufficient_new_text",
    }


def comparable(filing, filings):
    r"""Execute comparable with explicit inputs.

    >>> comparable({'reportDate': '2021-12-31'}, []) is None
    True
    """
    target = __import__("datetime").date.fromisoformat(filing["reportDate"])
    candidates = []
    for prior in filings:
        if prior["form"] != filing["form"] or not prior.get("reportDate"):
            continue
        date = __import__("datetime").date.fromisoformat(prior["reportDate"])
        gap = (target - date).days
        if 330 <= gap <= 400 and prior["filingDate"] < filing["filingDate"]:
            candidates.append((abs(gap - 365), prior["filingDate"], prior))
    return (
        min(candidates, key=lambda x: (x[0], x[1]))[2] if candidates else None
    )


def bounded(text, start_matches, end_matches):
    r"""Execute bounded with explicit inputs.

    >>> bounded('No headings', [], [])
    []
    """
    candidates = []
    for start in start_matches:
        following = [e for e in end_matches if e.start() > start.end()]
        if following:
            end = following[0].start()
            section = text[start.end() : end].strip()
            count = len(WORDS.findall(section))
            if 300 <= count <= 100000:
                candidates.append((count, start.end(), end, section))
    return candidates
