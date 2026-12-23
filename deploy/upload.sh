#!/usr/bin/env bash
#
# Upload the files in site/ that differ from the live site, as the limited
# "food-housing" account (deploy/setup_upload_account.sh), not as root.
#
# From the project root, in Git Bash, after the browser tests pass:
#   bash deploy/upload.sh --check   # only list what differs
#   bash deploy/upload.sh           # upload it
#
# The account cannot run commands on the server, so checksums are compared
# over HTTPS: what counts is what a visitor receives.
#
# 1. Changed files are uploaded under a temporary name (<file>.new).
# 2. Each one is downloaded again and compared with the local file.
# 3. Only if all match are they renamed into place, index.html last, so the
#    live page never points to a file that is not there yet.
#
# Files deleted from site/ are NOT deleted on the server.

set -euo pipefail
cd "$(dirname "$0")/.."

SERVER=food-housing@89.167.25.74
URL=https://food-housing-spending-share.oganbayril.com

local_sum() { sha256sum < "site/$1" | cut -d' ' -f1; }

# Checksum of what the site serves, or "missing". -L: Caddy redirects
# /index.html to /.
live_sum() {
  local copy sum
  copy="$(mktemp)"
  if curl -sfL --compressed --max-time 60 -o "$copy" "$URL/$1"; then
    sum="$(sha256sum < "$copy" | cut -d' ' -f1)"
  else
    sum=missing
  fi
  rm -f "$copy"
  echo "$sum"
}

# If the site cannot be reached at all, every file would look "missing".
curl -sf --max-time 60 -o /dev/null "$URL/" || { echo "cannot reach $URL, stopping"; exit 1; }

# Every file in site/, index.html last.
files="$(cd site && find . -type f ! -path ./index.html | sed 's|^\./||' | LC_ALL=C sort) index.html"

changed=""
for file in $files; do
  if [ "$(local_sum "$file")" != "$(live_sum "$file")" ]; then
    echo "differs: $file"
    changed="$changed $file"
  fi
done
if [ -z "$changed" ]; then
  echo "the live site already matches site/"
  exit 0
fi
if [ "${1:-}" = "--check" ]; then
  exit 0
fi

# 1. Upload under temporary names. A leading "-" means "ignore an error": the
#    folder usually exists already.
{
  for file in $changed; do
    case "$file" in */*) echo "-mkdir $(dirname "$file")" ;; esac
    echo "put site/$file $file.new"
    echo "chmod 644 $file.new"
  done
} | sftp -q -b - "$SERVER" > /dev/null

# 2. Compare before anything goes live.
for file in $changed; do
  if [ "$(local_sum "$file")" != "$(live_sum "$file.new")" ]; then
    echo "MISMATCH: $file.new, stopping. The live files are unchanged."
    for name in $changed; do echo "-rm $name.new"; done | sftp -q -b - "$SERVER" > /dev/null
    exit 1
  fi
done

# 3. Swap them in, in order (index.html is last).
for file in $changed; do
  echo "rename $file.new $file"
done | sftp -q -b - "$SERVER" > /dev/null

for file in $files; do
  if [ "$(local_sum "$file")" != "$(live_sum "$file")" ]; then
    echo "MISMATCH after the upload: $file"
    exit 1
  fi
done
echo "uploaded:$changed"
echo "every file on the live site matches site/"
