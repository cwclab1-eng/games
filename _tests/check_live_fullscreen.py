#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""라이브 확인 — 한판 장기·오목: 시작 즉시 전체화면 + 무르기 버튼까지 다 보임 (2026-12-16).

  python3 work/gh_games/_tests/check_live_fullscreen.py
"""
import os, sys
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

SHOT = '/workspace/documents/한판-전체화면-수정-확인'
os.makedirs(SHOT, exist_ok=True)
INIT = ("try{localStorage.setItem('gamezone.pfs.v1','0');"
        "localStorage.setItem('gamezone.profile.v1',JSON.stringify({uid:'uLIVE02',nick:'석호',since:Date.now()}));"
        "window.__reqFs=0;"
        "(function(){var f=Element.prototype.requestFullscreen;Element.prototype.requestFullscreen=function(){window.__reqFs++;return f?f.apply(this,arguments):Promise.reject();};})();"
        "}catch(e){}")

BTN_JS = """(ids) => {
  const o = {cls: document.documentElement.className, vh: innerHeight, vw: innerWidth, reqFs: window.__reqFs||0, appH: getComputedStyle(document.documentElement).getPropertyValue('--app-h').trim(), btns: {}, bad: []};
  for (const id of ids) {
    const el = document.getElementById(id); const r = el.getBoundingClientRect();
    o.btns[id] = {top: Math.round(r.top), bottom: Math.round(r.bottom), left: Math.round(r.left), right: Math.round(r.right)};
    if (!(r.top >= -0.5 && r.left >= -0.5 && r.right <= innerWidth + 0.5 && r.bottom <= innerHeight + 0.5)) o.bad.push(id);
    if (el.scrollWidth > el.clientWidth + 1) o.bad.push(id + ':clip');
  }
  return o;
}"""

FAIL = []


def chk(name, ok, extra=''):
    if not ok:
        FAIL.append(name)
    print(('  OK   ' if ok else '  FAIL ') + name + (('  << ' + str(extra)[:200]) if (extra and not ok) else ''), flush=True)


with sync_playwright() as p:
    br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage'] + os.environ.get('JANGGI_BROWSER_ARGS', '').split())
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    ctx.add_init_script(INIT)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))

    pg.goto('https://cwclab1-eng.github.io/games/janggi/', wait_until='load')
    pg.wait_for_timeout(1500)
    has_new = pg.evaluate("() => !!window.JANGGI_TEST && /--app-h/.test(document.documentElement.outerHTML) || [...document.styleSheets].some(s => { try { return [...s.cssRules].some(r => r.cssText.includes('--app-h')); } catch(e){ return false; } })")
    chk('라이브 장기 — 새 코드(--app-h) 반영', bool(has_new))
    chk('라이브 장기 — 열자마자 전체화면', 'pfs-on' in pg.evaluate('() => document.documentElement.className'), pg.evaluate('() => document.documentElement.className'))
    pg.click('#btnAI'); pg.wait_for_timeout(400); pg.click('#btnScOk'); pg.wait_for_timeout(1000)
    st = pg.evaluate(BTN_JS, ['btnPass', 'btnResign', 'btnUndo', 'btnRecord'])
    chk('라이브 장기 390×844 — 대국 시작 직후 전체화면', 'pfs-on' in st['cls'], st['cls'])
    chk('라이브 장기 390×844 — 4버튼 모두 뷰포트 안·글자 안 잘림', not st['bad'] and st['btns']['btnUndo']['bottom'] <= 844, (st['bad'], st['btns']['btnUndo']))
    chk('라이브 장기 — requestFullscreen 0회', st['reqFs'] == 0, st['reqFs'])
    pg.screenshot(path=SHOT + '/40-라이브-장기-시작전체화면.png')

    pg.set_viewport_size({'width': 390, 'height': 680})
    pg.wait_for_timeout(500)
    st2 = pg.evaluate(BTN_JS, ['btnPass', 'btnResign', 'btnUndo', 'btnRecord'])
    chk('라이브 장기 390×680 — 4버튼 모두 뷰포트 안', not st2['bad'] and st2['btns']['btnUndo']['bottom'] <= 680, (st2['bad'], st2['btns']['btnUndo']))
    pg.screenshot(path=SHOT + '/41-라이브-장기-390x680.png')

    pg.set_viewport_size({'width': 390, 'height': 844})
    pg.goto('https://cwclab1-eng.github.io/games/omok/', wait_until='load')
    pg.wait_for_timeout(1500)
    chk('라이브 오목 — 열자마자 전체화면', 'pfs-on' in pg.evaluate('() => document.documentElement.className'), pg.evaluate('() => document.documentElement.className'))
    pg.click('#btnStart'); pg.wait_for_timeout(250)
    pg.click('#modeSeg button[data-mode="local"]'); pg.wait_for_timeout(150)
    pg.click('#btnGo'); pg.wait_for_timeout(1000)
    st3 = pg.evaluate(BTN_JS, ['btnUndo', 'btnMenu', 'btnResign'])
    chk('라이브 오목 — 대국 시작 직후 전체화면', 'pfs-on' in st3['cls'], st3['cls'])
    chk('라이브 오목 — 하단 3버튼 뷰포트 안', not st3['bad'] and st3['btns']['btnUndo']['bottom'] <= 844, (st3['bad'], st3['btns']['btnUndo']))
    chk('라이브 오목 — requestFullscreen 0회', st3['reqFs'] == 0, st3['reqFs'])
    pg.screenshot(path=SHOT + '/42-라이브-오목-시작전체화면.png')

    chk('라이브 페이지 오류 0건', len(errs) == 0, errs[:4])
    br.close()

print('\n%s (%d건 실패)' % ('라이브 확인 통과' if not FAIL else '라이브 확인 실패: ' + ', '.join(FAIL), len(FAIL)))
sys.exit(1 if FAIL else 0)
