#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 장기 — 대국 화면 위·아래 공백 미소녀 일러스트 배치 검증 (2026-12-16).

  ① 390×844 · 412×915 · 360×800: 위(gartTop)·아래(gartBot) 일러스트가 공백 높이 그대로 보이고
     이미지가 로드되며, 차례 배지·장기판·잡은 기물 줄·하단 바·버튼과 겹치지 않는다
  ② 일러스트 레이어는 pointer-events:none, z-index 0 (판 1 · 잡은 줄 2 · 차례 배지 3 아래)
  ③ 390×680 · 360×640 · 390×600: 공백이 좁으면 숨겨지고 판·버튼은 그대로
  ④ 단독본 documents/한판_장기.html: 이미지가 data URI 로 들어 있고 대국 화면에서 똑같이 보인다

  python3 work/gh_games/_tests/test_janggi_muse.py
"""
import os, json, threading, http.server, socketserver, functools
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

GH = '/workspace/work/gh_games'
SHOT = '/workspace/documents/한판-장기-미소녀-확인'
STANDALONE = '/workspace/documents/한판_장기.html'
PORT = 8875
CHECKS = []
os.makedirs(SHOT, exist_ok=True)


def mark(name, ok, extra=''):
    CHECKS.append((name, bool(ok), extra))
    print(('  OK   ' if ok else '  FAIL ') + name + (('  << ' + str(extra)[:240]) if (extra and not ok) else ''), flush=True)


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


INIT = ("try{localStorage.setItem('gamezone.pfs.v1','0');"
        "localStorage.setItem('gamezone.profile.v1',JSON.stringify({uid:'uMuse02',nick:'석호',since:Date.now()}));}catch(e){}")

GEOM = """() => {
  const R = e => { const b=e.getBoundingClientRect(); return {top:Math.round(b.top),bottom:Math.round(b.bottom),left:Math.round(b.left),right:Math.round(b.right),w:Math.round(b.width),h:Math.round(b.height)}; };
  const q = s => document.querySelector(s);
  const t=q('#gartTop'), b=q('#gartBot'), ti=t.querySelector('img'), bi=b.querySelector('img');
  const cv=q('#board'), chip=q('#turnChip'), cap=q('#bwrap .capbar'), pbar=q('#scr-game .pbar'), ctrl=q('#scr-game .ctrl');
  const cs = e => getComputedStyle(e);
  const at = (x,y) => { const e=document.elementFromPoint(x,y); return e ? (e.id || e.className || e.tagName) : ''; };
  const tr=R(t), br=R(b);
  return {vw:innerWidth, vh:innerHeight,
    top:R(t), bot:R(b), chip:R(chip), board:R(cv), cap:R(cap), pbar:R(pbar), ctrl:R(ctrl),
    onTop:t.classList.contains('on'), onBot:b.classList.contains('on'),
    imgTop:{ok:ti.complete&&ti.naturalWidth>0, nw:ti.naturalWidth, nh:ti.naturalHeight, src:ti.currentSrc.slice(0,30)},
    imgBot:{ok:bi.complete&&bi.naturalWidth>0, nw:bi.naturalWidth, nh:bi.naturalHeight, src:bi.currentSrc.slice(0,30)},
    pe:[cs(t).pointerEvents, cs(ti).pointerEvents, cs(b).pointerEvents, cs(bi).pointerEvents],
    z:[cs(t).zIndex, cs(cv).zIndex, cs(cap).zIndex, cs(chip).zIndex],
    hitTop: at((tr.left+tr.right)/2, (tr.top+tr.bottom)/2),
    hitBot: at((br.left+br.right)/2, (br.top+br.bottom)/2),
    docOverflow: document.documentElement.scrollWidth > innerWidth + 1 || document.documentElement.scrollHeight > innerHeight + 1};
}"""


def main():
    httpd = S(('127.0.0.1', PORT), functools.partial(H, directory=GH))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    errs = []
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage'])
        ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        ctx.add_init_script(INIT)
        pg = ctx.new_page()
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' and not any(
            x in (m.text or '') for x in ('WebSocket', 'ERR_CONNECTION', 'net::', 'Failed to load resource')) else None)

        print('== ① 위·아래 일러스트 표시 (높은 화면) ==', flush=True)
        for (w, h) in [(390, 844), (412, 915), (360, 800)]:
            pg.set_viewport_size({'width': w, 'height': h})
            pg.goto('http://127.0.0.1:%d/janggi/index.html' % PORT, wait_until='load')
            pg.wait_for_timeout(400)
            pg.click('#btnAI'); pg.wait_for_timeout(300); pg.click('#btnScOk'); pg.wait_for_timeout(900)
            g = pg.evaluate(GEOM)
            topFree = g['chip']['top'] - g['top']['top']
            botFree = g['pbar']['top'] - g['cap']['bottom']
            mark('[%dx%d] 위 일러스트 보임' % (w, h), g['onTop'] and g['top']['h'] == topFree and g['imgTop']['ok'] and g['imgTop']['nw'] > 0,
                 (g['onTop'], g['top'], topFree, g['imgTop']))
            mark('[%dx%d] 아래 일러스트 보임' % (w, h), g['onBot'] and g['bot']['h'] == botFree and g['imgBot']['ok'] and g['imgBot']['nw'] > 0,
                 (g['onBot'], g['bot'], botFree, g['imgBot']))
            mark('[%dx%d] 위 일러스트가 배지·판을 가리지 않는다' % (w, h), g['top']['bottom'] <= g['chip']['top'] + 0.5, (g['top'], g['chip']))
            mark('[%dx%d] 아래 일러스트가 잡은 줄·하단 바를 가리지 않는다' % (w, h),
                 g['bot']['top'] >= g['cap']['bottom'] - 0.5 and g['bot']['bottom'] <= g['pbar']['top'] + 0.5, (g['bot'], g['cap'], g['pbar']))
            mark('[%dx%d] pointer-events none (4곳)' % (w, h), all(v == 'none' for v in g['pe']), g['pe'])
            mark('[%dx%d] z-index 순서: 일러스트 0 < 판 1 < 잡은 줄 2 < 배지 3' % (w, h),
                 g['z'] == ['0', '1', '2', '3'], g['z'])
            mark('[%dx%d] 일러스트 자리 터치는 판/배경으로 통과' % (w, h),
                 g['hitTop'] not in ('gartTop', 'gart-top') and g['hitBot'] not in ('gartBot', 'gart-bot'), (g['hitTop'], g['hitBot']))
            mark('[%dx%d] 판 크기 그대로·화면 넘침 없음' % (w, h), g['board']['w'] >= w - 4 - 30 and not g['docOverflow'], (g['board'], g['docOverflow']))
            name = {390: '20-로컬-390x844', 412: '21-로컬-412x915', 360: '22-로컬-360x800'}[(w if w != 412 else 412)]
            pg.screenshot(path=SHOT + '/%s-대국-미소녀.png' % name)

        print('== ② 좁은 화면(공백 없음) ==', flush=True)
        for (w, h) in [(390, 680), (360, 640), (390, 600)]:
            pg.set_viewport_size({'width': w, 'height': h})
            pg.goto('http://127.0.0.1:%d/janggi/index.html' % PORT, wait_until='load')
            pg.wait_for_timeout(400)
            pg.click('#btnAI'); pg.wait_for_timeout(300); pg.click('#btnScOk'); pg.wait_for_timeout(900)
            g = pg.evaluate(GEOM)
            mark('[%dx%d] 공백이 좁으면 일러스트 숨김' % (w, h), (not g['onTop']) and (not g['onBot']) and g['top']['h'] == 0 and g['bot']['h'] == 0,
                 (g['onTop'], g['onBot'], g['top'], g['bot']))
            mark('[%dx%d] 판·버튼 그대로 화면 안' % (w, h), g['board']['top'] >= 0 and g['ctrl']['bottom'] <= h + 0.5 and not g['docOverflow'],
                 (g['board'], g['ctrl'], g['docOverflow']))
            if (w, h) == (390, 680):
                pg.screenshot(path=SHOT + '/23-로컬-390x680-일러스트-숨김.png')

        print('== ③ 단독본(한판_장기.html) ==', flush=True)
        raw = open(STANDALONE, encoding='utf-8').read()
        mark('단독본 — WebP 2장이 base64 data URI 로 들어 있음', raw.count('data:image/webp;base64,') == 2, raw.count('data:image/webp;base64,'))
        mark('단독본 — 바깥 assets 참조 없음', 'assets/janggi-muse' not in raw)
        pg.set_viewport_size({'width': 390, 'height': 844})
        pg.goto('file://' + STANDALONE, wait_until='load')
        pg.wait_for_timeout(500)
        pg.click('#btnAI'); pg.wait_for_timeout(350); pg.click('#btnScOk'); pg.wait_for_timeout(900)
        g = pg.evaluate(GEOM)
        mark('단독본 390×844 — 위·아래 일러스트 보임(data URI 로드)', g['onTop'] and g['onBot'] and g['imgTop']['ok'] and g['imgBot']['ok'] and
             g['imgTop']['src'].startswith('data:image/webp'), (g['onTop'], g['onBot'], g['imgTop'], g['imgBot']))
        mark('단독본 — 배지·판·잡은 줄·하단 바와 겹침 없음',
             g['top']['bottom'] <= g['chip']['top'] + 0.5 and g['bot']['top'] >= g['cap']['bottom'] - 0.5 and g['bot']['bottom'] <= g['pbar']['top'] + 0.5,
             (g['top'], g['chip'], g['bot'], g['cap'], g['pbar']))
        pg.screenshot(path=SHOT + '/24-단독본-390x844-대국-미소녀.png')

        mark('페이지·콘솔 오류 0건', len(errs) == 0, errs[:5])
        br.close()

    fails = [c for c in CHECKS if not c[1]]
    print('\n총 %d건 — 통과 %d, 실패 %d' % (len(CHECKS), len(CHECKS) - len(fails), len(fails)), flush=True)
    for n, _, e in fails:
        print('  FAIL ' + n + '  ' + str(e)[:220])
    return 1 if fails else 0


if __name__ == '__main__':
    raise SystemExit(main())
