#!/usr/bin/env bash
# Saves each new day of IEX prices for BuxLab's companies in iex/days.
# IEX keeps about six weeks of files. Looks at the last 7 days and at any dates
# listed in iex/backfill.txt, skips
# days already saved, and stops starting new days after MINUTES (default 300).
# With GH_TOKEN set, each saved day is committed and pushed straight away.
# The reading of IEX's file never sees the token.
#
# Data provided for free by IEX. By accessing or using IEX Historical Data, you
# agree to the IEX Historical Data Terms of Use (https://www.iex.io/legal/hist-data-terms).
set -uo pipefail
cd "$(dirname "$0")/.."
began=$(date +%s)
# what this run did is kept in iex/last-run.txt beside the days it saved
exec > >(tee /tmp/buxlab-iex.log) 2>&1
echo "run started $(date -u +%Y-%m-%dT%H:%MZ)"
limit=$(( ${MINUTES:-300} * 60 ))
(cd iex && go test ./... && go build -o /tmp/buxlab-iex .) || exit 1
python3 -I -c 'import json;s=open("data/prices.js").read();print("\n".join(sorted(json.JSONDecoder().raw_decode(s[s.index("window.PRICES=")+14:])[0]["p"])))' > /tmp/symbols.txt || exit 1
[ "$(wc -l < /tmp/symbols.txt)" -ge 100 ] || { echo "company list looks wrong"; exit 1; }
# git keeps no empty folders, so the days folder is made here if every saved day has been cleared
mkdir -p iex/days
touch iex/incomplete.txt iex/failed.txt

save() { # save MESSAGE: commit what changed under iex/ and push it
  [ -n "${GH_TOKEN:-}" ] || return 0
  tail -c 20000 /tmp/buxlab-iex.log > iex/last-run.txt
  local f list="iex/days iex/incomplete.txt iex/failed.txt iex/report.md iex/last-run.txt iex/attention.txt"
  [ -f iex/live.txt ] && list="$list data/prices.js data/data.js data/long.js lab.json"
  # one at a time, and only files that exist: git adds nothing at all if any one name in a list is missing
  for f in $list; do
    [ -e "$f" ] || continue
    git add "$f" || { echo "could not stage $f"; return 1; }
  done
  git diff --cached --quiet && return 0
  git commit -qm "$1" || return 1
  local remote="https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}"
  for i in 1 2 3 4 5; do
    git pull -q --rebase "$remote" main && git push -q "$remote" HEAD:main && return 0
    sleep 10
  done
  echo "could not push"; return 1
}

one() { # one YYYYMMDD: 0 saved, 3 nothing to read, 4 incomplete file, 5 download failed, 1 other failure
  local d="$1" link="" code updated object
  object="data%2Ffeeds%2F$d%2F${d}_IEXTP1_TOPS1.6.pcap.gz"
  # IEX's own list of files comes first; when it refuses, the same file is read
  # from IEX's public storage under its fixed name.
  code=$(curl -s --max-time 60 --max-filesize 1000000 -o /tmp/index.json -w '%{http_code}' "https://iextrading.com/api/1.0/hist?date=$d") || code=failed
  if [ "$code" = 200 ]; then
    link=$(jq -r '[.[] | select(.feed=="TOPS" and .version=="1.6")][0].link // empty' /tmp/index.json 2>/dev/null)
  fi
  code=$(curl -s --max-time 60 --max-filesize 100000 -o /tmp/meta.json -w '%{http_code}' "https://www.googleapis.com/storage/v1/b/iex/o/$object") || code=failed
  if [ "$code" = 401 ] || [ "$code" = 404 ]; then echo "$d: no IEX file (not a trading day, or not posted yet)"; return 3; fi
  [ "$code" = 200 ] || { echo "$d: IEX storage answered $code"; return 1; }
  updated=$(jq -r '.updated // empty' /tmp/meta.json)
  [[ "$updated" =~ ^[0-9TZ:.-]{10,40}$ ]] || { echo "$d: no file date"; return 1; }
  if grep -qx "$d $updated" iex/incomplete.txt; then echo "$d: still the incomplete file, not read again"; return 3; fi
  # a file that failed three times is left alone until IEX replaces it
  if [ "$(grep -cx "$d $updated" iex/failed.txt)" -ge 3 ]; then echo "$d: failed three times, not read again"; return 3; fi
  [ -n "$link" ] || link="https://www.googleapis.com/download/storage/v1/b/iex/o/$object?alt=media"
  case "$link" in
    https://www.googleapis.com/download/storage/v1/b/iex/o/data%2Ffeeds%2F*) ;;
    *) echo "$d: unexpected download address"; return 1 ;;
  esac
  local start; start=$(date +%s)
  env -u GH_TOKEN bash -c 'set -o pipefail; curl -sSf "$0" | gzip -dc | /tmp/buxlab-iex /tmp/symbols.txt > /tmp/out.json' "$link"
  local rc=$?
  echo "$d: read in $(( $(date +%s) - start )) seconds (exit $rc, $(jq -r .size /tmp/meta.json) bytes)"
  if [ $rc -ne 0 ]; then echo "$d $updated" >> iex/failed.txt; return 5; fi
  env -u GH_TOKEN python3 -I iex/day.py "$d" /tmp/out.json "$updated" iex/days
  rc=$?
  if [ $rc = 4 ]; then echo "$d $updated" >> iex/incomplete.txt; return 4; fi
  return $rc
}

