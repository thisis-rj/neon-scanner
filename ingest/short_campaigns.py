"""Short attacks: one row per (short seller, stock) with the date it went public.

  python -m ingest.short_campaigns            # rebuild from the last 90 days of short_seller_news

Steps
  1. Candidate headlines = short_seller_news rows marked 'report' (last 90 days).
  2. One Groq pass extracts attacks: {firm, company, ticker} — firm must be a
     named short seller (null if the headline doesn't name one).
  3. For each attack, the announced date = earliest Google News article (last
     12 months) naming the firm AND the company with a short-seller keyword.
     If the firm is unnamed, a second search on the company finds who it was.
  4. Close price that day (Yahoo).
Also refreshes eu_short_positions from the AFM (Netherlands) register for held
ISINs (named funds, exact position date, ≥0.5% net short).

US law does not require disclosure of short positions, so the public
announcement is the earliest knowable date.
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv
from supabase import create_client

from ingest.short_sellers import FIRMS, gnews

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

SHORT_WORDS = re.compile(r"short[- ]?sell|short report|short position|bet against|short bet|shorting|short attack|puts? on", re.I)
EXTRACT_PROMPT = (
    "Each numbered line is a news headline about a short seller. Extract the short ATTACKS: a named or unnamed "
    "short seller publicly betting against a company. Ignore commentary about losses, past calls, or general "
    "market views. Reply ONLY with a JSON list: [{\"firm\": <short seller firm or person name, or null if not "
    "named>, \"company\": <company name>, \"ticker\": <US ticker if you know it, else null>}]. One entry per "
    "distinct (firm, company); merge duplicates."
)
NAME_PROMPT = (
    "These headlines are about a short seller's attack on {company}. Which short seller (firm or person) made "
    "the attack? Reply ONLY with the name, or 'unknown' if no headline names one."
)


def groq(messages: list[dict], max_tokens: int = 3000) -> str:
    body = dict(model=os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"), temperature=0, max_tokens=max_tokens,
                reasoning_effort="low", include_reasoning=False, messages=messages)
    for attempt in range(3):
        r = requests.post("https://api.groq.com/openai/v1/chat/completions", json=body,
                          headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"}, timeout=90)
        if r.status_code == 429:
            time.sleep(float(r.headers.get("retry-after", 0)) or 10 * (attempt + 1))
            continue
        r.raise_for_status()
        return r.json()["choices"][0]["message"].get("content") or ""
    return ""


# The headline must DISCLOSE a short (a report, a position, puts, "bet against") — not just quote a short seller.
DISCLOSE = re.compile(r"short report|short-seller report|short seller report|short position|shorting|short call|"
                      r"bet against|betting against|\bputs?\b|short bet|takes? (a )?short|discloses? (a )?short|is short", re.I)


NEGATE = re.compile(r"against shorting|warns? against|not short|isn.t short|no longer short|cover(s|ed|ing)? (its |his |the )?short|"
                    r"clos(es|ed|ing) (its |his |the )?short|exits? (its |his |the )?short|sells? .*puts", re.I)
GENERIC = {"research", "capital", "partners", "management", "advisors", "llc", "lp", "group", "the", "fund", "michael",
           "carson", "andrew", "jim", "fraser", "edwin", "john", "nate"}


def firm_token(firm: str) -> str:
    """Distinctive word to match in headlines: 'Michael Burry' -> 'Burry', 'Hunterbrook Capital' -> 'Hunterbrook'."""
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]+", firm) if w.lower() not in GENERIC]
    return max(words, key=len) if words else firm


GAP_DAYS = 120  # a gap this long with no coverage = an older, separate short (e.g. Burry's 2022 Apple short)


def earliest(query: str, must: list[str]) -> dict | None:
    """Start date of the CURRENT short: Google News returns the newest ~100, so step
    back with before:<date> (max 4 steps), then walk back from the newest disclosing
    article and stop at the first gap of GAP_DAYS with no coverage."""
    seen: dict[str, dict] = {}
    q, oldest = query, None
    for _ in range(4):
        items = [it for it in gnews(q) if DISCLOSE.search(it["title"]) and not NEGATE.search(it["title"])
                 and all(m.lower() in it["title"].lower() for m in must)]
        if not items:
            break
        for it in items:
            seen.setdefault(it["url"], it)
        e = min(items, key=lambda x: x["published"])
        if oldest and e["published"] >= oldest:
            break
        oldest = e["published"]
        q = f"{query} before:{e['published']}"
        time.sleep(0.8)
    if not seen:
        return None
    chain = sorted(seen.values(), key=lambda x: x["published"], reverse=True)
    first = chain[0]
    for it in chain[1:]:
        if (date.fromisoformat(first["published"]) - date.fromisoformat(it["published"])).days > GAP_DAYS:
            break
        first = it
    return first


US_EXCH = {"NMS", "NGM", "NCM", "NYQ", "ASE", "PCX", "BTS", "NAS"}


def resolve_ticker(company: str) -> str | None:
    """Company name -> US-listed equity ticker via Yahoo search (the model's guess is never used)."""
    import yfinance as yf
    try:
        for q in yf.Search(company, max_results=8).quotes:
            if q.get("quoteType") == "EQUITY" and q.get("exchange") in US_EXCH:
                return q.get("symbol")
    except Exception:
        return None
    return None


def close_on(ticker: str, d: str) -> float | None:
    import yfinance as yf
    try:
        s = yf.download(ticker, start=d, end=(date.fromisoformat(d) + timedelta(days=7)).isoformat(),
                        progress=False, auto_adjust=False)["Close"].squeeze().dropna()
        return round(float(s.iloc[0]), 2) if len(s) else None
    except Exception:
        return None


def refresh_prices(sb) -> None:
    """Latest Yahoo close for every stored attack → price_now / price_now_date."""
    import yfinance as yf
    rows = sb.table("short_campaigns").select("ticker,firm").execute().data or []
    tickers = sorted({r["ticker"] for r in rows})
    if not tickers:
        return
    try:
        df = yf.download(tickers, period="10d", progress=False, auto_adjust=False)["Close"]
    except Exception:
        print("  price refresh failed", flush=True)
        return
    if len(tickers) == 1:
        df = df.to_frame(tickers[0]) if hasattr(df, "to_frame") and df.ndim == 1 else df
    n = 0
    for t in tickers:
        if t not in df:
            continue
        s = df[t].dropna()
        if not len(s):
            continue
        px, d = round(float(s.iloc[-1]), 2), s.index[-1].date().isoformat()
        sb.table("short_campaigns").update(dict(price_now=px, price_now_date=d)).eq("ticker", t).execute()
        n += 1
    print(f"  price now refreshed for {n}/{len(tickers)} stocks", flush=True)


def refresh_eu(sb) -> None:
    """AFM (NL) current net short register → eu_short_positions, for ISINs we hold."""
    held = {r["ticker"] for r in sb.table("portfolio_positions").select("ticker").gt("qty", 0).execute().data or []}
    isins = {"ASML": "NL0010273215"}  # held EU-listed stocks on the AFM register
    want = {v for k, v in isins.items() if k in held}
    if not want:
        return
    txt = requests.get("https://www.afm.nl/export.aspx?type=8a46a4ef-f196-4467-a7ab-1ae1cb58f0e7&format=csv",
                       headers={"User-Agent": "Mozilla/5.0"}, timeout=60).text
    rows = []
    for r in csv.DictReader(io.StringIO(txt), delimiter=";"):
        if r.get("ISIN") in want:
            rows.append(dict(holder=r["Positie houder"], issuer=r["Naam van de emittent"], isin=r["ISIN"],
                             net_short=float(r["Netto Shortpositie"].replace(",", ".")),
                             position_date=r["Positiedatum"][:10], regulator="AFM"))
    if rows:
        sb.table("eu_short_positions").upsert(rows, on_conflict="holder,isin,position_date").execute()
    print(f"  AFM register: {len(rows)} positions ≥0.5% on held EU stocks", flush=True)


def main() -> None:
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])
    since = (date.today() - timedelta(days=90)).isoformat()
    news = sb.table("short_seller_news").select("title").eq("kind", "report").gte("published", since).execute().data or []
    titles = {n["title"] for n in news}
    # Every known short seller searched by name, so each new attack they launch is caught.
    for f in FIRMS:
        for it in gnews(f'"{f}" ("short" OR "short report" OR "short position" OR "bet against") when:120d'):
            if f.lower() in it["title"].lower() and SHORT_WORDS.search(it["title"]):
                titles.add(it["title"])
        time.sleep(0.8)
    titles = sorted(titles)
    print(f"  {len(titles)} candidate headlines", flush=True)
    attacks: list[dict] = []
    for i in range(0, len(titles), 60):
        chunk = titles[i:i + 60]
        out = groq([dict(role="system", content=EXTRACT_PROMPT),
                    dict(role="user", content="\n".join(f"{k}. {t}" for k, t in enumerate(chunk)))])
        try:
            attacks += json.loads(out[out.index("["): out.rindex("]") + 1])
        except Exception:
            print("  extract failed for a batch", flush=True)
    # dedupe by (firm, company)
    seen, uniq = set(), []
    for a in attacks:
        k = ((a.get("firm") or "").lower(), (a.get("company") or "").lower())
        if a.get("company") and k not in seen:
            seen.add(k)
            uniq.append(a)
    print(f"  {len(attacks)} attacks extracted, {len(uniq)} unique", flush=True)
    rows = []
    miss = {"ticker": 0, "firm": 0, "date": 0}
    for a in uniq:
        company, firm = a["company"], a.get("firm")
        ticker = resolve_ticker(company)
        if not ticker:
            miss["ticker"] += 1
            continue
        short_co = re.sub(r"\b(Inc|Corp|Corporation|Ltd|plc|Holdings|Group|Co)\b\.?", "", company).strip(" ,.")
        if not firm:
            hits = [it["title"] for it in gnews(f'"{short_co}" ("short seller" OR "short report") when:365d')][:25]
            name = groq([dict(role="system", content=NAME_PROMPT.format(company=short_co)),
                         dict(role="user", content="\n".join(hits))], 300).strip().strip('"')
            firm = None if not name or name.lower() == "unknown" else name
            time.sleep(1)
        if not firm:
            miss["firm"] += 1
            continue
        firm_key = next((f for f in FIRMS if f.lower() in firm.lower() or firm.lower() in f.lower()), firm)
        tok = firm_token(firm_key)
        first = earliest(f'"{tok}" "{short_co}"', [tok, short_co.split()[0]])
        time.sleep(1)
        if not first:
            miss["date"] += 1
            continue
        rows.append(dict(ticker=ticker, firm=firm_key, announced=first["published"], company=company,
                         first_url=first["url"], first_title=first["title"], first_source=first["source"],
                         price_announced=close_on(ticker, first["published"]),
                         updated_at=datetime.now(timezone.utc).isoformat()))
    print(f"  dropped: no US ticker {miss['ticker']}, no firm {miss['firm']}, no dated article {miss['date']}", flush=True)
    best: dict[tuple, dict] = {}
    for r in rows:  # keep the earliest date per (ticker, firm)
        k = (r["ticker"], r["firm"])
        if k not in best or r["announced"] < best[k]["announced"]:
            best[k] = r
    # Accumulate across runs (the extraction can miss an attack on a given night): never delete.
    if best:
        have = {(r["ticker"], r["firm"]): r["announced"] for r in
                sb.table("short_campaigns").select("ticker,firm,announced").execute().data or []}
        rows_out = list(best.values())  # today's date wins (bounded to the current short by GAP_DAYS)
        if rows_out:
            sb.table("short_campaigns").upsert(rows_out, on_conflict="ticker,firm").execute()
    print(f"short attacks: {len(best)} ({', '.join(f'{t} by {f} {r['announced']}' for (t, f), r in list(best.items())[:12])})", flush=True)
    refresh_prices(sb)
    refresh_eu(sb)


if __name__ == "__main__":
    main()
