# Changelog

What changed, why, and what is still open. Newest first. Add an entry when you change behavior that someone else relies on.

## 2026-12-01 — Sectors page: chart lines = table rows, sub-industries in a dropdown

Author: Riya (with Claude).

- Menu/title "Sectors" (route still /funds); header is one line.
- Chart lines are now the sectors (XLK, XLV, XLF, XLE, XLI, XLY, XLP, XLC, XLU, XLRE, XLB) plus Gold & silver, Bitcoin, and Whole market (SPY); added to `ingest/sector_prices.py`. The older theme lines (Semiconductors, Software, Defense, Uranium, Silver, Bitcoin miners) stay and appear inside their sector when it's picked.
- "Where the money went" table: one row per chart line (`SECTOR_GROUPS` / `groupOf` in `web/lib/sectors.ts`), ranked by net $; click a row to open its sub-industries, an industry for its stocks (`components/app/sector-breakdown.tsx`). The sector dropdown filters the table/stocks and switches the chart to that sector + its themes.
- Ticker repair made strict: exact name after dropping legal-form words; no share-class names, no preferred symbols. Re-checked every earlier repair: 80 kept, 33 put back (e.g. Comstock Inc ≠ Comstock Resources, Independent Bank Group ≠ Independent Bank Corp).

## 2026-12-01 — Fund Moves (was Funds): industries by net $, ETFs by what they hold, sector dropdown + chart

Author: Riya (with Claude).

