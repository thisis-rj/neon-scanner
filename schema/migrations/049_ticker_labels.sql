-- Industry / sector for holdings that the tickers table has no Yahoo industry for
-- (ETFs, and companies outside our ticker universe), so /funds has no "Unclassified".
-- Built by ingest/ticker_labels.py from Yahoo: companies -> Yahoo industry + sector;
-- ETFs -> a group from Yahoo's fund category (sector ETFs count toward their sector:
-- "Technology (via ETFs)"; broad ones: whole US market, international, bonds,
-- cash & T-bills, gold & commodities, bitcoin & crypto, strategy & income, leveraged).
create table if not exists ticker_labels (
  ticker          text primary key,
  kind            text,           -- 'etf' | 'company' | null (Yahoo has nothing)
  industry        text,
  sector          text,
  yahoo_category  text,           -- ETFs: Yahoo's fund category, as given
  name            text,
  checked_at      timestamptz not null default now()
);
alter table ticker_labels enable row level security;
