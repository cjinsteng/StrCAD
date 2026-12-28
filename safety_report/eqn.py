# -*- coding: utf-8 -*-
"""한글 수식 글("{a} over {b}") → 브라우저가 그리는 수식(MathML)      mathml("V _{s} = {A _{v} f} over {s}")

모르는 낱말은 글자 그대로 보임.  새 기호는 SIGN 에, 새 꾸밈은 HAT 에 더하면 됨
"""
import re
from html import escape

GREEK = dict(zip("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau upsilon phi chi psi omega".split(), "αβγδεζηθικλμνξοπρστυφχψω"))
SIGN = {**GREEK, **{k.upper(): v.upper() for k, v in GREEK.items()}, **{k.capitalize(): v.upper() for k, v in GREEK.items()},
        "LEQ": "≤", "leq": "≤", "le": "≤", "GEQ": "≥", "geq": "≥", "ge": "≥", "NEQ": "≠", "neq": "≠", "ne": "≠", "TIMES": "×", "times": "×", "CDOT": "·", "cdot": "·", "DIV": "÷", "DIVIDE": "÷", "div": "÷", "+-": "±", "-+": "∓", "PLUSMINUS": "±", "BULLET": "•", "bullet": "•",
        "inf": "∞", "INF": "∞", "infinity": "∞", "INFINITY": "∞", "partial": "∂", "PARTIAL": "∂", "TRIANGLE": "△", "SUCC": "≻", "PREC": "≺", "ELL": "ℓ", "ell": "ℓ", "approx": "≈", "APPROX": "≈", "sim": "∼", "SIM": "∼", "cong": "≅", "CONG": "≅", "equiv": "≡", "EQUIV": "≡", "to": "→", "TO": "→",
        "rarrow": "→", "RARROW": "⇒", "larrow": "←", "LARROW": "⇐", "cdots": "⋯", "CDOTS": "⋯", "ldots": "…", "LDOTS": "…", "vdots": "⋮", "in": "∈", "IN": "∈", "angle": "∠", "ANGLE": "∠", "DEG": "°", "deg": "°", "prop": "∝", "PROPTO": "∝", "therefore": "∴", "THEREFORE": "∴", "because": "∵", "BECAUSE": "∵",
        "CENTIGRADE": "℃", "FAHRENHEIT": "℉", "ANGSTROM": "Å", "hbar": "ℏ", "forall": "∀", "exist": "∃", "nabla": "∇", "<=": "≤", ">=": "≥", "!=": "≠", "<<": "≪", ">>": "≫", "->": "→"}
BIG = {"sum": "∑", "SUM": "∑", "prod": "∏", "PROD": "∏", "int": "∫", "INT": "∫", "dint": "∬", "oint": "∮", "OINT": "∮", "union": "⋃", "inter": "⋂", "lim": "lim", "Lim": "Lim"}
FUNC = set("sin cos tan cot sec csc sinh cosh tanh arcsin arccos arctan log ln exp max min det mod gcd".split())
HAT = {"bar": "¯", "vec": "→", "hat": "^", "check": "ˇ", "tilde": "~", "dot": "˙", "ddot": "¨", "acute": "´", "grave": "`", "under": "_"}
PRE = ("sqrt", "root", "cdot", "CDOT", "rm", "it", "bf")               # 뒤에 글자가 바로 붙어도 알아보는 낱말
TOKEN = re.compile(r'"[^"]*"|[A-Za-z]+|\d+(?:[.,]\d+)*|<=|>=|!=|<<|>>|->|\+-|-\+|\S|\s+')


def _tokens(s):
    for t in TOKEN.findall(s):
        if t.isspace():
            continue
        if t.isalpha() and t.isascii() and t not in SIGN and t not in BIG and t not in FUNC:
            p = next((x for x in PRE if t.startswith(x) and t != x), None)
            if p and not (p in ("it", "rm", "bf") and t[len(p)].islower()):
                yield p
                yield t[len(p):]
                continue
        yield t


