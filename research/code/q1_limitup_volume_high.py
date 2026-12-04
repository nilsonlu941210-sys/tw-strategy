# Q1 漲停＋爆大量＋創一年新高之後的走勢。用法：bash research/code/get_data.sh 後 python research/code/q1_limitup_volume_high.py
import pandas as pd, numpy as np, glob, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from e5_rsi_index import boot, DATA
d = pd.concat([pd.read_csv(f, usecols=['date','stock_id','open','close','vol','money'], dtype={'stock_id': str}) for f in sorted(glob.glob(f'{DATA}/ohlc_*.csv.gz'))])
d = d[d.stock_id.str.fullmatch(r'[1-9]\d{3}')]; d['date'] = pd.to_datetime(d.date)
P = lambda c: d.pivot_table(index='date', columns='stock_id', values=c)
C, O, V, M = P('close'), P('open'), P('vol'), P('money')
R = C.pct_change(fill_method=None)
lim = pd.Series(np.where(C.index < '2015-06-01', 0.065, 0.095), index=C.index)
lu = R.ge(lim, axis=0)
bigv = V >= 3 * V.rolling(20).mean().shift(1)
hi = C >= C.rolling(250, min_periods=200).max().shift(1)
liq = M.rolling(20).mean().shift(1) >= 5e7
bad = (R.abs() > 0.105).astype(float).rolling(82, min_periods=1).max().shift(-61) == 1   # 窗 [t-20, t+61]
ok = liq & hi & ~bad
ev, ct = ok & lu & bigv, ok & ~(lu & bigv)
H = [5, 20, 60]; n = len(C)
fwd = {h: C.shift(-1 - h) / C.shift(-1) - 1 for h in H}
base = {h: (C.shift(-h) / C - 1).mean() for h in H}
gap = O.shift(-1) / C - 1
mdd = pd.concat([C.shift(-k) for k in range(2, 22)]).groupby(level=0).min() / C.shift(-1) - 1
def collect(mask):
    s = mask.stack(); s = s[s]; idx = s.index
    out = pd.DataFrame(index=idx)
    for h in H:
        out[f'x{h}'] = fwd[h].stack().reindex(idx).values - base[h].reindex(idx.get_level_values(1)).values
    out['gap'] = gap.stack().reindex(idx).values; out['dd'] = mdd.stack().reindex(idx).values
    out = out.dropna(subset=['x60']).reset_index(); out.columns = ['d', 'c'] + list(out.columns[2:])
    out['m'] = out.d.dt.to_period('M'); out['p'] = np.where(out.d < '2020-01-01', 'A', 'B')
    return out
E, K = collect(ev), collect(ct)
print(f'資料 {C.index[0].date()}～{C.index[-1].date()}；事件 {len(E)} 次（前段 {(E.p=="A").sum()}、後段 {(E.p=="B").sum()}），對照 {len(K)} 次')
rows = []
for h in H:
    km = K.groupby('p')[f'x{h}'].mean()
    diff = E[f'x{h}'] - E.p.map(km)
    k = diff.notna(); ci = boot(diff[k].values, E.m[k].values, 2000)
    rows.append(dict(天數=h, 事件超額=E[f'x{h}'].mean()*100, 對照超額=K[f'x{h}'].mean()*100, 事件減對照=diff.mean()*100,
                     CI=f'[{ci[0]*100:+.1f}, {ci[1]*100:+.1f}]', 前段=diff[E.p=='A'].mean()*100, 後段=diff[E.p=='B'].mean()*100,
                     事件上漲比例=(E[f'x{h}'] + base[h].reindex(E.c).values > 0).mean()*100))
pd.set_option('display.width', 250); pd.set_option('display.float_format', lambda x: f'{x:.1f}')
print(pd.DataFrame(rows).to_string(index=False))
print(f'隔天開盤跳空中位數：事件 {E.gap.median()*100:+.1f}%，對照 {K.gap.median()*100:+.1f}%')
print(f'進場後 20 日內最大回檔中位數：事件 {E.dd.median()*100:.1f}%，對照 {K.dd.median()*100:.1f}%；事件回檔超過 10% 的比例 {(E.dd < -0.10).mean()*100:.0f}%')
