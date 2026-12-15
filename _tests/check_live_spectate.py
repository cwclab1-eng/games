#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""라이브(GitHub Pages)에서 관전 화면이 실제로 뜨는지 확인 + 스크린샷.

  python3 work/gh_games/_tests/check_live_spectate.py

배포 직후 Pages 반영을 몇 분 기다린 뒤, 4개 게임의 ?watch= 화면이 뜨고
페이지 오류가 없는지 본다(방이 없으니 '연결/대기' 상태가 정상).
"""
import os, sys, time

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

BASE = 'https://cwclab1-eng.github.io/games/'
SHOT = '/workspace/documents/한판-관전-확인'
CHECKS = []
ADULT = ("localStorage.setItem('gamezone.admin.perm.v1', JSON.stringify({at:Date.now()+1e9,"
         "map:{'관전러':{nick:'관전러',adult:1,img:1,at:Date.now()}}}));"
         "localStorage.setItem('gamezone.profile.v1', JSON.stringify({uid:'uLIVE0001',nick:'관전러',since:1}));")


def mark(name, ok, extra=''):
    CHECKS.append((name, bool(ok), extra))
    print(('  OK   ' if ok else '  FAIL ') + name + (('  << ' + str(extra)[:200]) if (extra and not ok) else ''), flush=True)


CASES = [
    ('janggi', 'JANGGI_TEST', '장기'),
    ('omok', 'OMOK_TEST', '오목'),
    ('matgo', 'HP', '맞고'),
    ('poker7', 'P7', '7포커'),
]


def wait_deploy(pg, mins=8):
    t0 = time.time()
    while time.time() - t0 < mins * 60:
        try:
            pg.goto(BASE + 'janggi/index.html', wait_until='domcontentloaded', timeout=20000)
            if pg.evaluate("() => document.documentElement.innerHTML.indexOf('관전 중') >= 0"):
                return True
        except Exception:
            pass
        print('   … 배포 반영 기다리는 중 (%.0f초)' % (time.time() - t0), flush=True)
        time.sleep(20)
    return False


with sync_playwright() as p:
    br = None
    ctx = None
    pg = None

    for game, gkey, tag in CASES:
        errs = []
        if br is None:
            br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
            ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
            ctx.add_init_script(ADULT)
        pg2 = ctx.new_page()
        pg2.on('pageerror', lambda e: errs.append(str(e)[:180]))
        pg2.goto(BASE + game + '/index.html?watch=ABCD', wait_until='load')
        pg2.wait_for_timeout(2600)
        blocked = pg2.evaluate("() => !!document.getElementById('paAdultBlock')")
        shown = False
        try:
            if gkey == 'JANGGI_TEST':
                shown = pg2.evaluate("() => window.JANGGI_TEST.watch().on") is True
            elif gkey == 'OMOK_TEST':
                shown = pg2.evaluate("() => window.OMOK_TEST.watch().on") is True
            elif gkey == 'HP':
                shown = pg2.evaluate("() => !!(window.HP && HP.online && HP.online.__t && HP.online.__t.watch().on)") is True
            else:
                shown = pg2.evaluate("() => !!(window.P7 && P7.online && P7.online.__t && P7.online.__t.watch().on)") is True
        except Exception as e:
            shown = False
            errs.append('eval:' + str(e)[:120])
        mark('라이브 — %s 관전 화면(?watch=)' % tag, shown, {'blocked': blocked})
        mark('라이브 — %s 페이지 오류 0건' % tag, len(errs) == 0, errs[:2])
        pg2.screenshot(path=os.path.join(SHOT, '2%s-라이브-%s-관전.png' % (CASES.index((game, gkey, tag)), tag)))
        pg2.close()
        br.close()
        br = None

fails = [c for c in CHECKS if not c[1]]
print('\n총 %d건 — 통과 %d, 실패 %d' % (len(CHECKS), len(CHECKS) - len(fails), len(fails)))
sys.exit(1 if fails else 0)
