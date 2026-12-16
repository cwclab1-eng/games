#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 장기 · 한판 오목 — 시작하자마자 전체화면 + 좁은 화면에서도 무르기 버튼까지 다 보임.

  2026-12-16 정석호 님: "처음시작시 무르기 버튼이 안보임 전체화면해야 보이는데 게임시작시 바로전체화면"

  검증
   ① [장기] 저장된 전체화면 상태가 '꺼짐(0)'이어도 앱을 열면·대국을 시작하면 바로 전체화면(pfs-on)
   ② [장기] 390×844 · 390×680 · 360×640 · 390×600 에서 한수쉼·기권·무르기·놓아보기 4버튼이
            뷰포트 안에 100% 들어오고(boundingBox.bottom <= innerHeight) 글자가 잘리지 않는다
   ③ [장기] 대국 중 전체화면을 손으로 꺼도(pfs-off) 버튼이 여전히 뷰포트 안에 있다
   ④ [장기] 대국 중 전체화면을 꺼 둔 채 '다시 두기'로 새 대국을 시작하면 다시 전체화면이 된다
   ⑤ [포털] 포털(전체화면 꺼짐 상태)에서 장기 카드를 눌러 들어가면 바로 전체화면이고,
            대국을 시작하면 무르기 버튼이 뷰포트 안에 보인다
   ⑥ [오목] 저장된 상태가 꺼짐이어도 앱을 열면·대국을 시작하면 바로 전체화면, 하단 3버튼 뷰포트 안
   ⑦ requestFullscreen(브라우저 전체화면 API — 크롬 하단 안내가 뜨는 것)은 한 번도 부르지 않는다
   ⑧ --app-h 가 실제 보이는 화면 높이(innerHeight)와 맞다

  python3 work/gh_games/_tests/test_fullscreen_undo_layout.py
  (자원 한도가 빡빡하면) TST_BROWSER_ARGS="--single-process" python3 ...
