#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""단독 실행본 4종 — file:// 로 열어 홈 화면과 관전 화면(?watch=)이 뜨는지 확인.

  python3 work/gh_games/_tests/check_standalone_watch.py
"""
import os, sys

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

DOCS = '/workspace/documents'
SHOT = '/workspace/documents/한판-관전-확인'
CHECKS = []


def mark(name, ok, extra=''):
    CHECKS.append((name, bool(ok), extra))
    print(('  OK   ' if ok else '  FAIL ') + name + (('  << ' + str(extra)[:200]) if (extra and not ok) else ''), flush=True)


CASES = [
    ('한판_장기.html', 'JANGGI_TEST', '장기'),
    ('한판_오목.html', 'OMOK_TEST', '오목'),
    ('한판_맞고.html', 'HP', '맞고'),
    ('한판_7포커.html', 'P7', '7포커'),
]

with sync_playwright() as p:
    br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
    for i, (f, gkey, tag) in enumerate(CASES):
        errs = []
        ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        pg = ctx.new_page()
        pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
        url = 'file://' + os.path.join(DOCS, f)
        pg.goto(url, wait_until='load')
        pg.wait_for_timeout(1200)
        mark(tag + ' 단독본 — 게임 객체 로드', pg.evaluate("(k) => { try { return !!window[k]; } catch (e) { return 'x'; } }", gkey) is True)
        mark(tag + ' 단독본 — 홈 화면 표시',
             pg.evaluate("() => !!document.querySelector('.screen')") is True)
        # 관전 화면(?watch=)이 뜨는지 — 방은 없으니 '연결/대기' 상태여야 한다
        pg.goto(url + '?watch=ABCD', wait_until='load')
        pg.wait_for_timeout(1800)
        shown = False
        if gkey == 'JANGGI_TEST':
            shown = pg.evaluate("() => window.JANGGI_TEST.watch().on") is True
        elif gkey == 'OMOK_TEST':
            shown = pg.evaluate("() => window.OMOK_TEST.watch().on") is True
        elif gkey == 'HP':
            shown = pg.evaluate("() => !!HP.online.__t.watch().on") is True
        else:
            shown = pg.evaluate("() => !!P7.online.__t.watch().on") is True
        mark(tag + ' 단독본 — ?watch= 관전 화면', shown)
        mark(tag + ' 단독본 — 페이지 오류 0건', len(errs) == 0, errs[:3])
        pg.screenshot(path=os.path.join(SHOT, '1%d-단독-%s-관전.png' % (i, tag)))
        ctx.close()
    br.close()

fails = [c for c in CHECKS if not c[1]]
print('\n총 %d건 — 통과 %d, 실패 %d' % (len(CHECKS), len(CHECKS) - len(fails), len(fails)))
sys.exit(1 if fails else 0)
