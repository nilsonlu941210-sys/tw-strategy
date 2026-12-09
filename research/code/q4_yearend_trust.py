# Q4 年底投信作帳、外資放假
import pandas as pd, numpy as np, glob, os
DATA = os.environ.get('DATA', 'research_data')
o = pd.concat([pd.read_csv(f, usecols=['date', 'stock_id', 'close', 'money'], dtype={'stock_id': str}) for f in sorted(glob.glob(f'{DATA}/ohlc_*.csv.gz'))])
o = o[o.stock_id.str.fullmatch(r'[1-9]\d{3}')]; o['date'] = pd.to_datetime(o.date)
C = o.pivot_table(index='date', columns='stock_id', values='close'); M = o.pivot_table(index='date', columns='stock_id', values='money')
i = pd.concat([pd.read_csv(f, dtype={'stock_id': str}) for f in sorted(glob.glob(f'{DATA}/inst_*.csv.gz'))])
i = i[i.stock_id.str.fullmatch(r'[1-9]\d{3}')]; i['date'] = pd.to_datetime(i.date)
F = i.pivot_table(index='date', columns='stock_id', values='foreign').reindex(index=C.index, columns=C.columns)
Tr = i.pivot_table(index='date', columns='stock_id', values='trust').reindex(index=C.index, columns=C.columns)
Fv, Tv = F * C, Tr * C
# 問題一：外資淨買賣超強度
inten = Fv.abs().sum(axis=1) / M.sum(axis=1)
inten = inten[inten.index.year <= 2025]
late = (inten.index.month == 12) & (inten.index.day >= 20)
yr = pd.DataFrame({'年底': inten[late].groupby(inten[late].index.year).mean(), '其他': inten[~late].groupby(inten[~late].index.year).mean()})
yr['比值'] = yr['年底'] / yr['其他']
print('== 問題一：外資淨買賣超金額 ÷ 成交金額（%）'); print((yr[['年底', '其他']] * 100).round(2).assign(比值=yr['比值'].round(2)).to_string())
print(f'年底較低的年數：{(yr.比值 < 1).sum()}／{len(yr)}，平均比值 {yr.比值.mean():.2f}')
# 投信強度：投信淨買超金額 ÷ 成交金額
liq = M.rolling(20).mean().shift(1) >= 5e7
idx = C.index
def nxt(d): return idx[idx.searchsorted(d)]
def event(f0, f1, h0, h1):
    """形成期 [f0,f1]、持有期 h0 收盤 → h1 收盤；回傳前 50 名超額報酬"""
    w = (idx >= f0) & (idx <= f1)
    s = Tv[w].sum() / M[w].sum(); ok = liq.loc[idx[w][-1]] & s.notna() & (M[w].sum() > 0)
    s = s[ok]; top = s.sort_values(ascending=False).index[:50]
    r = C.loc[h1] / C.loc[h0] - 1; r = r[ok.index[ok]].dropna()
    return r.reindex(top).mean() - r.mean(), s.reindex(top).mean()
rows = []
for y in range(2013, 2026):
    d0 = nxt(pd.Timestamp(y, 11, 1)); d10 = idx[idx <= pd.Timestamp(y, 12, 10)][-1]
    dec_end = idx[idx <= pd.Timestamp(y, 12, 31)][-1]
    jan = idx[(idx > dec_end)][:20]
    if len(jan) < 20: continue
    x_dec, _ = event(d0, d10, d10, dec_end)
    x_jan, _ = event(d0, d10, dec_end, jan[-1])
    oth = []
    for m in range(2, 12):
        e = idx[idx <= pd.Timestamp(y, m, 10)][-1]; k = idx.get_loc(e)
        if k < 30 or k + 14 >= len(idx): continue
        oth.append(event(idx[k - 29], e, e, idx[k + 14])[0])
    rows.append(dict(年=y, 十二月作帳期=x_dec * 100, 一月前20日=x_jan * 100, 其他月份平均=np.mean(oth) * 100, 作帳期天數=int(((idx > d10) & (idx <= dec_end)).sum())))
R = pd.DataFrame(rows).set_index('年'); pd.set_option('display.float_format', lambda x: f'{x:+.2f}')
print('== 問題二：投信買超前 50 名，減同期全體平均（百分點）'); print(R.to_string())
for c in ['十二月作帳期', '一月前20日', '其他月份平均']:
    s = R[c]; t = s.mean() / (s.std() / np.sqrt(len(s)))
    print(f'{c}：平均 {s.mean():+.2f}，為正 {(s>0).sum()}／{len(s)} 年，t={t:.2f}')
d = R.十二月作帳期 - R.其他月份平均; print(f'十二月減其他月份：平均 {d.mean():+.2f}，為正 {(d>0).sum()}／{len(d)}，t={d.mean()/(d.std()/np.sqrt(len(d))):.2f}')
