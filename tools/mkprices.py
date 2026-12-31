# usage: python3 mkprices.py sheet.csv old_prices.js prices.js [splits.json]
import csv,json,re,sys,datetime as dt
rows=list(csv.reader(open(sys.argv[1],encoding='utf-8-sig')))
def num(x):
    try: v=float(x.replace(',','').replace('$',''));return v if v>0 else None
    except: return None
def day(x):
    x=x.strip()
    if num(x): return (dt.date(1899,12,30)+dt.timedelta(int(num(x)))).isoformat()
    m=re.match(r'(\d+)/(\d+)/(\d{4})',x)
    return dt.date(int(m[3]),int(m[1]),int(m[2])).isoformat() if m else None
dr=rows[1]; cols=[i for i in range(4,len(dr)) if day(dr[i])]; days=[day(dr[i]) for i in cols]
p={};prev={};hist={};stamps=[]
for r in rows[2:]:
    t=r[0]
    if not t: continue
    if num(r[1]): p[t]=num(r[1])
    if num(r[2]): prev[t]=num(r[2])
    if day(r[3].split()[0] if r[3] else ''): stamps.append(day(r[3].split()[0]))
    h=[num(r[i]) if i<len(r) else None for i in cols]
    if any(h): hist[t]=h
date=max(set(stamps),key=stamps.count)
old=json.loads(open(sys.argv[2]).read().split('=',1)[1].strip().rstrip(';'))
if date<=old['date']: sys.exit('NOCHANGE sheet date %s, app date %s'%(date,old['date']))
# stock splits: confirmed ones come in as [["TICKER","YYYY-MM-DD",new shares per old share]]
checked=json.load(open(sys.argv[4])) if len(sys.argv)>4 else None
splits=old.get('splits',[])
jumps=['%s %s -> %s'%(t,old['p'][t],p[t]) for t in old['p'] if t in p and abs(p[t]/old['p'][t]-1)>.17]
if jumps and checked is None: sys.exit('SPLIT CHECK '+'; '.join(jumps))
near=lambda a,b:abs((dt.date.fromisoformat(a)-dt.date.fromisoformat(b)).days)<20
new=[x for x in (checked or []) if x[0] in old['p'] and x[1]<=date and not any(y[0]==x[0] and near(y[1],x[1]) for y in splits)]
splits=splits+new; factor={x[0]:x[2] for x in new}
fresh={r[0] for r in rows[2:] if r[0] and r[3] and day(r[3].split()[0])==date}
kept=[]
for t in old['p']:
    f=factor.get(t)
    if f and t in p and t in prev and abs(prev[t]/p[t]/f-1)<.2: prev[t]=round(prev[t]/f,4)
    ok=t in fresh and t in p and t in prev and (bool(f) or abs(p[t]/prev[t]-1)<=.35)
    if not ok:
        kept.append(t);p[t]=old['p'][t];prev[t]=old['prev'][t]
if len(kept)>12: sys.exit('FAILED too many bad tickers: '+', '.join(kept))
if len(days)<10: hist,days=old['hist']['p'],old['hist']['d']
# if the history still shows old pre-split prices, bring them in line
for t,d,f in splits:
    h=hist.get(t)
    if not h: continue
    pre=[v for v,x in zip(h,days) if v and x<d]; post=[v for v,x in zip(h,days) if v and x>=d]+[p.get(t)]
    if pre and post[0] and abs(pre[-1]/post[0]/f-1)<.15:
        hist[t]=[round(v/f,4) if v and x<d else v for v,x in zip(h,days)]
print('kept old numbers for:',kept)
if new: print('splits added:',new)
open(sys.argv[3],'w').write('window.PRICES='+json.dumps({"date":date,"prev":prev,"p":p,"hist":{"d":days,"p":hist},"splits":splits},separators=(',',':'))+';\n')
print(date,len(p),len(prev),len(hist),len(days))
