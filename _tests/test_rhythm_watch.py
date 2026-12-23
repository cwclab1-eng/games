#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 리듬 — 👀 관전 모드 E2E 검증.

  python3 work/gh_games/_tests/test_rhythm_watch.py

검사 항목
  · 홈·곡 선택 화면의 "지금 플레이 중" 관전 목록 · 방 코드 입력 관전
  · 플레이어가 곡을 시작하면 4자리 방 코드 생성 · PortalPresence.setRoom · status=playing
  · 송출 패킷 — 곡 메타(meta) · 실시간 판정 프레임(f, 0.25초) · 결과(res)
  · 포털 [👀 관전] 버튼 → /rhythm/index.html?watch=코드
  · 관전자(?watch=) — 수록곡이면 같은 음원·채보로 3D 레일을 동기화 재생
    · 🔊 소리 켜기 버튼(자동재생 차단) → 누르면 소리 재생·시간 진행
    · 관전 바 "👀 ○○ 님 플레이 관전 중 (관전자 N명)" + [나가기]
    · 읽기 전용(터치·키 입력 무시) · HUD 점수·콤보·판정·진행도가 플레이어와 동기화
  · 기기 전용 곡(비공개 로컬 곡) — "상대 기기 전용 곡 · 실시간 판정 중계 중" 배지,
    송출된 노트 타임라인(nt)으로 레일 노트를 그리고 실시간 판정을 중계
  · 곡 종료 → 관전자 화면에도 결과 화면(등급·점수·판정·관전 배지)
  · 관전 나가기 → 홈 복귀 · 주소 정리
  · 관전 시계(프레임 스킵 개선) — 네트워크 지터(50~180ms) 시뮬레이션에서 localTm 이 역행·점프 없이
    소프트 보간(0.08~0.60초 구간)되고, 최초 수신·일시정지 전환만 즉시 동기화
  · 음원 드리프트 — 0.35~0.60초 어긋남은 currentTime 점프 없이 playbackRate(0.96~1.04) 로 보정,
    0.08초 안이면 1.0 복귀, 0.60초 이상만 currentTime 점프
  · 판정 이벤트 분산 처리 · 보이는 구간 노트만 renderer 에 전달(visNotes) · 페이지/콘솔 오류 0
  · 390×844 레이아웃(가로 스크롤 없음) · requestFullscreen 0회 · 페이지/콘솔 오류 0
