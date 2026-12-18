"""유치원알리미 OPEN API로 전국 유치원 일반현황·통학차량을 받아 시·도별 JSON(data/kg/{시도}.json)으로 저장한다.

- 인증키는 환경변수 KINDER_API_KEY(GitHub Secret)에서만 읽고 출력하지 않는다.
- 공시 값은 바꾸지 않고 그대로 저장한다(공공누리 제3유형: 출처표시·변경금지).
- MODE=probe 이면 대구 동구(27140) 한 곳만 받아 응답 구조를 data/kg/probe.json에 남긴다.
"""
import json, os, sys, time, datetime, urllib.request, urllib.parse

KEY = os.environ.get("KINDER_API_KEY", "").strip()
MODE = os.environ.get("MODE", "full").strip() or "full"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://e-childschoolinfo.moe.go.kr/api/notice/"
PAGE = 200
calls = 0
fails = 0


def get(op, sd, sg, page=1):
    global calls, fails
    q = urllib.parse.urlencode({"key": KEY, "sidoCode": sd, "sggCode": sg, "pageCnt": PAGE, "currentPage": page})
    for a in range(3):
        calls += 1
        try:
            req = urllib.request.Request(f"{BASE}{op}.do?{q}", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                body = r.read().decode("utf-8", "replace")
            fails = 0
            return body
        except Exception as e:
            fails += 1
            print(f"  {op} {sg}: 연결 실패 {type(e).__name__} (시도 {a + 1})", flush=True)
            time.sleep(4 * (a + 1))
    return None


def items_of(body):
    """응답 JSON에서 항목 목록(사전의 배열)을 찾는다."""
    try:
        j = json.loads(body)
    except Exception:
        return None, None
    if isinstance(j, list):
        return j, j
    for k, v in j.items():
        if isinstance(v, list) and (not v or isinstance(v[0], dict)):
            return v, j
    return [], j


def all_items(op, sd, sg):
    out = []
    for page in range(1, 30):
        body = get(op, sd, sg, page)
        if body is None:
            return None
        its, _ = items_of(body)
        if its is None:
            return None
        out += its
        if len(its) < PAGE:
            break
        time.sleep(0.3)
    return out


def main():
    if not KEY:
        sys.exit("KINDER_API_KEY가 없습니다.")
    os.makedirs(os.path.join(ROOT, "data", "kg"), exist_ok=True)
    if MODE == "probe":
        res = {}
        for op in ("basicInfo2", "schoolBus", "schoolMeal"):
            body = get(op, "27", "27140")
            its, j = items_of(body or "")
            res[op] = {"top": list(j.keys()) if isinstance(j, dict) else type(j).__name__,
                       "meta": {k: v for k, v in (j or {}).items() if not isinstance(v, list)} if isinstance(j, dict) else None,
                       "n": len(its or []), "keys": list(its[0].keys()) if its else [], "sample": (its or [])[:2],
                       "raw_head": (body or "")[:300].replace(KEY, "***") if not its else ""}
            print(op, res[op]["top"], res[op]["n"], res[op]["keys"], flush=True)
        json.dump(res, open(os.path.join(ROOT, "data", "kg", "probe.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return

    RG = json.load(open(os.path.join(ROOT, "regions.json"), encoding="utf-8"))
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y-%m-%d")
    rep = {"run": today, "sido": {}, "empty": [], "errors": []}
    for sd, (sdname, sggs) in RG.items():
        names = {nm: c for c, nm in sggs}
        rows, bus, meal, seen = [], {}, {}, set()
        for code, nm in sggs:
            if fails >= 8:
                rep["errors"].append("연결이 계속 실패해 멈춤")
                break
            b = all_items("basicInfo2", sd, code)
            if b is None:
                rep["errors"].append(f"{code}:basic")
                continue
            if not b:
                rep["empty"].append(code)
            s = all_items("schoolBus", sd, code) or []
            for x in all_items("schoolMeal", sd, code) or []:
                meal[x.get("kindercode")] = {"way": x.get("mlsr_oprn_way_tp_cd"), "ntrt": x.get("ntrt_tchr_agmt_yn"),
                                             "ntrt_single": x.get("snge_agmt_ntrt_thcnt"), "ntrt_joint": x.get("cprt_agmt_ntrt_thcnt")}
            for x in s:
                bus[x.get("kindercode")] = {k: v for k, v in x.items() if k.startswith(("vhcl", "opra", "dclr", "psg"))}
            for x in b:
                k = x.get("kindercode")
                if not k or k in seen:
                    continue
                seen.add(k)
                addr = x.get("addr", "") or ""
                toks = set(addr.split()[:4])
                cand = sorted(((len(n), c) for n, c in names.items() if all(t in toks for t in n.split())), reverse=True)
                for drop in ("key", "rppnname", "ldgrname", "faxno"):  # 개인 이름·불필요 항목 빼기
                    x.pop(drop, None)
                x["_sgg"] = cand[0][1] if cand else code
                x["_bus"] = bus.get(k)
                x["_meal"] = meal.get(k)
                rows.append(x)
            time.sleep(0.3)
        if fails >= 8:
            break
        path = os.path.join(ROOT, "data", "kg", f"{sd}.json")
        prev = len(json.load(open(path, encoding="utf-8")).get("rows", [])) if os.path.exists(path) else 0
        info = {"rows": len(rows), "prev": prev, "missing": [nm for c, nm in sggs if c not in {r["_sgg"] for r in rows}]}
        if rows and not (prev and len(rows) < prev * 0.7):
            tm = sorted({str(r.get("pbnttmng", "")) for r in rows if r.get("pbnttmng")})
            json.dump({"sido": sd, "fetched": today, "timing": tm[-1] if tm else "",
                       "src": "유치원알리미 OPEN API · 일반현황·통학차량현황·급식운영현황",
                       "org": "교육부", "mgr": "한국교육학술정보원",
                       "lic": "공공누리 제3유형(출처표시, 변경금지)", "rows": rows},
                      open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        else:
            info["kept_previous"] = True
        rep["sido"][sd] = info
        print(f"{sd} {sdname}: {len(rows)}곳 (이전 {prev}) 빠짐 {info['missing'][:5]}", flush=True)
    rep["calls"] = calls
    json.dump(rep, open(os.path.join(ROOT, "data", "kg", "report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("호출", calls, flush=True)


if __name__ == "__main__":
    main()
