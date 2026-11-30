"""Read-only WRDS acquisition, dated identifiers and deterministic sampling."""

import io
import json
import os

import numpy as np
import pandas as pd
import wrds

from .config import cache_bytes, data_root, read_cached, write_json

IDENTIFIERS = {"gvkey": str, "cik": str, "gsector": str}


def load_frame(name):
    r"""Execute load frame with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> from unittest.mock import patch
    >>> with tempfile.TemporaryDirectory() as folder, \
    ...      patch(__name__ + '.data_root', return_value=Path(folder)):
    ...     save_frame('fixture', pd.DataFrame({'gvkey': ['001234']}), 'test')
    ...     load_frame('fixture').gvkey.tolist()
    ['001234']
    """
    path = data_root() / "wrds" / f"{name}.csv.gz"
    return pd.read_csv(
        io.BytesIO(read_cached(path)),
        compression="gzip",
        dtype=IDENTIFIERS,
        low_memory=False,
    )


def save_frame(name, frame, source):
    r"""Execute save frame with explicit inputs.

    >>> import tempfile
    >>> from pathlib import Path
    >>> from unittest.mock import patch
    >>> with tempfile.TemporaryDirectory() as folder, \
    ...      patch(__name__ + '.data_root', return_value=Path(folder)):
    ...     save_frame('fixture', pd.DataFrame({'gvkey': ['001234']}), 'test')
    ...     load_frame('fixture').gvkey.tolist()
    ['001234']
    """
    content = frame.to_csv(index=False).encode()
    import gzip

    cache_bytes(
        data_root() / "wrds" / f"{name}.csv.gz",
        gzip.compress(content, mtime=0),
        source,
    )


def connection():
    r"""Execute connection with explicit inputs.

    >>> from unittest.mock import patch
    >>> with patch.dict(os.environ, {'WRDS_USERNAME': ''}):
    ...     connection()
    Traceback (most recent call last):
    ...
    ValueError: Set your own WRDS_USERNAME in the private .env
    """
    username = os.environ.get("WRDS_USERNAME")
    if not username:
        raise ValueError("Set your own WRDS_USERNAME in the private .env")
    return wrds.Connection(
        wrds_username=username,
        wrds_password=os.getenv("WRDS_PASSWORD") or None,
        wrds_connect_args={
            "sslmode": "require",
            "connect_timeout": 60,
            "options": "-c statement_timeout=180000 "
            "-c default_transaction_read_only=on",
        },
    )


def download_catalog(spec, refresh=False):
    r"""Execute download catalog with explicit inputs.

    >>> from unittest.mock import patch
    >>> with patch(__name__ + '.connection',
    ...            side_effect=ValueError('no account')), \
    ...      patch('pathlib.Path.exists', return_value=False):
    ...     download_catalog({})
    Traceback (most recent call last):
    ...
    ValueError: no account
    """
    queries = {
        "membership": """SELECT permno, mbrstartdt AS start, mbrenddt AS ending
            FROM crsp_m_indexes.dsp500list_v2
            WHERE mbrstartdt <= %(end)s AND mbrenddt >= '2020-12-31'""",
        "links": """SELECT gvkey, lpermno AS permno, linkdt, linkenddt,
            linktype, linkprim FROM crsp.ccmxpf_linktable
            WHERE linktype IN ('LC','LU') AND linkprim IN ('P','C')
            AND linkdt <= %(end)s
            AND (linkenddt IS NULL OR linkenddt >= '2020-12-31')""",
        "companies": "SELECT gvkey, cik, conm, fic FROM comp.company",
        "cik_links": """SELECT cik, gvkey, source, link_desc,
            sec_start_date, sec_end_date, link_start_date, link_end_date
            FROM wrdssec.wciklink_gvkey
            WHERE sec_start_date <= %(end)s
            AND (link_start_date IS NULL OR link_start_date <= %(end)s)
            AND (link_end_date IS NULL OR link_end_date >= '2020-12-31')
            AND btrim(link_desc) IN
                ('Valid CIK-GVKEY Link', 'Link with Name Mismatch')""",
        "sectors": """SELECT gvkey, gsector, indfrom, indthru
            FROM comp.co_hgic WHERE indfrom <= %(end)s
            AND (indthru IS NULL OR indthru >= '2020-12-31')""",
        "names": """SELECT permno, namedt, nameenddt AS nameendt, ticker,
            CASE WHEN sharetype='NS' AND securitytype='EQTY'
                AND securitysubtype='COM' AND issuertype='CORP'
                AND conditionaltype='RW' AND usincflg='Y'
                THEN 10 ELSE 0 END AS shrcd
            FROM crsp_m_stock.stocknames_v2 WHERE namedt <= %(end)s
            AND nameenddt >= '2020-12-31'""",
        "index": """SELECT dlycaldt AS date, vwretd, sprtrn
            FROM crsp_m_stock.wrds_dailyindexret_query
            WHERE dlycaldt BETWEEN %(warmup_start)s AND %(end)s""",
        "rf": """SELECT date, rf FROM ff.factors_daily
            WHERE date BETWEEN %(warmup_start)s AND %(end)s""",
    }
    missing = []
    for name, query in queries.items():
        path = data_root() / "wrds" / f"{name}.csv.gz.meta.json"
        meta = json.loads(path.read_text()) if path.exists() else {}
        if refresh or meta.get("source") != {
            "query": query,
            "parameters": spec,
        }:
            missing.append(name)
    if missing:
        with connection() as db:
            for name in missing:
                print(f"WRDS: {name}", flush=True)
                frame = db.raw_sql(queries[name], params=spec)
                save_frame(
                    name, frame, {"query": queries[name], "parameters": spec}
                )
    frames = {name: load_frame(name) for name in queries}
    last = frames["index"]["date"].max()
    if last < str(pd.Timestamp(spec["end"]) - pd.Timedelta(days=7))[:10]:
        raise ValueError(f"CRSP coverage ends {last}; requested {spec['end']}")
    return frames


