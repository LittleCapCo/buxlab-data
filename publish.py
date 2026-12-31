# Turns the app's three data files into one plain-data file, lab.json.
# usage: python3 publish.py prices.js data.js news.js lab.json [long.js]
import json,re,sys
def load(path,name):
    s=open(path,encoding='utf-8').read()
    m=re.search(r'window\.%s\s*='%name,s)
    return json.JSONDecoder().raw_decode(s[m.end():].lstrip())[0]
d={'v':1,'prices':load(sys.argv[1],'PRICES'),'ohlc':load(sys.argv[2],'OHLC'),'news':load(sys.argv[3],'NEWS')}
assert len(d['prices']['p'])>=130 and len(d['ohlc']['d'])>0, 'data looks incomplete'
if len(sys.argv)>5:
    d['long']=load(sys.argv[5],'LONG')
    assert len(d['long'])>=130, 'long charts look incomplete'
for n in d['news']:
    for v in n.values():
        assert not (isinstance(v,str) and re.search(r'[<>]|&#|https?:|www\.',v)), 'unsafe text in a story'
open(sys.argv[4],'w').write(json.dumps(d,separators=(',',':'),ensure_ascii=False))
print('lab.json: prices',d['prices']['date'],'charts',d['ohlc']['d'][-1],'stories',len(d['news']))
