"""Serial, throttled EDGAR downloads with immutable accession caches."""

import json
import os
import time

import requests

from .config import cache_bytes, data_root, read_cached


class SecClient:
    def __init__(self, offline=False):
        self.offline = offline
        self.session = requests.Session()
        user_agent = os.environ.get("SEC_USER_AGENT", "")
        if not offline and "@" not in user_agent:
            raise ValueError("Set SEC_USER_AGENT with your contact email")
        self.session.headers.update({"User-Agent": user_agent})
        self.last_request = 0.0

    def get(self, url, relative):
        path = data_root() / "sec" / relative
        if (
            path.exists()
            and path.with_suffix(path.suffix + ".meta.json").exists()
        ):
            return read_cached(path)
        if self.offline:
            raise FileNotFoundError(f"Offline SEC cache missing: {relative}")
        for attempt in range(3):
            time.sleep(max(0, 0.3 - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            response = self.session.get(url, timeout=60)
            if response.status_code in (429, 503) and attempt < 2:
                time.sleep(2 ** (attempt + 1))
                continue
            response.raise_for_status()
            cache_bytes(path, response.content, url)
            return response.content
        raise RuntimeError("SEC request did not complete")

    def json(self, url, relative):
        return json.loads(self.get(url, relative))

    def issuer(self, cik, start="2018-01-01", end="2025-12-31"):
        cik = str(cik).zfill(10)
        metadata = self.json(
            f"https://data.sec.gov/submissions/CIK{cik}.json",
            f"{cik}/submissions.json",
        )
        batches = [metadata["filings"]["recent"]]
        for old in metadata["filings"].get("files", []):
            if old["filingTo"] >= start and old["filingFrom"] <= end:
                batches.append(
                    self.json(
                        "https://data.sec.gov/submissions/" + old["name"],
                        f"{cik}/{old['name']}",
                    )
                )
        rows = {}
        for batch in batches:
            for i, form in enumerate(batch["form"]):
                filed = batch["filingDate"][i]
                if form not in ("10-K", "10-Q") or not start <= filed <= end:
                    continue
                row = {
                    key: values[i]
                    for key, values in batch.items()
                    if isinstance(values, list) and len(values) > i
                }
                row["cik"] = cik
                acceptance = row.get("acceptanceDateTime")
                if not acceptance:
                    # Dated fallback; never infer a morning release.
                    acceptance = filed + "T23:59:59-05:00"
                    row["acceptance_precision"] = "date_only_conservative"
                else:
                    row["acceptance_precision"] = "timestamp"
                row["acceptanceDateTime"] = acceptance
                rows[row["accessionNumber"]] = row
        facts = self.json(
            f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
            f"{cik}/companyfacts.json",
        )
        return sorted(rows.values(), key=lambda x: x["filingDate"]), facts

    def document(self, filing):
        accession = filing["accessionNumber"]
        document = filing["primaryDocument"]
        if not document or "/" in document or ".." in document:
            raise ValueError("Invalid primary document name")
        url = (
            f"https://www.sec.gov/Archives/edgar/data/"
            f"{int(filing['cik'])}/{accession.replace('-', '')}/"
            f"{document}"
        )
        return self.get(url, f"{filing['cik']}/{accession}/{document}")

    def close(self):
        self.session.close()
