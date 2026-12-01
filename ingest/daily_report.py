"""Daily report per person: market, company filings, non-routine insider
trades, analyst rating changes, upcoming earnings. Saved to daily_reports,
shown at /report/<date>-<person>, sent as the WhatsApp template
`neon_daily_report_v2` (6 summary lines + "Open full report" button).

  python -m ingest.daily_report                       # build for everyone, don't send
  python -m ingest.daily_report --send                # build + WhatsApp (needs WHATSAPP_TOKEN, WHATSAPP_TO_<PERSON>)
  python -m ingest.daily_report --person Riya --print # build one, print it

"New" = since the previous weekday's 13:00 UTC run (Monday looks back to Friday).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv
from supabase import create_client

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

SITE = "https://neon-scanner-riya1910jain-2522s-projects.vercel.app"
GRAPH = "https://graph.facebook.com/v21.0"
PHONE_NUMBER_ID = "1047051355158686"   # +91 95890 61463 (not secret)
WABA_ID = "956091127378728"
TEMPLATE = "neon_daily_report_v5"   # account-alert wording, submitted as UTILITY
FALLBACK_TEMPLATE = "neon_daily_report_v4"  # approved but Meta filed it as MARKETING (capped / silently dropped)
# Template body (WhatsApp forbids line breaks inside a variable, so each market
# line is its own variable). Submitted with --submit-template; params filled in send().
TEMPLATE_BODY = (
    "Here is today's update on the stocks in your Neon portfolio.\n\n"
    "📰 News on your stocks: {{1}}\n\n"
    "🗞️ Market takeaway (Short Squeez, Money Stuff): {{2}}\n\n"
    "📊 Market, last US trading day:\n"
    "S&P 500: {{3}}\n"
    "Nasdaq-100: {{4}}\n"
    "Chip stocks: {{5}}\n"
    "Bitcoin: {{6}}\n"
    "Gold: {{7}}\n"
    "US interest rate (10-yr, up is bad for stocks): {{8}}\n"
    "Fear gauge (VIX, up is bad for stocks): {{9}}\n\n"
    "🕵️ Non-routine insider trades: {{10}}\n\n"
    "🩳 Short-seller reports: {{11}}\n\n"
    "⭐ Analyst rating changes: {{12}}\n\n"
    "📅 Upcoming earnings: {{13}}\n\n"
    "Tap below to view your full report."
)
PARAM_KEYS = ["news", "takeaway", "sp", "ndx", "chips", "btc", "gold", "rate", "vix", "insider", "shorts", "ratings", "earnings"]
TEMPLATE_EXAMPLE = ["Sanofi is buying Insmed for $175 a share in cash",
                    "Chip stocks rebounded as Nvidia's CEO returned | Banks rallied on hopes of lighter capital rules",
                    "🟢 up 1.6%", "🟢 up 2.7%", "🟢 up 4.2%",
                    "🟢 up 0.2%", "🔴 down 0.7%", "🟢 up 0.09 to 4.94%", "🔴 down 4.5 to 23.8 (nervous)",
                    "None on your stocks", "Not connected yet", "INSM 11 downgrades; NVDA 2 upgrades", "SNPS Tue 08 Dec"]
FIXED_LEN = len(re.sub(r"\{\{\d+\}\}", "", TEMPLATE_BODY))
V4_FIXED_LEN = FIXED_LEN - len("Here is today's update on the stocks in your Neon portfolio.\n\n") + 2
IST = timezone(timedelta(hours=5, minutes=30))
MAX_PARAM = 180

MARKET = [("S&P 500", "SPY"), ("Nasdaq-100", "QQQ"), ("Chip stocks", "SMH"), ("Bitcoin", "BTC-USD"),
          ("Gold", "GC=F"), ("US interest rate (10-yr)", "^TNX"), ("Fear gauge (VIX)", "^VIX")]
MARKET_KEYS = {"SPY": "sp", "QQQ": "ndx", "SMH": "chips", "BTC-USD": "btc", "GC=F": "gold", "^TNX": "rate", "^VIX": "vix"}

# 8-K item codes -> plain words (SEC Form 8-K General Instructions).
ITEMS = {
    "1.01": "signed a major agreement", "1.02": "ended a major agreement", "1.03": "bankruptcy",
    "2.01": "completed an acquisition or sale", "2.02": "reported results", "2.03": "took on new debt",
    "2.04": "debt acceleration", "2.05": "restructuring / layoffs", "2.06": "impairment (write-down)",
    "3.01": "delisting notice", "3.02": "sold unregistered shares", "3.03": "changed shareholder rights",
    "4.01": "changed auditor", "4.02": "past results no longer reliable", "5.01": "change in control",
    "5.02": "executive or director change", "5.03": "changed bylaws", "5.07": "shareholder vote results",
    "7.01": "investor presentation / FD disclosure", "8.01": "other material event",
}
DILUTION_FORMS = {"424B5", "424B3", "S-3", "S-3ASR", "F-3", "F-3ASR"}
DEAL_FORMS = {"SC TO-T", "SC TO-C", "SC 14D9", "DEFM14A", "PREM14A", "425"}
WATCH_FORMS = {"8-K", "6-K", "SC 13D", "SC 13D/A", "SCHEDULE 13D", "SCHEDULE 13D/A"} | DILUTION_FORMS | DEAL_FORMS
HIGH_ITEMS = {"1.01", "1.03", "2.01", "2.03", "2.05", "2.06", "3.01", "3.02", "4.01", "4.02", "5.01", "5.02"}
# One short label per 8-K, most important item first (for the WhatsApp line).
LABEL_ORDER = [("5.01", "change in control"), ("1.03", "bankruptcy"), ("2.01", "completed a deal"),
               ("1.01", "major agreement"), ("4.02", "restated results"), ("4.01", "auditor change"),
               ("5.02", "leadership change"), ("3.01", "delisting notice"), ("2.05", "layoffs/restructuring"),
               ("2.06", "write-down"), ("2.03", "new debt"), ("3.02", "share sale"), ("2.02", "results")]


def sb_client():
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])


def prev_weekday(d: datetime) -> datetime:
    d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def slot(now: datetime) -> datetime:
    """The 6:30 PM IST (13:00 UTC) weekday report this run is for. A run that starts
    late (GitHub once started it 14h late) still belongs to the slot it was meant for."""
    d = now.astimezone(timezone.utc).replace(hour=13, minute=0, second=0, microsecond=0)
    if now < d - timedelta(minutes=45) or d.weekday() >= 5:
        d = prev_weekday(d)
    return d


def window_start(now: datetime) -> datetime:
    """Previous weekday's slot (the previous report)."""
    return prev_weekday(slot(now))


