// Tests for web/lib/fund-flow-rules.ts — the /funds label, filters, sorting and rollup.
//   node --test --experimental-strip-types tests/web
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  applyFilters,
  label,
  parseParams,
  quarterCoverage,
  quarterName,
  rollup,
  UNCLASSIFIED,
  sortQuery,
  sortRollup,
  sortRows,
  toQuery,
} from "../../web/lib/fund-flow-rules.ts";

function row(o) {
  return {
    ticker: "AAA", name: null, industry: "Semiconductors", sector: "Technology",
    market_cap_usd: 5e9, avg_dollar_volume_20d: 2e7, return_6mo: 0.1,
    buyers: 0, sellers: 0, net: 0, opened: 0, added: 0, trimmed: 0, exited: 0,
    tier_net: 0, sa_buyers: 0, conviction_max: null, conviction_max_filer: null, conviction_sum: null,
    streak: 0, min_period: "2026-06-30", max_period: "2026-06-30",
    insider_buyers: 0, insider_names: [], activist_filers: [], activist_latest: null,
    funds: [], computed_at: null, net_usd: null, bought_usd: null, sold_usd: null, ...o,
  };
}

test("label boundaries follow the printed $ rule", () => {
  const cases = [
    [{ net_usd: 1e9 }, "Strong"],
    [{ net_usd: 999e6 }, "Moderate"],
    [{ net_usd: 250e6 }, "Moderate"],
    [{ net_usd: 1 }, "Weak"],
    [{ net_usd: 0 }, null],
    [{ net_usd: null }, null],
    [{ net_usd: -5 }, "Net selling"],
  ];
  for (const [input, expected] of cases) assert.equal(label(input), expected, JSON.stringify(input));
});

test("parseParams: defaults, valid values and garbage", () => {
  const d = parseParams({});
  assert.equal(d.view, "industries");
  assert.equal(d.sort, "net_usd");
  assert.equal(d.dir, "desc");
  assert.equal(d.lag, 1);
  assert.equal(d.tiers, null);
  assert.equal(d.sector, null);

  const f = parseParams({ industry: "Semiconductors", sector: "Technology", tier: "S,A,S,Z", style: "activist,nope", quarters: "2",
    min_net: "3", cap_min: "300", ret6_max: "60", label: "Strong", watch: "1", sort: "net", dir: "asc" });
  assert.equal(f.view, "stocks");
  assert.equal(f.sector, "Technology");
  assert.deepEqual(f.tiers, ["S", "A"]);
  assert.deepEqual(f.categories, ["activist"]);
  assert.deepEqual([f.lag, f.minNet, f.capMinM, f.ret6MaxPct, f.label, f.watchlist, f.sort, f.dir],
    [2, 3, 300, 60, "Strong", true, "net", "asc"]);

  const g = parseParams({ min_net: "abc", tier: "Z", quarters: "7", sort: "bogus", dir: "sideways", label: "Great", cap_min: "" });
  assert.deepEqual([g.minNet, g.tiers, g.lag, g.sort, g.dir, g.label, g.capMinM], [null, null, 1, "net_usd", "desc", null, null]);
  assert.equal(parseParams({ view: "stocks", sort: "total_net" }).sort, "net_usd"); // rollup-only sort isn't a stock sort
});

test("6-month return can only sort ascending (§2.2: no momentum ranking)", () => {
  const f = parseParams({ view: "stocks", sort: "return_6m", dir: "desc" });
  assert.equal(f.dir, "asc");
  assert.match(sortQuery(f, "return_6m"), /dir=asc/);
});

test("toQuery keeps non-defaults and round-trips through parseParams", () => {
  const f = parseParams({ industry: "Biotechnology", tier: "S,A", min_net: "2", sort: "streak", dir: "desc" });
  const q = toQuery(f);
  const back = parseParams(Object.fromEntries(new URLSearchParams(q.slice(1))));
  assert.deepEqual(back, f);
  assert.equal(toQuery(parseParams({})), "");
  assert.equal(toQuery(f, { industry: null, view: "stocks" }).includes("industry"), false);
});

test("sortQuery flips the active column and starts a new one at its default", () => {
  const f = parseParams({ view: "stocks", sort: "net", dir: "desc" });
  assert.match(sortQuery(f, "net"), /sort=net&dir=asc/);
  assert.match(sortQuery(f, "market_cap"), /sort=market_cap&dir=asc/);
  assert.match(sortQuery(f, "streak"), /sort=streak&dir=desc/);
});

