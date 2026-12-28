# -*- coding: utf-8 -*-
"""정기점검 보고서 자료 — 어플의 [PC 프로그램용 자료](.zip) 읽기, 이 PC 에 저장, 사진 · 첨부서류 넣기.  화면 없음

어플 파일 = report.json(v 3) + photos/001.jpg …      만드는 곳: mobile/modules/insp/photo.js 의 pcFiles()
이 PC 에는 회차마다 폴더 하나: ~/.strcad/insp/<회차 번호>/report.json + photos/      (Report.d = report.json 내용)
    d = {report 표지 · 기술진, inf 보고서 정보, form 양식, secs 표, checks 항목, rate 평가, note 보완할 내용, my 직접 쓴 조사 결과, con 직접 쓴 결론,
         photos {파일: {w, h}}, put {항목: [파일 …]} 맨 앞 = 대표사진, prev 지난 회차 보완 항목,
         PC 에서 더하는 것: refs 참고자료와 붙임 · sheets 측정값 표 · acts 조치 확인서 · fixes 고친 조치 방법, state 작성 중 · 완료}
회사 정보와 사람마다의 자격은 company.json 에 기억해 다음 보고서에 채움
다시 받으면(install replace) 예전 폴더를 <회차>.old-<때> 로 남기고, PC 에서 더한 것은 새 자료에 옮김
"""
import io
import json
import os
import re
import shutil
import uuid
import zipfile
from datetime import datetime

from PIL import Image, ImageOps

FORMAT, VERSION = "strcad-insp-report", 3
DEFAULT_DIR = os.path.join(os.path.expanduser("~"), ".strcad", "insp")
LONG, TH = 2000, 700                                          # 저장하는 사진 · 화면용 사진의 긴 변 (px)
ORG_KEYS = ("orgNo", "orgAddr", "ceo", "licLead", "licAu")
MAX_FILE, MAX_ALL = 60 << 20, 2 << 30                         # 받은 파일 속 사진 하나 · 전부의 한도
WORK, DONE = "작성 중", "완료"


class DraftError(Exception):
    """화면에 그대로 보여 주는 글"""


def new_ed():
    """보고서 종이 위에서 직접 고친 것 (edit.py):  t 글 {자리: 글} · r 모양 {자리: {x, rt, al, lh, ind, li, ri, sb, sa}} (뜻은 report.py SHAPE) · x 지운 덩어리 [자리] · i 넣은 덩어리 {앞 덩어리: [덩어리]} · k 줄이나 칸을 바꾼 표 {자리: 표} · p 사진 설명 {파일: 글} ·
    m 옮긴 차례 [[자리, 그 앞에 올 자리]] · b 쪽 나눔 {자리: 1 새 쪽부터, 0 앞에 이어서} ·
    s 같은 종류 문단 모두의 모양 {글자 모양: {ind, …}} · g 쪽 여백 · 머리말 · 쪽 번호 (report.py paper()) · c 목차 {x 글, n 번호, lv 단계, off 뺀 줄, on 더 넣은 덩어리, add 손으로 넣은 줄 [{id, after}]}"""
    return {"t": {}, "r": {}, "x": [], "i": {}, "k": {}, "p": {}, "m": [], "b": {}, "s": {}, "g": {}, "c": {}}


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _jpeg(im, side):
    """사진 → 돌림 정보를 반영하고 줄인 JPEG 바이트, 너비, 높이"""
    icc = im.info.get("icc_profile")
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):                        # 비치는 곳은 흰색으로
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.getchannel("A"))
        im = bg
    elif im.mode != "RGB":
        im, icc = im.convert("RGB"), None
    im.thumbnail((side, side), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=88, icc_profile=icc)
    return b.getvalue(), im.width, im.height


# ------------------------------------------------------------------ 어플 파일 읽기
def _need(d, k, typ):
    v = d.get(k)
    if not isinstance(v, typ):
        raise DraftError("보고서 자료의 내용이 맞지 않습니다. 어플에서 다시 만들어 주세요.")
    return v


