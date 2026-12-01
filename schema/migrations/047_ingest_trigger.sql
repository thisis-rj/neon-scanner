-- Start the nightly data job (daily-ingest.yml) at 22:00 UTC Mon-Fri = 3:30 AM IST from
-- Supabase's scheduler, like the WhatsApp report (046): GitHub's own schedule started it
-- 4-7 hours late every day (so the 6:30 PM report saw stale insider trades).
-- Mondays pass run_type=monday (adds the weekly N-PORT refresh).
create or replace function public.trigger_workflow(workflow text, inputs jsonb default '{}'::jsonb) returns bigint
language plpgsql security definer set search_path = public, extensions, vault as $$
declare tok text; req bigint;
begin
  select decrypted_secret into tok from vault.decrypted_secrets where name = 'gh_dispatch_token';
  if tok is null then raise exception 'gh_dispatch_token missing from vault'; end if;
  select net.http_post(
    url := 'https://api.github.com/repos/thisis-rj/neon-scanner/actions/workflows/' || workflow || '/dispatches',
    headers := jsonb_build_object('Authorization', 'Bearer ' || tok, 'Accept', 'application/vnd.github+json',
                                  'User-Agent', 'neon-scanner-cron', 'X-GitHub-Api-Version', '2022-11-28'),
    body := jsonb_build_object('ref', 'main', 'inputs', inputs)
  ) into req;
  return req;
end $$;
revoke all on function public.trigger_workflow(text, jsonb) from public, anon, authenticated;

select cron.unschedule(jobname) from cron.job where jobname in ('daily-ingest', 'daily-ingest-monday');
select cron.schedule('daily-ingest-monday', '0 22 * * 1', $$select public.trigger_workflow('daily-ingest.yml', '{"run_type":"monday"}')$$);
select cron.schedule('daily-ingest', '0 22 * * 2-5', $$select public.trigger_workflow('daily-ingest.yml', '{"run_type":"daily"}')$$);
