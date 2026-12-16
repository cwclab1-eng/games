#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""라이브 확인 — 한판 장기 위·아래 공백 미소녀 일러스트 (2026-12-16).

  python3 work/gh_games/_tests/check_live_janggi_muse.py
"""
import os, sys, json
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

SHOT = '/workspace/documents/한판-장기-미소녀-확인'
URL = 'https://cwclab1-eng.github.io/games/janggi/'
os.makedirs(SHOT, exist_ok=True)
FAIL = []
INIT = ("try{localStorage.setItem('gamezone.pfs.v1','0');"
        "localStorage.setItem('gamezone.profile.v1',JSON.stringify({uid:'uLIVEM1',nick:'석호',since:Date.now()}));}catch(e){}")

GEOM = """() => {
  const R = e => { const b=e.getBoundingClientRect(); return {top:Math.round(b.top),bottom:Math.round(b.bottom),w:Math.round(b.width),h:Math.round(b.height)}; };
  const q = s => document.querySelector(s);
  const t=q('#gartTop'), b=q('#gartBot');
  if(!t||!b) return {missing:true};
  const ti=t.querySelector('img'), bi=b.querySelector('img');
  const chip=q('#turnChip'), cv=q('#board'), cap=q('#bwrap .capbar'), pbar=q('#scr-game .pbar'), ctrl=q('#scr-game .ctrl');
  return {vw:innerWidth, vh:innerHeight, top:R(t), bot:R(b), chip:R(chip), board:R(cv), cap:R(cap), pbar:R(pbar), ctrl:R(ctrl),
          onTop:t.classList.contains('on'), onBot:b.classList.contains('on'),
          imgTop:{ok:ti.complete&&ti.naturalWidth>0, nw:ti.naturalWidth, src:ti.currentSrc},
          imgBot:{ok:bi.complete&&bi.naturalWidth>0, nw:bi.naturalWidth, src:bi.currentSrc},
          pe:getComputedStyle(t).pointerEvents};
}"""


def chk(name, ok, extra=''):
    if not ok:
        FAIL.append(name)
    print(('  OK   ' if ok else '  FAIL ') + name + (('  << ' + str(extra)[:220]) if (extra and not ok) else ''), flush=True)


with sync_playwright() as p:
    br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage'] + os.environ.get('JANGGI_BROWSER_ARGS', '').split())
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    ctx.add_init_script(INIT)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and not any(
        x in (m.text or '') for x in ('WebSocket', 'ERR_CONNECTION', 'net::', 'Failed to load resource')) else None)
    pg.goto(URL, wait_until='load')
    pg.wait_for_timeout(1500)
    has_new = pg.evaluate("() => !!document.getElementById('gartTop')")
    chk('라이브 장기 — 새 코드(#gartTop) 반영', has_new)
    pg.click('#btnAI'); pg.wait_for_timeout(400); pg.click('#btnScOk'); pg.wait_for_timeout(1200)
    g = pg.evaluate(GEOM)
    print('   ', json.dumps(g, ensure_ascii=False)[:700])
    chk('라이브 390×844 — 위 일러스트 보임·로드', g.get('onTop') and g.get('imgTop', {}).get('ok') and '/janggi/assets/janggi-muse-top.webp' in g.get('imgTop', {}).get('src', ''), g.get('imgTop'))
    chk('라이브 390×844 — 아래 일러스트 보임·로드', g.get('onBot') and g.get('imgBot', {}).get('ok') and '/janggi/assets/janggi-muse-bot.webp' in g.get('imgBot', {}).get('src', ''), g.get('imgBot'))
    chk('라이브 — 위 일러스트가 배지·판과 겹치지 않음', g['top']['bottom'] <= g['chip']['top'] + 0.5, (g['top'], g['chip']))
    chk('라이브 — 아래 일러스트가 잡은 줄·하단 바와 겹치지 않음',
        g['bot']['top'] >= g['cap']['bottom'] - 0.5 and g['bot']['bottom'] <= g['pbar']['top'] + 0.5, (g['bot'], g['cap'], g['pbar']))
    chk('라이브 — pointer-events none', g.get('pe') == 'none', g.get('pe'))
    chk('라이브 — 4버튼 모두 화면 안', g['ctrl']['bottom'] <= 844 + 0.5, g['ctrl'])
    pg.screenshot(path=SHOT + '/30-라이브-390x844-대국-미소녀.png')

    pg.set_viewport_size({'width': 390, 'height': 680}); pg.wait_for_timeout(700)
    g2 = pg.evaluate(GEOM)
    chk('라이브 390×680 — 공백 좁아 일러스트 숨김', (not g2.get('onTop')) and (not g2.get('onBot')) and g2['top']['h'] == 0 and g2['bot']['h'] == 0, g2)
    chk('라이브 390×680 — 4버튼 화면 안', g2['ctrl']['bottom'] <= 680 + 0.5, g2['ctrl'])
    pg.screenshot(path=SHOT + '/31-라이브-390x680-일러스트-숨김.png')

    pg.set_viewport_size({'width': 390, 'height': 844}); pg.wait_for_timeout(700)
    g3 = pg.evaluate(GEOM)
    chk('라이브 390×844 복귀 — 위·아래 다시 보임', g3.get('onTop') and g3.get('onBot'), (g3.get('onTop'), g3.get('onBot')))
    chk('라이브 — 페이지·콘솔 오류 0건', len(errs) == 0, errs[:4])
    br.close()

print('\n%s (%d건 실패)' % ('라이브 확인 통과' if not FAIL else '라이브 확인 실패: ' + ', '.join(FAIL), len(FAIL)))
sys.exit(1 if FAIL else 0)
