"""어린이집정보공개포털 OPEN API(cpmsapi030, 어린이집별 기본정보 조회)로
전국 어린이집 기본정보를 받아 시·도별 JSON(data/{시도코드}.json)으로 저장한다.

- 인증키는 환경변수 CHILDCARE_API_KEY(GitHub Secret)에서만 읽고, 어디에도 출력하지 않는다.
- 하루 호출 한도(신청 300건)를 넘지 않도록 MAX_CALLS로 제한한다.
- 휴지·폐지 시설은 제외한다(운영현황 '휴지', 또는 폐지일자가 있는 시설).
- 한 시·도의 결과가 이전 파일보다 30% 넘게 줄면 덮어쓰지 않고 report.json에 남긴다.
"""
import json, os, sys, time, datetime, gzip, urllib.request, urllib.parse
import xml.etree.ElementTree as ET

API = "http://api.childcare.go.kr/mediate/rest/cpmsapi030/cpmsapi030/request"
KEY = os.environ.get("CHILDCARE_API_KEY", "").strip()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_CALLS = 295
TYPES = ["국공립", "사회복지법인", "법인·단체등", "민간", "가정", "협동", "직장"]
TYPE_ALIAS = {"부모협동": "협동", "법인·단체": "법인·단체등", "법인단체등": "법인·단체등"}
# API가 아직 예전 시군구 코드를 쓰는 곳(2026-12-18 점검): 여주 41730, 당진 44830, 제주 49110·49130
EXTRA = {"41": ["41730"], "44": ["44830"], "50": ["49110", "49130"]}
# 조회해도 비어 있는 코드(상위 시나 예전 코드로 받음): 호출 아끼기
SKIP = {"41465", "41670", "43745", "44133", "44250", "44270", "47111", "47113", "50110", "50130"}
COLS = ["sgg", "name", "type", "cap", "cur", "lat", "lng", "bus", "cctv", "play", "staff", "addr"]
calls = 0
net_fail = 0  # 연속 연결 실패 수


def num(x, f=int):
    try:
        return f(float(x)) if f is int else round(f(x), 5)
    except (TypeError, ValueError):
        return None


def get(arcode):
    """한 시·군·구를 조회해 (상태, item 목록)을 돌려준다."""
    global calls, net_fail
    if net_fail >= 6:
        return "NETDOWN", []
    q = urllib.parse.urlencode({"key": KEY, "arcode": arcode, "stcode": ""})
    for attempt in range(3):
        if calls >= MAX_CALLS:
            return "LIMIT", []
        calls += 1
        try:
            with urllib.request.urlopen(f"{API}?{q}", timeout=30) as r:
                body = r.read().decode("utf-8", "replace")
            net_fail = 0
            break
        except Exception as e:  # 주소(키 포함)는 출력하지 않는다
            net_fail += 1
            print(f"  {arcode}: 연결 실패 {type(e).__name__} {getattr(e, 'reason', '')} (시도 {attempt + 1})", flush=True)
            if net_fail >= 6:
                return "NETDOWN", []
            time.sleep(5 * (attempt + 1))
    else:
        return "NET", []
    for code in ("INFO-100", "INFO-300", "INFO-400", "ERROR-100", "ERROR-200"):
        if code in body:
            return code, []
    if "INFO-200" in body:
        return "EMPTY", []
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return "PARSE", []
    items = [{c.tag.strip().lower(): (c.text or "").strip() for c in it} for it in root.iter("item")]
    return "OK", items


