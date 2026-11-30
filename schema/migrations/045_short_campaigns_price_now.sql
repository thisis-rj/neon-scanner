-- Price now for each short attack (latest Yahoo close, refreshed nightly by
-- ingest/short_campaigns.py), and when we first stored the attack (for the
-- daily report's "fresh only" rule; never changes after insert).
alter table short_campaigns add column if not exists price_now numeric;
alter table short_campaigns add column if not exists price_now_date date;
alter table short_campaigns add column if not exists first_seen timestamptz not null default now();
