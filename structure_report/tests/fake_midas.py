# -*- coding: utf-8 -*-
"""시험용 가짜 Midas Gen NX API 서버 (Midas 없이 midas_auto 흐름 확인)

    python -m structure_report.tests.fake_midas 8765
    set MIDAS_BASE_URL=http://127.0.0.1:8765/gen
    set MIDAS_MAPI_KEY=test
    python -m structure_report midas <자료 폴더>

5층 + 지하1층 RC 건물. 응답 모양은 MIDAS 공식 SDK(midas-gen · midas-civil)가 읽는 모양을 따랐고,
값은 지어낸 것이다. 실제 Midas 의 열 이름과 다를 수 있어 midas_auto 는 열을 이름 일부로 찾는다.
"""
import base64
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STORIES = [("B1", -3.5), ("1F", 0.0), ("2F", 4.5), ("3F", 7.5), ("4F", 10.5), ("5F", 13.5), ("Roof", 16.5)]
KEY = "test"


def _png(text, size=(640, 400)):
    try:
        from PIL import Image, ImageDraw
        im = Image.new("RGB", size, (235, 240, 248))
        d = ImageDraw.Draw(im)
        d.rectangle([20, 20, size[0] - 20, size[1] - 20], outline=(30, 42, 68), width=3)
        d.text((40, 40), text, fill=(30, 42, 68))
        b = io.BytesIO()
        im.save(b, "PNG")
        return b.getvalue()
    except ImportError:          # 1x1 PNG
        return base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAwS2OUAAAAABJRU5ErkJggg==")


class State:
    def __init__(self):
        self.calls = []
        self.unit = {"1": {"FORCE": "TONF", "DIST": "M", "HEAT": "KCAL", "TEMPER": "C"}}
        self.analysed = False
        self.opened = None


DB = {
    "STOR": {str(i + 1): {"STORY_NAME": n, "STORY_LEVEL": lv, "bFLOOR_DIAPHRAGM": True} for i, (n, lv) in enumerate(STORIES)},
    "MATL": {"1": {"TYPE": "CONC", "NAME": "C30", "PARAM": [{"P_TYPE": 1, "STANDARD": "KS19(RC)", "CODE": "", "DB": "C30",
                                                            "R_DB": "SD500"}]},
             "2": {"TYPE": "STEEL", "NAME": "SM355", "PARAM": [{"P_TYPE": 1, "STANDARD": "KS19(S)", "DB": "SM355"}]}},
    "STLD": {"1": {"NO": 1, "NAME": "DL", "TYPE": "D"}, "2": {"NO": 2, "NAME": "LL", "TYPE": "L"},
             "3": {"NO": 3, "NAME": "WX", "TYPE": "W"}, "4": {"NO": 4, "NAME": "WY", "TYPE": "W"},
             "5": {"NO": 5, "NAME": "EX", "TYPE": "E"}, "6": {"NO": 6, "NAME": "EY", "TYPE": "E"}},
    "LCOM-GEN": {"1": {"NAME": "LCB1", "vCOMB": [{"ANAL": "ST", "LCNAME": "DL", "FACTOR": 1.4}]},
                 "2": {"NAME": "LCB2", "vCOMB": [{"ANAL": "ST", "LCNAME": "DL", "FACTOR": 1.2},
                                                 {"ANAL": "ST", "LCNAME": "LL", "FACTOR": 1.6}]}},
    "SPLC": {"1": {"NAME": "RX", "DIR": 0, "ANGLE": 0, "SCALE": 1}, "2": {"NAME": "RY", "DIR": 0, "ANGLE": 90, "SCALE": 1}},
    "EIGV": {"1": {"TYPE": "LANCZOS", "iFREQ": 6}},
}

PERIODS = [0.812, 0.745, 0.611, 0.254, 0.231, 0.190]
MASS = [(68.1, 0.2, 1.1), (0.3, 70.5, 0.4), (1.5, 0.6, 69.0), (14.2, 0.1, 0.3), (0.2, 13.9, 0.2), (0.4, 0.3, 14.1)]


