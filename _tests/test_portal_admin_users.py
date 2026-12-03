#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""게임 포털 관리자 — 공용(모두에게) 그림 전달 · 닉네임별 권한 · 로그아웃 E2E.

  python3 work/gh_games/_tests/test_portal_admin_users.py

test_portal_admin.py 가 길어져(브라우저 메모리·시간 한계) 뒷부분을 따로 뺀 시험이다.
여기서는 관리자 로그인과 일반 사용자 두 명을 새로 세팅하고 다음을 검사한다.
  · 공용(모두에게) 그림이 다른 사용자 화면에 적용되는지
  · 닉네임별 권한(성인입장·이미지변경·차단) 부여/회수
  · 로그아웃 후 일반 사용자 화면으로 돌아가는지
"""
import os, sys, time, json, random, string, threading, http.server, socketserver, functools
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = '/workspace'
GH = os.path.join(ROOT, 'work', 'gh_games')
SHOTS = os.path.join(GH, '_admin_shots')
TMP = os.path.join(GH, '_tests', '_tmp')
os.makedirs(SHOTS, exist_ok=True)
os.makedirs(TMP, exist_ok=True)
os.makedirs(os.path.join(SHOTS, 'img'), exist_ok=True)

PORT = 8813
NS = 'u' + ''.join(random.choice(string.ascii_lowercase + string.digits) for _ in range(7))
NICK_A = 'T' + ''.join(random.choice('0123456789') for _ in range(5))
NICK_B = 'U' + ''.join(random.choice('0123456789') for _ in range(5))
ADMIN_PW = '@@lovediary0405'
CHECKS = []
T0 = time.time()


def ck(name, cond, detail=''):
    CHECKS.append({'name': name, 'pass': bool(cond), 'detail': str(detail)[:300]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('  — ' + str(detail)[:200] if detail else ''))
    return bool(cond)


def mark(msg):
    print('%6.1fs %s' % (time.time() - T0, msg))


def make_img(path, color, accent, size=(900, 600)):
    im = Image.new('RGB', size, color)
    d = ImageDraw.Draw(im)
    w, h = size
    for i in range(0, w, max(20, w // 14)):
        d.line([(i, 0), (i, h)], fill=accent, width=max(2, w // 90))
    d.ellipse([w * 0.32, h * 0.26, w * 0.68, h * 0.74], fill=(255, 245, 210))
    im.save(path, 'JPEG', quality=86)
    return path


def serve():
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    class Srv(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True
    httpd = Srv(('127.0.0.1', PORT), functools.partial(Q, directory=GH))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def base(path='index.html'):
    return 'http://127.0.0.1:%d/%s' % (PORT, path)


def q(path, first=False):
    # 같은 이름공간(?pans=)을 매번 붙인다 — about:blank 를 거치면 sessionStorage 가 비는 경우가 있다
    return base(path) + '?pans=' + NS


def new_ctx(b, errs):
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                        is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
    return ctx, pg


def wait_bus(pg, extra=1200, timeout=22000):
    try:
        pg.wait_for_function("window.PortalPresence && window.PortalPresence.debug().ready > 0", timeout=timeout)
    except Exception:
        pass
    pg.wait_for_timeout(extra)


def register(pg, nick, first=False, pw='pw1234'):
    pg.goto(q('index.html', first), wait_until='domcontentloaded')
    pg.wait_for_timeout(600)
    pg.fill('#gzNickIn', nick)
    pg.click('#gzNickGo')
    try:
        pg.wait_for_function("(function(){var b=document.getElementById('gzPwBox');return !!b && !b.hidden})()", timeout=7000)
        pg.fill('#gzPwIn', pw)
        pg.click('#gzPwGo')
    except Exception:
        pass
    try:
        pg.wait_for_function("!!(window.PortalPresence && window.PortalPresence.me())", timeout=8000)
    except Exception:
        pass
    pg.wait_for_timeout(200)
    return pg.evaluate("!!(window.PortalPresence && window.PortalPresence.me())")


def admin_login(pg):
    pg.goto(q('index.html', True), wait_until='domcontentloaded')
    pg.wait_for_timeout(700)
    pg.fill('#gzNickIn', '석호')
    pg.click('#gzNickGo')
    try:
        pg.wait_for_function("(function(){var b=document.getElementById('gzPwBox');return !!b && !b.hidden})()", timeout=7000)
    except Exception:
        pass
    pg.fill('#gzPwIn', ADMIN_PW)
    pg.click('#gzPwGo')
    try:
        pg.wait_for_function("!!(window.PortalPresence && window.PortalPresence.me())", timeout=8000)
    except Exception:
        pass
    pg.wait_for_timeout(400)
    if not pg.evaluate("window.PortalAdmin.isAdmin()"):
        pg.evaluate("window.PortalAdmin.login('%s')" % ADMIN_PW)
        pg.wait_for_timeout(500)


def panel_game(pg, gid):
    if not pg.evaluate("!!document.getElementById('paPanel')"):
        pg.evaluate("window.PortalAdmin.openPanel()")
        pg.wait_for_timeout(300)
    pg.click("[data-pa-game='%s']" % gid)
    pg.wait_for_timeout(250)


def apply_bg(pg, gid, img, shared=False, adult=False):
    panel_game(pg, gid)
    pg.set_input_files('#paFile', img)
    pg.wait_for_timeout(900)
    pg.click("#paWhere label:nth-child(%d)" % (2 if shared else 1))
    pg.click("#paGrade label:nth-child(%d)" % (2 if adult else 1))
    pg.wait_for_timeout(120)
    pg.click('#paApply')
    pg.wait_for_timeout(1200)
    return pg.evaluate("(document.getElementById('paMsg')||{}).textContent") or ''


def main():
    img_general = make_img(os.path.join(TMP, 'u_general.jpg'), (24, 92, 168), (250, 180, 40))
    img_shared = make_img(os.path.join(TMP, 'u_shared.jpg'), (40, 40, 120), (240, 220, 90), size=(360, 240))
    httpd = serve()
    errs = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=['--disable-dev-shm-usage', '--disable-gpu', '--disable-software-rasterizer'])
            c_admin, admin = new_ctx(b, errs)
            c_a, user_a = new_ctx(b, errs)
            c_b, user_b = new_ctx(b, errs)

            mark('[준비] 관리자·일반 사용자 로그인')
            admin_login(admin)
            wait_bus(admin, extra=800)
            ck('관리자 로그인', admin.evaluate("window.PortalAdmin.isAdmin()") is True)
            ck('일반 사용자 가입', register(user_a, NICK_A))
            ck('다른 사용자 가입', register(user_b, NICK_B))

            # 로그아웃 뒤에도 남아 있어야 하는 일반용 배경
            mark('[준비] 일반용 배경 하나 적용')
            admin.evaluate("window.PortalAdmin.openPanel()")
            admin.wait_for_timeout(400)
            msg = apply_bg(admin, 'poker7', img_general, shared=True)
            ck('관리자 배경 적용', '적용했습니다' in msg, msg)
            admin.click('#paClose')
            admin.wait_for_timeout(400)

            # ── 공용(모두에게) 그림 전달 ─────────────────────────────
            mark('[E2E 4-2] 이미지 슬롯 — 모두에게(공용) 전달')
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=900)
            admin.evaluate(
                "([u])=>window.PortalAdmin.applyImgSlot('poker7','back',{data:u,w:360,h:240,name:'t.jpg'},'shared','general')",
                ['data:image/jpeg;base64,' + __import__('base64').b64encode(open(img_shared, 'rb').read()).decode()])
            admin.wait_for_timeout(2600)
            ck('공용 이미지 — 공용 기록 생성',
               admin.evaluate("(function(){var r=window.PortalAdmin.imgItems('poker7','back');return r.some(function(x){return x.src==='shared'})})()") is True)
            admin.wait_for_timeout(2200)
            admin.goto('about:blank')
            user_a.goto('about:blank')
            user_b.goto(q('poker7/index.html'), wait_until='domcontentloaded')
            wait_bus(user_b, extra=2000)
            ck('일반 사용자 — 공용 카드 뒷면 그림 반영',
               'data:image/jpeg' in (user_b.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--pa-cardback')") or ''))
            user_b.screenshot(path=os.path.join(SHOTS, 'img', '10-일반사용자-공용-카드뒷면.png'))
            user_b.goto('about:blank')

            # 성인용 게임 지정(777) — 권한 검사가 의미를 가지려면 성인용 게임이 있어야 한다
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=800)
            admin.evaluate("window.PortalAdmin.openPanel()")
            admin.wait_for_timeout(300)
            panel_game(admin, 'slot777')
            admin.check('#paAdultGame')
            admin.wait_for_timeout(900)
            admin.click('#paClose')
            admin.wait_for_timeout(300)

            # ── 닉네임별 권한 ──────────────────────────────────────
            mark('[E2E 5] 닉네임 관리 — 성인입장·이미지변경·차단')
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=900)
            admin.evaluate("window.PortalAdmin.openPanel()")
            admin.wait_for_timeout(400)
            admin.click("[data-pa-tab='nick']")
            admin.wait_for_timeout(400)
            ck('닉네임 탭 열림', admin.evaluate("!!document.getElementById('paNickPane') && !document.getElementById('paNickPane').hidden"))
            admin.fill('#paNickNew', NICK_A)
            admin.click('#paNickAdd')
            admin.wait_for_timeout(500)
            nick_list = admin.evaluate("window.PortalAdmin.permList().map(function(x){return x.nick})")
            ck('닉네임 사전 등록', NICK_A in (nick_list or []), str(nick_list))
            admin.evaluate("window.PortalAdmin.setPerm('%s','adult',true)" % NICK_A)
            admin.evaluate("window.PortalAdmin.setPerm('%s','img',true)" % NICK_A)
            admin.wait_for_timeout(900)
            ck('관리자 — 권한 저장됨',
               admin.evaluate("(window.PortalAdmin.permOf('%s')||{}).adult" % NICK_A) == 1 and
               admin.evaluate("(window.PortalAdmin.permOf('%s')||{}).img" % NICK_A) == 1)
            admin.screenshot(path=os.path.join(SHOTS, '11-관리자-닉네임권한.png'))

            user_a.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=1600)
            ck('권한 부여 — 사용자에게 성인 게임 카드 보임',
               user_a.evaluate("!document.querySelector('[data-gz-card=slot777]').hidden") is True)
            ck('권한 부여 — 사용자 성인입장 권한 인식',
               user_a.evaluate("window.PortalAdmin.seeAdult()") is True)
            user_a.screenshot(path=os.path.join(SHOTS, '12-사용자-성인게임-보임.png'))
            user_a.goto(q('slot777/index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=1400)
            ck('권한 부여 — 성인 게임 실제 입장',
               user_a.evaluate("!document.getElementById('paAdultBlock')") is True)

            user_a.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=1400)
            ck('권한 부여 — 이미지 변경 가능 인식', user_a.evaluate("window.PortalAdmin.canEditImages()") is True)
            user_a.click('#gzAdminBtn')
            user_a.wait_for_timeout(600)
            ck('권한 부여 — 이미지 편집 패널 열림', user_a.evaluate("!!document.getElementById('paPanel')"))
            ck('권한 부여 — 닉네임 탭은 없음', user_a.evaluate("!!document.getElementById('paNickPane')") is False)
            ck('권한 부여 — 성인용 지정 체크박스 없음', user_a.evaluate("!!document.getElementById('paAdultGame')") is False)
            user_a.evaluate("document.querySelector(\"[data-pa-tab='img']\").click()")
            user_a.wait_for_timeout(400)
            user_a.screenshot(path=os.path.join(SHOTS, '13-사용자-이미지편집.png'))
            user_a.evaluate("var w=document.getElementById('paPanel'); if(w) w.remove();")

            admin.evaluate("window.PortalAdmin.setPerm('%s','block',true)" % NICK_A)
            admin.wait_for_timeout(1200)
            user_a.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=1200)
            ck('차단 — 안내 화면', user_a.evaluate("!!document.getElementById('paBlocked')") is True)
            user_a.screenshot(path=os.path.join(SHOTS, '14-사용자-차단.png'))

            admin.evaluate("window.PortalAdmin.setPerm('%s','block',false);window.PortalAdmin.setPerm('%s','adult',false);window.PortalAdmin.setPerm('%s','img',false)" % (NICK_A, NICK_A, NICK_A))
            admin.wait_for_timeout(1400)
            user_a.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=1400)
            ck('권한 해제 — 성인 게임 다시 숨김',
               user_a.evaluate("document.querySelector('[data-gz-card=slot777]').hidden") is True)
            ck('권한 해제 — 이미지 변경 불가', user_a.evaluate("window.PortalAdmin.canEditImages()") is False)
            ck('권한 해제 — 차단 화면 사라짐', user_a.evaluate("!document.getElementById('paBlocked')") is True)
            user_a.screenshot(path=os.path.join(SHOTS, '15-사용자-권한해제.png'))

            # ── 로그아웃 ──────────────────────────────────────────
            mark('[E2E 3] 로그아웃 — 다시 일반용으로')
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=800)
            admin.evaluate("window.PortalAdmin.openPanel()")
            admin.wait_for_timeout(300)
            admin.click('#paLogout')
            admin.wait_for_timeout(800)
            ck('로그아웃 후 관리자 아님', admin.evaluate("window.PortalAdmin.isAdmin()") is False)
            ck('로그아웃 후 필터 숨김', admin.evaluate("document.getElementById('gzFilter').hidden") is True)
            ck('로그아웃 후 성인용 배경 안 보임',
               (admin.evaluate("window.PortalAdmin.bgUrlFor('jigsaw')") or '') == '')
            ck('로그아웃 후 성인용 게임 숨김',
               admin.evaluate("document.querySelector('[data-gz-card=slot777]').hidden") is True)
            admin.reload(wait_until='domcontentloaded')
            wait_bus(admin, extra=1400)
            admin.wait_for_timeout(700)
            ck('새로고침해도 로그아웃 유지', admin.evaluate("window.PortalAdmin.isAdmin()") is False)
            ck('일반용 배경은 그대로 보임', admin.evaluate("!!document.querySelector('[data-gz-card=poker7] .gzCover')"),
               admin.evaluate("(window.PortalAdmin.bgUrlFor('poker7')||'').slice(0,24)"))
            admin.screenshot(path=os.path.join(SHOTS, '08-로그아웃-일반화면.png'))

            # 정리 — 성인용 게임 지정 해제
            admin.evaluate("window.PortalAdmin.login('%s')" % ADMIN_PW)
            admin.wait_for_timeout(600)
            admin.evaluate("window.PortalAdmin.openPanel()")
            admin.wait_for_timeout(300)
            panel_game(admin, 'slot777')
            try:
                admin.uncheck('#paAdultGame')
            except Exception:
                pass
            admin.wait_for_timeout(700)

            ck('스크립트 오류 없음', len(errs) == 0, '; '.join(errs[:3]))
            b.close()
    finally:
        if httpd:
            httpd.shutdown()

    total = len(CHECKS)
    passed = sum(1 for c in CHECKS if c['pass'])
    print('\n=== 결과: %d/%d 통과 (%.0f%%) ===' % (passed, total, 100.0 * passed / max(1, total)))
    for c in CHECKS:
        if not c['pass']:
            print('  실패:', c['name'], '—', c['detail'])
    print('스크린샷:', SHOTS)
    return 0 if passed == total else 1


if __name__ == '__main__':
    sys.exit(main())
