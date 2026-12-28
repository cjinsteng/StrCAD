# -*- coding: utf-8 -*-
"""[AI와 작업]을 이 PC 의 로컬 AI 로 (local_ai/).  구독 연결(ai_cli.Cli)과 같은 모양: check() · ask()

보고서와 사진이 PC 밖으로 나가지 않아 안내 확인 · 이름 가리기 · 사진 허락이 필요 없음
작은 모델이라 답의 모양을 문법으로 묶고(format), 할 수 있는 일의 목록을 글로 한 번 더 줌(GUIDE)
"""
import hashlib
import json

import local_ai as LA

from .ai_cli import HOW, Cli, Unlinked, flat
from .draft import DraftError

OUT, STEPS = 6000, (32768, 65536, 131072)                     # 답의 길이 · 한 번에 읽는 길이(토큰).  길수록 메모리를 더 씀
GUIDE = "\n\npropose_edits 하나의 칸: kind 할 일, target 고칠 자리의 번호, text 들어갈 글, value 값, rows 표의 글, why 한 줄 까닭. 안 쓰는 칸은 빈 글이나 []. kind 는 다음 가운데 하나입니다.\n" + "- {kinds}\n\n사진은 '이 사진을 보고 적은 것'으로만 압니다. 거기에 없는 것은 사진에서 확인되지 않는다고 하세요. 사진 이름으로 내용을 짐작하지 마세요. 표를 넣을 때는 rows 에 제목 줄과 내용 줄을 모두 채웁니다. 요청하지 않은 것은 고치지 마세요. 답은 반드시 한국어로만 씁니다."

LOOK = "건설현장 점검 사진일 수도 있고 아닐 수도 있습니다. 실제로 보이는 것만 두세 문장으로 적으세요. 물체, 재료, 위치, 눈에 띄는 상태와 글씨를 적고, 보이지 않는 것이나 안전한지 아닌지는 적지 마세요."
SAY = {"type": "object", "properties": {"say": {"type": "string"}}, "required": ["say"]}


class Local(Cli):
    name, inside, most = "로컬 AI", True, 8

    def __init__(self, tools):
        super().__init__(tools)
        kinds = tools[1]["input_schema"]["properties"]["edits"]["items"]["properties"]["kind"]["description"]
        self.guide = GUIDE.replace("{kinds}", kinds.replace(" / ", "\n- "))      # 정기점검과 안전진단이 할 수 있는 일이 다름
        self.ctx, self.got, self.n, self.seen = 0, [], LA.JOB.n, {}      # seen = 사진마다 보고 적은 글

    def fresh(self):
        """앞서 본 뒤로 새로 받은 모델이 있나"""
        n, self.n = self.n, LA.JOB.n
        return n != self.n

    def view(self):
        """화면의 모델 목록"""
        s, job = LA.spec(), LA.JOB.view()
        return {"spec": s, "job": job, "now": self.now(), "models": [dict(m, fit=LA.fit(m, s), best=m["id"] == LA.best(s), have=m["id"] in self.got) for m in LA.MODELS]}

    def now(self):
        i = LA.load().get("model")
        return i if i in self.got else self.got[0] if self.got else ""

    def check(self):
        try:
            v = LA.ready()
            self.got = LA.have() if v else []
        except LA.LocalError as e:
            return {"ok": False, "need": "model", "cmd": "", "why": str(e)}
        if v and v < LA.OLDEST:
            return {"ok": False, "need": "model", "cmd": "", "why": "로컬 AI 실행기(Ollama)가 오래된 판입니다. 모델을 고르면 새 판으로 바꾼 뒤 이어집니다."}
        m = LA.model(self.now())
        return {"ok": True, "need": "", "api": False, "plan": f"로컬 AI · {m['n']}"} if m else {"ok": False, "need": "model", "cmd": ""}

    def do(self, name, i):
        """모델 받기 · 고르기 · 지우기"""
        if name == "pull":
            LA.JOB.start(i)
        elif name == "pick" and i in self.got:
            LA.save(model=i)
            LA.JOB.clear()
        elif name == "drop" and i in self.got:
            try:
                LA.drop(i)
            except LA.LocalError as e:
                raise DraftError(str(e)) from None
            self.got.remove(i)
            LA.JOB.clear()

    def look(self, b64, started):
        """사진 한 장만 따로 보여 주고 보이는 것을 적게 함.
        보고서와 함께 주면 작은 모델은 사진을 보지 않고 사진 이름만으로 지어냄 (2026-12 Gemma 4 E2B · E4B 로 확인)"""
        k = hashlib.sha1(b64.encode()).hexdigest()
        if k not in self.seen:
            t = LA.chat(self.now(), "당신은 사진에 보이는 것만 적는 사람입니다. 한국어로 답합니다.", [{"role": "user", "content": LOOK, "images": [b64]}], SAY, self.ctx or STEPS[0], 600, started)
            self.seen[k] = json.loads(t)["say"].strip() or "알아볼 수 없음"
        return self.seen[k]

    def ask(self, system, hist, started):
        try:
            msgs = []
            for m in hist:                                    # 사진 자리에는 따로 보고 적은 글을 넣음
                msgs.append({"role": m["role"], "content": "\n".join(f"(이 사진을 보고 적은 것: {self.look(b['source']['data'], started)})" if b["type"] == "image" else b["text"] for b in flat([m])[1:])})
            sy = system + HOW + self.guide
            need = int(0.95 * (len(sy) + sum(len(m["content"]) for m in msgs))) + OUT
            fit = next((n for n in STEPS if n >= max(need, self.ctx)), 0)
            if not fit:
                raise DraftError("보고서나 대화가 길어 이 모델이 한 번에 읽을 수 없습니다. [새 대화]를 누르고, 그래도 안 되면 다른 연결을 써 주세요.")
            self.ctx = fit                                    # 줄이면 모델을 다시 켜야 해서 늘리기만 함
            t = LA.chat(self.now(), sy, msgs, self.schema, fit, OUT, started)
        except LA.Gone as e:
            raise Unlinked(str(e)) from None
        except LA.LocalError as e:
            raise DraftError(str(e)) from None
        except LA.Stopped:
            raise DraftError("멈췄습니다.") from None
        except (ValueError, KeyError, AttributeError):
            raise DraftError("사진을 보고 적은 답이 형식에 맞지 않았습니다. 다시 요청해 주세요.") from None
        try:
            return self._fit(json.loads(t)), 0.0
        except ValueError:
            raise DraftError("AI 의 답이 형식에 맞지 않았습니다. 다시 요청하거나 더 큰 모델로 바꿔 주세요.") from None
