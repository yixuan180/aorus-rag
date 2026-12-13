import json
from collections import Counter

snap = json.load(open("data/spec_snapshot.json", encoding="utf-8"))["specs"]
live = json.load(open("data/specs.json", encoding="utf-8"))["specs"]

print(f"snapshot: {len(snap)} 列, 爬蟲: {len(live)} 列\n")

count = Counter((r["key"], r["sku"]) for r in live)
print("同一個 (規格, SKU) 出現超過一次的：")
for (k, s), n in count.items():
    if n > 1:
        print(f"  {k} / {s}: {n} 次")

snap_set = {(r["key"], r["sku"], tuple(r["values"])) for r in snap}
print("\n爬蟲有、但 snapshot 沒有的內容：")
for r in live:
    if (r["key"], r["sku"], tuple(r["values"])) not in snap_set:
        print(f"  [{r['key']} / {r['sku']}] {r['values']}")