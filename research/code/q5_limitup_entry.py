# Q5 買進日開高／鎖漲停時的進場方式比較（用 Q2 A 版交易）
import pandas as pd, numpy as np, glob, os
DATA = os.environ.get('DATA', 'research_data')
tr = pd.read_pickle(f'{DATA}/q2_result.pkl')['A'][1].copy()
adj = pd.read_pickle(f'{DATA}/q2_panel.pkl')['adj']
h = pd.concat([pd.read_csv(f, usecols=['date', 'stock_id', 'open', 'close'], dtype={'stock_id': str}) for f in glob.glob(f'{DATA}/hist_t*_*.csv.gz')])
o = pd.concat([pd.read_csv(f, usecols=['date', 'stock_id', 'open', 'close'], dtype={'stock_id': str}) for f in glob.glob(f'{DATA}/ohlc_*.csv.gz')])
h['date'] = pd.to_datetime(h.date); o['date'] = pd.to_datetime(o.date)
x = pd.concat([h[h.date <= '2013-06-30'], o[o.date > '2013-06-30']]).drop_duplicates(['date', 'stock_id'])
O = x.pivot(index='date', columns='stock_id', values='open'); C = x.pivot(index='date', columns='stock_id', values='close')
idx = adj.index
rows = []
for _, t in tr.iterrows():
    e = t.buy; c = t.c; k = idx.get_loc(e); s = idx[k - 1]
    pc, op, cl = C.at[s, c], O.at[e, c], C.at[e, c]
    if not (pc > 0 and op > 0 and cl > 0): continue
    lim = 0.065 if e < pd.Timestamp('2015-06-01') else 0.095
    up_c, up_o = cl / pc - 1, op / pc - 1
    g = '收盤鎖漲停' if up_c >= lim else ('開盤漲5%以上' if up_o >= 0.05 else '其他')
    base = 1 + t.ret                                    # 甲：e 日收盤買
    r_open = base * cl / op - 1                         # 乙：e 日開盤買（同日收盤／開盤換算）
    if g == '收盤鎖漲停' and k + 1 < len(idx) and idx[k + 1] < t.sell:
        a2 = adj.at[idx[k + 1], c]; r_next = base * adj.at[e, c] / a2 - 1 if np.isfinite(a2) else np.nan
    elif g == '收盤鎖漲停': r_next = np.nan
    else: r_next = t.ret
    rows.append(dict(g=g, 甲=t.ret, 乙=r_open, 丙=r_next, 丁=np.nan if g == '收盤鎖漲停' else t.ret, d=e))
R = pd.DataFrame(rows)
pd.set_option('display.float_format', lambda v: f'{v:+.1f}'); pd.set_option('display.width', 200)
def s(df, col): v = df[col].dropna(); return pd.Series({'筆數': len(v), '平均%': v.mean() * 100, '中位數%': v.median() * 100, '勝率%': (v > 0).mean() * 100, '大賺>50%': (v > 0.5).sum()})
for g in ['收盤鎖漲停', '開盤漲5%以上', '其他']:
    df = R[R.g == g]; print(f'== {g}：{len(df)} 筆（{len(df)/len(R)*100:.0f}%）')
    print(pd.DataFrame({k: s(df, k) for k in ['甲', '乙', '丙']}).T.to_string())
print('== 全部交易：甲（回測）vs 丙（漲停隔天買）vs 丁（漲停放棄）')
print(pd.DataFrame({k: s(R, k) for k in ['甲', '乙', '丙', '丁']}).T.to_string())
lu = R[R.g == '收盤鎖漲停']
for p, d in (('2006–15', lu[lu.d < '2016']), ('2016–26', lu[lu.d >= '2016'])):
    print(p, '鎖漲停組', len(d), '筆：甲', f'{d.甲.mean()*100:+.1f}', '丙', f'{d.丙.mean()*100:+.1f}', '乙(開盤)', f'{d.乙.mean()*100:+.1f}')
# 追加：依「開盤漲幅」分組（下單當下只看得到開盤），比較開盤買 vs 收盤買（漲停則隔天）
rows2 = []
for _, t in tr.iterrows():
    e = t.buy; c = t.c; k = idx.get_loc(e); s0 = idx[k - 1]
    pc, op, cl = C.at[s0, c], O.at[e, c], C.at[e, c]
    if not (pc > 0 and op > 0 and cl > 0): continue
    rows2.append(dict(gap=op / pc - 1, lu=cl / pc - 1 >= (0.065 if e < pd.Timestamp('2015-06-01') else 0.095)))
G = pd.DataFrame(rows2); R['gap'] = G.gap.values; R['lu'] = G.lu.values
R['gg'] = pd.cut(R.gap, [-1, 0.0, 0.03, 0.05, 1], labels=['開盤平盤以下', '開高0~3%', '開高3~5%', '開高5%以上'])
print('== 依開盤漲幅（下單當下看得到的）')
print(R.groupby('gg', observed=True).apply(lambda d: pd.Series({'筆數': len(d), '最後鎖漲停%': d.lu.mean() * 100, '開盤買': d.乙.mean() * 100, '收盤買(回測)': d.甲.mean() * 100, '收盤買_漲停隔天': d.丙.mean() * 100})).to_string())
