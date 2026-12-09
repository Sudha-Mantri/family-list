#!/bin/sh
# Put this code on the website (smantri.pythonanywhere.com) and reload it.
#   ./deploy.sh          code only (website keeps its own data)
#   ./deploy.sh --db     code AND replace the website's data with data/family.db
# Needs your PythonAnywhere API token in ~/.pa_token (never in this folder).
set -e
cd "$(dirname "$0")"
T=$(cat ~/.pa_token)
B=https://www.pythonanywhere.com/api/v0/user/smantri
P=home/smantri/family-list

for f in $(git ls-files); do
  curl -sf -o /dev/null -H "Authorization: Token $T" -F "content=@$f" "$B/files/path/$P/$f" && echo "up  $f"
done

if [ "$1" = "--db" ]; then
  sqlite3 data/family.db "PRAGMA wal_checkpoint(TRUNCATE);" >/dev/null
  curl -sf -o /dev/null -H "Authorization: Token $T" -F "content=@data/family.db" "$B/files/path/$P/data/family.db"
  for x in family.db-wal family.db-shm; do
    curl -s -o /dev/null -X DELETE -H "Authorization: Token $T" "$B/files/path/$P/data/$x"
  done
  echo "up  data/family.db"
fi

curl -sf -o /dev/null -X POST -H "Authorization: Token $T" "$B/webapps/smantri.pythonanywhere.com/reload/"
echo "Reloaded: https://smantri.pythonanywhere.com"
