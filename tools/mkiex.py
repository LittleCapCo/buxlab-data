# Builds the app's prices and replay data from the IEX days saved in iex/days.
# usage: python3 mkiex.py iex/days old_prices.js old_data.js prices.js data.js [splits.json] [--rebuild]
#        [--long long.js --shares data/shares.json]   (also writes the long charts, volume and company size)
#        [--auto --attention notes.txt]   (no one is asked about big jumps: clear stock splits are
#        worked out from the prices, and anything unsure is written to notes.txt for a person)
# Prints NOCHANGE, SPLIT CHECK or FAILED the same way mkprices.py does.
# --rebuild also replaces days the app already has with IEX's numbers (used once, at the switch to IEX).
#
# Data provided for free by IEX. By accessing or using IEX Historical Data, you agree to the
# IEX Historical Data Terms of Use (https://www.iex.io/legal/hist-data-terms).
import glob, json, os, sys, datetime as dt
argv = sys.argv[1:]
def option(name):  # takes "--name value" out of the arguments
    if name in argv:
        i = argv.index(name); v = argv[i + 1]; del argv[i:i + 2]; return v
long_path, shares_path, attention_path = option('--long'), option('--shares'), option('--attention')
auto = '--auto' in argv
if auto:
    argv.remove('--auto')
args = [a for a in argv if a != '--rebuild']
rebuild = '--rebuild' in argv
folder, old_prices, old_data, new_prices, new_data = args[:5]
load = lambda path: json.loads(open(path, encoding='utf-8').read().split('=', 1)[1].strip().rstrip(';'))
old, ohlc = load(old_prices), load(old_data)
# a ticker's first day in the game's data: earlier trades under that ticker belong to another company
SINCE = {'SPCX': '2026-06-12', 'JMKE': '2026-07-30', 'ANT': '2026-11-19'}
days, volume = {}, {}
for f in glob.glob(os.path.join(folder, '20??-??-??.json')):
    d = json.load(open(f))
    bars = {t: v for t, v in d['p'].items() if t in old['p'] and d['day'] >= SINCE.get(t, '')}
    if len(bars) >= 130:
        days[d['day']] = bars
        volume[d['day']] = {t: v[5] for t, v in bars.items()}
if not days:
    sys.exit('FAILED no IEX days saved')
date = max(days)
if date <= old['date'] and not rebuild:
    sys.exit('NOCHANGE newest IEX day %s, app date %s' % (date, old['date']))

# replay data: one [open, high, low, close] per company per market day
add = {d for d in days if d > ohlc['d'][0]}
dd = sorted(set(ohlc['d']) | add)
if dd != ohlc['d'] or rebuild:
    p = {t: [] for t in ohlc['p']}
    for t in p:
        for d in dd:
            saved = ohlc['p'][t][ohlc['d'].index(d)] if d in ohlc['d'] else None
            fresh = days.get(d, {}).get(t)
            fresh = fresh[:4] if fresh else None
            # a day already saved is never rewritten, so prices children have seen stay as they were
            q = (fresh or saved) if rebuild else (saved or fresh)
            p[t].append(q or [p[t][-1][3]] * 4)
    dd = dd[-300:]
    p = {t: q[-300:] for t, q in p.items()}
    replay = {"d": dd, "p": p}
else:
    replay = None
# IEX handles about 1 share in 23 traded in these companies, so its count is scaled up to
# an estimate of the whole market's volume and rounded to two figures
IEX_PART = 23
def estimate(v):
    v *= IEX_PART
    m = 10 ** max(0, len(str(int(v))) - 2)
    return int(round(v / m) * m)
def long_charts(splits):
    """per company: the last close of each week, estimated volume for recent days, and size in $ billions"""
    shares = json.load(open(shares_path))['shares'] if shares_path else {}
    all_days, first, out = sorted(days), min(days), {}
    for t in old['p']:
        week = {}
        for d in all_days:
            if t in days[d]:
                y, w, _ = dt.date.fromisoformat(d).isocalendar()
                week[(y, w)] = [d, days[d][t][3]]
        w = sorted(week.values())
        if not w:
            continue
        for k, d, f in splits:  # closes from before a split, in today's shares
            if k == t:
                pre, post = [x for x in w if x[0] < d], [x for x in w if x[0] >= d]
                if pre and post and abs(pre[-1][1] / post[0][1] / f - 1) < .15:
                    w = [[x[0], round(x[1] / f, 4)] if x[0] < d else x for x in w]
        row = {'w': w, 'v': {d: estimate(volume[d][t]) for d in all_days[-30:] if t in volume[d]}}
        n = shares.get(t)
        if n:
            count = n['n']
            for k, d, f in splits:
                if k == t and d > n['asOf']:
                    count *= f
            row['c'] = round(count * w[-1][1] / 1e9, 3)
        if SINCE.get(t, '') > first:
            row['since'] = SINCE[t]
        out[t] = row
    return out
def write_replay(splits=None):  # nothing is written until every check below has passed
    if replay:
        open(new_data, 'w').write('window.OHLC=' + json.dumps(replay, separators=(',', ':')) + ';\n')
    print('replay data through %s' % replay['d'][-1] if replay else 'replay data unchanged')
    if long_path:
        open(long_path, 'w').write('window.LONG=' + json.dumps(long_charts(old.get('splits', []) if splits is None else splits), separators=(',', ':')) + ';\n')
        print('long charts written')
