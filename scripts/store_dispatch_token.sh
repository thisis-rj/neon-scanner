#!/bin/zsh
# Lets Supabase's scheduler start the daily report (migration 046): copies the GitHub
# login already on this Mac (thisis-rj, via the gh CLI) into Supabase Vault as
# 'gh_dispatch_token'. The token is never printed or written to disk.
set -e
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a
REF=$(echo "$SUPABASE_URL" | sed -E 's#https://([^.]+)\..*#\1#')
TOKEN="$(gh auth token --hostname github.com --user thisis-rj)" python3 - <<'PY' | curl -sf -X POST \
  "https://api.supabase.com/v1/projects/$REF/database/query" \
  -H "Authorization: Bearer $SUPABASE_PAT" -H "Content-Type: application/json" --data @- >/dev/null
import json, os
t = os.environ["TOKEN"].strip()
assert t and "'" not in t
q = ("select vault.update_secret(id, '%s') from vault.secrets where name = 'gh_dispatch_token'; "
     "select vault.create_secret('%s', 'gh_dispatch_token') where not exists "
     "(select 1 from vault.secrets where name = 'gh_dispatch_token');") % (t, t)
print(json.dumps({"query": q}))
PY
echo "Saved to Supabase Vault. Tell Claude: done."