def pct(a: float, b: float) -> str:
    v = (a / b - 1) * 100
    return f"{'+' if v >= 0 else ''}{v:.1f}%"


def market_section() -> dict:
    """Last two completed US sessions (SPY's calendar) for every line, so a
    holiday or a half-day can't compare different days across symbols."""
    import yfinance as yf

    syms = [s for _, s in MARKET]
    d = yf.download(syms, period="15d", progress=False, auto_adjust=True)["Close"]
    today_utc = datetime.now(timezone.utc).date()
    sessions = [ts for ts in d["SPY"].dropna().index if ts.date() < today_utc]
    if len(sessions) < 2:
        return dict(asof=None, rows=[], line="Market data unavailable")
    prev_ts, last_ts = sessions[-2], sessions[-1]
    d = d.ffill()
    rows, parts = [], []
    for label, s in MARKET:
        last, prev = d.at[last_ts, s], d.at[prev_ts, s]
        if last != last or prev != prev:  # NaN
            continue
        last, prev = float(last), float(prev)
        if s == "^TNX":
            delta, txt = last - prev, f"{last:.2f}% ({last - prev:+.2f})"
            flat = abs(delta) < 0.005
            dot_line = "⚪ flat at " + f"{last:.2f}%" if flat else f"{'🟢 up' if delta > 0 else '🔴 down'} {abs(delta):.2f} to {last:.2f}%"
        elif s == "^VIX":
            delta, txt = last - prev, f"{last:.1f} ({last - prev:+.1f})"
            mood = "calm" if last < 15 else "normal" if last < 20 else "nervous" if last < 30 else "fear"
            flat = abs(delta) < 0.05
            dot_line = (f"⚪ flat at {last:.1f}" if flat else f"{'🟢 up' if delta > 0 else '🔴 down'} {abs(delta):.1f} to {last:.1f}") + f" ({mood})"
        else:
            delta = (last / prev - 1) * 100
            txt = pct(last, prev)
            dot_line = "⚪ flat" if abs(delta) < 0.05 else f"{'🟢 up' if delta > 0 else '🔴 down'} {abs(delta):.1f}%"
        rows.append(dict(label=label, symbol=s, last=round(last, 2), change=txt, delta=round(delta, 4), line=dot_line))
        parts.append(f"{label} {txt}")
    asof = str(last_ts.date())
    return dict(asof=asof, rows=rows, line=f"{datetime.fromisoformat(asof).strftime('%a %d %b')}: " + ", ".join(parts))


_cik_map: dict[str, str] | None = None


def cik_for(t: str) -> str | None:
    global _cik_map
    if _cik_map is None:
        h = {"User-Agent": os.environ["EDGAR_USER_AGENT"]}
        m = requests.get("https://www.sec.gov/files/company_tickers.json", headers=h, timeout=30).json()
        _cik_map = {v["ticker"].upper(): str(v["cik_str"]).zfill(10) for v in m.values()}
    return _cik_map.get(t.upper().replace(".", "-"))


