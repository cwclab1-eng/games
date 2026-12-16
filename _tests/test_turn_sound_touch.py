#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 장기 · 한판 오목 — 2026-12-16 정석호 님 수정 4건 검증.

  ① 무르기 목소리에서 특수기호(~ ! ? · … - ( ) [ ] " ') 발음 제거 (undo_beg.js)
  ② 착수음 — 장기 나무 장기알 '딱!' / 잡을 때 묵직하게 · 오목 바둑돌 '탁!' + 첫 터치 오디오 잠금 해제
  ③ 누구 차례인지 정확히 표시 — 위 턴 배지 + 아래 플레이어 카드 [지금 차례] 하이라이트
  ④ 초대받은 손님 터치·선택 유지·스냅백(되돌아옴) 수정 — 주기 st 에 선택 유지, pendingMove 가드,
     방장 중복 mv 무시, 터치 판정 반경 0.72·touch-action

  python3 work/gh_games/_tests/test_turn_sound_touch.py
  (시험 환경 자원 한도가 빡빡하면) TST_BROWSER_ARGS="--single-process" python3 ...
"""
import os, sys, json, random, re, threading, http.server, socketserver, functools

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

GH = '/workspace/work/gh_games'
SHOT = '/workspace/documents/한판-턴표시-확인'
NS = 'tst%d' % random.randint(1000, 9999)
PORT = 8862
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


def new_page(ctx, errs, tag):
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: errs.append(tag + ':' + str(e)))

    def on_console(m):
        txt = m.text or ''
        if m.type != 'error':
            return
        if 'WebSocket' in txt or 'ERR_CONNECTION' in txt or 'net::' in txt or 'Failed to load resource' in txt:
            return
        errs.append(tag + ':console:' + txt)
    pg.on('console', on_console)
    return pg


# 오디오 노드 생성 횟수·주파수를 기록하는 계측기
PATCH_AUDIO = r"""() => {
  window.__aud = { osc: 0, buf: 0, freqs: [], gains: [] };
  const AC = window.AudioContext || window.webkitAudioContext;
  const P = AC.prototype;
  if (P.__audPatched) return;
  const co = P.createOscillator, cb = P.createBufferSource, cg = P.createGain;
  P.createOscillator = function () {
    window.__aud.osc++;
    const o = co.apply(this, arguments);
    const f = o.frequency.setValueAtTime.bind(o.frequency);
    o.frequency.setValueAtTime = function (v, t) { window.__aud.freqs.push(Math.round(v)); return f(v, t); };
    return o;
  };
  P.createBufferSource = function () { window.__aud.buf++; return cb.apply(this, arguments); };
  P.createGain = function () {
    const g = cg.apply(this, arguments);
    const ga = g.gain.exponentialRampToValueAtTime.bind(g.gain);
    g.gain.exponentialRampToValueAtTime = function (v, t) { if (v > 0.0002) window.__aud.gains.push(Math.round(v * 1000) / 1000); return ga(v, t); };
    return g;
  };
  P.__audPatched = true;
}"""


# 첫 터치에서 AudioContext.resume() 이 호출되는지 확인하는 가짜 suspended 상태 계측
PATCH_SUSPEND = r"""() => {
  const RealAC = window.AudioContext || window.webkitAudioContext;
  window.__resumeCalls = 0;
  function FakeAC() {
    const ctx = new RealAC();
    const r = ctx.resume.bind(ctx);
    ctx.resume = function () { window.__resumeCalls++; return r(); };
    Object.defineProperty(ctx, 'state', { get() { return window.__stillSuspend ? 'suspended' : 'running'; }, configurable: true });
    window.__fakeCtx = ctx;
    return ctx;
  }
  FakeAC.prototype = RealAC.prototype;
  window.AudioContext = FakeAC;
  window.webkitAudioContext = FakeAC;
  window.__stillSuspend = true;
}"""


def main():
    serve()
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage'] +
                              os.environ.get('TST_BROWSER_ARGS', '').split())
        ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        ctx.add_init_script(
            "try{localStorage.setItem('gamezone.profile.v1',JSON.stringify({uid:'uTURN0001',nick:'석호',since:Date.now()}))}catch(e){}")
        errs = []

        # ══════════════════════════════════════════════════════════
        print('== ① [단위] 무르기 목소리 — 특수기호 발음 제거 ==', flush=True)
        pg = new_page(ctx, errs, 'unit')
        pg.goto(U('/janggi/index.html'), wait_until='load')
        pg.wait_for_timeout(400)
        r = pg.evaluate(r"""() => {
          const UB = window.UndoBeg;
          const clean = UB.cleanSpeech;
          const bad = /[^0-9A-Za-z\uAC00-\uD7A3\s]/;
          const out = { version: UB.version, hasClean: typeof clean === 'function', lines: UB.lines.length, badLines: [], samples: {} };
          UB.lines.forEach((l, i) => { const c = clean(l); if (!c || bad.test(c)) out.badLines.push([i, c]); });
          out.sample = clean('아이고 형님~ 제발 딱 한 번만 물러주십쇼! 손이 미끄러졌어요~!');
          out.special = clean('"형님~ (제발!) …한 번만? [부탁] · - .,:;');
          out.num = clean('딱 1번만! 123~');
          /* speak() 가 정제된 문장을 SpeechSynthesisUtterance 에 넘기는지 */
          const spoken = [];
          Object.defineProperty(window, 'SpeechSynthesisUtterance', { configurable: true, value: function (t) { this.text = t; } });
          Object.defineProperty(window, 'speechSynthesis', { configurable: true, value: {
            speaking: false, pending: false, cancel() { }, getVoices() { return []; }, speak(u) { spoken.push(u.text); }
          } });
          UB.speak('아이고 형님~ 제발! 딱 한 번만(진짜로) 물러주십쇼~!');
          out.spoken = spoken.slice();
          const bg = UB.beg({ line: '아이고 형님~ 제발! 딱 한 번만 물러주십쇼~!', muted: true });
          out.spoken2 = spoken.slice();
          const el = document.getElementById('ubgBubble');
          out.bubble = el ? el.textContent : '';
          return out;
        }""")
        mark('UndoBeg v2 · cleanSpeech 제공', r['hasClean'] is True and r['version'] == 2, r)
        mark('대사 8종 모두 특수기호 없이 정제된다', r['lines'] == 8 and len(r['badLines']) == 0, r['badLines'])
        mark('샘플 — ~ ! 가 공백으로 바뀌어 읽힌다',
             r['sample'] == '아이고 형님 제발 딱 한 번만 물러주십쇼 손이 미끄러졌어요', r['sample'])
        mark('따옴표·괄호·말줄임·가운뎃점·하이픈도 발음에서 빠진다',
             r['special'] == '형님 제발 한 번만 부탁', r['special'])
        mark('숫자는 그대로 읽는다', r['num'] == '딱 1번만 123', r['num'])
        mark('speak() — 정제된 문장만 SpeechSynthesisUtterance 로 넘긴다',
             len(r['spoken']) == 1 and r['spoken'][0] == '아이고 형님 제발 딱 한 번만 진짜로 물러주십쇼', r['spoken'])
        mark('beg() 목소리도 정제된 문장', len(r['spoken2']) == 2 and '~' not in r['spoken2'][1] and '!' not in r['spoken2'][1], r['spoken2'])
        mark('말풍선 문구는 기호 그대로 남는다', '형님~' in r['bubble'] and '~!' in r['bubble'], r['bubble'])
        pg.close()

        # ══════════════════════════════════════════════════════════
        print('== ② [장기] 착수음(딱!) · 오디오 잠금 해제 ==', flush=True)
        pg = new_page(ctx, errs, 'j-audio')
        pg.goto(U('/janggi/index.html'), wait_until='load')
        pg.wait_for_timeout(350)
        pg.evaluate(PATCH_AUDIO)
        pg.click('#btnAI')
        pg.wait_for_timeout(250)
        pg.click('#btnScOk')
        pg.wait_for_timeout(500)
        pg.evaluate('() => { window.__aud = { osc: 0, buf: 0, freqs: [], gains: [] }; window.JANGGI_TEST.sound("move"); }')
        mv = pg.evaluate('() => window.__aud')
        mark('장기 착수음 — 나무 타격 노이즈 1회', mv['buf'] >= 1, mv)
        mark('장기 착수음 — 울림 860Hz·판 울림 190Hz', 860 in mv['freqs'] and 190 in mv['freqs'] and mv['osc'] >= 2, mv)
        pg.evaluate('() => { window.__aud = { osc: 0, buf: 0, freqs: [], gains: [] }; window.JANGGI_TEST.sound("cap"); }')
        cp = pg.evaluate('() => window.__aud')
        mark('장기 잡는 소리 — 더 묵직하게 두 번 울린다(노이즈 2회·울림 4회)',
             cp['buf'] >= 2 and cp['osc'] >= 4 and 560 in cp['freqs'] and 140 in cp['freqs'], cp)
        mark('장기 잡는 소리 — 착수음보다 낮고 큰 소리', cp['freqs'] != mv['freqs'] and max(cp['gains']) > max(mv['gains']), (cp['gains'], mv['gains']))
        # 실제 착수에서도 효과음이 난다
        pg.evaluate('() => { window.__aud = { osc: 0, buf: 0, freqs: [], gains: [] }; }')
        pg.evaluate('() => window.JANGGI_TEST.move(4, 3, 4, 4)')
        real = pg.evaluate('() => window.__aud')
        mark('장기 실제 착수 → 나무 딱 소리 재생', real['buf'] >= 1 and 860 in real['freqs'], real)
        # 소리 끔
        pg.evaluate('() => { window.JANGGI_TEST.setSound(false); window.__aud = { osc: 0, buf: 0, freqs: [], gains: [] }; window.JANGGI_TEST.sound("move"); }')
        off = pg.evaluate('() => window.__aud')
        mark('장기 효과음 끄면 소리 안 남', off['osc'] == 0 and off['buf'] == 0, off)
        pg.evaluate('() => window.JANGGI_TEST.setSound(true)')
        pg.close()

        # AudioContext.resume() 첫 터치 확인 — 장기
        pg = new_page(ctx, errs, 'j-unlock')
        pg.goto(U('/janggi/index.html'), wait_until='load')
        pg.wait_for_timeout(350)
        pg.evaluate(PATCH_SUSPEND)
        pg.mouse.click(200, 400)   # 첫 터치 (빈 곳)
        pg.wait_for_timeout(200)
        rc = pg.evaluate('() => window.__resumeCalls')
        mark('장기 — 첫 터치에서 AudioContext.resume() 호출', rc >= 1, rc)
        pg.close()

        print('== ② [오목] 착수음(탁!) · 오디오 잠금 해제 ==', flush=True)
        pg = new_page(ctx, errs, 'o-audio')
        pg.goto(U('/omok/index.html'), wait_until='load')
        pg.wait_for_timeout(350)
        pg.evaluate(PATCH_AUDIO)
        pg.click('#btnStart')
        pg.wait_for_timeout(200)
        pg.click('#btnGo')
        pg.wait_for_timeout(700)
        pg.evaluate('() => { window.__aud = { osc: 0, buf: 0, freqs: [], gains: [] }; window.OMOK_TEST.sound("place"); }')
        pl = pg.evaluate('() => window.__aud')
        mark('오목 착수음 — 짧은 노이즈 타격 1회', pl['buf'] >= 1, pl)
        mark('오목 착수음 — 맑은 울림 1180·2380Hz + 나무판 210Hz', 1180 in pl['freqs'] and 2380 in pl['freqs'] and 210 in pl['freqs'] and pl['osc'] >= 3, pl)
        pg.evaluate('() => { window.__aud = { osc: 0, buf: 0, freqs: [], gains: [] }; }')
        pg.evaluate('() => window.OMOK_TEST.play(7, 7)')
        real = pg.evaluate('() => window.__aud')
        mark('오목 실제 착수 → 탁 소리 재생', real['buf'] >= 1 and 1180 in real['freqs'], real)
        pg.evaluate('() => { window.OMOK_TEST.setSound(false); window.__aud = { osc: 0, buf: 0, freqs: [], gains: [] }; window.OMOK_TEST.sound("place"); }')
        off = pg.evaluate('() => window.__aud')
        mark('오목 효과음 끄면 소리 안 남', off['osc'] == 0 and off['buf'] == 0, off)
        pg.evaluate('() => window.OMOK_TEST.setSound(true)')
        pg.close()

        pg = new_page(ctx, errs, 'o-unlock')
        pg.goto(U('/omok/index.html'), wait_until='load')
        pg.wait_for_timeout(350)
        pg.evaluate(PATCH_SUSPEND)
        pg.mouse.click(200, 400)
        pg.wait_for_timeout(200)
        rc = pg.evaluate('() => window.__resumeCalls')
        mark('오목 — 첫 터치에서 AudioContext.resume() 호출', rc >= 1, rc)
        pg.close()

        # ══════════════════════════════════════════════════════════
        print('== ③ [장기] 차례 표시 — AI · 한 폰 ==', flush=True)
        pg = new_page(ctx, errs, 'j-turn')
        pg.goto(U('/janggi/index.html'), wait_until='load')
        pg.wait_for_timeout(400)
        pg.click('#btnAI')
        pg.wait_for_timeout(280)
        pg.click('#btnScOk')
        pg.wait_for_timeout(600)
        a = pg.evaluate('() => ({ ui: window.JANGGI_TEST.turnUi(), app: window.JANGGI_TEST.app() })')
        ui = a['ui']
        mark('장기 AI — 위 배지 "내 차례 (초)"', ui['chip'] == '내 차례 (초)', ui)
        mark('장기 AI — 왼쪽(나, 초) 카드에 밝은 테두리 + [지금 차례]',
             'turn-on' in ui['cardL'] and ui['nowL'] != 'none' and ui['nowR'] == 'none' and 'turn-on' not in ui['cardR'], ui)
        mark('장기 AI — 배지 색이 초(파랑)로 강조', 'cho' in ui['chipCls'] and 'mine' in ui['chipCls'], ui['chipCls'])
        pg.screenshot(path=SHOT + '/01-장기-AI-내차례-초.png')
        a2 = pg.evaluate('() => { window.JANGGI_TEST.move(4, 3, 4, 4); return window.JANGGI_TEST.turnUi(); }')
        mark('장기 AI — 내 수 직후 "상대 차례 (한)"', a2['chip'] == '상대 차례 (한)', a2)
        mark('장기 AI — 오른쪽(상대, 한) 카드로 하이라이트가 옮겨간다',
             'turn-on' in a2['cardR'] and a2['nowR'] != 'none' and 'turn-on' not in a2['cardL'] and a2['nowL'] == 'none', a2)
        pg.wait_for_timeout(1400)
        a3 = pg.evaluate('() => window.JANGGI_TEST.turnUi()')
        mark('장기 AI — AI 응수 뒤 다시 "내 차례 (초)"', a3['chip'] == '내 차례 (초)' and 'turn-on' in a3['cardL'], a3)
        # AI 가 한(漢)이면?
        pg.click('#btnExitGame')
        pg.wait_for_timeout(200)
        pg.click('#cfYes')
        pg.wait_for_timeout(400)
        pg.click('#segSide button[data-v="2"]')
        pg.click('#btnAI')
        pg.wait_for_timeout(280)
        pg.click('#btnScOk')
        pg.wait_for_timeout(120)      # AI(초)가 첫 수를 두기 전
        a4 = pg.evaluate('() => window.JANGGI_TEST.turnUi()')
        mark('장기 AI(한) — 첫 수는 초라 "상대 차례 (초)"', a4['chip'] == '상대 차례 (초)', a4)
        pg.close()

        pg = new_page(ctx, errs, 'j-local')
        pg.goto(U('/janggi/index.html'), wait_until='load')
        pg.wait_for_timeout(400)
        pg.click('#btnLocal')
        pg.wait_for_timeout(300)
        pg.click('#btnScOk')
        pg.wait_for_timeout(600)
        l1 = pg.evaluate('() => window.JANGGI_TEST.turnUi()')
        mark('장기 한 폰 — "초 차례"', l1['chip'] == '초 차례', l1)
        mark('장기 한 폰 — 초 카드 [지금 차례]', 'turn-on' in l1['cardL'] and l1['nowL'] != 'none', l1)
        pg.screenshot(path=SHOT + '/02-장기-한폰-초차례.png')
        l2 = pg.evaluate('() => { window.JANGGI_TEST.move(4, 3, 4, 4); return window.JANGGI_TEST.turnUi(); }')
        mark('장기 한 폰 — 수를 두면 "한 차례" + 한 카드 하이라이트',
             l2['chip'] == '한 차례' and 'turn-on' in l2['cardR'] and l2['nowR'] != 'none', l2)
        pg.wait_for_timeout(350)
        pg.screenshot(path=SHOT + '/03-장기-한폰-한차례.png')
        pg.close()

        # ══════════════════════════════════════════════════════════
        print('== ③④ [장기] 온라인 — 차례 표시 · 손님 터치 · 선택 유지 · 스냅백 ==', flush=True)
        pa = new_page(ctx, errs, 'j-online-host')
        pb = new_page(ctx, errs, 'j-online-guest')
        pa.goto(U('/janggi/index.html', 'test=bc'), wait_until='load')
        pa.wait_for_timeout(450)
        pa.click('#btnOnline')
        pa.wait_for_timeout(280)
        pa.click('#btnMake')
        pa.wait_for_timeout(280)
        pa.click('#btnScOk')
        pa.wait_for_timeout(900)
        code = pa.inner_text('#lobbyCode').strip()
        mark('장기 온라인 — 방 코드', len(code) == 4, code)
        pb.goto(U('/janggi/index.html', 'test=bc'), wait_until='load')
        pb.wait_for_timeout(400)
        pb.click('#btnOnline')
        pb.wait_for_timeout(250)
        pb.fill('#inCode', code)
        pb.click('#btnJoin')
        pb.wait_for_timeout(380)
        pb.click('#btnScOk')
        pb.wait_for_timeout(2300)
        a = pa.evaluate('() => window.JANGGI_TEST.app()')
        b = pb.evaluate('() => window.JANGGI_TEST.app()')
        mark('장기 온라인 — 양쪽 대국 시작', a['screen'] == 'scr-game' and b['screen'] == 'scr-game' and b['role'] == 'guest', (a['screen'], b['screen']))
        hu = pa.evaluate('() => window.JANGGI_TEST.turnUi()')
        gu = pb.evaluate('() => window.JANGGI_TEST.turnUi()')
        mark('장기 온라인 — 방장 화면 "내 차례 (초)"', hu['chip'] == '내 차례 (초)', hu)
        mark('장기 온라인 — 손님 화면 "상대 차례 (초)" + 상대(오른쪽) 카드 하이라이트',
             gu['chip'] == '상대 차례 (초)' and 'turn-on' in gu['cardR'] and gu['left'] == 2, gu)

        # 방장이 둔다 → 손님 차례
        pa.evaluate('() => window.JANGGI_TEST.move(4, 3, 4, 4)')
        pb.wait_for_timeout(1700)
        b = pb.evaluate('() => window.JANGGI_TEST.app()')
        gu = pb.evaluate('() => window.JANGGI_TEST.turnUi()')
        mark('장기 온라인 — 방장 수가 손님에게 전달', b['mv'] >= 1 and b['turn'] == 2, b)
        mark('장기 온라인 — 손님 차례가 되면 "내 차례 (한)" + 내 카드(왼쪽) 하이라이트',
             gu['chip'] == '내 차례 (한)' and 'turn-on' in gu['cardL'], gu)
        pb.screenshot(path=SHOT + '/04-장기-온라인-손님-내차례-한.png')

        # 터치 판정 — 칸 모서리 쪽(가로·세로 각 0.45칸, 중심에서 0.64칸)을 실제 마우스 터치로 눌러도 잡힌다
        c = pb.evaluate('''() => { const T = window.JANGGI_TEST, c = T.cellXY(4, 6), cell = T.board().cell;
          return { x: c.x + cell * 0.45, y: c.y + cell * 0.45, cell: cell }; }''')
        pb.mouse.click(c['x'], c['y'])
        pb.wait_for_timeout(180)
        b = pb.evaluate('() => window.JANGGI_TEST.app()')
        mark('손님 — 기물에서 대각 0.64칸 벗어난 터치도 정확히 잡힌다(반경 0.62→0.72)', b['sel'] == 4 + 6 * 9, b['sel'])
        mark('손님 — 이동 가능 자리 표시', len(b['targets']) >= 2, b['targets'])

        # 주기 동기화(1.5초)가 두 번 넘게 와도 고른 장기알이 풀리지 않는다
        pb.wait_for_timeout(3400)
        b2 = pb.evaluate('() => window.JANGGI_TEST.app()')
        mark('손님 — 3.4초(주기 st 2회 이상) 지나도 선택이 그대로 유지된다',
             b2['sel'] == 4 + 6 * 9 and len(b2['targets']) >= 2, (b2['sel'], b2['targets']))

        # 터치 CSS
        cs = pb.evaluate('''() => { const s = getComputedStyle(document.getElementById('board'));
          return { ta: s.touchAction, us: s.userSelect, hl: s.webkitTapHighlightColor }; }''')
        mark('손님 — #board touch-action:none · user-select:none · 탭 하이라이트 없음',
             cs['ta'] == 'none' and cs['us'] == 'none' and ('rgba(0, 0, 0, 0)' in cs['hl'] or cs['hl'] == 'transparent'), cs)
        rad = pb.evaluate('''() => { const T = window.JANGGI_TEST, c = T.cellXY(4, 6), o = T.cellXY(0, 0), cell = T.board().cell;
          return { inDiag: T.tapXY(c.x + cell * 0.45, c.y + cell * 0.45),
                   outFar: T.tapXY(o.x - cell, o.y), want: 4 + 6 * 9 }; }''')
        mark('터치 판정 반경 0.72칸 — 칸 모서리(중심에서 0.64칸)는 잡히고 판 밖은 -1',
             rad['inDiag'] == rad['want'] and rad['outFar'] == -1, rad)

        # 스냅백 경합 — 방장이 손님 수를 처리하기 전에 보낸 주기 st(mv 1)가 손님에 도착
        old_mv = pb.evaluate('() => window.JANGGI_TEST.app().mv')
        pa.evaluate('() => window.JANGGI_TEST.holdNet(true)')
        bseq0 = pa.evaluate('() => window.JANGGI_TEST.bseq()')
        ok_move = pb.evaluate('() => window.JANGGI_TEST.move(4, 6, 4, 5)')
        pb.wait_for_timeout(80)
        g_mid = pb.evaluate('() => ({ mv: window.JANGGI_TEST.app().mv, pend: window.JANGGI_TEST.pending(), turn: window.JANGGI_TEST.app().turn })')
        mark('손님 착수 — 즉시 내 판이 1수 앞서고 pendingMove 기록', ok_move is True and g_mid['mv'] == old_mv + 1 and g_mid['pend'] and g_mid['pend']['mv'] == old_mv + 1, g_mid)
        pb.wait_for_timeout(1900)
        pa_mid = pa.evaluate('() => ({ mv: window.JANGGI_TEST.app().mv, q: window.JANGGI_TEST.queued(), bseq: window.JANGGI_TEST.bseq() })')
        g_mid2 = pb.evaluate('() => ({ mv: window.JANGGI_TEST.app().mv, pend: window.JANGGI_TEST.pending(), turn: window.JANGGI_TEST.app().turn })')
        mark('(경합 조건) 방장이 손님 수를 붙잡은 동안 주기 st 를 새로 보냈다',
             pa_mid['q'] >= 1 and pa_mid['bseq'] > bseq0 and pa_mid['mv'] == old_mv, pa_mid)
        mark('손님 — 처리 전 낡은 주기 st 가 와도 말이 되돌아가지 않는다',
             g_mid2['mv'] == old_mv + 1 and g_mid2['pend'] is not None, g_mid2)

        # 방장이 막아 둔 수를 처리 → 방장 방송이 손님에 도착
        pa.evaluate('() => window.JANGGI_TEST.holdNet(false)')
        pb.wait_for_timeout(700)
        ah = pa.evaluate('() => window.JANGGI_TEST.app()')
        bg = pb.evaluate('() => window.JANGGI_TEST.app()')
        pend_after = pb.evaluate('() => window.JANGGI_TEST.pending()')
        mark('방장이 손님 수를 처리하면 양쪽 판이 같은 수로 맞는다',
             ah['mv'] == old_mv + 1 and bg['mv'] == old_mv + 1 and ah['turn'] == 1, (ah['mv'], bg['mv']))
        mark('손님 pendingMove 해제', pend_after is None, pend_after)

        # 방장 — 중복·낡은 mv 무시
        logN = pa.evaluate('() => window.JANGGI_TEST.app().log.length')
        pa.evaluate('(d) => window.JANGGI_TEST.deliver(d)', {'t': 'mv', 'f': 4 + 6 * 9, 'tt': 4 + 5 * 9, 'mv': old_mv + 1})
        pa.wait_for_timeout(150)
        ah2 = pa.evaluate('() => window.JANGGI_TEST.app()')
        mark('방장 — 이미 처리한 mv 중복이 와도 무시한다', ah2['mv'] == old_mv + 1 and len(ah2['log']) == logN, (ah2['mv'], len(ah2['log']), logN))

        # 실제 손님 터치 두 번으로 착수 (방장 차례 수 다음)
        pa.evaluate('() => window.JANGGI_TEST.move(0, 3, 0, 4)')
        pb.wait_for_timeout(1700)
        b3 = pb.evaluate('() => window.JANGGI_TEST.app()')
        mark('손님 차례 재확인', b3['turn'] == 2 and b3['mv'] == old_mv + 2, b3)
        c1 = pb.evaluate('() => window.JANGGI_TEST.cellXY(0, 6)')
        pb.mouse.click(c1['x'], c1['y'])
        pb.wait_for_timeout(160)
        s1 = pb.evaluate('() => window.JANGGI_TEST.app().sel')
        mark('손님 — 실제 터치로 병 선택', s1 == 0 + 6 * 9, s1)
        c2 = pb.evaluate('() => window.JANGGI_TEST.cellXY(0, 5)')
        pb.mouse.click(c2['x'], c2['y'])
        pb.wait_for_timeout(900)
        ah3 = pa.evaluate('() => window.JANGGI_TEST.app()')
        bg3 = pb.evaluate('() => window.JANGGI_TEST.app()')
        mark('손님 — 실제 터치 두 번으로 착수해 방장·손님 판이 함께 움직인다',
             ah3['mv'] == old_mv + 3 and bg3['mv'] == old_mv + 3 and ah3['turn'] == 1, (ah3['mv'], bg3['mv']))
        # 잠시 뒤에도 되돌아가지 않는다
        pb.wait_for_timeout(1800)
        bg4 = pb.evaluate('() => window.JANGGI_TEST.app()')
        mark('손님 — 1.8초 뒤에도 판이 그대로(되돌아옴 없음)', bg4['mv'] == old_mv + 3 and bg4['turn'] == 1, (bg4['mv'], bg4['turn']))
        pa.close()
        pb.close()

        # ══════════════════════════════════════════════════════════
        print('== ③ [오목] 차례 표시 — AI · 한 폰 ==', flush=True)
        pg = new_page(ctx, errs, 'o-turn')
        pg.goto(U('/omok/index.html'), wait_until='load')
        pg.wait_for_timeout(400)
        pg.click('#btnStart')
        pg.wait_for_timeout(180)
        pg.click('#btnGo')
        pg.wait_for_timeout(3300)     # 1국 시작 배너가 걷힌 뒤
        t1 = pg.evaluate('() => window.OMOK_TEST.turnUi()')
        mark('오목 AI — 위 턴 배지 "내 차례 / 흑 ●"', t1['badgeMain'] == '내 차례' and t1['badgeSub'] == '흑 ●' and 'mine' in t1['badgeCls'], t1)
        mark('오목 AI — 상태 배지 "내 차례 (흑 ●)"', t1['status'] == '내 차례 (흑 ●)' and 'mine' in t1['statusCls'], (t1['status'], t1['statusCls']))
        mark('오목 AI — 상단 내 카드·하단 내 승수 카드에 [지금 차례]',
             'on' in t1['chipMe'].split() and 'on' in t1['cntMe'].split() and t1['nowMe'] != 'none' and t1['nowOp'] == 'none'
             and 'on' not in t1['chipOp'].split() and 'on' not in t1['cntOp'].split(), t1)
        pg.screenshot(path=SHOT + '/05-오목-AI-내차례-흑.png')
        t2 = pg.evaluate('() => { window.OMOK_TEST.play(7, 7); return window.OMOK_TEST.turnUi(); }')
        mark('오목 AI — 내 수 직후 "상대 차례 / 백 ○"', t2['badgeMain'] == '상대 차례' and t2['badgeSub'] == '백 ○' and 'op' in t2['badgeCls'], t2)
        mark('오목 AI — 상태 배지 "상대 차례 (백 ○)"', t2['status'] == '상대 차례 (백 ○)' and 'op' in t2['statusCls'], (t2['status'], t2['statusCls']))
        mark('오목 AI — 상대 카드(상단·하단)로 하이라이트 이동',
             'on' in t2['chipOp'].split() and 'on' in t2['cntOp'].split() and t2['nowOp'] != 'none' and t2['nowMe'] == 'none', t2)
        pg.wait_for_timeout(1300)
        t3 = pg.evaluate('() => window.OMOK_TEST.turnUi()')
        mark('오목 AI — AI 응수 뒤 다시 "내 차례 (흑 ●)"', t3['badgeMain'] == '내 차례' and t3['badgeSub'] == '흑 ●' and 'on' in t3['chipMe'].split(), t3)
        pg.close()

        pg = new_page(ctx, errs, 'o-local')
        pg.goto(U('/omok/index.html'), wait_until='load')
        pg.wait_for_timeout(400)
        pg.click('#btnStart')
        pg.wait_for_timeout(180)
        pg.click('#modeSeg button[data-mode="local"]')
        pg.wait_for_timeout(120)
        pg.click('#btnGo')
        pg.wait_for_timeout(3300)
        l1 = pg.evaluate('() => window.OMOK_TEST.turnUi()')
        mark('오목 한 폰 — "흑 ● 차례"', l1['status'] == '흑 ● 차례' and l1['badgeMain'] == '흑 차례' and l1['badgeSub'] == '●', l1)
        mark('오목 한 폰 — 왼쪽(흑) 카드 하이라이트', 'on' in l1['chipMe'].split() and 'on' in l1['cntMe'].split() and l1['nowMe'] != 'none', l1)
        pg.screenshot(path=SHOT + '/06-오목-한폰-흑차례.png')
        l2 = pg.evaluate('() => { window.OMOK_TEST.play(7, 7); return window.OMOK_TEST.turnUi(); }')
        mark('오목 한 폰 — 두면 "백 ○ 차례" + 오른쪽(백) 카드 하이라이트',
             l2['status'] == '백 ○ 차례' and l2['badgeMain'] == '백 차례' and l2['badgeSub'] == '○'
             and 'on' in l2['chipOp'].split() and 'on' in l2['cntOp'].split() and l2['nowOp'] != 'none', l2)
        pg.wait_for_timeout(350)
        pg.screenshot(path=SHOT + '/07-오목-한폰-백차례.png')
        pg.close()

        # ══════════════════════════════════════════════════════════
        print('== ③④ [오목] 온라인 — 차례 표시 · 손님 선택 유지 · 중복 방어 ==', flush=True)
        pa = new_page(ctx, errs, 'o-online-host')
        pb = new_page(ctx, errs, 'o-online-guest')
        pa.goto(U('/omok/index.html', 'test=bc'), wait_until='load')
        pa.wait_for_timeout(450)
        pa.click('#btnStart')
        pa.wait_for_timeout(150)
        pa.click('#modeSeg button[data-mode="online"]')
        pa.wait_for_timeout(100)
        pa.fill('#inName', '형님')
        pa.click('#btnGo')
        pa.wait_for_timeout(700)
        code = pa.inner_text('#lobbyCode').strip()
        mark('오목 온라인 — 방 코드', len(code) == 4, code)
        pb.goto(U('/omok/index.html', 'test=bc&r=%s&auto=1' % code), wait_until='load')
        pb.wait_for_timeout(2300)
        a = pa.evaluate('() => window.OMOK_TEST.app()')
        b = pb.evaluate('() => window.OMOK_TEST.app()')
        mark('오목 온라인 — 양쪽 대국 시작', a['screen'] == 'scr-game' and b['screen'] == 'scr-game', (a['screen'], b['screen']))
        mark('오목 온라인 — 방장 흑 / 손님 백', a['myColor'] == 1 and b['myColor'] == 2, (a['myColor'], b['myColor']))
        pa.wait_for_timeout(3200)
        hu = pa.evaluate('() => window.OMOK_TEST.turnUi()')
        gu = pb.evaluate('() => window.OMOK_TEST.turnUi()')
        mark('오목 온라인 — 방장 "내 차례 (흑 ●)"', hu['status'] == '내 차례 (흑 ●)' and hu['badgeMain'] == '내 차례' and 'mine' in hu['badgeCls'], hu)
        mark('오목 온라인 — 손님 "상대 차례 (흑 ●)" + 상대 카드(오른쪽) 하이라이트',
             gu['status'] == '상대 차례 (흑 ●)' and gu['badgeMain'] == '상대 차례' and gu['badgeSub'] == '흑 ●'
             and 'on' in gu['chipOp'].split() and 'on' in gu['cntOp'].split(), gu)

        # 방장 흑 착수 → 손님 차례
        pa.evaluate('() => window.OMOK_TEST.play(7, 7)')
        pb.wait_for_timeout(1700)
        b = pb.evaluate('() => window.OMOK_TEST.app()')
        gu2 = pb.evaluate('() => window.OMOK_TEST.turnUi()')
        mark('오목 온라인 — 방장 수가 손님에게 전달', b['mv'] >= 1, b['mv'])
        mark('오목 온라인 — 손님 차례 "내 차례 (백 ○)" + 내 카드(왼쪽) 하이라이트',
             gu2['status'] == '내 차례 (백 ○)' and gu2['badgeMain'] == '내 차례' and gu2['badgeSub'] == '백 ○'
             and 'on' in gu2['chipMe'].split() and 'on' in gu2['cntMe'].split(), gu2)
        pb.screenshot(path=SHOT + '/08-오목-온라인-손님-내차례-백.png')

        # 손님 — 첫 탭으로 확대, 3.2초(주기 st 2회 이상) 지나도 확대·미리보기 유지
        pb.evaluate('() => window.OMOK_TEST.tap(8 * 22 + 9)')
        pb.wait_for_timeout(200)
        p1 = pb.evaluate('() => window.OMOK_TEST.preview()')
        mark('오목 손님 — 첫 탭으로 그 자리 확대', p1['focus'] is True, p1)
        pb.wait_for_timeout(3200)
        p2 = pb.evaluate('() => window.OMOK_TEST.preview()')
        mark('오목 손님 — 3.2초(주기 st 2회 이상) 지나도 확대가 풀리지 않는다', p2['focus'] is True, p2)
        pb.evaluate('() => window.OMOK_TEST.tap(8 * 22 + 9)')
        pb.wait_for_timeout(200)
        p3 = pb.evaluate('() => window.OMOK_TEST.preview()')
        mark('오목 손님 — 확대 상태에서 누르면 미리보기 돌', p3['focus'] is True and p3['preview'] == 8 * 22 + 9, p3)
        pb.wait_for_timeout(1700)
        p4 = pb.evaluate('() => window.OMOK_TEST.preview()')
        mark('오목 손님 — 주기 st 가 와도 미리보기 선택이 유지된다', p4['preview'] == 8 * 22 + 9, p4)

        # 스냅백·중복 경합 — 방장이 손님 수를 붙잡은 동안 주기 st 를 새로 보낸다
        pa.evaluate('() => window.OMOK_TEST.holdNet(true)')
        bseq0 = pa.evaluate('() => window.OMOK_TEST.bseq()')
        pb.evaluate('() => window.OMOK_TEST.play(8, 9)')
        pb.wait_for_timeout(120)
        g1 = pb.evaluate('() => ({ mv: window.OMOK_TEST.app().mv, pend: window.OMOK_TEST.pending() })')
        mark('오목 손님 — 착수 요청 시 pendingMove 기록', g1['pend'] is not None and g1['pend']['mv'] == 2, g1)
        pb.wait_for_timeout(1800)
        pa_mid = pa.evaluate('() => ({ mv: window.OMOK_TEST.app().mv, q: window.OMOK_TEST.queued(), bseq: window.OMOK_TEST.bseq() })')
        mark('(경합 조건) 방장이 손님 수를 붙잡은 동안 주기 st 를 새로 보냈다',
             pa_mid['q'] >= 1 and pa_mid['bseq'] > bseq0 and pa_mid['mv'] == 1, pa_mid)
        g2 = pb.evaluate('() => ({ mv: window.OMOK_TEST.app().mv, pend: window.OMOK_TEST.pending() })')
        mark('오목 손님 — 낡은 주기 st 에도 판·대기 표시가 흔들리지 않는다', g2['mv'] == 1 and g2['pend'] is not None and g2['pend']['mv'] == 2, g2)
        pa.evaluate('() => window.OMOK_TEST.holdNet(false)')
        pb.wait_for_timeout(700)
        ah = pa.evaluate('() => window.OMOK_TEST.app()')
        bg = pb.evaluate('() => window.OMOK_TEST.app()')
        ht = pa.evaluate('() => window.OMOK_TEST.forceTurn()')
        pend_after = pb.evaluate('() => window.OMOK_TEST.pending()')
        mark('오목 — 방장이 처리하면 양쪽 판이 같은 수가 된다', ah['mv'] == 2 and bg['mv'] == 2 and ht == 1, (ah['mv'], bg['mv'], ht))
        mark('오목 손님 — pendingMove 해제', pend_after is None, pend_after)
        logN = pa.evaluate('() => window.OMOK_TEST.app().mv')
        pa.evaluate('(d) => window.OMOK_TEST.deliver(d)', {'t': 'mv', 'r': 8, 'c': 9, 'mv': 2})
        pa.wait_for_timeout(150)
        ah2 = pa.evaluate('() => window.OMOK_TEST.app()')
        mark('오목 방장 — 중복 mv(같은 mv 번호)는 무시한다', ah2['mv'] == logN, (ah2['mv'], logN))
        # 방장이 한 수 더 → 손님 차례와 차례 표시가 다시 맞는다
        pa.evaluate('() => window.OMOK_TEST.play(7, 8)')
        pb.wait_for_timeout(1700)
        gu3 = pb.evaluate('() => window.OMOK_TEST.turnUi()')
        mark('오목 온라인 — 다음 손님 차례에도 "내 차례 (백 ○)"', gu3['status'] == '내 차례 (백 ○)' and 'on' in gu3['chipMe'].split(), gu3)
        pa.close()
        pb.close()

        # ══════════════════════════════════════════════════════════
        print('== [레이아웃] 390×844 — 위·아래 잘림·넘침 없음 ==', flush=True)
        pg = new_page(ctx, errs, 'layout')
        pg.goto(U('/janggi/index.html'), wait_until='load')
        pg.wait_for_timeout(350)
        pg.click('#btnAI')
        pg.wait_for_timeout(250)
        pg.click('#btnScOk')
        pg.wait_for_timeout(600)
        jl = pg.evaluate('''() => { const tb = document.getElementById('turnChip').getBoundingClientRect();
          const cl = document.getElementById('cardL').getBoundingClientRect();
          const bar = document.querySelector('.prow').getBoundingClientRect();
          return { chipIn: tb.left >= 0 && tb.right <= innerWidth && tb.top >= 0, cardIn: cl.right <= innerWidth && cl.left >= 0,
                   cardInBar: cl.bottom <= bar.bottom + 1 && cl.top >= bar.top - 1, sw: document.documentElement.scrollWidth, vw: innerWidth }; }''')
        mark('장기 — 턴 배지·[지금 차례] 카드가 화면 안에 있고 하단 바를 넘지 않는다',
             jl['chipIn'] and jl['cardIn'] and jl['cardInBar'] and jl['sw'] <= jl['vw'], jl)
        pg.close()

        pg = new_page(ctx, errs, 'layout-o')
        pg.goto(U('/omok/index.html'), wait_until='load')
        pg.wait_for_timeout(350)
        pg.click('#btnStart')
        pg.wait_for_timeout(150)
        pg.click('#btnGo')
        pg.wait_for_timeout(900)
        ol = pg.evaluate('''() => { const b = document.getElementById('turnBadge').getBoundingClientRect();
          const cm = document.getElementById('chipMe').getBoundingClientRect(), co = document.getElementById('chipOp').getBoundingClientRect();
          const cnt = document.getElementById('cntMe').getBoundingClientRect();
          return { badgeIn: b.left >= 0 && b.right <= innerWidth && b.top >= 0 && b.width >= 40,
                   chipIn: cm.left >= 0 && co.right <= innerWidth, cntIn: cnt.bottom <= innerHeight,
                   overlap: !(cm.right <= b.left + 0.5 || b.right <= cm.left + 0.5) && !(co.left >= b.right - 0.5 || b.left >= co.right - 0.5),
                   sw: document.documentElement.scrollWidth, vw: innerWidth }; }''')
        mark('오목 — 턴 배지가 화면 안에 있고 위 칩과 겹치지 않는다',
             ol['badgeIn'] and ol['chipIn'] and ol['cntIn'] and not ol['overlap'] and ol['sw'] <= ol['vw'], ol)
        pg.close()

        print('== 콘솔 오류 ==', flush=True)
        mark('페이지·콘솔 오류 0건', len(errs) == 0, errs[:4])
        br.close()

    fails = [c for c in CHECKS if not c[1]]
    print('\n총 %d건 — 통과 %d, 실패 %d' % (len(CHECKS), len(CHECKS) - len(fails), len(fails)), flush=True)
    for n, _, e in fails:
        print('  FAIL ' + n + '  ' + str(e)[:200])
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
