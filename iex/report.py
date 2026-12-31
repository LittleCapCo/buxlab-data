# Compares every saved IEX day with the prices the app has for the same day.
# usage: python3 report.py days_dir ../data/data.js > report.md
import glob, json, os, sys
folder, data_path = sys.argv[1:3]
s = open(data_path, encoding='utf-8').read()
ohlc = json.JSONDecoder().raw_decode(s[s.index('window.OHLC=') + 12:])[0]
print('# IEX prices beside the app\'s current prices\n')
print('Data provided for free by IEX. By accessing or using IEX Historical Data, you agree to the '
      '[IEX Historical Data Terms of Use](https://www.iex.io/legal/hist-data-terms).\n')
files = sorted(glob.glob(os.path.join(folder, '*.json')))
print('Days saved: %d (%s to %s)\n' % (len(files), os.path.basename(files[0])[:10], os.path.basename(files[-1])[:10]) if files else 'No days saved yet.\n')
print('| Day | Companies on IEX | Not on IEX | Close within 0.25% | Close within 0.5% | Biggest gap |')
print('|---|---|---|---|---|---|')
for f in reversed(files):
    d = json.load(open(f))
    iso = d['day']
    if iso not in ohlc['d']:
        continue
    i = ohlc['d'].index(iso)
    gaps = sorted(((abs(d['p'][t][3] / q[i][3] - 1) * 100, t) for t, q in ohlc['p'].items() if t in d['p']), reverse=True)
    missing = [t for t in sorted(ohlc['p']) if t not in d['p']]
    print('| %s | %d | %s | %d | %d | %.2f%% %s |' % (iso, len(gaps), ', '.join(missing) or 'none',
          sum(g <= .25 for g, _ in gaps), sum(g <= .5 for g, _ in gaps), gaps[0][0], gaps[0][1]))
