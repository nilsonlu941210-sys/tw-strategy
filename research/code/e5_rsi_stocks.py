# E5 RSI 抄底回測（台股個股部分）。用法：先跑 research/code/get_data.sh，再 python research/code/e5_rsi_stocks.py
import pandas as pd, numpy as np, glob, sys, os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); from e5_rsi_index import rsi, boot, DATA
fs=sorted(glob.glob(f'{DATA}/ohlc_*.csv.gz'))
d=pd.concat([pd.read_csv(f,usecols=['date','stock_id','low','close','money'],dtype={'stock_id':str}) for f in fs])
d=d[d.stock_id.str.fullmatch(r'[1-9]\d{3}')]; d['date']=pd.to_datetime(d.date)
C=d.pivot_table(index='date',columns='stock_id',values='close'); L=d.pivot_table(index='date',columns='stock_id',values='low'); M=d.pivot_table(index='date',columns='stock_id',values='money')
print(C.shape,C.index[0],C.index[-1])
R=C.pct_change(fill_method=None); bad=(R.abs()>0.105)   # 超過漲跌幅限制＝減資、分割等公司行為，事件窗內有就排除
badw=bad.rolling(28,min_periods=1).max().shift(-21)      # 窗 [i-6, i+21]
liq=M.rolling(20).mean().shift(1)>=5e7
R5=C.apply(lambda s: rsi(s.dropna(),5)).reindex(C.index)
H=[5,10,20]; v=C.values; lv=L.values; n=len(C)
fwd={h:(C.shift(-1-h)/C.shift(-1)-1) for h in H}
basev={h:(C.shift(-h)/C-1).stack().mean() for h in H}   # 個股全部日平均（簡化：所有股票合併）
basec={h:(C.shift(-h)/C-1).mean() for h in H+[1]}           # 每檔自己的平均
rows=[]
for low in (True,False):
    sig=((R5<=15)&(R5.shift(1)>15)) if low else ((R5>=85)&(R5.shift(1)<85))
    sig=sig&liq&(badw!=1)
    ii,jj=np.where(sig.values)
    for i,j in zip(ii,jj):
        if i+22>=n: continue
        r={'low':low,'d':C.index[i],'c':C.columns[j]}
        ok=True
        for h in H:
            x=fwd[h].iat[i,j]
            if np.isnan(x): ok=False;break
            r[f'x{h}']=x-basec[h].iat[j]
        if not ok: continue
        if low:
            w=lv[i+1:i+21,j]; r['ll']=np.nanmin(w)<lv[i,j]; r['dd']=np.nanmin(v[i+1:i+21,j])/v[i,j]-1
        rows.append(r)
E=pd.DataFrame(rows); E['m']=E.d.dt.to_period('M'); E['p']=np.where(E.d<'2020-01-01','A','B')
E.to_pickle(f'{DATA}/e5_events.pkl')
def summ(df,lab):
    ci=boot(df.x20.values,df.m.values,1000)
    return dict(組=lab,次數=len(df),x5=df.x5.mean()*100,x10=df.x10.mean()*100,x20=df.x20.mean()*100,CI=f"[{ci[0]*100:+.1f}, {ci[1]*100:+.1f}]",
                前段=df[df.p=='A'].x20.mean()*100,後段=df[df.p=='B'].x20.mean()*100,
                破底=df.ll.astype(float).mean()*100 if 'll' in df and df.ll.notna().any() else np.nan,再跌中位=df.dd.median()*100 if 'dd' in df else np.nan)
pd.set_option('display.width',250); pd.set_option('display.float_format',lambda x:f'{x:.1f}')
lo=E[E.low]; hi=E[~E.low]; nos=lambda df: df[~df.d.dt.month.isin([6,7,8,9])]
print(pd.DataFrame([summ(lo,'低檔 RSI5≤15'),summ(nos(lo),'低檔，排除6-9月'),summ(hi,'高檔 RSI5≥85'),summ(nos(hi),'高檔，排除6-9月')]).to_string(index=False))
# 照貼文交易：低檔買、RSI5≥85 賣或 60 日
tr=[]; r5v=R5.values
for _,r in lo.iterrows():
    i=C.index.get_loc(r.d); j=C.columns.get_loc(r.c); e=i+1; k=e
    while k<n-1 and k-e<60:
        if r5v[k,j]>=85: k+=1; break
        k+=1
    if np.isnan(v[k,j]) or np.isnan(v[e,j]): continue
    hold=k-e; ret=v[k,j]/v[e,j]-1-0.00585; exp=(1+basec[1].iat[j])**hold-1
    tr.append(dict(m=r.m,p=r.p,ret=ret,ex=ret-exp,hold=hold))
T=pd.DataFrame(tr); ci=boot(T.ex.values,T.m.values,1000)
print(f"照貼文交易（個股）：{len(T)} 筆，平均持有 {T.hold.mean():.0f} 日，勝率 {(T.ret>0).mean()*100:.0f}%，每筆平均 {T.ret.mean()*100:+.2f}%（扣成本），比同天數平常多 {T.ex.mean()*100:+.2f} 點 CI[{ci[0]*100:+.2f},{ci[1]*100:+.2f}]，前段 {T[T.p=='A'].ex.mean()*100:+.2f}，後段 {T[T.p=='B'].ex.mean()*100:+.2f}")
