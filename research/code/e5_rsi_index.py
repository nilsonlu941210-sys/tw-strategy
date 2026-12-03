# E5 RSI 抄底回測（指數部分）。用法：先跑 research/code/get_data.sh，再 python research/code/e5_rsi_index.py
import pandas as pd, numpy as np, glob, sys, os
DATA=os.environ.get('DATA','research_data')
rng=np.random.default_rng(0)
def rsi(c,n):
    d=c.diff(); up=d.clip(lower=0); dn=(-d).clip(lower=0)
    au=up.ewm(alpha=1/n,adjust=False,min_periods=n).mean(); ad=dn.ewm(alpha=1/n,adjust=False,min_periods=n).mean()
    return 100*au/(au+ad)
def boot(vals,months,B=2000):
    df=pd.DataFrame({'v':vals,'m':months}); g=df.groupby('m').v.apply(list); keys=list(g.index)
    if len(keys)<3: return (np.nan,np.nan)
    out=[]
    for _ in range(B):
        pick=rng.choice(len(keys),len(keys)); arr=np.concatenate([g.iloc[i] for i in pick]); out.append(arr.mean())
    return np.percentile(out,[2.5,97.5])
H=[5,10,20]
def events(c,low,r5,split):
    """returns list of dict rows for events on one series c (index dates)"""
    rows=[]
    if low: sig=(r5<=15)&(r5.shift(1)>15)
    else:   sig=(r5>=85)&(r5.shift(1)<85)
    idx=np.where(sig.values)[0]
    v=c.values; n=len(v)
    lowv=None
    for i in idx:
        e=i+1
        if e+20>=n: continue
        row={'d':c.index[i],'p':'A' if c.index[i]<split else 'B'}
        for h in H: row[f'r{h}']=v[e+h]/v[e]-1
        mn=v[i+1:i+21].min(); row['dd']=mn/v[i]-1; row['ll']=mn<v[i]  # use close as proxy low when no lows
        rows.append(row)
    return rows
def base(c):
    v=c.values; return {h:np.nanmean(v[1+h:]/v[1:-h]-1) if False else np.nanmean(v[h:]/v[:-h]-1) for h in H}

def run_series(name,c,lowser,split):
    c=c.dropna(); r5=rsi(c,5); b=base(c); out={}
    for low in (True,False):
        rows=events(c,low,r5,split)
        if lowser is not None and low:
            for row in rows:
                i=c.index.get_loc(row['d']); lv=lowser.reindex(c.index).values
                row['ll']=np.nanmin(lv[i+1:i+21])<lv[i]
        df=pd.DataFrame(rows)
        for h in H: df[f'x{h}']=df[f'r{h}']-b[h]
        df['m']=df.d.dt.to_period('M')
        out[low]=df
    return out,r5,b

def summarize(df,label):
    ci=boot(df.x20.values,df.m.values)
    A=df[df.p=='A'].x20.mean()*100; Bm=df[df.p=='B'].x20.mean()*100
    return dict(標的=label,次數=len(df),x5=df.x5.mean()*100,x10=df.x10.mean()*100,x20=df.x20.mean()*100,
                CI=f"[{ci[0]*100:+.1f}, {ci[1]*100:+.1f}]",前段=A,後段=Bm,
                破底=df.ll.mean()*100 if 'll' in df else np.nan, 再跌中位=df.dd.median()*100)

def trade_index(c,r5,maxh=60):
    v=c.values; n=len(v); pos=np.zeros(n); i=0; trades=[]
    while i<n-1:
        if r5.iloc[i]<=15 and r5.iloc[i-1]>15 if i>0 else False:
            e=i+1; j=e
            while j<n-1 and j-e<maxh:
                if r5.iloc[j]>=85: j=j+1; break
                j+=1
            j=min(j,n-1); pos[e+1:j+1]=1; trades.append(v[j]/v[e]-1); i=j
        else: i+=1
    dr=c.pct_change().fillna(0).values
    eq=np.cumprod(1+pos*dr); bh=np.cumprod(1+dr); yrs=n/252
    mdd=lambda e:(e/np.maximum.accumulate(e)-1).min()
    return dict(年化=(eq[-1]**(1/yrs)-1)*100,最大跌幅=mdd(eq)*100,在場=pos.mean()*100,筆數=len(trades),勝率=np.mean(np.array(trades)>0)*100,
                買進持有年化=(bh[-1]**(1/yrs)-1)*100,買進持有最大跌幅=mdd(bh)*100)

if __name__=='__main__':
    pd.set_option('display.width',250); pd.set_option('display.float_format',lambda x:f'{x:.1f}')
    tx=pd.read_csv(f'{DATA}/risk_taiex.csv.gz',parse_dates=['date']).set_index('date')
    us=pd.read_csv(f'{DATA}/risk_us.csv.gz',parse_dates=['date']).set_index('date')
    split=pd.Timestamp('2016-01-01'); lo=[];hi=[];tr=[]
    sers={'加權指數':(tx.close,tx.low),'S&P500':(us.SP500,None),'那斯達克':(us.NASDAQ,None),'費半':(us.SOX,None)}
    for k,(c,l) in sers.items():
        out,r5,b=run_series(k,c,l,split)
        lo.append(summarize(out[True],k)); hi.append(summarize(out[False],k)); d=trade_index(c.dropna(),r5); d['標的']=k; tr.append(d)
    print('== 指數 低檔訊號 RSI5≤15（超額，百分點）'); print(pd.DataFrame(lo).to_string(index=False))
    print('== 指數 高檔訊號 RSI5≥85'); print(pd.DataFrame(hi).drop(columns=['破底']).to_string(index=False))
    print('== 指數 照貼文交易'); print(pd.DataFrame(tr).to_string(index=False))
