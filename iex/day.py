# Checks one day read from IEX's file and saves it as iex/days/YYYY-MM-DD.json.
# usage: python3 day.py YYYYMMDD out.json updated days_dir
# exit 4: IEX's file does not cover the whole trading day, so nothing is saved.
import json, os, sys
day, path, updated, folder = sys.argv[1:5]
iso = '%s-%s-%s' % (day[:4], day[4:6], day[6:])
d = json.load(open(path))
if d.get('error') or not d.get('complete'):
    print('%s: IEX file incomplete (events %r, error %r)' % (iso, d.get('events'), d.get('error')))
    sys.exit(4)
p = {}
for t, v in d['p'].items():
    o, h, l, c, n, vol = v
    if not (0 < l <= min(o, c) and h >= max(o, c) and n >= 1):
        sys.exit('%s: bad numbers for %s: %r' % (iso, t, v))
    p[t] = [o, h, l, c, int(n), int(vol)]
if len(p) < 100:
    sys.exit('%s: only %d companies found' % (iso, len(p)))
out = {
    'day': iso,
    'source': 'Data provided for free by IEX. By accessing or using IEX Historical Data, you agree to the '
              'IEX Historical Data Terms of Use (https://www.iex.io/legal/hist-data-terms).',
    'file_updated': updated,
    'counts': {k: d[k] for k in ('packets', 'messages', 'trades', 'breaks')},
    'columns': ['open', 'high', 'low', 'close', 'priced trades', 'shares'],
    'p': dict(sorted(p.items())),
}
tmp = os.path.join(folder, iso + '.tmp')
with open(tmp, 'w') as f:
    f.write(json.dumps(out, separators=(',', ':')) + '\n')
os.replace(tmp, os.path.join(folder, iso + '.json'))
print('%s: saved %d companies' % (iso, len(p)))
