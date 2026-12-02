#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""닉네임 + 비밀번호 — 가입 · 로그아웃 · 재로그인 검증 (실브라우저 E2E).

  python3 work/gh_games/_tests/test_login_relogin.py

· 새 닉네임은 비밀번호(4자 이상)와 함께 가입된다
· 로그아웃하면 이 기기 세션만 지워지고 공용 명부의 계정·권한은 남는다
· 같은 닉네임 + 틀린 비밀번호는 거절, 맞는 비밀번호는 같은 계정(uid)으로 로그인
· 재로그인 뒤에도 관리자가 준 권한(성인입장)이 그대로 적용된다
시험용 이름공간(?pans=)을 써서 실제 사용자 데이터를 건드리지 않는다.
"""
import os, sys, json, random, string, threading, http.server, socketserver, functools, shutil
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

ROOT = '/workspace'
GH = os.path.join(ROOT, 'work', 'gh_games')
SHOTS = os.path.join(GH, os.environ.get('ADMIN_SHOTS_DIR') or '_admin_shots')
TMP = os.path.join(GH, '_tests', '_tmp')
os.makedirs(SHOTS, exist_ok=True)
os.makedirs(TMP, exist_ok=True)

PORT = int(os.environ.get('ADMIN_TEST_PORT') or 8812)
LIVE = os.environ.get('ADMIN_TEST_LIVE') == '1'
NS = 'r' + ''.join(random.choice(string.ascii_lowercase + string.digits) for _ in range(6))
NICK = 'L' + ''.join(random.choice('0123456789') for _ in range(5))
PW = 'pw' + ''.join(random.choice('0123456789') for _ in range(4))
CHECKS = []


def ck(name, cond, detail=''):
    CHECKS.append({'name': name, 'pass': bool(cond), 'detail': str(detail)[:300]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('  — ' + str(detail)[:160] if detail else ''))
    return bool(cond)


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


def url(path='index.html'):
    return base(path) + '?pans=' + NS


def new_page(b, errs):
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
    return pg


def wait_bus(pg, extra=1400, timeout=20000):
    try:
        pg.wait_for_function("window.PortalPresence && window.PortalPresence.debug().ready > 0", timeout=timeout)
    except Exception:
        pass
    pg.wait_for_timeout(extra)


def signup(pg, nick, pw):
    pg.goto(url('index.html'), wait_until='domcontentloaded')
    pg.wait_for_timeout(700)
    pg.fill('#gzNickIn', nick)
    pg.click('#gzNickGo')
    try:
        pg.wait_for_function("(function(){var b=document.getElementById('gzPwBox');return !!b && !b.hidden})()", timeout=8000)
        pg.fill('#gzPwIn', pw)
        pg.click('#gzPwGo')
    except Exception:
        pass
    try:
        pg.wait_for_function("!!(window.PortalPresence && window.PortalPresence.me())", timeout=8000)
    except Exception:
        pass
    pg.wait_for_timeout(300)
    return pg.evaluate("window.PortalPresence.me()")


def main():
    httpd = None if LIVE else serve()
    errs = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            admin = new_page(b, errs)
            user = new_page(b, errs)

            print('\n[준비] 관리자·일반 사용자 가입')
            admin.goto(url('index.html'), wait_until='domcontentloaded')
            admin.wait_for_timeout(700)
            admin.fill('#gzNickIn', '석호')
            admin.click('#gzNickGo')
            admin.wait_for_timeout(300)
            admin.fill('#gzPwIn', '@@lovediary0405')
            admin.click('#gzPwGo')
            try:
                admin.wait_for_function("window.PortalAdmin && window.PortalAdmin.isAdmin()", timeout=8000)
            except Exception:
                pass
            admin.wait_for_timeout(400)
            ck('관리자 ‘석호’ + 관리자 암호로 가입', admin.evaluate("window.PortalAdmin.isAdmin()") is True)

            me0 = signup(user, '   ', 'x') if False else None
            me = signup(user, NICK, PW)
            ck('새 닉네임 + 비밀번호로 가입', bool(me) and me.get('nick') == NICK, str(me)[:100])
            uid1 = (me or {}).get('uid')
            ck('가입 — 공용 명부에 비밀번호 해시 저장',
               bool(admin.evaluate("(function(){var r=window.PortalPresence.nickRegistry();var k=Object.keys(r).filter(function(u){return r[u].nick==='%s'});return k.length && !!r[k[0]].ph})()" % NICK)),
               admin.evaluate("window.PortalPresence.nickRegistry()"))

            wait_bus(admin, extra=600)
            admin.evaluate("window.PortalAdmin.setPerm('%s','adult',true)" % NICK)
            admin.wait_for_timeout(800)
            ck('권한 부여 — 성인입장', admin.evaluate("(window.PortalAdmin.permOf('%s')||{}).adult" % NICK) == 1)

            print('\n[로그아웃 → 재로그인]')
            user.on('dialog', lambda d: d.accept())
            user.goto(url('index.html'), wait_until='domcontentloaded')
            wait_bus(user, extra=800)
            ck('로그아웃 버튼 있음', user.evaluate("!!document.getElementById('gzLogout')") is True)
            user.click('#gzLogout')
            user.wait_for_timeout(1000)
            ck('로그아웃 — 이 기기 세션 지워짐', user.evaluate("!window.PortalPresence.me()"))

            user.evaluate("location.reload()")
            user.wait_for_timeout(1000)
            user.fill('#gzNickIn', NICK)
            user.click('#gzNickGo')
            user.wait_for_timeout(2200)
            title = user.evaluate("(document.getElementById('gzPwTitle')||{}).textContent") or ''
            ck('같은 닉네임 — 비밀번호 로그인 안내', '이미 등록' in title, title)
            user.fill('#gzPwIn', 'wrong-' + PW)
            user.click('#gzPwGo')
            user.wait_for_timeout(1000)
            pw_err = user.evaluate("(document.getElementById('gzPwErr')||{}).textContent") or ''
            ck('틀린 비밀번호 — 로그인 거절', user.evaluate("!window.PortalPresence.me()") and '맞지 않습니다' in pw_err, pw_err)
            user.screenshot(path=os.path.join(SHOTS, '16-재로그인-틀린비번.png'))

            user.fill('#gzPwIn', PW)
            user.click('#gzPwGo')
            user.wait_for_timeout(1500)
            me2 = user.evaluate("window.PortalPresence.me()")
            ck('맞는 비밀번호 — 재로그인 성공', bool(me2) and me2.get('nick') == NICK, str(me2)[:100])
            ck('재로그인 — 같은 계정(uid) 유지', (me2 or {}).get('uid') == uid1, '%s / %s' % ((me2 or {}).get('uid'), uid1))
            wait_bus(user, extra=900)
            ck('재로그인 — 부여된 권한 유지(성인입장)', user.evaluate("window.PortalAdmin.seeAdult()") is True)
            user.screenshot(path=os.path.join(SHOTS, '17-재로그인-성공.png'))

            # 명부에서 비밀번호가 사라지지 않았는지
            ck('재로그인 뒤에도 명부의 비밀번호 해시 유지',
               bool(admin.evaluate("(function(){var r=window.PortalPresence.nickRegistry();var k=Object.keys(r).filter(function(u){return r[u].nick==='%s'});return k.length && !!r[k[0]].ph})()" % NICK)) is True)

            admin.evaluate("window.PortalAdmin.setPerm('%s','adult',false)" % NICK)
            admin.wait_for_timeout(500)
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