test("applyFilters: industry, sector, numbers (unknowns fail), label and watchlist", () => {
  const rows = [
    row({ ticker: "AAA", net: 6, net_usd: 2e9 }),
    row({ ticker: "BBB", industry: null, sector: null, net: 2, market_cap_usd: null, net_usd: 5e6 }),
    row({ ticker: "CCC", net: -3, return_6mo: 0.9, market_cap_usd: 2e8, sector: "Energy", net_usd: -1e6 }),
  ];
  const t = (p, w) => applyFilters(rows, parseParams(p), w).map((r) => r.ticker);
  assert.deepEqual(t({ industry: UNCLASSIFIED }), ["BBB"]);
  assert.deepEqual(t({ sector: "Energy" }), ["CCC"]);
  assert.deepEqual(t({ cap_min: "300" }), ["AAA"]); // BBB unknown cap fails; CCC $200M fails
  assert.deepEqual(t({ ret6_max: "60" }), ["AAA", "BBB"]);
  assert.deepEqual(t({ min_net: "2" }), ["AAA", "BBB"]);
  assert.deepEqual(t({ label: "Net selling" }), ["CCC"]);
  assert.deepEqual(t({ label: "Strong" }), ["AAA"]);
  assert.deepEqual(t({ label: "none" }), []);
  assert.deepEqual(t({ watch: "1" }, new Set(["CCC"])), ["CCC"]);
});

test("sortRows: empty values last both ways; label ties broken by conviction Σ then ticker", () => {
  const rows = [
    row({ ticker: "B", net: 5, net_usd: 2e9, conviction_sum: 0.01 }),
    row({ ticker: "A", net: 6, net_usd: 3e9, conviction_sum: 0.05 }),
    row({ ticker: "C", net: 1, net_usd: null, conviction_sum: null }),
    row({ ticker: "D", net: -4, net_usd: -1e6, conviction_sum: 0.2 }),
    row({ ticker: "E", net: 0, net_usd: 1e6, conviction_sum: 0.2 }),
  ];
  const t = (k, d) => sortRows(rows, k, d).map((r) => r.ticker);
  assert.deepEqual(t("label", "desc"), ["A", "B", "E", "C", "D"]); // Strong, Strong (by conviction Σ), Weak, none, Net selling
  assert.deepEqual(t("net_usd", "desc"), ["A", "B", "E", "D", "C"]); // no $ value -> last
  assert.deepEqual(t("net_usd", "asc"), ["D", "E", "B", "A", "C"]);
  assert.deepEqual(t("conviction_sum", "desc"), ["D", "E", "A", "B", "C"]);
  assert.deepEqual(t("net", "asc"), ["D", "E", "C", "B", "A"]);
});

test("rollup groups by industry, puts blanks in the no-label row, sums net $ and counts net-bought/sold", () => {
  const rows = [
    row({ ticker: "A", industry: "Semis", net: 3, net_usd: 4e8, bought_usd: 4e8, sold_usd: 0 }),
    row({ ticker: "B", industry: "Semis", net: -2, net_usd: -1e8, bought_usd: 0, sold_usd: 1e8 }),
    row({ ticker: "C", industry: "Semis", net: 6, net_usd: 9e8, bought_usd: 1e9, sold_usd: 1e8 }),
    row({ ticker: "D", industry: null, sector: null, net: 1, net_usd: null }),
  ];
  const r = Object.fromEntries(rollup(rows).map((x) => [x.industry, x]));
  assert.deepEqual([r.Semis.stocks, r.Semis.netBought, r.Semis.netSold, r.Semis.totalNet], [3, 2, 1, 7]);
  assert.deepEqual([r.Semis.netUsd, r.Semis.boughtUsd, r.Semis.soldUsd], [12e8, 14e8, 2e8]);
  assert.deepEqual(r.Semis.top, ["C", "A"]); // most net $ in, positive only
  assert.equal(r[UNCLASSIFIED].stocks, 1);
  assert.deepEqual(sortRollup(rollup(rows), "net_usd", "desc").map((x) => x.industry), ["Semis", UNCLASSIFIED]);
  assert.deepEqual(sortRollup(rollup(rows), "industry", "asc").map((x) => x.industry), [UNCLASSIFIED, "Semis"]);
});

test("quarter helpers name quarters and count funds per newest filing", () => {
  assert.equal(quarterName("2026-06-30"), "Q2 2026");
  assert.equal(quarterName("2026-09-30T00:00:00"), "Q3 2026");
  const rows = [
    row({ funds: [{ cik: "1", period: "2026-09-30" }, { cik: "2", period: "2026-06-30" }] }),
    row({ funds: [{ cik: "1", period: "2026-09-30" }, { cik: "3", period: "2026-06-30" }] }),
  ];
  assert.deepEqual(quarterCoverage(rows), [{ period: "2026-09-30", funds: 1 }, { period: "2026-06-30", funds: 2 }]);
});