days=$( { for back in 7 6 5 4 3 2 1 0; do date -u -d "$back days ago" +%Y%m%d; done; grep -oE '^20[0-9]{6}$' iex/backfill.txt 2>/dev/null; } | sort -u )
failed=0
for d in $days; do
  [ "$(date -u -d "$d" +%u)" -ge 6 ] && continue
  [ -f "iex/days/${d:0:4}-${d:4:2}-${d:6:2}.json" ] && continue
  if [ $(( $(date +%s) - began )) -gt $limit ]; then echo "time is up; the rest waits for the next run"; break; fi
  one "$d"; rc=$?
  if [ $rc = 0 ] || [ $rc = 4 ] || [ $rc = 5 ]; then
    python3 -I iex/report.py iex/days data/data.js > iex/report.md || true
    save "IEX prices for $d" || failed=1
  fi
  if [ $rc != 0 ] && [ $rc != 3 ]; then failed=1; fi
done

tell() { # tell TEXT: note it in iex/attention.txt and open an issue on GitHub, so the owner gets an email
  echo "$(date -u +%Y-%m-%d) $1" >> iex/attention.txt
  [ -n "${GH_TOKEN:-}" ] || return 0
  curl -sS -m 30 -o /dev/null -X POST -H "Authorization: Bearer $GH_TOKEN" -H "Accept: application/vnd.github+json" \
    "https://api.github.com/repos/${GITHUB_REPOSITORY}/issues" \
    -d "$(jq -n --arg t "BuxLab prices: please check" --arg b "$1" '{title:$t,body:$b}')" || true
}

build() { # once iex/live.txt exists, the app's prices, charts and lab.json are built here from the saved days
  [ -f iex/live.txt ] || return 0
  local tmp out rc
  tmp=$(mktemp -d)
  [ -f data/splits-confirmed.json ] || echo '[]' > data/splits-confirmed.json
  out=$(env -u GH_TOKEN python3 -I tools/mkiex.py iex/days data/prices.js data/data.js "$tmp/prices.js" "$tmp/data.js" data/splits-confirmed.json \
        --auto --attention "$tmp/notes.txt" --long "$tmp/long.js" --shares data/shares.json 2>&1); rc=$?
  echo "$out"
  case "$out" in
    NOCHANGE*) ;;
    *) [ $rc = 0 ] || { tell "The daily price build failed: $(echo "$out" | tail -1 | head -c 300)"; return 1; }
       for f in prices.js data.js long.js; do [ -s "$tmp/$f" ] && cp "$tmp/$f" "data/$f"; done
       while IFS= read -r line; do [ -n "$line" ] && tell "$line"; done < "$tmp/notes.txt" ;;
  esac
  # lab.json is rebuilt every time, so newly approved news stories reach the app too
  env -u GH_TOKEN python3 -I publish.py data/prices.js data/data.js data/news.js "$tmp/lab.json" data/long.js || { tell "lab.json could not be built."; return 1; }
  cmp -s "$tmp/lab.json" lab.json || cp "$tmp/lab.json" lab.json
  save "BuxLab data"
}
build || failed=1
# a day that was read must end up in the repository; if one is still only on this machine, say so and fail
if [ -n "${GH_TOKEN:-}" ] && [ -n "$(git status --porcelain -- iex/days)" ]; then echo "days were read but not saved to the repository"; failed=1; fi
[ $failed = 0 ] || save "IEX run had a problem"
exit $failed