def read_zip(path):
    """→ (report.json 내용, {사진 이름: 바이트})"""
    try:
        with zipfile.ZipFile(path) as z:
            names = {i.filename: i for i in z.infolist()}
            if "report.json" not in names or names["report.json"].file_size > 20 << 20:
                raise DraftError("정기점검 보고서 자료가 아닙니다.\n어플의 [파일 만들기] › [PC 프로그램용 자료]로 만든 파일을 골라 주세요.")
            j = json.loads(z.read("report.json").decode("utf-8"))
            if not isinstance(j, dict) or j.get("format") != FORMAT:
                raise DraftError("정기점검 보고서 자료가 아닙니다.")
            if not isinstance(j.get("v"), int) or j["v"] < VERSION:
                raise DraftError("예전 어플에서 만든 자료입니다. 어플을 새 버전으로 바꾼 뒤 다시 만들어 주세요.")
            if j["v"] > VERSION:
                raise DraftError("더 새로운 어플에서 만든 자료입니다. PC 프로그램을 새 버전으로 바꿔 주세요.")
            pics, total = {}, 0
            for p in _need(j, "photos", list):
                f = p.get("file") if isinstance(p, dict) else None
                if not isinstance(f, str) or not re.fullmatch(r"photos/[0-9A-Za-z_-]+\.jpg", f) or f not in names:      # 폴더 밖으로 나가는 이름은 받지 않음
                    raise DraftError("보고서 자료에 빠진 사진이 있습니다. 어플에서 다시 만들어 주세요.")
                total += names[f].file_size
                if names[f].file_size > MAX_FILE or total > MAX_ALL:
                    raise DraftError("보고서 자료가 너무 큽니다.")
                pics[f] = z.read(f)
    except (zipfile.BadZipFile, EOFError):
        raise DraftError("파일이 깨졌거나 다 받아지지 않았습니다. 다시 받아 주세요.") from None
    except (ValueError, UnicodeDecodeError):
        raise DraftError("보고서 자료를 읽지 못했습니다. 어플에서 다시 만들어 주세요.") from None
    for k, t in (("key", str), ("report", dict), ("inf", dict), ("form", dict), ("secs", list), ("checks", list), ("rate", dict), ("note", dict), ("my", dict), ("con", dict), ("put", dict)):
        _need(j, k, t)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", j["key"]) or not j["checks"]:
        raise DraftError("보고서 자료의 내용이 맞지 않습니다. 어플에서 다시 만들어 주세요.")
    return j, pics


def _state(j, pics):
    """어플 자료 → PC 에 저장하는 내용"""
    rep, photos = j["report"], {}
    for f, b in pics.items():
        try:
            with Image.open(io.BytesIO(b)) as im:
                im.load()
                photos[f] = {"w": im.width, "h": im.height}
        except Exception:  # noqa: BLE001
            raise DraftError("보고서 자료에 읽을 수 없는 사진이 있습니다. 어플에서 다시 만들어 주세요.") from None
    try:
        F = j["form"]
        d = {"v": 1, "key": j["key"], "job": j.get("job") or "", "demo": bool(j.get("demo")), "by": j.get("by") or "", "at": j.get("at") or "", "got": _now(), "saved": _now(), "state": WORK, "out": "",
             "report": {**{k: str(rep.get(k) or "") for k in ("site", "con", "obj", "r", "when", "act", "org", "lead")}, "men": [{"n": str(n or ""), "lic": "", "work": ""} for n in rep["men"]]},
             "inf": {k: str(v or "") for k, v in j["inf"].items()},
             "form": {**{k: str(F[k] or "") for k in ("id", "name", "stage", "stageN", "why", "basic")}, "spec": [list(map(str, x)) for x in F["spec"]], "meas": [[str(v or "") for v in x[:5]] for x in F["meas"]],
                      "sheets": [[str(x[0]), str(x[1]), int(x[2])] for x in F["sheets"]], "temp": list(F["temp"]), "care": list(map(str, F["care"])), "refs": list(map(str, F["refs"]))},
             "secs": [{k: str(s[k]) for k in ("id", "n", "h")} for s in j["secs"]],
             "checks": [{"id": str(c["id"]), "no": int(c["no"]), "sec": str(c["sec"]), "n": str(c["n"]), "q": str(c["q"]), "fix": str(c["fix"]), "say": {k: str(c["say"][k]) for k in ("양호", "보완", "해당 없음")}} for c in j["checks"]],
             "rate": {k: v for k, v in j["rate"].items() if v in ("양호", "보완", "해당 없음")}, "note": dict(j["note"]), "my": dict(j["my"]), "con": dict(j["con"]),
             "photos": photos, "put": {k: [f for f in L if f in photos] for k, L in j["put"].items()}, "prev": None,
             "sheets": {}, "acts": {}, "fixes": {}, "ed": new_ed(), "srcs": []}
        p = j.get("prev")
        if p and p.get("list"):
            d["prev"] = {"r": str(p["r"]), "act": str(p.get("act") or ""), "list": [{"id": str(o["id"]), "n": str(o["n"]), "was": str(o["was"]), "fix": str(o.get("fix") or ""), "before": o.get("before") or ""} for o in p["list"]]}
        d["refs"] = [{"n": x, "files": []} for x in d["form"]["refs"]]
    except (KeyError, TypeError, ValueError, IndexError, AttributeError):
        raise DraftError("보고서 자료의 내용이 맞지 않습니다. 어플에서 다시 만들어 주세요.") from None
    return d


