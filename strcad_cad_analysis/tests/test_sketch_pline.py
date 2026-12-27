"""(v2.122) 스케치 연속직선 · 다각형 = 끌어서 첫 직선 → 끌다 떼는 곳에 다음 점 → 완료, 아래 줄 · 왼쪽 도구창 밀기 — 어플 화면(브라우저)"""
import base64

import pytest

pytest.importorskip("playwright.sync_api")

import strsv_util as U
from test_task_file_app import browser, phone, shot  # noqa: F401


@pytest.fixture(params=[(360, 740), (1280, 800)], ids=["phone", "tab"])
def app(browser, tmp_path, request):  # noqa: F811
    pg = phone(browser, *request.param)
    pg.tag = request.node.callspec.id
    f = U.make(tmp_path / "a.strsv", [dict(name="1F", suid="s1", image=U.png())], recs=[])
    pg.evaluate("async (b) => { await openBytes(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)), 'a.strsv'); HOME.hide && HOME.hide(); }",
                base64.b64encode(open(f, "rb").read()).decode())
    pg.wait_for_function("S.db && S.sheets.length === 1")
    pg.evaluate("() => { document.querySelector('#home').classList.add('hidden'); S.penOnly = false; loadSheet(0); setMode('sketch'); }")
    pg.wait_for_timeout(300)
    yield pg
    assert not pg.errs, pg.errs
    pg.context.close()


def at(pg, x, y):
    b = pg.locator("#cv").bounding_box()
    return b["x"] + b["width"] * x, b["y"] + b["height"] * y


def drag(pg, a, b, up=True):
    pg.mouse.move(*at(pg, *a))
    pg.mouse.down()
    pg.mouse.move(*at(pg, *b), steps=5)
    if up:
        pg.mouse.up()


def pick(pg, t):
    pg.locator("#skSub button", has_text=t).click()                       # 화면 밖이면 밀어서 누름
    assert "on" in pg.locator("#skSub button", has_text=t).get_attribute("class")


N = "SK.list.length"


def done(pg):
    pg.locator("#skSub .sub-fix button", has_text="완료").click()


def test_pline(app):
    pg = app
    pick(pg, "연속직선")
    v = pg.evaluate("JSON.stringify(S.view)")
    drag(pg, (.4, .55), (.6, .55))
    assert pg.locator("#skSub .sub-fix").inner_text().startswith("✔ 완료 (2점)")
    drag(pg, (.75, .8), (.6, .75), up=False)                               # 아무 데나 눌러 끌기 → 손을 뗀 곳
    shot(pg, f"pline_{pg.tag}")
    assert "3점" not in pg.locator("#skSub").inner_text() and "mm" in pg.locator("#hint").inner_text()
    pg.mouse.up()
    drag(pg, (.6, .75), (.8, .75))
    drag(pg, (.8, .75), (.8, .6))
    pg.evaluate("SK.undo()")                                               # ↶ = 마지막 점
    assert pg.evaluate(N) == 0 and "4점" in pg.locator("#skSub").inner_text()
    done(pg)
    sk = pg.evaluate("SK.list[0]")
    assert len(sk["pts"]) == 8 and "to" not in sk and "fill" not in sk and pg.evaluate("SK.freeName(SK.list[0])") == "연속직선"
    p = sk["pts"]
    assert p[1] == p[3] and p[2] == p[4] and p[5] == p[7]                      # 직교
    assert pg.locator("#skSub .sub-fix").count() == 0 and pg.evaluate("JSON.stringify(S.view)") == v
    drag(pg, (.4, .6), (.5, .6))                                            # 완료 뒤에는 새 선
    assert "2점" in pg.locator("#skSub").inner_text() and pg.evaluate(N) == 1


def test_polygon_closes_on_first_point(app):
    pg = app
    pick(pg, "다각형")
    drag(pg, (.45, .55), (.7, .55))
    done(pg)                                                              # 점 2개로는 끝나지 않고 그대로
    assert pg.evaluate(N) == 0 and "2점" in pg.locator("#skSub").inner_text()
    drag(pg, (.7, .55), (.7, .75))
    drag(pg, (.7, .75), (.45, .75))
    shot(pg, f"poly_{pg.tag}")
    drag(pg, (.45, .75), (.452, .552))
    sk = pg.evaluate("SK.list[0]")
    assert len(sk["pts"]) == 8 and sk["fill"] is True and pg.locator("#skSub .sub-fix").count() == 0


def test_pinch_keeps_points(app):
    pg = app
    pick(pg, "연속직선")
    drag(pg, (.4, .55), (.6, .55))
    pg.evaluate("() => { SK.down(100, 300); SK.move(160, 340); SK.cancel(); }")
    assert "2점" in pg.locator("#skSub").inner_text()
    pg.evaluate("() => { SK.down(100, 300); SK.move(160, 340); SK.up(160, 340, true); }")
    assert "2점" in pg.locator("#skSub").inner_text()


