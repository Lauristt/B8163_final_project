"""Resumable historical acquisition and matched monthly decision snapshots."""

import io
import inspect
import json
import gzip
from importlib.metadata import version
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import requests

from .backtest import eligible_on, select_holdings, simulate, statistics
from .audit import audit_prepared
from .config import (
    cache_bytes,
    data_root,
    digest,
    now,
    read_cached,
    write_json,
)
from .facts import FactBook
from .market import load_frame, universe_at
from .lexicon import load_lexicon
from .sec import SecClient
from .text import (
    comparable,
    extract_mda,
    new_sentences,
    sentences,
    tone,
)
from .valuation import run_tasks


def preparation_hash(config):
    r"""Execute preparation hash with explicit inputs.

    >>> preparation_hash({})
    Traceback (most recent call last):
    ...
    KeyError: 'research'
    """
    if config["research"].get("financial_source") == "wrds":
        from .wrds_preparation import preparation_hash as wrds_hash

        return wrds_hash(config)
    content = json.dumps(
        {k: config[k] for k in ("research", "historical_dictionary")},
        sort_keys=True,
    ).encode()
    content += inspect.getsource(prepare_filings).encode()
    for name in (
        "text.py",
        "facts.py",
        "financial_rules.py",
        "sec.py",
        "lexicon.py",
    ):
        content += (Path(__file__).parent / name).read_bytes()
    return digest(content)


def prepare_filings(selected, config, limit=None, offline=False, scope="full"):
    r"""Execute prepare filings with explicit inputs.

    >>> prepare_filings(None, {})
    Traceback (most recent call last):
    ...
    KeyError: 'research'
    """
    if config["research"].get("financial_source") == "wrds":
        from .wrds_preparation import prepare

        return prepare(selected, config, scope, limit, offline)
    lexicon, lexicon_meta = load_lexicon(config, offline)
    spec = config["research"]
    code_hash = preparation_hash(config)
    client = SecClient(offline)
    summary = []
    companies = selected.drop_duplicates("cik").sort_values("permno")
    if limit:
        companies = companies.head(limit)
    try:
        for number, company in enumerate(companies.to_dict("records"), 1):
            cik = company["cik"]
            path = data_root() / "prepared" / code_hash / f"{cik}.json"
            if path.exists():
                existing = json.loads(path.read_text())
                if existing.get("preparation_hash") == code_hash:
                    summary.append(existing["summary"])
                    print(
                        f"SEC {number}/{len(companies)} "
                        f"{company['ticker']}: cached",
                        flush=True,
                    )
                    continue
            print(
                f"SEC {number}/{len(companies)} "
                f"{company['ticker']}: filings and facts",
                flush=True,
            )
            filings, facts = client.issuer(
                cik, start=spec["warmup_start"], end=spec["end"]
            )
            sections, errors, snapshots, financial_errors = {}, {}, {}, {}
            financial_diagnostics = {}
            needed = set()
            for filing in filings:
                if filing["filingDate"] < "2020-01-01":
                    continue
                accession = filing["accessionNumber"]
                book = FactBook(facts, filings, filing)
                try:
                    snapshots[accession] = book.snapshot()
                    current = filing
                    for _ in range(3):
                        if current is None:
                            break
                        needed.add(current["accessionNumber"])
                        current = comparable(current, filings)
                except ValueError as exc:
                    financial_errors[accession] = str(exc)
                    financial_diagnostics[accession] = book.diagnose()
            # Fetch only filings needed for financially usable observations.
            # Two comparable-period comparisons identify each tone change.
            for filing in filings:
                accession = filing["accessionNumber"]
                if accession not in needed:
                    continue
                try:
                    section = extract_mda(
                        client.document(filing), filing["form"]
                    )
                    section["sentences"] = sentences(section["text"])
                    sections[accession] = section
                except ValueError as exc:
                    errors[accession] = str(exc)
            new = {}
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
                event = {
                    "filing": filing,
                    "status": "excluded",
                    "stage": "text",
                }
                try:
                    if accession in financial_errors:
                        event["stage"] = "financial"
                        event["failed_requirements"] = financial_diagnostics[
                            accession
                        ]
                        raise ValueError(financial_errors[accession])
                    if accession not in new:
                        raise ValueError(
                            errors.get(
                                accession, "Comparable MD&A pair unavailable"
                            )
                        )
                    current = new[accession]
                    previous = new.get(current["prior_accession"], {})
                    if (
                        current.get("tone") is None
                        or previous.get("tone") is None
                    ):
                        raise ValueError(
                            "Insufficient current/prior new-text tone"
                        )
                    snapshot = snapshots[accession]
                    snapshot["tone_change"] = (
                        current["tone"] - previous["tone"]
                    )
                    snapshot["tone"] = current["tone"]
                    snapshot["prior_tone"] = previous["tone"]
                    event.update(status="ok", stage="ready", snapshot=snapshot)
                except ValueError as exc:
                    event["reason"] = str(exc)
                events.append(event)
            report = {
                "cik": cik,
                "gvkey": company["gvkey"],
                "cik_link_source": company["cik_link_source"],
                "cik_link_description": company["cik_link_description"],
                "ticker": company["ticker"],
                "filings": len(filings),
                "extracted": len(sections),
                "events": len(events),
                "usable_events": sum(e["status"] == "ok" for e in events),
                "financially_usable_events": sum(
                    e["stage"] != "financial" for e in events
                ),
            }
            write_json(
                path,
                {
                    "preparation_hash": code_hash,
                    "prepared_at": now(),
                    "dictionary": lexicon_meta,
                    "company": company,
                    "events": events,
                    "sections": sections,
                    "new_text": new,
                    "extraction_errors": errors,
                    "summary": report,
                },
            )
            summary.append(report)
            print(
                f"  extracted={report['extracted']}; "
                f"usable events={report['usable_events']}/{report['events']}",
                flush=True,
            )
    finally:
        client.close()
    write_json(data_root() / "preparation_summary.json", summary)
    return summary