def filings_section(tickers: list[str], since: datetime) -> list[dict]:
    """New SEC filings by the companies themselves (8-K items in plain words, share sales, takeovers)."""
    h = {"User-Agent": os.environ["EDGAR_USER_AGENT"]}
    since_d = since.date().isoformat()
    out = []
    for t in tickers:
        cik = cik_for(t)
        if not cik:
            continue
        try:
            r = requests.get(f"https://data.sec.gov/submissions/CIK{cik}.json", headers=h, timeout=30).json()["filings"]["recent"]
        except Exception:
            continue
        time.sleep(0.15)
        for i, (form, fd) in enumerate(zip(r["form"], r["filingDate"])):
            if fd < since_d:
                break
            if form not in WATCH_FORMS:
                continue
            # Exact SEC acceptance time, so a filing made before the previous report isn't repeated.
            acc_t = (r.get("acceptanceDateTime") or [None] * (i + 1))[i]
            if acc_t:
                try:
                    if datetime.fromisoformat(acc_t.replace("Z", "+00:00")) < since:
                        continue
                except ValueError:
                    pass
            acc = r["accessionNumber"][i]
            items = [x.strip() for x in (r.get("items", [""] * (i + 1))[i] or "").split(",") if x.strip()]
            words = [ITEMS[x] for x in items if x in ITEMS and x not in ("9.01",)]
            if form in DILUTION_FORMS:
                what, level = "filed to sell new shares or notes (dilution)", "high"
            elif form in DEAL_FORMS:
                what, level = "takeover / merger filing", "high"
            elif form.startswith("SC 13D") or form.startswith("SCHEDULE 13D"):
                what, level = "an investor reported a 5%+ stake with intent to influence", "high"
            else:
                what = ", ".join(words) or "filed a 6-K / 8-K"
                level = "high" if set(items) & HIGH_ITEMS else "normal"
            doc = r["primaryDocument"][i]
            url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{doc}"
            label = next((w for code, w in LABEL_ORDER if code in items), None) or (
                "share sale (dilution)" if form in DILUTION_FORMS else "takeover filing" if form in DEAL_FORMS
                else "5%+ stake filing" if "13D" in form else form)
            out.append(dict(ticker=t, form=form, filed=fd, items=items, what=what, label=label, level=level, url=url, summary=None))
    # Plain one-sentence summaries for the important ones; 13D stakes read straight off the cover page.
    for f in [x for x in out if x["level"] == "high"][:10]:
        text = filing_text(f["url"])
        if "13D" in f["form"]:
            shares, pc, who = stake_numbers(text)
            prev = previous_stake(f["ticker"], f["filed"]) if shares else None
            if shares:
                who_s = who or "A 5%+ holder"
                chg = ""
                if prev:
                    d = shares - prev[0]
                    chg = f", {'bought' if d >= 0 else 'sold'} {abs(d) / 1e6:.1f}M shares since {prev[1]}"
                f["summary"] = f"{who_s} now owns {pc:.1f}%{(' (' + chg.lstrip(', ') + ')') if chg else ''}" if pc else None
                continue
        f["summary"] = summarize_filing(text, f["ticker"], f["form"], f["items"])
    return sorted(out, key=lambda x: (x["level"] != "high", x["ticker"]))


SUMMARY_PROMPT = (
    "You summarise one SEC filing for a retail investor who owns the stock. Reply with ONE plain-English "
    "sentence of at most 16 words. Start with the company's short name, never its ticker. Always name the "
    "counterparty (buyer, seller, investor, new executive) and give the key number (price per share, deal "
    "value, stake %, amount raised). For mergers say who is buying whom and at what price. No legal jargon, "
    "no form names, no dates unless essential."
)


def summarize_filing(text: str, ticker: str, form: str, items: list[str]) -> str | None:
    key = os.environ.get("GROQ_API_KEY")
    if not key or not text:
        return None
    body = dict(model=os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"), temperature=0.1, max_tokens=700,
                reasoning_effort="low", include_reasoning=False,
                messages=[dict(role="system", content=SUMMARY_PROMPT),
                          dict(role="user", content=f"Ticker {ticker}, form {form}, items {','.join(items) or '-'}.\n\n{text[:12000]}")])
    for attempt in range(3):
        try:
            r = requests.post("https://api.groq.com/openai/v1/chat/completions", json=body,
                              headers={"Authorization": f"Bearer {key}"}, timeout=60)
        except Exception:
            return None
        if r.status_code == 429:
            time.sleep(float(r.headers.get("retry-after", 0)) or 8 * (attempt + 1))
            continue
        if r.status_code != 200:
            print(f"  groq {r.status_code}: {r.text[:150]}", flush=True)
            return None
        out = (r.json()["choices"][0]["message"].get("content") or "").strip().strip('"“”')
        return " ".join(out.split()).rstrip(".") or None
    return None