"""
import os, random, threading, http.server, socketserver, functools

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

GH = '/workspace/work/gh_games'
SHOT = '/workspace/documents/한판-전체화면-수정-확인'
NS = 'tst%d' % random.randint(1000, 9999)
PORT = 8866
BASE = 'http://127.0.0.1:%d' % PORT
CHECKS = []
os.makedirs(SHOT, exist_ok=True)


def U(path, q=''):
    parts = ['pans=' + NS]
    if q:
        parts.append(q)
    return BASE + path + ('&' if '?' in path else '?') + '&'.join(parts)


def mark(name, ok, extra=''):
    CHECKS.append((name, bool(ok), extra))
    print(('  OK   ' if ok else '  FAIL ') + name + (('  << ' + str(extra)[:260]) if (extra and not ok) else ''), flush=True)


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve():
    httpd = S(('127.0.0.1', PORT), functools.partial(H, directory=GH))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()


INIT = ("try{localStorage.setItem('gamezone.pfs.v1','0');"
        "localStorage.setItem('gamezone.profile.v1',JSON.stringify({uid:'uFSLAY01',nick:'석호',since:Date.now()}));"
        "window.__reqFs=0;"
        "(function(){var f=Element.prototype.requestFullscreen||Element.prototype.webkitRequestFullscreen;"
        "Element.prototype.requestFullscreen=function(){window.__reqFs++;return f?f.apply(this,arguments):Promise.reject();};"
        "if(Element.prototype.webkitRequestFullscreen)Element.prototype.webkitRequestFullscreen=function(){window.__reqFs++;return f.apply(this,arguments);};"
        "})();}catch(e){}")


JANGGI_BTNS = r"""() => {
  const ids = ['btnPass','btnResign','btnUndo','btnRecord'];
  const out = {vw: innerWidth, vh: innerHeight, html: document.documentElement.className,
               appH: getComputedStyle(document.documentElement).getPropertyValue('--app-h').trim(),
               reqFs: window.__reqFs || 0, btns: {}, bad: []};
  for (const id of ids) {
    const el = document.getElementById(id);
    const r = el.getBoundingClientRect();
    const b = {top: Math.round(r.top), bottom: Math.round(r.bottom), left: Math.round(r.left), right: Math.round(r.right),
               h: Math.round(r.height), w: Math.round(r.width)};
    out.btns[id] = b;
    if (!(r.top >= -0.5 && r.left >= -0.5 && r.right <= innerWidth + 0.5 && r.bottom <= innerHeight + 0.5)) out.bad.push(id + ':out');
    if (el.scrollWidth > el.clientWidth + 1) out.bad.push(id + ':clip');
    if (r.width < 30 || r.height < 30) out.bad.push(id + ':tiny');
  }
  const cv = document.getElementById('board').getBoundingClientRect();
  const ctrl = document.querySelector('#scr-game .ctrl').getBoundingClientRect();
  const pbar = document.querySelector('#scr-game .pbar').getBoundingClientRect();
  out.board = {top: Math.round(cv.top), bottom: Math.round(cv.bottom), w: Math.round(cv.width)};
  out.ctrl = {top: Math.round(ctrl.top), bottom: Math.round(ctrl.bottom), h: Math.round(ctrl.height)};
  out.pbar = {top: Math.round(pbar.top), bottom: Math.round(pbar.bottom), h: Math.round(pbar.height)};
  out.inside = out.board.top >= -1 && out.board.bottom <= ctrl.top + 1 && out.ctrl.bottom <= innerHeight + 1;
  out.docOverflow = (document.documentElement.scrollHeight > innerHeight + 1) || (document.documentElement.scrollWidth > innerWidth + 1);
  return out;
}"""

OMOK_BTNS = r"""() => {
  const ids = ['btnUndo','btnMenu','btnResign'];
  const out = {vw: innerWidth, vh: innerHeight, html: document.documentElement.className,
               appH: getComputedStyle(document.documentElement).getPropertyValue('--app-h').trim(),
               reqFs: window.__reqFs || 0, btns: {}, bad: []};
  for (const id of ids) {
    const el = document.getElementById(id);
    const r = el.getBoundingClientRect();
    out.btns[id] = {top: Math.round(r.top), bottom: Math.round(r.bottom), left: Math.round(r.left), right: Math.round(r.right)};
    if (!(r.top >= -0.5 && r.left >= -0.5 && r.right <= innerWidth + 0.5 && r.bottom <= innerHeight + 0.5)) out.bad.push(id + ':out');
    if (r.width < 30 || r.height < 30) out.bad.push(id + ':tiny');
  }
  const cv = document.getElementById('board').getBoundingClientRect();
  const bar = document.querySelector('#scr-game .bottb').getBoundingClientRect();
  out.board = {top: Math.round(cv.top), bottom: Math.round(cv.bottom), w: Math.round(cv.width)};
  out.bar = {top: Math.round(bar.top), bottom: Math.round(bar.bottom)};
  out.inside = out.board.top >= -1 && out.board.bottom <= out.bar.top + 1 && out.bar.bottom <= innerHeight + 1;
  return out;
}"""


def main():
    serve()
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage'] +
                              os.environ.get('TST_BROWSER_ARGS', '').split())
        errs = []
        # --single-process 시험 환경에서도 안정적으로: 문맥 하나 + 화면 크기만 바꿔 가며 돌린다
        ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        ctx.add_init_script(INIT)
        pg = ctx.new_page()
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('console', lambda m: (errs.append(m.text) if m.type == 'error' and
                                    not any(x in (m.text or '') for x in ('WebSocket', 'ERR_CONNECTION', 'net::', 'Failed to load resource')) else None))

        # ══════════════════════════════════════════════════════════
        print('== ① [장기] 시작 즉시 전체화면 · 버튼 뷰포트 안 (여러 화면 크기) ==', flush=True)
        for (w, h) in [(390, 844), (390, 680), (360, 640), (390, 600)]:
            pg.set_viewport_size({'width': w, 'height': h})
            pg.goto(U('/janggi/index.html'), wait_until='load')
            pg.wait_for_timeout(450)
            cls_boot = pg.evaluate("() => document.documentElement.className")
            mark('[장기 %d×%d] 저장이 꺼짐이어도 앱을 열면 바로 전체화면' % (w, h), 'pfs-on' in cls_boot, cls_boot)
            pg.click('#btnAI')
            pg.wait_for_timeout(320)
            pg.click('#btnScOk')
            pg.wait_for_timeout(900)
            st = pg.evaluate(JANGGI_BTNS)
            mark('[장기 %d×%d] 대국 시작 직후 전체화면' % (w, h), 'pfs-on' in st['html'], st['html'])
            mark('[장기 %d×%d] 한수쉼·기권·무르기·놓아보기 4버튼 모두 뷰포트 안 (100%%)' % (w, h),
                 not st['bad'] and st['btns']['btnUndo']['bottom'] <= h, (st['bad'], st['btns']['btnUndo']))
            mark('[장기 %d×%d] 판·하단 바가 겹치거나 넘치지 않는다' % (w, h), st['inside'] and not st['docOverflow'], (st['board'], st['ctrl'], st['docOverflow']))
            mark('[장기 %d×%d] --app-h 가 innerHeight 와 같다' % (w, h), st['appH'] == '%dpx' % h, (st['appH'], h))
            mark('[장기 %d×%d] requestFullscreen 호출 0회' % (w, h), st['reqFs'] == 0, st['reqFs'])
            pg.screenshot(path=SHOT + '/장기-%dx%d-시작전체화면.png' % (w, h))
            if (w, h) == (390, 680):
                # ③ 대국 중 전체화면을 손으로 끈다 → 여전히 버튼이 다 보여야 한다
                pg.click('#btnFullGame')
                pg.wait_for_timeout(450)
                off = pg.evaluate(JANGGI_BTNS)
                mark('[장기 390×680] 전체화면 해제(pfs-off) 상태 확인', 'pfs-off' in off['html'], off['html'])
                mark('[장기 390×680] 전체화면이 아니어도 4버튼 뷰포트 안 + 글자 안 잘림',
                     not off['bad'] and off['btns']['btnUndo']['bottom'] <= h, (off['bad'], off['btns']['btnUndo']))
                mark('[장기 390×680] 전체화면이 아니어도 판과 버튼이 겹치지 않는다', off['inside'], (off['board'], off['ctrl']))
                pg.screenshot(path=SHOT + '/장기-390x680-전체화면해제.png')
                # ④ 전체화면을 끈 채 '다시 두기'로 새 대국 → 다시 전체화면
                pg.click('#btnResign'); pg.wait_for_timeout(250)
                pg.click('#cfYes'); pg.wait_for_timeout(500)
                pg.click('#btnAgain'); pg.wait_for_timeout(800)
                again = pg.evaluate(JANGGI_BTNS)
                mark('[장기] 전체화면을 끈 채 새 대국을 시작하면 다시 전체화면', 'pfs-on' in again['html'] and not again['bad'], (again['html'], again['bad']))

        # ══════════════════════════════════════════════════════════
        print('== ② [포털 → 장기] 포털에서 눌러 들어가면 바로 전체화면 ==', flush=True)
        pg.set_viewport_size({'width': 390, 'height': 844})
        pg.goto(U('/index.html'), wait_until='load')
        pg.wait_for_timeout(900)
        pg.evaluate("() => { try { if (window.PFS) PFS.set(false, true); } catch(e){} }")   # 포털이 전체화면 꺼짐 상태였다고 가정
        pg.wait_for_timeout(200)
        link = pg.query_selector('[data-gz-card="janggi"] a.stretch')
        mark('[포털] 장기 카드 링크가 있다', bool(link))
        if link:
            link.evaluate("a => a.click()")
            pg.wait_for_load_state('load')
            pg.wait_for_timeout(600)
            cls = pg.evaluate("() => document.documentElement.className")
            mark('[포털 → 장기] 들어가자마자 전체화면(pfs-on)', 'pfs-on' in cls, cls)
            pg.click('#btnAI'); pg.wait_for_timeout(320); pg.click('#btnScOk'); pg.wait_for_timeout(900)
            st = pg.evaluate(JANGGI_BTNS)
            mark('[포털 → 장기] 대국 시작 직후 무르기 버튼이 뷰포트 안에 100% 보인다',
                 'pfs-on' in st['html'] and not st['bad'] and st['btns']['btnUndo']['bottom'] <= 844, (st['bad'], st['btns']['btnUndo']))
            pg.screenshot(path=SHOT + '/포털-장기-시작전체화면.png')

        # ══════════════════════════════════════════════════════════
        print('== ③ [오목] 시작 즉시 전체화면 · 하단 3버튼 뷰포트 안 ==', flush=True)
        for (w, h) in [(390, 844), (390, 680), (360, 640)]:
            pg.set_viewport_size({'width': w, 'height': h})
            pg.goto(U('/omok/index.html'), wait_until='load')
            pg.wait_for_timeout(450)
            cls_boot = pg.evaluate("() => document.documentElement.className")
            mark('[오목 %d×%d] 저장이 꺼짐이어도 앱을 열면 바로 전체화면' % (w, h), 'pfs-on' in cls_boot, cls_boot)
            pg.click('#btnStart'); pg.wait_for_timeout(200)
            pg.click('#modeSeg button[data-mode="local"]'); pg.wait_for_timeout(120)
            pg.click('#btnGo'); pg.wait_for_timeout(900)
            st = pg.evaluate(OMOK_BTNS)
            mark('[오목 %d×%d] 대국 시작 직후 전체화면' % (w, h), 'pfs-on' in st['html'], st['html'])
            mark('[오목 %d×%d] 무르기·메뉴·기권 3버튼 모두 뷰포트 안' % (w, h), not st['bad'] and st['btns']['btnUndo']['bottom'] <= h, (st['bad'], st['btns']['btnUndo']))
            mark('[오목 %d×%d] 판과 하단 바 겹침 없음' % (w, h), st['inside'], (st['board'], st['bar']))
            mark('[오목 %d×%d] requestFullscreen 호출 0회' % (w, h), st['reqFs'] == 0, st['reqFs'])
            pg.screenshot(path=SHOT + '/오목-%dx%d-시작전체화면.png' % (w, h))
            if (w, h) == (390, 680):
                pg.click('#btnFullGame'); pg.wait_for_timeout(450)
                off = pg.evaluate(OMOK_BTNS)
                mark('[오목 390×680] 전체화면 해제 상태에서도 3버튼 뷰포트 안', 'pfs-off' in off['html'] and not off['bad'], (off['html'], off['bad']))
                pg.screenshot(path=SHOT + '/오목-390x680-전체화면해제.png')

        print('== 콘솔 오류 ==', flush=True)
        mark('페이지·콘솔 오류 0건', len(errs) == 0, errs[:6])
        br.close()

    fails = [c for c in CHECKS if not c[1]]
    print('\n총 %d건 — 통과 %d, 실패 %d' % (len(CHECKS), len(CHECKS) - len(fails), len(fails)), flush=True)
    for n, _, e in fails:
        print('  FAIL ' + n + '  ' + str(e)[:220])
    return 1 if fails else 0


if __name__ == '__main__':
    raise SystemExit(main())
