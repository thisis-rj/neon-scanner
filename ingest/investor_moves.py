"""Famous investors' public position moves, faster than their 13F.

Free sources only: Google News coverage of the investor (which carries their X posts,
investor letters and fund press releases within hours). An AI model keeps only headlines
that report a concrete move (new stake, added, trimmed, sold out, short, activist push);
the ticker comes only from Yahoo search, never from the model.

    python -m ingest.investor_moves
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone

from supabase import create_client

from ingest.short_campaigns import groq, resolve_ticker
from ingest.short_sellers import gnews

# investor -> (news queries, CIK of their 13F filer for the Holdings card)
INVESTORS = {
    "Bill Ackman": (['"Ackman" when:3d', '"Pershing Square" when:3d'], "0002026053"),
}

# Headlines about the quarterly 13F (already on Holdings / Funds), not a new move.
FILING = re.compile(r"13F|13-F|\bfiling\b|filings|quarter|\bQ[1-4]\b|portfolio|holdings|hiding|% of", re.I)

PROMPT = """You read news headlines about the investor {who}. Keep ONLY headlines that report a concrete position move by {who} or his fund: a new stake, adding to a stake, trimming, selling out, a short position, or an activist campaign at a named company.
DROP: articles about his quarterly 13F filing (holdings as of a past quarter-end: "13F", "Q3 portfolio", "latest filing", "hiding a bet") — those are already tracked; opinions, market commentary, politics, interviews without a trade, rumours ("could", "considering"), moves by other investors, his fund's own share price or fundraising.
Action must match the headline exactly: "sold out" ONLY if it says he exited / sold his entire stake; a partial sale is "trimmed".
Return ONLY a JSON array: [{{"i": <headline number>, "company": "<company name>", "action": "new stake|added|trimmed|sold out|short|activist", "detail": "<max 14 words, plain English, with size or price if the headline gives it>"}}]. Merge headlines about the same move into one (lowest number). [] if none."""


def main() -> None:
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])
    rows: dict[tuple, dict] = {}
    ev = {"new stake": "opened", "added": "added", "trimmed": "trimmed", "sold out": "exited"}
    for who, (queries, cik) in INVESTORS.items():
        # Moves already in their latest 13F (press write-ups of the filing) are on Holdings already.
        fc = sb.table("fund_position_changes").select("ticker,event,period").eq("cik", cik).eq("lag_quarters", 1).execute().data or []
        latest = max((r["period"] for r in fc), default=None)
        in_13f = {(r["ticker"], r["event"]) for r in fc if r["period"] == latest}
        heads, seen = [], set()
        for q in queries:
            for it in gnews(q):
                if FILING.search(it["title"]):
                    continue
                if it["title"].lower() not in seen:
                    seen.add(it["title"].lower())
                    heads.append(it)
            time.sleep(0.8)
        heads = heads[:150]
        if not heads:
            continue
        out = groq([dict(role="system", content=PROMPT.format(who=who)),
                    dict(role="user", content="\n".join(f"{k}. {h['title']} ({h['source']}, {h['published']})"
                                                        for k, h in enumerate(heads)))])
        try:
            picks = json.loads(out[out.index("["): out.rindex("]") + 1])
        except Exception:
            print(f"  {who}: extract failed", flush=True)
            continue
        for p in picks:
            i = p.get("i")
            if not isinstance(i, int) or not 0 <= i < len(heads) or not p.get("company"):
                continue
            ticker = resolve_ticker(p["company"])
            if not ticker:
                continue
            if (ticker, ev.get(p.get("action") or "")) in in_13f:
                continue
            h = heads[i]
            # earliest headline in this run that names the company = the day it was first reported
            first = min([x for x in heads if p["company"].split()[0].lower() in x["title"].lower()] or [h],
                        key=lambda x: x["published"])
            k = (who, ticker, p.get("action") or "new stake")
            r = dict(investor=who, cik=cik, ticker=ticker, action=k[2], announced=first["published"], company=p["company"],
                     detail=str(p.get("detail") or h["title"]).strip().rstrip("."), url=h["url"], title=h["title"],
                     source=h["source"])
            if k not in rows or r["announced"] < rows[k]["announced"]:
                rows[k] = r
        print(f"  {who}: {len(heads)} headlines -> {sum(1 for k in rows if k[0] == who)} moves", flush=True)
    if rows:
        # same move already stored (any earlier day) -> keep the stored row, don't re-announce it
        have = {(r["investor"], r["ticker"], r["action"]) for r in
                sb.table("investor_moves").select("investor,ticker,action").execute().data or []}
        new = [r for k, r in rows.items() if k not in have]
        if new:
            sb.table("investor_moves").insert(new).execute()
        print(f"investor moves: {len(new)} new ({', '.join(f'{r['investor']} {r['action']} {r['ticker']}' for r in new)})",
              flush=True)


if __name__ == "__main__":
    main()
