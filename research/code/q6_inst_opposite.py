# Q6 法人對做（外資與投信方向相反）之後的走勢
import pandas as pd, numpy as np, glob, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from e5_rsi_index import boot
DATA = os.environ.get('DATA', 'research_data')
o = pd.concat([pd.read_csv(f, usecols=['date', 'stock_id', 'close', 'money'], dtype={'stock_id': str}) for f in sorted(glob.glob(f'{DATA}/ohlc_*.csv.gz'))])
o = o[o.stock_id.str.fullmatch(r'[1-9]\d{3}')]; o['date'] = pd.to_datetime(o.date); o = o[o.date <= '2025-12-31']
C = o.pivot_table(index='date', columns='stock_id', values='close'); M = o.pivot_table(index='date', columns='stock_id', values='money')
i = pd.concat([pd.read_csv(f, dtype={'stock_id': str}) for f in sorted(glob.glob(f'{DATA}/inst_*.csv.gz'))])
i = i[i.stock_id.str.fullmatch(r'[1-9]\d{3}')]; i['date'] = pd.to_datetime(i.date)
F = i.pivot_table(index='date', columns='stock_id', values='foreign').reindex(index=C.index, columns=C.columns) * C / M
T = i.pivot_table(index='date', columns='stock_id', values='trust').reindex(index=C.index, columns=C.columns) * C / M
R = C.pct_change(fill_method=None)
liq = M.rolling(20).mean().shift(1) >= 5e7
bad = (R.abs() > 0.105).astype(float).rolling(82, min_periods=1).max().shift(-61) == 1
ok = liq & ~bad
H = [5, 20, 60]
fwd = {h: C.shift(-1 - h) / C.shift(-1) - 1 for h in H}; base = {h: (C.shift(-h) / C - 1).mean() for h in H}
groups = {'外賣投買': (F <= -0.05) & (T >= 0.05), '外買投賣': (F >= 0.05) & (T <= -0.05), '同買': (F >= 0.05) & (T >= 0.05), '同賣': (F <= -0.05) & (T <= -0.05)}
def dedup(mask):   # 同一檔 20 個交易日內只算第一次
    m = mask.values.copy(); out = np.zeros_like(m)
    for j in range(m.shape[1]):
        last = -999
        for t in np.where(m[:, j])[0]:
            if t - last >= 20: out[t, j] = True; last = t
    return pd.DataFrame(out, index=mask.index, columns=mask.columns)
rows = []
for name, g in groups.items():
    ev = dedup((g & ok).fillna(False)); s = ev.stack(); s = s[s]; ix = s.index
    df = pd.DataFrame({f'x{h}': fwd[h].stack().reindex(ix).values - base[h].reindex(ix.get_level_values(1)).values for h in H}, index=ix).dropna().reset_index()
    df.columns = ['d', 'c'] + [f'x{h}' for h in H]; df['m'] = df.d.dt.to_period('M')
    ci = boot(df.x20.values, df.m.values, 2000)
    rows.append({'組': name, '次數': len(df), '5日': df.x5.mean() * 100, '20日': df.x20.mean() * 100, '20日CI': f'[{ci[0]*100:+.1f}, {ci[1]*100:+.1f}]',
                 '前段20日': df[df.d < '2020'].x20.mean() * 100, '後段20日': df[df.d >= '2020'].x20.mean() * 100, '60日': df.x60.mean() * 100,
                 '20日後上漲比例': ((df.x20 + base[20].reindex(df.c).values) > 0).mean() * 100})
pd.set_option('display.float_format', lambda v: f'{v:+.1f}'); pd.set_option('display.width', 220)
print(pd.DataFrame(rows).to_string(index=False))