class _Read:
    def __init__(self, s):
        self.t, self.i, self.style = list(_tokens(s)), 0, "it"

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def next(self):
        self.i += 1
        return self.t[self.i - 1]

    def row(self, *stop):
        """stop 이 나올 때까지 → 요소 목록 (over 는 바로 앞 것과 바로 뒤 것)"""
        out = []
        while self.peek() is not None and self.peek() not in stop:
            t = self.peek()
            if t in ("over", "OVER", "atop"):
                self.next()
                a, b = out.pop() if out else "<mrow></mrow>", self.item() or "<mrow></mrow>"
                b = self.script(b)
                out.append(f'<mfrac{" linethickness=0" if t == "atop" else ""}>{a}{b}</mfrac>')
                continue
            x = self.item()
            if x is not None:
                out.append(self.script(x))
        return out

    def script(self, x):
        """뒤에 붙는 _ ^ prime"""
        lo = hi = None
        while self.peek() in ("_", "^", "prime", "'", "SUB", "SUP", "sub", "sup"):
            t = self.next()
            if t in ("prime", "'"):
                hi = (hi or "") + "<mo>′</mo>"
                continue
            y = self.item() or "<mrow></mrow>"
            if t in ("_", "SUB", "sub"):
                lo = (lo or "") + y
            else:
                hi = (hi or "") + y
        if lo is None and hi is None:
            return x
        two = "munder", "mover", "munderover"
        k = two if re.match(r'<mo[^>]*>[∑∏⋃⋂]|<mo>[Ll]im', x) else ("msub", "msup", "msubsup")
        a, b = (f"<mrow>{v}</mrow>" if v is not None else "" for v in (lo, hi))
        return f"<{k[2]}>{x}{a}{b}</{k[2]}>" if a and b else f"<{k[0]}>{x}{a}</{k[0]}>" if a else f"<{k[1]}>{x}{b}</{k[1]}>"

    def group(self):
        """{ … } 또는 하나"""
        return self.item() or "<mrow></mrow>"

    def item(self):
        if self.peek() is None:
            return None
        t = self.next()
        if t == "{":
            was = self.style
            x = "".join(self.row("}"))
            self.style = was
            if self.peek() == "}":
                self.next()
            return f"<mrow>{x}</mrow>"
        if t == "}":
            return None
        if t in ("it", "rm", "bf"):
            self.style = t
            return None
        if t in ("`", "~"):
            return f'<mspace width="{".17em" if t == "`" else ".4em"}"/>'
        if t in ("sqrt", "SQRT"):
            return f"<msqrt>{self.group()}</msqrt>"
        if t in ("root", "ROOT"):
            n = self.group()
            if self.peek() in ("of", "OF"):
                self.next()
                return f"<mroot>{self.group()}{n}</mroot>"
            return f"<msqrt>{n}</msqrt>"
        if t in ("LEFT", "left"):
            a = self._fence()
            x = "".join(self.row("RIGHT", "right"))
            b = ""
            if self.peek() is not None:
                self.next()
                b = self._fence()
            return f"<mrow>{a}{x}{b}</mrow>"
        if t in ("RIGHT", "right"):
            return self._fence()
        if t in ("cases", "matrix", "pmatrix", "bmatrix", "dmatrix", "eqalign", "pile", "lpile", "rpile", "CASES", "MATRIX") and self.peek() == "{":
            self.next()
            rows, cell = [[]], []
            while True:
                cell += self.row("}", "#", "&")
                e = self.next() if self.peek() is not None else "}"
                rows[-1].append("".join(cell))
                cell = []
                if e == "}":
                    break
                if e == "#":
                    rows.append([])
            a, b = {"cases": "{ ", "CASES": "{ ", "pmatrix": "()", "bmatrix": "[]", "dmatrix": "||"}.get(t, "  ")
            m = "<mtable" + (' columnalign="left"' if t in ("cases", "CASES", "eqalign", "lpile") else "") + ">" + "".join("<mtr>" + "".join(f"<mtd>{c}</mtd>" for c in r) + "</mtr>" for r in rows) + "</mtable>"
            return f'<mrow>{f"<mo>{a}</mo>" if a != " " else ""}{m}{f"<mo>{b}</mo>" if b != " " else ""}</mrow>'
        if t in HAT:
            x = self.group()
            return f"<munder>{x}<mo>_</mo></munder>" if t == "under" else f'<mover accent="true">{x}<mo>{HAT[t]}</mo></mover>'
        if t in BIG:
            return f"<mo>{BIG[t]}</mo>"
        if t in FUNC:
            return f'<mi mathvariant="normal">{t}</mi>'
        if t in ("#", "&"):
            return '<mspace width=".5em"/>'
        s = SIGN.get(t, t[1:-1] if len(t) > 1 and t[0] == '"' else t)
        if s[0].isdigit():
            return f"<mn>{s}</mn>"
        if t[0] == '"' or re.match("[가-힣]", s):
            return f"<mtext>{escape(s)}</mtext>"
        if s[0].isalpha() and s not in "ℓ℃℉":
            up = self.style == "rm" or s.isupper() and t in SIGN
            st = ' style="font-weight:700"' if self.style == "bf" else ""
            return f'<mi{" mathvariant=normal" if up else ""}{st}>{s}</mi>' if len(s) == 1 else "<mrow>" + "".join(f'<mi{" mathvariant=normal" if up else ""}{st}>{c}</mi>' for c in s) + "</mrow>"
        return f'<mo{" stretchy=false" if s in "()[]|/" else ""}>{escape(s)}</mo>'

    def _fence(self):
        t = self.next() if self.peek() is not None else ""
        return "" if t in (".", "") else f"<mo>{escape({'LBRACE': '{', 'RBRACE': '}'}.get(t, t))}</mo>"


def mathml(s):
    r = _Read(s or "")
    out = []
    while r.peek() is not None:
        out += r.row()
    return f"<math>{''.join(out)}</math>"
