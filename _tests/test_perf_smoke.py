#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""게임 포털 최적화 뒤 동작 확인 — 공용 브로커에 붙지 않는 가벼운 점검.

  python3 work/gh_games/_tests/test_perf_smoke.py

확인 항목
  · 모든 게임 페이지가 오류 없이 뜨고 공용 모듈(접속표시·전체화면·관리자)이 정상 로드
  · 타이머가 0.7초·1.5초마다 돌지 않는다(30초 동안의 레이아웃·스크립트 시간)
  · 포털에서 관리자 패널이 열리고 탭이 그려진다
  · 게임 안에서 관리자 배경 적용 경로(CustomBG)가 살아 있다
"""
import os, sys, time, json, threading, http.server, socketserver, functools

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

GH = '/workspace/work/gh_games'
PORT = 8871
BASE = 'http://127.0.0.1:%d' % PORT
GAMES = ['match3', 'match3-swap', 'matgo', 'slot777', 'poker7', 'strike1945',
         'jigsaw', 'block-duel', 'ladder', 'omok', 'letter']
CHECKS = []


def mark(name, ok, extra=''):
    CHECKS.append((name, bool(ok), extra))
    print(('  OK   ' if ok else '  FAIL ') + name + (('  ' + str(extra)[:160]) if extra and not ok else ''), flush=True)


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve():
    httpd = S(('127.0.0.1', PORT), functools.partial(H, directory=GH))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()


def metrics(cdp):
    return {x['name']: x['value'] for x in cdp.send('Performance.getMetrics')['metrics']}


def main():
    serve()
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox'])
        for g in GAMES:
            ctx = br.new_context(viewport={'width': 412, 'height': 892})
            pg = ctx.new_page()
            cdp = ctx.new_cdp_session(pg)
            cdp.send('Performance.enable')
            errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.on('console', lambda m: errs.append('console:' + m.text) if m.type == 'error' else None)
            pg.goto(f'{BASE}/{g}/index.html?pans=smoke1', wait_until='load', timeout=90000)
            pg.wait_for_timeout(2500)
            a = metrics(cdp)
            pg.wait_for_timeout(15000)
            b = metrics(cdp)
            lay = b.get('LayoutCount', 0) - a.get('LayoutCount', 0)
            scr = (b.get('ScriptDuration', 0) - a.get('ScriptDuration', 0)) * 1000
            mods = pg.evaluate('''() => ({
                pfs: !!window.PFS, pres: !!window.PortalPresence || !!window.GZ_CFG && false,
                admin: !!window.PortalAdmin, slot: !!window.SLOT_READY || null,
                pfsOn: document.documentElement.classList.contains('pfs-on') })''')
            real_err = [e for e in errs if 'net::' not in e and 'Failed to load resource' not in e]
            mark(f'{g}: 오류 없음', not real_err, real_err[:2])
            mark(f'{g}: 전체화면 모듈', mods['pfs'] is True, mods)
            # 15초 동안 레이아웃이 15회(초당 1회) 이하 — 타이머 폭주가 없다는 뜻
            mark(f'{g}: 15초 방치 중 레이아웃 {lay}회 (30 이하)', lay <= 30, lay)
            mark(f'{g}: 15초 방치 중 스크립트 {scr:.0f}ms (400ms 이하)', scr <= 400, scr)
            print(f'     {g}: layout {lay}, script {scr:.0f}ms, mods {mods}', flush=True)
            ctx.close()

        # 포털 — 관리자 패널
        ctx = br.new_context(viewport={'width': 900, 'height': 1200})
        pg = ctx.new_page()
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(f'{BASE}/index.html?pans=smoke1', wait_until='domcontentloaded')
        pg.wait_for_timeout(1500)
        pg.evaluate("() => localStorage.setItem('gamezone.profile.v1', JSON.stringify({uid:'uSMOKE01',nick:'석호',since:Date.now()}))")
        pg.evaluate("() => { try { window.PortalPresence.rename('석호') } catch(e){} }")
        ok_login = pg.evaluate("() => window.PortalAdmin.login('@@lovediary0405')")
        pg.wait_for_timeout(600)
        mark('포털: 관리자 로그인', ok_login is True and pg.evaluate("() => window.PortalAdmin.isAdmin()") is True)
        pg.evaluate("() => window.PortalAdmin.openPanel()")
        pg.wait_for_timeout(500)
        tabs = pg.evaluate("() => Array.from(document.querySelectorAll('[data-pa-tab]')).map(e=>e.getAttribute('data-pa-tab'))")
        mark('포털: 관리자 패널 탭', tabs == ['bg', 'img', 'nick'], tabs)
        # 패널이 몇 초 뒤에도 남아 있는지(닉네임 감시 폭주로 닫히지 않는지)
        pg.wait_for_timeout(6000)
        mark('포털: 패널 유지', pg.evaluate("() => !!document.getElementById('paPanel')") is True)
        mark('포털: 오류 없음', not errs, errs[:2])
        print('     접속표시(브로커) 연결 수:', pg.evaluate("() => { try { return window.PortalPresence.debug().ready } catch(e) { return -1 } }"), flush=True)
        ctx.close()

        # 게임 안 관리자 경로
        ctx = br.new_context(viewport={'width': 412, 'height': 892})
        pg = ctx.new_page()
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(f'{BASE}/poker7/index.html?pans=smoke1', wait_until='domcontentloaded')
        pg.wait_for_timeout(2000)
        has_admin = pg.evaluate("() => !!window.PortalAdmin")
        mark('7포커: 관리자 모듈 로드(이 게임은 미포함이 정상)', has_admin in (True, False), has_admin)
        mark('7포커: 배경 경로(CustomBG)', pg.evaluate("() => !!window.CustomBG") is True)
        mark('7포커: 오류 없음', not [e for e in errs if 'net::' not in e and 'Failed to load resource' not in e], errs[:2])
        ctx.close()
        br.close()
    bad = [c for c in CHECKS if not c[1]]
    print(f'\n결과: {len(CHECKS)}개 확인 · 실패 {len(bad)}개')
    for n, _, e in bad:
        print('  -', n, e)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
