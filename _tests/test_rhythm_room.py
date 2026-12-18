#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 리듬 — 📡 홈 방 만들기 · 열린 방 목록 · 원탭 관전 · 관전 초대 E2E 검증.

  python3 work/gh_games/_tests/test_rhythm_room.py

검사 항목
  · 홈에 📡 방 만들기 버튼 — 누르면 4자리 방 코드 즉시 생성(대기 상태) · PortalPresence.setRoom · 로비 방송
  · 방이 열리면 홈에 방 코드 배지 · 공유(🔗 링크 복사 · 📱 문자 sms: · 💬 공유 navigator.share/복사 폴백) ·
    🎵 곡 고르기 → · 👥 관전 초대 · 방 닫기 버튼
  · 홈 열린 방 목록 실시간 — PortalPresence 접속자 + 리듬 로비 MQTT(포털을 거치지 않고 직접 들어온 손님도 봄)
    · 항목: 닉네임 · 상태(대기 중 / 🎵 플레이 중 곡 제목) · 코드 XXXX · 👀 N명 · 원탭 [👀 관전]
  · 방을 미리 만든 뒤 ▶ 플레이 시작 · 🎧 내 음악으로 플레이로 곡을 시작하면 새 코드가 아니라 그 방 코드로 송출
  · 관전 초대 — 접속 중인 사람 목록에서 [👀 관전 초대] → 상대 화면에
    “○○ 님이 《한판 리듬》 관전에 초대했습니다” 팝업(포털·리듬 홈 모두) → [👀 관전 참여] → ?watch=방코드
  · 기존 [방 코드] [관전하기] 직접 입력 유지 · 방 닫기 → 목록에서 사라짐
  · 844×390 가로 · 360×740 / 390×844 엄지 세로모드 — 패널·목록이 열려도 안 잘리고 안 겹침
  · requestFullscreen() 0회 · 페이지 오류 0 · 콘솔 오류 0
