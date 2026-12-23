#!/usr/bin/env bash
#
# One-time setup, run as root ON THE SERVER: a limited account for uploads, so
# that updating this site never needs root.
#
# From the project root on the PC:
#   ssh root@89.167.25.74 'bash -s' -- "'$(cat ~/.ssh/id_ed25519.pub)'" < deploy/setup_upload_account.sh
#
# What the account can do:
#  - transfer files (SFTP) into /srv/food-housing-share, which it owns.
# What it cannot do:
#  - open a shell, run commands or forward ports ("restrict" and the forced
#    internal-sftp command);
#  - change its own SSH settings (they belong to root and live outside the
#    website folder);
#  - write to the other sites, Caddy's configuration or anything else of root's.
#
# The SSH server's configuration is not touched. Safe to run again.
#
# Undo: chown -R root:root /srv/food-housing-share; userdel food-housing;
#       rm -r /var/lib/food-housing

set -euo pipefail

ACCOUNT=food-housing
ACCOUNT_HOME=/var/lib/food-housing
SITE=/srv/food-housing-share
KEY="${1:-}"

case "$KEY" in
  "ssh-ed25519 "*) ;;
  *) echo "usage: setup_upload_account.sh 'ssh-ed25519 AAAA... comment'" >&2; exit 2 ;;
esac
if [ ! -d "$SITE" ]; then
  echo "$SITE does not exist, stopping (nothing changed)" >&2
  exit 1
fi

if id "$ACCOUNT" > /dev/null 2>&1; then
  if [ "$(getent passwd "$ACCOUNT" | cut -d: -f6)" != "$ACCOUNT_HOME" ]; then
    echo "a different account called $ACCOUNT exists, stopping (nothing changed)" >&2
    exit 1
  fi
else
  useradd --system --user-group --no-create-home --home-dir "$ACCOUNT_HOME" \
    --shell /usr/sbin/nologin "$ACCOUNT"
fi

# Owned by root: the account can read its SSH key file but not change it.
install -d -o root -g root -m 755 "$ACCOUNT_HOME" "$ACCOUNT_HOME/.ssh"
printf 'restrict,command="internal-sftp -d %s" %s\n' "$SITE" "$KEY" > "$ACCOUNT_HOME/.ssh/authorized_keys"
chmod 644 "$ACCOUNT_HOME/.ssh/authorized_keys"

# Caddy only needs to read the files, and they are readable by everyone.
chown -R "$ACCOUNT:$ACCOUNT" "$SITE"

echo "ready: $ACCOUNT can upload to $SITE"
