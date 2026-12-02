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
import os, sys, time, json, random, string, threading, http.server, socketserver, functools, base64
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

    class Srv(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    httpd = Srv(('127.0.0.1', PORT), handler)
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


def register(pg, nick, first=False, pw='pw1234'):
    """새 닉네임 가입 — 이제 비밀번호(4자 이상)까지 정한다."""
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
        pg.wait_for_function("!!(window.PortalPresence && window.PortalPresence.me())", timeout=6000)
    except Exception:
        pass
    pg.wait_for_timeout(200)
    return pg.evaluate("!!window.PortalPresence.me()")


def wait_bus(pg, extra=1400, timeout=25000):
    """공용 중계(MQTT) 연결이 살아날 때까지 기다린다 — 새로고침 뒤 보존 메시지 수신에 필요."""
    try:
        pg.wait_for_function("window.PortalPresence && window.PortalPresence.debug().ready > 0", timeout=timeout)
    except Exception:
        pass
    pg.wait_for_timeout(extra)


def register_admin(pg, pw='@@lovediary0405', first=True):
    """닉네임 ‘석호’ 가입 창에서 관리자 암호까지 넣는 실제 흐름."""
    pg.goto(q('index.html', first), wait_until='domcontentloaded')
    pg.wait_for_timeout(600)
    pg.fill('#gzNickIn', '석호')
    pg.click('#gzNickGo')
    pg.wait_for_timeout(400)
    shown = pg.evaluate("!document.getElementById('gzPwBox').hidden")
    pg.fill('#gzPwIn', pw)
    pg.click('#gzPwGo')
    try:
        pg.wait_for_function("!!(window.PortalPresence && window.PortalPresence.me())", timeout=8000)
    except Exception:
        pass
    pg.wait_for_timeout(200)
    return shown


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

            # ── 닉네임 ‘석호’ — 관리자 암호 확인을 통과해야만 가입된다 ──
            ck('석호 닉네임은 보호 대상', admin.evaluate("window.PortalAdmin.isProtectedNick(' 석호 ')") is True)
            ck('일반 닉네임은 보호 대상 아님', admin.evaluate("window.PortalAdmin.isProtectedNick('%s')" % NICK_C) is False)

            # (a) 틀린 암호 — 가입되지 않는다
            admin.goto(q('index.html', True), wait_until='domcontentloaded')
            admin.wait_for_timeout(600)
            admin.fill('#gzNickIn', '석호')
            admin.click('#gzNickGo')
            admin.wait_for_timeout(250)
            ck('석호 입력 → 암호 입력란이 바로 뜸', admin.evaluate("!document.getElementById('gzPwBox').hidden"))
            admin.fill('#gzPwIn', 'wrong-password')
            admin.click('#gzPwGo')
            admin.wait_for_timeout(800)
            pw_err = admin.evaluate("(document.getElementById('gzPwErr')||{}).textContent") or ''
            ck('석호 + 틀린 암호 → 가입 차단', admin.evaluate("!window.PortalPresence.me()") and admin.evaluate("window.PortalAdmin.isAdmin()") is False)
            ck('석호 + 틀린 암호 → 안내 문구', '맞지 않습니다' in pw_err, pw_err)
            ck('석호 + 틀린 암호 → 닉네임 명부에 안 올라감',
               admin.evaluate("(window.PortalPresence.nickRegistry()||{})") == {} or
               admin.evaluate("!Object.keys(window.PortalPresence.nickRegistry()||{}).some(function(u){return (window.PortalPresence.nickRegistry()[u].nick||'')==='석호';})"))
            admin.screenshot(path=os.path.join(SHOTS, '00a-석호-틀린암호-차단.png'))

            # (b) 취소 — 역시 가입되지 않는다
            admin.fill('#gzPwIn', '@@lovediary0405')
            admin.click('#gzPwNo')
            admin.wait_for_timeout(300)
            ck('석호 + 암호 취소 → 가입 차단', admin.evaluate("!window.PortalPresence.me()") and admin.evaluate("window.PortalAdmin.isAdmin()") is False)

            # (c) 맞는 암호 — 가입과 동시에 관리자 권한
            shown = register_admin(admin)
            ck('석호 입력 → 암호 입력란 표시', shown is True)
            ck('석호 + 맞는 암호 → 로그인 완료', admin.evaluate("(window.PortalPresence.me()||{}).nick") == '석호')
            ck('석호 + 맞는 암호 → 관리자 권한 함께 켜짐', admin.evaluate("window.PortalAdmin.isAdmin()") is True)
            admin.wait_for_timeout(400)

            # 세션을 비운 상태에서 암호 검증을 확인한다
            admin.evaluate("window.PortalAdmin.logout()")
            admin.wait_for_timeout(300)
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
            # 명부가 이 기기에 도착할 때까지 기다린다(공용 보존 메시지)
            user_b.goto(q('index.html', True), wait_until='domcontentloaded')
            wait_bus(user_b, extra=800)
            try:
                user_b.wait_for_function("window.PortalPresence.nickTaken('%s')" % NICK_A, timeout=8000)
            except Exception:
                pass
            ck('다른 기기에도 닉네임 명부 도착', user_b.evaluate("window.PortalPresence.nickTaken('%s')" % NICK_A) is True)
            user_b.fill('#gzNickIn', NICK_A)
            user_b.click('#gzNickGo')
            try:
                user_b.wait_for_function("(function(){var b=document.getElementById('gzPwBox');return !!b && !b.hidden})()", timeout=8000)
            except Exception:
                pass
            title = user_b.evaluate("(document.getElementById('gzPwTitle')||{}).textContent") or ''
            ck('같은 닉네임 — 로그인 안내로 전환', '이미 등록' in title, title)
            user_b.fill('#gzPwIn', 'wrong-pw')
            user_b.click('#gzPwGo')
            user_b.wait_for_timeout(900)
            pw_msg = user_b.evaluate("(document.getElementById('gzPwErr')||{}).textContent") or ''
            b_dup = user_b.evaluate("!!window.PortalPresence.me()")
            ck('같은 닉네임 + 틀린 비번 — 로그인 거절', (not b_dup) and '맞지 않습니다' in pw_msg, pw_msg)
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


            # ── E2E 2-3: 성인용 게임 카드 — 로딩 순간에도 번쩍이지 않음 ──
            print('\n[E2E 2-3] 성인용 카드 무번쩍임')
            user_a.add_init_script("""
              window.__flashSeen = false;
              (function () {
                function check() {
                  var c = document.querySelector('[data-gz-card=slot777]');
                  if (!c) return;
                  var st = getComputedStyle(c);
                  if (st.display !== 'none' && st.visibility !== 'hidden' && c.getClientRects().length) window.__flashSeen = true;
                }
                setInterval(check, 25);
                document.addEventListener('DOMContentLoaded', check);
              })();
            """)
            user_a.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=1200)
            user_a.wait_for_timeout(800)
            ck('성인용 카드 — 그려지는 순간부터 감춰짐(번쩍임 없음)',
               user_a.evaluate("window.__flashSeen") is False)
            ck('성인용 카드 — 화면에서도 숨김',
               user_a.evaluate("(function(){var c=document.querySelector('[data-gz-card=slot777]');var s=getComputedStyle(c);return s.display==='none'||s.visibility==='hidden'})()") is True)

            # ── E2E 4: 배경 말고 다른 그림(이미지 슬롯) ─────────────────
            print('\n[E2E 4] 이미지 슬롯 — 화투패·카드 뒷면·심볼·퍼즐 그림·편지지')
            slots_games = admin.evaluate("Object.keys(window.PortalAdmin.imgSlots)")
            ck('이미지 슬롯 — 1945 제외 9게임',
               sorted(slots_games) == sorted(['matgo', 'poker7', 'slot777', 'match3', 'match3-swap', 'jigsaw', 'letter', 'ladder', 'block-duel']),
               str(slots_games))
            ck('이미지 슬롯 — 1945 는 없음', 'strike1945' not in slots_games)
            ck('이미지 슬롯 — 맞고 화투패 슬롯 있음',
               admin.evaluate("!!window.PortalAdmin.imgSlot('matgo','card:1-gwang-0')") is True)
            ck('이미지 슬롯 — 개수(맞고 103 / 슬롯 87 / 직소 10 / 편지지 83)',
               admin.evaluate("['matgo','slot777','jigsaw','letter'].map(function(g){var n=0;window.PortalAdmin.imgSlots[g].cats.forEach(function(c){n+=c.slots.length});return n}).join(',')") == '103,87,10,83',
               admin.evaluate("['matgo','slot777','jigsaw','letter'].map(function(g){var n=0;window.PortalAdmin.imgSlots[g].cats.forEach(function(c){n+=c.slots.length});return n}).join(',')"))

            def data_url(path):
                with open(path, 'rb') as f:
                    return 'data:image/jpeg;base64,' + base64.b64encode(f.read()).decode()

            img_red = data_url(img_general)
            img_green = data_url(img_general2)
            img_purple = data_url(img_adult)

            def apply_img(game, slot, url, where='device', grade='general'):
                return admin.evaluate(
                    "([g,s,u,w,gr])=>window.PortalAdmin.applyImgSlot(g,s,{data:u,w:300,h:400,name:'t.jpg'},w,gr)",
                    [game, slot, url, where, grade])

            # 관리자 패널 UI 로 한 번 (실제 흐름) — 맞고 1월 광
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=800)
            if not admin.evaluate("window.PortalAdmin.isAdmin()"):
                admin.evaluate("window.PortalAdmin.login('@@lovediary0405')")
                admin.wait_for_timeout(500)
            admin.evaluate("window.PortalAdmin.openPanel()")
            admin.wait_for_timeout(400)
            admin.click("[data-pa-tab='img']")
            admin.wait_for_timeout(300)
            admin.click("[data-pa-game='matgo']")
            admin.wait_for_timeout(300)
            admin.select_option('#paSlotSel', 'card:1-gwang-0')
            admin.wait_for_timeout(300)
            admin.set_input_files('#paImgFile', img_general)
            admin.wait_for_timeout(1200)
            admin.click('#paImgApply')
            admin.wait_for_timeout(1200)
            ck('UI 로 화투패 그림 적용 — 안내 문구',
               '적용했습니다' in (admin.evaluate("(document.getElementById('paImgMsg')||{}).textContent") or ''),
               admin.evaluate("(document.getElementById('paImgMsg')||{}).textContent"))
            admin.screenshot(path=os.path.join(SHOTS, '10-관리자-이미지슬롯-적용.png'))

            # 나머지는 API 로 슬롯별 적용
            for gm, sl, u in [
                ('matgo', 'back', img_red), ('matgo', 'bg:3', img_green),
                ('poker7', 'deck', img_red), ('poker7', 'back', img_green), ('poker7', 'bg:13', img_purple),
                ('slot777', 'sym:S7', img_red), ('slot777', 'bg:1', img_green),
                ('match3', 'gem:1', img_green), ('match3', 'bg:2', img_purple),
                ('match3-swap', 'gem:2', img_red), ('match3-swap', 'bg:4', img_green),
                ('jigsaw', 'pic:1', img_purple),
                ('letter', 'design:spring', img_green),
                ('ladder', 'board', img_purple),
                ('block-duel', 'block:T', img_red),
            ]:
                apply_img(gm, sl, u)
            admin.wait_for_timeout(600)

            shots_img = os.path.join(SHOTS, 'img')
            os.makedirs(shots_img, exist_ok=True)

            # 맞고 — 화투패·뒷면·배경
            admin.goto(q('matgo/index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=700)
            ck('맞고 — 화투패 그림 반영',
               admin.evaluate("(function(){var im=document.querySelector('#cd-1-gwang-0 image');return !!im && (im.getAttribute('href')||'').indexOf('data:image/jpeg')===0})()") is True)
            ck('맞고 — 카드 뒷면 반영',
               admin.evaluate("!!document.querySelector('#cd-back image')") is True)
            ck('맞고 — 배경 반영',
               admin.evaluate("(window.HP.BG[2]||'').indexOf('data:image/jpeg')===0") is True)
            admin.screenshot(path=os.path.join(shots_img, '01-맞고-화투패.png'))
            admin.goto('about:blank')

            # 7포커 — 카드 시트·뒷면·배경
            admin.goto(q('poker7/index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=700)
            ck('7포커 — 카드 뒷면 그림 반영',
               'data:image/jpeg' in (admin.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--pa-cardback')") or ''))
            ck('7포커 — 카드 시트(앞면) 반영',
               'data:image/jpeg' in (admin.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--deck')") or ''))
            ck('7포커 — 배경 한 장 반영',
               admin.evaluate("document.getElementById('paP7BgCss') ? document.getElementById('paP7BgCss').textContent.indexOf('--bga-13')>=0 : false") is True)
            ck('7포커 — 카드 뒷면 CSS 규칙 주입', admin.evaluate("!!document.getElementById('paP7BackCss')") is True)
            admin.screenshot(path=os.path.join(shots_img, '02-7포커-카드뒷면.png'))
            # 실제 테이블에서 뒷면이 보이는지
            try:
                admin.click('#btnStart', timeout=4000)
                admin.wait_for_timeout(2200)
                ck('7포커 — 테이블 카드가 관리자 뒷면 그림 사용',
                   admin.evaluate("(function(){var d=document.querySelector('.card.down .cimg');if(!d)return false;var bg=getComputedStyle(d).backgroundImage||'';return bg.indexOf('data:image/jpeg')>=0})()") is True)
                admin.screenshot(path=os.path.join(shots_img, '02b-7포커-테이블-카드뒷면.png'))
            except Exception as e:
                ck('7포커 — 테이블 카드가 관리자 뒷면 그림 사용', False, str(e)[:100])
            admin.goto('about:blank')

            # 777 슬롯 — 릴 심볼·배경
            admin.goto(q('slot777/index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=900)
            ck('777 — 릴 심볼 반영', admin.evaluate("!!document.querySelector('#sym-S7 image')") is True)
            ck('777 — 배경 그림 반영',
               admin.evaluate("(function(){var b=(window.SLOT_BG||[]).filter(function(x){return x.id===1})[0];return !!b && (b.data||'').indexOf('data:image/jpeg')===0})()") is True)
            admin.screenshot(path=os.path.join(shots_img, '03-777-심볼.png'))
            admin.goto('about:blank')

            # Match3 낙하형 — 보석·배경
            admin.goto(q('match3/index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=1900)
            admin.wait_for_timeout(900)
            st = admin.evaluate("window.PA_IMG_STATE || null")
            ck('Match3 낙하형 — 보석 그림 반영', bool(st) and st.get('gems', [False])[0] is True, str(st)[:120])
            ck('Match3 낙하형 — 배경 슬롯 반영',
               bool(st) and ('bg:2' in st.get('keys', [])), str(st)[:140])
            admin.screenshot(path=os.path.join(shots_img, '04-match3-보석.png'))
            admin.goto('about:blank')

            # Match3 스왑형 — 보석·배경
            admin.goto(q('match3-swap/index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=1900)
            admin.wait_for_timeout(900)
            st2 = admin.evaluate("window.PA_IMG_STATE || null")
            ck('Match3 스왑형 — 보석 그림 반영', bool(st2) and st2.get('gems', [False, False])[1] is True, str(st2)[:120])
            admin.screenshot(path=os.path.join(shots_img, '05-match3스왑-보석.png'))
            admin.goto('about:blank')

            # 직소 — 퍼즐 그림
            admin.goto(q('jigsaw/index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=900)
            ck('직소 — 퍼즐 그림 1번 반영',
               admin.evaluate("(window.ART[1]||'').indexOf('data:image/jpeg')===0") is True)
            ck('직소 — 그림 캐시 비움',
               admin.evaluate("(window.HJ && HJ.PA_ART || []).length") >= 2)
            admin.screenshot(path=os.path.join(shots_img, '06-직소-그림.png'))
            admin.goto('about:blank')

            # 편지지 — 디자인 샘플
            admin.goto(q('letter/index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=900)
            ck('편지지 — 디자인(봄·벚꽃) 반영',
               admin.evaluate("(typeof ART!=='undefined' && (ART['spring']||'').indexOf('data:image/jpeg')===0)") is True)
            admin.screenshot(path=os.path.join(shots_img, '07-편지지-디자인.png'))
            admin.goto('about:blank')

            # 사다리 — 판 배경
            admin.goto(q('ladder/index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=900)
            admin.wait_for_timeout(500)
            ck('사다리 — 판 배경 반영',
               admin.evaluate("!!(window.PA_LADDER_BG && window.PA_LADDER_BG.naturalWidth>0)") is True)
            admin.screenshot(path=os.path.join(shots_img, '08-사다리-판배경.png'))
            admin.goto('about:blank')

            # 블록 듀얼 — 블록 그림
            admin.goto(q('block-duel/index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=900)
            admin.wait_for_timeout(600)
            ck('블록 듀얼 — T 블록 그림 반영',
               admin.evaluate("!!(window.PA_BLOCK_IMG && window.PA_BLOCK_IMG.T && window.PA_BLOCK_IMG.T.naturalWidth>0)") is True)
            admin.screenshot(path=os.path.join(shots_img, '09-블록듀얼-블록그림.png'))
            admin.goto('about:blank')

            # 초기화 — 기본 그림으로
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=800)
            admin.evaluate("window.PortalAdmin.clearImgSlot('matgo','card:1-gwang-0')")
            admin.wait_for_timeout(400)
            admin.goto(q('matgo/index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=700)
            ck('초기화 — 화투패가 기본 그림으로 돌아감',
               admin.evaluate("(function(){var im=document.querySelector('#cd-1-gwang-0 image');return !!im && (im.getAttribute('href')||'').indexOf('data:image/jpeg')<0})()") is True)

            # ── 모두에게(공용) 적용 → 다른 사용자에게 보임 ──
            print('\n[E2E 4-2] 이미지 슬롯 — 모두에게(공용) 전달')
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=1000)
            apply_img('poker7', 'back', img_purple, where='shared')
            admin.wait_for_timeout(2600)
            ck('공용 이미지 — 공용 기록 생성',
               admin.evaluate("(function(){var r=window.PortalAdmin.imgItems('poker7','back');return r.some(function(x){return x.src==='shared'})})()") is True)
            admin.wait_for_timeout(2200)   # 보존 메시지 재게시(0.6·1.8초)까지 기다린다
            user_a.goto(q('poker7/index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=2000)
            ck('일반 사용자 — 공용 카드 뒷면 그림 반영',
               'data:image/jpeg' in (user_a.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--pa-cardback')") or ''))
            user_a.screenshot(path=os.path.join(shots_img, '10-일반사용자-공용-카드뒷면.png'))
            user_a.goto('about:blank')

            # ── E2E 5: 닉네임별 권한 ───────────────────────────────────
            print('\n[E2E 5] 닉네임 관리 — 성인입장·이미지변경·차단')
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=1000)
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
            # 권한 켜기 (UI 체크박스)
            admin.evaluate("""(function(){
              var rows=document.querySelectorAll('.paPerm');
              for (var i=0;i<rows.length;i++){
                if (rows[i].getAttribute('data-permnick-row') === '%s'.toLowerCase()) {
                  var cb=rows[i].querySelector('[data-permfield=adult]'); if(cb && !cb.checked) cb.click();
                }
              }
            })()""" % NICK_A)
            admin.wait_for_timeout(700)
            admin.evaluate("window.PortalAdmin.setPerm('%s','img',true)" % NICK_A)
            admin.wait_for_timeout(900)
            ck('관리자 — 권한 저장됨',
               admin.evaluate("(window.PortalAdmin.permOf('%s')||{}).adult" % NICK_A) == 1 and
               admin.evaluate("(window.PortalAdmin.permOf('%s')||{}).img" % NICK_A) == 1)
            admin.screenshot(path=os.path.join(SHOTS, '11-관리자-닉네임권한.png'))

            # 권한 받은 사용자 — 성인 게임 보임
            user_a.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=1600)
            ck('권한 부여 — 사용자에게 성인 게임 카드 보임',
               user_a.evaluate("!document.querySelector('[data-gz-card=slot777]').hidden") is True)
            ck('권한 부여 — 사용자 성인입장 권한 인식',
               user_a.evaluate("window.PortalAdmin.seeAdult()") is True)
            user_a.screenshot(path=os.path.join(SHOTS, '12-사용자-성인게임-보임.png'))
            user_a.goto(q('slot777/index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=1600)
            ck('권한 부여 — 성인 게임 실제 입장',
               user_a.evaluate("!document.getElementById('paAdultBlock')") is True)

            # 권한 받은 사용자 — 이미지 변경 화면
            user_a.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=1600)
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

            # 차단
            admin.evaluate("window.PortalAdmin.setPerm('%s','block',true)" % NICK_A)
            admin.wait_for_timeout(1200)
            user_a.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=1400)
            ck('차단 — 안내 화면', user_a.evaluate("!!document.getElementById('paBlocked')") is True)
            user_a.screenshot(path=os.path.join(SHOTS, '14-사용자-차단.png'))

            # 해제 → 다시 차단(성인·이미지 권한 회수)
            admin.evaluate("window.PortalAdmin.setPerm('%s','block',false);window.PortalAdmin.setPerm('%s','adult',false);window.PortalAdmin.setPerm('%s','img',false)" % (NICK_A, NICK_A, NICK_A))
            admin.wait_for_timeout(1400)
            user_a.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(user_a, extra=1600)
            ck('권한 해제 — 성인 게임 다시 숨김',
               user_a.evaluate("document.querySelector('[data-gz-card=slot777]').hidden") is True)
            ck('권한 해제 — 이미지 변경 불가', user_a.evaluate("window.PortalAdmin.canEditImages()") is False)
            ck('권한 해제 — 차단 화면 사라짐', user_a.evaluate("!document.getElementById('paBlocked')") is True)
            user_a.screenshot(path=os.path.join(SHOTS, '15-사용자-권한해제.png'))
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=800)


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
