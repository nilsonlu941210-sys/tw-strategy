# Q3：「離 N 日高點 15% 內」N=250/120/90/60 比較（其餘同 Q2 A 版）
import pandas as pd, numpy as np, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import q2_backtest as Q
from e5_rsi_index import boot
res = {}
for N in (250, 120, 90, 60):
    Q.h250 = Q.A_ / Q.A_.rolling(N, min_periods=int(N * 0.8)).max()
    Q.entry_px.clear(); nav, tr = Q.run('A'); res[N] = (nav, tr); print(N, '完成', round(nav.iloc[-1], 1), len(tr), flush=True)
pd.to_pickle(res, f'{Q.DATA}/q3_result.pkl')
def st(nav):
    y = (nav.index[-1] - nav.index[0]).days / 365.25; return ((nav.iloc[-1] / nav.iloc[0]) ** (1 / y) - 1) * 100, (nav / nav.cummax() - 1).min() * 100
rows = []
mb = res[250][0].resample('ME').last().pct_change().dropna()
for N, (nav, tr) in res.items():
    a, dd = st(nav); p1, _ = st(nav[:'2015-12-31']); p2, _ = st(nav['2015-12-31':])
    m = nav.resample('ME').last().pct_change().dropna(); diff = (m - mb).dropna()
    ci = boot(diff.values, diff.index.to_period('M'), 2000) if N != 250 else (np.nan, np.nan)
    rows.append(dict(N=N, 全期=a, 前段=p1, 後段=p2, 最大跌幅=dd, 每年交易=len(tr) / 20.8, 勝率=(tr.ret > 0).mean() * 100, 平均持有天=(tr.sell - tr.buy).dt.days.mean(),
                     月差CI=f'[{ci[0]*100:+.2f}, {ci[1]*100:+.2f}]' if N != 250 else '—'))
pd.set_option('display.float_format', lambda x: f'{x:.1f}'); pd.set_option('display.width', 200); print(pd.DataFrame(rows).to_string(index=False))
