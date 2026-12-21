#!/usr/bin/env python3
# 기준확인 데이터 만들기 (앱에는 안 들어감 — 개발용 도구)
#   공공데이터포털 '국가건설기준' 자료 3개(JSON) → modules/code/data/ 의 catalog.json · history.json · legacy.json
#   사용:  python3 build_data.py <DOCUMENT_CONTENT.json> <DOCUMENT_HISTORY.json> <D_DOCUMENT.json>
#   - DOCUMENT_CONTENT : 현행 기준 목록 (codeType · code · name · version · updateDate)
#   - DOCUMENT_HISTORY : 기준별 제·개정 연혁 (건설기준코드 · 건설기준(판 이름) · 개정일자 · 주요내용 · 비고)
#   - D_DOCUMENT       : 코드화 이전 과거 기준 (제목 · 작성일자 · 문서내용(목차))
#   현행 목록 · 연혁은 모든 종류(KDS · KCS · 전문시방서 SMCS · LHCS · EXCS · KRCCS · KWCS · NHCS · KRACS)를 넣음.
#   연혁은 종류별 파일(history-KDS.json …)로 나눠 필요할 때만 읽음. KEEP_* 는 '허가일로 찾기' 쪽 무리(js/data.js FAMILY)와 별개.
import json, re, sys, os

# 과거 기준(D_DOCUMENT)에서 고를 제목 · 뺄 제목
LEG_IN = ("건축구조", "건축 구조", "콘크리트구조", "콘크리트 구조", "강구조", "구조물기초", "내진 설계", "건축기초구조",
          "콘크리트 표준시방서", "건축공사 표준시방서", "강구조공사 표준시방서")
LEG_OUT = ("기계", "전기", "정보통신", "철도", "댐", "도로", "농지", "LH", "서울", "주택", "고속도로", "설비")

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")


def fmt(code):  # "142052" -> "14 20 52"
    code = re.sub(r"\D", "", code)
    return " ".join(code[i:i + 2] for i in range(0, len(code), 2))


def clean(s):
    return re.sub(r"[ \t]+", " ", (s or "").replace("\r", "")).strip()


def keep(t, c):
    return bool(t) and bool(re.sub(r"\D", "", c))


def main(fc, fh, fd):
    C = json.load(open(fc, encoding="utf-8"))
    H = json.load(open(fh, encoding="utf-8"))
    D = json.load(open(fd, encoding="utf-8"))

    # 1) 현행 목록
    cat = []
    for x in C:
        t, c = x["codeType"], x["code"]
        if not keep(t, c): continue
        path = [p["name"] for p in (x.get("listParentCodes") or []) if p.get("name")]
        cat.append({"id": f"{t} {fmt(c)}", "t": t, "n": clean(x["name"]), "v": x.get("version") or "",
                    "u": (x.get("updateDate") or "")[:10], "g": path[2:] if len(path) > 2 else path})
    cat.sort(key=lambda r: r["id"])
    ids = {r["id"] for r in cat}

    # 2) 연혁 — 기준마다 판 목록 (날짜순). 같은 줄이 여러 번 있으면 하나만.
    hist = {}
    for h in H:
        code = clean(h.get("건설기준코드"))
        m = re.match(r"([A-Z]{3,5})\s*([\d ]+)", code)
        if not m: continue
        t, c = m.group(1), re.sub(r"\D", "", m.group(2))
        if not keep(t, c): continue
        key = f"{t} {fmt(c)}"
        d = (h.get("개정일자") or h.get("제정일자") or "")[:10]
        if not d: continue
        kind = "제정" if "제정" in (h.get("비고") or "") else ("폐지" if "폐지" in (h.get("비고") or "") else "개정")
        row = [d, clean(h.get("건설기준")), kind, clean(h.get("주요내용")), clean(h.get("관련단체"))]
        lst = hist.setdefault(key, [])
        if not any(r[0] == row[0] and r[1] == row[1] for r in lst): lst.append(row)
    for k in hist: hist[k].sort(key=lambda r: r[0])

    # 3) 과거 기준 (목차)
    leg = {}
    for d in D:
        t = clean(d.get("제목"))
        if not any(k in t for k in LEG_IN) or any(k in t for k in LEG_OUT): continue
        kind = {2: "설계기준", 3: "표준시방서", 4: "전문시방서"}.get(d.get("상위범주번호"), "기타")
        y = re.search(r"(19|20)\d\d", t) or re.search(r"(19|20)\d\d", d.get("작성일자") or "")
        toc = (d.get("문서내용") or "").replace("\r", "")
        r = {"id": d["문서일련번호"], "n": t, "k": kind, "y": int(y.group(0)) if y else None,
             "org": clean(d.get("기관명") or d.get("생성자")), "pdf": d.get("파일명") or "", "toc": toc.strip()}
        if not r["y"]: continue                                   # 연도 없는 묶음 제목은 빼기
        old = leg.get(t)
        if not old or len(r["toc"]) > len(old["toc"]): leg[t] = r
    leg = sorted(leg.values(), key=lambda r: (r["k"], r["n"]))

    os.makedirs(OUT, exist_ok=True)
    meta = {"source": "공공데이터포털 국가건설기준센터 건설기준 목록 · 연혁 · 과거기준 (CONTENT/HISTORY/D_DOCUMENT)",
            "built": __import__("datetime").date.today().isoformat()}
    for old in [f for f in os.listdir(OUT) if f.startswith("history")]: os.remove(os.path.join(OUT, old))
    types = sorted({k.split(" ")[0] for k in hist})
    files = [("catalog", {"meta": meta | {"types": types}, "items": cat}), ("legacy", {"meta": meta, "items": leg})]
    files += [(f"history-{t}", {"meta": meta, "codes": {k: v for k, v in hist.items() if k.startswith(t + " ")}}) for t in types]
    for name, obj in files:
        p = os.path.join(OUT, name + ".json")
        with open(p, "w", encoding="utf-8") as f: json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        print(name, os.path.getsize(p) // 1024, "KB")
    print("현행", len(cat), "· 연혁 기준", len(hist), "(현행에 없는 옛 번호", len(set(hist) - ids), ") · 과거 기준", len(leg))


if __name__ == "__main__":
    if len(sys.argv) != 4: sys.exit(__doc__ or "사용: build_data.py CONTENT.json HISTORY.json D_DOCUMENT.json")
    main(*sys.argv[1:])
