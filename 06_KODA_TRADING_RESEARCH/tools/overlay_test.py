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
