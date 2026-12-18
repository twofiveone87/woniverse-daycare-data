"""data/kg/{시도}.json(원본) → 아티팩트용 압축본(out/kg/{시도}.json).
최신 공시 연도가 아닌 곳(폐원·휴원 추정) 제외, 공시 값은 그대로, 원아 합계만 계산.
행: [sgg,name,establish,정원,원아합,위도,경도,통학차량(1/0),-,-,-,주소(시도 뺌),[정원3,4,5,혼합,특수],[원아..],[학급..],전화,누리집,운영시간,공시차수,급식운영방식,영양교사배치(Y/N)]"""
import json, glob, os, sys
OUT = sys.argv[1] if len(sys.argv) > 1 else "out/kg"
os.makedirs(OUT, exist_ok=True)
n = lambda v: (lambda: int(float(v)))() if str(v).replace('.', '', 1).isdigit() else None
def f(v):
    try: return float(v)
    except Exception: return None
for p in sorted(glob.glob("data/kg/[0-9]*.json")):
    d = json.load(open(p, encoding="utf-8")); ly = max(str(r.get("pbnttmng", ""))[:4] for r in d["rows"]); out = []
    for r in d["rows"]:
        tm = str(r.get("pbnttmng", ""))
        if tm[:4] != ly: continue
        la, lo = f(r.get("lttdcdnt")), f(r.get("lngtcdnt"))
        if not (la and lo and 33 < la < 39 and 124 < lo < 132): la = lo = None
        pp = [n(r.get(k)) for k in ("ppcnt3", "ppcnt4", "ppcnt5", "mixppcnt", "shppcnt")]
        b = (r.get("_bus") or {}).get("vhcl_oprn_yn"); hp = (r.get("hpaddr") or "").strip()
        if hp and not hp.startswith("http"): hp = "http://" + hp
        out.append([r["_sgg"], r["kindername"], r["establish"], n(r.get("prmstfcnt")), sum(x or 0 for x in pp),
                    round(la, 5) if la else None, round(lo, 5) if lo else None, 1 if b == "Y" else 0 if b == "N" else None, None, None, None,
                    " ".join(r.get("addr", "").split()[1:]),
                    [n(r.get(k)) for k in ("ag3fpcnt", "ag4fpcnt", "ag5fpcnt", "mixfpcnt", "spcnfpcnt")], pp,
                    [n(r.get(k)) for k in ("clcnt3", "clcnt4", "clcnt5", "mixclcnt", "shclcnt")],
                    r.get("telno") or "", hp, r.get("opertime") or "", tm,
                    (r.get("_meal") or {}).get("way") or "", (r.get("_meal") or {}).get("ntrt") or ""])
    out.sort(key=lambda x: (x[0], x[1])); tms = sorted({x[18] for x in out})
    json.dump({"sido": d["sido"], "kind": "kg", "fetched": d["fetched"], "timing": tms[-1], "timings": tms,
               "src": "유치원알리미 OPEN API · 일반현황·통학차량현황·급식운영현황", "org": "교육부", "mgr": "한국교육학술정보원",
               "lic": "공공누리 제3유형(출처표시, 변경금지)", "cycle": "공시(4월·10월) 뒤 5월·11월 자동 수집", "rows": out},
              open(os.path.join(OUT, f"{d['sido']}.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(d["sido"], len(out))
