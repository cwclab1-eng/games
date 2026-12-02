#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""게임 포털 관리자 기능 검증 — 단위 + 실브라우저 E2E.

  python3 work/gh_games/_tests/test_portal_admin.py            # 로컬 서버 + 실제 공용 브로커
  ADMIN_TEST_LIVE=1 python3 work/gh_games/_tests/test_portal_admin.py   # 라이브(GitHub Pages) 대상

검사 항목
  · 관리자 암호 SHA-256 검증·오답 거절·새로고침 후 권한 유지·로그아웃
  · 닉네임 중복 차단(공백/대소문자 무시)·본인 이름 유지
  · 일반용/성인용 필터(포털 카드·게임 안 배경)
  · 나에게(IndexedDB) / 모두에게(공용 보존 메시지) 저장 분기
  · 성인용 게임 지정 시 일반 사용자 카드 숨김 + 주소 직접 접근 차단

시험용 이름공간(?pans=)을 써서 실제 사용자의 접속 목록·닉네임 명부·배경을 건드리지 않는다.
"""
import os, sys, time, json, random, string, threading, http.server, socketserver, functools
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = '/workspace'
GH = os.path.join(ROOT, 'work', 'gh_games')
SHOTS = os.path.join(GH, os.environ.get('ADMIN_SHOTS_DIR') or '_admin_shots')
TMP = os.path.join(GH, '_tests', '_tmp')
os.makedirs(SHOTS, exist_ok=True)
os.makedirs(TMP, exist_ok=True)

PORT = 8811
LIVE = os.environ.get('ADMIN_TEST_LIVE') == '1'
NS = 't' + ''.join(random.choice(string.ascii_lowercase + string.digits) for _ in range(6))
NICK_A = 'T' + ''.join(random.choice('0123456789') for _ in range(5))
NICK_B = 'U' + ''.join(random.choice('0123456789') for _ in range(5))
NICK_C = 'V' + ''.join(random.choice('0123456789') for _ in range(5))

CHECKS = []


def ck(name, cond, detail=''):
    CHECKS.append({'name': name, 'pass': bool(cond), 'detail': str(detail)[:300]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('  — ' + str(detail)[:160] if detail else ''))
    return bool(cond)


def make_img(path, color, accent):
    im = Image.new('RGB', (1600, 1000), color)
    d = ImageDraw.Draw(im)
    for i in range(0, 1600, 90):
        d.line([(i, 0), (i, 1000)], fill=accent, width=14)
    d.ellipse([520, 260, 1080, 740], fill=(255, 245, 210))
    im.save(path, 'JPEG', quality=88)
    return path


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=GH)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(('127.0.0.1', PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def base(path='index.html'):
    if LIVE:
        return 'https://cwclab1-eng.github.io/games/' + ('' if path == 'index.html' else path)
    return 'http://127.0.0.1:%d/%s' % (PORT, path)


def q(path, first=False):
    if first:
        return base(path) + '?pans=' + NS
    return base(path)


def gone(pg, sel):
    pg.evaluate("document.querySelectorAll('%s').forEach(function(e){e.remove();})" % sel)


def new_ctx(b, page_errors=None):
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    if page_errors is not None:
        pg.on('pageerror', lambda e: page_errors.append(str(e)[:200]))
    return ctx, pg


def register(pg, nick, first=False):
    pg.goto(q('index.html', first), wait_until='domcontentloaded')
    pg.wait_for_timeout(900)
    pg.fill('#gzNickIn', nick)
    pg.click('#gzNickGo')
    pg.wait_for_timeout(3400)
    return pg.evaluate("!!window.PortalPresence.me()")


def wait_bus(pg, extra=1400, timeout=25000):
    """공용 중계(MQTT) 연결이 살아날 때까지 기다린다 — 새로고침 뒤 보존 메시지 수신에 필요."""
    try:
        pg.wait_for_function("window.PortalPresence && window.PortalPresence.debug().ready > 0", timeout=timeout)
    except Exception:
        pass
    pg.wait_for_timeout(extra)


def admin_login_ui(pg):
    pg.click('#gzAdminBtn')
    pg.wait_for_timeout(400)
    pg.fill('#paPw', '@@lovediary0405')
    pg.click('#paLoginGo')
    pg.wait_for_timeout(900)
    return pg.evaluate("window.PortalAdmin.isAdmin()")


def panel_game(pg, gid):
    if not pg.evaluate("!!document.getElementById('paPanel')"):
        pg.evaluate("window.PortalAdmin.openPanel()")
        pg.wait_for_timeout(300)
    pg.click("[data-pa-game='%s']" % gid)
    pg.wait_for_timeout(250)


def apply_bg(pg, gid, img, shared, adult):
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
    img_general = make_img(os.path.join(TMP, 'bg_general.jpg'), (24, 92, 168), (250, 180, 40))
    img_general2 = make_img(os.path.join(TMP, 'bg_general2.jpg'), (30, 130, 90), (250, 250, 250))
    img_adult = make_img(os.path.join(TMP, 'bg_adult.jpg'), (96, 32, 96), (255, 120, 200))

    httpd = None if LIVE else serve()
    errs = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()

            # ── 컨텍스트 ────────────────────────────────────────────
            c_admin, admin = new_ctx(b, errs)
            c_a, user_a = new_ctx(b, errs)
            c_b, user_b = new_ctx(b, errs)

            # ── 단위: 암호 해시·닉네임 조건·세션 ───────────────────
            print('\n[단위] 관리자 암호·닉네임 조건·세션')
            admin.goto(q('index.html', True), wait_until='domcontentloaded')
            admin.wait_for_timeout(800)
            h = admin.evaluate("window.PortalAdmin.sha256('@@lovediary0405')")
            ck('SHA-256(“@@lovediary0405”) = 내장 해시', h == '53dc2723fb7330433d99f6b934d4f2db1f1223d086975ed25885baf51eacf296'
               and admin.evaluate("window.PortalAdmin.adminHash") == h, h[:16] + '…')
            ck('평문 암호가 소스에 없음',
               admin.evaluate("!Array.from(document.scripts).some(function(s){return (s.src?'':s.textContent).indexOf('@@lovediary0405')>=0;})"))

            # 닉네임이 없으면 비번이 맞아도 관리자가 아니다
            det0 = admin.evaluate("window.PortalAdmin.loginDetail('@@lovediary0405')")
            ck('닉네임 없음 — 비번이 맞아도 거부(사유 nick)',
               det0.get('ok') is False and det0.get('error') == 'nick', str(det0))
            ck('닉네임 없음 — 관리자 아님', admin.evaluate("window.PortalAdmin.isAdmin()") is False)

            # 관리자 닉네임 ‘석호’로 가입 (실제 UI 흐름)
            reg_admin = register(admin, '석호')
            ck('관리자 닉네임 ‘석호’ 가입', reg_admin and admin.evaluate("window.PortalPresence.me().nick") == '석호')
            admin.wait_for_timeout(400)

            bad = admin.evaluate("window.PortalAdmin.login('wrong-password')")
            admin.wait_for_timeout(300)
            ck('석호 + 틀린 암호 거절', bad is False and admin.evaluate("window.PortalAdmin.isAdmin()") is False)
            det_pw = admin.evaluate("window.PortalAdmin.loginDetail('wrong-password')")
            ck('석호 + 틀린 암호 사유 = 암호', det_pw.get('ok') is False and det_pw.get('error') == 'pw', str(det_pw))
            ok = admin.evaluate("window.PortalAdmin.login('@@lovediary0405')")
            admin.wait_for_timeout(300)
            ck('석호 + 맞는 암호 로그인', ok is True and admin.evaluate("window.PortalAdmin.isAdmin()") is True)
            admin.reload(wait_until='domcontentloaded')
            admin.wait_for_timeout(1200)
            ck('새로고침 후 권한 유지', admin.evaluate("window.PortalAdmin.isAdmin()") is True)
            # 닉네임이 ‘석호’가 아니면 저장된 세션도 무효 — 비번이 맞아도 거부
            admin.evaluate("window.PortalPresence.rename('%s')" % NICK_C)
            admin.wait_for_timeout(400)
            ck('닉네임 변경 → 관리자 권한 즉시 무효', admin.evaluate("window.PortalAdmin.isAdmin()") is False)
            ck('닉네임 변경 → 저장된 관리자 세션 삭제',
               admin.evaluate("window.localStorage.getItem('gamezone.admin.v2')") is None)
            det_nick = admin.evaluate("window.PortalAdmin.loginDetail('@@lovediary0405')")
            ck('다른 닉네임 — 비번은 맞아도 거부(사유 nick)',
               det_nick.get('ok') is False and det_nick.get('error') == 'nick', str(det_nick))
            ck('다른 닉네임 — 관리자 아님', admin.evaluate("window.PortalAdmin.isAdmin()") is False)
            admin.evaluate("window.PortalPresence.rename('석호')")
            admin.wait_for_timeout(400)
            ck('석호로 돌아오면 다시 로그인 가능',
               admin.evaluate("window.PortalAdmin.login('@@lovediary0405')") is True)

            # ── E2E 1: 일반 사용자 접속 ────────────────────────────
            print('\n[E2E 1] 일반 사용자 — 일반용만 공개 · 닉네임 중복 차단')
            gone(admin, '#gzModal')
            a_ok = register(user_a, NICK_A, first=True)
            ck('일반 사용자 가입', a_ok and user_a.evaluate("window.PortalPresence.me().nick") == NICK_A)
            ck('일반 사용자에게 관리자 필터 숨김', user_a.evaluate("document.getElementById('gzFilter').hidden") is True)
            ck('일반 사용자에게 성인용 배지 없음',
               user_a.evaluate("document.querySelectorAll('.gzAdultBadge:not([hidden])').length") == 0)

            gone(user_b, '#gzModal')
            b_dup = register(user_b, NICK_A, first=True)   # 같은 이름 (시험용 이름공간 합류)
            msg = user_b.evaluate("(document.getElementById('gzErr')||{}).textContent")
            ck('같은 닉네임 가입 차단', (not b_dup) and '이미 사용 중' in (msg or ''), msg)
            user_b.screenshot(path=os.path.join(SHOTS, '00b-닉네임-중복차단.png'))
            b_ok = register(user_b, NICK_B)
            ck('다른 이름으로는 가입', b_ok and user_b.evaluate("window.PortalPresence.me().nick") == NICK_B)

            # 공백·대소문자 무시 비교 (단위)
            ck('공백·대소문자 무시 중복 판정',
               user_b.evaluate("window.PortalPresence.nickTaken('  " + NICK_A.lower() + " ')") is True)
            ck('본인 이름은 그대로 허용',
               user_b.evaluate("window.PortalPresence.rename('" + NICK_B + "')") is True)

            # ── E2E 2: 관리자 로그인·성인용 공개·배경 변경 ──────────
            print('\n[E2E 2] 관리자 — 로그인·성인용 공개·게임별 배경')
            # 일반 닉네임 사용자: 관리자 창에서 거부되고, 비번이 맞아도 통과하지 못한다
            user_a.click('#gzAdminBtn')
            user_a.wait_for_timeout(450)
            txt = user_a.evaluate("document.getElementById('paLogin').innerText")
            ck('일반 닉네임 — 로그인 창에 거부 안내',
               '닉네임이 ‘석호’인 계정만' in (txt or ''), (txt or '').replace('\n', ' ')[:90])
            ck('일반 닉네임 — 암호 칸 잠금', user_a.evaluate("document.getElementById('paPw').disabled") is True)
            ck('일반 닉네임 — 로그인 버튼 잠금', user_a.evaluate("document.getElementById('paLoginGo').disabled") is True)
            det_user = user_a.evaluate("window.PortalAdmin.loginDetail('@@lovediary0405')")
            ck('일반 닉네임 — 비번은 맞아도 거부(사유 nick)',
               det_user.get('ok') is False and det_user.get('error') == 'nick', str(det_user))
            ck('일반 닉네임 — 관리자 아님', user_a.evaluate("window.PortalAdmin.isAdmin()") is False)
            user_a.screenshot(path=os.path.join(SHOTS, '00-일반닉네임-관리자거부.png'))
            user_a.evaluate("var w=document.getElementById('paLogin'); if(w) w.remove();")

            # UI 로 로그인 (로그아웃 상태에서)
            admin.evaluate("window.PortalAdmin.logout()")
            admin.wait_for_timeout(300)
            pg_login = admin
            pg_login.click('#gzAdminBtn')
            pg_login.wait_for_timeout(350)
            pg_login.fill('#paPw', 'nope')
            pg_login.click('#paLoginGo')
            pg_login.wait_for_timeout(600)
            lerr = pg_login.evaluate("(document.getElementById('paLoginErr')||{}).textContent")
            ck('UI 로그인 — 틀린 암호 안내', '맞지 않습니다' in (lerr or ''), lerr)
            pg_login.screenshot(path=os.path.join(SHOTS, '01a-관리자-로그인-틀린암호.png'))
            pg_login.fill('#paPw', '@@lovediary0405')
            pg_login.click('#paLoginGo')
            pg_login.wait_for_timeout(900)
            ck('UI 로그인 — 패널 열림', pg_login.evaluate("!!document.getElementById('paPanel')"))
            ck('관리자 필터 보임', pg_login.evaluate("document.getElementById('gzFilter').hidden") is False)
            pg_login.screenshot(path=os.path.join(SHOTS, '01-관리자-패널.png'))

            # ① 모두에게 + 일반용 → 일반 사용자도 본다
            m = apply_bg(admin, 'poker7', img_general, shared=True, adult=False)
            ck('모두에게 적용 알림', '모두에게' in m, m)
            ck('공용 기록 생성',
               admin.evaluate("(function(){var r=window.PortalAdmin.sharedRecord('poker7');return !!(r&&r.activeId&&r.list.length)})()"))
            ck('적용 직후 패널 미리보기 갱신',
               admin.evaluate("(function(){var p=document.querySelector('#paPanel .paPrev img');return !!p && (p.getAttribute('src')||'').indexOf('data:image')===0})()"))
            ck('적용 직후 보관 목록 갱신',
               admin.evaluate("document.querySelectorAll('#paPanel .paGrid .paItem').length") == 1,
               admin.evaluate("document.querySelectorAll('#paPanel .paGrid .paItem').length"))
            admin.screenshot(path=os.path.join(SHOTS, '02-관리자-배경적용.png'))

            # ② 나에게 → 이 기기만
            m2 = apply_bg(admin, 'matgo', img_general2, shared=False, adult=False)
            ck('나에게 적용 알림', '나에게' in m2, m2)
            ck('나에게 — IndexedDB 기록',
               admin.evaluate("(function(){var r=window.PortalAdmin.deviceRecord('matgo');return !!(r&&r.activeId&&r.list.length)})()"))
            ck('나에게 — 공용 기록에는 없음',
               admin.evaluate("(function(){var r=window.PortalAdmin.sharedRecord('matgo');return !(r&&r.list&&r.list.length)})()"))

            # ③ 모두에게 + 성인용 → 관리자만
            m3 = apply_bg(admin, 'jigsaw', img_adult, shared=True, adult=True)
            ck('성인용 적용 알림', '모두에게' in m3, m3)
            ck('관리자는 성인용 배경을 받는다', admin.evaluate("!!window.PortalAdmin.bgUrlFor('jigsaw')"))

            # 일반 사용자 쪽 확인 (새로고침 후 공용 보존 메시지 수신)
            user_a.reload(wait_until='domcontentloaded')
            wait_bus(user_a)
            ck('일반 사용자 — 일반용 배경 카드에 보임',
               user_a.evaluate("!!document.querySelector('[data-gz-card=poker7] .gzCover')"),
               user_a.evaluate("JSON.stringify({rec: !!window.PortalAdmin.sharedRecord('poker7'), bg: (window.PortalAdmin.bgUrlFor('poker7')||'').length, bus: window.PortalPresence.debug().ready, me: (window.PortalPresence.me()||{}).nick})"))
            ck('일반 사용자 — 성인용 배경은 안 보임',
               (user_a.evaluate("window.PortalAdmin.bgUrlFor('jigsaw')") or '') == '')
            ck('일반 사용자 — 나에게 배경은 안 보임',
               (user_a.evaluate("window.PortalAdmin.bgUrlFor('matgo')") or '') == '')
            user_a.screenshot(path=os.path.join(SHOTS, '03-일반사용자-포털.png'))

            # 게임 안 적용
            user_a.goto(q('poker7/index.html'), wait_until='domcontentloaded')
            wait_bus(user_a)
            cb = user_a.evaluate("(window.CustomBG ? window.CustomBG.activeUrl('poker7') : 'no-cbg') || ''")
            ck('게임(7포커) 안에 관리자 배경 적용', cb.startswith('data:image'), cb[:24])
            ck('7포커 화면에 배경이 실제로 걸림',
               'data:image' in (user_a.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--p7bg')") or ''),
               (user_a.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--p7bg')") or '')[:22])
            user_a.screenshot(path=os.path.join(SHOTS, '04-일반사용자-7포커-배경.png'))
            # 실제 테이블 화면에서 배경이 보이는지
            user_a.click('#btnStart')
            user_a.wait_for_timeout(2000)
            ck('7포커 테이블 화면에 배경 표시',
               user_a.evaluate("document.getElementById('scrTable').classList.contains('hasBg')") is True)
            user_a.screenshot(path=os.path.join(SHOTS, '04b-일반사용자-7포커-테이블-배경.png'))

            # ── 성인용 게임 지정 ────────────────────────────────────
            print('\n[E2E 2-2] 성인용 게임 지정 — 카드 숨김·직접 주소 차단')
            panel_game(admin, 'slot777')
            admin.check('#paAdultGame')
            admin.wait_for_timeout(900)
            ck('관리자 — 성인용 배지 표시',
               admin.evaluate("(function(){var c=document.querySelector('[data-gz-card=slot777]');return !!(c&&c.querySelector('.gzAdultBadge')&&!c.querySelector('.gzAdultBadge').hidden)})()"))
            admin.screenshot(path=os.path.join(SHOTS, '05-관리자-성인용-배지.png'))
            admin.click('#paClose')
            admin.wait_for_timeout(500)
            admin.evaluate("document.querySelector('[data-gz-card=slot777]').scrollIntoView({block:'center'})")
            admin.wait_for_timeout(400)
            admin.screenshot(path=os.path.join(SHOTS, '05b-관리자-성인용-배지-포털.png'))

            user_a.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=1800)
            ck('일반 사용자 — 성인용 게임 카드 숨김',
               user_a.evaluate("document.querySelector('[data-gz-card=slot777]').hidden") is True)
            user_a.screenshot(path=os.path.join(SHOTS, '06-일반사용자-성인게임-숨김.png'))

            user_a.goto(q('slot777/index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=1800)
            ck('일반 사용자 — 주소로 들어와도 잠김', user_a.evaluate("!!document.getElementById('paAdultBlock')"))
            user_a.screenshot(path=os.path.join(SHOTS, '07-일반사용자-성인게임-차단.png'))

            admin.goto(q('slot777/index.html'), wait_until='domcontentloaded')
            wait_bus(admin)
            ck('관리자 — 성인용 게임 열림', admin.evaluate("!document.getElementById('paAdultBlock')"))
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin)

            # 관리자 화면 필터
            admin.evaluate("document.querySelector('[data-pa-filter=adult]').click()")
            admin.wait_for_timeout(400)
            vis = admin.evaluate("Array.from(document.querySelectorAll('[data-gz-card]')).filter(function(c){return !c.hidden}).map(function(c){return c.getAttribute('data-gz-card')})")
            ck('관리자 — 성인용 필터는 성인용 게임만', vis == ['slot777'], str(vis))
            admin.evaluate("document.querySelector('[data-pa-filter=all]').click()")
            admin.wait_for_timeout(300)

            # ── E2E 3: 로그아웃 ────────────────────────────────────
            print('\n[E2E 3] 로그아웃 — 다시 일반용으로')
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
            wait_bus(admin)
            ck('새로고침해도 로그아웃 유지', admin.evaluate("window.PortalAdmin.isAdmin()") is False)
            ck('일반용 배경은 그대로 보임', admin.evaluate("!!document.querySelector('[data-gz-card=poker7] .gzCover')"))
            admin.screenshot(path=os.path.join(SHOTS, '08-로그아웃-일반화면.png'))

            # ── 정리: 성인용 게임 지정 해제 ─────────────────────────
            admin.evaluate("window.PortalAdmin.login('@@lovediary0405')")
            admin.wait_for_timeout(600)
            admin.evaluate("window.PortalAdmin.openPanel()")
            admin.wait_for_timeout(300)
            panel_game(admin, 'slot777')
            admin.uncheck('#paAdultGame')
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
    with open(os.path.join(TMP, 'last_result.json'), 'w', encoding='utf-8') as f:
        json.dump({'ns': NS, 'passed': passed, 'total': total, 'checks': CHECKS}, f, ensure_ascii=False, indent=1)
    return 0 if passed == total else 1


if __name__ == '__main__':
    sys.exit(main())