- **Renamed** /funds to "Fund Moves" in the menu; cleaner header (no "computed" timestamp jargon; "1 fund" singular; IST time). Sectors left the menu: its chart sits at the top of Fund Moves and /sectors redirects there.
- **Sector dropdown** (`?sector=`): filters industries and stocks to one Yahoo sector (or "ETFs (broad)") and switches the chart to that sector's lines (`SECTOR_TO_LINES` in `web/lib/sectors.ts`).
- **Industries ranked by net $ invested** (money in − money out at each stock's quarter average price; `IndustryRow.netUsd/boughtUsd/soldUsd`); fund counts stay as a "Net funds" column. Top 3 = most net $ in.
- **No more "Unclassified"**: `ingest/ticker_labels.py` (migration 049, nightly in the Yahoo job) labels holdings `tickers` has no industry for. ETFs by Yahoo fund category: sector ETFs count toward their sector ("Technology (via ETFs)"); others → Whole US market / International / Bonds / Cash & T-bills / Gold & commodities / Bitcoin & crypto / Strategy & income / Leveraged (ETFs). Companies → Yahoo industry (old tickers found by 13F issuer name). What Yahoo can't label (delisted, taken private) shows as "No label (delisted or renamed)".
- **CUSIP → ticker**: when OpenFIGI only returns a European copy, `cusip_resolver` now takes the US ticker by issuer name (name must start with the same word and contain the next two; plain shares/ETFs only, never bonds, preferreds, converts, warrants). `--fix-foreign` repaired existing rows (Wave Life Sciences → WVE, Gates → GTES, Expro → XPRO, Arista …).
- Tests in `tests/web/fund-flow-rules.test.mjs` updated to the $ label rule (three had been stale since 28 Nov) and the sector filter / $ rollup.

## 2026-12-01 — Big-investor moves feed (Ackman first)

Author: Riya (with Claude).

- **`ingest/investor_moves.py`** (migration 048 `investor_moves`; runs in `daily-report.yml` before the build): Google News on "Ackman" / "Pershing Square" (carries his X posts, letters and fund press releases; pershingsquareholdings.com blocks automated reads with a Cloudflare challenge, so it isn't used). AI keeps only concrete moves (new stake / added / trimmed / sold out / short / activist); ticker from Yahoo search only. Dropped: headlines about the 13F (regex) and any move that matches the fund's latest 13F change (press write-ups of the filing). A move is announced once.
- **Report**: moves appear in the news line after today's events ("Ackman: … (TICKER)") and in a "Big-investor moves" section on the report page.
- **Holdings**: the fund's card shows "Public moves since this filing" when there are any.

## 2026-12-01 — Report: real news on your stocks; overnight job started by Supabase; Holdings shows industry

Author: Riya (with Claude).

- **News line** (`news_section` in `ingest/daily_report.py`): Google News per held stock since the window, AI-picked material events in batches of ~4 stocks (deals, lawsuits, regulators, hearings, executive changes, guidance, approvals…; drops price-move stories, stock picks, 13F holding notices, local meetings). Events happening that day come first, marked 📅; results due today come only from the earnings calendar. Major SEC filings follow. Report page has a "News on your stocks" section with links.
- **daily-ingest.yml**: started by Supabase pg_cron at 22:00 UTC Mon–Fri (migration 047, `trigger_workflow()`; `run_type` monday/daily). GitHub's weekday schedule stays as a backup; a `gate` job skips it if a Supabase-started run happened in the last 20h. N-PORT refresh runs on `monday`/`full`; DERA only on `full` (manual default) or its quarterly schedule.
- **Holdings**: the line under each issuer shows the Yahoo industry instead of ticker · shares.

## 2026-12-01 — Daily WhatsApp report: exact 6:30 PM start, no skipped windows, utility template

Author: Riya (with Claude). Why: Mon 30 Nov's report started 14h late (GitHub's scheduler) and Meta silently dropped it (template v4 was approved but filed as MARKETING).

- **Trigger**: Supabase pg_cron (migration 046) calls GitHub's run-workflow API at 12:40 UTC Mon–Fri with the token in Vault `gh_dispatch_token` (`scripts/store_dispatch_token.sh`); the send step waits until 13:00 UTC = 6:30 PM IST. GitHub's own schedule moved to 13:30 UTC as a backup; `concurrency` + "already sent for this date" mean it never double-sends.
- **Window**: a run belongs to the 6:30 PM slot it was meant for (`slot()`), so a late run still covers everything since the previous slot.
- **Template v5** (account-update wording, submitted as UTILITY). `send()` uses an approved UTILITY template first, else v4; logs the category. `--template status` also prints Meta's sent/delivered counts for 7 days.
- **Short attacks**: start date = the current short (a 120-day gap in coverage = an older, separate short); fresh dates replace stored ones; drop counts logged.

## 2026-12-01 — Ackman's 13F moved to the parent CIK; Altimeter (Gerstner) tracked

Author: Riya (with Claude).

- **Pershing Square**: the old CIK 0001336528 files only 13F-NT since Q2 2026 (holdings are reported by the parent); now tracked as Pershing Square Inc., CIK **0002026053** (`config/tracked_filers.yml`, `web/lib/filers.ts`, `web/lib/fund-board.ts`). Old rows stay in the DB under the old CIK.
- **Altimeter Capital Management (Gerstner)**, CIK 0001541617, added (growth, tier B). Not on Riya's fund board: Altimeter publishes no yearly returns, so it doesn't show on Holdings/Funds until she decides.

## 2026-11-30 — Short sellers: one row per short attack (not news); Earnings test hidden

Author: Riya (with Claude).

- **`ingest/short_campaigns.py`** (migrations 044, 045; runs nightly in `daily-report.yml` after `short_sellers`) — one row per (stock, known short seller) in `short_campaigns`: date announced = earliest article naming both (US short positions aren't disclosed, so the public date is the earliest knowable), that day's Yahoo close, and the latest close (`price_now`, refreshed nightly). Ticker comes only from Yahoo search, never the AI model. Rows accumulate and keep the earliest date. Also reads the Dutch AFM short register for ASML into `eu_short_positions`.
- **/short-sellers** rewritten: your stocks (Stock · Short seller · Date announced · Source · Price that day · Price now), ASML register box, other attacks. News and commentary lists removed.
- **My Stocks** short pill and the **daily WhatsApp** short line now read `short_campaigns` (report: attacks first stored since the last report and announced within the last week).
- **Earnings test** removed from the menu; the page still works at `/earnings-test`.

## 2026-11-28 — Riya's fund board: only funds that beat the S&P (or legends); labels by dollars

Author: Riya (with Claude). Vijay: ingest and config are unchanged except one CIK fix (below); all funds are still collected — pages filter for display.

- **`web/lib/fund-board.ts`** — the 21 funds Riya follows, each with its *reported* 2023/2024/2025 returns, source link, and whether the figure is an estimate (press, not published by the fund). Rule vs the S&P 500 (2023 +26.2%, 2024 +24.9%, 2025 +17.7%): beat it in ≥2 of 3 years, or over the 3 years combined, or — for private funds with partial data — in every reported year; plus legends (Druckenmiller, Klarman, Buffett, Tepper, Singer, Marks). Researched all 75 non-corporate tracked funds.
- **Holdings** shows only board funds, with the reported returns and a badge (hover: S&P comparison + basis; click: source). The 13F-clone 1Y/3Y returns are no longer shown (our calculation, not the funds' results).
- **Funds** counts only board funds (counts redone in `fund-flows.ts`; `streak` still reflects all tracked funds) and the **label is now by Net $ invested**: Strong ≥ +$1B, Moderate +$250M–$1B, Weak > $0, Net selling < $0. Industry roll-up is still by fund count.
- **My Stocks**: fund lists (pills + stock analysis holders) show board funds only, with the badge.
- **Fix — Appaloosa (Tepper) CIK**: config had `0001006438` (Appaloosa Management LP, last 13F in 2016); Appaloosa files under **`0001656456`** (Appaloosa LP). Updated in `config/tracked_filers.yml` and `web/lib/filers.ts`; its 13Fs are now ingested.
- **Fix — `ingest/filer_returns.py`**: positions reported on several lines (e.g. Berkshire's Apple on 12 lines, one per sub-manager) were de-duplicated by keeping the first line only (~21% of Berkshire's book) — now summed. Berkshire 3Y went from +27.7% to +72.1% on that measure.

## 2026-11-28 — /funds: rank stocks by dollars invested (Net $), per-fund dropdown

Author: Riya (with Claude). Vijay: your counting (fund_flows() SQL) is untouched.

- New **Net $ invested** column, now the default sort (highest first): Σ over the counted funds of (shares after − shares before × split) × the stock's average price that quarter (`ticker_quarter_vwap`). Computed in `web/lib/fund-flows.ts` after the RPC; no weighting. Why: counts treated a $100K add like a $6B one (INTC showed "Strong +6" while funds net-sold ~$4.1B).
- Click the Net $ value for a dropdown of every fund's move: tier, full fund name, opened/added/trimmed/exited, $.
- Label / Net funds / Tier-wtd / Biggest bet etc. unchanged; any header still re-sorts.

## 2026-11-28 — WhatsApp report: market takeaway from Short Squeez + Money Stuff

Author: Riya (with Claude).

- `ingest/newsletters.py`: reads the newsletter Gmail over IMAP (app password; `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`). `--scan` lists newsletter senders (headers only) into `newsletter_senders` (migration **`043`**, results kept in the DB because Actions logs are public). `market_takeaway()` summarises Short Squeez + Money Stuff received since the previous report into two lines (Groq, own words).
- Daily report WhatsApp template **`neon_daily_report_v4`**: new "Market takeaway" line after Company news (WhatsApp only, not on the report page).

## 2026-11-28 — Short-seller feed (/short-sellers) + report line

Author: Riya (with Claude).

- New page **/short-sellers** (in the nav): short-seller reports and commentary on every held stock (last 60 days, held-by Riya/Vijay), plus all short reports in the news market-wide.
- `ingest/short_sellers.py` (daily-report.yml, before the report): Google News RSS per held stock + a market-wide query; headlines filtered by keywords, then one Groq batch decides who the short seller is betting **against** (keyword matching alone tagged AMD's Hunterbrook report to NVDA). Table `short_seller_news` (migration **`042`**). Why not firm websites: only 2 of 18 short-seller firms have a working RSS feed (Nov 2026).
- Daily report: "Short-seller reports" line shows 🚨 new reports per stock (firm + date) and article counts; the report page lists them with links.

## 2026-11-27 — Daily WhatsApp report + /report page; analyst rating changes; Groq model fix

Author: Riya (with Claude).

- **Daily report** (`daily-report.yml`, 13:00 UTC = 6:30 PM IST, Mon–Fri): `ingest.analyst_ratings` (held stocks) then `ingest.daily_report --send`. Per person: company news from SEC filings (8-K items in plain words, share-sale / takeover / 13D forms, one-line Groq summary for important ones), market (last two completed US sessions), non-routine insider trades (unplanned sales + own-money buys), analyst rating/target changes, earnings in the next 2 weeks; short-seller reports not connected yet. Saved to `daily_reports` (migration **`041`**), shown at **/report/<date>-<person>**, sent as WhatsApp template `neon_daily_report_v2` from +91 95890 61463 (needs secrets `WHATSAPP_TOKEN`, `WHATSAPP_TO_RIYA`, optional `WHATSAPP_TO_VIJAY`).
- **Analyst ratings**: migration **`039`** (`analyst_calls`, `analyst_firm_records`) + `ingest/analyst_ratings.py` (Yahoo, firm-level). Firm track records are context only — tested: past target hit rate did not predict later hit rate.
- **Fix (Vijay):** Groq retired `llama-3.3-70b-versatile`, so `summarize_8k` has been failing (404). It now defaults to `openai/gpt-oss-120b` (override with `GROQ_MODEL`), with a bigger token budget because that model's reasoning counts against `max_tokens`.
- `whatsapp-setup.yml`: manual tools (number status, two-step PIN, register, badge status, test send, template submit/status).

## 2026-11-27 — /sectors: Bitcoin, metals and sector funds on one chart

Author: Riya (with Claude).

- New page **/sectors** (in the nav): 12 switchable lines (Bitcoin, gold, silver, semiconductors SMH, defense ITA, utilities XLU, uranium URA, energy XLE, financials XLF, healthcare XLV, software IGV, Bitcoin miners WGMI), indexed to % change from the first day of the chosen range (1M–5Y); hover shows the dollar price; table with latest price, change and worst fall. US trading-day calendar (Bitcoin/futures carried forward).
- Data: migration **`040`** (`sector_prices`), `python -m ingest.sector_prices` (new step in the yahoo job; backfills 5y only for a new symbol). Line list lives in `web/lib/sectors.ts` — keep `SYMBOLS` in the ingest in sync.
- Colors: `--chart-4..8` added from the same validated palette; only /sectors uses them (lines 9–12 dashed). Noted in `web/AGENTS.md`.

## 2026-10-07 — /earnings-test concluded; data frozen

Author: Vijay (with Claude). Branch `feat/earnings-test`.

- **Conclusion:** no public pre-report signal reliably picks which stocks rise around earnings. Tested on 14,443 reports (2021-10 → 2026-09; small / mid / large / mega caps) for the trade "buy 10 / 5 / 3 trading days before day 0, sell at day −1 / after the reaction day / day +5", using only information known at the entry close: move and shape before, volume, overnight gaps and daily range, 50/200-day trend, company size, sector, 128 industries, peer reactions (industry / sector), insider buys (Form 4 filed), analyst upgrades / downgrades and price-target changes, report timing, previous reaction. Two-step tests (search on reactions before 2024-04-01 with Benjamini–Hochberg q < 0.10, check once after): single signals, pairs and 3-signal combinations (`earnings_scan --entry 10,5,3 --depth 3`: 30,982 tests in the last round) → **0 held**. A gradient-boosted model over all signals (`scripts/earnings_model.py`, research only, needs scikit-learn) → best t 2.6 vs a 2.8 bar; its shuffled-outcome placebo reached 2.5.
- **What did hold:** holding through the report beats SPY by ≈ +0.4% on average (≈ +0.7% to day +5), the same across stocks — a basket effect, before trading costs; and the SIZE of the reaction is predictable (tech, small caps, after-close reports, day-before volume spikes, big prior moves → bigger), which options already price. Faint, unproven lean: analysts cutting price targets before the report → worse hold-through trades (t ≤ 1.7).
- **Pitfalls found:** a "below 50-day average" effect came from look-ahead (the gap was measured at day −1, after the entry) — `--entry` mode drops it; the check half was reused across several rounds, so it is no longer a pristine holdout.
- **Stopped:** the nightly `ingest.earnings_test` step is removed from `daily-ingest.yml`; the live log froze with the rows logged so far. The Scan tab shows the last saved after-report scan (pairs); the trade-mode results above were run from the command line.

## 2026-10-06 — /earnings-test: does the move before earnings predict the move after?

Author: Vijay (with Claude). Branch `feat/earnings-test`.

- New page **/earnings-test** (in the nav), three tabs. **Explorer:** pick any "before" and "after" window (day −30 to +30 around day 0, the first session that can react to the report), raw or minus SPY, 3/5/10 groups, ranked within each season or all together, filters for report time, EPS beat/miss and sector. Shows top − bottom group spread per season (with t and earlier-half vs later-half split), same-direction share, rank correlation, the average ±30-day path for top / bottom / all, a group table and per-season bars. All recomputed in the browser. **Fixed test:** the pre-registered rule (10 days before → reaction day and 20-day drift). **Live log:** upcoming reports written down before they happen, scored once prices exist; a row logged after its reaction session opened is marked late and not scored.
- Data: migration **`033`** (`earnings_test_events` with a 61-day `path` of daily returns per report, `earnings_test_spy`, `earnings_test_summary`). `python -m ingest.earnings_test --backfill` loaded 5 years (from 2021-10) for the 300 largest stocks on the Earnings tab; the nightly step `python -m ingest.earnings_test` logs, measures and re-scores.
- Caveats on the page: the backtest list is today's 300 largest (survivorship); costs are not included; the explorer finds chance patterns if you try enough windows, which is why it shows the two halves and why the live log is the real test.
- **Answer tab** (first tab, added after Vijay found the group/spread view hard to read): asks the hypothesis directly. Before window (day before … 30 days) and after window (reaction day / first week / first month / any), plain or minus SPY. Shows a plain verdict for direction → direction and size → size (each compared with the range chance alone produces), a rose-vs-fell table, a by-size table (fell >10% … rose >10%), named shape patterns with printed rules, and a scatter of every report. On the default windows (10 days before → reaction day, plain): rose before → up after 54.0%, fell before → 53.5% (no direction link); typical reaction 4.2% after a quiet run-up vs 7.6% / 6.2% after a >10% fall / rise (size link, correlation 0.09).
- **Context cohorts** (migration **`034`**, `python -m ingest.earnings_test --enrich`; nightly step fills new rows): per report, volume on days −30..−1 as % of normal (60 trading days before), last close vs 50-/200-day averages, and distinct insiders with open-market buys **filed** in the 90 days before the report (Neon's `insider_transactions` + SEC Form 345 bulk files read locally — nothing written to Neon's insider table; bulk files cover 2021Q1–2026Q1). Answer tab gains section 4 (insider buying, volume, trend, EPS vs estimate) and an "Only reports where…" filter. First read (minus SPY): busier-than-normal volume over the 10 days before (≥1.25×) → reaction day up 57.6% vs 49.2% after quiet volume (<0.8×), similar in both halves of the 5 years (+8.1 / +8.6 pts, chance range ±6.9) — the one candidate so far; it was one of ~14 groups tried, so it needs the live log. Insider buys, 50-/200-day averages: nothing beyond chance.
- **Size tiers + cut scan** (migration **`035`**: `mcap_at_report`, `sample`; summary cohort `scan`). Backtest grew to 14,443 reports: random samples per tier from `tickers` (`--sample small:300,mid:300,large:150,mega:all`, fixed seed) on top of the top-300 list; tier = approximate market cap at each report. `python -m ingest.earnings_scan` tests every pre-report condition and every pair (2,360 cut × outcome tests), compared with same-week reports, week-clustered t; keeps cuts passing Benjamini–Hochberg q < 0.10 on reports before 2024-04-01 and re-tests them once on later reports. New **Scan** tab; Answer filter gains company-size groups. First full run: **no direction cut held** (77 kept by the search half; 4 held only weakly, about what chance predicts); **164 size cuts held** (tech, small caps, after-close reports, day-before volume spikes, big moves before, big last reactions → bigger moves; real estate, energy, financials, large caps, quiet run-ups → smaller). The earlier large-cap "busy volume → up" candidate did not survive the bigger sample.
- Nav: a tab is now active only on its own path or sub-paths (`/earnings` no longer lights up on `/earnings-test`).

## 2026-10-05 — /funds: non-US stocks resolve; no more fake exit + re-open from name spellings

Author: Vijay (with Claude). Branch `fix/cins-cusips`.

- **Symptom:** /funds showed Berkshire exiting Chubb in Q1-2026 (−$10.7B) and re-opening it in Q2 (+$11.7B). It held 34,249,183 shares all three quarters.
- **Root cause, three layers:** (1) `cusip_resolver` sent every CUSIP to OpenFIGI as `ID_CUSIP`; letter-first codes are CINS (non-US issuers) and only match as `ID_CINS`, so all 806 were stored as `openfigi_nomatch`, and a no-match was never retried. (2) Without a CUSIP match, /funds fell back to the issuer name per row, per quarter; Berkshire's Q1-2026 13F wrote "CHUBB LTD SWITZ" (normalizes to `CHUBB SWITZ`, no match), so Chubb dropped out of that one quarter. (3) Same blind spot elsewhere: 16,189 holding rows (7 funds) carry lower-case CUSIPs (Akre: KKR as `48251w104`) that OpenFIGI and the map never matched, and 1,775 names map to several tickers (KKR and KKRT are both "KKR & Co. Inc."), picked by row order.
- **Fix:** `cusip_resolver` sends letter-first CUSIPs as `ID_CINS`, upper-cases CUSIPs, and re-asks no-match CUSIPs after 30 days (300 per run). /funds (`scoring_rules`) compares CUSIPs upper-case, gives an unmapped CUSIP one ticker for all quarters (`cusip_fallback_tickers`), and breaks name ties deterministically (`name_ticker_map`: a ticker some CUSIP maps to, then shortest, then alphabetical). Also fixed: the resolver's last-seen update failed every run on the `resolved_via` NOT NULL check (hidden by `continue-on-error`); `last_seen_in_holdings` had frozen at 2026-03-31.
- **Production data, done 2026-10-05:** re-asked all 3,191 no-match CUSIPs (letter-first 0 → 414 of 806 resolved; digit-first retries found 11), then resolved 1,005 upper-cased forms (672 matched). `cusip_ticker_map`: 8,306 → 8,978 rows. `compute_fund_flows` re-run with `main`'s code: Berkshire/Chubb events gone; Accenture, ASML, Seagate etc. now appear.
- **Measured with the branch's rules (dry run):** fake exit + same-shares re-open pairs $17.1B → $5.8B; /funds stocks 2,967 → 3,119; Akre's KKR position (was invisible) now shows its trims. These numbers reach production after merge (nightly job).
- Logs: `logs/cusip_resolver_cins_*`, `logs/cusip_resolver_upper_*` (gitignored, in the worktree).

## 2026-10-04 — Server functions run in Singapore, next to the database

Author: Vijay (with Claude). Branch `perf/sin1-region`.

- New `web/vercel.json` pins Vercel functions to **`sin1`** (Singapore). Supabase lives in `ap-southeast-1` (Singapore), but with no region set Vercel ran every page in `iad1` (Washington DC), so each database call crossed the Pacific: ~0.5 s per call. Measured before the change: Filings 7–10 s, Funds 4.6 s, Earnings 3 s, Holdings 30–38 s of server wait, almost all of it travel.
- Still open: Holdings makes 67 database calls per load, Filings downloads all ~8.5K filings to show 50, and `fund_flows()` re-runs once per 1,000 rows. Those are the next fixes.

## 2026-10-03 — /funds: which stocks the tracked funds are buying or leaving, by industry

Author: Vijay (with Claude). Branch `feat/fund-flows`. Spec and eng review: `~/Launcher/docs/neon-fund-flow-list-spec.md`.

- New page **/funds** (in the nav). First view: one row per industry (stocks net-bought, net-sold, total net funds). Click an industry for its stocks: label, net funds (buying − selling), tier-weighted net, conviction (share of each buying fund's 13F book), streak, insider buyers, activist 13Ds, market cap, 6-month return, and which funds moved. Filters for tier, fund style, previous vs two-filings-back, label, min net, market cap, dollar volume, 6-month return, watchlist. Every column header sorts; 6-month return sorts least-run-up first only (§2.2).
- Data: migration **`027`** adds `tickers.industry` / `sector`, `stock_splits`, `fund_position_changes`, `stock_signal_extras` and the `fund_flows()` function (all counting happens there). Nightly `python -m ingest.compute_fund_flows` after `cusip_resolver`; `prices.py` now saves Yahoo industry/sector and splits from calls it already makes (and skips them until migration 027 exists, because it runs in parallel with `ingest.migrate`).
- Rules: added/trimmed = split-adjusted share change ≥ 10%; each fund vs its own previous filing; funds that stopped filing and funds with a single filing are left out. Label: Strong = net ≥ 3 + an S/A-tier buyer + 2 quarters of net buying in a row (tuned on live data: 22 stocks); Moderate = net ≥ 3 otherwise; Weak = net 1–2; Net selling = net ≤ −2 (rule printed on the page).
- Known difference: the Holdings page's Bought/Sold tabs keep their own comparison (matched by company name, not split-adjusted), so they can disagree with /funds for the same fund (decided: leave as is).
- Production data loaded before release (2026-10-03/04): migration 027 applied; `python -m ingest.backfill_splits` once (5,365 split records for 1,813 fund-held tickers; 967 tickers Yahoo doesn't know are listed in `logs/backfill_splits_excluded_*.log`, re-run with `--only`); `prices.py` run once from the branch to fill industries (14.5% of /funds stocks still Unclassified, see TODOS); `compute_fund_flows` (68 funds, 2,967 stocks, 22 Strong). From now on the nightly job keeps all of it current.
- Share-class tickers use the dash spelling on /funds (`BRK-B`, not OpenFIGI's `BRK/B`) so they join prices, industry and splits.
- Signals and Clusters stay live until /funds has been checked on real data.

## 2026-10-03 — Light/dark toggle, Lag7 tab (Mag7 laggard sleeve)

Authors: Vijay (with Claude).

### Light / dark mode

- Sun/moon button in the header (`components/app/theme-toggle.tsx`, `next-themes`). Dark stays the default; the choice is remembered per browser. The light palette already existed in `globals.css`; it was just never switched on.

### Lag7 — personal Mag7 laggard sleeve tracker (`/lag7`)

- **Rule note:** `CLAUDE.md` §2.2 now has a note allowing this one personal ranked-by-return tracker; the same note is the exception for its equity chart (§7.7) and backfill (§8). Read it before building anything similar.
- **Rule:** month-end ranks of AAPL MSFT GOOGL AMZN NVDA META TSLA + SpaceX (SPCX, listed 2026-06-12) on 3/6/12-month total return; the **worst** average rank is bought (tie → lower return on the longest horizon each has). SpaceX is ranked only on the returns it has (3-month from the 2026-09-30 signal) — migration `031` makes those columns nullable. $100,000 sleeve switches on the next trading day, or holds. Tracks and recommends; never trades.
- **Data:** `ingest/mag7.py` (daily job step, after earnings) → migrations `030_mag7_sleeve.sql` (5 tables) + `031_lag7_spacex_sp500.sql`. Benchmark is the S&P 500 total return index (`^SP500TR`), not SPY. Signals, ranks and model trades are frozen once written. The sleeve starts 2025-01-01 (`SLEEVE_START`): first signal 2024-12-31, first model buy 2025-01-02; backfilled to 2026-09-30 (22 month-ends), all labelled `backtest`; a signal is `live` only if saved before its trade day closed. Falls back to Yahoo's chart API when yfinance is rate-limited. Tests: `tests/test_mag7.py`.
- **Your real trades:** typed in on the page (date, side, ticker, price, amount, shares — fill any two of the last three). Server refuses selling shares the ledger didn't buy and spending past $100,000. Writes need `MAG7_EDIT_PASSCODE` set on the server; unset = read-only. **Production needs it added in Vercel** (Riya's project).
- **Charts:** shadcn `chart` (recharts). New tokens `--chart-1..3` = series identity only, validated for colour-blind separation in both themes.

## 2026-10-03 — 13F holdings counted correctly; Form 4 fields fixed

Author: Vijay (with Claude). Branch `fix/data-correctness`, rebased onto `040906c`.

### 13F: one rule for "what a fund really holds"

- New view **`holdings_13f_effective`** (migration `023`). Per filer and quarter it takes the latest original-or-RESTATEMENT filing, adds NEW HOLDINGS amendments filed on or after it (minus rows that just copy the original or an earlier amendment; same-day ties go to the RESTATEMENT, then the later accession number). A "NEW HOLDINGS" amendment that repeats at least half of the original's securities (and at least 5) is a mislabelled full re-list and replaces the quarter like a RESTATEMENT, and drops put/call rows and bond principal (`sh_type = PRN`). Every reader uses it: the signal scorer, filer returns, cost basis, Stocks, and Holdings (through `holdings_recent()`). It is stored (materialized, migration `025`): as a plain view the Holdings page's 24 paged reads each re-ran the rule, 23 s vs 8.5 s before. `parse_13f` and `backfill_tickers` refresh it through `ingest/holdings_effective.py` (Management API; the REST path's statement timeout cancels the refresh); anything else that writes `holdings_13f` must too. By hand: `python -m ingest.holdings_effective`.
- Why: options, bonds and amendments were counted as share purchases. Examples: Oaktree's convertible bonds made SNOW and RIOT look like big buys; Situational Awareness's call options hid MU going from 17k to 4.8M shares; First Eagle's mislabelled amendment doubled its Q2-2026 book.
- `parse_13f` now stores `sh_type` and the 13F-HR/A amendment type, pages filings in a stable order, leaves an amendment whose type it can't read unparsed (retried next run) instead of letting it replace the quarter, and removes a filing's rows if an insert fails partway. Release step: reparse all 13F filings once (`python -m ingest.parse_13f --reparse`).

### Form 4: insider fields

- Role flags were wrong on XML filings: SEC writes `"true"` as well as `"1"`, and bulk rows spell `TenPercentOwner` without separators. One parser for both now (`ingest/form4_fields.py`).
- New columns (migration `024`): `is_10b5_1`, `shares_owned_after`, `direct_indirect`. Release step: one-year bulk backfill (`python -m ingest.form4_universe_bulk --years 1`). The daily ingester now updates rows it already has instead of skipping them, so each nightly run refreshes its last 7 days; rows from the current quarter older than that are refreshed when SEC publishes the quarter's bulk file (the `dera-refresh` job). Until then some July–September 2026 rows keep the old role flags and empty new fields; no score uses them while the insider filters are off.
- **Every open-market insider buy still counts** (Vijay's call). Filters for officer/director, 10b5-1 plans, a $ minimum and stake growth exist in `config/signal_weights.yml` `insider_filters`, all switched **off**. This answers the TSM employee-plan question in the entry below: those buys keep counting.

### Process

- `scripts/deploy.sh` runs `python -m ingest.migrate` before it pushes, only on `main` and only when every file in `schema/migrations` is committed (other branches are previews and leave production's schema alone). **Merging a PR on GitHub skips this**: run the migrate yourself before merging a PR that adds a migration.
- CI: `tests.yml` runs pytest and the PGlite view tests on every push; the nightly SEC job runs pytest first.
- Migrations renumbered 019/020 → **023/024**: production already has `019`–`022` from the My Stocks portfolio work. **Those four files are now on `main`** — see the My Stocks entry below.

## 2026-10-03 — My Stocks: real portfolio, pocket-return band, holdings protection

Authors: Riya (with Claude), rebuilt on top of Vijay's `040906c` shadcn redesign.

### My Stocks is now a live transaction-ledger portfolio (was an empty tab)

- **Transaction model.** Net qty, average cost, realized P&L and win rate are **derived from a buy/sell ledger** (`portfolio_transactions`), so partial sells, averaging up/down and multiple lots per stock all work. Buy-more / Sell (incl. a 50% quick button) write to the ledger from each holding's ▸ menu; per-stock target price + shared notes persist to `portfolio_positions`.
- **Closed trades** show below a red "Sold" divider with win rate + realized P&L. Open positions reconcile to the broker's current holdings; a few opening lots predate our earliest record (Dec 2025), so realized P&L / win rate on some closed names is flagged approximate. Basis-less sells (no recorded buy) are omitted rather than shown as phantom gains.
- **Overall pocket-return band (₹).** Return is measured the honest way — **current portfolio value (USD→INR at today's rate) vs net cash actually deposited from pocket**, not against cost basis (which includes reinvested earnings). Cash flows live in `portfolio_cashflows`; USD/INR in `fx_rates`, refreshed by the daily price job. This is a transparent cash-flow metric with its components shown (deposited / withdrawn / value) — not a §2.4 fabricated score, and it lives on this personal tab only, never in the signal views. **Riya's deposits are provisional** (read off INDmoney screenshots) until confirmed against the broker's "total added".
- Built entirely on Vijay's shadcn system (`ui/*`, `app/*`, `lib/format`, semantic tokens) — no raw palette colors. New shared formatters: `fmtUsdExact`, `fmtInr`, `fmtQty`.

### Data model

- New tables (migrations `019`–`022`): `portfolio_positions` (metadata + current price), `portfolio_transactions` (the ledger), `portfolio_cashflows` (pocket deposits/withdrawals, INR), `fx_rates` (USD/INR). Applied via `python -m ingest.migrate`.

### Security: real holdings can no longer leak

- **`ingest/portfolio_holdings.py` holds the real holdings and is now gitignored**; `ingest/portfolio.py` imports it (and no longer contains any real data), so it is safe to commit. Previously the holdings sat inline in an untracked-but-not-ignored file — one `git add -A` (which `deploy.sh` runs) would have published them.
- `python -m ingest.portfolio --prices` (daily price + USD/INR refresh) is **DB-driven and needs no holdings file**, so CI and other clones run it fine.

## 2026-10-03 — Deploy on push, shadcn/ui redesign, three bug fixes

Authors: Vijay (with Claude), on top of Riya's `7cae894`–`4297ad4` (My Stocks tab, Signals hidden, env templates, README onboarding).

### Deploys: pushing to `main` is the deploy

- Repo moved from `solveandbuild-source/neon-scanner` to **`thisis-rj/neon-scanner`**. Update old clones: `git remote set-url origin https://github.com/thisis-rj/neon-scanner.git`.
- The Vercel project (`neon-scanner`, Riya's account) is Git-connected with root directory `web`. **Push to `main` → production. Any other branch → a preview URL.** Collaborator commits deploy too (tested with a `vijaydhingra97` commit).
- `scripts/deploy.sh` no longer runs `vercel --prod`. It only commits and pushes, plus an empty keep-alive commit when nothing changed (GitHub disables the ingest cron after 60 days without commits). Never run `vercel --prod` by hand: production must always equal `main`.
- Preview deployments get `SUPABASE_URL` and `SUPABASE_SECRET_KEY` too, and preview URLs open without a Vercel login.
- Docs: `CLAUDE.md` §10, `DEPLOY.md`, `README.md`.

### UI: every page rebuilt on shadcn/ui

Same data, same queries. Only presentation changed. **New UI must follow [`web/AGENTS.md`](web/AGENTS.md).**

- Design system: shadcn/ui (radix base) on Tailwind v4. The dark theme is defined as tokens in `web/app/globals.css`. Semantic signal colors: `positive` = buy, `negative` = sell/exit, `warning` = activist, `info` = portfolio, `brand` violet = app chrome only.
- Shared pieces: `SiteHeader` (active-page nav, mobile menu), `PageHeader`, `TableCard`, table cells (`Pct`, `TierBadge`, `SecLink`, …), one set of number formatters in `lib/format.ts`.
- Footer shows all four `CLAUDE.md` §9 caveats (it used to show two).
- Global `loading.tsx` skeleton. Global `error.tsx` that says a failed read is an error, not an empty result.
- Per page:
  - **Filings:** the header shows the newest filing's age and turns amber after 7 days, so a stalled ingest is visible.
  - **Holdings:** Card + Tabs per filer, with Bought and Sold at equal weight. The tier filter is a ToggleGroup. The column legend moved into a "Column guide" hover card. Shares and Mark/sh now sit under the issuer name and the value.
  - **Corporate events:** 8-K headlines are marked as auto-summaries.
  - **Earnings:** grouped by report date (still date-ordered, never by return).
  - **Learn:** sticky section nav. "How to use" now matches the current pages.
  - **My Stocks:** Riya's page restyled (Tabs + Empty), same structure.
- Signals stays hidden as Riya chose. Its redesigned version is in `web/app/signals/page.tsx.disabled`, ready if re-enabled. The broken "View deep analysis" link (it pointed at the disabled `/signals/analysis`) is gone.
- shadcn agent skills installed in `.claude/skills/` (`shadcn`, `migrate-radix-to-base`), so Claude sessions know the component rules.

### Fixes

- **Holdings Δ shares showed "NEW" on every row.** The prior-quarter map is keyed by normalized issuer name, but the lookup passed the CUSIP. On identical data: 808 NEW cells before the fix, 125 after.
- **Signals "computed" date was weeks stale.** `signals_latest.computed_at` defaulted to `now()` on INSERT only, so tickers that kept signaling kept their first-seen date. `ingest/compute_buy_signals.py` now stamps every upsert. This was a display bug: the job had been running nightly.
- **White page under an OS light theme.** The old `globals.css` switched the page background on `prefers-color-scheme` while pages hard-coded dark cards. The app is now dark-only.
- The Learn page dropped spaces after bold text ("does nottell"). Fixed with explicit `{" "}`.

### Known open issues (not fixed yet)

- **8-K summaries fail every night.** Groq returns 404 for model `llama-3.3-70b-versatile` (no longer available). The step is `continue-on-error`, so the workflow still shows green. Decision pending: switch model, or drop LLM summaries, which `CLAUDE.md` §8 lists as out of scope.
- **Possible employee-plan noise in insider clusters.** Example: TSM showed "30 insiders" each buying 32–56 shares at the identical price on one day (~$122K total). That looks like a share plan, not discretionary buying (a guess), and it inflates TSM's signal score. Any filter would change scoring, so it needs a decision.
- **Holdings takes ~18 s to load** (production build, before and after the redesign): Supabase fetches dominate.
- **Railway GitHub app** was installed on the old repo. Its purpose and whether anything live depended on it are unknown.
- ~~**Pending on branch `fix/data-correctness`:** 13F data-correctness and insider filters, with schema migrations 019/020.~~ Shipped in the entry above: migrations renumbered 023–026, and `scripts/deploy.sh` migrates before pushing.
