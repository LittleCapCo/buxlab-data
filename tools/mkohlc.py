# usage: python3 mkohlc.py sheet.csv old_data.js data.js
import csv,json,sys,datetime as dt
rows=list(csv.reader(open(sys.argv[1],encoding='utf-8-sig')))
old=json.loads(open(sys.argv[2]).read().split('=',1)[1].strip().rstrip(';'))
new={}
for r in rows[1:]:
    v=[c for c in r[7:] if c!='']
    for i in range(0,len(v)-5,6):
        try:
            day=dt.datetime.strptime(v[i].split()[0],'%m/%d/%Y').date().isoformat()
            o,h,l,c=[float(x.replace(',','')) for x in v[i+1:i+5]]
        except ValueError: continue
        if o>0 and l<=min(o,c) and h>=max(o,c): new.setdefault(day,{})[r[0]]=[o,h,l,c]
good=[d for d in new if len(new[d])>=130]
days=sorted(set(old['d'])|{d for d in good if d>old['d'][0]})
if days==old['d']: sys.exit('NOCHANGE latest day %s'%old['d'][-1])
p={t:[] for t in old['p']}
for t in p:
    for d in days:
        # a day already saved is never rewritten, so prices children have seen stay as they were
        q=old['p'][t][old['d'].index(d)] if d in old['d'] else new.get(d,{}).get(t) or [p[t][-1][3]]*4
        p[t].append(q)
days=days[-300:]; p={t:q[-300:] for t,q in p.items()}
open(sys.argv[3],'w').write('window.OHLC='+json.dumps({"d":days,"p":p},separators=(',',':'))+';\n')
print('latest day',days[-1])