def _table(arg):
    tt = arg.get("TABLE_TYPE")
    cases = arg.get("LOAD_CASE_NAMES") or []
    if tt == "EIGENVALUEMODE":
        ev = {"HEAD": ["Mode", "Frequency (rad/sec)", "Frequency (cycle/sec)", "Period (sec)", "Tolerance"],
              "DATA": [[i + 1, 2 * 3.14159 / p, 1 / p, p, 0] for i, p in enumerate(PERIODS)]}
        sx = sy = sz = 0.0
        rows = []
        for i, (x, y, z) in enumerate(MASS):
            sx, sy, sz = sx + x, sy + y, sz + z
            rows.append([i + 1, x, sx, y, sy, 0, 0, 0, 0, 0, 0, z, sz])
        mp = {"HEAD": ["Mode", "TRAN-X MASS(%)", "TRAN-X SUM(%)", "TRAN-Y MASS(%)", "TRAN-Y SUM(%)", "TRAN-Z MASS(%)",
                       "TRAN-Z SUM(%)", "ROTN-X MASS(%)", "ROTN-X SUM(%)", "ROTN-Y MASS(%)", "ROTN-Y SUM(%)",
                       "ROTN-Z MASS(%)", "ROTN-Z SUM(%)"], "DATA": rows}
        return {"SS_Table": {"SUB_TABLES": [{"EIGENVALUE ANALYSIS": ev},
                                            {"MODAL PARTICIPATION MASSES PRINTOUT(1)": mp}]}}
    if tt == "REACTIONG":
        data, k = [], 0
        base = {"EX": (-1850.0, 0.0), "EY": (0.0, -1790.0), "RX": (1420.0, 95.0), "RY": (88.0, 1600.0)}
        for c in cases:
            fx, fy = base.get(c.split("(")[0], (0.0, 0.0))
            for n in range(1, 5):
                k += 1
                data.append([k, n, c, fx / 4, fy / 4, 3000.0, 0, 0, 0])
        return {"SS_Table": {"HEAD": ["Index", "Node", "Load", "FX", "FY", "FZ", "MX", "MY", "MZ"], "DATA": data}}
    if tt.startswith("STORY_DISPLACEMENT"):
        c = cases[0].split("(")[0]
        top = {"WX": 0.0123, "WY": 0.0141}.get(c, 0.001)
        data = [[n, lv, top * max(lv, 0) / 16.5, top * max(lv, 0) / 16.5 * 0.9] for n, lv in reversed(STORIES)]
        return {"SS_Table": {"HEAD": ["Story", "Level", "Max. Displacement", "Avg. Displacement"], "DATA": data}}
    if tt.startswith("STORY_DRIFT"):
        c = cases[0].split("(")[0]
        mx = {"RX": 0.0021, "RY": 0.0024}.get(c, 0.001)
        data = [[n, lv, 3.0, mx * (0.6 + 0.1 * i) * 3.0, mx * (0.6 + 0.1 * i), 0.015, "OK"]
                for i, (n, lv) in enumerate(STORIES[1:-1])]
        return {"SS_Table": {"HEAD": ["Story", "Level", "Story Height", "Drift", "Drift Ratio", "Allowable Ratio",
                                      "Remark"], "DATA": data}}
    return {"message": f"unknown table {tt}"}


def make_handler(state):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, obj, code=200):
            b = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(n) or b"{}") if n else {}

        def _route(self, method):
            if self.headers.get("MAPI-Key") != KEY:
                return self._send({"message": "invalid key"}, 401)
            path = self.path.split("/gen", 1)[-1]
            body = self._body() if method in ("POST", "PUT") else {}
            state.calls.append((method, path, body))
            low = path.lower()
            if low.startswith("/db/"):
                name = path[4:].upper()
                if name == "UNIT":
                    if method == "PUT":
                        state.unit = {str(k): v for k, v in body["Assign"].items()}
                    return self._send({"UNIT": state.unit})
                if name in DB:
                    return self._send({name: DB[name]})
                return self._send({"message": f"no {name}"})
            if low == "/doc/open":
                state.opened = body.get("Argument")
                return self._send({"message": "MIDAS GEN NX command complete"})
            if low == "/doc/anal":
                state.analysed = True
                return self._send({"message": "MIDAS GEN NX command complete"})
            if low == "/doc/save":
                return self._send({"message": "MIDAS GEN NX command complete"})
            if low == "/post/table":
                if not state.analysed:
                    return self._send({"error": {"message": "Analysis results do not exist"}})
                return self._send(_table(body["Argument"]))
            if low == "/view/capture":
                a = body["Argument"]
                g = a.get("RESULT_GRAPHIC") or {}
                txt = f"{a.get('SET_MODE')} {g.get('CURRENT_MODE', 'MODEL')} {g.get('LOAD_CASE_COMB', {}).get('NAME', '')}"
                return self._send({"base64String": base64.b64encode(_png(txt)).decode()})
            if low == "/ope/projectstatus":
                return self._send({"message": "not supported"})
            return self._send({"message": f"unknown {path}"}, 404)

        def do_GET(self):
            self._route("GET")

        def do_POST(self):
            self._route("POST")

        def do_PUT(self):
            self._route("PUT")
    return H


def serve(port=0):
    """(서버, 상태, base_url) — 다른 스레드에서 돌아감"""
    st = State()
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(st))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, st, f"http://127.0.0.1:{srv.server_address[1]}/gen"


if __name__ == "__main__":
    import sys
    import time
    s, _, url = serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8765)
    print(f"가짜 Midas API: {url}  (MAPI-Key: {KEY})")
    while True:
        time.sleep(3600)