def treasury(spec, offline=False):
    r"""Execute treasury with explicit inputs.

    >>> from unittest.mock import patch
    >>> with patch('pathlib.Path.exists', return_value=False):
    ...     treasury({}, offline=True)
    Traceback (most recent call last):
    ...
    FileNotFoundError: Offline Treasury cache is missing
    """
    path = data_root() / "external" / "treasury_10y.csv"
    if not path.exists():
        if offline:
            raise FileNotFoundError("Offline Treasury cache is missing")
        url = (
            "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"
            f"&cosd={spec['warmup_start']}&coed={spec['end']}"
        )
        response = requests.get(url, timeout=60)
        response.raise_for_status()
        cache_bytes(path, response.content, url)
    frame = pd.read_csv(io.BytesIO(read_cached(path)))
    frame.columns = ["date", "yield"]
    frame["yield"] = pd.to_numeric(frame["yield"], errors="coerce") / 100
    return frame.dropna().sort_values("date")


def monthly_returns(series, calendar):
    r"""Complete months only, without filling gaps or partial-month returns.

    >>> series = pd.Series([.1, -.1], index=['2021-01-04', '2021-01-05'])
    >>> round(monthly_returns(series, list(series.index))['2021-01'], 8)
    -0.01
    >>> monthly_returns(series.iloc[:1], list(series.index))
    {}
    """
    grouped = series.groupby(series.index.str[:7])
    expected = pd.Series(calendar).groupby(pd.Series(calendar).str[:7]).size()
    result = {}
    for month, values in grouped:
        if len(values) == expected.get(month) and values.notna().all():
            result[month] = float((1 + values).prod() - 1)
    return result


