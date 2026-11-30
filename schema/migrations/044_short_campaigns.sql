-- One row per short attack: which short seller went public against which stock,
-- and when. Built by ingest/short_campaigns.py from short_seller_news (press is
-- only used to DETECT the attack; the announced date is the earliest article
-- naming that firm + company). US short positions are not disclosed by law, so
-- the public announcement date is the earliest knowable date.
-- Also: EU short-register positions (AFM, Netherlands) for held EU stocks.
create table if not exists short_campaigns (
  ticker            text not null,
  firm              text not null,
  announced         date not null,
  company           text,
  first_url         text,
  first_title       text,
  first_source      text,
  price_announced   numeric,   -- close on the announced day (Yahoo)
  updated_at        timestamptz not null default now(),
  primary key (ticker, firm)
);
create index if not exists short_campaigns_announced_idx on short_campaigns (announced desc);
alter table short_campaigns enable row level security;

create table if not exists eu_short_positions (
  holder     text not null,
  issuer     text not null,
  isin       text not null,
  net_short  numeric not null,   -- % of issued shares
  position_date date not null,
  regulator  text not null default 'AFM',
  fetched_at timestamptz not null default now(),
  primary key (holder, isin, position_date)
);
alter table eu_short_positions enable row level security;
