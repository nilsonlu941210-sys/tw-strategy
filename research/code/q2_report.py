# Q2 報告：照事先登錄的指標
import pandas as pd, numpy as np, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from e5_rsi_index import boot
DATA = os.environ.get('DATA', 'research_data'); out = pd.read_pickle(f'{DATA}/q2_result.pkl')
def stats(nav):
    y = (nav.index[-1] - nav.index[0]).days / 365.25
    return (nav.iloc[-1] / nav.iloc[0]) ** (1 / y) - 1, (nav / nav.cummax() - 1).min()
rows = []
for ver in 'AB':
    nav, tr = out[ver]
    for lab, s in (('全期', nav), ('2006–15', nav[:'2015-12-31']), ('2016–26', nav['2015-12-31':])):
        cg, dd = stats(s); rows.append(dict(版本=ver, 期間=lab, 年化=cg * 100, 最大跌幅=dd * 100))
pd.set_option('display.float_format', lambda x: f'{x:.1f}'); print(pd.DataFrame(rows).pivot(index='期間', columns='版本', values=['年化', '最大跌幅']))
yr = pd.DataFrame({v: out[v][0].resample('YE').last().pct_change() * 100 for v in 'AB'}); yr.iloc[0] = [out[v][0].resample('YE').last().iloc[0] / out[v][0].iloc[0] * 100 - 100 for v in 'AB']
yr['A−B'] = yr.A - yr.B; yr.index = yr.index.year; print(yr.round(1).to_string())
m = pd.DataFrame({v: out[v][0].resample('ME').last().pct_change() for v in 'AB'}).dropna(); diff = m.A - m.B
ci = boot(diff.values, diff.index.to_period('M'), 2000); print(f'月報酬差 A−B 平均 {diff.mean()*100:+.2f} 點，95% CI [{ci[0]*100:+.2f}, {ci[1]*100:+.2f}]')
for v in 'AB':
    tr = out[v][1]; yrs = 20.8
    print(f'{v}：交易 {len(tr)} 筆（每年約 {len(tr)/yrs:.0f}），勝率 {(tr.ret>0).mean()*100:.0f}%，平均 {tr.ret.mean()*100:+.1f}%，中位數 {tr.ret.median()*100:+.1f}%，>+50% {(tr.ret>0.5).sum()} 筆，<−30% {(tr.ret<-0.3).sum()} 筆，平均持有 {(tr.sell-tr.buy).dt.days.mean():.0f} 天')
A, B = out['A'][1], out['B'][1]
onlyB = B[~B.c.isin(set(A.c))]; extra = B.merge(A[['c', 'buy']], on=['c', 'buy'], how='left', indicator=True); extra = extra[extra._merge == 'left_only']
print(f'B 有、A 同一天沒買的交易 {len(extra)} 筆：平均 {extra.ret.mean()*100:+.1f}%，中位數 {extra.ret.median()*100:+.1f}%，>+50% {(extra.ret>0.5).sum()} 筆，<−30% {(extra.ret<-0.3).sum()} 筆')
print(f'B 買過、A 從沒買過的股票 {onlyB.c.nunique()} 檔、{len(onlyB)} 筆：平均 {onlyB.ret.mean()*100:+.1f}%，>+50% {(onlyB.ret>0.5).sum()}，<−30% {(onlyB.ret<-0.3).sum()}')