def build_tasks(config, scope="pilot", offline=False):
    r"""Execute build tasks with explicit inputs.

    >>> build_tasks({})
    Traceback (most recent call last):
    ...
    KeyError: 'research'
    """
    spec = config["research"]
    frames = {
        n: load_frame(n)
        for n in (
            "membership",
            "links",
            "companies",
            "cik_links",
            "sectors",
            "names",
            "index",
            "rf",
        )
    }
    selected = load_frame(f"universe_{scope}")
    manifest = json.loads((data_root() / f"market_{scope}.json").read_text())
    prices = load_frame(f"prices_{scope}").sort_values(["permno", "date"])
    if prices.duplicated(["permno", "date"]).any():
        raise ValueError("Duplicate CRSP security/date rows")
    calendar = sorted(frames["index"].date.unique())
    rf = frames["rf"].set_index("date").rf.to_dict()  # WRDS stores decimals.
    spy_id = manifest["spy_permno"]
    stock = {int(p): g.set_index("date") for p, g in prices.groupby("permno")}
    rf_monthly = monthly_returns(pd.Series(rf), calendar)
    market_monthly = monthly_returns(stock[spy_id].ret, calendar)
    monthly = {p: monthly_returns(g.ret, calendar) for p, g in stock.items()}
    yields = treasury(spec, offline)
    prepared = {}
    expected_hash = preparation_hash(config)
    prepared_dir = data_root() / "prepared" / expected_hash
    missing = [
        c
        for c in selected.cik.unique()
        if not (prepared_dir / f"{c}.json").exists()
    ]
    if missing:
        raise ValueError(
            f"{len(missing)} issuers are not prepared; "
            f"run research prepare --scope {scope}"
        )
    for cik in selected.cik.unique():
        path = prepared_dir / f"{cik}.json"
        if not path.exists():
            continue
        value = json.loads(path.read_text())
        if value["preparation_hash"] != expected_hash:
            raise ValueError("Stale prepared filings; rerun research prepare")
        # Portfolio formation needs event signals and monthly financials.
        # Full text remains in the issuer cache for the separate text audit.
        for field in ("sections", "new_text", "extraction_errors"):
            value.pop(field, None)
        prepared[cik] = value
        for event in value["events"]:
            event["eligible_on"] = eligible_on(
                event["filing"]["acceptanceDateTime"],
                calendar,
                spec["filing_lag_sessions"],
            )
    tasks, metadata, ledger = [], {}, []
    decision_dates = manifest["formation_dates"]
    for decision in decision_dates:
        if scope == "pilot":
            # Fixed original cohort; retain former index members, but update
            # sector/identity eligibility at each decision date.
            eligible = universe_at(
                frames,
                decision,
                spec["excluded_sectors"],
                selected.permno.unique().tolist(),
            )
        else:
            eligible = universe_at(frames, decision, spec["excluded_sectors"])
        for company in eligible.to_dict("records"):
            permno, cik = int(company["permno"]), company["cik"]
            key = f"{decision}/{permno}"
            record = {
                "key": key,
                "decision": decision,
                "permno": permno,
                "gvkey": company["gvkey"],
                "ticker": company["ticker"],
                "gsector": company["gsector"],
                "cik": cik,
                "cik_link_source": company["cik_link_source"],
                "cik_link_description": company["cik_link_description"],
            }
            try:
                if cik not in prepared:
                    raise ValueError("Issuer preparation unavailable")
                candidates = [
                    e
                    for e in prepared[cik]["events"]
                    if e["eligible_on"] and e["eligible_on"] <= decision
                ]
                if not candidates:
                    raise ValueError(
                        "No available filing after publication lag"
                    )
                event = max(
                    candidates, key=lambda e: e["filing"]["acceptanceDateTime"]
                )
                record["accession"] = event["filing"]["accessionNumber"]
                record["stage"] = "financial"
                financial = None
                if spec.get("financial_source") == "wrds":
                    financial = prepared[cik]["monthly_financials"][decision]
                    if financial["status"] != "ok":
                        raise ValueError(financial["reason"])
                    if financial["accession"] != record["accession"]:
                        raise ValueError(
                            "Financial/text filing alignment mismatch"
                        )
                    record["financial_source"] = financial["snapshot"][
                        "financial_source"
                    ]
                    record["financial_period"] = financial["snapshot"][
                        "financial_period"
                    ]
                elif event.get("stage") == "financial":
                    raise ValueError(event["reason"])
                record["stage"] = "text"
                if event["status"] != "ok":
                    raise ValueError(event["reason"])
                record["stage"] = "price"
                if permno not in stock or decision not in stock[permno].index:
                    raise ValueError("No decision-date price")
                quote = stock[permno].loc[decision]
                if (
                    quote.dlyprcflg != "TR"
                    or quote.prc <= 0
                    or quote.tradingstatusflg != "A"
                ):
                    raise ValueError(
                        "Decision price is not an active closing trade"
                    )
                snap = event["snapshot"]
                if financial:
                    snap = {**financial["snapshot"], **snap}
                record["stage"] = "shares"
                # Catch stale CIK histories and dual-class share counts.
                share_quote = stock[permno][
                    stock[permno].index <= snap["shares_date"]
                ].tail(1)
                if share_quote.empty or quote.cfacshr <= 0:
                    raise ValueError("Missing share split-adjustment factor")
                shares = (
                    snap["shares"]
                    * float(share_quote.cfacshr.iloc[0])
                    / quote.cfacshr
                )
                if not 0.75 <= shares / (quote.shrout * 1000) <= 1.25:
                    raise ValueError(
                        "Financial/CRSP share count mismatch requires review"
                    )
                record["stage"] = "beta"
                months = [m for m in market_monthly if m <= decision[:7]][
                    -spec["beta_months"] :
                ]
                pairs = [
                    (
                        monthly[permno][m] - rf_monthly[m],
                        market_monthly[m] - rf_monthly[m],
                    )
                    for m in months
                    if m in monthly[permno] and m in rf_monthly
                ]
                if len(pairs) < spec["minimum_beta_months"]:
                    raise ValueError(
                        "Insufficient complete monthly beta observations"
                    )
                array = np.array(pairs)
                variance = np.var(array[:, 1], ddof=1)
                if variance <= 0:
                    raise ValueError("Zero market variance")
                beta = float(np.cov(array.T, ddof=1)[0, 1] / variance)
                record["stage"] = "risk_inputs"
                # Lag one observation to avoid same-day publication leakage.
                known_yields = yields[yields.date < decision]
                if known_yields.empty:
                    raise ValueError("No previously published risk-free yield")
                risk = {
                    "beta": beta,
                    "beta_observations": len(pairs),
                    "risk_free": float(known_yields["yield"].iloc[-1]),
                    "market_cap": float(quote.prc * shares),
                    "adjusted_shares": shares,
                    "price": float(quote.prc),
                }
                tasks.append((key, snap, risk, spec))
                metadata[key] = record
                record = {
                    **record,
                    "status": "input_ready",
                    "stage": "valuation",
                }
            except (ValueError, KeyError) as exc:
                record.update(status="excluded", reason=str(exc))
            ledger.append(record)
    return tasks, metadata, ledger, prices, calendar, rf, manifest