def active(frame, date, start, end):
    r"""Execute active with explicit inputs.

    >>> frame = pd.DataFrame({'start': ['2020-01-01'], 'end': [None]})
    >>> len(active(frame, '2021-01-01', 'start', 'end'))
    1
    """
    return frame[
        (frame[start].fillna("1900-01-01") <= date)
        & (frame[end].fillna("2099-12-31") >= date)
    ]


def historical_ciks(links, date):
    r"""Prefer dated CCM evidence; never backdate a newer SEC entity.

    >>> historical_ciks(pd.DataFrame(), '2021-01-01')
    Traceback (most recent call last):
    ...
    KeyError: 'link_start_date'
    """
    rows = active(links, date, "link_start_date", "link_end_date").copy()
    rows = rows[rows.sec_start_date.le(date)].copy()
    rows["source"] = rows.source.str.strip()
    rows["priority"] = rows.source.map(
        {
            "CRSP/Compustat Merged": 0,
            "Compustat Security": 1,
            "Compustat Company": 2,
            "Capital IQ": 3,
        }
    )
    rows = rows.dropna(subset=["priority"])
    best = rows.groupby("gvkey").priority.transform("min")
    rows = rows[rows.priority.eq(best)].drop_duplicates(["gvkey", "cik"])
    # An unresolved same-priority conflict is not solved by row ordering.
    rows = rows[~rows.duplicated("gvkey", keep=False)]
    return rows[["gvkey", "cik", "source", "link_desc"]].rename(
        columns={
            "source": "cik_link_source",
            "link_desc": "cik_link_description",
        }
    )


def universe_at(frames, date, excluded_sectors, cohort=None):
    r"""One unambiguous common share/issuer and historical GICS at date.

    >>> universe_at({}, '2021-01-01', [])
    Traceback (most recent call last):
    ...
    KeyError: 'membership'
    """
    members = (
        active(frames["membership"], date, "start", "ending")
        if cohort is None
        else pd.DataFrame({"permno": cohort})
    )
    links = active(frames["links"], date, "linkdt", "linkenddt")
    names = active(frames["names"], date, "namedt", "nameendt")
    sectors = active(frames["sectors"], date, "indfrom", "indthru")
    result = (
        members[["permno"]]
        .drop_duplicates()
        .merge(links[["permno", "gvkey"]].drop_duplicates())
        .merge(frames["companies"].drop(columns="cik"), on="gvkey")
        .merge(historical_ciks(frames["cik_links"], date), on="gvkey")
        .merge(names[["permno", "ticker", "shrcd"]].drop_duplicates())
        .merge(sectors[["gvkey", "gsector"]].drop_duplicates())
    )
    result["cik"] = result.cik.fillna("").str.replace(r"\.0$", "", regex=True)
    result["gsector"] = result.gsector.str.replace(r"\.0$", "", regex=True)
    result = result[
        result.shrcd.isin([10, 11])
        & result.cik.str.fullmatch(r"\d+")
        & ~result.gsector.isin(excluded_sectors)
    ]
    result["cik"] = result.cik.str.zfill(10)
    # Multi-class issuers need an explicit company-equity bridge, not a guess.
    result = result.drop_duplicates(["permno", "gvkey", "cik", "gsector"])
    ambiguous = (
        result.duplicated("permno", keep=False)
        | result.duplicated("gvkey", keep=False)
        | result.duplicated("cik", keep=False)
    )
    return result[~ambiguous].sort_values("permno").reset_index(drop=True)


