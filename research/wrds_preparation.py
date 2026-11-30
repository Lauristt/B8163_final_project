"""Resumable monthly PIT financial inputs and independently cached MD&A."""

from bisect import bisect_left
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import multiprocessing
from pathlib import Path
import time

import requests

from .backtest import eligible_on
from .config import data_root, digest, now, settings, write_json
from .facts import FactBook
from .lexicon import load_lexicon
from .market import load_frame, universe_at
from .sec import SecClient
from .sec_bridge import SecBridge
from .text import comparable, extract_mda, new_sentences, sentences, tone
from .wrds_financials import WrdsFinancials


def preparation_hash(config):
    r"""Execute preparation hash with explicit inputs.

    >>> preparation_hash({})
    Traceback (most recent call last):
    ...
    KeyError: 'research'
    """
    payload = json.dumps(
        {k: config[k] for k in ("research", "historical_dictionary")},
        sort_keys=True,
    ).encode()
    for name in (
        "wrds_preparation.py",
        "wrds_financials.py",
        "sec_bridge.py",
        "compustat.py",
        "facts.py",
        "financial_rules.py",
        "text.py",
        "sec.py",
        "lexicon.py",
    ):
        payload += (Path(__file__).parent / name).read_bytes()
    for name in ("annual", "quarterly"):
        meta = (
            data_root()
            / "wrds"
            / f"compustat_pit_{name}_full.csv.gz.meta.json"
        )
        payload += json.loads(meta.read_text())["sha256"].encode()
    return digest(payload)


def text_hash():
    r"""Execute text hash with explicit inputs.

    >>> text_hash() == digest((Path(__file__).parent/'text.py').read_bytes())
    True
    """
    return digest((Path(__file__).parent / "text.py").read_bytes())


def section_path(filing):
    r"""Execute section path with explicit inputs.

    >>> section_path({'cik': '1', 'accessionNumber': 'abc'}).name
    'abc.json'
    """
    return (
        data_root()
        / "mda_sections"
        / text_hash()
        / filing["cik"]
        / (filing["accessionNumber"] + ".json")
    )


class WorkerClient(SecClient):
    def get(self, url, relative):
        r"""Execute get with explicit inputs.

        >>> from unittest.mock import patch
        >>> with patch.object(SecClient, 'get', return_value=b'cached'), \
        ...      patch('pathlib.Path.exists', return_value=True):
        ...     WorkerClient(offline=True).get('unused', 'fixture')
        b'cached'
        """
        path = data_root() / "sec" / relative
        if not (
            path.exists()
            and path.with_suffix(path.suffix + ".meta.json").exists()
        ):
            # Eight worker processes, each below one new request/second.
            time.sleep(max(0, 1.05 - (time.monotonic() - self.last_request)))
        return super().get(url, relative)


_CLIENT = None


def extract_one(args):
    r"""Execute extract one with explicit inputs.

    >>> from unittest.mock import patch
    >>> filing = {'cik': '1', 'accessionNumber': 'abc'}
    >>> with patch('pathlib.Path.exists', return_value=True), \
    ...      patch(__name__ + '.settings'), \
    ...      patch('pathlib.Path.read_text', return_value='{"status": "ok"}'):
    ...     extract_one((filing, True))
    ('ok', '1', 'abc')
    """
    global _CLIENT
    filing, offline = args
    settings()
    path = section_path(filing)
    if path.exists():
        result = json.loads(path.read_text())
        return result["status"], filing["cik"], filing["accessionNumber"]
    if _CLIENT is None:
        _CLIENT = WorkerClient(offline)
    try:
        section = extract_mda(_CLIENT.document(filing), filing["form"])
        section["sentences"] = sentences(section["text"])
        result = {"status": "ok", "section": section}
    except ValueError as exc:
        result = {"status": "text_error", "reason": str(exc)}
    except (requests.RequestException, FileNotFoundError) as exc:
        # Transient acquisition failures are never persisted as text errors.
        return (
            "download_error:" + str(exc),
            filing["cik"],
            filing["accessionNumber"],
        )
    write_json(path, result)
    return result["status"], filing["cik"], filing["accessionNumber"]


