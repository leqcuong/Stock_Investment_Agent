from common import *
pd.set_option('display.width',250)
out=[]
def log(*a):
    s=' '.join(str(x) for x in a); print(s); out.append(s)
# ---------- market-wide: worst h-session returns of indices
for nm in ['VNINDEX','VN30','HNXINDEX']:
    x=P['idx_close'][nm].dropna()
    log('\n=====',nm,'worst h-session close-to-close returns (level of all windows ending at date)')
    for h in (1,5,10,20):
        r=(x/x.shift(h)-1).dropna()
        # non-overlapping worst 3
        rs=r.sort_values(); picks=[]
        for d,v in rs.items():
            if all(abs((cal.get_loc(d)-cal.get_loc(p))) > h for p,_ in picks): picks.append((d,v))
            if len(picks)==4: break
        log(f' h={h}: min {r.min():.4f}; q1 {r.quantile(.01):.4f} q5 {r.quantile(.05):.4f}; worst non-overlapping:',[(str(d.date()),round(v,4)) for d,v in picks])
    # by period
log('\nVNINDEX by period (h=1,5,10): min and 1%/5% quantile; daily vol')
x=P['idx_close']['VNINDEX'].dropna(); r1=x.pct_change()
for pn in periods:
    m=pmask(pn)
    row=[]
    for h in (1,5,10):
        r=(x/x.shift(h)-1)[m].dropna()
        row.append(f'h{h}: min {r.min():.3f} q1 {r.quantile(.01):.3f} q5 {r.quantile(.05):.3f}')
    log(f' {pn:18s} n={m.sum()} dailyvol {r1[m].std():.4f} | '+' | '.join(row))
log('\nVNINDEX peak/trough 2022:'); a=x['2022-01-01':'2022-12-31']; log(' peak',a.idxmax().date(),round(a.max(),1),' trough',a.idxmin().date(),round(a.min(),1),' dd',round(a.min()/a.max()-1,4))
a=x['2020-01-01':'2020-06-30']; log(' 2020: peak',a[:'2020-03-01'].idxmax().date(),' trough',a.idxmin().date(),' dd',round(a.min()/a[:'2020-03-01'].max()-1,4))
# ---------- sector equal-weight indices (all venues, symbols with volume>0 that day; adjusted turnover gate >= 1bn to cut noise, no gate also reported)
icb=sy.icb_code_lv2.reindex(syms)
R=ret.where(consec&traded&(med20>=1e9))      # daily simple return, traded names with some liquidity
R=R.clip(-0.2,0.2)                           # guard bad ticks (0.06% bad rows) -- clip at +-20%
names={'0500':'Oil&gas/energy','1300':'Chemicals','1700':'Basic resources','2300':'Construction&materials','2700':'Industrial g&s','3300':'Autos&parts','3500':'Food&beverage','3700':'Personal&household','4500':'Health care','5300':'Retail','5500':'Media','5700':'Travel&leisure','7500':'Utilities','8300':'Banks','8500':'Insurance','8600':'Real estate','8700':'Financial services (securities)','9500':'Technology'}
sec={}
cnt={}
for g in sorted(icb.dropna().unique()):
    cols=[s for s in syms if icb[s]==g]
    sec[g]=R[cols].mean(axis=1); cnt[g]=R[cols].notna().sum(axis=1).median()
SEC=pd.DataFrame(sec).fillna(0)
SEC['MKT_EW']=R.mean(axis=1).fillna(0)
cum=(1+SEC).cumprod()
log('\n===== Sector equal-weight (all venues, adj turnover med20>=1bn VND, daily ret clipped +-20%) worst windows')
rows=[]
for g in SEC.columns:
    row={'code':g,'name':names.get(g,''),'med_n':cnt.get(g,np.nan)}
    for h in (5,10,20):
        r=(cum[g]/cum[g].shift(h)-1).dropna()
        d=r.idxmin(); row[f'min{h}']=round(r.min(),3); row[f'd{h}']=str(d.date()); row[f'q1_{h}']=round(r.quantile(.01),3)
        # relative to market
    rows.append(row)
T=pd.DataFrame(rows).set_index('code'); log(T.to_string())
# excess over EW market (idiosyncratic sector shock): worst 10-session sector return minus market's return in same window
log('\nSector 10-session return in worst window vs EW-market same window; and sector minus market (relative) min')
rel=[]
for g in SEC.columns[:-1]:
    r10=(cum[g]/cum[g].shift(10)-1); m10=(cum['MKT_EW']/cum['MKT_EW'].shift(10)-1)
    ex=(r10-m10).dropna()
    rel.append((g,names.get(g,''),round(ex.min(),3),str(ex.idxmin().date()),round(ex.quantile(.01),3)))
log(pd.DataFrame(rel,columns=['code','name','min_rel10','date','q1_rel10']).to_string())
# 2022 real estate and securities path
for g in ['8600','8700','8300']:
    c2=cum[g]['2022-01-01':'2022-12-31']; pk=c2.idxmax(); tr=c2[pk:].idxmin()
    log(f' sector {g} {names[g]}: 2022 EW peak {pk.date()} -> trough {tr.date()} = {c2[tr]/c2[pk]-1:.3f}; VNINDEX same dates {x[tr]/x[pk]-1:.3f}')
SEC.to_pickle('sector_ret.pkl')
open('s1_out.txt','w',encoding='utf-8').write('\n'.join(out))
