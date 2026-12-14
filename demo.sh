#!/usr/bin/env bash
# Regenerate the demo output exactly as captured in DEMO.md.
set -u
cd "$(dirname "$0")"
echo "=== price-radar demo $(date '+%Y-%m-%d %H:%M %Z') ==="
echo; echo "########## 1) NAME SEARCH: the user types a product name in Arabic"
python3 -m radar query "مكواة بخار فيليبس محمولة"
echo; echo "########## 2) NAME SEARCH inside the crawler: a model number, one store"
python3 -m radar crawl --store rayashop --keyword STH3020 --limit 6
echo; echo "########## 3) THE SAME PRODUCT ACROSS STORES, plus same-store duplicate listings"
python3 -m radar query "STH3020/16" --no-discover
echo; echo "########## 4) HOME APPLIANCE / KITCHENWARE / PHONE (earlier demos, unchanged)"
python3 -m radar query "غسالة LG F4Y2VYGYP" --no-discover
python3 -m radar query "Tornado TM-25MK" --no-discover
python3 -m radar query "Samsung Galaxy A56" --no-discover
echo; echo "########## catalog, history, capabilities"
python3 -m radar report
echo; python3 -m radar caps
echo; echo "########## selftest"
python3 -m radar selftest