# ------------------------------------------------------------------ 보고서 하나
class Report:
    def __init__(self, folder):
        self.folder = folder
        try:
            with open(os.path.join(folder, "report.json"), encoding="utf-8") as f:
                self.d = json.load(f)
        except (OSError, ValueError):
            raise DraftError("보고서를 읽지 못했습니다.") from None
        self.d.setdefault("ed", new_ed())                     # 예전 판에서 만든 보고서
        self.d.setdefault("srcs", [])
        self._pic = {}

    def file(self, name):
        return os.path.join(self.folder, *name.split("/"))

    def save(self):
        self.d["saved"] = _now()
        _write(os.path.join(self.folder, "report.json"), self.d)

    def pic(self, f):
        """사진 이름 → report.py 가 쓰는 {"key", "path", "w", "h"} (같은 사진이면 같은 dict).  없으면 None"""
        if not f or f not in self.d["photos"]:
            return None
        if f not in self._pic:
            path = self.file(f)
            if not os.path.exists(path):
                return None
            self._pic[f] = dict(self.d["photos"][f], key=f, path=path)
        return self._pic[f]

    def thumb(self, f):
        """화면용으로 줄인 사진 파일 경로 (처음 쓸 때 만듦)"""
        path = self.file(f.replace("photos/", "th/", 1))
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with Image.open(self.file(f)) as im:
                b = _jpeg(im, TH)[0]
            with open(path + ".tmp", "wb") as o:
                o.write(b)
            os.replace(path + ".tmp", path)
        return path

    def _add(self, im, side=LONG):
        b, w, h = _jpeg(im, side)
        f = f"photos/pc-{uuid.uuid4().hex[:12]}.jpg"
        os.makedirs(os.path.join(self.folder, "photos"), exist_ok=True)
        with open(self.file(f), "wb") as o:
            o.write(b)
        self.d["photos"][f] = {"w": w, "h": h}
        return f

    def add_photo(self, path):
        try:
            with Image.open(path) as im:
                return self._add(im)
        except Exception:  # noqa: BLE001
            raise DraftError(f"사진을 열지 못했습니다: {os.path.basename(path)}\nJPG 나 PNG 로 바꿔서 넣어 주세요.") from None

    def add_doc(self, path):
        """붙일 서류(PDF · 그림) → {"name", "pages": [사진 이름 …]}"""
        name = os.path.basename(path)
        if not name.lower().endswith(".pdf"):
            return {"name": name, "pages": [self.add_photo(path)]}
        import pypdfium2 as pdfium
        try:
            pdf = pdfium.PdfDocument(path)
        except Exception:  # noqa: BLE001
            raise DraftError(f"PDF 를 열지 못했습니다: {name}\n암호가 걸린 파일이면 암호를 풀어 주세요.") from None
        try:
            if len(pdf) > 100:
                raise DraftError(f"{name}: {len(pdf)}쪽입니다. 100쪽까지 붙일 수 있습니다.")
            return {"name": name, "pages": [self._add(pdf[i].render(scale=min(170 / 72, 6000 / max(pdf[i].get_size()))).to_pil().convert("RGB")) for i in range(len(pdf))]}
        finally:
            pdf.close()

    # PDF 자료: 쪽을 보여 주고, 고른 부분을 사진으로 잘라 냄
    def add_src(self, path, name):
        import pypdfium2 as pdfium
        try:
            pdf = pdfium.PdfDocument(path)
            n = len(pdf)
            pdf.close()
        except Exception:  # noqa: BLE001
            raise DraftError(f"PDF 를 열지 못했습니다: {name}\n암호가 걸린 파일이면 암호를 풀어 주세요.") from None
        f = f"src/{uuid.uuid4().hex[:12]}.pdf"
        os.makedirs(os.path.join(self.folder, "src"), exist_ok=True)
        shutil.copyfile(path, self.file(f))
        self.d["srcs"].append({"f": f, "name": name, "n": n})

    def src_page(self, i, page, dpi=110):
        """PDF 자료의 한 쪽 → PIL 그림"""
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(self.file(self.d["srcs"][i]["f"]))
        try:
            pg = pdf[page]
            return pg.render(scale=min(dpi / 72, 6000 / max(pg.get_size()))).to_pil().convert("RGB")
        finally:
            pdf.close()

    def crop_src(self, i, page, box):
        """box = 쪽 크기에 대한 비율 (왼쪽, 위, 오른쪽, 아래) → 사진 이름"""
        a, b, c, d = (min(1, max(0, float(v))) for v in box)
        if c - a < 0.02 or d - b < 0.01:
            raise DraftError("쓸 부분을 조금 더 크게 그려 주세요.")
        im = self.src_page(i, page, 300)
        return self._add(im.crop((int(a * im.width), int(b * im.height), int(c * im.width), int(d * im.height))))

    def left(self):
        """아직 어디에도 넣지 않은 사진"""
        used = {f for L in self.d["put"].values() for f in L} | {f for r in self.d["refs"] for x in r["files"] for f in x["pages"]}
        used |= {b["f"] for L in self.d["ed"]["i"].values() for b in L if b.get("f")}
        used |= {a.get(k) for a in self.d["acts"].values() for k in ("before", "after")} | {o["before"] for o in (self.d.get("prev") or {"list": []})["list"]}
        return [f for f in self.d["photos"] if f not in used]


