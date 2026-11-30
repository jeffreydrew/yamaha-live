#!/usr/bin/env bash
# Deploy the web player (web/) on main to piano.jeffdrew.me on the Hetzner box.
# Usage: bash scripts/deploy.sh
# Uses jeffdrew.me's server key by default. Override with DEPLOY_KEY / DEPLOY_HOST.
set -euo pipefail
cd "$(dirname "$0")/.."

HOST="${DEPLOY_HOST:-root@138.199.165.175}"
KEY="${DEPLOY_KEY:-../jeffdrew.me/keys/id_ed25519}"
DOMAIN=piano.jeffdrew.me
APP_DIR=/srv/piano
SSH=(ssh -i "$KEY" -o IdentitiesOnly=yes)

branch="$(git branch --show-current)"
if [ "$branch" != "main" ]; then
  echo "✗ Only main deploys (you're on $branch)." >&2
  exit 1
fi
if [ -n "$(git status --porcelain -- web deploy)" ]; then
  echo "✗ Uncommitted changes in web/ or deploy/. Commit first so what's live matches git." >&2
  exit 1
fi

echo "▶ Syncing web/ ($(git rev-parse --short HEAD)) to $HOST:$APP_DIR"
"${SSH[@]}" "$HOST" "mkdir -p $APP_DIR"
rsync -az --delete --chmod=D755,F644 \
  -e "ssh -i $KEY -o IdentitiesOnly=yes" \
  --exclude /serve.py --exclude /preview.bat \
  web/ "$HOST:$APP_DIR/"

echo "▶ nginx site"
# Only install the plain config the first time: certbot adds its TLS lines to the live copy.
"${SSH[@]}" "$HOST" "test -f /etc/nginx/sites-available/$DOMAIN" || \
  rsync -a -e "ssh -i $KEY -o IdentitiesOnly=yes" deploy/nginx.conf "$HOST:/etc/nginx/sites-available/$DOMAIN"
"${SSH[@]}" "$HOST" "ln -sf /etc/nginx/sites-available/$DOMAIN /etc/nginx/sites-enabled/$DOMAIN && nginx -t && systemctl reload nginx"

echo "▶ TLS"
"${SSH[@]}" "$HOST" "grep -q ssl_certificate /etc/nginx/sites-available/$DOMAIN || certbot --nginx -n --redirect -d $DOMAIN"

echo "▶ Health check"
if curl -fsS -o /dev/null "https://$DOMAIN/" && curl -fsS -o /dev/null "https://$DOMAIN/piano.glb"; then
  printf '\033[0;32m✓ DEPLOYED: piano web player (%s) → https://%s\033[0m\n' "$(git rev-parse --short HEAD)" "$DOMAIN"
else
  echo "✗ https://$DOMAIN didn't answer. Check DNS (A record → 138.199.165.175) and nginx." >&2
  exit 1
fi
