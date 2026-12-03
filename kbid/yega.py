"""예가방법(복수예가·단일예가·비예가)과 예가 변동폭(±2% 등)을 KBID 상세 항목과 공고문 본문·첨부에서 찾는다.

KBID 상세 화면에 값이 있으면 그것을 쓰고, 없거나 '공고문참조'이면 공고문 글에서 찾는다.
결과 {"method": "복수예가 15개 중 4개", "range": "±3%", "src": {"method": "KBID", "range": "원문"}} — 못 찾으면 "".
"""
import re

# KBID 상세 화면에서 같은 뜻으로 쓰이는 항목 이름들 (앞의 것이 우선)
METHOD_FIELDS = ["예가방법", "예가방식", "예정가격 방식", "예정가격방식", "예정가격 결정방법", "복수예가여부"]
RANGE_FIELDS = ["예가변동폭", "예가 변동폭", "예비가격 범위", "복수예비가격 범위"]

_NUM = r"(\d{1,2}(?:\.\d{1,3})?)"
_PCT = r"\s*[%％]"
_PM = r"(?:±|[+＋]\s*/?\s*[-－−])"  # ±, +/-, +- 모두


def _pct(x):
    """'2.0' → '2', '2.50' → '2.5'"""
    return re.sub(r"\.?0+$", "", x) if "." in x else x


def _fmt_range(lo, hi):
    lo, hi = _pct(lo), _pct(hi)
    if lo == hi:
        return f"±{hi}%"
    return f"-{lo}% ~ +{hi}%" if hi != "0" else f"-{lo}% ~ 0%"


def norm_method(v):
    """KBID 값 '복수예가 : 4 (추첨예가)/15 (총예가)' → '복수예가 15개 중 4개', '단수예가'·'단일' → '단일예가'."""
    v = (v or "").strip()
    if not v or "참조" in v:
        return ""
    if "복수" in v:
        pick = re.search(r"(\d+)\s*\(\s*추첨", v)
        total = re.search(r"(\d+)\s*\(\s*총", v)
        if pick and total:
            return f"복수예가 {total[1]}개 중 {pick[1]}개"
        return "복수예가"
    if re.search(r"단일|단수", v):
        return "단일예가"
    if "비예가" in v or "미작성" in v:
        return "비예가"
    return v


def norm_range(v):
    """KBID 값 '-2% ~ 2%' → '±2%', '-2% ~ 0%' 그대로, '공고문참조' → ''."""
    v = (v or "").strip()
    if not v or "참조" in v:
        return ""
    m = re.search(r"-\s*" + _NUM + _PCT + r"\s*~\s*\+?\s*" + _NUM + _PCT, v)
    if m:
        return _fmt_range(m[1], m[2])
    m = re.search(_PM + r"\s*" + _NUM + _PCT, v)
    if m:
        return f"±{_pct(m[1])}%"
    return v


# 공고문 글에서 찾기 ----------------------------------------------------------------
_YEGA_NEAR = re.compile(r"예비\s*가격|예정\s*가격|기초\s*금액|기초\s*가격|기초\s*예가|예\s*가|설계\s*가격|설계\s*금액")
_MULTI = re.compile(r"복수\s*예비\s*가격|복수\s*예가|복수\s*예정\s*가격")
_SINGLE = re.compile(r"단일\s*예가|단일\s*예정\s*가격|단일\s*예비\s*가격|단수\s*예가|단수\s*예정\s*가격|단일예가")
_NONE = re.compile(r"비\s*예가|예정\s*가격(?:을|의)?\s*(?:작성(?:을|하지|치)?\s*(?:생략|않|아니)|미작성|작성\s*생략)")
_TOTAL = re.compile(r"(\d{1,2})\s*개(?:의)?\s*(?:서로\s*다른\s*)?(?:복수\s*)?예비\s*가격|예비\s*가격\s*(\d{1,2})\s*개")
_PICK = re.compile(r"(?:가장\s*많이\s*(?:선택|추첨)\s*된|다\s*빈도\s*)\s*(\d)\s*개|(\d)\s*개(?:의)?\s*(?:복수\s*)?예비\s*가격(?:을|의)?\s*(?:산술\s*)?평균")
_RANGE_PM = re.compile(_PM + r"\s*" + _NUM + _PCT)
_RANGE_LOHI = re.compile(r"[(]?[-－−][)]?\s*" + _NUM + _PCT + r"\s*[~∼〜～]\s*[(]?[+＋]?[)]?\s*" + _NUM + _PCT)
_RANGE_HILO = re.compile(r"[(]?[+＋][)]?\s*" + _NUM + _PCT + r"\s*[~∼〜～]\s*[(]?[-－−][)]?\s*" + _NUM + _PCT)
_RANGE_UPDOWN = re.compile(r"상\s*하\s*" + _NUM + _PCT)


