# Each company's share count, for the app's estimated market cap (shares x price).
# Reads the SEC's free company data (data.sec.gov), which is public information.
# usage: python3 secshares.py data/prices.js tools/shares-reviewed.json data/shares.json [saved_facts.json]
# The SEC asks automated readers to say who they are; this names LittleCapCo.
import gzip, json, os, sys, time, urllib.request
prices_path, reviewed_path, out_path = sys.argv[1:4]
saved = sys.argv[4] if len(sys.argv) > 4 else None
UA = {'User-Agent': 'LittleCapCo support@lilcapco.com', 'Accept-Encoding': 'gzip'}
TAGS = [('dei', 'EntityCommonStockSharesOutstanding'), ('us-gaap', 'WeightedAverageNumberOfSharesOutstandingBasic'),
        ('us-gaap', 'CommonStockSharesOutstanding'), ('ifrs-full', 'NumberOfSharesOutstanding'),
        ('ifrs-full', 'WeightedAverageShares'), ('us-gaap', 'WeightedAverageNumberOfDilutedSharesOutstanding')]

def get(url):
    err = ''
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                b = r.read()
                return json.loads(gzip.decompress(b) if r.headers.get('Content-Encoding') == 'gzip' else b)
        except Exception as e:
            err = '%s' % e
            if '404' in err:
                return None
            time.sleep(2)
    raise SystemExit('SEC did not answer: ' + err)

def latest(tickers):
    """the newest figure for each tag, per ticker: {ticker: {tag: [value, period end]}}"""
    if saved:
        raw = json.load(open(saved))
        return {t: {tag: [raw[t][tag][-1]['val'], raw[t][tag][-1]['end']] for _, tag in TAGS if tag in raw.get(t, {})} for t in tickers}
    listing = get('https://www.sec.gov/files/company_tickers.json')
    cik = {v['ticker']: v['cik_str'] for v in listing.values()}
    out = {}
    for t in tickers:
        out[t] = {}
        if t not in cik:
            continue
        time.sleep(0.25)
        f = get('https://data.sec.gov/api/xbrl/companyfacts/CIK%010d.json' % cik[t]) or {}
        for ns, tag in TAGS:
            units = f.get('facts', {}).get(ns, {}).get(tag, {}).get('units', {})
            vals = sorted((v.get('end', ''), v.get('filed', ''), v['val']) for lst in units.values() for v in lst if v.get('val'))
            if vals:
                out[t][tag] = [vals[-1][2], vals[-1][0]]
    return out

def pick(c):
    """the newest count; when a diluted count from the same or a later period is much bigger (a company
    with a second kind of share), that fuller count is used"""
    best = None
    for _, tag in TAGS[:5]:
        if tag in c and c[tag][0] >= 1e6 and (best is None or c[tag][1] > best[1]):
            best = [c[tag][0], c[tag][1], tag]
    d = c.get(TAGS[5][1])
    if d and d[0] >= 1e6 and (best is None or d[1] >= best[1] and d[0] > best[0] * 1.15):
        best = [d[0], d[1], TAGS[5][1]]
    return best

s = open(prices_path).read()
tickers = sorted(json.JSONDecoder().raw_decode(s[s.index('window.PRICES=') + 14:])[0]['p'])
reviewed = {k: v for k, v in json.load(open(reviewed_path)).items() if k != 'note'}
old = json.load(open(out_path))['shares'] if os.path.exists(out_path) else {}
facts = latest(tickers)
shares, notes = {}, []
for t in tickers:
    auto, hand, before = pick(facts.get(t, {})), reviewed.get(t), old.get(t)
    if hand and not (auto and auto[1] > hand['asOf']):
        new = {'n': hand['n'], 'asOf': hand['asOf'], 'how': 'checked by hand'}
    elif auto and auto[1] >= '2025-06':
        new = {'n': auto[0], 'asOf': auto[1], 'how': auto[2]}
    else:
        new = None
    # a count that is missing, or jumps more than 40%, is not trusted: the last good one stays
    if before and (new is None or not 0.6 < new['n'] / before['n'] < 1.4):
        notes.append('%s: kept %s; the SEC data now gives %s' % (t, before['n'], new['n'] if new else 'nothing usable'))
        new = before
    if new:
        shares[t] = new
    else:
        notes.append('%s: no share count' % t)
json.dump({'source': 'Share counts from company filings with the U.S. Securities and Exchange Commission (data.sec.gov).',
           'notes': notes, 'shares': shares}, open(out_path, 'w'), indent=0, sort_keys=True)
print(len(shares), 'companies;', len(notes), 'notes')
for n in notes:
    print(' ', n)