def sample_pilot(frame, size, seed):
    r"""Proportional sector allocation, largest remainders, fixed RNG/order.

    >>> sample_pilot(pd.DataFrame({'permno': [2, 1]}), 5, 42).permno.tolist()
    [1, 2]
    """
    if len(frame) <= size:
        return frame.sort_values("permno").reset_index(drop=True)
    counts = frame.groupby("gsector", sort=True).size()
    quotas = counts / counts.sum() * size
    allocations = np.floor(quotas).astype(int)
    order = (
        (quotas - allocations)
        .sort_values(ascending=False, kind="stable")
        .index
    )
    for sector in order[: size - allocations.sum()]:
        allocations[sector] += 1
    rng = np.random.default_rng(seed)
    parts = []
    for sector, count in allocations.items():
        group = frame[frame.gsector == sector].sort_values("permno")
        chosen = rng.choice(len(group), size=count, replace=False)
        parts.append(group.iloc[chosen])
    return pd.concat(parts).sort_values("permno").reset_index(drop=True)


def prepare_market(spec, scope="pilot", refresh=False):
    r"""Execute prepare market with explicit inputs.

    >>> from unittest.mock import patch
    >>> with patch(__name__ + '.download_catalog',
    ...            side_effect=ValueError('offline')):
    ...     prepare_market({})
    Traceback (most recent call last):
    ...
    ValueError: offline
    """
    frames = download_catalog(spec, refresh)
    dates = sorted(
        pd.to_datetime(frames["index"].date).dt.strftime("%Y-%m-%d")
    )
    formations = pd.Series(dates).groupby(pd.Series(dates).str[:7]).last()
    formations = formations[
        (formations >= "2020-12-01") & (formations < spec["end"])
    ].tolist()
    if scope == "pilot":
        initial = sample_pilot(
            universe_at(frames, "2020-12-31", spec["excluded_sectors"]),
            spec["pilot_size"],
            spec["random_seed"],
        )
        selected = pd.concat(
            [
                universe_at(
                    frames,
                    date,
                    spec["excluded_sectors"],
                    initial.permno.tolist(),
                )
                for date in formations
            ]
        ).drop_duplicates(["permno", "gvkey", "cik"])
    else:
        selected = pd.concat(
            [
                universe_at(frames, date, spec["excluded_sectors"])
                for date in formations
            ]
        ).drop_duplicates(["permno", "gvkey", "cik"])
    save_frame(
        f"universe_{scope}", selected, {"scope": scope, "specification": spec}
    )
    ids = sorted(set(int(x) for x in selected.permno))
    # SPY is the investable total-return benchmark; identify by dated name.
    spy = frames["names"][frames["names"].ticker == "SPY"].permno.unique()
    if len(spy) != 1:
        raise ValueError("Could not uniquely identify SPY in security history")
    all_ids = sorted(set(ids + [int(spy[0])]))
    manifest = {
        "scope": scope,
        "permnos": ids,
        "spy_permno": int(spy[0]),
        "companies": len(ids),
        "issuer_identities": int(selected.cik.nunique()),
        "formation_dates": formations,
    }
    write_json(data_root() / f"market_{scope}.json", manifest)
    path = data_root() / "wrds" / f"prices_{scope}.csv.gz"
    meta_path = path.with_suffix(path.suffix + ".meta.json")
    cached = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    expected = {
        "source": "crsp_m_stock.dsf_v2",
        "permnos": all_ids,
        "start": spec["warmup_start"],
        "end": spec["end"],
    }
    if refresh or cached.get("source") != expected:
        with connection() as db:
            chunks = []
            for offset in range(0, len(all_ids), 50):
                print(
                    f"WRDS: daily prices {offset + 1}/{len(all_ids)}",
                    flush=True,
                )
                chunks.append(
                    db.raw_sql(
                        """SELECT permno, dlycaldt AS date,
                    dlyprc AS prc, dlyret AS ret, dlyretx AS retx, shrout,
                    dlycumfacpr AS cfacpr, dlycumfacshr AS cfacshr,
                    dlycap, dlydelflg, dlyprcflg, dlyretmissflg,
                    dlyretdurflg, tradingstatusflg, conditionaltype
                    FROM crsp_m_stock.dsf_v2
                    WHERE permno = ANY(%(ids)s)
                    AND dlycaldt BETWEEN %(warmup_start)s AND %(end)s""",
                        params={**spec, "ids": all_ids[offset : offset + 50]},
                    )
                )
            prices = pd.concat(chunks, ignore_index=True)
            save_frame(f"prices_{scope}", prices, expected)
            # Keep the final CIZ row. Do not merge legacy DLRET a second time.
            delists = prices[prices.dlydelflg == "Y"].copy()
            save_frame(f"delists_{scope}", delists, "CIZ terminal rows")
    return selected, manifest
