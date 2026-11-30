"""Dated, same-period SEC fallbacks for standardized WRDS financial inputs."""

from datetime import date

from .facts import FactBook

FIELD_MAP = {
    "sale": "revenue",
    "oiadp": "ebit",
    "ni": "net_income",
    "txt": "tax",
    "oancf": "cfo",
    "capx": "capex",
    "dp": "depreciation",
    "dpc": "depreciation",
    "xint": "interest",
    "at": "assets",
    "act": "current_assets",
    "lct": "current_liabilities",
    "ch": "cash",
}
FLOWS = {"sale", "oiadp", "ni", "txt", "oancf", "capx", "dp", "dpc", "xint"}


class SecBridge:
    def __init__(self, payload, filings, cutoff):
        r"""Execute init with explicit inputs.

        >>> bridge = SecBridge({'facts': {}}, [], '2021-01-01')
        >>> bridge.ends, bridge.cache
        ([], {})
        """
        self.book = FactBook(
            payload,
            filings,
            {
                "filingDate": cutoff,
                "acceptanceDateTime": cutoff + "T23:59:59-05:00",
            },
        )
        self.ends = sorted(
            {
                r["end"]
                for item in self.book.data.values()
                for r in item.get("units", {}).get("USD", [])
                if r.get("accn") in self.book.allowed
                and r.get("filed", "9999") <= cutoff
            }
        )
        self.cache = {}

    def period(self, end):
        r"""Execute period with explicit inputs.

        >>> bridge = SecBridge({'facts': {}}, [], '2021-01-01')
        >>> bridge.period('2020-12-31')
        Traceback (most recent call last):
        ...
        ValueError: No unique SEC fiscal endpoint within 7 days
        """
        near = [
            (abs((date.fromisoformat(e) - date.fromisoformat(end)).days), e)
            for e in self.ends
        ]
        near = sorted(pair for pair in near if pair[0] <= 7)
        if not near or (len(near) > 1 and near[0][0] == near[1][0]):
            raise ValueError("No unique SEC fiscal endpoint within 7 days")
        return near[0][1]

    def tag(self, tag, end):
        r"""Execute tag with explicit inputs.

        >>> bridge = SecBridge({'facts': {}}, [], '2021-01-01')
        >>> bridge.tag('Cash', '2020-12-31')
        Traceback (most recent call last):
        ...
        ValueError: No unique SEC fiscal endpoint within 7 days
        """
        actual_end = self.period(end)
        begin = len(self.book.provenance)
        try:
            value = self.book.pick(tag, actual_end, tags=[tag])
            return value / 1e6, {
                "sec_period": actual_end,
                "facts": self.book.provenance[begin:].copy(),
            }
        finally:
            del self.book.provenance[begin:]

    def __call__(self, field, end, annual):
        r"""Execute call with explicit inputs.

        >>> bridge = SecBridge({'facts': {}}, [], '2021-01-01')
        >>> bridge('ch', '2020-12-31', True)
        Traceback (most recent call last):
        ...
        ValueError: No unique SEC fiscal endpoint within 7 days
        """
        key = (field, end, annual)
        if key in self.cache:
            if self.cache[key] is None:
                raise ValueError("Missing cached fallback")
            return self.cache[key]
        self.cache[key] = None
        actual_end = self.period(end)
        begin = len(self.book.provenance)
        try:
            if field == "dlc":
                value = self.book.optional(
                    "debt_current", actual_end, tags=["DebtCurrent"]
                )
                if value is None:
                    value = self.book.debt(actual_end)[1]
            elif field == "dltt":
                value = self.book.pick("debt_noncurrent", actual_end)
            elif field in FIELD_MAP:
                if field in FLOWS:
                    if not annual:
                        raise ValueError("No quarterly flow fallback")
                    value = self.book.flow(FIELD_MAP[field], actual_end)
                else:
                    value = self.book.pick(FIELD_MAP[field], actual_end)
            else:
                raise ValueError("No reviewed fallback for " + field)
            result = value / 1e6, {
                "sec_period": actual_end,
                "facts": self.book.provenance[begin:].copy(),
            }
            self.cache[key] = result
            return result
        finally:
            del self.book.provenance[begin:]