if date <= old['date']:
    write_replay()
    if rebuild and old.get('src') != 'iex':
        # the charts now come from IEX even though today's numbers are unchanged, so the prices file says so too
        open(new_prices, 'w').write('window.PRICES=' + json.dumps({"src": "iex", **old}, separators=(',', ':')) + ';\n')
        print('prices marked as IEX data')
    sys.exit(0)

# today's numbers: the newest day's close, and the close before it
before = max((d for d in days if d < date), default='')
p, prev = {}, {}
for t in old['p']:
    if t in days[date]:
        p[t] = days[date][t][3]
    if before >= old['date'] and t in days.get(before, {}):
        prev[t] = days[before][t][3]
    elif before <= old['date']:
        prev[t] = old['p'][t]
# stock splits: confirmed ones come in as [["TICKER","YYYY-MM-DD",new shares per old share]]
checked = json.load(open(args[5])) if len(args) > 5 else None
splits = old.get('splits', [])
jumps = ['%s %s -> %s' % (t, old['p'][t], p[t]) for t in old['p'] if t in p and abs(p[t] / old['p'][t] - 1) > .17]
if jumps and checked is None and not auto:
    sys.exit('SPLIT CHECK ' + '; '.join(jumps))
near = lambda a, b: abs((dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days) < 20
notes = []
if auto:
    # A split shows as an overnight gap that matches a ratio companies use, on a day when about the
    # usual amount of money changed hands (a real crash or surge comes with a burst of trading).
    RATIOS = [2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 25, 30, 40, 50]
    RATIOS += [1 / x for x in (2, 3, 4, 5, 8, 10, 15, 20, 25, 30, 40, 50)]
    known = old.get('splits', []) + (checked or [])
    found, seq = [], sorted(days)
    for i in range(1, len(seq)):
        d0, d1 = seq[i - 1], seq[i]
        if d1 <= old['date']:
            continue
        for t in old['p']:
            if t not in days[d0] or t not in days[d1]:
                continue
            gap = days[d0][t][3] / days[d1][t][0]  # yesterday's close over today's open
            if 0.77 < gap < 1.3 or any(k[0] == t and near(k[1], d1) for k in known):
                continue
            match = [x for x in RATIOS if abs(gap / x - 1) < .04]
            usual = sorted(volume[d][t] * days[d][t][3] for d in seq[max(0, i - 20):i] if t in days[d])
            calm = len(usual) >= 5 and volume[d1][t] * days[d1][t][3] <= 3 * usual[len(usual) // 2]
            move = '%s opened %+.0f%% from the last close on %s' % (t, (1 / gap - 1) * 100, d1)
            if match and calm:
                x = round(match[0], 6)
                found.append([t, d1, x])
                notes.append('%s. Trading was calm, so this was treated as a stock split (%s). If it was a real move, say so in data/splits-confirmed.json.'
                             % (move, '%d-for-1' % x if x > 1 else '1-for-%d' % round(1 / x)))
            else:
                notes.append('%s. This was treated as a real move. If it was a stock split, add it to data/splits-confirmed.json within a week.' % move)
    checked = (checked or []) + found
new = [x for x in (checked or []) if x[0] in old['p'] and x[1] <= date and not any(y[0] == x[0] and near(y[1], x[1]) for y in splits)]
splits = splits + new
factor = {x[0]: x[2] for x in new}
kept = []
for t in old['p']:
    f = factor.get(t)
    if f and t in p and t in prev and abs(prev[t] / p[t] / f - 1) < .2:
        prev[t] = round(prev[t] / f, 4)
    ok = t in p and t in prev and (bool(f) or auto or abs(p[t] / prev[t] - 1) <= .35)
    if not ok:
        kept.append(t); p[t] = old['p'][t]; prev[t] = old['prev'][t]
if len(kept) > 12:
    sys.exit('FAILED too many bad tickers: ' + ', '.join(kept))
notes += ['%s has no fresh price for %s, so its last price stays.' % (t, date) for t in kept]

# the closes of the 45 days before the newest one, for the small charts
start = (dt.date.fromisoformat(date) - dt.timedelta(45)).isoformat()
oh = old['hist']
hd = sorted({d for d in list(days) + oh['d'] if start <= d < date})
hist = {}
for t in old['p']:
    h = []
    for d in hd:
        v = days.get(d, {}).get(t)
        saved = oh['p'].get(t, [None] * len(oh['d']))[oh['d'].index(d)] if d in oh['d'] else None
        h.append((v[3] if v else saved) if rebuild else (saved or (v[3] if v else None)))
    if any(h):
        hist[t] = h
# IEX's numbers are as traded, so closes from before a split are brought in line with today's shares
for t, d, f in splits:
    h = hist.get(t)
    if not h:
        continue
    pre = [v for v, x in zip(h, hd) if v and x < d]
    post = [v for v, x in zip(h, hd) if v and x >= d] + [p.get(t)]
    if pre and post[0] and abs(pre[-1] / post[0] / f - 1) < .15:
        hist[t] = [round(v / f, 4) if v and x < d else v for v, x in zip(h, hd)]
write_replay(splits)
if attention_path:
    open(attention_path, 'w').write(''.join(n + '\n' for n in notes))
print('kept old numbers for:', kept)
if new:
    print('splits added:', new)
# "src" tells the app these prices were built from IEX data, which is what makes it show the IEX credit
open(new_prices, 'w').write('window.PRICES=' + json.dumps({"src": "iex", "date": date, "prev": prev, "p": p, "hist": {"d": hd, "p": hist}, "splits": splits}, separators=(',', ':')) + ';\n')
print(date, len(p), len(prev), len(hist), len(hd))