def filing_text(url: str) -> str:
    h = {"User-Agent": os.environ["EDGAR_USER_AGENT"]}
    try:
        x = requests.get(url, headers=h, timeout=30).text
    except Exception:
        return ""
    import html as _html
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", x)))


def stake_numbers(text: str) -> tuple[float | None, float | None, str | None]:
    """(shares, percent, reporting person) from a Schedule 13D cover page."""
    amt = re.search(r"Aggregate amount beneficially owned by each reporting person\s*([\d,\.]+)", text, re.I)
    pc = re.search(r"Percent of class represented by amount in Row \(?11\)?\s*([\d\.]+)\s*%", text, re.I)
    nm = re.search(r"Names? of reporting persons?\s*(?:I\.R\.S\.[^A-Z]*)?([A-Z].{2,80}?)\s+2\s+Check", text, re.I)
    f = lambda m: float(m.group(1).replace(",", "")) if m else None
    name = nm.group(1).strip() if nm else None
    if name:  # "Tether Global Investments Fund, S.I.C.A.F., S.A." -> "Tether Global Investments Fund"
        name = re.split(r",\s*(?:S\.|Inc|LLC|L\.P|LP|Ltd|Limited|plc|N\.V|AG|GmbH)", name)[0].strip()
    return f(amt), f(pc), name