def main():
    if not KEY:
        sys.exit("CHILDCARE_API_KEY가 없습니다. 저장소 Settings → Secrets에 등록하세요.")
    RG = json.load(open(os.path.join(ROOT, "regions.json"), encoding="utf-8"))
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d")
    report = {"run": today, "calls": 0, "sido": {}, "empty": [], "errors": [], "unmapped": 0}
    stop = None

    for sd, (sdname, sggs) in RG.items():
        path = os.path.join(ROOT, "data", f"{sd}.json")
        if os.path.exists(path) and json.load(open(path, encoding="utf-8")).get("fetched") == today:
            print(f"{sd} {sdname}: 오늘 이미 받음, 건너뜀", flush=True)  # 중간에 멈춘 뒤 다시 돌릴 때 호출 아끼기
            continue
        names = {nm: code for code, nm in sggs}
        queries = [code for code, _ in sggs if code not in SKIP]
        queries += sorted({c[:4] + "0" for c, nm in sggs if " " in nm})  # 구가 있는 시 단위 코드
        queries += EXTRA.get(sd, [])
        raw = []
        rows, seen, base = [], set(), ""
        for ar in queries:
            st, items = get(ar)
            if st in ("INFO-100", "INFO-300", "INFO-400", "LIMIT", "NETDOWN"):
                stop = st
                break
            if st != "OK":
                (report["empty"] if st == "EMPTY" else report["errors"]).append(f"{ar}:{st}")
                continue
            for x in items:
                if x.get("crstatusname") == "휴지" or x.get("crabldt"):
                    continue
                key = x.get("stcode") or (x.get("crname"), x.get("craddr"))
                if key in seen:
                    continue
                seen.add(key)
                raw.append(x)
                addr = x.get("craddr", "")
                # 시군구는 주소로 정한다(응답의 시군구명이 비어 오고, 예전 코드로 묶여 오는 곳이 있음)
                toks = set(addr.split()[:4])
                cand = sorted(((len(nm), c) for nm, c in names.items() if all(t in toks for t in nm.split())), reverse=True)
                code = cand[0][1] if cand else (ar if ar in names.values() else None)
                if not code:
                    report["unmapped"] += 1
                    continue
                t = TYPE_ALIAS.get(x.get("crtypename", ""), x.get("crtypename", ""))
                if addr.startswith(sdname):
                    addr = addr[len(sdname):].strip()
                base = max(base, x.get("datastdrdt", ""))
                la, lo = num(x.get("la"), float), num(x.get("lo"), float)
                if la and lo and la > lo:  # 위도·경도가 뒤바뀐 경우 바로잡기
                    la, lo = lo, la
                rows.append([code, x.get("crname", ""), TYPES.index(t) if t in TYPES else -1,
                             num(x.get("crcapat")), num(x.get("crchcnt")),
                             la, lo,
                             1 if x.get("crcargbname") == "운영" else 0,
                             num(x.get("cctvinstlcnt")), num(x.get("plgrdco")), num(x.get("chcrtescnt")), addr])
            time.sleep(1)
        if stop:
            break
        prev = 0
        if os.path.exists(path):
            prev = len(json.load(open(path, encoding="utf-8")).get("rows", []))
        info = {"rows": len(rows), "prev": prev}
        if not rows or (prev and len(rows) < prev * 0.7):
            info["kept_previous"] = True
        else:
            b = base.replace("-", "")
            b = f"{b[:4]}-{b[4:6]}-{b[6:8]}" if len(b) >= 8 else today
            rows.sort(key=lambda r: (r[0], r[1]))
            json.dump({"sido": sd, "base": b, "fetched": today,
                       "src": "어린이집정보공개포털 보육정보공개 API · 어린이집별 기본정보 조회",
                       "org": "교육부", "mgr": "한국사회보장정보원", "cycle": "매달 3일 자동 수집",
                       "lic": "저작자와 출처를 표시하면 비영리 목적의 변경 및 자유이용 허락",
                       "types": TYPES, "cols": COLS, "rows": rows},
                      open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        info["missing"] = [nm for c, nm in sggs if c not in {r[0] for r in rows}]
        report["sido"][sd] = info
        if raw and not info.get("kept_previous"):  # 전체 항목 원본(나중 기능용)
            os.makedirs(os.path.join(ROOT, "raw"), exist_ok=True)
            with gzip.open(os.path.join(ROOT, "raw", f"{sd}.json.gz"), "wt", encoding="utf-8") as g:
                json.dump(raw, g, ensure_ascii=False, separators=(",", ":"))
        print(f"{sd} {sdname}: {len(rows)}곳 (이전 {prev})", flush=True)

    report["calls"] = calls
    report["stopped"] = stop
    json.dump(report, open(os.path.join(ROOT, "data", "report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"호출 {calls}건, 중단 사유: {stop}", flush=True)
    if stop in ("INFO-100", "INFO-400"):
        sys.exit(f"인증키 문제: {stop}")


if __name__ == "__main__":
    main()