"""
import os, sys, threading, http.server, socketserver, functools, re, base64, struct, math, wave, io

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
sys.path.insert(0, '/workspace/work/gh_games/_tests')
from playwright.sync_api import sync_playwright
import local_mqtt

try:
    threading.stack_size(512 * 1024)
except Exception:
    pass

GH = '/workspace/work/gh_games'
PORT = 8886
BROKER_PORT = 8887
BASE = 'http://127.0.0.1:%d' % PORT
NS = 'rhw'
SHOT = '/workspace/documents/한판리듬-확인'
os.makedirs(SHOT, exist_ok=True)

CHECKS = []


def ck(name, ok, extra=''):
    CHECKS.append((name, bool(ok), str(extra)))
    print(('  ✓ ' if ok else '  ✗ ') + name + (('  << ' + str(extra)[:300]) if (extra and not ok) else ''), flush=True)
    return bool(ok)


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header('Accept-Ranges', 'bytes')
        super().end_headers()


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve():
    httpd = S(('127.0.0.1', PORT), functools.partial(H, directory=GH))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()


with open(os.path.join(GH, 'portal_presence.js'), encoding='utf-8') as f:
    _psrc = f.read()
PATCHED_PRESENCE = re.sub(r"var BROKERS = \[[\s\S]*?\];",
                          "var BROKERS = [{ name: 'LOCAL', url: 'ws://127.0.0.1:%d/mqtt' }];" % BROKER_PORT, _psrc, count=1)
assert 'LOCAL' in PATCHED_PRESENCE
with open(os.path.join(GH, 'rhythm', 'net.js'), encoding='utf-8') as f:
    _nsrc = f.read()
PATCHED_NET = re.sub(r"brokers: \[[\s\S]*?\],",
                     "brokers: [{ name: 'LOCAL', url: 'ws://127.0.0.1:%d/mqtt' }]," % BROKER_PORT, _nsrc, count=1)
assert 'LOCAL' in PATCHED_NET


def new_ctx(br, uid, nick):
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    ctx.route('**/portal_presence.js', lambda r: r.fulfill(
        status=200, content_type='application/javascript; charset=utf-8', body=PATCHED_PRESENCE))
    ctx.route('**/rhythm/net.js', lambda r: r.fulfill(
        status=200, content_type='application/javascript; charset=utf-8', body=PATCHED_NET))
    ctx.add_init_script("""try{
      localStorage.setItem('gamezone.profile.v1', JSON.stringify({uid:'%s', nick:'%s', since:1}));
      window.__reqFs = 0;
      const of = Element.prototype.requestFullscreen;
      Element.prototype.requestFullscreen = function(){ window.__reqFs++; return of ? of.apply(this, arguments) : Promise.reject(); };
    }catch(e){}""" % (uid, nick))
    return ctx


def watch_errs(pg, tag, errs):
    pg.on('pageerror', lambda e: errs.append('%s pageerror: %s' % (tag, str(e)[:240])))
    def on_console(m):
        t = m.text or ''
        if m.type == 'error' and not any(x in t for x in ('ERR_CONNECTION', 'ERR_NAME', 'ERR_INTERNET', 'Failed to load resource')):
            errs.append('%s console: %s' % (tag, t[:240]))
    pg.on('console', on_console)


def wait_js(pg, js, timeout=12000, arg=None):
    try:
        pg.wait_for_function(js, arg=arg, timeout=timeout)
        return True
    except Exception:
        return False


def short_wav_b64(seconds=6.5, sr=8000):
    buf = io.BytesIO()
    w = wave.open(buf, 'wb')
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
    n = int(seconds * sr)
    frames = []
    for i in range(n):
        t = i / sr
        beat = abs(((t * 2.0) % 1.0) - 0.5) < 0.03
        v = int(12000 * math.sin(2 * math.pi * 660 * t) * math.exp(-((t * 2.0) % 1.0) * 6)) if beat else 0
        frames.append(struct.pack('<h', v))
    w.writeframes(b''.join(frames)); w.close()
    return base64.b64encode(buf.getvalue()).decode('ascii')


AUTO_JS = """() => {
  if (window.__autoT) clearInterval(window.__autoT);
  window.__autoT = setInterval(function () {
    var P = RHYTHM_APP.P; if (!P || !P.started || P.done || P.paused) return;
    var st = RHYTHM_APP.api.state(); var t = st.time; var sync = P.run.sync || 0;
    for (var i = 0; i < P.chart.notes.length; i++) {
      var n = P.chart.notes[i]; if (n._hit) continue;
      var d = t - (n.t + sync);
      if (d >= -0.05 && d <= 0.09) {
        n._hit = 1;
        /* 플릭 노트는 화살표 방향 그대로 밀어야 PERFECT (2026-12-22) */
        RHYTHM_APP.api.hitAt(n.lane + 0.5, 1.0, n.type === 'flick' ? { flicked: true, flickDir: n.dir || 'right' } : null);
      }
    }
  }, 35);
}"""

LOCAL_JS = """async (b64) => {
  const bin = atob(b64); const u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  const blob = new Blob([u8], { type: 'audio/wav' });
  const notes = [];
  const lanes = [2, 5, 8, 3, 6, 9, 4, 1, 7, 10, 0, 11];
  for (let i = 0; i < 12; i++) notes.push({ t: 0.5 + i * 0.45, lane: lanes[i], w: 2, type: (i % 4 === 3) ? 'critical' : ((i % 4 === 2) ? 'flick' : 'tap') });
  const chart = { bpm: 120, offset: 0, duration: 6.0, phase: 0, level: 7, difficulty: 'SONG', notes: notes };
  const song = { id: 'u_watchtest', title: '기기 전용 시험곡', artist: '내 기기', from: '기기에서 올림', src: null, blob: blob,
    theme: null, icon: '🎧', cover: '', bpm: 120, phase: 0, duration: 6.0, builtin: false, charts: { SONG: chart } };
  RHYTHM_APP.api.start(null, { song: song });
  return { notes: notes.length };
}"""


def main():
    serve()
    local_mqtt.serve(BROKER_PORT)
    wav_b64 = short_wav_b64()
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu',
                                     '--disable-software-rasterizer', '--renderer-process-limit=2',
                                     '--autoplay-policy=document-user-activation-required'])
        ctxP = new_ctx(br, 'uWPH001', '석호')
        ctxW = new_ctx(br, 'uWWW001', '관전러')
        errs = []
        ph = ctxP.new_page(); watch_errs(ph, 'player', errs)
        pw = ctxW.new_page(); watch_errs(pw, 'watch', errs)

        # ── 1. 홈·곡 선택 관전 UI ──
        print('\n[1] 홈·곡 선택 — 지금 플레이 중 · 방 코드 관전')
        ph.goto(BASE + '/rhythm/index.html?pans=' + NS, wait_until='load')
        ph.wait_for_timeout(1600)
        ck('홈 — 👀 관전 영역·방 코드 입력·관전하기 버튼', ph.locator('#watchNow').is_visible()
           and ph.locator('#wnCode').is_visible() and ph.locator('#wnGo').is_visible())
        ck('홈 — 관전 영역 390×844 안(가로 넘침 없음)', ph.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1"))
        ph.click('#btnPlay'); ph.wait_for_timeout(700)
        ck('곡 선택 상단 — 👀 관전 버튼 표시', ph.locator('#wnOpenS').is_visible())
        ph.click('#wnOpenS'); ph.wait_for_timeout(250)
        ck('👀 관전 버튼 → 방 코드 입력 팝오버(#watchPop)', ph.locator('#watchPop').is_visible() and ph.locator('#wnCodeS').is_visible() and ph.locator('#wnGoS').is_visible())
        ph.screenshot(path=SHOT + '/60-관전-곡선택-영역.png')
        ph.click('#wnCloseS'); ph.wait_for_timeout(200)
        ck('팝오버 닫기', not ph.locator('#watchPop').is_visible())

        # ── 2. 플레이어 송출 시작 — 수록곡 ──
        print('\n[2] 플레이어 송출 — 수록곡(dance01)')
        ph.evaluate("() => { RHYTHM_APP.api.select('dance01'); }")
        ph.wait_for_timeout(300)
        ph.click('#btnStart')
        ph.wait_for_timeout(1300)
        st = ph.evaluate("() => RHYTHM_APP.api.stream()")
        code = st.get('code') or ''
        ck('곡 시작 → 4자리 방 코드 생성·송출 시작', st['on'] and len(code) == 4 and code.isalnum(), st)
        ck('송출 패킷(메타 + 프레임) 나감', st['frames'] >= 3 and st['kind'] == 'builtin', (st['frames'], st['kind']))
        ck('포털 접속 표시 — playing · 방 코드 등록', ph.evaluate("() => PortalPresence.status() === 'playing' && PortalPresence.room() === '%s'" % code))
        ck('body.streaming (포털 [👀 관전] 대상)', ph.evaluate("() => document.body.classList.contains('streaming')"))
        ck('플레이 화면 관전 알약 — "관전 코드 XXXX · 👀 N명"', ph.locator('#watchPill').is_visible() and ('관전 코드 ' + code) in ph.inner_text('#watchPill'), ph.inner_text('#watchPill'))
        # 자동 연주로 판정·점수 올리기 — 플릭 판정 결과 칸(5번째)도 중계되는지 모은다
        ph.evaluate("""() => { window.__fk = []; clearInterval(window.__fkT);
          window.__fkT = setInterval(() => { const l = RHYTHM_APP.api.stream().last;
            if (l && l.ev) l.ev.forEach(e => { if (e[4] !== undefined && e[4] > 0) window.__fk.push(e); }); }, 40); }""")
        ph.evaluate(AUTO_JS)
        wait_js(ph, "() => { const l = RHYTHM_APP.api.stream().last; return !!(l && l.sc > 0 && l.cb > 0 && l.ev && l.ev.length > 0); }", 9000)
        ph.wait_for_timeout(300)
        st2 = ph.evaluate("() => RHYTHM_APP.api.stream()")
        last = st2.get('last') or {}
        ck('실시간 프레임 — 점수·콤보·판정 수·경과 시간', (last.get('sc') or 0) > 0 and (last.get('cb') or 0) > 0 and last.get('tm', 0) > 0.5, last)
        ck('플레이 채보 — 모든 노트 w = 2 · 레인 0~10',
           ph.evaluate("() => RHYTHM_APP.api.chart().notes.every(n => n.w === 2 && n.lane >= 0 && n.lane <= 10)"),
           ph.evaluate("() => RHYTHM_APP.api.chart().notes.slice(0, 2)"))
        evw = [e[1] for e in (last.get('ev') or [])]
        ck('판정 이벤트 — 관전 중계 폭 w = 2', bool(evw) and all(w == 2 for w in evw), evw[:6])
        ck('판정 이벤트 — 플릭 결과 칸(5번째): 정방향 PERFECT = 1 로 중계',
           wait_js(ph, "() => (window.__fk || []).some(e => e[4] === 1 && e[2] === 'P' && e[1] === 2)", 6000)
           and all(len(e) == 5 for e in ph.evaluate("() => window.__fk.slice(0, 5)")),
           ph.evaluate("() => window.__fk.slice(0, 4)"))
        ck('판정 이벤트 — 일반 노트 이벤트에도 5번째 칸 0(없음)',
           ph.evaluate("() => { const l = RHYTHM_APP.api.stream().last; return !l || !l.ev || l.ev.every(e => e.length === 5); }"),
           ph.evaluate("() => RHYTHM_APP.api.stream().last"))

        # ── 3. 포털 [👀 관전] → 관전 화면 ──
        print('\n[3] 포털 [👀 관전] → /rhythm/?watch=코드')
        ctxPo = new_ctx(br, 'uWPO001', '포털러')
        pp = ctxPo.new_page(); watch_errs(pp, 'portal', errs)
        pp.goto(BASE + '/index.html?pans=' + NS, wait_until='load')
        wait_js(pp, "(c) => !!document.querySelector('.gzwatch[data-gz-watch=\"rhythm\"][data-gz-code=\"' + c + '\"]')", 12000, code)
        wb = pp.locator('.gzwatch[data-gz-watch="rhythm"][data-gz-code="%s"]' % code)
        ck('포털 — 한판 리듬 플레이 중 [👀 관전] 버튼', wb.count() >= 1, wb.count())
        if wb.count():
            wb.first.click()
            try:
                pp.wait_for_url('**/rhythm/index.html?watch=' + code + '*', timeout=8000)
            except Exception:
                pass
            pp.wait_for_timeout(1200)
            ck('포털 [👀 관전] 클릭 → /rhythm/index.html?watch=코드', '/rhythm/index.html' in pp.url and ('watch=' + code) in pp.url, pp.url)
        pp.close(); ctxPo.close()

        # 관전러(별도 브라우저) — 주소로 바로 관전
        pw.goto(BASE + '/rhythm/index.html?pans=' + NS + '&watch=' + code, wait_until='load')
        ok = wait_js(pw, "() => { const w = RHYTHM_APP.api.watch(); return w.on && w.ready && w.meta && w.meta.id === 'dance01'; }", 12000)
        pw.wait_for_timeout(900)
        w = pw.evaluate("() => RHYTHM_APP.api.watch()")
        ck('관전자 입장 — 곡 메타 수신(네온 밤거리)', ok and w['meta']['title'] == '네온 밤거리' and w['local'] is True, w)
        ck('수록곡 — 같은 채보 339노트를 기기에서 로드', w['notes'] == 339 and w['local'], w['notes'])
        ck('관전 바 — "👀 석호 님 플레이 관전 중 (관전자 1명)"', w['bar'] and '석호' in w['barText'] and '님 플레이 관전 중' in w['barText'] and '관전자' in w['barText'], w['barText'])
        ck('관전 [나가기] 버튼', pw.locator('#btnWatchExit').is_visible() and '나가기' in pw.inner_text('#btnWatchExit'))
        ck('관전 — 읽기 전용(body.watch · 일시정지 버튼 감춤)', pw.evaluate("() => document.body.classList.contains('watch')") and not pw.locator('#btnPause').is_visible())
        ck('관전 — HUD 제목·LV', '네온 밤거리' in pw.inner_text('#hudTitle') and 'LV 25' in pw.inner_text('#hudDiff'), (pw.inner_text('#hudTitle'), pw.inner_text('#hudDiff')))
        ck('관전 — 메타에 채보 모드(md=vocal) · HUD "🎤 보컬"', (w['meta'] or {}).get('md') == 'vocal'
           and '🎤' in pw.inner_text('#hudDiff') and '보컬' in pw.inner_text('#hudDiff'), (w['meta'] and w['meta'].get('md'), pw.inner_text('#hudDiff')))
        # 자동재생 차단 → 🔊 소리 켜기 버튼
        ck('자동재생 차단 → 🔊 소리 켜기 버튼 표시', w['sound'] or (w['audio'] and not w['audioPaused']), (w['sound'], w['audioBlocked'], w['audioPaused']))
        if w['sound']:
            pw.locator('#watchSound').click()
            pw.wait_for_timeout(1200)
            w2 = pw.evaluate("() => RHYTHM_APP.api.watch()")
            ck('🔊 소리 켜기 클릭 → 소리 재생 시작·버튼 사라짐', w2['audioBlocked'] is False and w2['sound'] is False and not w2['audioPaused'], (w2['audioBlocked'], w2['audioPaused'], w2['audioTime']))
            pw.wait_for_timeout(1200)
            w3 = pw.evaluate("() => RHYTHM_APP.api.watch()")
            ck('관전 음원 시간 진행(currentTime 증가)', w3['audioTime'] > w2['audioTime'] + 0.4, (w2['audioTime'], w3['audioTime']))
        pw.screenshot(path=SHOT + '/61-관전-수록곡.png')
        # 관전자 터치·키 입력은 무시 (읽기 전용)
        pw.mouse.click(195, 600); pw.wait_for_timeout(150)
        pw.keyboard.press('Space'); pw.wait_for_timeout(150)
        ck('관전자가 화면·Space 를 눌러도 일시정지·판정 없음', pw.evaluate("() => !document.getElementById('pause').classList.contains('hidden') ? false : true")
           and pw.evaluate("() => RHYTHM_APP.api.watch().on"))

        # ── 4. 실시간 동기화 — 프레임·점수·판정·진행도 ──
        print('\n[4] 실시간 동기화 — 시간·점수·콤보·판정·진행도')
        pw.wait_for_timeout(2500)
        wh = pw.evaluate("() => RHYTHM_APP.api.watch()")
        sh = ph.evaluate("() => RHYTHM_APP.api.state()")
        ss = ph.evaluate("() => RHYTHM_APP.api.stream()")
        ck('관전자 경과 시간이 플레이어와 비슷(< 1.2초 차)', abs(wh['tm'] - sh['time']) < 1.2, (wh['tm'], sh['time']))
        ck('관전자 프레임 계속 수신', wh['frames'] >= 10 and ss['frames'] >= 20, (wh['frames'], ss['frames']))
        # 점수는 프레임(0.25초) 단위로 오므로 한 프레임 안에서 가깝게 따라온다
        w_sc = h_sc = 0
        for _ in range(8):
            w_sc = int((pw.inner_text('#hudScore') or '0').replace(',', '') or 0)
            h_sc = int((ph.inner_text('#hudScore') or '0').replace(',', '') or 0)
            if w_sc > 0 and h_sc > 0 and abs(w_sc - h_sc) <= max(25000, h_sc * 0.2):
                break
            pw.wait_for_timeout(300)
        ck('관전자 HUD 점수 = 플레이어 점수(한 프레임 안)', w_sc > 0 and h_sc > 0 and abs(w_sc - h_sc) <= max(25000, h_sc * 0.2), (w_sc, h_sc))
        ck('관전자 — 판정 이벤트 수신(evN > 0)·콤보 표시', wh['evN'] > 0 and pw.evaluate("() => document.getElementById('hudCombo').classList.contains('on')"), wh['evN'])
        ck('관전자 진행도 막대 갱신', pw.evaluate("() => parseFloat(document.getElementById('hudProg').style.width) > 1"),
           pw.evaluate("() => document.getElementById('hudProg').style.width"))
        ck('관전자 — 390×844 가로 넘침 없음', pw.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1"))

        # ── 5. 홈의 "지금 플레이 중" 목록 → 클릭 관전 ──
        print('\n[5] 홈 — 지금 플레이 중인 사람 목록 → 클릭 관전')
        ctxW2 = new_ctx(br, 'uWWW002', '관전둘')
        pw2 = ctxW2.new_page(); watch_errs(pw2, 'watch2', errs)
        pw2.goto(BASE + '/rhythm/index.html?pans=' + NS, wait_until='load')
        wait_js(pw2, "(c) => !!document.querySelector('.wn-chip[data-wn-code=\"' + c + '\"]')", 12000, code)
        pw2.wait_for_timeout(400)
        chip = pw2.locator('.wn-chip[data-wn-code="%s"]' % code)
        ck('홈 관전 목록에 "석호 님 플레이 관전" 칩', chip.count() >= 1 and '석호' in chip.first.inner_text() and code in chip.first.inner_text(),
           chip.first.inner_text() if chip.count() else 'none')
        if chip.count():
            chip.first.click()
            ok = wait_js(pw2, "(c) => { const w = RHYTHM_APP.api.watch(); return w.on && w.code === c && w.meta && w.meta.id === 'dance01'; }", 9000, code)
            ck('관전 칩 클릭 → 같은 페이지에서 관전 화면 진입', ok and pw2.evaluate("() => RHYTHM_APP.api.watch().on") and pw2.locator('#watchBar').is_visible())
        pw2.wait_for_timeout(3200)
        ck('관전자 2명 — 방장 프레임 wc=2 · 관전 바 (관전자 2명)',
           (ph.evaluate("() => RHYTHM_APP.api.stream().last.wc") or 0) >= 2 and '관전자 2명' in pw2.evaluate("() => RHYTHM_APP.api.watch().barText"),
           (ph.evaluate("() => RHYTHM_APP.api.stream().last.wc"), pw2.evaluate("() => RHYTHM_APP.api.watch().barText"), pw2.evaluate("() => RHYTHM_APP.api.watch().watchers")))
        pw2.close(); ctxW2.close()
        pw.locator('#btnWatchExit').click(); pw.wait_for_timeout(600)
        ck('관전 [나가기] → 홈 복귀 · 주소의 watch 제거', pw.locator('#scr-home').is_visible() and 'watch=' not in pw.url and not pw.evaluate("() => document.body.classList.contains('watch')"), pw.url)

        # ── 6. 플레이어 종료 → 송출 정리 ──
        print('\n[6] 플레이어 종료 — 송출 정리')
        ph.evaluate("() => { clearInterval(window.__autoT); RHYTHM_APP.api.quit(); }")
        ph.wait_for_timeout(700)
        st3 = ph.evaluate("() => RHYTHM_APP.api.stream()")
        ck('곡 선택으로 나가면 송출 중지 · 같은 방 코드 유지(대기 중, 곡 선택 화면 자동 방) · status online', (st3['on'] is False)
           and st3.get('premade') is True
           and ph.evaluate("() => PortalPresence.status() === 'online' && RHYTHM_APP.api.room().on && PortalPresence.room() === RHYTHM_APP.api.room().code")
           and not ph.evaluate("() => document.body.classList.contains('streaming')"), st3)

        # ── 7. 기기 전용 곡(로컬) — 판정 중계 · 타임라인 · 결과 ──
        print('\n[7] 기기 전용 곡 — 실시간 판정 중계 · 노트 타임라인 · 결과')
        ph.evaluate("() => { RHYTHM_APP.api.select('dance01'); }")
        ph.wait_for_timeout(200)
        loc = ph.evaluate(LOCAL_JS, wav_b64)
        ph.wait_for_timeout(1400)
        st4 = ph.evaluate("() => RHYTHM_APP.api.stream()")
        code2 = st4['code']
        ck('기기 전용 곡 송출 — kind=local · 노트 타임라인 12개', st4['on'] and st4['kind'] == 'local' and st4['notes'] == 12 and len(code2) == 4, st4)
        ck('기기 전용 곡 송출 — 모든 노트 w = 2 · 레인 0~10',
           ph.evaluate("() => RHYTHM_APP.P.chart.notes.every(n => n.w === 2 && n.lane >= 0 && n.lane <= 10)"),
           ph.evaluate("() => RHYTHM_APP.P.chart.notes.slice(0, 3)"))
        # 방 코드 입력으로 관전
        pw.fill('#wnCode', code2.lower())
        pw.click('#wnGo')
        ok = wait_js(pw, "() => { const w = RHYTHM_APP.api.watch(); return w.on && w.meta && w.meta.kind === 'local' && w.notes > 0; }", 10000)
        pw.wait_for_timeout(500)
        wl = pw.evaluate("() => RHYTHM_APP.api.watch()")
        ck('방 코드 입력 → 관전 진입 (소문자 입력도 대문자로)', ok and wl['code'] == code2 and wl['meta']['title'] == '기기 전용 시험곡', (wl['code'], wl['meta'] and wl['meta']['title']))
        ck('기기 전용 곡 배지 — "상대 기기 전용 곡 · 실시간 판정 중계 중"', wl['relay'] is True and '상대 기기 전용 곡' in wl['relayText'] and '실시간 판정 중계 중' in wl['relayText'], (wl['relay'], wl['relayText']))
        ck('기기 전용 곡 — 송출 타임라인으로 노트 12개를 레일에 그림', wl['local'] is False and wl['audio'] is False and wl['notes'] == 12, (wl['local'], wl['audio'], wl['notes']))
        pw.screenshot(path=SHOT + '/62-관전-기기전용곡-중계.png')
        ph.evaluate("() => { window.__fk = []; }")
        ph.evaluate(AUTO_JS)
        ph.wait_for_timeout(3600)
        wl2 = pw.evaluate("() => RHYTHM_APP.api.watch()")
        ck('기기 전용 곡 — 실시간 판정 중계(점수·판정 이벤트)', wl2['evN'] > 0 and pw.inner_text('#hudScore').replace(',', '') != '0', (wl2['evN'], pw.inner_text('#hudScore')))
        ck('기기 전용 곡 — 플릭 정방향 판정(1)도 중계', wait_js(ph, "() => (window.__fk || []).some(e => e[4] === 1)", 4000), ph.evaluate("() => window.__fk.slice(0, 4)"))
        # 곡 종료까지 기다린다
        ok_end = wait_js(ph, "() => RHYTHM_APP.api.state().result != null", 14000)
        ph.wait_for_timeout(700)
        ck('플레이어 곡 종료 → 결과 화면 + 결과 패킷(res)', ok_end and ph.locator('#scr-result').is_visible()
           and (ph.evaluate("() => RHYTHM_APP.api.stream().result") or {}).get('t') == 'res',
           ph.evaluate("() => RHYTHM_APP.api.stream().result"))
        ph.screenshot(path=SHOT + '/63-관전-플레이어-결과.png')
        ok_w = wait_js(pw, "() => RHYTHM_APP.api.watch().resultShown === true", 8000)
        pw.wait_for_timeout(800)
        wr = pw.evaluate("() => RHYTHM_APP.api.watch()")
        ck('관전자 화면에도 결과 화면(등급·점수·판정 5종)', ok_w and pw.locator('#scr-result').is_visible()
           and pw.inner_text('#resRank').strip() in ('S+', 'S', 'A', 'B', 'C', 'D', 'F')
           and pw.inner_text('#resScore').replace(',', '') != '0'
           and pw.locator('#resCounts .rcard').count() == 5, (wr.get('result'), pw.inner_text('#resRank'), pw.inner_text('#resScore')))
        res = wr.get('result') or {}
        ck('결과 값이 플레이어와 동일 — 점수·등급·최대 콤보', res.get('sc') == ph.evaluate("() => RHYTHM_APP.api.state().result.score")
           and res.get('rank') == ph.evaluate("() => RHYTHM_APP.api.state().result.rank"), (res, ph.evaluate("() => RHYTHM_APP.api.state().result")))
        ck('관전 결과 배지 — "👀 석호 님 플레이 관전"', '관전' in pw.inner_text('#resBadges') and '석호' in pw.inner_text('#resBadges'), pw.inner_text('#resBadges'))
        ck('관전 결과 버튼 — [👀 관전 나가기]', '관전 나가기' in pw.inner_text('#btnToSongs'), pw.inner_text('#btnToSongs'))
        pw.screenshot(path=SHOT + '/64-관전-결과.png')
        pw.click('#btnToSongs'); pw.wait_for_timeout(600)
        ck('관전 나가기 → 홈 복귀', pw.locator('#scr-home').is_visible() and not pw.evaluate("() => RHYTHM_APP.api.watch().on"))
        ph.click('#btnToSongs'); ph.wait_for_timeout(600)
        ck('플레이어 결과 → 곡 선택 시 송출 종료', ph.evaluate("() => RHYTHM_APP.api.stream().on") is False
           and ph.evaluate("() => PortalPresence.status() === 'online'"))

        # ── 8. 엄지 세로모드에서도 관전 화면 ──
        print('\n[8] 엄지 세로모드 — 관전 화면 표시')
        ctxT = new_ctx(br, 'uWTH001', '세로관전')
        pt = ctxT.new_page(); watch_errs(pt, 'thumb', errs)
        pt.add_init_script("try{ localStorage.setItem('rhythm.screenmode.v1', 'thumb'); }catch(e){}")
        pt.goto(BASE + '/rhythm/index.html?pans=' + NS, wait_until='load')
        pt.wait_for_timeout(900)
        # 플레이어 다시 시작 (짧은 로컬 곡)
        ph.evaluate(LOCAL_JS, wav_b64); ph.wait_for_timeout(1400)
        code3 = ph.evaluate("() => RHYTHM_APP.api.stream().code")
        pt.evaluate("(c) => RHYTHM_APP.api.enterWatch(c)", code3)
        ok = wait_js(pt, "() => { const w = RHYTHM_APP.api.watch(); return w.on && w.meta != null && w.notes > 0; }", 9000)
        pt.wait_for_timeout(500)
        wt = pt.evaluate("() => RHYTHM_APP.api.watch()")
        ck('엄지 세로모드 관전 — 메타·노트 수신·관전 바', ok and wt['bar'] and '님 플레이 관전 중' in wt['barText'], wt['barText'])
        ck('엄지 세로모드 — 390×844 안·가로 넘침 없음', pt.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1")
           and pt.evaluate("() => RHYTHM_APP.api.landscape().mode") == 'thumb')
        pt.screenshot(path=SHOT + '/65-관전-엄지세로모드.png')
        pt.close(); ctxT.close()
        ph.evaluate("() => { clearInterval(window.__autoT); RHYTHM_APP.api.quit(); }")
        ph.wait_for_timeout(500)

        # ── 9. 프레임 스킵 개선 — 자체 로컬 시계(소프트 보간) · playbackRate 소프트 보정 · 판정 분산 ──
        print('\n[9] 관전 시계 — 네트워크 지터(50~180ms) 소프트 보간 · playbackRate 소프트 보정 · 판정 분산')
        ctxJ = new_ctx(br, 'uWJT001', '지터관전')
        pj = ctxJ.new_page(); watch_errs(pj, 'jitter', errs)
        pj.goto(BASE + '/rhythm/index.html?pans=' + NS + '&watch=JTR1', wait_until='load')
        ok = wait_js(pj, "() => RHYTHM_APP.api.watch().on", 9000)
        ck('지터 시험 — 관전 화면 진입(?watch=JTR1)', ok, pj.evaluate("() => RHYTHM_APP.api.watch()"))
        META_J = ("(id) => RHYTHM_APP.api.watchInject({ t: 'meta', v: 1, id: id, kind: 'local', title: '지터 시험곡', "
                  "artist: '시험', from: '', bpm: 120, phase: 0, level: 5, duration: 60, notes: 40, n: '시험' })")
        pj.evaluate(META_J, 'jitter_pause')
        pj.wait_for_timeout(200)
        pj.evaluate("() => RHYTHM_APP.api.watchInject({ t: 'f', tm: 20.0, sc: 0, cb: 0, lf: 100, pz: 0, ev: [], wc: 1 })")
        pj.wait_for_timeout(120)
        wj = pj.evaluate("() => RHYTHM_APP.api.watch()")
        ck('최초 프레임 수신 → localTm 즉시 동기화(20.0)',
           wj['hasTarget'] is True and abs(wj['localTm'] - 20.0) < 0.25, (wj['localTm'], wj['targetTm']))
        pj.evaluate("() => RHYTHM_APP.api.watchInject({ t: 'f', tm: 20.5, pz: 1, ev: [] })")
        pj.wait_for_timeout(450)
        wp = pj.evaluate("() => RHYTHM_APP.api.watch()")
        ck('일시정지 전환 → localTm 즉시 targetTm(20.5)·정지 중 시간 멈춤',
           wp['paused'] is True and abs(wp['localTm'] - 20.5) < 0.01, (wp['localTm'], wp['paused']))
        pj.evaluate("() => RHYTHM_APP.api.watchInject({ t: 'f', tm: 20.75, pz: 0, ev: [] })")
        pj.wait_for_timeout(300)
        wr2 = pj.evaluate("() => RHYTHM_APP.api.watch()")
        ck('일시정지 해제 → 즉시 재동기화 후 시간 진행',
           wr2['paused'] is False and 0.15 < (wr2['localTm'] - 20.75) < 0.8, wr2['localTm'])

        pj.evaluate(META_J, 'jitter_local2')
        pj.wait_for_timeout(250)
        pj.evaluate("""() => {
          const nt = [];
          for (let i = 0; i < 30; i++) nt.push([10.0 + i * 0.8, i % 12, 2, 0]);
          RHYTHM_APP.api.watchInject({ t: 'nt', i: 0, n: nt.length, chunk: nt });
          window.__jSamples = []; window.__jFrames = []; window.__jStop = false;
          (function sample() {
            if (window.__jStop) return;
            const w = RHYTHM_APP.api.watch();
            window.__jSamples.push([performance.now(), w.localTm, w.targetTm, w.hasTarget ? 1 : 0,
              w.clockSyncs, w.clockAdjust, w.visNotes, w.evPending]);
            window.__jRaf = requestAnimationFrame(sample);
          })();
        }""")
        ok = wait_js(pj, "() => RHYTHM_APP.api.watch().notes === 30", 3000)
        vis0 = pj.evaluate("() => RHYTHM_APP.api.watch().visNotes")
        ck('기기 곡 타임라인 30노트 수신 · 첫 프레임 전에는 그리지 않음(visNotes 0)', ok and vis0 == 0, vis0)
        pj.evaluate("""() => {
          const delays = [50, 180, 70, 160, 90, 140, 60, 170, 110, 150, 80, 130];
          const tm0 = 10.0;
          for (let k = 0; k < 32; k++) {
            const d = delays[k % delays.length];
            const at = k * 250 + d;                       /* 0.25초마다 보내지만 도착은 50~180ms 흔들린다 */
            const tm = Math.round((tm0 + k * 0.25) * 100) / 100;
            setTimeout(function () {
              if (window.__jStop) return;
              window.__jFrames.push([performance.now(), tm]);
              RHYTHM_APP.api.watchInject({ t: 'f', tm: tm, sc: 1000 + k, cb: 2 + k, lf: 100, pz: 0,
                ev: [[k % 12, 2, 'P', 0], [(k + 3) % 12, 2, 'G', 0], [(k + 6) % 12, 2, 'P', 0]], wc: 1 });
            }, at);
          }
        }""")
        pj.wait_for_timeout(32 * 250 + 180 + 750)
        pj.evaluate("() => { window.__jStop = true; if (window.__jRaf) cancelAnimationFrame(window.__jRaf); }")
        jd = pj.evaluate("() => ({ samples: window.__jSamples, frames: window.__jFrames, w: RHYTHM_APP.api.watch() })")
        sm = [s for s in jd['samples'] if s[3] == 1]
        fr = jd['frames']
        diffs = [sm[i][1] - sm[i - 1][1] for i in range(1, len(sm))]
        srt = sorted(diffs)
        max_step = srt[-1] if srt else 0
        p95 = srt[int(len(srt) * 0.95)] if srt else 0
        back = sum(1 for x in diffs if x < -0.001)
        total_adv = sm[-1][1] - sm[0][1] if len(sm) > 1 else 0
        span = (sm[-1][0] - sm[0][0]) / 1000 if len(sm) > 1 else 0
        errs_c = []; fi = 0
        for s in sm:
            while fi + 1 < len(fr) and fr[fi + 1][0] <= s[0]:
                fi += 1
            if fi < len(fr) and fr[fi][0] <= s[0]:
                exp = fr[fi][1] + min(1.5, (s[0] - fr[fi][0]) / 1000)
                errs_c.append(abs(s[1] - exp))
        max_track = max(errs_c) if errs_c else 99
        max_vis = max(s[6] for s in sm) if sm else 0
        max_evq = max(s[7] for s in sm) if sm else 0
        lw = jd['w']
        ck('지터(50~180ms) 중 관전 시계 역행 0회 — 시간이 뒤로 튀지 않음', len(sm) > 100 and back == 0, (len(sm), back, srt[:3]))
        ck('프레임당 시간 점프 없음 — 95% < 0.05초 · 최대 < 0.25초', p95 < 0.05 and max_step < 0.25, (round(p95, 4), round(max_step, 4)))
        ck('소프트 보간으로 지터 흡수 — 지터 중 강제 동기화 0회 · clockAdjust > 0', lw['clockSyncs'] == 0 and lw['clockAdjust'] > 0, (lw['clockSyncs'], lw['clockAdjust']))
        ck('관전 시계가 실제 경과 시간만큼 진행(오차 < 0.35초)', abs(total_adv - span) < 0.35, (round(total_adv, 3), round(span, 3)))
        ck('관전 시계가 플레이어 시각 추정과 항상 0.35초 안', max_track < 0.35, round(max_track, 3))
        ck('판정 이벤트 분산 처리 — 한 프레임 대기 6개 이하 · 96개 모두 처리(evN=96, evPending=0)',
           max_evq <= 6 and lw['evN'] == 96 and lw['evPending'] == 0, (max_evq, lw['evN'], lw['evPending']))
        ck('보이는 노트만 전달 — 창 안 노트 최대 < 20 (전체 30개)', 0 < max_vis < 20, max_vis)
        # ── 9b. 관전 중계 — 클라이맥스 X자 쌍 롱노트(끝 레인 포함) 두 리본이 그대로 전달·표시 ──
        pj.evaluate(META_J, 'xpair_watch')
        pj.wait_for_timeout(200)
        pj.evaluate("""() => {
          const nt = [[1.4, 0, 2, 1, 2.1, 10, 1], [1.4, 10, 2, 1, 2.1, 0, 1], [2.6, 4, 2, 0]];
          RHYTHM_APP.api.watchInject({ t: 'nt', i: 0, n: nt.length, chunk: nt });
          RHYTHM_APP.api.watchInject({ t: 'f', tm: 1.1, sc: 0, cb: 0, lf: 100, pz: 0, ev: [], wc: 1 });
        }""")
        okx = wait_js(pj, "() => RHYTHM_APP.api.watch().notes === 3 && RHYTHM_APP.api.watch().visNotes >= 2", 5000)
        xw = pj.evaluate("() => ({ w: RHYTHM_APP.api.watch(), nl: RHYTHM_APP.api.watchNoteList() })")
        xlongs = [n for n in xw['nl'] if n.get('type') == 'long']
        ck('관전 중계 — X자 쌍 롱노트 2개가 endLane(10·0)까지 전달되고 화면에 보인다(visNotes ≥ 2)',
           okx and len(xlongs) == 2 and {n.get('endLane') for n in xlongs} == {0, 10}
           and all(abs(n.get('to', 0) - 2.1) < 1e-6 and n.get('xp') == 1 for n in xlongs) and xw['w']['visNotes'] >= 2,
           (okx, xw['w'].get('visNotes'), xlongs))
        pj.screenshot(path=SHOT + '/66-관전-지터시계.png')
        pj.screenshot(path=SHOT + '/X7-관전-X자쌍롱노트.png')
        # ── 9c. 관전 중계 — 플릭 노트도 공용 drawNote 경로로 캡슐 안 순백 화살표를 그린다 (2026-12-23) ──
        pj.evaluate("""() => {
          const nt = [[3.3, 1, 2, 2, 0], [3.45, 6, 2, 2, 1], [4.25, 9, 2, 2, 0]];
          RHYTHM_APP.api.watchInject({ t: 'nt', i: 0, n: nt.length, chunk: nt });
          RHYTHM_APP.api.watchInject({ t: 'f', tm: 3.0, sc: 0, cb: 0, lf: 100, pz: 1, ev: [], wc: 1 });
        }""")
        okf = wait_js(pj, "() => RHYTHM_APP.api.watch().paused === true && RHYTHM_APP.api.watch().notes === 3", 4000)
        pj.wait_for_timeout(350)
        fa = pj.evaluate("""() => {
          const R = RHYTHM_APP.renderer, cv = document.getElementById('playCv'), c2 = cv.getContext('2d'), d = R.dpr;
          const w = RHYTHM_APP.api.watch(), look = 3.0 / (0.5 + 0.42 * 4.0), out = [];
          for (const n of RHYTHM_APP.api.watchNoteList()) {
            if (n.type !== 'flick') continue;
            const q = Math.max(0, (n.t - w.localTm) / look);
            const b = R.noteBox(n, q);
            const pad = Math.max(1.3, Math.min(4, b.w * 0.07)), bw = b.w - pad * 2, bh = b.h;
            /* 캡슐 안쪽 전체 — 캡슐 위 별도 화살표가 아니라 안쪽 순백 화살표를 잰다 */
            const x0 = Math.max(0, Math.round((b.x + pad) * d)), x1 = Math.min(cv.width, Math.round((b.x + pad + bw) * d));
            const y0 = Math.max(0, Math.round((b.cy - bh * 0.5) * d)), y1 = Math.min(cv.height, Math.round((b.cy + bh * 0.5) * d));
            const rw = x1 - x0, rh = y1 - y0; if (rw <= 0 || rh <= 0) continue;
            const im = c2.getImageData(x0, y0, rw, rh).data;
            let white = 0, sx = 0, wminx = 1e9, wmaxx = -1;
            const colCnt = new Array(rw).fill(0);
            for (let yy = 0; yy < rh; yy++) for (let xx = 0; xx < rw; xx++) {
              const i = (yy * rw + xx) * 4;
              if (im[i] > 245 && im[i + 1] > 245 && im[i + 2] > 245) {
                white++; sx += xx; colCnt[xx]++;
                if (xx < wminx) wminx = xx; if (xx > wmaxx) wmaxx = xx;
              }
            }
            let pMax = 0, pMaxX = -1;
            for (let xx = 0; xx < rw; xx++) if (colCnt[xx] > pMax) { pMax = colCnt[xx]; pMaxX = xx; }
            /* 캡슐 위 띠 — 별도 화살표가 떠 있지 않아야 한다 */
            const ax0 = Math.max(0, Math.round((b.x - b.w * 0.18) * d)), ax1 = Math.min(cv.width, Math.round((b.x + b.w * 1.18) * d));
            const ay0 = Math.max(0, Math.round((b.cy - b.h * 0.5 - b.h * 1.70) * d)), ay1 = Math.max(ay0 + 1, Math.round((b.cy - b.h * 0.5 - b.h * 0.10) * d));
            const aim = c2.getImageData(ax0, ay0, ax1 - ax0, ay1 - ay0).data;
            let above = 0;
            for (let i = 0; i < aim.length; i += 4) if (aim[i] > 200 && aim[i + 1] > 150 && aim[i + 2] > 190) above++;
            out.push({ dir: n.dir, lane: n.lane, q: Math.round(q * 100) / 100,
                       white: Math.round(white / (d * d)),
                       cx: white ? Math.round(sx / white / rw * 1000) / 1000 : -1,
                       wFrac: white ? Math.round((wmaxx - wminx + 1) / rw * 1000) / 1000 : 0,
                       peakX: pMaxX < 0 ? -1 : Math.round(pMaxX / rw * 1000) / 1000,
                       above: Math.round(above / (d * d)) });
          }
          return out;
        }""")
        fll = [x for x in fa if x['dir'] == 'left']
        frr = [x for x in fa if x['dir'] == 'right']
        ck('관전 중계 — 플릭이 공용 drawNote 경로로 캡슐 안 순백 화살표를 그린다(좌·우 무게중심·머리 열 비대칭)',
           okf and len(fll) >= 1 and len(frr) >= 1 and fll[0]['white'] >= 40 and frr[0]['white'] >= 40
           and fll[0]['cx'] >= 0.53 and frr[0]['cx'] <= 0.47
           and fll[0]['peakX'] >= 0.58 and frr[0]['peakX'] <= 0.42, (okf, fa))
        ck('관전 중계 — 플릭 캡슐 위에 따로 띄운 화살표가 없다(캡슐 위 띠 밝은 픽셀 0)',
           len(fa) >= 2 and all(x['above'] == 0 for x in fa), fa)
        pj.screenshot(path=SHOT + '/X8-관전-플릭-캡슐안화살표.png')
        pj.close(); ctxJ.close()

        # 음원이 있을 때 — 드리프트 소프트 보정(playbackRate 0.96~1.04) · 0.60초 이상만 currentTime 점프
        ctxA = new_ctx(br, 'uWJA001', '음원관전')
        pa = ctxA.new_page(); watch_errs(pa, 'audiodrift', errs)
        pa.goto(BASE + '/rhythm/index.html?pans=' + NS + '&watch=JTA1', wait_until='load')
        wait_js(pa, "() => RHYTHM_APP.api.watch().on", 9000)
        pa.evaluate("() => RHYTHM_APP.api.watchInject({ t: 'meta', v: 1, id: 'dance01', kind: 'builtin', title: '네온 밤거리', "
                    "artist: 'Odyssey-74', from: '', bpm: 0, phase: 0, level: 25, duration: 0, notes: 337, n: '시험' })")
        ok = wait_js(pa, "() => { const w = RHYTHM_APP.api.watch(); return w.ready && w.audio; }", 6000)
        ck('음원 있는 곡 — 관전자 폰에 같은 음원 로드', ok and pa.evaluate("() => RHYTHM_APP.api.watch().local") is True,
           pa.evaluate("() => RHYTHM_APP.api.watch()"))
        pa.wait_for_timeout(500)
        ws = pa.evaluate("() => RHYTHM_APP.api.watch()")
        if ws['sound']:
            pa.locator('#watchSound').click()
        ok = wait_js(pa, "() => { const w = RHYTHM_APP.api.watch(); return w.audio && !w.audioPaused && !w.audioBlocked && w.audioTime > 0; }", 8000)
        ck('🔊 소리 켜기 → 음원 재생 시작', ok, pa.evaluate("() => RHYTHM_APP.api.watch()"))
        pa.evaluate("""() => {
          window.__aOff = 0.45; window.__aStop = false;
          window.__aT = setInterval(function () {
            if (window.__aStop) return;
            const w = RHYTHM_APP.api.watch(); if (!w.audio) return;
            const tm = Math.max(0, w.audioTime + window.__aOff);
            RHYTHM_APP.api.watchInject({ t: 'f', tm: Math.round(tm * 100) / 100, sc: 100, cb: 3, lf: 100, pz: 0, ev: [], wc: 1 });
          }, 250);
        }""")
        pa.wait_for_timeout(1700)
        wa = pa.evaluate("() => RHYTHM_APP.api.watch()")
        ck('0.35~0.60초 어긋남 — currentTime 강제 점프 0회(프레임마다 시킹하던 예전 동작 제거)',
           wa['audioSeeks'] == 0, (wa['audioSeeks'], wa['lastAudioDiff']))
        ck('playbackRate 소프트 보정 — 0.96~1.04 범위로 맞추고 rateAdj > 0',
           0.96 <= wa['playbackRate'] <= 1.04 and wa['playbackRate'] != 1 and wa['rateAdj'] > 0,
           (wa['playbackRate'], wa['audioRate'], wa['rateAdj'], wa['lastAudioDiff']))
        pa.evaluate("() => { window.__aOff = 0.0; }")
        pa.wait_for_timeout(1300)
        pa.evaluate("() => RHYTHM_APP.api.watchDrift()")
        pa.wait_for_timeout(100)
        wb = pa.evaluate("() => RHYTHM_APP.api.watch()")
        ck('차이가 0.08초 안으로 돌아오면 playbackRate 1.0 복귀', wb['playbackRate'] == 1 and wb['audioRate'] == 1,
           (wb['playbackRate'], wb['lastAudioDiff']))
        pa.evaluate("() => { window.__aOff = 0.95; }")
        pa.wait_for_timeout(1400)
        pa.evaluate("() => RHYTHM_APP.api.watchDrift()")
        pa.wait_for_timeout(100)
        wc = pa.evaluate("() => RHYTHM_APP.api.watch()")
        ck('0.60초 이상 어긋나면 그때만 currentTime 점프(audioSeeks >= 1) · playbackRate 1.0',
           wc['audioSeeks'] >= 1 and wc['playbackRate'] == 1, (wc['audioSeeks'], wc['playbackRate'], wc['lastAudioDiff']))
        pa.evaluate("() => { window.__aStop = true; clearInterval(window.__aT); }")
        # 관전 화면의 플릭 방향 안내 — 중계 5번째 칸(fk): 2 = 탭만(GOOD) · 3 = 오방향(MISS)
        fnote = pa.evaluate("() => RHYTHM_CHARTS.songs.filter(s => s.id === 'dance01')[0].charts.SONG.notes.filter(n => n.type === 'flick')[0]")
        want = '← 밀기' if fnote['dir'] == 'left' else '→ 밀기'
        pa.evaluate("(o) => RHYTHM_APP.api.watchInject({ t: 'f', tm: o.t, sc: 100, cb: 0, lf: 100, pz: 1, ev: [], wc: 1 })", fnote)
        pa.wait_for_timeout(200)
        pa.evaluate("(o) => RHYTHM_APP.api.watchInject({ t: 'f', tm: o.t, sc: 100, cb: 0, lf: 100, pz: 1, ev: [[o.lane, 2, 'M', 0, 3]], wc: 1 })", fnote)
        pa.wait_for_timeout(400)
        hudw = pa.inner_text('#hudJudge')
        ck('관전 — 오방향 플릭 이벤트(fk=3) → MISS + 화살표 방향 안내(밀기)', 'MISS' in hudw and '밀기' in hudw and want in hudw, (fnote['dir'], hudw))
        pa.evaluate("(o) => RHYTHM_APP.api.watchInject({ t: 'f', tm: o.t, sc: 100, cb: 0, lf: 100, pz: 1, ev: [[o.lane, 2, 'O', 0, 2]], wc: 1 })", fnote)
        pa.wait_for_timeout(400)
        hudw2 = pa.inner_text('#hudJudge')
        ck('관전 — 탭만 한 플릭 이벤트(fk=2) → GOOD + 화살표 방향 안내', 'GOOD' in hudw2 and '밀기' in hudw2 and want in hudw2, (fnote['dir'], hudw2))
        pa.screenshot(path=SHOT + '/67-관전-음원-소프트보정.png')
        pa.close(); ctxA.close()

        # ── 10. 오류 ──
        print('\n[10] 오류 확인')
        ck('requestFullscreen() 호출 0회', ph.evaluate("() => window.__reqFs || 0") == 0 and pw.evaluate("() => window.__reqFs || 0") == 0)
        pe = [e for e in errs if 'pageerror' in e]
        ce = [e for e in errs if 'console' in e]
        ck('페이지 오류 0건', not pe, pe[:3])
        ck('콘솔 오류 0건', not ce, ce[:3])
        br.close()

    bad = [c for c in CHECKS if not c[1]]
    print('\n%s — %d/%d 통과' % ('전체 통과' if not bad else '실패: ' + ' | '.join(c[0] for c in bad), len(CHECKS) - len(bad), len(CHECKS)))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