def evaluate(config, scope, output, workers=1, verify=False, offline=False):
    r"""Execute evaluate with explicit inputs.

    >>> evaluate({}, 'full', None)
    Traceback (most recent call last):
    ...
    KeyError: 'research'
    """
    spec = config["research"]
    tasks, metadata, ledger, prices, calendar, rf, manifest = build_tasks(
        config, scope, offline
    )
    if not tasks:
        write_json(output / "coverage.json", ledger)
        raise ValueError(
            "No valid historical valuation tasks; see coverage.json"
        )
    print(
        f"Calculating {len(tasks)} historical issuer/date snapshots",
        flush=True,
    )
    results = run_tasks(tasks, workers, verify)
    by_key = {r["key"]: r for r in results}
    for record in ledger:
        result = by_key.get(record["key"])
        if result:
            record["status"] = result["status"]
            if result["status"] != "ok":
                record["reason"] = result["reason"]
    write_json(
        output / "inputs.json",
        {"tasks": tasks, "config": config, "metadata": metadata},
    )
    write_json(output / "valuations.json", results)
    write_json(output / "coverage.json", ledger)
    coverage_frame = pd.DataFrame(ledger)
    coverage_frame.groupby(["decision", "status"]).size().unstack(
        fill_value=0
    ).to_csv(output / "coverage_by_month.csv")
    prepared_dir = data_root() / "prepared" / preparation_hash(config)
    coverage = audit_prepared(
        config, load_frame(f"universe_{scope}"), output, prepared_dir
    )
    valid = {}
    for result in results:
        if result["status"] == "ok":
            row = {**result, **metadata[result["key"]]}
            valid.setdefault(row["decision"], []).append(row)
    returns = {
        (r.date, int(r.permno)): float(r.ret)
        for r in prices.itertuples()
        if pd.notna(r.ret)
    }
    executable = {
        (r.date, int(r.permno)): r.dlyprcflg == "TR"
        and r.prc > 0
        and r.tradingstatusflg == "A"
        and r.conditionaltype == "RW"
        for r in prices.itertuples()
    }
    terminal = {
        (r.date, int(r.permno))
        for r in prices.itertuples()
        if r.dlydelflg == "Y"
    }
    frozen = prices[
        (prices.date >= spec["start"]) & (prices.date <= spec["end"])
    ][["date", "permno", "ret"]].copy()
    frozen["executable"] = [
        executable[(r.date, int(r.permno))] for r in frozen.itertuples()
    ]
    frozen["terminal"] = [
        (r.date, int(r.permno)) in terminal for r in frozen.itertuples()
    ]
    cache_bytes(
        output / "return_inputs.csv.gz",
        gzip.compress(frozen.to_csv(index=False).encode(), mtime=0),
        "Frozen CIZ returns/execution flags for deterministic replay",
    )
    write_json(
        output / "return_timeline.json",
        {
            "calendar": calendar,
            "rf": rf,
            "formation_dates": manifest["formation_dates"],
        },
    )
    schedules = {v: {} for v in spec["variants"]}
    schedules["equal_weight_eligible"] = {}
    for decision in manifest["formation_dates"]:
        position = np.searchsorted(calendar, decision, side="right")
        if position >= len(calendar):
            continue
        execution = calendar[position]
        candidates = valid.get(decision, [])
        for variant in spec["variants"]:
            schedules[variant][execution] = select_holdings(
                candidates, variant, spec
            )
        schedules["equal_weight_eligible"][execution] = {
            row["permno"]: 1 / len(candidates) for row in candidates
        }
    write_json(output / "orders.json", schedules)
    all_frames, summary = {}, {}
    for variant, orders in schedules.items():
        frame, trades = simulate(
            calendar,
            returns,
            executable,
            orders,
            rf,
            spec,
            terminal_events=terminal,
        )
        frame.to_csv(output / f"{variant}_daily.csv", index=False)
        trades.to_csv(output / f"{variant}_trades.csv", index=False)
        all_frames[variant] = frame
        summary[variant] = {}
        for label, begin, end in [
            ("full", spec["start"], spec["end"]),
            ("development", spec["start"], spec["development_end"]),
            ("holdout", spec["holdout_start"], spec["end"]),
        ]:
            subset = frame[(frame.date >= begin) & (frame.date <= end)]
            summary[variant][label] = statistics(subset)
        if variant in spec["variants"]:
            stress, _ = simulate(
                calendar,
                returns,
                executable,
                orders,
                rf,
                spec,
                cost_bps=spec["stress_cost_bps"],
                terminal_events=terminal,
            )
            stress.to_csv(output / f"{variant}_cost_stress.csv", index=False)
            summary[variant]["cost_stress"] = statistics(stress)
    benchmark = all_frames["baseline"][["date", "rf"]].copy()
    benchmark["return"] = [
        returns[(d, manifest["spy_permno"])] for d in benchmark.date
    ]
    benchmark["nav"] = (1 + benchmark["return"]).cumprod()
    benchmark["cash_weight"], benchmark["holdings"], benchmark["turnover"] = (
        0.0,
        1,
        0.0,
    )
    benchmark.to_csv(output / "spy_daily.csv", index=False)
    all_frames["spy"] = benchmark
    summary["spy"] = {}
    for label, begin, end in [
        ("full", spec["start"], spec["end"]),
        ("development", spec["start"], spec["development_end"]),
        ("holdout", spec["holdout_start"], spec["end"]),
    ]:
        subset = benchmark[(benchmark.date >= begin) & (benchmark.date <= end)]
        summary["spy"][label] = statistics(subset)
    for variant in spec["variants"]:
        frame = all_frames[variant]
        # Yesterday's exposure prevents returns from setting their own weight.
        exposure = 1 - frame.cash_weight.shift(1).fillna(1)
        matched = benchmark.copy()
        matched["return"] = (
            exposure * benchmark["return"] + (1 - exposure) * benchmark.rf
        )
        matched["nav"] = (1 + matched["return"]).cumprod()
        matched["cash_weight"] = frame.cash_weight
        summary[variant]["cash_matched_benchmark"] = statistics(matched)
        matched.to_csv(
            output / f"{variant}_cash_matched_benchmark.csv", index=False
        )
    _, dictionary_meta = load_lexicon(config, offline)
    write_json(output / "summary.json", summary)
    write_json(
        output / "manifest.json",
        {
            "created_at": now(),
            "scope": scope,
            "runtime": {
                "python": sys.version,
                "packages": {
                    package: version(package)
                    for package in (
                        "numpy",
                        "pandas",
                        "beautifulsoup4",
                        "lxml",
                        "requests",
                        "matplotlib",
                        "wrds",
                        "python-dotenv",
                    )
                },
            },
            "config": config,
            "configuration_sha256": digest(
                json.dumps(config, sort_keys=True).encode()
            ),
            "preparation_hash": preparation_hash(config),
            "prepared_directory": str(prepared_dir.relative_to(data_root())),
            "dictionary": dictionary_meta,
            "market": "CRSP CIZ; terminal returns included once",
            "risk_free_units": "WRDS ff.factors_daily decimals; "
            "DGS10 percent converted to decimals",
            "concurrency_verified": verify,
            "valuation_tasks": len(tasks),
            "valid_valuations": sum(r["status"] == "ok" for r in results),
            "companies": manifest["companies"],
            "filing_coverage": coverage,
            "source_hashes": {
                str(p.relative_to(data_root())): json.loads(p.read_text())[
                    "sha256"
                ]
                for p in (data_root() / "wrds").glob("*.meta.json")
            },
            "code_hashes": {
                p.name: digest(p.read_bytes())
                for p in Path(__file__).parent.glob("*.py")
            },
            "holdout_status": "predeclared 2024–2025 evaluation; "
            "pilot charts were viewed during implementation QA, "
            "so this is not a pristine unseen holdout or live test",
            "limitations": [
                "Automated MD&A boundaries require manual sample review",
                (
                    "Finalized Compustat PIT with dated SEC field/complete "
                    "snapshot fallbacks; operating leases removed from vendor "
                    "debt and cash-flow D&A used"
                    if spec.get("financial_source") == "wrds"
                    else "Entity-wide standard XBRL tags only; custom/missing "
                    "facts excluded"
                ),
                "Cash model changes forecasting/normalization, "
                "not an isolated accrual coefficient",
                "Baseline working-capital adapter uses "
                "balance-sheet operating NWC",
                "Cash includes cash equivalents; "
                "short-term investments are excluded",
                "Disclosed preferred/minority claims use carrying values",
                "Absent standard claim tags are not proof of zero claims",
                "CIZ final proceeds marked to cash "
                "on the vendor terminal-return date",
            ],
        },
    )
    return all_frames, summary
