import pandas as pd, numpy as np, glob, os
P=pd.DataFrame({os.path.basename(f)[:-6]:pd.read_csv(f,index_col=0,parse_dates=True)['close'] for f in glob.glob('data_fut/*.csv')}).sort_index().loc['2017':]
R=P.pct_change(); MA=P.rolling(200).mean(); V=R.rolling(20).std()*np.sqrt(252)
sig=((P>MA)*2-1).where(MA.notna(),0.0)
pos=(sig*(0.15/V.replace(0,np.nan))).clip(-3,3).fillna(0).shift(1).fillna(0)
tr=pos*R-pos.diff().abs().fillna(0)*5e-4; bh=R.fillna(0)
def met(x):
    eq=(1+x).cumprod()
    return dict(sharpe=float(x.mean()/x.std()*np.sqrt(252)),cagr=float(eq.iloc[-1]**(252/len(x))-1),mdd=float((eq/eq.cummax()-1).min()))
T=tr.mean(axis=1).dropna(); B=bh.mean(axis=1).dropna()
j=pd.concat([T.rename('tr'),B.rename('bh')],axis=1,sort=True).dropna(); T,B=j.tr,j.bh
for w in [0,.2,.3,.5]:
    m=met(w*T+(1-w)*B)
    print(f"{int(w*100):3d}% trend: Sharpe {m['sharpe']:.2f}  CAGR {100*m['cagr']:.1f}%  MDD {100*m['mdd']:.1f}%")
print('corr daily',round(float(T.corr(B)),3))
q=pd.concat([((1+T).resample('QE').prod()-1).rename('tr'),((1+B).resample('QE').prod()-1).rename('bh'),((1+bh['ES']).resample('QE').prod()-1).rename('es')],axis=1).dropna()
w=q.nsmallest(max(3,int(len(q)*.1)),'es')
print('worst ES quarters n=%d: ES %.2f%%  trend %.2f%%  bh %.2f%%  hit %d/%d'%(len(w),100*w.es.mean(),100*w.tr.mean(),100*w.bh.mean(),(w.tr>0).sum(),len(w)))
