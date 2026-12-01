"""Industry labels for holdings the tickers table can't label (ETFs, off-universe companies).

/funds groups stocks by Yahoo industry from `tickers`. ETFs have no industry and some
companies aren't in our ticker universe, so they fell into "Unclassified". This fills
`ticker_labels` from Yahoo for every such ticker in fund_position_changes:
  company -> Yahoo industry + sector, as given
  ETF     -> a group from Yahoo's fund category (a sector ETF counts toward its sector)
Nothing is computed; the group is a fixed mapping of Yahoo's category, below.
Incremental: new tickers, plus ones Yahoo had nothing for 30+ days ago.

    python -m ingest.ticker_labels [--limit N]
"""
from __future__ import annotations

import argparse
import os
import re
import time
from datetime import datetime, timedelta, timezone

from supabase import create_client

ETF_SECTOR = {  # Yahoo fund category -> the stock sector it holds (Yahoo's stock sector names)
    "Technology": "Technology", "Health": "Healthcare", "Utilities": "Utilities", "Industrials": "Industrials",
    "Financial": "Financial Services", "Real Estate": "Real Estate", "Global Real Estate": "Real Estate",
    "Communications": "Communication Services", "Consumer Cyclical": "Consumer Cyclical",
    "Consumer Defensive": "Consumer Defensive", "Equity Energy": "Energy", "Energy Limited Partnership": "Energy",
    "Natural Resources": "Basic Materials", "Equity Precious Metals": "Basic Materials", "Infrastructure": "Industrials",
}
BROAD = "ETFs (broad)"
GROUPS = [  # (pattern on Yahoo's category, group) — first match wins; order matters
    (r"^Trading|Leveraged|Inverse", "Leveraged / inverse (ETFs)"),
    (r"Digital Assets", "Bitcoin & crypto (ETFs)"),
    (r"Commodit", "Gold & commodities (ETFs)"),
    (r"Ultrashort|Money Market", "Cash & T-bills (ETFs)"),
    (r"Bond|Government|Muni|Treasury|Credit|High Yield|Corporate|Bank Loan|Inflation|Mortgage|Securitized|Preferred|Multisector|Nontraditional",
     "Bonds (ETFs)"),
    (r"Allocation|Derivative Income|Options|Defined Outcome|Long-Short|Multistrategy|Macro|Event Driven|Hedged|Trend|Neutral|Relative Value",
     "Strategy & income (ETFs)"),
    (r"Foreign|Emerging|China|Japan|India|Europe|Latin|Pacific|Asia|World|Global|Region|Korea|Taiwan|Canada|Brazil",
     "International stocks (ETFs)"),
    (r"^(Large|Mid-Cap|Small)", "Whole US market (index ETFs)"),
]
JUNK = re.compile(r"^\d|EUR$|GBX$|USD$|\d{5,}")  # foreign / placeholder codes Yahoo can't answer


def etf_group(category: str | None) -> tuple[str, str]:
    c = category or ""
    if c in ETF_SECTOR:
        return f"{ETF_SECTOR[c]} (via ETFs)", ETF_SECTOR[c]
    for pat, g in GROUPS:
        if re.search(pat, c, re.I):
            return g, BROAD
    return "Other ETFs", BROAD


def label(ticker: str, issuer: str | None = None) -> dict:
    import yfinance as yf
    try:
        i = yf.Ticker(ticker).info or {}
    except Exception:
        i = {}
    qt, name = i.get("quoteType"), i.get("longName") or i.get("shortName")
    if qt in ("ETF", "MUTUALFUND", "CLOSEDEND"):
        ind, sec = etf_group(i.get("category"))
        return dict(ticker=ticker, kind="etf", industry=ind, sector=sec, yahoo_category=i.get("category"), name=name)
    if i.get("industry"):
        return dict(ticker=ticker, kind="company", industry=i["industry"], sector=i.get("sector"), name=name)
    # Renamed / old ticker (Fiserv's FISV is now FI): find the company by its 13F issuer name.
    from ingest.cusip_resolver import us_quote_for_name
    q = us_quote_for_name(issuer) if issuer else None
    if q and q.get("industry"):
        return dict(ticker=ticker, kind="company", industry=q["industry"], sector=q.get("sector"),
                    name=q.get("longname") or q.get("shortname"))
    return dict(ticker=ticker, kind=None, industry=None, sector=None, name=name or issuer)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])

    def page(table: str, sel: str, **eq) -> list[dict]:
        out, off = [], 0
        while True:
            q = sb.table(table).select(sel)
            for k, v in eq.items():
                q = q.eq(k, v)
            d = q.range(off, off + 999).execute().data or []
            out += d
            off += 1000
            if len(d) < 1000:
                return out

    fc = page("fund_position_changes", "ticker,issuer_name", lag_quarters=1)
    held = {r["ticker"] for r in fc if r["ticker"]}
    issuer = {r["ticker"]: r["issuer_name"] for r in fc if r["ticker"]}
    known = {r["ticker"] for r in page("tickers", "ticker,industry") if r["industry"]}
    stale = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    done = {r["ticker"] for r in page("ticker_labels", "ticker,kind,checked_at") if r["kind"] or r["checked_at"] > stale}
    todo = sorted(t for t in held - known - done if not JUNK.search(t))
    if a.limit:
        todo = todo[: a.limit]
    print(f"  {len(todo)} tickers to label ({len(held - known)} without a tickers-table industry)", flush=True)
    batch: list[dict] = []
    for n, t in enumerate(todo, 1):
        batch.append(dict(label(t, issuer.get(t)), checked_at=datetime.now(timezone.utc).isoformat()))
        if len(batch) == 50 or n == len(todo):
            sb.table("ticker_labels").upsert(batch, on_conflict="ticker").execute()
            batch = []
            print(f"  [{n}/{len(todo)}]", flush=True)
        time.sleep(0.3)


if __name__ == "__main__":
    main()