def previous_stake(ticker: str, before: str) -> tuple[float, str] | None:
    """Shares in the most recent earlier 13D on the same company (any filer) — good enough when one
    big holder files repeatedly; returns (shares, 'Mon YYYY')."""
    cik = cik_for(ticker)
    if not cik:
        return None
    h = {"User-Agent": os.environ["EDGAR_USER_AGENT"]}
    r = requests.get(f"https://data.sec.gov/submissions/CIK{cik}.json", headers=h, timeout=30).json()["filings"]["recent"]
    for form, fd, acc, doc in zip(r["form"], r["filingDate"], r["accessionNumber"], r["primaryDocument"]):
        if fd >= before or "13D" not in form:
            continue
        shares, _, _ = stake_numbers(filing_text(f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{doc}"))
        if shares:
            return shares, datetime.fromisoformat(fd).strftime("%b %Y")
    return None


def role(r: dict, title_key: str, dir_key: str) -> str:
    if r.get(title_key):
        return str(r[title_key])
    if r.get(dir_key):
        return "Director"
    return "Insider"


def insider_section(sb, tickers: list[str], since: datetime) -> list[dict]:
    """Non-routine only: unplanned sales (10b5-1 box unticked) and own-money buys, newly ingested."""
    s_iso = since.isoformat()
    # Form 4 is due within 2 business days; a re-parse can refresh created_at on old trades, so also bound the trade date.
    tx_floor = (since.date() - timedelta(days=7)).isoformat()
    sells = sb.table("events_form4").select(
        "ticker,reporter_name,officer_title,is_director,transaction_date,shares,price,is_10b5_1,created_at"
    ).in_("ticker", tickers).eq("transaction_code", "S").eq("is_10b5_1", False).gte("created_at", s_iso).gte(
        "transaction_date", tx_floor).execute().data or []
    buys = sb.table("insider_transactions").select(
        "issuer_ticker,reporter_name,officer_title,reporter_is_director,transaction_date,value_usd,is_10b5_1,fetched_at"
    ).in_("issuer_ticker", tickers).eq("transaction_code", "P").gte("fetched_at", s_iso).gte(
        "transaction_date", tx_floor).execute().data or []
    agg: dict[tuple, dict] = {}
    for r in sells:
        k = ("sell", r["ticker"], r["reporter_name"], r["transaction_date"])
        a = agg.setdefault(k, dict(side="sell", ticker=r["ticker"], name=r["reporter_name"],
                                   role=role(r, "officer_title", "is_director"), date=r["transaction_date"], usd=0.0))
        a["usd"] += float(r["shares"] or 0) * float(r["price"] or 0)
    for r in buys:
        if r.get("is_10b5_1"):
            continue
        k = ("buy", r["issuer_ticker"], r["reporter_name"], r["transaction_date"])
        a = agg.setdefault(k, dict(side="buy", ticker=r["issuer_ticker"], name=r["reporter_name"],
                                   role=role(r, "officer_title", "reporter_is_director"), date=r["transaction_date"], usd=0.0))
        a["usd"] += float(r["value_usd"] or 0)
    return sorted(agg.values(), key=lambda x: -x["usd"])


def ratings_section(sb, tickers: list[str], since: datetime) -> list[dict]:
    rows = sb.table("analyst_calls").select(
        "ticker,firm,graded_at,action,to_grade,from_grade,pt_action,price_target,prior_target"
    ).in_("ticker", tickers).gte("graded_at", since.isoformat()).order("graded_at", desc=True).execute().data or []
    out = []
    for r in rows:
        a = r["action"]
        pt, prior = r.get("price_target"), r.get("prior_target")
        tgt = ""
        if pt and prior and abs(pt - prior) > 0.005:
            tgt = f"target ${prior:,.0f} → ${pt:,.0f}"
        elif pt:
            tgt = f"target ${pt:,.0f}"
        moved = bool(pt and prior and abs(pt - prior) > 0.005)
        if a in ("up", "down", "init") or moved:
            if a in ("up", "down", "init"):
                kind = {"up": "upgrade", "down": "downgrade", "init": "new coverage"}[a]
            else:
                kind = "target raised" if pt > prior else "target cut"
            out.append(dict(ticker=r["ticker"], firm=r["firm"], kind=kind,
                            grade=f"{r.get('from_grade') or '—'} → {r.get('to_grade') or '—'}" if a in ("up", "down") else (r.get("to_grade") or ""),
                            target=tgt, at=r["graded_at"][:10]))
    return out


def shorts_section(sb, tickers: list[str], since: datetime) -> list[dict]:
    """New short attacks by known short sellers on these stocks (ingest/short_campaigns.py)."""
    # Fresh only: first stored after the previous report, and announced within the last week
    # (an old attack we only just discovered is not news).
    rows = sb.table("short_campaigns").select("ticker,firm,announced,first_url,first_title,first_source,first_seen").in_(
        "ticker", tickers).gte("first_seen", since.isoformat()).gte(
        "announced", (since.date() - timedelta(days=7)).isoformat()).order("announced", desc=True).execute().data or []
    return [dict(url=r["first_url"], ticker=r["ticker"], firms=[r["firm"]], title=r["first_title"],
                 source=r["first_source"], published=r["announced"], kind="report") for r in rows]


NEWS_PROMPT = """You pick the news a shareholder must know. Input: numbered headlines, each tagged [TICKER] = the stock it was searched for. Today is {today}.
Keep ONLY headlines reporting a material event for that company: deal / takeover / investment, lawsuit or court ruling, regulator or government action, hearing or testimony, CEO or executive change, guidance, big contract or customer, product or drug approval or rejection, recall, outage, short-seller attack, index change, layoffs.
DROP: share-price-move stories ("shares rise 3%", "best day since"), stock-pick lists and predictions, opinion and analysis, earnings previews or earnings-date notices, a fund or investor buying/selling shares (13F holding notices), local council / school board / zoning meetings, stories mainly about a different company.
Merge headlines about the same event into one (keep the clearest headline's number).
ALWAYS keep a scheduled event that takes place today (hearing, testimony, vote, court date, launch, deadline).
Return ONLY a JSON array, most important first, max 6: [{{"i": <headline number>, "ticker": "<TICKER>", "line": "<max 14 words, plain English: what happened or what happens today>", "today": <true ONLY if the event itself takes place on {today}; a story published today about something already done (deal signed, lawsuit filed, appointment) is false; results releases are always false>}}]. Return [] if nothing qualifies."""


def _groq_json(system: str, user: str) -> list:
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        return []
    body = dict(model=os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"), temperature=0, max_tokens=3000,
                reasoning_effort="low", include_reasoning=False,
                messages=[dict(role="system", content=system), dict(role="user", content=user)])
    for attempt in range(4):
        try:
            r = requests.post("https://api.groq.com/openai/v1/chat/completions", json=body,
                              headers={"Authorization": f"Bearer {key}"}, timeout=90)
            if r.status_code == 429:
                time.sleep(float(r.headers.get("retry-after", 0) or 0) + 15 * (attempt + 1))
                continue
            r.raise_for_status()
            txt = r.json()["choices"][0]["message"].get("content") or "[]"
            return json.loads(txt[txt.index("["): txt.rindex("]") + 1])
        except Exception as e:
            print(f"  news pick error: {e}", flush=True)
            time.sleep(5)
    print("  news pick failed after 4 tries", flush=True)
    return []


def news_section(sb, tickers: list[str], since: datetime, today: date, names: dict[str, str]) -> list[dict]:
    """Material news on these stocks since the window (Google News + AI pick, in batches of ~4
    stocks so every stock gets its own picks), plus results due today from the earnings calendar."""
    from ingest.short_sellers import gnews, short_name
    per_t: dict[str, list[dict]] = {}
    for t in tickers:
        seen, got = set(), []
        for it in gnews(f'"{short_name(t, names.get(t))}" when:2d'):
            if it["published"] < since.date().isoformat() or it["title"].lower() in seen:
                continue
            seen.add(it["title"].lower())
            got.append(dict(it, ticker=t))
            if len(got) >= 15:
                break
        per_t[t] = got
        time.sleep(0.4)
    out: list[dict] = []
    batch: list[dict] = []
    groups: list[list[dict]] = []
    for t in tickers:
        if batch and len(batch) + len(per_t[t]) > 60:
            groups.append(batch)
            batch = []
        batch += per_t[t]
    if batch:
        groups.append(batch)
    system = NEWS_PROMPT.format(today=today.strftime("%A %d %B %Y"))
    for g, heads in enumerate(groups):
        if g:
            time.sleep(8)
        picks = _groq_json(system, "\n".join(f"{k}. [{h['ticker']}] {h['title']} ({h['source']}, {h['published']})"
                                               for k, h in enumerate(heads)))
        for p in picks:
            i = p.get("i")
            if not isinstance(i, int) or not 0 <= i < len(heads) or p.get("ticker") != heads[i]["ticker"]:
                continue  # the model may only point at a real headline for the right stock
            h = heads[i]
            out.append(dict(ticker=h["ticker"], line=str(p.get("line") or h["title"]).strip().rstrip("."),
                            today=bool(p.get("today")), url=h["url"], title=h["title"], source=h["source"],
                            published=h["published"]))
    for e in earnings_section(sb, tickers, today):  # scheduled results today (the calendar is the only source for results)
        if e["date"] == today.isoformat():
            out.insert(0, dict(ticker=e["ticker"], line="results due today", today=True, url=None,
                               title=None, source="earnings calendar", published=today.isoformat()))
    out.sort(key=lambda x: not x["today"])  # stable: today first, then the model's order
    print(f"  news: {sum(len(v) for v in per_t.values())} headlines in {len(groups)} batches -> {len(out)} kept", flush=True)
    return out


def moves_section(sb, since: datetime) -> list[dict]:
    """Famous investors' public moves first stored since the window (ingest/investor_moves.py)."""
    rows = sb.table("investor_moves").select("investor,ticker,action,announced,detail,url,source,first_seen").gte(
        "first_seen", since.isoformat()).order("announced", desc=True).execute().data or []
    return rows


def earnings_section(sb, tickers: list[str], today: date) -> list[dict]:
    rows = sb.table("earnings_calendar").select("ticker,name,next_earnings").in_("ticker", tickers).gte(
        "next_earnings", today.isoformat()).lte("next_earnings", (today + timedelta(days=14)).isoformat()).execute().data or []
    return sorted([dict(ticker=r["ticker"], name=r.get("name"), date=r["next_earnings"]) for r in rows], key=lambda x: x["date"])


def clip(items: list[str], empty: str, limit: int = 0, max_items: int = 99) -> str:
    limit = limit or MAX_PARAM
    if not items:
        return empty
    s, n = "", 0
    for it in items[:max_items]:
        nxt = (s + "; " if s else "") + it
        if len(nxt) > limit - 12:
            break
        s, n = nxt, n + 1
    rest = len(items) - n
    return s + (f"; +{rest} more" if rest else "")


def shorts_line(rows: list[dict]) -> str:
    reps: dict[str, list[dict]] = {}
    com: dict[str, int] = {}
    for r in rows:
        if r["kind"] == "report":
            reps.setdefault(r["ticker"], []).append(r)
        else:
            com[r["ticker"]] = com.get(r["ticker"], 0) + 1
    bits = []
    for t, rs in reps.items():
        firms = sorted({f for r in rs for f in (r.get("firms") or [])})
        bits.append(f"🚨 {t} new short report{' by ' + ', '.join(firms) if firms else ''} ({datetime.fromisoformat(rs[0]['published']).strftime('%d %b')})")
    for t, n in com.items():
        if t not in reps:
            bits.append(f"{t}: {n} short-seller article{'s' if n > 1 else ''} (no new report)")
    return clip(bits, "None on your stocks")


def summarize(content: dict) -> dict:
    fil, ins, rat, ern = content["filings"], content["insider"], content["ratings"], content["earnings"]
    by_t: dict[str, list[dict]] = {}
    for r in rat:
        by_t.setdefault(r["ticker"], []).append(r)
    rat_txt = []
    for t, rs in by_t.items():
        kinds: dict[str, int] = {}
        for r in rs:
            kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
        bits = []
        for k, n in kinds.items():
            if k.startswith("target"):
                one = [r for r in rs if r["kind"] == k]
                if n == 1:  # "JP Morgan cut target $940 → $775"
                    bits.append(f"{one[0]['firm']} {'raised' if k.endswith('raised') else 'cut'} {one[0]['target'].replace('target ', 'target ')}")
                else:
                    bits.append(f"{n} {k.replace('target ', 'targets ')}")
            else:
                bits.append(f"{n} {k}{'s' if n > 1 and k != 'new coverage' else ''}")
        rat_txt.append(f"{t} " + ", ".join(bits))
    out = dict(
        insider=clip([f"{x['ticker']} {x['role']} {'bought' if x['side'] == 'buy' else 'sold'} ${x['usd'] / 1e6:,.1f}M" for x in ins],
                     "None on your stocks"),
        shorts=shorts_line(content.get("shorts") or []),
        ratings=clip(rat_txt, "No changes on your stocks"),
        earnings=clip([f"{e['ticker']} {datetime.fromisoformat(e['date']).strftime('%a %d %b')}" for e in ern], "None in the next 2 weeks"),
    )
    out["takeaway"] = (content["market"].get("takeaway") or "No Short Squeez / Money Stuff since the last report")[:240]
    for r in content["market"]["rows"]:
        out[MARKET_KEYS[r["symbol"]]] = r["line"]
    for k in MARKET_KEYS.values():
        out.setdefault(k, "n/a")
    # News: up to 5, most important first; each headline shortened so the whole message fits 1,024 chars.
    prio = {w: i for i, (_, w) in enumerate(LABEL_ORDER)}
    news = content.get("news") or []
    heads = [f"{n['ticker']}: 📅 {n['line']}" for n in news if n["today"]]
    heads += [f"{m['investor'].split()[-1]}: {m['detail']} ({m['ticker']})" for m in content.get("moves") or []]
    heads += [f"{n['ticker']}: {n['line']}" for n in news if not n["today"]]
    for f in sorted([x for x in fil if x["level"] == "high"], key=lambda x: prio.get(x["label"], 50)):
        heads.append(f"{f['ticker']}: {f['summary'].rstrip('.')}" if f.get("summary") else f"{f['ticker']}: {f['label']}")
    budget = 1015 - FIXED_LEN - sum(len(v) for v in out.values())
    shown = heads[:5]
    if not shown:
        out["news"] = "No major news on your stocks"
    else:
        more = len(heads) - len(shown)
        tail = f" (+{more} more on the page)" if more else ""
        per = max(45, (budget - len(tail)) // len(shown) - 3)
        def trim(h: str) -> str:  # cut at a whole word
            if len(h) <= per:
                return h
            return h[: per - 1].rsplit(" ", 1)[0].rstrip(" ,;:(") + "…"
        cut = [trim(h) for h in shown]
        out["news"] = " • ".join(cut) + tail
    out["market_line"] = content["market"]["line"]
    return out


def clean_param(s: str) -> str:
    # WhatsApp template params: no newlines/tabs, no more than 4 consecutive spaces.
    return re.sub(r"\s+", " ", s).strip() or "-"


def send(person: str, report_id: str, summary: dict) -> bool:
    token = os.environ.get("WHATSAPP_TOKEN")
    to = os.environ.get(f"WHATSAPP_TO_{person.upper()}")
    if not token or not to:
        print(f"  {person}: no WhatsApp token/number set — built, not sent", flush=True)
        return False
    use, fixed = None, FIXED_LEN
    for name, fl in ((TEMPLATE, FIXED_LEN), (FALLBACK_TEMPLATE, V4_FIXED_LEN)):
        st = requests.get(f"{GRAPH}/{WABA_ID}/message_templates", params={"name": name, "fields": "status,category"},
                          headers={"Authorization": f"Bearer {token}"}, timeout=30).json()
        t = (st.get("data") or [{}])[0]
        print(f"  template {name}: {t.get('status')} / {t.get('category')}", flush=True)
        if t.get("status") == "APPROVED" and (use is None or t.get("category") == "UTILITY"):
            use, fixed = name, fl
            if t.get("category") == "UTILITY":
                break
    if not use:
        print("  no approved template — built, not sent", flush=True)
        return False
    params = [clean_param(summary.get(k, "-")) for k in PARAM_KEYS]
    total = fixed + sum(len(v) for v in params)
    if total > 1024:  # last-resort trim of the news line
        params[0] = params[0][: max(40, len(params[0]) - (total - 1024) - 1)].rstrip(" ,;•") + "…"
    body = dict(messaging_product="whatsapp", to=to, type="template", template=dict(
        name=use, language=dict(code="en"), components=[
            dict(type="body", parameters=[dict(type="text", text=v) for v in params]),
            dict(type="button", sub_type="url", index="0", parameters=[dict(type="text", text=report_id)]),
        ]))
    r = requests.post(f"{GRAPH}/{PHONE_NUMBER_ID}/messages", json=body,
                      headers={"Authorization": f"Bearer {token}"}, timeout=30).json()
    ok = "messages" in r
    print(f"  {person}: {'accepted by WhatsApp via ' + use if ok else 'send failed: ' + str(r.get('error', {}).get('message'))}", flush=True)
    return ok


def template_admin(action: str) -> None:
    token = os.environ["WHATSAPP_TOKEN"]
    hdr = {"Authorization": f"Bearer {token}"}
    if action == "submit":
        tpl = dict(name=TEMPLATE, language="en", category="UTILITY", components=[
            dict(type="HEADER", format="TEXT", text="Your portfolio update"),
            dict(type="BODY", text=TEMPLATE_BODY, example=dict(body_text=[TEMPLATE_EXAMPLE])),
            dict(type="BUTTONS", buttons=[dict(type="URL", text="View your report", url=f"{SITE}/report/{{{{1}}}}",
                                               example=["2026-11-27-riya"])]),
        ])
        r = requests.post(f"{GRAPH}/{WABA_ID}/message_templates", json=tpl, headers=hdr, timeout=30).json()
    else:
        r = [requests.get(f"{GRAPH}/{WABA_ID}/message_templates", headers=hdr, timeout=30,
                          params={"name": n, "fields": "name,status,category,rejected_reason"}).json().get("data")
             for n in (TEMPLATE, FALLBACK_TEMPLATE)]
        # Sent vs delivered per day (Meta's own counts) — proof of delivery, last 7 days.
        end = int(datetime.now(timezone.utc).timestamp())
        a = requests.get(f"{GRAPH}/{WABA_ID}", headers=hdr, timeout=30, params={
            "fields": f"analytics.start({end - 7 * 86400}).end({end}).granularity(DAY)"}).json()
        pts = (a.get("analytics") or {}).get("data_points") or []
        r.append([dict(day=datetime.fromtimestamp(p["start"], IST).date().isoformat(), sent=p.get("sent"),
                       delivered=p.get("delivered")) for p in pts] or a.get("error"))
    print(json.dumps(r, indent=2), flush=True)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--template", choices=["submit", "status"], default=None, help="submit/check the WhatsApp template")
    p.add_argument("--person", default=None)
    p.add_argument("--send", action="store_true")
    p.add_argument("--print", action="store_true")
    p.add_argument("--since", default=None, help="override the window start, e.g. 2026-11-23T13:00:00+00:00 (testing)")
    a = p.parse_args()
    if a.template:
        template_admin(a.template)
        return
    sb = sb_client()
    now = datetime.now(timezone.utc)
    today = slot(now).astimezone(IST).date()
    since = datetime.fromisoformat(a.since) if a.since else window_start(now)
    done = {r["person"] for r in sb.table("daily_reports").select("person,sent_at").eq(
        "report_date", today.isoformat()).execute().data or [] if r["sent_at"]}
    if a.send and not a.since and done:
        print(f"  already sent for {today}: {', '.join(sorted(done))}", flush=True)
    pos = sb.table("portfolio_positions").select("person,ticker,stock_name").gt("qty", 0).execute().data or []
    names = {r["ticker"]: r.get("stock_name") for r in pos}
    all_t = sorted({r["ticker"] for r in pos if not a.person or r["person"] == a.person})
    news_all = news_section(sb, all_t, since, today, names)
    moves = moves_section(sb, since)
    people = sorted({r["person"] for r in pos if not a.person or r["person"] == a.person})
    market = market_section()
    try:
        from ingest.newsletters import market_takeaway
        market["takeaway"] = market_takeaway(since)
    except Exception as e:  # never block the report on the inbox
        print(f"  takeaway skipped: {e}", flush=True)
        market["takeaway"] = None
    for person in people:
        if a.send and not a.since and person in done:
            continue
        tickers = sorted({r["ticker"] for r in pos if r["person"] == person})
        content = dict(person=person, date=today.isoformat(), window_start=since.isoformat(), tickers=tickers,
                       market=market, filings=filings_section(tickers, since), insider=insider_section(sb, tickers, since),
                       ratings=ratings_section(sb, tickers, since), earnings=earnings_section(sb, tickers, today),
                       shorts=shorts_section(sb, tickers, since), news=[n for n in news_all if n["ticker"] in tickers], moves=moves)
        summary = summarize(content)
        sb.table("daily_reports").upsert(dict(person=person, report_date=today.isoformat(), window_start=since.isoformat(),
                                              built_at=now.isoformat(), summary=summary, content=content),
                                         on_conflict="person,report_date").execute()
        rid = f"{today.isoformat()}-{person.lower()}"
        print(f"{person}: built {rid} ({len(content['filings'])} filings, {len(content['insider'])} insider, "
              f"{len(content['ratings'])} ratings, {len(content['earnings'])} earnings)", flush=True)
        if a.print:
            print(json.dumps(summary, indent=2))
        if a.send and send(person, rid, summary):
            sb.table("daily_reports").update(dict(sent_at=datetime.now(timezone.utc).isoformat())).eq(
                "person", person).eq("report_date", today.isoformat()).execute()


if __name__ == "__main__":
    main()