def prepare(selected, config, scope="full", limit=None, offline=False):
    r"""Execute prepare with explicit inputs.

    >>> prepare(None, {})
    Traceback (most recent call last):
    ...
    KeyError: 'research'
    """
    spec = config["research"]
    fingerprint = preparation_hash(config)
    directory = data_root() / "prepared" / fingerprint
    financial_dir = data_root() / "wrds_financials" / fingerprint
    calendar = sorted(load_frame("index").date.unique())
    market = json.loads((data_root() / f"market_{scope}.json").read_text())
    frames = {
        n: load_frame(n)
        for n in (
            "membership",
            "links",
            "companies",
            "cik_links",
            "sectors",
            "names",
        )
    }
    companies = selected.drop_duplicates("cik").sort_values("permno")
    if limit:
        companies = companies.head(limit)
    allowed = set(companies.cik)
    decisions = {}
    for decision in market["formation_dates"]:
        universe = universe_at(
            frames,
            decision,
            spec["excluded_sectors"],
            selected.permno.unique().tolist() if scope == "pilot" else None,
        )
        for company in universe.to_dict("records"):
            if company["cik"] in allowed:
                decisions.setdefault(company["cik"], {})[decision] = company
    annual = {
        g: f.to_dict("records")
        for g, f in load_frame("compustat_pit_annual_full").groupby("gvkey")
    }
    quarterly = {
        g: f.to_dict("records")
        for g, f in load_frame("compustat_pit_quarterly_full").groupby("gvkey")
    }
    client = SecClient(offline)
    needed, issuer_filings = {}, {}
    try:
        for number, company in enumerate(companies.to_dict("records"), 1):
            cik = company["cik"]
            if (directory / f"{cik}.json").exists():
                continue
            path = financial_dir / f"{cik}.json"
            filings, facts = client.issuer(
                cik, spec["warmup_start"], spec["end"]
            )
            issuer_filings[cik] = filings
            if path.exists():
                financials = json.loads(path.read_text())
            else:
                financials = {}
                for decision, identity in decisions.get(cik, {}).items():
                    g = identity["gvkey"]
                    candidates = [
                        f
                        for f in filings
                        if (
                            eligible_on(
                                f["acceptanceDateTime"],
                                calendar,
                                spec["filing_lag_sessions"],
                            )
                            or "9999"
                        )
                        <= decision
                    ]
                    if not candidates:
                        financials[decision] = {
                            "status": "excluded",
                            "reason": "No eligible filing",
                        }
                        continue
                    filing = max(
                        candidates, key=lambda f: f["acceptanceDateTime"]
                    )
                    cutoff = calendar[
                        bisect_left(calendar, decision)
                        - spec["filing_lag_sessions"]
                    ]
                    bridge = SecBridge(facts, filings, cutoff)
                    record = {
                        "accession": filing["accessionNumber"],
                        "cutoff": cutoff,
                        "gvkey": g,
                    }
                    try:
                        snapshot = WrdsFinancials(
                            annual.get(g, []),
                            quarterly.get(g, []),
                            cutoff,
                            bridge,
                        ).snapshot()
                    except ValueError as exc:
                        record["wrds_failure"] = str(exc)
                        try:
                            snapshot = FactBook(
                                facts, filings, filing
                            ).snapshot()
                            snapshot["financial_source"] = (
                                "sec_complete_fallback"
                            )
                            snapshot["financial_cutoff"] = filing["filingDate"]
                            snapshot["financial_period"] = filing["reportDate"]
                        except ValueError as fallback_exc:
                            record.update(
                                status="excluded",
                                reason=str(exc),
                                sec_failure=str(fallback_exc),
                            )
                            financials[decision] = record
                            continue
                    record.update(status="ok", snapshot=snapshot)
                    financials[decision] = record
                write_json(path, financials)
            by_accession = {f["accessionNumber"]: f for f in filings}
            for row in financials.values():
                if row["status"] != "ok":
                    continue
                filing = by_accession[row["accession"]]
                for _ in range(3):
                    if not filing:
                        break
                    needed[(cik, filing["accessionNumber"])] = filing
                    filing = comparable(filing, filings)
            if number % 25 == 0:
                print(
                    f"WRDS financial preparation: {number}/{len(companies)}",
                    flush=True,
                )
    finally:
        client.close()
    pending = [f for f in needed.values() if not section_path(f).exists()]
    print(
        f"MD&A: {len(needed):,} required sections; {len(pending):,} "
        "not yet parsed",
        flush=True,
    )
    downloads_failed = []
    with ProcessPoolExecutor(
        max_workers=8, mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        futures = [pool.submit(extract_one, (f, offline)) for f in pending]
        for count, future in enumerate(as_completed(futures), 1):
            status, cik, accession = future.result()
            if status.startswith("download_error:"):
                downloads_failed.append(
                    {"cik": cik, "accession": accession, "reason": status}
                )
            if count % 25 == 0 or count == len(pending):
                print(
                    f"MD&A completed {count}/{len(pending)}; "
                    f"download failures={len(downloads_failed)}",
                    flush=True,
                )
    write_json(directory / "download_failures.json", downloads_failed)
    if downloads_failed:
        raise ValueError(
            "Incomplete SEC acquisition; resume preparation "
            "before running the portfolio"
        )
    lexicon, lexicon_meta = load_lexicon(config, offline)
    summaries = []
    for company in companies.to_dict("records"):
        cik = company["cik"]
        path = directory / f"{cik}.json"
        if path.exists():
            summaries.append(json.loads(path.read_text())["summary"])
            continue
        filings = issuer_filings[cik]
        financials = json.loads((financial_dir / f"{cik}.json").read_text())
        sections, errors, new = {}, {}, {}
        for filing in filings:
            accession = filing["accessionNumber"]
            section_file = section_path(filing)
            if not section_file.exists():
                continue
            result = json.loads(section_file.read_text())
            if result["status"] == "ok":
                sections[accession] = result["section"]
            else:
                errors[accession] = result["reason"]
        for filing in filings:
            accession = filing["accessionNumber"]
            prior = (
                comparable(filing, filings)
                if filing.get("reportDate")
                else None
            )
            if accession not in sections or not prior:
                continue
            previous = prior["accessionNumber"]
            if previous not in sections:
                continue
            added, matches = new_sentences(
                sections[accession]["sentences"],
                sections[previous]["sentences"],
            )
            counts = tone(
                added,
                lexicon,
                spec["minimum_new_words"],
                spec["minimum_new_sentences"],
            )
            new[accession] = {
                **counts,
                "prior_accession": previous,
                "new_sentences": added,
                "matched_offsets": matches,
            }
        events = []
        for filing in filings:
            if filing["filingDate"] < "2020-01-01":
                continue
            accession = filing["accessionNumber"]
            event = {"filing": filing, "stage": "text", "status": "excluded"}
            current = new.get(accession, {})
            previous = new.get(current.get("prior_accession"), {})
            if (
                current.get("tone") is not None
                and previous.get("tone") is not None
            ):
                event.update(
                    status="ok",
                    stage="ready",
                    snapshot={
                        "tone": current["tone"],
                        "prior_tone": previous["tone"],
                        "tone_change": current["tone"] - previous["tone"],
                    },
                )
            else:
                event["reason"] = errors.get(
                    accession,
                    "Comparable MD&A pair unavailable "
                    "or insufficient new text",
                )
            events.append(event)
        financial_events = {
            r["accession"] for r in financials.values() if r["status"] == "ok"
        }
        report = {
            "cik": cik,
            "gvkey": company["gvkey"],
            "ticker": company["ticker"],
            "filings": len(filings),
            "extracted": len(sections),
            "events": len(events),
            "usable_events": sum(e["status"] == "ok" for e in events),
            "financially_usable_events": len(financial_events),
            "financially_usable_months": sum(
                r["status"] == "ok" for r in financials.values()
            ),
        }
        write_json(
            path,
            {
                "preparation_hash": fingerprint,
                "prepared_at": now(),
                "dictionary": lexicon_meta,
                "company": company,
                "events": events,
                "monthly_financials": financials,
                "sections": sections,
                "new_text": new,
                "extraction_errors": errors,
                "summary": report,
            },
        )
        summaries.append(report)
    write_json(directory / "summary.json", summaries)
    return summaries