def _write(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


# ------------------------------------------------------------------ 이 PC 의 보고서들
class Store:
    def __init__(self, folder=None):
        self.folder = folder or DEFAULT_DIR
        os.makedirs(self.folder, exist_ok=True)

    def path(self, key):
        return os.path.join(self.folder, key)

    def has(self, key):
        return os.path.exists(os.path.join(self.path(key), "report.json"))

    def open(self, key):
        return Report(self.path(key))

    def all(self):
        """저장된 보고서 (마지막에 고친 것부터). 깨진 폴더와 예전 것(.old-)은 건너뜀"""
        out = []
        for n in os.listdir(self.folder):
            if ".old-" not in n and not n.startswith(".") and self.has(n):
                try:
                    out.append(self.open(n))
                except DraftError:
                    pass
        return sorted(out, key=lambda r: r.d.get("saved") or "", reverse=True)

    def company(self):
        try:
            with open(os.path.join(self.folder, "company.json"), encoding="utf-8") as f:
                c = json.load(f)
        except (OSError, ValueError):
            c = {}
        return {"inf": dict(c.get("inf") or {}), "org": c.get("org") or "", "lic": dict(c.get("lic") or {})}

    def remember(self, R):
        """회사 정보 · 사람마다 자격을 다음 보고서에 쓰게 남김"""
        c, inf, rep = self.company(), R.d["inf"], R.d["report"]
        if R.d.get("demo"):
            return
        c["inf"].update({k: inf[k] for k in ORG_KEYS[:3] if inf.get(k)})
        c["org"] = rep["org"] or c["org"]
        pairs = [(rep["lead"], inf.get("licLead"))] + [(m["n"], m.get("lic") or ("" if i else inf.get("licAu"))) for i, m in enumerate(rep["men"])]
        c["lic"].update({n: v for n, v in pairs if n and v})
        _write(os.path.join(self.folder, "company.json"), c)

    def _fill(self, d):
        """비어 있는 칸을 같은 현장의 앞 보고서 · 회사 정보로 채움"""
        c, rep, inf = self.company(), d["report"], d["inf"]
        spec = [x[0] for x in d["form"]["spec"]]
        if not d["demo"]:
            for R in self.all():
                o = R.d
                if o["key"] == d["key"] or o.get("demo") or not rep["site"] or o["report"]["site"] != rep["site"]:
                    continue
                same = o["report"]["obj"] == rep["obj"] and o["form"]["id"] == d["form"]["id"]
                for k in ["addr", "client", "term"] + (spec if same else []):
                    if not inf.get(k) and o["inf"].get(k):
                        inf[k] = o["inf"][k]
            for k in ORG_KEYS[:3]:
                inf[k] = inf.get(k) or c["inf"].get(k, "")
            rep["org"] = rep["org"] or c["org"]
            inf["licLead"] = inf.get("licLead") or c["lic"].get(rep["lead"], "")
            for i, m in enumerate(rep["men"]):
                if not (m["lic"] or (not i and inf.get("licAu"))):
                    m["lic"] = c["lic"].get(m["n"], "")

    @staticmethod
    def _carry(old, d, src, dst):
        """다시 받을 때: PC 에서 더한 것(정보 · 자격 · 붙임 · 측정값 · 조치 확인서)을 새 자료에 옮김. 평가 · 글 · 사진은 어플 것"""
        for k, v in old["inf"].items():
            if v and not d["inf"].get(k):
                d["inf"][k] = v
        lic = {m["n"]: m for m in old["report"]["men"]}
        for m in d["report"]["men"]:
            if m["n"] in lic:
                m.update(lic=lic[m["n"]].get("lic") or "", work=lic[m["n"]].get("work") or "")
        for k in ("org", "lead"):
            d["report"][k] = d["report"][k] or old["report"][k]
        ids = {c["id"] for c in d["checks"]}
        d["refs"], d["sheets"] = old["refs"], old["sheets"]
        for k in ("acts", "fixes"):
            d[k] = {i: v for i, v in old[k].items() if i in ids}
        # PC 에서 넣은 사진(pc-…)만 가져감. 어플 사진은 번호가 바뀌었을 수 있음
        for a in d["acts"].values():
            for k in ("before", "after"):
                if a.get(k) and not a[k].startswith("photos/pc-"):
                    a[k] = ""
        for k, L in old["put"].items():
            if k in ids or k.startswith(("x-", "old-")):
                mine = [f for f in L if f.startswith("photos/pc-")]
                if mine:
                    d["put"][k] = d["put"].get(k, []) + mine
        # 종이 위에서 고친 것과 PDF 자료도 그대로. 어플 사진에 붙인 설명과 어플 사진으로 넣은 그림은 뺌
        ed = dict(new_ed(), **old.get("ed") or {})
        ed["p"] = {f: v for f, v in ed["p"].items() if f.startswith("photos/pc-")}
        ed["i"] = {k: [b for b in L if not b.get("f") or b["f"].startswith("photos/pc-")] for k, L in ed["i"].items()}
        d["ed"], d["srcs"] = ed, old.get("srcs") or []
        if os.path.isdir(os.path.join(src, "src")):
            shutil.copytree(os.path.join(src, "src"), os.path.join(dst, "src"))
        for f, v in old["photos"].items():
            if f.startswith("photos/pc-") and os.path.exists(os.path.join(src, *f.split("/"))):
                shutil.copy2(os.path.join(src, *f.split("/")), os.path.join(dst, *f.split("/")))
                d["photos"][f] = v

    def install(self, j, pics):
        """read_zip() 결과를 저장 → Report.  이미 있는 회차면 예전 것을 .old- 폴더로 남기고 바꿈"""
        d, key = _state(j, pics), j["key"]
        tmp = os.path.join(self.folder, f".in-{uuid.uuid4().hex[:8]}")
        os.makedirs(os.path.join(tmp, "photos"))
        try:
            for f, b in pics.items():
                with open(os.path.join(tmp, *f.split("/")), "wb") as o:
                    o.write(b)
            if self.has(key):
                self._carry(self.open(key).d, d, self.path(key), tmp)
            self._fill(d)
            _write(os.path.join(tmp, "report.json"), d)
            bak = None
            if os.path.exists(self.path(key)):
                bak = f"{self.path(key)}.old-{datetime.now():%Y%m%d%H%M%S}-{uuid.uuid4().hex[:4]}"
                os.replace(self.path(key), bak)
            try:
                os.replace(tmp, self.path(key))
            except OSError:
                if bak:
                    os.replace(bak, self.path(key))
                raise
        except OSError as e:
            raise DraftError(f"보고서를 저장하지 못했습니다. 열려 있는 파일을 닫고 다시 해 주세요.\n({e})") from None
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return self.open(key)

    def trash(self, key):
        """목록에서 빼기 — 지우지 않고 .old- 폴더로 이름만 바꿈"""
        os.replace(self.path(key), f"{self.path(key)}.old-{datetime.now():%Y%m%d%H%M%S}-{uuid.uuid4().hex[:4]}")

    def olds(self):
        """보관한 것(다시 받기 전 · 목록에서 뺀 것) → [(폴더 이름, Report, 보관한 때)] 새 것부터"""
        out = []
        for n in os.listdir(self.folder):
            m = re.search(r"\.old-(\d{14})-", n)
            if m and self.has(n):
                try:
                    out.append((n, self.open(n), datetime.strptime(m[1], "%Y%m%d%H%M%S").strftime("%Y-%m-%d %H:%M")))
                except (DraftError, ValueError):
                    pass
        return sorted(out, key=lambda x: x[2], reverse=True)

    def restore(self, name):
        """보관한 것을 목록으로. 지금 같은 회차가 있으면 그것을 대신 보관"""
        key = name.split(".old-")[0]
        if self.has(key):
            self.trash(key)
        os.replace(self.path(name), self.path(key))
        return key
