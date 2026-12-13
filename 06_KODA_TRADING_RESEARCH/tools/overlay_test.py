import pandas as pd, numpy as np, glob, os, json
D='/home/cua/workspace/goldmine/data_fut'
px={}
for f in sorted(glob.glob(D+'/*.csv')):
    s=pd.read_csv(f, index_col=0)
    s.index=pd.to_datetime(s.index)
    px[os.path.basename(f).replace('_F.csv','')]=s['close']
P=pd.DataFrame(px).sort_index()
P=P.loc['2017-01-01':]
print('universe',P.shape,'dates',P.index[0].date(),P.index[-1].date())
R=P.pct_change()
MA=P.rolling(200).mean()
VOL=R.rolling(20).std()*np.sqrt(252)
sig=(P>MA).astype(float)*2-1
sig=sig.where(MA.notna(),0.0)
tv=0.15
pos=(sig*(tv/VOL.replace(0,np.nan))).clip(-3,3).fillna(0.0).shift(1).fillna(0.0)
COST=0.0005
tr=pos*R - pos.diff().abs().fillna(0.0)*COST
bh=(R*1.0).fillna(0.0)          # long-only, no turnover
def ew(df):
    return df.mean(axis=1, skipna=True).dropna()
def mets(x,label):
    x=x.dropna(); 
    if len(x)<100: return None
    eq=(1+x).cumprod(); n=len(x)
    cagr=eq.iloc[-1]**(252/n)-1
    vol=x.std()*np.sqrt(252); sr=x.mean()/x.std()*np.sqrt(252)
    mdd=(eq/eq.cummax()-1).min()
    return dict(label=label,n=n,cagr=float(cagr),vol=float(vol),sharpe=float(sr),mdd=float(mdd),cum=float(eq.iloc[-1]-1))
T=ew(tr); B=ew(bh)
# align
j=pd.concat([T.rename('trend'),B.rename('bh')],axis=1).dropna()
T,B=j.trend,j.bh
out=[mets(B,'B&H futures EW'),mets(T,'Trend vol-scaled EW')]
for w in [0.1,0.2,0.3,0.5]:
    out.append(mets((w*T+(1-w)*B),f'{int(w*100)}% trend / {int((1-w)*100)}% B&H'))
print('\n%-26s %6s %8s %8s %8s %8s'%('portfolio','n','CAGR','Vol','Sharpe','MaxDD'))
for o in out: print('%-26s %6d %7.1f%% %7.1f%% %8.2f %7.1f%%'%(o['label'],o['n'],100*o['cagr'],100*o['vol'],o['sharpe'],100*o['mdd']))
print('\ncorr(trend, B&H) daily = %.3f'%T.corr(B))
# crisis test vs ES buy-hold
es=bh['ES'].dropna() if 'ES' in bh else None
q_es=(1+es).resample('QE').prod()-1
q_tr=(1+T).resample('QE').prod()-1
q_bh=(1+B).resample('QE').prod()-1
k=pd.concat([q_es.rename('es'),q_tr.rename('tr'),q_bh.rename('bh')],axis=1).dropna()
worst=k.nsmallest(max(3,int(len(k)*0.1)),'es')
print('\nWorst %.0f%% quarters for ES buy-and-hold (n=%d, %s..%s):'%(10,len(worst),worst.index[0].date(),worst.index[-1].date()))
print('  mean ES return      %+.2f%%'%(100*worst.es.mean()))
print('  mean trend return   %+.2f%%'%(100*worst.tr.mean()))
print('  mean B&H-fut return %+.2f%%'%(100*worst.bh.mean()))
print('  quarters trend>0:   %d/%d'%((worst.tr>0).sum(),len(worst)))
print('  corr(tr,es) quarterly %.3f | corr(bh,es) quarterly %.3f'%(k.tr.corr(k.es),k.bh.corr(k.es)))
json.dump(dict(rows=out,corr_daily=float(T.corr(B)),worst=dict(n=int(len(worst)),es=float(worst.es.mean()),tr=float(worst.tr.mean()),bh=float(worst.bh.mean()),hit=int((worst.tr>0).sum())),qcorr_tr_es=float(k.tr.corr(k.es)),qcorr_bh_es=float(k.bh.corr(k.es))),open('/home/cua/workspace/goldmine/researcg/overlay.json','w'),indent=1)
