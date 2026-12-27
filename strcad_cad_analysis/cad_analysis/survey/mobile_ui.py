"""휴대폰·패드 연동 — 조사 파일(.strsv) 내보내기/불러오기 · 원본 사진 · Wi-Fi 연결 · 검토자 협업. BDOI Manager 만 씀 (survey/bdoi_app.py)

파일을 읽고 합치는 일은 link/sync.py. 이 파일은 버튼과 창, 그리고 불러온 뒤 화면을 다시 여는 일만 함
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from cad_analysis import theme as TH
from cad_analysis.common import db
from cad_analysis.common import settings as S
from cad_analysis.survey import survey as SV
from cad_analysis.ui.dialogs import TextWindow


def import_text(rep):
    """불러온 결과(link/sync.import_package 의 report) → 안내 글"""
    t = [f"추가 {rep['added']} · 수정 {rep['updated']} · 삭제 {rep['deleted']} · 그대로 {rep.get('kept', 0)}", f"사진 {rep['photos']}장"]
    if rep.get("renumbered"):
        t.append(f"번호 겹침으로 바뀐 번호 {rep['renumbered']}건 (추가사항에 기록)")
    if rep.get("new_sheets"):
        t.append(f"새 도면 {rep['new_sheets']}장 (Works › 도면보기 에서 열기)")
    if rep.get("sketches"):
        t.append(f"스케치 {rep['sketches']}건")
    if rep.get("missing"):
        t.append(f"\n내용이 없어 만들지 못한 도면: {', '.join(rep['missing'])}")
    if rep.get("no_image"):
        t.append(f"\n바탕 그림이 없는 도면: {', '.join(rep['no_image'])}\n"
                 "휴대폰에서 그 도면을 한 번 연 뒤 다시 내보내면 채워집니다.")
    if rep.get("failed"):
        t.append("\n가져오지 못한 도면 (나머지는 가져왔습니다):\n" + "\n".join(rep["failed"]))
    return "\n".join(t)


class MobileMixin:
    # ------------------------------------------------------------------ 파일
    def _mobile_ready(self):
        if not self.res or self.db_id is None:
            messagebox.showinfo("모바일", "먼저 DB에 저장하세요.\n(같은 프로젝트로 저장된 도면이 모두 휴대폰으로 갑니다)",
                                parent=self.root)
            return False
        if not self._confirm_discard():
            return False
        if self.dirty:
            return False
        return True

    def mobile_export(self):
        if not self._mobile_ready():
            return
        from cad_analysis.link import sync
        n = len(db.project_sheets(self.project))
        fname = f"{self.project or '현장조사'}_현장조사.strsv"
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".strsv", initialfile=fname,
                                            filetypes=[("현장조사 파일", "*.strsv")],
                                            title=f"모바일로 내보내기 — 도면 {n}장")
        if not path:
            return
        try:
            rep = sync.export_package(path, self.project, self.cfg, log=self.log)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("모바일로 내보내기", str(e), parent=self.root)
            return
        messagebox.showinfo("모바일로 내보내기",
                            f"도면 {rep['sheets']}장 · 검측위치 {rep['records']}개 · 사진 {rep['photos']}장\n\n{path}\n\n"
                            "이 파일을 휴대폰/패드로 옮겨(카카오톡·메일·드라이브·USB) 현장조사 앱에서 여세요.",
                            parent=self.root)

    def originals_import(self, paths=None):
        """원본 사진 불러오기 — 어플 '📷 원본 사진 따로 내보내기' 파일(.strsv, 여러 개) 또는 어플 사진 폴더 → PC 사진을 원본으로"""
        from cad_analysis.link import sync
        if not paths:
            paths = list(filedialog.askopenfilenames(parent=self.root, title="원본 사진 파일 (어플 '원본 사진 따로 내보내기')",
                                                     filetypes=[("원본 사진 파일", "*.strsv"), ("모든 파일", "*.*")]))
            if not paths:
                if not messagebox.askyesno("원본 사진 불러오기", "파일을 고르지 않았습니다.\n어플의 'StrCAD/사진' 폴더를 통째로 옮겼으면 그 폴더를 고를까요?",
                                           parent=self.root):
                    return
                d = filedialog.askdirectory(parent=self.root, title="원본 사진 폴더")
                if not d:
                    return
                paths = [d]
        bad = [p for p in paths if os.path.isfile(p) and not sync.is_originals_package(p)]
        if bad:
            messagebox.showinfo("원본 사진 불러오기", "원본 사진 파일이 아닙니다 (조사 파일은 '어플 자료 불러오기'로):\n" +
                                "\n".join(os.path.basename(p) for p in bad), parent=self.root)
            paths = [p for p in paths if p not in bad]
            if not paths:
                return
        proj = self.project or getattr(self, "bd_project", None)

        def work():
            return sync.import_originals(paths, self.cfg, project=proj, log=lambda m: self.root.after(0, self.log, m))

        def done(r):
            if isinstance(getattr(self, "_photo_cache", None), dict):
                self._photo_cache.clear()
            self.redraw()
            messagebox.showinfo("원본 사진 불러오기", f"원본으로 바꾼 사진 {r['ok']}장" +
                                (f"\n연결 못 한 사진 {r['loose']}장 → 사진 폴더 '_원본(미연결)'" if r["loose"] else "") +
                                "\n\n이제 PC에서 사진을 열면 원본이 보입니다.", parent=self.root)
        self._run_bg(work, done, f"원본 사진 불러오는 중… (파일 {len(paths)}개)")

    def _import_opts(self):
        """불러오기 설정 {project, on_new_sheet} (survey/bdoi_app.py 에서 정함)"""
        return {}

    def _import_file(self, path, **kw):
        """조사 파일 → DB. 다른 스레드에서 불러도 됨: 화면·설정을 건드리는 새 도면 표시는 모아 두었다가 _after_mobile_import 에서"""
        from cad_analysis.link import sync
        opts = dict(self._import_opts(), **kw)
        found = []
        if opts.get("on_new_sheet"):
            opts["on_new_sheet"] = lambda *a, **k: found.append((a, k))
        rep = sync.import_package(path, self.cfg, log=self.log, **opts)
        rep["_found"] = found
        return rep

    def mobile_import(self, path=None):
        """📥 어플 자료 불러오기 — 읽는 동안 화면이 멈추지 않게 뒤에서"""
        if self.busy or not self._confirm_discard():
            return
        from cad_analysis.link import sync
        path = path or filedialog.askopenfilename(parent=self.root, title="어플 자료 불러오기",
                                                  filetypes=[("현장조사 파일", "*.strsv"), ("모든 파일", "*.*")])
        if not path:
            return
        if sync.is_originals_package(path):                  # 어플 '원본 사진 따로 내보내기' 파일 → 원본 사진 불러오기
            return self.originals_import([path])

        def done(rep):
            self._after_mobile_import(rep)
            aids = rep.get("aids") or []
            if aids and self.db_id not in aids:              # 가져온 도면을 바로 열기 (바탕 그림이 있는 것 먼저)
                bad = set(rep.get("no_image") or [])
                self._open_db_id(next((a for a in aids if (db.meta(a) or ("",))[0] not in bad), aids[0]))
            warn = rep.get("failed") or rep.get("no_image") or rep.get("missing")
            (messagebox.showwarning if warn else messagebox.showinfo)("어플 자료 불러오기", import_text(rep), parent=self.root)
        self._run_bg(lambda: self._import_file(path), done, "어플 자료 불러오는 중…")

    def _after_mobile_import(self, rep):
        """불러온 뒤 — 새 도면을 Works 에 표시하고, 열어 둔 도면을 새 내용으로 다시 엶 (보던 자리는 그대로)"""
        new = self._import_opts().get("on_new_sheet")
        for a, k in rep.pop("_found", []):
            try:
                new(*a, **k)
            except Exception as ex:     # noqa: BLE001
                self.log(f"도면 분류 표시 실패: {ex}")
        S.save(self.cfg)
        self.P = SV.purposes(self.cfg)
        self.sv_purpose_cb["values"] = [k for k, v in self.P.items() if not v.get("line")]
        self._works_fill()
        if self.db_id is None or self.res is None:
            return
        if self.dirty or self._sv_edit is not None:
            if self.db_id in (rep.get("aids") or []):
                self.log("열어 둔 도면에 저장하지 않은 내용이 있어 화면은 그대로 두었습니다. 저장하면 방금 받은 내용이 덮입니다 — "
                         "받은 내용을 보려면 저장하지 말고 도면을 다시 여세요.")
                messagebox.showwarning("어플 자료 불러오기", "지금 연 도면에 저장하지 않은 내용이 있습니다.\n\n"
                                       "이대로 저장하면 방금 휴대폰에서 받은 기록이 이 도면에서 지워집니다.\n"
                                       "받은 기록을 쓰려면 저장하지 말고 도면을 다시 여세요.", parent=self.root)
            return
        view, ext, sel = (self.s, self.ox, self.oy), tuple(self.res.extents), self.sel_sv
        if self._open_db_id(self.db_id) and tuple(self.res.extents) == ext:      # 축척이 바뀐 도면은 전체보기로
            self.s, self.ox, self.oy = view
            if sel is not None and any(r["id"] == sel for r in self.res.surveys):
                self.sel_sv = sel
                self._sv_fill_form()
            self.redraw()

    def mobile_wifi(self):
        from cad_analysis.link import sync
        if getattr(self, "_link", None):
            self._link.stop()
            self._link = None
            self.wifi_btn.config(text="📶\nWi-Fi\n연결")
            self.log("Wi-Fi 연결 종료")
            return
        if not os.path.isdir(sync.MOBILE_DIR):
            messagebox.showerror("Wi-Fi 연결", f"모바일 앱 폴더가 없습니다:\n{sync.MOBILE_DIR}", parent=self.root)
            return
        link = sync.LinkServer(self.cfg, port=int(self.cfg.get("link_port", 8765)), log=self.log,
                               importer=lambda f: self._import_file(f, originals_dir=None),
                               on_imported=lambda rep: self.q.put(("call", lambda rep=dict(rep): (
                                   self._after_mobile_import(rep),
                                   self.log("휴대폰에서 받음: " + import_text(rep).replace("\n", " · "))))))
        try:
            url = link.start()
        except OSError as e:
            messagebox.showerror("Wi-Fi 연결", f"포트를 열 수 없습니다: {e}", parent=self.root)
            return
        self._link = link
        self.wifi_btn.config(text="📶\n연결 중\n(끄기)")
        self.log(f"Wi-Fi 연결: 휴대폰 브라우저에서 {url} 접속")
        TextWindow(self.root, "휴대폰 연결 (같은 Wi-Fi)",
                   f"휴대폰·패드 브라우저 주소창에 입력하세요:\n\n    {url}\n\n"
                   "· 앱 화면의 'PC에서 받기' → 이 PC에 저장된 프로젝트를 바로 엽니다.\n"
                   "· 조사 후 메뉴 › 'PC로 보내기' → 이 PC의 DB에 바로 합쳐집니다.\n"
                   "· 현장(인터넷 없음)에서 쓰려면 앱을 https 주소(예: GitHub Pages)에 올려 홈 화면에 설치하고,\n"
                   "  파일(.strsv)로 주고받으세요. (README 참고)\n\n"
                   "Windows 방화벽이 묻으면 '개인 네트워크' 허용을 눌러 주세요.", "620x330")

    # ------------------------------------------------------------------ 검토자 협업 (StrCAD 협업 서버)
    def collab_dialog(self):
        """이 PC에서 협업 서버 열기 · 서버 프로젝트를 PC DB로 가져오기 · PC 프로젝트를 서버에 올리기."""
        import json as _json
        import tempfile
        import urllib.request
        import urllib.parse
        from cad_analysis.link import collab as CB, sync
        w = tk.Toplevel(self.root)
        w.title("검토자 협업 — StrCAD 협업 서버")
        w.geometry("720x640")
        w.transient(self.root)
        st = {"token": self.cfg.get("collab_token", ""), "projects": []}
        # --- 서버 열기
        f1 = ttk.LabelFrame(w, text=" ① 이 PC를 협업 서버로 (회사 PC·서버에서 켜 두기) ", padding=8)
        f1.pack(fill="x", padx=10, pady=(10, 6))
        r = ttk.Frame(f1)
        r.pack(fill="x")
        ttk.Label(r, text="포트").pack(side="left")
        port = tk.StringVar(value=str(self.cfg.get("collab_port", 8780)))
        ttk.Entry(r, textvariable=port, width=7).pack(side="left", padx=4)
        ttk.Label(r, text="데이터 폴더").pack(side="left", padx=(10, 0))
        ddir = tk.StringVar(value=self.cfg.get("collab_dir") or os.path.join(os.path.expanduser("~"), ".strcad", "collab"))
        ttk.Entry(r, textvariable=ddir, width=34).pack(side="left", padx=4, fill="x", expand=True)
        ttk.Button(r, text="…", width=3, command=lambda: ddir.set(filedialog.askdirectory(parent=w) or ddir.get())).pack(side="left")
        info = tk.Text(f1, height=8, wrap="word", font=(TH.FAM, 9), relief="flat", background=TH.SOFT)
        btn = ttk.Button(f1, text="")

        def show():
            info.config(state="normal")
            info.delete("1.0", "end")
            srv = getattr(self, "_collab", None)
            if srv:
                info.insert("end", "● 서버 켜짐\n")
                for u in srv.urls():
                    info.insert("end", f"   주소: {u}\n")
                info.insert("end", f"   팀 코드: {srv.team_code}   (가입할 때 필요 · 처음 가입한 사람이 관리자)\n"
                            "   휴대폰: 앱 › 메뉴 › 👥 협업 › 위 주소 입력 → 가입/로그인\n"
                            "   현장(모바일 데이터)에서: 이 PC에서  cloudflared tunnel --url http://localhost:" + str(srv.port) +
                            "  → 나오는 https://….trycloudflare.com 주소를 앱에 입력 (README 참고)\n"
                            "   ※ 이 창·프로그램을 닫으면 서버도 꺼집니다. 계속 켜 두려면 collab_server.py 로 실행")
                btn.config(text="서버 끄기")
            else:
                info.insert("end", "○ 꺼져 있음 — [서버 켜기]를 누르면 같은 Wi-Fi·사내망 휴대폰이 접속할 수 있습니다.\n"
                            "   데이터(계정·기록·사진)는 위 데이터 폴더에 저장됩니다.")
                btn.config(text="서버 켜기")
            info.config(state="disabled")

        def toggle():
            srv = getattr(self, "_collab", None)
            if srv:
                srv.stop()
                self._collab = None
                self.log("협업 서버 끔")
            else:
                try:
                    self._collab = CB.CollabServer(ddir.get(), int(port.get()), log=lambda m: self.q.put(("call", lambda: self.log(m)))).start()
                except OSError as e:
                    messagebox.showerror("협업 서버", f"포트를 열 수 없습니다: {e}", parent=w)
                    return
                self.cfg["collab_port"], self.cfg["collab_dir"] = int(port.get()), ddir.get()
                S.save(self.cfg)
                self.log(f"협업 서버 켬: {self._collab.urls()[0]} · 팀 코드 {self._collab.team_code}")
            show()
        btn.config(command=toggle)
        btn.pack(anchor="w", pady=4)
        info.pack(fill="x")
        show()
        # --- 서버 ↔ PC
        f2 = ttk.LabelFrame(w, text=" ② 협업 서버 ↔ 이 PC DB ", padding=8)
        f2.pack(fill="both", expand=True, padx=10, pady=6)
        g = ttk.Frame(f2)
        g.pack(fill="x")
        url = tk.StringVar(value=self.cfg.get("collab_url") or f"http://localhost:{port.get()}/")
        uid_ = tk.StringVar(value=self.cfg.get("collab_login", ""))
        pw = tk.StringVar()
        for i, (lab, var, show_) in enumerate((("서버 주소", url, ""), ("아이디", uid_, ""), ("비밀번호", pw, "*"))):
            ttk.Label(g, text=lab).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Entry(g, textvariable=var, show=show_, width=48).grid(row=i, column=1, sticky="ew", pady=2)
        g.columnconfigure(1, weight=1)
        lb = tk.Listbox(f2, height=8, font=(TH.FAM, 10))
        msg = ttk.Label(f2, text="", foreground=TH.NAVY_L)

        def api(path, body=None, raw=None, binary=False):
            base = url.get().strip()
            if not base.startswith("http"):
                base = "http://" + base
            base = base.rstrip("/") + "/"
            data = raw if raw is not None else (_json.dumps(body).encode() if body is not None else None)
            rq = urllib.request.Request(base + path, data=data, method="POST" if data is not None else "GET")
            if st["token"]:
                rq.add_header("Authorization", "Bearer " + st["token"])
            if body is not None:
                rq.add_header("Content-Type", "application/json")
            try:
                with urllib.request.urlopen(rq, timeout=120) as resp:
                    b = resp.read()
                    return b if binary else _json.loads(b.decode("utf-8") or "{}")
            except urllib.error.HTTPError as e:
                try:
                    raise RuntimeError(_json.loads(e.read().decode("utf-8")).get("error") or str(e))
                except ValueError:
                    raise RuntimeError(str(e))

        def login():
            try:
                r = api("api/login", {"login": uid_.get().strip(), "password": pw.get()})
            except Exception as e:      # noqa: BLE001
                msg.config(text=f"로그인 실패: {e}")
                return False
            st["token"] = r["token"]
            self.cfg.update(collab_token=r["token"], collab_url=url.get().strip(), collab_login=uid_.get().strip())
            S.save(self.cfg)
            msg.config(text=f"{r['user']['name']} 님 로그인")
            return True

        def load():
            try:
                if not st["token"] and not login():
                    return
                try:
                    ps = api("api/projects")["projects"]
                except RuntimeError:
                    if not login():
                        return
                    ps = api("api/projects")["projects"]
            except Exception as e:      # noqa: BLE001
                msg.config(text=f"서버 연결 실패: {e}")
                return
            st["projects"] = ps
            lb.delete(0, "end")
            for p in ps:
                lb.insert("end", f"{p['name']}   —  기록 {p['records']}건 · 검토자 {p['people']}명 · 도면 {p['sheets']}장 · 최근 {str(p['updated'])[:16].replace('T', ' ')}")
            msg.config(text=f"프로젝트 {len(ps)}개")

        def pull():
            sel = lb.curselection()
            if not sel:
                msg.config(text="가져올 프로젝트를 고르세요")
                return
            p = st["projects"][sel[0]]
            if not self._confirm_discard():
                return
            try:
                data = api(f"api/package?project={p['id']}", binary=True)
                fd, tmp = tempfile.mkstemp(suffix=".strsv")
                with os.fdopen(fd, "wb") as f:
                    f.write(data)
                try:
                    rep = self._import_file(tmp)
                finally:
                    os.remove(tmp)
            except Exception as e:      # noqa: BLE001
                messagebox.showerror("협업 서버에서 가져오기", str(e), parent=w)
                return
            self._after_mobile_import(rep)
            messagebox.showinfo("협업 서버에서 가져오기", f"'{p['name']}'\n" + import_text(rep), parent=w)

        def push():
            if not self.project or self.db_id is None:
                messagebox.showinfo("협업 서버에 올리기", "먼저 DB에 저장된 프로젝트를 여세요.", parent=w)
                return
            try:
                if not st["token"] and not login():
                    return
                fd, tmp = tempfile.mkstemp(suffix=".strsv")
                os.close(fd)
                sync.export_package(tmp, self.project, self.cfg, log=self.log)
                with open(tmp, "rb") as f:
                    data = f.read()
                os.remove(tmp)
                r = api("api/projects?name=" + urllib.parse.quote(self.project), raw=data)
            except Exception as e:      # noqa: BLE001
                messagebox.showerror("협업 서버에 올리기", str(e), parent=w)
                return
            messagebox.showinfo("협업 서버에 올리기", f"협업 프로젝트 '{r['name']}' 를 만들었습니다.\n"
                                "검토자들은 휴대폰 앱 › 👥 협업 에서 이 프로젝트를 열면 됩니다.", parent=w)
            load()

        b = ttk.Frame(f2)
        b.pack(fill="x", pady=6)
        ttk.Button(b, text="로그인 · 프로젝트 목록", command=lambda: (login() and load())).pack(side="left")
        ttk.Button(b, text="⬇ 골라서 PC DB로 가져오기", command=pull).pack(side="left", padx=6)
        ttk.Button(b, text="⬆ 지금 PC 프로젝트를 협업 프로젝트로 올리기", command=push).pack(side="left")
        lb.pack(fill="both", expand=True)
        msg.pack(anchor="w", pady=(4, 0))
        ttk.Label(f2, text="가져오기는 여러 검토자의 기록을 PC DB에 합칩니다 (휴대폰 DB 가져오기와 같음). "
                           "계정·인원 관리는 휴대폰 앱 › 👥 협업 › 인원 관리(관리자)에서 합니다.",
                  foreground="#555", wraplength=680, font=(TH.FAM, 8)).pack(anchor="w", pady=(4, 0))
        ttk.Button(w, text="닫기", command=w.destroy).pack(pady=8)
