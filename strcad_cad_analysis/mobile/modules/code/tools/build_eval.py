#!/usr/bin/env python3
# 내진성능평가 자료 PDF → 앱 안 데이터 (앱에는 안 들어감 — 개발용 도구)
#   사용:  python3 build_eval.py <id> <PDF> "<이름>" "<기관>" "<연도>" ["메모"]   (pdftotext 필요: poppler-utils)
#   결과:  data/eval/<id>.json  = {id, name, org, year, note, n, pages:[쪽별 글], clauses:[{no, t, p}]}
#          data/eval/index.json 에 목록 추가 (앱 '내진성능평가' 화면이 읽음)
#   조항 나누기 규칙은 js/pdf.js 의 clauses() 와 같게.
import json, os, re, subprocess, sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "eval")
CL = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2}){1,4})\.?\s+([가-힣A-Za-z(][^\n]{1,60})$")
CH = re.compile(r"^\s*(제\s?\d{1,2}\s?장|부록\s?\d{1,2})\s*([가-힣A-Za-z(][^\n]{0,50})?$")


def clauses(pages):
    out, seen = [], set()
    for i, t in enumerate(pages):
        for ln in t.split("\n"):
            m = CL.match(ln) or CH.match(ln)
            if not m: continue
            no, title = re.sub(r"\s", "", m.group(1)), (m.group(2) or "").strip()
            if re.search(r"[.·…]{4,}|\s\d+\s*$", title): continue          # 목차 줄
            if no in seen: continue
            seen.add(no); out.append({"no": no, "t": title, "p": i + 1})
    return out


def main(did, pdf, name, org, year, note=""):
    txt = subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True).stdout
    txt = txt.translate(str.maketrans({"Ÿ": "·", "\uf09f": "·", "\uf0a7": "·", "\uf06c": "●", "\uf0fc": "✓"}))   # 기호 글꼴(Wingdings) 글자 바로잡기
    pages = [re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{3,}", "\n\n", p)).strip() for p in txt.split("\f")]
    if pages and not pages[-1]: pages.pop()
    doc = {"id": did, "name": name, "org": org, "year": year, "note": note, "n": len(pages), "pages": pages, "clauses": clauses(pages)}
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, did + ".json"), "w", encoding="utf-8") as f: json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    ip = os.path.join(OUT, "index.json")
    idx = json.load(open(ip, encoding="utf-8")) if os.path.exists(ip) else []
    idx = [x for x in idx if x["id"] != did] + [{k: doc[k] for k in ("id", "name", "org", "year", "note", "n")} | {"cl": len(doc["clauses"])}]
    with open(ip, "w", encoding="utf-8") as f: json.dump(idx, f, ensure_ascii=False, indent=1)
    print(did, len(pages), "쪽", len(doc["clauses"]), "조항", os.path.getsize(os.path.join(OUT, did + ".json")) // 1024, "KB")


if __name__ == "__main__":
    if len(sys.argv) < 6: sys.exit("사용: build_eval.py id PDF 이름 기관 연도 [메모]")
    main(*sys.argv[1:])
