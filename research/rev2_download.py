# 月營收 2013-07 ～ 2026-10（補 hist_rev 之後的缺口，給 Q2 營收條件回測用）。用法：python rev2_download.py sii|otc
import sys, time, re, requests, pandas as pd
H = {'User-Agent': 'Mozilla/5.0'}
def num(x):
    try: return float(re.sub(r'[,\s+]', '', str(x)))
    except Exception: return float('nan')
def get(url):
    for k in range(4):
        try:
            r = requests.get(url, headers=H, timeout=60); r.encoding = 'big5'; return r.status_code, r.text
        except Exception as e: print('  重試', k + 1, url, e, flush=True); time.sleep(30 * (k + 1))
    return None
mk = sys.argv[1]; rows = []; y, m = 2013, 7
while (y, m) <= (2026, 10):
    roc = y - 1911
    for fn in (f't21sc03_{roc}_{m}_0.html', f't21sc03_{roc}_{m}.html'):
        res = get(f'https://mopsov.twse.com.tw/nas/t21/{mk}/{fn}'); time.sleep(3)
        n0 = len(rows)
        if res and res[0] == 200:
            for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', res[1], flags=re.S | re.I):
                cells = [re.sub(r'\s|&nbsp;', '', re.sub(r'<[^>]+>', '', c)) for c in re.findall(r'<td[^>]*>(.*?)</td>', tr, flags=re.S | re.I)]
                if len(cells) >= 5 and re.fullmatch(r'\d{4}', cells[0]):
                    rows.append((mk, cells[0], cells[1], y, m, num(cells[2]), num(cells[4])))
        print(mk, y, m, fn, res[0] if res else None, '筆', len(rows) - n0, flush=True)
        if len(rows) > n0: break
    m += 1
    if m == 13: y, m = y + 1, 1
df = pd.DataFrame(rows, columns=['market', 'stock_id', 'name', 'year', 'month', 'revenue_k', 'revenue_ly_k']).drop_duplicates(['stock_id', 'year', 'month'])
df.to_csv(f'hist_rev2_{mk}.csv.gz', index=False); print('完成', mk, len(df), '月數', df.groupby(['year', 'month']).ngroups)
