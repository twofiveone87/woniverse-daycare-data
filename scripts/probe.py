"""비어 있던 시·군·구 코드의 대체 코드를 몇 건만 조회해 본다(호출 수 최소). 결과는 data/probe.json."""
import json, os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch
CODES = os.environ.get("PROBE", "").split()
out = {}
for c in CODES:
    st, items = fetch.get(c)
    out[c] = {"status": st, "n": len(items),
              "sigungu": dict(collections.Counter(f'{x.get("sidoname", "")}|{x.get("sigunguname", "")}' for x in items).most_common(8)),
              "addr": [x.get("craddr", "")[:25] for x in items[:3]]}
    print(c, st, len(items), list(out[c]["sigungu"].items())[:4], flush=True)
json.dump(out, open(os.path.join(fetch.ROOT, "data", "probe.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
