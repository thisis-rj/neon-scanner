-- Start the daily WhatsApp report at 6:10 PM IST (12:40 UTC; the job waits to send at 6:30 sharp), Mon-Fri, from Supabase's
-- own scheduler: pg_cron calls GitHub's "run workflow" API, so the job starts within
-- seconds (GitHub's built-in schedule has started it up to 14 hours late).
-- The GitHub token lives in Supabase Vault as 'gh_dispatch_token' (the gh CLI login of
-- thisis-rj, repo scope), stored by scripts/store_dispatch_token.sh.
create extension if not exists pg_cron;
create extension if not exists pg_net;

create or replace function public.trigger_daily_report() returns bigint
language plpgsql security definer set search_path = public, extensions, vault as $$
declare tok text; req bigint;
begin
  select decrypted_secret into tok from vault.decrypted_secrets where name = 'gh_dispatch_token';
  if tok is null then raise exception 'gh_dispatch_token missing from vault'; end if;
  select net.http_post(
    url := 'https://api.github.com/repos/thisis-rj/neon-scanner/actions/workflows/daily-report.yml/dispatches',
    headers := jsonb_build_object('Authorization', 'Bearer ' || tok, 'Accept', 'application/vnd.github+json',
                                  'User-Agent', 'neon-scanner-cron', 'X-GitHub-Api-Version', '2022-11-28'),
    body := jsonb_build_object('ref', 'main', 'inputs', jsonb_build_object('send', 'true'))
  ) into req;
  return req;
end $$;
revoke all on function public.trigger_daily_report() from public, anon, authenticated;

select cron.unschedule('daily-report') where exists (select 1 from cron.job where jobname = 'daily-report');
select cron.schedule('daily-report', '40 12 * * 1-5', $$select public.trigger_daily_report()$$);
