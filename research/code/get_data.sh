#!/bin/bash
# 把資料分支裡的檔案取出到 research_data/（不會改動任何分支）。在儲存庫根目錄執行：bash research/code/get_data.sh
set -e
mkdir -p research_data
git fetch -q origin ohlc-data risk-data hist-data data inst-data div-data def-data macro-data old-data eps-data-0 eps-data-1 eps-data-2 eps-data-3
for f in $(git ls-tree --name-only origin/ohlc-data | grep csv.gz); do git show origin/ohlc-data:$f > research_data/$f; done
for f in $(git ls-tree --name-only origin/risk-data | grep csv.gz); do git show origin/risk-data:$f > research_data/$f; done
for f in $(git ls-tree --name-only origin/hist-data | grep csv.gz); do git show origin/hist-data:$f > research_data/$f; done
for b in inst-data div-data def-data macro-data old-data eps-data-0 eps-data-1 eps-data-2 eps-data-3; do
  for f in $(git ls-tree --name-only origin/$b | grep -E 'csv(.gz)?$'); do git show origin/$b:$f > research_data/$f; done
done
git show origin/data:state.pkl > research_data/state.pkl
ls research_data | wc -l
