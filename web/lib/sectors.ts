// Sectors page (/funds): chart lines and the table rows that match them.
// No imports on purpose (pure, shared by server and client code).
//
// SECTOR_LINES order = color order (fixed, never cycled): lineStyle(i). The first
// 14 are the main lines, one per table row (SECTOR_GROUPS); the rest are theme
// lines shown inside their sector (e.g. Semiconductors inside Technology).
// Keep `symbol` in sync with SYMBOLS in ingest/sector_prices.py.
export type SectorLine = { key: string; symbol: string; label: string; what: string };

export const SECTOR_LINES: SectorLine[] = [
  { key: "tech", symbol: "XLK", label: "Technology", what: "Technology Select Sector SPDR (XLK)" },
  { key: "health", symbol: "XLV", label: "Healthcare", what: "Health Care Select Sector SPDR (XLV)" },
  { key: "fin", symbol: "XLF", label: "Financials", what: "Financial Select Sector SPDR (XLF)" },
  { key: "energy", symbol: "XLE", label: "Energy", what: "Energy Select Sector SPDR (XLE)" },
  { key: "ind", symbol: "XLI", label: "Industrials", what: "Industrial Select Sector SPDR (XLI)" },
  { key: "disc", symbol: "XLY", label: "Consumer discretionary", what: "Consumer Discretionary Select Sector SPDR (XLY)" },
  { key: "staples", symbol: "XLP", label: "Consumer staples", what: "Consumer Staples Select Sector SPDR (XLP)" },
  { key: "comm", symbol: "XLC", label: "Communication", what: "Communication Services Select Sector SPDR (XLC)" },
  { key: "util", symbol: "XLU", label: "Utilities", what: "Utilities Select Sector SPDR (XLU)" },
  { key: "re", symbol: "XLRE", label: "Real estate", what: "Real Estate Select Sector SPDR (XLRE)" },
  { key: "mat", symbol: "XLB", label: "Materials", what: "Materials Select Sector SPDR (XLB)" },
  { key: "gold", symbol: "GC=F", label: "Gold & silver", what: "Gold futures, $ per oz" },
  { key: "btc", symbol: "BTC-USD", label: "Bitcoin", what: "BTC / USD" },
  { key: "market", symbol: "SPY", label: "Whole market, bonds & cash", what: "SPDR S&P 500 ETF (SPY)" },
  // theme lines (shown when their sector is picked)
  { key: "semis", symbol: "SMH", label: "Semiconductors", what: "VanEck Semiconductor ETF (SMH)" },
  { key: "software", symbol: "IGV", label: "Software", what: "iShares Expanded Tech-Software ETF (IGV)" },
  { key: "defense", symbol: "ITA", label: "Defense", what: "iShares Aerospace & Defense ETF (ITA)" },
  { key: "uranium", symbol: "URA", label: "Uranium", what: "Global X Uranium ETF (URA)" },
  { key: "silver", symbol: "SI=F", label: "Silver", what: "Silver futures, $ per oz" },
  { key: "miners", symbol: "WGMI", label: "Bitcoin miners", what: "Valkyrie Bitcoin Miners ETF (WGMI)" },
];

export function lineStyle(i: number): { color: string; dashed: boolean } {
  return { color: `var(--chart-${(i % 8) + 1})`, dashed: Math.floor(i / 8) % 2 === 1 };
}

// One table row per main chart line. A holding belongs to the first group whose
// `industries` contains its industry, else the group whose `sectors` contains its
// Yahoo sector, else "market" (index / bond / cash ETFs and unlabelled holdings).
export type SectorGroup = { key: string; label: string; sectors: string[]; industries: string[]; themes: string[] };

export const SECTOR_GROUPS: SectorGroup[] = [
  { key: "tech", label: "Technology", sectors: ["Technology"], industries: [], themes: ["semis", "software"] },
  { key: "health", label: "Healthcare", sectors: ["Healthcare"], industries: [], themes: [] },
  { key: "fin", label: "Financials", sectors: ["Financial Services"], industries: [], themes: [] },
  { key: "energy", label: "Energy", sectors: ["Energy"], industries: [], themes: ["uranium"] },
  { key: "ind", label: "Industrials", sectors: ["Industrials"], industries: [], themes: ["defense"] },
  { key: "disc", label: "Consumer discretionary", sectors: ["Consumer Cyclical"], industries: [], themes: [] },
  { key: "staples", label: "Consumer staples", sectors: ["Consumer Defensive"], industries: [], themes: [] },
  { key: "comm", label: "Communication", sectors: ["Communication Services"], industries: [], themes: [] },
  { key: "util", label: "Utilities", sectors: ["Utilities"], industries: [], themes: ["uranium"] },
  { key: "re", label: "Real estate", sectors: ["Real Estate"], industries: [], themes: [] },
  { key: "mat", label: "Materials", sectors: ["Basic Materials"], industries: [], themes: [] },
  { key: "gold", label: "Gold & silver", sectors: [], industries: ["Gold", "Silver", "Gold & commodities (ETFs)"], themes: ["silver"] },
  { key: "btc", label: "Bitcoin", sectors: [], industries: ["Bitcoin & crypto (ETFs)"], themes: ["miners"] },
  { key: "market", label: "Whole market, bonds & cash", sectors: [], industries: [], themes: [] },
];

export function groupOf(industry: string | null, sector: string | null): string {
  for (const g of SECTOR_GROUPS) if (industry && g.industries.includes(industry)) return g.key;
  for (const g of SECTOR_GROUPS) if (sector && g.sectors.includes(sector)) return g.key;
  return "market";
}

export const DEFAULT_LINES = ["tech", "health", "fin", "energy", "ind", "btc", "gold"];

/** Chart lines for a picked sector: its own line plus its theme lines. */
export function linesFor(groupKey: string | null): string[] {
  if (!groupKey) return DEFAULT_LINES;
  const g = SECTOR_GROUPS.find((x) => x.key === groupKey);
  return g ? [g.key, ...g.themes] : DEFAULT_LINES;
}

// One row per US trading day (SPY's calendar); Bitcoin and futures are
// carried forward to those days so every line has a value on every row.
export type SectorRow = { date: string } & Record<string, number | string | null>;