def method_from_text(text):
    t = text or ""
    # '복수' 말 없이 '서로 다른 15개의 예비가격을 작성'만 적힌 경우도 복수예가
    starts = [m for m in _MULTI.finditer(t)] + [m for m in _TOTAL.finditer(t) if int(m[1] or m[2]) > 1]
    for m in starts:
        win = t[max(0, m.start() - 120):m.end() + 200]
        total = _TOTAL.search(win)
        pick = _PICK.search(win)
        if total and pick:
            n, k = total[1] or total[2], pick[1] or pick[2]
            if int(k) < int(n):
                return f"복수예가 {n}개 중 {k}개"
    if starts:
        return "복수예가"
    if _SINGLE.search(t):
        return "단일예가"
    if _NONE.search(t):
        return "비예가"
    return ""


def range_from_text(text):
    """'기초금액의 ±3% 범위', '예비가격기초금액기준 ±2%', '(-)2% ~ (+)2%' 처럼 예가 말 가까이 적힌 범위."""
    t = text or ""
    for pat, kind in ((_RANGE_LOHI, "lohi"), (_RANGE_HILO, "hilo"), (_RANGE_PM, "pm"), (_RANGE_UPDOWN, "pm")):
        for m in pat.finditer(t):
            near = t[max(0, m.start() - 60):m.start()] + " " + t[m.end():m.end() + 60]
            if not _YEGA_NEAR.search(near):
                continue
            if kind == "pm":
                v = _pct(m[1])
            elif kind == "lohi":
                return _fmt_range(m[1], m[2])
            else:
                return _fmt_range(m[2], m[1])
            if 0 < float(v) <= 10:
                return f"±{v}%"
    return ""


def extract_yega(fields, info=(), *texts):
    """fields = KBID 상세 항목 {이름: 값}, info = [[이름, 값]] (하한(%)·상한(%) 등), texts = 공고문 본문·첨부 글자."""
    allf = {**dict(info or []), **(fields or {})}
    out = {"method": "", "range": "", "src": {}}
    for k in METHOD_FIELDS:
        v = norm_method(allf.get(k, ""))
        if v:
            out["method"], out["src"]["method"] = v, "KBID"
            break
    for k in RANGE_FIELDS:
        v = norm_range(allf.get(k, ""))
        if v:
            out["range"], out["src"]["range"] = v, "KBID"
            break
    if not out["range"]:
        lo = re.search(_NUM, allf.get("하한(%)", "")) if allf.get("하한(%)") else None
        hi = re.search(_NUM, allf.get("상한(%)", "")) if allf.get("상한(%)") else None
        if lo and hi:
            out["range"], out["src"]["range"] = _fmt_range(lo[1], hi[1]), "KBID"
    for t in texts:
        if not out["method"]:
            v = method_from_text(t)
            if v:
                out["method"], out["src"]["method"] = v, "원문"
        if not out["range"]:
            v = range_from_text(t)
            if v:
                out["range"], out["src"]["range"] = v, "원문"
    # 원문에서 복수예가 개수만 더 찾은 경우: KBID '복수예가'에 '15개 중 4개'를 붙인다
    if out["method"] == "복수예가":
        for t in texts:
            v = method_from_text(t)
            if v.startswith("복수예가 "):
                out["method"] = v
                break
    return out
