-- Public position moves by famous investors, faster than their quarterly 13F
-- (ingest/investor_moves.py): what the press reports from their X posts, letters and
-- fund press releases. One row per (investor, stock, action, day first reported).
create table if not exists investor_moves (
  investor    text not null,
  cik         text,                   -- their 13F filer (Holdings card)
  ticker      text not null,
  action      text not null,          -- new stake | added | trimmed | sold out | short | activist
  announced   date not null,          -- earliest article in the run that reported it
  company     text,
  detail      text,                   -- one line, plain English
  url         text,
  title       text,
  source      text,
  first_seen  timestamptz not null default now(),
  primary key (investor, ticker, action, announced)
);
create index if not exists investor_moves_seen_idx on investor_moves (first_seen desc);
alter table investor_moves enable row level security;
alter table investor_moves add column if not exists cik text;
