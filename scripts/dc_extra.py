"""어린이집 목록(data/{시도}.json)에 원본(raw/{시도}.json.gz)의 항목을 덧붙인다. API 호출 없음.

덧붙이는 열(12~17):
  ew   : 나이반별 입소대기 인원 [0세,1세,2세,3세,4세,5세] (값 없으면 null)
  cls  : 나이반별 반 수 [0~5세, 영아혼합(m2), 유아혼합(m3), m5, 장애아(sp)]
  chd  : 나이반별 아동 수 (cls와 같은 순서)
  spec : 제공 서비스(crspec, 예: '야간연장형,휴일보육')
  tel  : 전화번호
  hp   : 누리집(홈페이지) 주소(http/https로 시작하는 것만)
대표자 이름 등 개인 정보는 넣지 않는다.
"""
import gzip, json, os, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXTRA = ["ew", "cls", "chd", "spec", "tel", "hp"]
AG = ["00", "01", "02", "03", "04", "05"]
CL = AG + ["m2", "m3", "m5", "sp"]


def n(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def main():
    for path in sorted(glob.glob(os.path.join(ROOT, "data", "[0-9][0-9].json"))):
        sd = os.path.basename(path)[:2]
        rp = os.path.join(ROOT, "raw", f"{sd}.json.gz")
        if not os.path.exists(rp):
            continue
        d = json.load(open(path, encoding="utf-8"))
        raw = json.load(gzip.open(rp, "rt", encoding="utf-8"))
        cols = d["cols"][:12]
        idx = {}
        for x in raw:
            idx.setdefault(x.get("crname", ""), []).append(x)
        hit = 0
        for r in d["rows"]:
            del r[12:]
            cand = idx.get(r[1], [])
            m = None
            for x in cand:
                if x.get("craddr", "").endswith(r[11].strip()) or r[11].strip() in x.get("craddr", ""):
                    m = x
                    break
            if m is None and len(cand) == 1:
                m = cand[0]
            if m is None:
                r += [None, None, None, "", "", ""]
                continue
            hit += 1
            ew = [n(m.get(f"ew_cnt_{a}")) for a in AG]
            hp = (m.get("crhome") or "").strip()
            if hp and not hp.startswith(("http://", "https://")):
                hp = "http://" + hp if "." in hp and " " not in hp else ""
            r += [ew if any(v is not None for v in ew) else None,
                  [n(m.get(f"class_cnt_{a}")) or 0 for a in CL],
                  [n(m.get(f"child_cnt_{a}")) or 0 for a in CL],
                  (m.get("crspec") or "").strip(),
                  (m.get("crtelno") or "").strip(),
                  hp]
        d["cols"] = cols + EXTRA
        json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print(f"{sd}: {hit}/{len(d['rows'])}곳 원본 연결", flush=True)


if __name__ == "__main__":
    main()