def test_menus_scroll(app):
    pg = app
    pick(pg, "다각형")
    m = pg.evaluate("() => { const e = document.querySelector('#skSub .sub-scroll'); e.scrollLeft = 9999; return [e.scrollWidth, e.clientWidth, e.scrollLeft, getComputedStyle(e).overflowX]; }")
    assert m[3] == "auto" and m[2] == m[0] - m[1] and (pg.tag == "tab" or m[2] > 50)
    b = pg.locator("#skSub button").last.bounding_box()
    assert b["x"] + b["width"] <= pg.viewport_size["width"]
    shot(pg, f"menu_{pg.tag}")
    pg.locator("#skSub button", has_text="자유형").click()
    assert pg.evaluate("document.querySelector('#skSub .sub-scroll').scrollLeft") == m[2]      # 고른 뒤에도 그 자리
    o, s = pg.locator("#skOps").bounding_box(), pg.locator("#stage").bounding_box()
    assert o["y"] + o["height"] <= s["y"] + s["height"]
    pg.locator("#skOps button[title=격자]").click()
    for t in ("member", "axis", "text"):
        pg.locator(f"#skTools [data-tool={t}]").click()
        assert pg.locator("#skSub > .sub-scroll > button").count() >= 2


@pytest.mark.parametrize("folded", [True, False])
@pytest.mark.parametrize("w,h", [(360, 740), (412, 900), (620, 900), (660, 900), (700, 900), (770, 810), (820, 1180), (1000, 700), (1280, 800)])
def test_menu_rows_close(browser, w, h, folded):  # noqa: F811
    """메뉴 줄 사이는 4px, 왼쪽 도구창은 마지막 줄에 겹치지 않고 바로 아래"""
    pg = phone(browser, w, h)
    pg.evaluate("document.querySelector('#home').classList.add('hidden')")
    if not folded:                                                         # (v2.125) 하중조사 · 전개도까지 펼친 메뉴
        pg.evaluate("document.querySelector('#modeMore').click()")
    box = """(ids) => { const o = {}; for (const i of ids) { const r = document.querySelector(i).getBoundingClientRect(); o[i] = [r.top, r.bottom, r.left, r.right]; } return o; }"""
    for mode, rows in (("sketch", ["#modeSeg", "#skTools", "#skSub"]), ("point", ["#modeSeg", "#pointOpts"])):
        pg.evaluate("(m) => setMode(m)", mode)
        r = pg.evaluate(box, rows + ["#skOps", "#viewBtns"])
        for a, b in zip(rows, rows[1:]):
            if r[b][0] > r[a][0] + 20:                                     # 다음 줄이면 (넓은 화면은 한 줄에 나란히)
                assert 3 <= r[b][0] - r[a][1] <= 6, (mode, a, b, r)
        ops, last = r["#skOps"], r[rows[-1]]                                # 바로 아래, 또는 (넓은 화면) 그 줄 왼쪽
        assert 0 <= ops[0] - last[1] <= 8 or ops[3] <= last[2], (mode, r)
        v = r["#viewBtns"]
        for i in rows:                                                     # 보기 버튼과 안 겹침
            assert v[2] >= r[i][3] or v[0] >= r[i][1] or v[1] <= r[i][0], (mode, i, r)
    assert not pg.errs, pg.errs
    pg.context.close()


@pytest.mark.parametrize("w,extra", [(360, False), (403, False), (403, True), (770, False)])
def test_phone_top_shows_sheet_name(browser, tmp_path, w, extra):  # noqa: F811
    """휴대폰 위쪽 줄 = 화살표 · 사람 모양만 남고 도면명이 보임 (탭은 9/11 · PRO 그대로)"""
    pg = phone(browser, w, 850)
    f = U.make(tmp_path / "a.strsv", [dict(name="지하1층", suid="s1", image=U.png()), dict(name="2층 평면도", suid="s2", image=U.png())], recs=[])
    pg.evaluate("async (b) => { await openBytes(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)), 'a.strsv'); HOME.hide && HOME.hide(); }",
                base64.b64encode(open(f, "rb").read()).decode())
    pg.evaluate("""(x) => { document.querySelector('#home').classList.add('hidden'); loadSheet(1); loadSheet(0);
        const i = document.createElement('i'); i.className = 'acc-badge'; i.textContent = 'PRO'; document.querySelector('#btnInsp').append(i);
        if (x) for (const [q, m, t] of [['#btnLive', '⚡', '방 1234 · 3명'], ['#btnShare', '🔄', '공유']]) {
            const b = document.querySelector(q), s = document.createElement('span'); s.className = 'tx'; s.textContent = t; b.classList.remove('hidden'); b.replaceChildren(m, s); } }""", extra)
    phone_w = w <= 560
    assert pg.locator("#pgLbl").is_visible() != phone_w and pg.locator("#btnInsp .acc-badge").is_visible() != phone_w
    assert pg.locator("#btnInsp svg").is_visible()
    pg.locator("#pgNext").click()
    assert "2층" in pg.locator("#floorBtn").inner_text()
    r = pg.evaluate("""() => { const f = document.querySelector('#floorBtn'), t = document.querySelector('#top');
        const k = [...t.children].map((e) => e.getBoundingClientRect()).filter((b) => b.width);
        return { cut: Math.max(f.scrollWidth - f.clientWidth, f.scrollHeight - f.clientHeight), w: f.clientWidth,
                 over: k.some((b, i) => i && b.left < k[i - 1].right - 1) || k[k.length - 1].right > innerWidth }; }""")
    shot(pg, f"top_{w}_{extra}")
    assert not r["over"] and r["cut"] <= 0, r
    pg.locator("#pgPrev").click()
    assert "지하1층" in pg.locator("#floorBtn").inner_text()
    pg.locator("#floorBtn").click()                                        # 도면명을 누르면 도면 목록 (몇 번째인지는 여기서)
    assert "2층" in pg.locator("#modal").inner_text()
    assert not pg.errs, pg.errs
    pg.context.close()