"""
import os, sys, threading, http.server, socketserver, functools, re, base64, struct, math, wave, io, urllib.parse

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
sys.path.insert(0, '/workspace/work/gh_games/_tests')
from playwright.sync_api import sync_playwright
import local_mqtt

try:
    threading.stack_size(512 * 1024)
except Exception:
    pass

GH = '/workspace/work/gh_games'
PORT = 8893
BROKER_PORT = 8894
BASE = 'http://127.0.0.1:%d' % PORT
NS = 'rmt'
SHOT = '/workspace/documents/한판리듬-확인'
os.makedirs(SHOT, exist_ok=True)

CHECKS = []


def ck(name, ok, extra=''):
    CHECKS.append((name, bool(ok), str(extra)))
    print(('  ✓ ' if ok else '  ✗ ') + name + (('  << ' + str(extra)[:400]) if (extra and not ok) else ''), flush=True)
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


def new_ctx(br, uid='', nick='', w=390, h=844, mode='land'):
    ctx = br.new_context(viewport={'width': w, 'height': h}, device_scale_factor=2, has_touch=True, is_mobile=True)
    ctx.route('**/portal_presence.js', lambda r: r.fulfill(
        status=200, content_type='application/javascript; charset=utf-8', body=PATCHED_PRESENCE))
    ctx.route('**/rhythm/net.js', lambda r: r.fulfill(
        status=200, content_type='application/javascript; charset=utf-8', body=PATCHED_NET))
    ctx.add_init_script("""try{
      if ('%(uid)s') localStorage.setItem('gamezone.profile.v1', JSON.stringify({uid:'%(uid)s', nick:'%(nick)s', since:1}));
      else localStorage.removeItem('gamezone.profile.v1');
      if ('%(mode)s' === 'thumb') localStorage.setItem('rhythm.screenmode.v1', 'thumb');
      window.__reqFs = 0;
      var of = Element.prototype.requestFullscreen;
      Element.prototype.requestFullscreen = function(){ window.__reqFs++; return of ? of.apply(this, arguments) : Promise.reject(); };
      window.__clip = [];
      try { Object.defineProperty(navigator, 'clipboard', { value: { writeText: function(t){ window.__clip.push(String(t)); return Promise.resolve(); }, readText: function(){ return Promise.resolve(window.__clip[window.__clip.length-1] || ''); } }, configurable: true }); }
      catch(e){ try { navigator.clipboard.writeText = function(t){ window.__clip.push(String(t)); return Promise.resolve(); }; } catch(e2){} }
      window.__shareCalls = [];
      try { Object.defineProperty(navigator, 'share', { value: function(o){ window.__shareCalls.push(o); return Promise.resolve(); }, configurable: true }); } catch(e){}
    }catch(e){}""" % {'uid': uid, 'nick': nick, 'mode': mode})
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


def poll(fn, timeout=15, step=0.35):
    import time
    end = time.time() + timeout
    while time.time() < end:
        try:
            v = fn()
            if v:
                return v
        except Exception:
            pass
        time.sleep(step)
    try:
        return fn()
    except Exception:
        return None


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


LOCAL_JS = """async (b64) => {
  const bin = atob(b64); const u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  const blob = new Blob([u8], { type: 'audio/wav' });
  const notes = [];
  const lanes = [2, 5, 8, 3, 6, 9, 4, 1, 7, 10, 0, 11];
  for (let i = 0; i < 12; i++) notes.push({ t: 0.5 + i * 0.45, lane: lanes[i], w: 2, type: (i % 4 === 3) ? 'critical' : ((i % 4 === 2) ? 'flick' : 'tap') });
  const chart = { bpm: 120, offset: 0, duration: 6.0, phase: 0, level: 7, difficulty: 'SONG', notes: notes };
  const song = { id: 'u_roomtest', title: '기기 전용 방 시험곡', artist: '내 기기', from: '기기에서 올림', src: null, blob: blob,
    theme: null, icon: '🎧', cover: '', bpm: 120, phase: 0, duration: 6.0, builtin: false, charts: { SONG: chart } };
  RHYTHM_APP.api.start(null, { song: song });
  return { notes: notes.length };
}"""

GEOM_JS = r"""() => {
  const loc = (el) => { if (!el) return null; const r = el.getBoundingClientRect();
    return { t:+r.top.toFixed(1), b:+r.bottom.toFixed(1), l:+r.left.toFixed(1), r:+r.right.toFixed(1), w:+r.width.toFixed(1), h:+r.height.toFixed(1) }; };
  const q = (s) => document.querySelector(s);
  const W = innerWidth, H = innerHeight;
  const inside = (b) => !!b && b.w > 0 && b.h > 0 && b.t >= -1 && b.l >= -1 && b.b <= H + 1 && b.r <= W + 1;
  const overlap = (a, b) => !!(a && b && a.b > b.t + 1 && a.t < b.b - 1 && a.r > b.l + 1 && a.l < b.r - 1);
  const els = {
    play: loc(q('#btnPlay')), panel: loc(q('#roomPanel')), mode: loc(q('#modeSel')),
    up: loc(q('#btnUpload')), st: loc(q('#btnSettings')), ad: loc(q('#btnAdmin')), hlp: loc(q('#btnHelp')),
    note: loc(q('.home-note')), watch: loc(q('#watchNow')), chip: loc(q('#wnList .wn-chip'))
  };
  const bad = [];
  for (const k in els) {
    if (k === 'chip') continue;
    if (!inside(els[k])) bad.push(k + ':' + JSON.stringify(els[k]));
  }
  const chipInside = els.chip ? inside(els.chip) : null;
  return {
    W: W, H: H, mode: RHYTHM_APP.api.mode(), screen: RHYTHM_APP.screen,
    els: els, bad: bad, chipInside: chipInside,
    overlapActionsWatch: overlap(els.note, els.watch) || overlap(els.play, els.watch),
    panelVisible: !!q('#roomPanel') && !q('#roomPanel').classList.contains('hidden'),
    scrollW: [document.documentElement.scrollWidth, W], scrollH: [document.documentElement.scrollHeight, H],
    chipText: q('#wnList .wn-chip') ? q('#wnList .wn-chip').innerText : ''
  };
}"""


def main():
    serve()
    local_mqtt.serve(BROKER_PORT)
    wav_b64 = short_wav_b64()
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu',
                                     '--disable-software-rasterizer', '--renderer-process-limit=2',
                                     '--autoplay-policy=document-user-activation-required'])
        errs = []
        ctxH = new_ctx(br, 'uRMH001', '석호')
        ctxV = new_ctx(br, 'uRMV001', '관전러')
        ctxG = new_ctx(br, '', '')
        ctxP = new_ctx(br, 'uRMP001', '포털러')
        ph = ctxH.new_page(); watch_errs(ph, 'host', errs)
        pv = ctxV.new_page(); watch_errs(pv, 'viewer', errs)
        pg = ctxG.new_page(); watch_errs(pg, 'guest', errs)
        pp = ctxP.new_page(); watch_errs(pp, 'portal', errs)

        # ── 1. 홈 UI — 📡 방 만들기 + 기존 관전 입력 ──
        print('\n[1] 홈 — 📡 방 만들기 버튼 · 기존 [방 코드][관전하기] 유지', flush=True)
        ph.goto(BASE + '/rhythm/index.html?pans=' + NS, wait_until='load')
        ph.wait_for_timeout(1500)
        ck('홈 — 📡 방 만들기 버튼 보임', ph.locator('#btnRoomMake').is_visible()
           and '방 만들기' in ph.inner_text('#btnRoomMake'), ph.inner_text('#btnRoomMake'))
        ck('홈 — 방 패널은 처음엔 닫혀 있음', not ph.locator('#roomPanel').is_visible())
        ck('홈 — 기존 👀 관전 [방 코드][관전하기] 직접 입력 유지',
           ph.locator('#wnCode').is_visible() and ph.locator('#wnGo').is_visible())
        ck('홈 — 열린 방 없을 때 안내 문구', '열린 방이 없' in ph.inner_text('#wnList'), ph.inner_text('#wnList'))
        ph.screenshot(path=SHOT + '/79-홈-방만들기-버튼.png')

        pv.goto(BASE + '/rhythm/index.html?pans=' + NS, wait_until='load')
        pg.goto(BASE + '/rhythm/index.html?pans=' + NS, wait_until='load')     # 포털 프로필 없이 직접 들어온 손님
        pp.goto(BASE + '/index.html?pans=' + NS, wait_until='load')
        wait_js(ph, "() => { const ps = PortalPresence.peers(); return ps.some(p => p.uid === 'uRMV001') && ps.some(p => p.uid === 'uRMP001'); }", 15000)
        ph.wait_for_timeout(500)
        ck('포털 접속 표시 — 초대할 두 사람(관전러·포털러)이 접속 중으로 보임',
           ph.evaluate("() => PortalPresence.peers().filter(p => p.uid === 'uRMV001' || p.uid === 'uRMP001').length") == 2,
           ph.evaluate("() => PortalPresence.peers().map(p => [p.uid, p.nick, p.loc, p.st])"))
        ck('직접 들어온 손님 — 포털 프로필 없음(하트비트 없이 홈만 연 상태)',
           pg.evaluate("() => !localStorage.getItem('gamezone.profile.v1') && PortalPresence.me() === null"))

        # ── 2. 📡 방 만들기 ──
        print('\n[2] 📡 방 만들기 — 4자리 코드 즉시 생성 · 공유 버튼', flush=True)
        ph.click('#btnRoomMake')
        ph.wait_for_timeout(500)
        room = ph.evaluate("() => RHYTHM_APP.api.room()")
        code = room.get('code') or ''
        ck('📡 방 만들기 클릭 → 4자리 방 코드 즉시 생성(대기 상태)',
           room['on'] is True and room['premade'] is True and len(code) == 4 and code.isalnum(), room)
        ck('대기 상태 — 아직 송출(playing) 아님', ph.evaluate("() => RHYTHM_APP.api.stream().on === false && !document.body.classList.contains('streaming')"))
        ck('PortalPresence.setRoom(방 코드) — 대기 중(online)에도 코드가 실린다',
           ph.evaluate("() => PortalPresence.room() === '%s' && PortalPresence.status() === 'online'" % code),
           ph.evaluate("() => [PortalPresence.room(), PortalPresence.status()]"))
        ck('리듬 로비 방송 준비 — lobbyMode=portal', room.get('lobbyMode') == 'portal', room)
        ck('홈 — 방 코드 배지 표시', ph.locator('#roomPanel').is_visible() and ph.inner_text('#roomCode') == code,
           (ph.inner_text('#roomCode') if ph.locator('#roomCode').count() else ''))
        ck('홈 — 🔗 링크 복사 · 📱 문자 · 💬 공유 버튼', ph.locator('#btnRoomCopy').is_visible()
           and '링크 복사' in ph.inner_text('#btnRoomCopy') and ph.locator('#btnRoomSms').is_visible()
           and '문자' in ph.inner_text('#btnRoomSms') and ph.locator('#btnRoomShare').is_visible()
           and '공유' in ph.inner_text('#btnRoomShare'))
        ck('홈 — 🎵 곡 고르기 → · 👥 관전 초대 · 방 닫기 버튼', ph.locator('#btnRoomPick').is_visible()
           and '곡 고르기' in ph.inner_text('#btnRoomPick') and ph.locator('#btnRoomInvite').is_visible()
           and '관전 초대' in ph.inner_text('#btnRoomInvite') and ph.locator('#btnRoomClose').is_visible()
           and '방 닫기' in ph.inner_text('#btnRoomClose'))
        ck('방이 열리면 📡 방 만들기 버튼은 숨는다', not ph.locator('#btnRoomMake').is_visible())
        ph.screenshot(path=SHOT + '/80-방만들기-방열림-홈.png')

        sms_href = ph.get_attribute('#btnRoomSms', 'href') or ''
        sms_body = urllib.parse.unquote(sms_href.split('body=', 1)[1]) if 'body=' in sms_href else ''
        ck('📱 문자 링크 — sms:?body= 에 ?watch=방코드 주소 포함',
           sms_href.startswith('sms:') and ('watch=' + code) in sms_body and '《한판 리듬》' in sms_body, sms_href[:120])
        ph.click('#btnRoomCopy'); ph.wait_for_timeout(350)
        clip = ph.evaluate("() => (window.__clip || []).slice(-1)[0] || ''")
        ck('🔗 링크 복사 → 클립보드에 관전 링크(?watch=방코드)', ('watch=' + code) in clip and '《한판 리듬》' in clip, clip[:120])
        ph.click('#btnRoomShare'); ph.wait_for_timeout(350)
        sh = ph.evaluate("() => (window.__shareCalls || []).slice(-1)[0] || null")
        ck('💬 공유 → navigator.share 로 관전 링크 전달', bool(sh) and ('watch=' + code) in (sh.get('url') or '') and ('watch=' + code) in (sh.get('text') or ''), sh)
        # 공유 미지원 기기 — 초대 문구 복사로 폴백
        ph.evaluate("() => { try { Object.defineProperty(navigator, 'share', { value: undefined, configurable: true }); } catch(e){} window.__clip = []; }")
        ph.click('#btnRoomShare'); ph.wait_for_timeout(350)
        clip2 = ph.evaluate("() => (window.__clip || []).slice(-1)[0] || ''")
        ck('💬 공유 미지원 → 초대 문구 복사 폴백', ('watch=' + code) in clip2, clip2[:100])

        # ── 3. 열린 방 목록 — 대기 중 방 ──
        print('\n[3] 홈 열린 방 목록 — 대기 중인 방(포털 접속자 + 로비 MQTT 직접 손님)', flush=True)
        okv = wait_js(pv, "(c) => !!document.querySelector('#wnList .wn-chip[data-wn-code=\"' + c + '\"]')", 10000, code)
        pv.wait_for_timeout(300)
        chip = pv.locator('#wnList .wn-chip[data-wn-code="%s"]' % code)
        ct = chip.first.inner_text() if chip.count() else ''
        ck('관전러 홈 — 열린 방 목록에 방 칩(닉네임·대기 중·코드·👀 N명·[👀 관전])',
           okv and chip.count() >= 1 and '석호' in ct and '대기 중' in ct and code in ct and '명' in ct and '관전' in ct, ct)
        okg = wait_js(pg, "(c) => !!document.querySelector('#wnList .wn-chip[data-wn-code=\"' + c + '\"]')", 10000, code)
        cg = pg.locator('#wnList .wn-chip[data-wn-code="%s"]' % code)
        ck('포털 프로필 없는 직접 손님도 로비 MQTT 로 같은 방을 봄', okg and cg.count() >= 1 and '석호' in cg.first.inner_text(), cg.first.inner_text() if cg.count() else 'none')
        rl = pv.evaluate("() => RHYTHM_APP.api.openRooms()")
        ck('열린 방 목록 데이터 — {code, nick, st:waiting}',
           any(r['code'] == code and r['nick'] == '석호' and r['st'] == 'waiting' for r in rl), rl)
        pv.screenshot(path=SHOT + '/80-열린방목록-대기중-홈.png')

        # ── 4. 기존 방 코드 직접 입력 — 대기 중 방 관전 ──
        print('\n[4] 기존 [방 코드][관전하기] 직접 입력 — 대기 중 방 관전', flush=True)
        pg.fill('#wnCode', code.lower())
        pg.click('#wnGo')
        okw = wait_js(pg, "() => { const w = RHYTHM_APP.api.watch(); return w.on && w.code === '%s'; }" % code, 9000)
        wait_js(pg, "() => /곡을 고르는 중|관전 대기/.test(document.getElementById('watchText').textContent)", 8000)
        wt = pg.evaluate("() => RHYTHM_APP.api.watch()")
        ck('방 코드 입력(소문자) → 대기 중 방 관전 진입 · 주소 ?watch=',
           okw and wt['code'] == code and ('watch=' + code) in pg.url, (pg.url, wt['code']))
        ck('대기 중 방 관전 화면 — “석호 님 방 — 곡을 고르는 중…” 안내',
           '석호' in pg.inner_text('#watchText') and '곡을 고르는 중' in pg.inner_text('#watchText'), pg.inner_text('#watchText'))
        ck('대기 중 방 관전 — HUD 방 코드·대기 중 표시', code in pg.inner_text('#hudDiff') and '대기 중' in pg.inner_text('#hudDiff'), pg.inner_text('#hudDiff'))
        pg.screenshot(path=SHOT + '/83-관전-대기중-방.png')
        pg.click('#btnWatchExit'); pg.wait_for_timeout(500)
        ck('관전 [나가기] → 홈 복귀', pg.locator('#scr-home').is_visible() and not pg.evaluate("() => RHYTHM_APP.api.watch().on"))

        # ── 5. 원탭 [👀 관전] — 방 칩 클릭 → 같은 페이지에서 바로 관전 ──
        print('\n[5] 원탭 [👀 관전] — 방 칩 클릭으로 바로 관전 진입', flush=True)
        pv.click('#wnList .wn-chip[data-wn-code="%s"]' % code)
        okv2 = wait_js(pv, "() => { const w = RHYTHM_APP.api.watch(); return w.on && w.code === '%s'; }" % code, 9000)
        wait_js(pv, "() => /곡을 고르는 중|관전 대기/.test(document.getElementById('watchText').textContent)", 8000)
        ck('방 칩 클릭 한 번 → 관전 화면 진입(?watch=방코드)', okv2 and ('watch=' + code) in pv.url and pv.locator('#watchBar').is_visible(), pv.url)
        ck('관전 화면 — 대기 중 방 안내(관전러, 관전 중)', '석호' in pv.inner_text('#watchText') and '곡을 고르는 중' in pv.inner_text('#watchText'), pv.inner_text('#watchText'))

        # ── 6. 👥 관전 초대 — 포털 접속자에게 보내기 ──
        print('\n[6] 👥 관전 초대 — 접속 중인 사람 목록 → 포털 사용자 팝업 → [관전 참여]', flush=True)
        wait_js(ph, "() => { const t = document.getElementById('btnRoomInvite').textContent; return /\\(\\d\\)/.test(t); }", 8000)
        inv_txt = ph.inner_text('#btnRoomInvite')
        ck('👥 관전 초대 버튼 — 접속 중인 사람 수 표시', '(' in inv_txt and '관전 초대' in inv_txt, inv_txt)
        ph.click('#btnRoomInvite'); ph.wait_for_timeout(400)
        ck('관전 초대 모달 — 접속 중인 사람 목록(관전러·포털러)과 [👀 관전 초대] 버튼',
           ph.locator('#invList').is_visible()
           and '관전러' in ph.inner_text('#invList') and '포털러' in ph.inner_text('#invList')
           and ph.locator('#invList [data-inv-uid="uRMP001"]').count() == 1
           and '관전 초대' in ph.inner_text('#invList [data-inv-uid="uRMP001"]'), ph.inner_text('#invList'))
        ph.screenshot(path=SHOT + '/81-관전초대-모달.png')
        ph.click('#invList [data-inv-uid="uRMP001"]')
        ph.wait_for_timeout(400)
        ck('관전 초대 보냄 표시(✓ 보냄)', '보냄' in ph.inner_text('#invList [data-inv-uid="uRMP001"]') or ph.locator('#invList .inv-btn.sent').count() >= 1,
           ph.inner_text('#invList'))
        okp = wait_js(pp, "() => { const w = document.getElementById('gzInvite'); if (!w) return false; const r = w.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(w).display !== 'none'; }", 10000)
        pp.wait_for_timeout(300)
        ptxt = pp.inner_text('#gzInvite') if pp.locator('#gzInvite').count() else ''
        ck('포털 사용자 화면 — “석호 님이 《한판 리듬》 관전에 초대했습니다” 팝업',
           okp and '석호' in ptxt and '《한판 리듬》 관전에 초대했습니다' in ptxt and code in ptxt, ptxt[:200])
        ck('팝업 — [👀 관전 참여] 버튼', pp.locator('#gzJoin').count() == 1 and '관전 참여' in pp.inner_text('#gzJoin'), pp.inner_text('#gzJoin') if pp.locator('#gzJoin').count() else '')
        pp.screenshot(path=SHOT + '/82-포털-관전초대-팝업.png')
        pp.click('#gzJoin')
        try:
            pp.wait_for_url('**/rhythm/index.html?watch=' + code + '*', timeout=8000)
            pp.wait_for_load_state('load')
        except Exception:
            pass
        okp2 = poll(lambda: '/rhythm/index.html?watch=' + code in pp.url, 8, 0.25)
        okpw = wait_js(pp, "(c) => { const A = window.RHYTHM_APP; if (!A || !A.api) return false; const w = A.api.watch(); return w.on && w.code === c; }", 10000, code)
        wait_js(pp, "() => { const t = document.getElementById('watchText'); return !!t && /곡을 고르는 중|관전 대기/.test(t.textContent); }", 9000)
        ck('[관전 참여] 클릭 → /rhythm/index.html?watch=방코드 로 바로 입장',
           bool(okp2) and okpw and pp.locator('#watchBar').is_visible(), pp.url)
        ck('포털에서 온 관전자 — 대기 중 방 안내 표시', '석호' in pp.inner_text('#watchText') and '곡을 고르는 중' in pp.inner_text('#watchText'), pp.inner_text('#watchText'))
        ph.click('#modalClose'); ph.wait_for_timeout(200)

        # ── 7. 미리 만든 방 코드로 자동 송출 — ▶ 플레이 시작 경로 ──
        print('\n[7] 미리 만든 방 코드로 송출 — 곡 고르기 → ▶ 플레이 시작', flush=True)
        ph.click('#btnRoomPick'); ph.wait_for_timeout(700)
        ck('🎵 곡 고르기 → 클릭 → 곡 선택 화면 · 방은 그대로 열려 있음',
           ph.locator('#scr-songs').is_visible() and ph.evaluate("() => RHYTHM_APP.api.room().on && RHYTHM_APP.api.room().code === '%s'" % code),
           ph.evaluate("() => RHYTHM_APP.api.room()"))
        ph.evaluate("() => { RHYTHM_APP.api.select('dance01'); }")
        ph.wait_for_timeout(300)
        ph.click('#btnStart')
        wait_js(ph, "() => RHYTHM_APP.api.stream().on && RHYTHM_APP.api.stream().frames >= 2", 8000)
        ph.wait_for_timeout(600)
        st = ph.evaluate("() => RHYTHM_APP.api.stream()")
        ck('곡 시작 → 새 랜덤 코드가 아니라 미리 만든 그 방 코드로 송출',
           st['on'] and st['code'] == code and st['premade'] is True and st['kind'] == 'builtin', st)
        ck('송출 시작 — PortalPresence playing · 방 코드 유지 · body.streaming',
           ph.evaluate("() => PortalPresence.status() === 'playing' && PortalPresence.room() === '%s' && document.body.classList.contains('streaming')" % code))
        # 미리 관전 중이던 관전러·포털러가 같은 방 코드에서 meta 를 바로 받는다
        okm1 = wait_js(pv, "() => { const w = RHYTHM_APP.api.watch(); return w.on && w.code === '%s' && w.meta && w.meta.id === 'dance01'; }" % code, 12000)
        okm2 = wait_js(pp, "() => { const w = RHYTHM_APP.api.watch(); return w.on && w.code === '%s' && w.meta && w.meta.id === 'dance01'; }" % code, 12000)
        pv.wait_for_timeout(500)
        wv = pv.evaluate("() => RHYTHM_APP.api.watch()")
        ck('대기 중부터 보던 관전러 — 같은 방 코드로 곡 메타(네온 밤거리) 수신', okm1 and wv['code'] == code and wv['meta']['title'] == '네온 밤거리' and wv['notes'] == 337,
           (wv['code'], wv['meta'] and wv['meta'].get('title'), wv['notes']))
        ck('포털 초대 관전자 — 같은 방 코드로 곡 메타 수신', okm2, pp.evaluate("() => RHYTHM_APP.api.watch().meta"))
        ck('관전 바 — “👀 석호 님 플레이 관전 중”', '석호' in wv['barText'] and '님 플레이 관전 중' in wv['barText'], wv['barText'])
        pv.screenshot(path=SHOT + '/84-관전-미리만든방-플레이.png')
        # 홈 목록은 플레이 중 곡 제목으로 바뀐다 (직접 손님 PG 화면)
        okg2 = poll(lambda: pg.evaluate("() => { const c = document.querySelector('#wnList .wn-chip[data-wn-code=\"%s\"]'); return c ? c.innerText : ''; }" % code), 10, 0.5)
        ck('홈 열린 방 목록 — 상태가 “🎵 네온 밤거리”(플레이 중 곡 제목)로 갱신',
           bool(okg2) and '석호' in okg2 and '네온 밤거리' in okg2 and code in okg2 and '관전' in okg2, okg2)
        okw2 = poll(lambda: ('2명' in (pg.evaluate("() => { const c = document.querySelector('#wnList .wn-chip[data-wn-code=\"%s\"]'); return c ? c.innerText : ''; }" % code) or '')), 8, 0.5)
        ck('홈 열린 방 목록 — 👀 2명(관전러·포털러) 표시', okw2,
           pg.evaluate("() => { const c = document.querySelector('#wnList .wn-chip[data-wn-code=\"%s\"]'); return c ? c.innerText : ''; }" % code))
        pg.screenshot(path=SHOT + '/85-열린방목록-플레이중-홈.png')
        wtxt = ph.evaluate("() => document.getElementById('watchPill').textContent")
        ck('플레이 화면 관전 알약 — 미리 만든 방 코드 표시', code in wtxt and '관전 코드' in wtxt, wtxt)

        # ── 8. 곡 종료/나가기 → 미리 만든 방은 대기 중으로 유지 ──
        print('\n[8] 곡 나가기 — 미리 만든 방은 닫히지 않고 대기 중으로', flush=True)
        ph.evaluate("() => RHYTHM_APP.api.quit()")
        ph.wait_for_timeout(800)
        st2 = ph.evaluate("() => RHYTHM_APP.api.stream()")
        rm2 = ph.evaluate("() => RHYTHM_APP.api.room()")
        ck('곡 나가기 → 송출은 중지, 미리 만든 방·코드는 유지(대기 중)',
           st2['on'] is False and rm2['on'] is True and rm2['code'] == code and rm2['premade'] is True, (st2['on'], rm2))
        ck('PortalPresence — status online · 방 코드 유지', ph.evaluate("() => PortalPresence.status() === 'online' && PortalPresence.room() === '%s'" % code),
           ph.evaluate("() => [PortalPresence.status(), PortalPresence.room()]"))
        ph.click('#btnSongBack'); ph.wait_for_timeout(500)
        ck('홈으로 돌아와도 방 패널 유지 — 같은 방 코드 배지', ph.locator('#roomPanel').is_visible() and ph.inner_text('#roomCode') == code)
        # 홈 목록(PG)도 다시 대기 중으로
        okg3 = poll(lambda: '대기 중' in (pg.evaluate("() => { const c = document.querySelector('#wnList .wn-chip[data-wn-code=\"%s\"]'); return c ? c.innerText : ''; }" % code) or ''), 10, 0.5)
        ck('홈 열린 방 목록 — 곡 나가면 다시 “대기 중”으로', okg3,
           pg.evaluate("() => { const c = document.querySelector('#wnList .wn-chip[data-wn-code=\"%s\"]'); return c ? c.innerText : ''; }" % code))

        # ── 9. 🎧 내 음악으로 플레이 경로도 미리 만든 방 코드 재사용 ──
        print('\n[9] 🎧 내 음악으로 플레이(기기 곡) — 미리 만든 방 코드 재사용', flush=True)
        loc = ph.evaluate(LOCAL_JS, wav_b64)
        ph.wait_for_timeout(1400)
        st3 = ph.evaluate("() => RHYTHM_APP.api.stream()")
        ck('기기 곡 시작 → 미리 만든 같은 방 코드로 송출(kind=local · 노트 타임라인 12개)',
           loc['notes'] == 12 and st3['on'] and st3['code'] == code and st3['premade'] is True and st3['kind'] == 'local' and st3['notes'] == 12, st3)
        ph.evaluate("() => RHYTHM_APP.api.quit()")
        ph.wait_for_timeout(700)
        ck('기기 곡 나가기 → 방은 여전히 대기 중으로 유지', ph.evaluate("() => RHYTHM_APP.api.room().on && RHYTHM_APP.api.room().code === '%s' && RHYTHM_APP.api.stream().on === false" % code),
           ph.evaluate("() => RHYTHM_APP.api.room()"))
        ph.click('#btnSongBack'); ph.wait_for_timeout(400)

        # ── 10. 👥 관전 초대 — 리듬 홈에 접속 중인 사람에게 ──
        print('\n[10] 👥 관전 초대 — 리듬 홈 접속자(관전러) → 같은 화면 위 팝업 → [관전 참여]', flush=True)
        # 관전러는 방금 전 플레이 관전 중이었다 → 홈으로 나가 둔다
        if pv.evaluate("() => RHYTHM_APP.api.watch().on"):
            pv.click('#btnWatchExit'); pv.wait_for_timeout(500)
        wait_js(ph, "() => document.querySelector('#invList [data-inv-uid=\"uRMV001\"]') || true", 500)
        ph.click('#btnRoomInvite'); ph.wait_for_timeout(400)
        ck('관전 초대 모달 다시 열림 — 관전러 [👀 관전 초대] 버튼', ph.locator('#invList [data-inv-uid="uRMV001"]').count() == 1)
        ph.click('#invList [data-inv-uid="uRMV001"]')
        okv3 = wait_js(pv, "() => { const w = document.getElementById('gzInvite'); if (!w) return false; const r = w.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(w).display !== 'none'; }", 10000)
        pv.wait_for_timeout(300)
        vtxt = pv.inner_text('#gzInvite') if pv.locator('#gzInvite').count() else ''
        ck('리듬 홈 접속자 화면 — “석호 님이 《한판 리듬》 관전에 초대했습니다” 팝업',
           okv3 and '석호' in vtxt and '《한판 리듬》 관전에 초대했습니다' in vtxt and code in vtxt, vtxt[:200])
        pv.screenshot(path=SHOT + '/86-리듬홈-관전초대-팝업.png')
        pv.click('#gzJoin')
        try:
            pv.wait_for_url('**/rhythm/index.html?watch=' + code + '*', timeout=8000)
            pv.wait_for_load_state('load')
        except Exception:
            pass
        pv.wait_for_timeout(400)
        okv4 = wait_js(pv, "(c) => { const A = window.RHYTHM_APP; if (!A || !A.api) return false; const w = A.api.watch(); return w.on && w.code === c; }", 9000, code)
        ck('[관전 참여] → 같은 리듬 페이지에서 바로 ?watch=방코드 관전 진입',
           okv4 and ('watch=' + code) in pv.url and pv.locator('#watchBar').is_visible(), pv.url)
        pv.click('#btnWatchExit'); pv.wait_for_timeout(500)
        ph.click('#modalClose'); ph.wait_for_timeout(200)

        # ── 11. 방 닫기 ──
        print('\n[11] 방 닫기 — 코드 해제 · 홈 목록에서 사라짐', flush=True)
        ph.click('#btnRoomClose'); ph.wait_for_timeout(600)
        ck('방 닫기 → 방 상태 off · PortalPresence 방 코드 해제 · 📡 방 만들기 버튼 복귀',
           ph.evaluate("() => RHYTHM_APP.api.room().on === false && PortalPresence.room() === '' && PortalPresence.status() === 'online'")
           and ph.locator('#btnRoomMake').is_visible() and not ph.locator('#roomPanel').is_visible())
        gone_v = poll(lambda: pv.evaluate("() => !document.querySelector('#wnList .wn-chip[data-wn-code=\"%s\"]')" % code), 14, 0.5)
        ck('관전러 홈 목록에서 방이 사라짐(로비 소식 만료)', gone_v)
        gone_g = poll(lambda: pg.evaluate("() => !document.querySelector('#wnList .wn-chip[data-wn-code=\"%s\"]')" % code), 14, 0.5)
        ck('직접 손님 홈 목록에서도 방이 사라짐', gone_g)
        # 포털 사용자(pp)는 이미 관전 화면 — 나가서 홈으로
        if pp.evaluate("() => RHYTHM_APP.api && RHYTHM_APP.api.watch().on"):
            pp.click('#btnWatchExit'); pp.wait_for_timeout(500)
        pp.close(); ctxP.close()

        # ── 12. 레이아웃 — 844×390 가로 · 360×740 / 390×844 엄지 세로 (패널 열림 + 열린 방 칩) ──
        print('\n[12] 레이아웃 — 방 패널·열린 방 목록이 열려도 안 잘리고 안 겹침', flush=True)
        ctxX = new_ctx(br, 'uRMX001', '방장')
        px = ctxX.new_page(); watch_errs(px, 'layouthost', errs)
        px.goto(BASE + '/rhythm/index.html?pans=' + NS, wait_until='load')
        px.wait_for_timeout(1300)
        hcode = px.evaluate("() => RHYTHM_APP.api.createRoom()")
        ck('레이아웃 시험용 방 열림', len(hcode) == 4)
        for i, (w, h, mode, fname) in enumerate([
            (844, 390, 'land', '87-레이아웃-844x390-가로.png'),
            (360, 740, 'thumb', '88-레이아웃-360x740-엄지.png'),
            (390, 844, 'thumb', '89-레이아웃-390x844-엄지.png'),
        ]):
            ctxA = new_ctx(br, 'uRMA00%d' % (i + 1), '보는이%d' % (i + 1), w=w, h=h, mode=mode)
            pa = ctxA.new_page(); watch_errs(pa, 'layout%d' % i, errs)
            pa.goto(BASE + '/rhythm/index.html?pans=' + NS, wait_until='load')
            okc = wait_js(pa, "(c) => !!document.querySelector('#wnList .wn-chip[data-wn-code=\"' + c + '\"]')", 10000, hcode)
            pa.wait_for_timeout(300)
            if not pa.locator('#roomPanel').is_visible():
                pa.click('#btnRoomMake')
            pa.wait_for_timeout(600)
            g = pa.evaluate(GEOM_JS)
            ck('%dx%d %s — 방 패널 열림 · 방 칩 표시' % (w, h, mode), g['panelVisible'] and okc and g['chipInside'] is not False, g.get('chipInside'))
            ck('%dx%d %s — ▶ 플레이 시작·패널·2×2 버튼·하단 안내·방 목록 모두 화면 안(잘림 없음)' % (w, h, mode),
               len(g['bad']) == 0 and g['chipInside'] is True, g['bad'])
            ck('%dx%d %s — 홈 내용과 방 목록 영역이 겹치지 않음' % (w, h, mode),
               g['overlapActionsWatch'] is False, {k: g['els'][k] for k in ('note', 'watch')})
            ck('%dx%d %s — 가로·세로 넘침 없음' % (w, h, mode),
               g['scrollW'][0] <= g['scrollW'][1] + 1 and g['scrollH'][0] <= g['scrollH'][1] + 1, (g['scrollW'], g['scrollH']))
            pa.screenshot(path=SHOT + '/' + fname)
            pa.close(); ctxA.close()
        px.evaluate("() => RHYTHM_APP.api.closeRoom()")
        px.wait_for_timeout(300)
        px.close(); ctxX.close()

        # ── 13. 오류 ──
        print('\n[13] 오류 확인', flush=True)
        ck('requestFullscreen() 호출 0회', ph.evaluate("() => window.__reqFs || 0") == 0 and pv.evaluate("() => window.__reqFs || 0") == 0
           and pg.evaluate("() => window.__reqFs || 0") == 0)
        pe = [e for e in errs if 'pageerror' in e]
        ce = [e for e in errs if 'console' in e]
        ck('페이지 오류 0건', not pe, pe[:3])
        ck('콘솔 오류 0건', not ce, ce[:3])
        for c in (ctxH, ctxV, ctxG):
            try:
                c.close()
            except Exception:
                pass
        br.close()

    bad = [c for c in CHECKS if not c[1]]
    print('\n%s — %d/%d 통과' % ('전체 통과' if not bad else '실패: ' + ' | '.join(c[0] for c in bad), len(CHECKS) - len(bad), len(CHECKS)))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
