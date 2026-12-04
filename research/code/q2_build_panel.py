# Q2：建立 2005/07–2026/10 個股還原價格（adj）、成交金額（money）、月營收的回測面板
import pandas as pd, numpy as np, glob, os
DATA = os.environ.get('DATA', 'research_data'); OUT = os.environ.get('OUT', DATA)
cols = ['date', 'stock_id', 'close', 'money']
# 前段：hist（2005/07–2013/06），有官方漲跌 chg（相對參考價，已處理除權息）
h = pd.concat([pd.read_csv(f, dtype={'stock_id': str}) for f in sorted(glob.glob(f'{DATA}/hist_t*_*.csv.gz'))])
h = h[h.stock_id.str.fullmatch(r'[1-9]\d{3}') & (h.close > 0)]; h['date'] = pd.to_datetime(h.date)
h = h[h.date <= '2013-06-30'].sort_values(['stock_id', 'date']).drop_duplicates(['stock_id', 'date'])
hd = pd.read_csv(f'{DATA}/hist_div.csv.gz', dtype={'stock_id': str}); hd['date'] = pd.to_datetime(hd.date)
# 後段：ohlc（2013/07 起）＋ dividends（除權息參考價）
o = pd.concat([pd.read_csv(f, usecols=cols, dtype={'stock_id': str}) for f in sorted(glob.glob(f'{DATA}/ohlc_*.csv.gz'))])
o = o[o.stock_id.str.fullmatch(r'[1-9]\d{3}') & (o.close > 0)]; o['date'] = pd.to_datetime(o.date)
o = o[o.date > '2013-06-30'].sort_values(['stock_id', 'date']).drop_duplicates(['stock_id', 'date'])
dv = pd.read_csv(f'{DATA}/dividends.csv.gz', dtype={'stock_id': str}); dv['date'] = pd.to_datetime(dv.date)
ref = pd.concat([hd[['date', 'stock_id', 'ref']], dv[['date', 'stock_id', 'ref']]]).dropna().query('ref > 0').drop_duplicates(['date', 'stock_id'], keep='last')
x = pd.concat([h[cols + ['chg']], o[cols]]).sort_values(['stock_id', 'date']).reset_index(drop=True)
x = x.merge(ref, on=['date', 'stock_id'], how='left')
x['prev'] = x.groupby('stock_id').close.shift(1)
base = np.where(x.ref.notna(), x.ref, np.where(x.chg.notna() & (x.close - x.chg > 0), x.close - x.chg, x.prev))
x['r'] = x.close / base - 1
lim = np.where(x.date < '2015-06-01', 0.075, 0.105)
odd = x.r.abs() > lim                       # 超過漲跌幅且不是除權息日：減資、分割、新上市首日等 → 當天報酬視為 0
x.loc[odd, 'r'] = 0.0; x.loc[x.prev.isna(), 'r'] = 0.0
print('異常日視為 0：', int(odd.sum()), '／', len(x))
x['adj'] = (1 + x.r).groupby(x.stock_id).cumprod()
adj = x.pivot(index='date', columns='stock_id', values='adj'); money = x.pivot(index='date', columns='stock_id', values='money')
# 月營收：hist_rev（2004–2013/06）＋ hist_rev2（2013/07–2026/10），千元
rv = [pd.read_csv(f'{DATA}/hist_rev.csv.gz', dtype={'stock_id': str})]
rv += [pd.read_csv(f, dtype={'stock_id': str}) for f in glob.glob(f'{DATA}/hist_rev2_*.csv.gz')]
rv = pd.concat(rv); rv = rv[rv.stock_id.str.fullmatch(r'[1-9]\d{3}')]
rv = rv.drop_duplicates(['stock_id', 'year', 'month'], keep='last')
rev = rv.rename(columns={'year': 'revenue_year', 'month': 'revenue_month'}).assign(revenue=lambda d: d.revenue_k * 1000)[['stock_id', 'revenue_year', 'revenue_month', 'revenue']]
pd.to_pickle(dict(adj=adj, money=money, rev=rev), f'{OUT}/q2_panel.pkl')
print('adj', adj.shape, adj.index[0].date(), adj.index[-1].date(), '營收', len(rev), rev.revenue_year.min(), rev.revenue_year.max())
