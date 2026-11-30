"""Narrow issuer-specific meanings confirmed in original filing statements.

These rules identify concepts, never substitute financial values. Every value
still requires an original accession available at the valuation event.
"""

REVIEWED_ALIASES = [
    {
        "cik": "0000796343",
        "field": "debt_noncurrent",
        "tag": "LongTermDebt",
        "from": "2022-12-02",
        "through": "2025-08-29",
        "reason": "Adobe presents this tag below total current liabilities; "
        "current debt is separately disclosed as DebtCurrent.",
        "evidence_accessions": [
            "0000796343-24-000006",
            "0000796343-25-000004",
            "0000796343-25-000107",
        ],
    },
    {
        "cik": "0000909832",
        "field": "short_term_borrowings",
        "tag": "OtherShortTermBorrowings",
        "from": "2021-08-29",
        "through": "2022-08-28",
        "reason": "Costco Note 4 identifies these as total short-term "
        "bank-facility borrowings at the two reported fiscal year ends.",
        "evidence_accession": "0000909832-22-000021",
        "annual_ends_only": ["2021-08-29", "2022-08-28"],
    },
]


def reviewed_aliases(cik, field, end):
    r"""Execute reviewed aliases with explicit inputs.

    >>> reviewed_aliases('unknown', 'debt', '2021-01-01')
    []
    """
    return [
        rule
        for rule in REVIEWED_ALIASES
        if rule["cik"] == cik
        and rule["field"] == field
        and rule["from"] <= end <= rule["through"]
        and ("annual_ends_only" not in rule or end in rule["annual_ends_only"])
    ]
