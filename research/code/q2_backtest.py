# Q2：衛星 7 檔紙上組合回測，A＝現行（含營收條件），B＝拿掉營收。規則照 scripts/strategy.py 的 signals()/paper_step()。
import pandas as pd, numpy as np, os, sys, re
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'scripts'))
from strategy import POOL_N, SAT_N, HOLD_H250, HOLD_RNH, SWAP_K, SWAP_M, BUY_C, SELL_C, zrow
DATA = os.environ.get('DATA', 'research_data')
P = pd.read_pickle(f'{DATA}/q2_panel.pkl'); adj, money, rev = P['adj'], P['money'], P['rev']
adj = adj[adj.index >= '2005-07-01']; money = money.reindex(adj.index)
v = money.notna() & adj.notna(); T, N = adj.shape; cols = adj.columns
# ---- 股票池：每季第一天，用前 60 列（照 compute_pool）
cum = v.cumsum().shift(1).fillna(0)
okcode = pd.Series([bool(re.fullmatch(r'[1-9]\d{3}', c)) and not c.startswith('91') for c in cols], index=cols)
q = adj.index.to_period('Q'); qstart = [i for i in range(1, T) if q[i] != q[i - 1] and i >= 60]
pool = pd.DataFrame(False, index=adj.index, columns=cols)
for k, i in enumerate(qstart):
    w = money.iloc[i - 60:i].where(v.iloc[i - 60:i]); avg = w.mean()
    ok = (cum.iloc[i] >= 120) & (w.notna().sum() >= 48) & v.iloc[i - 5:i].any() & (avg >= 1e7) & okcode
    sel = avg[ok].sort_values(ascending=False).index[:POOL_N]
    j = qstart[k + 1] if k + 1 < len(qstart) else T
    pool.iloc[i:j, cols.get_indexer(sel)] = True
# ---- 指標（照 signals()）
A_ = adj
r120 = A_ / A_.shift(120) - 1
h250 = A_ / A_.rolling(250, min_periods=200).max()
hi60 = A_.shift(1).rolling(60, min_periods=54).max()
brk = (A_ > hi60) & v
E = pool & v & (v.rolling(5, min_periods=1).sum() >= 3) & r120.notna()
# 月營收 rnh：最新可用月（次月 11 日起）÷ 前 12 個月最高 − 1
rv = rev.assign(p=pd.PeriodIndex.from_fields(year=rev.revenue_year, month=rev.revenue_month, freq='M'))
R = rv.pivot_table(index='p', columns='stock_id', values='revenue', aggfunc='last')
R = R.reindex(pd.period_range(R.index.min(), R.index.max(), freq='M'))
prev = R.shift(1).rolling(12, min_periods=12).max()
X = (R / prev - 1).where(prev > 0).ffill()
cut = pd.PeriodIndex([(d - pd.Timedelta(days=10)).to_period('M') - 1 for d in adj.index], freq='M')   # 次月 11 日起可用
rnh = X.reindex(cut).set_axis(adj.index).reindex(columns=cols)
def build(ver):
    if ver == 'A':
        SIG = E & (rnh > 0) & brk & (h250 >= HOLD_H250); HOLD = E & (rnh > HOLD_RNH) & (h250 >= HOLD_H250)
    else:
        SIG = E & brk & (h250 >= HOLD_H250); HOLD = E & (h250 >= HOLD_H250)
    return SIG, HOLD
def score_row(i, ver):
    e = E.iloc[i].values; s = pd.Series(np.nan, index=cols)
    if not e.any(): return s
    hh = h250.iloc[i][e]
    if ver == 'A':
        rr = rnh.iloc[i][e]; zz = (zrow(rr).fillna(0) + zrow(hh).fillna(0)) / 2; m = rr.notna() & hh.notna()
    else:
        zz = zrow(hh).fillna(0); m = hh.notna()
    if m.any(): s[zz.index[m]] = zrow(zz[m])
    return s
def run(ver, start='2006-01-01'):
    SIG, HOLD = build(ver); px = adj.ffill()
    hold, cash, tops, ps, pb = {}, 1.0, [], [], []; navs = []; trades = []; entry = {}
    i0 = adj.index.get_indexer([pd.Timestamp(start)], method='bfill')[0]
    for i in range(i0, T):
        d = adj.index[i]; p = px.iloc[i]
        for c in ps:
            if c in hold and np.isfinite(p.get(c, np.nan)):
                cash += hold.pop(c) * p[c] * (1 - SELL_C); trades.append((ver, entry.pop(c), d, c, p[c] / entry_px.pop(c) * (1 - SELL_C) / (1 + BUY_C) - 1))
        nav = cash + sum(n * p[c] for c, n in hold.items())
        for c in pb:
            pr = p.get(c, np.nan)
            if c in hold or len(hold) >= SAT_N or not np.isfinite(pr) or pr <= 0: continue
            amt = min(cash, nav / SAT_N)
            if amt <= 0: break
            hold[c] = amt * (1 - BUY_C) / pr; cash -= amt; entry[c] = d
            entry_px[c] = pr
        nav = cash + sum(n * p[c] for c, n in hold.items()); navs.append((d, nav))
        sc = score_row(i, ver); sig = SIG.iloc[i]; hk = HOLD.iloc[i]
        sells = [c for c in hold if not hk.get(c, False)]
        cand = sc[sig.values].dropna().sort_values(ascending=False); cand = cand[[c for c in cand.index if c not in hold]]
        tops = (tops + [cand.index[0] if len(cand) else ''])[-5:]
        keep = [c for c in hold if c not in sells]
        if len(cand) and len(keep) >= SAT_N and tops.count(cand.index[0]) >= SWAP_K:
            f = lambda c: sc.get(c, -9) if np.isfinite(sc.get(c, np.nan)) else -9
            low = min(keep, key=f)
            if cand.iloc[0] - f(low) >= SWAP_M: sells.append(low)
        ps = sells; pb = list(cand.index[:max(SAT_N - (len(hold) - len(sells)), 0)])
    return pd.Series(dict(navs)), pd.DataFrame(trades, columns=['ver', 'buy', 'sell', 'c', 'ret'])
entry_px = {}
if __name__ == '__main__':
    out = {}
    for ver in ('A', 'B'):
        entry_px.clear(); nav, tr = run(ver); out[ver] = (nav, tr); print(ver, '完成', nav.index[0].date(), nav.index[-1].date(), round(nav.iloc[-1], 2), len(tr), flush=True)
    pd.to_pickle(out, f'{DATA}/q2_result.pkl')
