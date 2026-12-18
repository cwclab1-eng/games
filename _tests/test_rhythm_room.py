#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 리듬 — 📡 자동 방(플레이 시작 시) · 곡 선택 화면 방 배지·초대·관전자 리스트 · 열린 방 목록 · 원탭 관전 E2E 검증.

  python3 work/gh_games/_tests/test_rhythm_room.py

검사 항목
  · 홈 — 📡 방 만들기 버튼·방 패널 없음(▶ 플레이 시작 바로 아래 화면 모드 2×2) · 기존 [방 코드][관전하기] 유지
    · 빈 상태 안내 “아직 열린 방이 없어요 — 플레이를 시작하면 방이 열려요”
  · ▶ 플레이 시작 → 곡 선택 화면 진입 시 별도 버튼 없이 4자리 방 코드 자동 생성(대기 방)
    · PortalPresence.setRoom(code) · 리듬 로비 MQTT 방송 · 상단바 📡 방 XXXX · 👀 N명 배지
  · 배지 클릭 → 방 관리 팝오버: 방 코드 크게 · 🔗 링크 복사 · 📱 문자 · 💬 공유 · 👥 관전 초대 · 👀 현재 관전자 · 방 닫기
  · 관전자 하트비트에 닉네임(nick) — 방장 화면에 관전자 수 + 닉네임 리스트 실시간(관전러·게스트·포털러), 7초 무응답 제거
  · 홈 열린 방 목록(대기 중·플레이 중) — 닉네임·상태·코드·👀 N명·관전자 닉네임·원탭 [👀 관전] · 직접 손님도 로비 MQTT 로 봄
  · 방을 미리 만든 뒤 ▶ 플레이 시작 · 🎧 내 음악으로 플레이 로 곡을 시작하면 새 코드가 아니라 그 방 코드로 송출
  · 관전 초대 — 접속 중인 사람 목록에서 [👀 관전 초대] → 상대 화면에 팝업 → [👀 관전 참여] → ?watch=방코드
  · 곡 나가기 → 같은 방 코드 유지(대기 중) · 곡 선택 화면 배지 유지
  · ← 홈으로 → 방 닫힘(목록에서 사라짐) · 다시 ▶ 플레이 시작 → 새 방 코드
  · 🎧 내 음악으로 플레이(기기 곡 업로드) — 곡 선택 화면을 거치지 않아도 자동 방 생성 → 같은 코드로 송출
  · 844×390 가로 · 360×740 / 390×844 엄지 세로모드 — 배지·팝오버·도움말 카드 4장 안 잘림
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


UPLOAD_JS = """async (b64) => {
  const bin = atob(b64); const u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  const f = new File([u8], '자동방시험곡.wav', { type: 'audio/wav' });
  RHYTHM_APP.api.analyzeFile(f);
  return { size: u8.length };
}"""

GEOM_HOME_JS = r"""() => {
  const loc = (el) => { if (!el) return null; const r = el.getBoundingClientRect();
    return { t:+r.top.toFixed(1), b:+r.bottom.toFixed(1), l:+r.left.toFixed(1), r:+r.right.toFixed(1), w:+r.width.toFixed(1), h:+r.height.toFixed(1) }; };
  const q = (s) => document.querySelector(s);
  const W = innerWidth, H = innerHeight;
  const inside = (b) => !!b && b.w > 0 && b.h > 0 && b.t >= -1 && b.l >= -1 && b.b <= H + 1 && b.r <= W + 1;
  const overlap = (a, b) => !!(a && b && a.b > b.t + 1 && a.t < b.b - 1 && a.r > b.l + 1 && a.l < b.r - 1);
  const els = {
    play: loc(q('#btnPlay')), mode: loc(q('#modeSel')),
    up: loc(q('#btnUpload')), st: loc(q('#btnSettings')), ad: loc(q('#btnAdmin')), hlp: loc(q('#btnHelp')),
    note: loc(q('.home-note')), watch: loc(q('#watchNow')), chip: loc(q('#wnList .wn-chip'))
  };
  const bad = [];
  for (const k in els) {
    if (k === 'chip') continue;
    if (!inside(els[k])) bad.push(k + ':' + JSON.stringify(els[k]));
  }
  return {
    W: W, H: H, mode: RHYTHM_APP.api.mode(), screen: RHYTHM_APP.screen,
    els: els, bad: bad,
    makeBtn: document.querySelectorAll('#btnRoomMake, #roomPanel, #homeRoom').length,
    overlapActionsWatch: overlap(els.note, els.watch) || overlap(els.play, els.watch),
    scrollW: [document.documentElement.scrollWidth, W], scrollH: [document.documentElement.scrollHeight, H],
    chipText: q('#wnList .wn-chip') ? q('#wnList .wn-chip').innerText : '',
    emptyText: q('#wnList .wn-empty') ? q('#wnList .wn-empty').innerText : ''
  };
}"""

GEOM_SONGS_JS = r"""() => {
  const L = RHYTHM_LAND.state();
  const loc = (el) => { if (!el) return null; const r = el.getBoundingClientRect();
    if (!L.rotated) return { t:+r.top.toFixed(1), b:+r.bottom.toFixed(1), l:+r.left.toFixed(1), r:+r.right.toFixed(1), w:+r.width.toFixed(1), h:+r.height.toFixed(1) };
    return { t:+(L.vw - r.right).toFixed(1), b:+(L.vw - r.left).toFixed(1), l:+r.top.toFixed(1), r:+r.bottom.toFixed(1), w:+r.height.toFixed(1), h:+r.width.toFixed(1) };
  };
  const q = (s) => document.querySelector(s);
  const hb = q('#songHelp'); const grid = hb ? hb.querySelector('.helpgrid') : null;
  const cards = hb ? Array.from(hb.querySelectorAll('.hcard')).filter(c => getComputedStyle(c).display !== 'none') : [];
  const last = cards.length ? loc(cards[cards.length - 1]) : null;
  return { W: L.W, H: L.H, rotated: L.rotated, mode: RHYTHM_LAND.mode(), screen: RHYTHM_APP.screen,
    badge: loc(q('#roomBadgeS')), pop: loc(q('#roomPop')),
    popVisible: !!q('#roomPop') && !q('#roomPop').classList.contains('hidden'),
    badgeVisible: !!q('#roomBadgeS') && !q('#roomBadgeS').classList.contains('hidden'),
    badgeText: q('#roomBadgeS') ? q('#roomBadgeS').innerText.replace(/\s+/g, ' ') : '',
    cards: cards.length, last: last,
    helpScroll: grid ? [grid.scrollHeight, grid.clientHeight] : [0, 0],
    start: loc(q('#btnStart')),
    scrollW: [document.documentElement.scrollWidth, innerWidth],
    scrollH: [document.documentElement.scrollHeight, innerHeight]
  };
}"""

SONGS_FAIL_JS = """() => {
  const L = RHYTHM_LAND.state();
  const loc = (el) => { const r = el.getBoundingClientRect();
    if (!L.rotated) return { t:r.top, b:r.bottom, l:r.left, r:r.right };
    return { t:L.vw - r.right, b:L.vw - r.left, l:r.top, r:r.bottom };
  };
  const q = (s) => document.querySelector(s);
  const bad = [];
  Array.from(document.querySelectorAll('#scr-songs *')).forEach(function (el) {
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) return;
    const st = getComputedStyle(el);
    if (st.position === 'fixed' || st.display === 'none' || st.visibility === 'hidden') return;
    if (el.closest('.room-pop') || el.closest('.watch-pop')) return;
    for (let p = el.parentElement; p; p = p.parentElement) {
      const ox = getComputedStyle(p).overflowX;
      if (ox === 'auto' || ox === 'scroll') return;
    }
    const b = loc(el);
    if (b.r > L.W + 1.5 || b.l < -1.5 || b.b > L.H + 1.5 || b.t < -1.5) bad.push((el.id || el.className || el.tagName) + ':' + JSON.stringify(b));
  });
  return bad.slice(0, 6);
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
        fs_counts = []
        ctxH = new_ctx(br, 'uRMH001', '석호')
        ctxV = new_ctx(br, 'uRMV001', '관전러')
        ctxG = new_ctx(br, '', '')
        ctxP = new_ctx(br, 'uRMP001', '포털러')
        ph = ctxH.new_page(); watch_errs(ph, 'host', errs)
        pv = ctxV.new_page(); watch_errs(pv, 'viewer', errs)
        pg = ctxG.new_page(); watch_errs(pg, 'guest', errs)
        pp = ctxP.new_page(); watch_errs(pp, 'portal', errs)

        # ── 1. 홈 — 방 만들기 버튼·패널 없음, 기존 관전 입력 유지 ──
        print('\n[1] 홈 — 📡 방 만들기 버튼·패널 없음 · 플레이 아래 모드 2×2 · [방 코드][관전하기] 유지', flush=True)
        ph.goto(BASE + '/rhythm/index.html?pans=' + NS, wait_until='load')
        ph.wait_for_timeout(1600)
        ck('홈 — 📡 방 만들기 버튼·방 패널·homeRoom 없음(삭제됨)',
           ph.locator('#btnRoomMake').count() == 0 and ph.locator('#roomPanel').count() == 0 and ph.locator('#homeRoom').count() == 0,
           ph.evaluate("() => document.querySelectorAll('#btnRoomMake, #roomPanel, #homeRoom').length"))
        ck('홈 — ▶ 플레이 시작 바로 아래 🖥️ 가로모드 / 👍 엄지 세로모드 2×2', ph.locator('#btnPlay').is_visible()
           and ph.locator('#modeLand').is_visible() and ph.locator('#modeThumb').is_visible()
           and ph.evaluate("""() => { const L = RHYTHM_LAND.state();
              const loc = (el) => { const r = el.getBoundingClientRect();
                if (!L.rotated) return { t:r.top, b:r.bottom, l:r.left };
                return { t:L.vw - r.right, b:L.vw - r.left, l:r.top }; };
              const a = loc(document.getElementById('btnPlay'));
              const m = loc(document.getElementById('modeSel'));
              const two = Array.from(document.querySelectorAll('.home-actions > .btn')).filter(b => b.id !== 'btnPlay').map(loc);
              const rows = new Set(two.map(b => Math.round(b.t)));
              const cols = new Set(two.map(b => Math.round(b.l)));
              return m.t >= a.b - 1 && rows.size === 2 && cols.size === 2 && two.length === 4; }"""))
        ck('홈 — 기존 👀 관전 [방 코드][관전하기] 직접 입력 유지', ph.locator('#wnCode').is_visible() and ph.locator('#wnGo').is_visible())
        ck('홈 — 빈 상태 안내 “아직 열린 방이 없어요 — 플레이를 시작하면 방이 열려요”',
           '아직 열린 방이 없' in ph.inner_text('#wnList') and '플레이를 시작하면' in ph.inner_text('#wnList'), ph.inner_text('#wnList'))
        ck('홈 — 방과 관련 없는 상태(room off) · 화면 안에 다 들어옴', ph.evaluate("() => RHYTHM_APP.api.room().on === false")
           and len(ph.evaluate(GEOM_HOME_JS)['bad']) == 0, ph.evaluate(GEOM_HOME_JS)['bad'])
        ph.screenshot(path=SHOT + '/95-홈-방만들기-제거.png')

        pv.goto(BASE + '/rhythm/index.html?pans=' + NS, wait_until='load')
        pg.goto(BASE + '/rhythm/index.html?pans=' + NS, wait_until='load')     # 포털 프로필 없이 직접 들어온 손님
        pp.goto(BASE + '/index.html?pans=' + NS, wait_until='load')
        wait_js(ph, "() => { const ps = PortalPresence.peers(); return ps.some(p => p.uid === 'uRMV001') && ps.some(p => p.uid === 'uRMP001'); }", 15000)
        ph.wait_for_timeout(500)
        ck('포털 접속 표시 — 초대할 두 사람(관전러·포털러)이 접속 중으로 보임',
           ph.evaluate("() => PortalPresence.peers().filter(p => p.uid === 'uRMV001' || p.uid === 'uRMP001').length") == 2,
           ph.evaluate("() => PortalPresence.peers().map(p => [p.uid, p.nick, p.loc, p.st])"))
        ck('직접 들어온 손님 — 포털 프로필 없음 · 닉네임은 게스트',
           pg.evaluate("() => !localStorage.getItem('gamezone.profile.v1') && PortalPresence.me() === null")
           and pg.evaluate("() => RHYTHM_APP.api.playerNick()") == '게스트',
           pg.evaluate("() => RHYTHM_APP.api.playerNick()"))

        # ── 2. ▶ 플레이 시작 → 곡 선택 화면 자동 방 생성 · 상단바 배지 ──
        print('\n[2] ▶ 플레이 시작 → 자동 방 생성(대기) · 곡 선택 상단바 📡 방 XXXX · 👀 N명 배지', flush=True)
        ph.click('#btnPlay')
        ph.wait_for_timeout(900)
        room = ph.evaluate("() => RHYTHM_APP.api.room()")
        code = room.get('code') or ''
        ck('▶ 플레이 시작 → 곡 선택 화면 진입 + 별도 버튼 없이 4자리 방 코드 자동 생성(대기 상태)',
           ph.locator('#scr-songs').is_visible() and room['on'] is True and room['premade'] is True
           and len(code) == 4 and code.isalnum(), room)
        ck('대기 상태 — 아직 송출(playing) 아님', ph.evaluate("() => RHYTHM_APP.api.stream().on === false && !document.body.classList.contains('streaming')"))
        ck('PortalPresence.setRoom(방 코드) — 대기 중(online)에도 코드가 실린다',
           ph.evaluate("() => PortalPresence.room() === '%s' && PortalPresence.status() === 'online'" % code),
           ph.evaluate("() => [PortalPresence.room(), PortalPresence.status()]"))
        ck('리듬 로비 방송 준비 — lobbyMode=portal', room.get('lobbyMode') == 'portal', room)
        ck('곡 선택 상단바 — 📡 방 XXXX · 👀 0명 배지 보임', ph.locator('#roomBadgeS').is_visible()
           and ('📡 방' in ph.inner_text('#roomBadgeS')) and code in ph.inner_text('#roomBadgeS')
           and ('👀 0명' in ph.inner_text('#roomBadgeS')),
           ph.inner_text('#roomBadgeS') if ph.locator('#roomBadgeS').count() else 'none')
        gs = ph.evaluate(GEOM_SONGS_JS)
        ck('곡 선택 상단바 배지가 화면 안(잘림 없음) · 가로 넘침 없음',
           gs['badgeVisible'] and gs['badge']['t'] >= -1 and gs['badge']['b'] <= gs['H'] - 1
           and gs['badge']['l'] >= 0 and gs['badge']['r'] <= gs['W'] + 1
           and gs['scrollW'][0] <= gs['scrollW'][1] + 1, gs['badge'])
        ck('곡 선택 도움말 카드 그대로 — 스크롤 없이 화면 안에 (배지가 밀어내지 않음)',
           gs['cards'] >= 4 and gs['helpScroll'][0] <= gs['helpScroll'][1] + 1
           and gs['last'] is not None and gs['last']['b'] <= gs['H'] - 3, (gs['cards'], gs['helpScroll'], gs['last'], gs['H']))
        ck('곡 선택 화면 안 넘침(도움말·START 포함)', len(ph.evaluate(SONGS_FAIL_JS)) == 0, ph.evaluate(SONGS_FAIL_JS))
        ph.screenshot(path=SHOT + '/96-곡선택-자동방-배지.png')

        # ── 3. 배지 클릭 → 방 관리 팝오버 ──
        print('\n[3] 📡 방 배지 클릭 → 방 관리 팝오버 — 방 코드·공유·관전 초대·관전자 리스트', flush=True)
        ph.click('#roomBadgeS'); ph.wait_for_timeout(400)
        ck('배지 클릭 → 방 관리 팝오버 열림 · 방 코드 크게 표시', ph.locator('#roomPop').is_visible()
           and ph.inner_text('#roomPopCode') == code, ph.inner_text('#roomPop')[:200] if ph.locator('#roomPop').count() else 'none')
        ck('팝오버 — 🔗 링크 복사 · 📱 문자 · 💬 공유 버튼', ph.locator('#btnRoomCopy').is_visible()
           and '링크 복사' in ph.inner_text('#btnRoomCopy') and ph.locator('#btnRoomSms').is_visible()
           and '문자' in ph.inner_text('#btnRoomSms') and ph.locator('#btnRoomShare').is_visible()
           and '공유' in ph.inner_text('#btnRoomShare'))
        ck('팝오버 — 👀 현재 관전자(없으면 “아직 관전자가 없어요”) · 👥 관전 초대 · 방 닫기',
           '현재 관전자' in ph.inner_text('#roomPop') and '아직 관전자가 없어요' in ph.inner_text('#roomWatchers')
           and '관전 초대' in ph.inner_text('#btnRoomInvite') and '방 닫기' in ph.inner_text('#btnRoomClose'),
           ph.inner_text('#roomWatchers'))
        ck('팝오버 — 관전자 수 👀 0명', '👀 0명' in ph.inner_text('#roomWatch'), ph.inner_text('#roomWatch'))
        gs2 = ph.evaluate(GEOM_SONGS_JS)
        ck('팝오버가 화면 안에 다 들어옴', gs2['popVisible'] and gs2['pop']['t'] >= -1 and gs2['pop']['b'] <= gs2['H'] + 1
           and gs2['pop']['l'] >= -1 and gs2['pop']['r'] <= gs2['W'] + 1, gs2['pop'])
        ph.screenshot(path=SHOT + '/97-곡선택-방팝오버.png')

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
        ph.evaluate("() => { try { Object.defineProperty(navigator, 'share', { value: undefined, configurable: true }); } catch(e){} window.__clip = []; }")
        ph.click('#btnRoomShare'); ph.wait_for_timeout(350)
        clip2 = ph.evaluate("() => (window.__clip || []).slice(-1)[0] || ''")
        ck('💬 공유 미지원 → 초대 문구 복사 폴백', ('watch=' + code) in clip2, clip2[:100])
        ph.click('#roomPopClose'); ph.wait_for_timeout(200)
        ck('✕ → 팝오버 닫힘', not ph.locator('#roomPop').is_visible())

        # ── 4. 홈 열린 방 목록(대기 중) → 원탭 관전 → 방장 화면 관전자 닉네임 리스트 ──
        print('\n[4] 홈 열린 방 목록(대기 중) → 관전 → 방장 화면 관전자 실시간 리스트(닉네임)', flush=True)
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
        ck('열린 방 목록 데이터 — {code, nick, st:waiting}', any(r['code'] == code and r['nick'] == '석호' and r['st'] == 'waiting' for r in rl), rl)

        # 관전러 — 방 칩 클릭 → 바로 관전(대기 중)
        pv.click('#wnList .wn-chip[data-wn-code="%s"]' % code)
        okv2 = wait_js(pv, "() => { const w = RHYTHM_APP.api.watch(); return w.on && w.code === '%s'; }" % code, 9000)
        wait_js(pv, "() => /곡을 고르는 중|관전 대기/.test(document.getElementById('watchText').textContent)", 8000)
        ck('방 칩 클릭 한 번 → 관전 화면 진입(?watch=방코드) · 대기 중 방 안내',
           okv2 and ('watch=' + code) in pv.url and pv.locator('#watchBar').is_visible()
           and '석호' in pv.inner_text('#watchText') and '곡을 고르는 중' in pv.inner_text('#watchText'), pv.inner_text('#watchText'))

        # 직접 손님 — [방 코드][관전하기] 직접 입력(소문자) → 대기 중 방 관전
        pg.fill('#wnCode', code.lower())
        pg.click('#wnGo')
        okw = wait_js(pg, "() => { const w = RHYTHM_APP.api.watch(); return w.on && w.code === '%s'; }" % code, 9000)
        wait_js(pg, "() => /곡을 고르는 중|관전 대기/.test(document.getElementById('watchText').textContent)", 8000)
        wt = pg.evaluate("() => RHYTHM_APP.api.watch()")
        ck('방 코드 입력(소문자) → 관전 진입 · 대기 중 방 안내 · HUD 방 코드',
           okw and wt['code'] == code and ('watch=' + code) in pg.url
           and '석호' in pg.inner_text('#watchText') and '곡을 고르는 중' in pg.inner_text('#watchText')
           and code in pg.inner_text('#hudDiff') and '대기 중' in pg.inner_text('#hudDiff'),
           (pg.inner_text('#watchText'), pg.inner_text('#hudDiff')))
        pg.screenshot(path=SHOT + '/98-관전-대기중-방.png')

        # 방장 화면 — 관전자 하트비트(nick) → 관전자 수 + 닉네임 리스트 실시간
        ok_list = poll(lambda: ph.evaluate("() => RHYTHM_APP.api.room().watcherList.map(w => w.nick)"), 10, 0.4)
        ok_list = ok_list if isinstance(ok_list, list) else []
        ck('방장 — 관전자 2명(관전러·게스트) 하트비트 nick 수신 · watcherList',
           sorted(ok_list) == sorted(['관전러', '게스트']), ok_list)
        ph.wait_for_timeout(300)
        ck('곡 선택 상단바 배지 — 👀 2명으로 실시간 갱신',
           '👀 2명' in ph.inner_text('#roomBadgeS'), ph.inner_text('#roomBadgeS'))
        ph.click('#roomBadgeS'); ph.wait_for_timeout(400)
        wchips = ph.inner_text('#roomWatchers')
        ck('방 관리 팝오버 — 👀 현재 관전자 닉네임 칩(관전러·게스트)',
           '관전러' in wchips and '게스트' in wchips and '아직 관전자가 없어요' not in wchips, wchips)
        ph.screenshot(path=SHOT + '/99-방장-관전자-닉네임-리스트.png')
        # 홈 목록 관전자 닉네임은 [6]에서 플레이 중 목록으로 확인한다

        # ── 5. 👥 관전 초대 — 포털 접속자에게 → [관전 참여] ──
        print('\n[5] 👥 관전 초대 — 방 팝오버의 [관전 초대] → 접속 중인 사람 목록 → 포털 사용자 팝업 → [관전 참여]', flush=True)
        wait_js(ph, "() => { const t = document.getElementById('btnRoomInvite').textContent; return /\\(\\d\\)/.test(t); }", 8000)
        inv_txt = ph.inner_text('#btnRoomInvite')
        ck('👥 관전 초대 버튼 — 접속 중인 사람 수 표시', '(' in inv_txt and '관전 초대' in inv_txt, inv_txt)
        ph.click('#btnRoomInvite'); ph.wait_for_timeout(400)
        ck('관전 초대 모달 — 접속 중인 사람 목록(관전러·포털러)과 [👀 관전 초대] 버튼',
           ph.locator('#invList').is_visible()
           and '관전러' in ph.inner_text('#invList') and '포털러' in ph.inner_text('#invList')
           and ph.locator('#invList [data-inv-uid="uRMP001"]').count() == 1
           and '관전 초대' in ph.inner_text('#invList [data-inv-uid="uRMP001"]'), ph.inner_text('#invList'))
        ph.screenshot(path=SHOT + '/100-관전초대-모달.png')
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
        pp.screenshot(path=SHOT + '/101-포털-관전초대-팝업.png')
        pp.click('#gzJoin')
        try:
            pp.wait_for_url('**/rhythm/index.html?watch=' + code + '*', timeout=8000)
            pp.wait_for_load_state('load')
        except Exception:
            pass
        okp2 = poll(lambda: '/rhythm/index.html?watch=' + code in pp.url, 8, 0.25)
        okpw = wait_js(pp, "(c) => { const A = window.RHYTHM_APP; if (!A || !A.api) return false; const w = A.api.watch(); return w.on && w.code === c; }", 10000, code)
        wait_js(pp, "() => { const t = document.getElementById('watchText'); return !!t && /곡을 고르는 중|관전 대기/.test(t.textContent); }", 9000)
        ck('[관전 참여] 클릭 → /rhythm/index.html?watch=방코드 로 바로 입장(대기 중 방 안내)',
           bool(okp2) and okpw and pp.locator('#watchBar').is_visible()
           and '석호' in pp.inner_text('#watchText') and '곡을 고르는 중' in pp.inner_text('#watchText'), pp.url)
        ph.click('#modalClose'); ph.wait_for_timeout(300)

        ok3 = poll(lambda: ph.evaluate("() => RHYTHM_APP.api.room().watcherList.map(w => w.nick)"), 10, 0.4)
        ok3 = ok3 if isinstance(ok3, list) else []
        ck('방장 화면 — 관전자 3명(관전러·게스트·포털러) 수신', sorted(ok3) == sorted(['관전러', '게스트', '포털러']), ok3)
        ck('팝오버 — 관전자 3명 닉네임 칩(관전러·게스트·포털러) · 👀 3명',
           '관전러' in ph.inner_text('#roomWatchers') and '게스트' in ph.inner_text('#roomWatchers')
           and '포털러' in ph.inner_text('#roomWatchers') and '👀 3명' in ph.inner_text('#roomWatch')
           and '👀 3명' in ph.inner_text('#roomBadgeS'),
           (ph.inner_text('#roomWatchers'), ph.inner_text('#roomWatch')))
        ph.screenshot(path=SHOT + '/102-방장-관전자3명-닉네임.png')
        ph.click('#roomPopClose'); ph.wait_for_timeout(200)

        # ── 6. 곡 시작 → 미리 만든 자동 방 코드 그대로 송출 · 관전 · 홈 목록에 관전자 닉네임 ──
        print('\n[6] 곡 시작 → 곡 선택에서 자동으로 연 방 코드 그대로 송출 · 관전 · 홈 목록에 관전자 닉네임', flush=True)
        ph.evaluate("() => { RHYTHM_APP.api.select('dance01'); }")
        ph.wait_for_timeout(300)
        ph.click('#btnStart')
        wait_js(ph, "() => RHYTHM_APP.api.stream().on && RHYTHM_APP.api.stream().frames >= 2", 8000)
        ph.wait_for_timeout(600)
        st = ph.evaluate("() => RHYTHM_APP.api.stream()")
        ck('곡 시작 → 새 랜덤 코드가 아니라 곡 선택에서 자동으로 연 그 방 코드로 송출',
           st['on'] and st['code'] == code and st['premade'] is True and st['kind'] == 'builtin', st)
        ck('송출 시작 — PortalPresence playing · 방 코드 유지 · body.streaming',
           ph.evaluate("() => PortalPresence.status() === 'playing' && PortalPresence.room() === '%s' && document.body.classList.contains('streaming')" % code))
        okm1 = wait_js(pv, "() => { const w = RHYTHM_APP.api.watch(); return w.on && w.code === '%s' && w.meta && w.meta.id === 'dance01'; }" % code, 12000)
        okm2 = wait_js(pp, "() => { const w = RHYTHM_APP.api.watch(); return w.on && w.code === '%s' && w.meta && w.meta.id === 'dance01'; }" % code, 12000)
        pv.wait_for_timeout(500)
        wv = pv.evaluate("() => RHYTHM_APP.api.watch()")
        ck('대기 중부터 보던 관전러 — 같은 방 코드로 곡 메타(네온 밤거리) 수신',
           okm1 and wv['code'] == code and wv['meta']['title'] == '네온 밤거리' and wv['notes'] == 337,
           (wv['code'], wv['meta'] and wv['meta'].get('title'), wv['notes']))
        ck('포털 초대 관전자 — 같은 방 코드로 곡 메타 수신', okm2, pp.evaluate("() => RHYTHM_APP.api.watch().meta"))
        ck('관전 바 — “👀 석호 님 플레이 관전 중”', '석호' in wv['barText'] and '님 플레이 관전 중' in wv['barText'], wv['barText'])
        pv.screenshot(path=SHOT + '/103-관전-자동방-플레이.png')
        wtxt = ph.evaluate("() => document.getElementById('watchPill').textContent")
        ck('플레이 화면 관전 알약 — 자동으로 연 방 코드 · 👀 3명', code in wtxt and '관전 코드' in wtxt and '👀 3명' in wtxt, wtxt)
        ph.screenshot(path=SHOT + '/104-플레이-자동방-코드.png')

        # 홈 열린 방 목록(직접 손님 pg·관전러 홈?) — pg 는 관전 중이라 홈 목록이 안 보인다. 새 손님으로 확인
        ctxG2 = new_ctx(br, '', '')
        pg2 = ctxG2.new_page(); watch_errs(pg2, 'guest2', errs)
        pg2.goto(BASE + '/rhythm/index.html?pans=' + NS, wait_until='load')
        okg2 = wait_js(pg2, "(c) => { const a = document.querySelector('#wnList .wn-chip[data-wn-code=\"' + c + '\"]'); return !!a && /🎵/.test(a.innerText); }", 12000, code)
        pg2.wait_for_timeout(600)
        ct2 = pg2.evaluate("() => { const a = document.querySelector('#wnList .wn-chip'); return a ? a.innerText : ''; }")
        ck('홈 열린 방 목록 — “🎵 네온 밤거리”(플레이 중) · 👀 3명 · 관전자 닉네임(관전러·게스트·포털러)',
           okg2 and '석호' in ct2 and '네온 밤거리' in ct2 and code in ct2 and '👀 3명' in ct2
           and ('관전러' in ct2 and '포털러' in ct2 and '게스트' in ct2), ct2)
        ck('열린 방 목록 데이터 — wl(관전자 닉네임 목록)', sorted((pg2.evaluate("() => RHYTHM_APP.api.openRooms()")[0] or {}).get('wl', [])) == sorted(['관전러', '게스트', '포털러']),
           pg2.evaluate("() => RHYTHM_APP.api.openRooms()"))
        pg2.screenshot(path=SHOT + '/105-홈-열린방-관전자닉네임.png')
        pg2.close(); ctxG2.close()

        # ── 7. 곡 나가기 → 같은 방 코드 유지 · 곡 선택 화면 배지 그대로 ──
        print('\n[7] 곡 나가기 → 송출만 중지, 같은 방 코드 유지(대기 중) · 곡 선택 화면 배지 그대로', flush=True)
        ph.evaluate("() => RHYTHM_APP.api.quit()")
        ph.wait_for_timeout(800)
        st2 = ph.evaluate("() => RHYTHM_APP.api.stream()")
        rm2 = ph.evaluate("() => RHYTHM_APP.api.room()")
        ck('곡 나가기 → 송출은 중지, 곡 선택화면의 자동 방·코드는 유지(대기 중)',
           st2['on'] is False and rm2['on'] is True and rm2['code'] == code and rm2['premade'] is True, (st2['on'], rm2))
        ck('PortalPresence — status online · 방 코드 유지', ph.evaluate("() => PortalPresence.status() === 'online' && PortalPresence.room() === '%s'" % code),
           ph.evaluate("() => [PortalPresence.status(), PortalPresence.room()]"))
        ck('곡 선택 화면 복귀 — 상단바 배지 같은 방 코드 · 👀 3명 · 도움말 카드 그대로',
           ph.locator('#scr-songs').is_visible() and ph.locator('#roomBadgeS').is_visible()
           and code in ph.inner_text('#roomBadgeS') and '👀 3명' in ph.inner_text('#roomBadgeS')
           and ph.evaluate(GEOM_SONGS_JS)['cards'] >= 4, ph.inner_text('#roomBadgeS'))
        ph.screenshot(path=SHOT + '/106-곡선택-방코드-유지.png')

        # ── 8. 관전자 이탈 → 7초 무응답 자동 제거 · ← 홈으로 → 방 닫힘 · 목록에서 사라짐 ──
        print('\n[8] 관전자 이탈 → 7초 무응답 자동 제거 · ← 홈으로 → 방 닫힘(코드 해제) · 열린 방 목록에서 사라짐', flush=True)
        pv.click('#btnWatchExit'); pv.wait_for_timeout(400)
        pruned = poll(lambda: '관전러' not in ph.evaluate("() => RHYTHM_APP.api.room().watcherList.map(w => w.nick)"), 14, 0.5)
        ph.wait_for_timeout(300)
        ph.click('#roomBadgeS'); ph.wait_for_timeout(400)
        ck('관전러 [나가기] 하트비트 중단 → 7초 뒤 방장 관전자 리스트에서 자동 제거(👀 2명)',
           pruned and ph.evaluate("() => RHYTHM_APP.api.room().watchers") == 2
           and '👀 2명' in ph.inner_text('#roomBadgeS') and '관전러' not in ph.inner_text('#roomWatchers')
           and '게스트' in ph.inner_text('#roomWatchers') and '포털러' in ph.inner_text('#roomWatchers'),
           (ph.evaluate("() => RHYTHM_APP.api.room().watcherList"), ph.inner_text('#roomBadgeS'), ph.inner_text('#roomWatchers')))
        ph.click('#roomPopClose'); ph.wait_for_timeout(200)
        ph.click('#btnSongBack'); ph.wait_for_timeout(700)
        ck('← 홈으로 → 방 닫힘 · PortalPresence 방 코드 해제 · 배지 숨김',
           ph.locator('#scr-home').is_visible()
           and ph.evaluate("() => RHYTHM_APP.api.room().on === false && PortalPresence.room() === '' && PortalPresence.status() === 'online'")
           and not ph.locator('#roomBadgeS').is_visible(),
           ph.evaluate("() => [RHYTHM_APP.api.room(), PortalPresence.room(), PortalPresence.status()]"))
        ck('홈 — 방 만들기 버튼·패널 여전히 없음 · 관전 입력 그대로', ph.locator('#btnRoomMake').count() == 0
           and ph.locator('#wnCode').is_visible() and ph.locator('#wnGo').is_visible())
        # 관전 중이던 나머지 두 사람 나가기
        for pgx in (pg, pp):
            try:
                if pgx.evaluate("() => !!(window.RHYTHM_APP && RHYTHM_APP.api && RHYTHM_APP.api.watch().on)"):
                    pgx.click('#btnWatchExit'); pgx.wait_for_timeout(300)
            except Exception:
                pass
        # 관전러 홈에서 방이 사라짐(로비 소식 만료)
        gone_v = poll(lambda: pv.evaluate("() => !document.querySelector('#wnList .wn-chip[data-wn-code=\"%s\"]')" % code), 16, 0.5)
        ck('관전러 홈 목록에서 방이 사라짐(로비 소식 만료)', gone_v)
        fs_counts.append(pp.evaluate("() => window.__reqFs || 0"))
        pp.close(); ctxP.close()

        # 다시 ▶ 플레이 시작 → 새 방 코드
        ph.click('#btnPlay'); ph.wait_for_timeout(800)
        rm3 = ph.evaluate("() => RHYTHM_APP.api.room()")
        ck('다시 ▶ 플레이 시작 → 새 4자리 방 코드로 자동 방 생성', rm3['on'] is True and rm3['premade'] is True
           and len(rm3['code']) == 4 and rm3['code'] != code, rm3)
        code_b = rm3['code']
        ph.click('#btnSongBack'); ph.wait_for_timeout(500)
        ck('다시 홈으로 → 방 다시 닫힘', ph.evaluate("() => RHYTHM_APP.api.room().on === false && PortalPresence.room() === ''"))

        # ── 9. 🎧 내 음악으로 플레이 — 곡 선택 화면을 거치지 않아도 자동 방 생성 ──
        print('\n[9] 🎧 내 음악으로 플레이(기기 곡 업로드) — 자동 방 생성 → 같은 코드로 송출', flush=True)
        ph.evaluate(UPLOAD_JS, wav_b64)
        ok_play = wait_js(ph, "() => RHYTHM_APP.screen === 'play' && RHYTHM_APP.api.stream().on", 50000)
        ph.wait_for_timeout(500)
        st4 = ph.evaluate("() => RHYTHM_APP.api.stream()")
        rm4 = ph.evaluate("() => RHYTHM_APP.api.room()")
        code4 = rm4.get('code') or ''
        ck('🎧 내 음악으로 플레이 → 업로드 완료 시 자동 방 생성(대기) → 같은 방 코드로 송출(kind=local)',
           ok_play and rm4['on'] is True and rm4['premade'] is True and len(code4) == 4
           and st4['on'] and st4['code'] == code4 and st4['kind'] == 'local' and st4['notes'] >= 1, (rm4, st4))
        ck('업로드 재생 — PortalPresence playing · 방 코드 등록 · 관전 알약',
           ph.evaluate("() => PortalPresence.status() === 'playing' && PortalPresence.room() === '%s'" % code4)
           and code4 in ph.inner_text('#watchPill'), ph.inner_text('#watchPill'))
        wait_js(ph, "() => RHYTHM_APP.api.state().playing === true", 8000)
        ph.wait_for_timeout(350)
        ph.screenshot(path=SHOT + '/107-내음악-자동방-플레이.png')
        ph.evaluate("() => RHYTHM_APP.api.quit()")
        ph.wait_for_timeout(700)
        ck('기기 곡 나가기 → 곡 선택 화면 · 같은 방 코드 유지 · 배지 표시',
           ph.locator('#scr-songs').is_visible()
           and ph.evaluate("() => RHYTHM_APP.api.room().on && RHYTHM_APP.api.room().code === '%s' && RHYTHM_APP.api.stream().on === false" % code4)
           and ph.locator('#roomBadgeS').is_visible() and code4 in ph.inner_text('#roomBadgeS'),
           (ph.evaluate("() => RHYTHM_APP.api.room()"), ph.inner_text('#roomBadgeS')))
        ph.click('#btnSongBack'); ph.wait_for_timeout(500)
        ck('기기 곡 후 홈으로 → 방 닫힘', ph.evaluate("() => RHYTHM_APP.api.room().on === false && PortalPresence.room() === ''"))
        fs_counts += [ph.evaluate("() => window.__reqFs || 0"), pv.evaluate("() => window.__reqFs || 0"), pg.evaluate("() => window.__reqFs || 0")]
        ph.close(); ctxH.close()
        pv.close(); ctxV.close()
        pg.close(); ctxG.close()

        # ── 10. 레이아웃 — 844×390 가로 · 360×740 / 390×844 엄지 세로 ──
        print('\n[10] 레이아웃 — 홈(방 버튼 없음)·곡 선택 배지·팝오버·도움말 카드가 안 잘리고 안 넘침', flush=True)
        for i, (w, h, mode, fname1, fname2) in enumerate([
            (844, 390, 'land', '108-레이아웃-844x390-곡선택-방배지.png', '109-레이아웃-844x390-방팝오버.png'),
            (360, 740, 'thumb', '110-레이아웃-360x740-곡선택-방배지.png', '111-레이아웃-360x740-방팝오버.png'),
            (390, 844, 'thumb', '112-레이아웃-390x844-곡선택-방배지.png', '113-레이아웃-390x844-방팝오버.png'),
        ]):
            ctxA = new_ctx(br, 'uRMA00%d' % (i + 1), '방장%d' % (i + 1), w=w, h=h, mode=mode)
            pa = ctxA.new_page(); watch_errs(pa, 'layout%d' % i, errs)
            pa.goto(BASE + '/rhythm/index.html?pans=' + NS, wait_until='load')
            pa.wait_for_timeout(1300)
            gh = pa.evaluate(GEOM_HOME_JS)
            ck('%dx%d %s — 홈: 방 만들기 없음 · ▶ 플레이·모드 2×2·하단 관전 입력 화면 안' % (w, h, mode),
               gh['makeBtn'] == 0 and len(gh['bad']) == 0 and gh['overlapActionsWatch'] is False, gh['bad'])
            pa.click('#btnPlay'); pa.wait_for_timeout(900)
            lcode = pa.evaluate("() => RHYTHM_APP.api.room().code")
            gs = pa.evaluate(GEOM_SONGS_JS)
            ck('%dx%d %s — 곡 선택: 자동 방 코드 %s · 상단바 📡 방 XXXX · 👀 N명 배지 보임 · 화면 안' % (w, h, mode, lcode),
               len(lcode) == 4 and gs['badgeVisible'] and lcode in gs['badgeText'] and '👀' in gs['badgeText']
               and gs['badge']['t'] >= -1 and gs['badge']['b'] <= gs['H'] + 1 and gs['badge']['l'] >= 0 and gs['badge']['r'] <= gs['W'] + 1,
               (lcode, gs['badgeText'], gs['badge'], gs['W'], gs['H']))
            ck('%dx%d %s — 도움말 카드가 잘리지 않음(스크롤 없이 화면 안)' % (w, h, mode),
               gs['cards'] >= 3 and gs['helpScroll'][0] <= gs['helpScroll'][1] + 1
               and gs['last'] is not None and gs['last']['b'] <= gs['H'] - 3,
               (gs['cards'], gs['helpScroll'], gs['last'], gs['H']))
            ck('%dx%d %s — 곡 선택 화면 가로·세로 넘침 없음' % (w, h, mode),
               gs['scrollW'][0] <= gs['scrollW'][1] + 1 and gs['scrollH'][0] <= gs['scrollH'][1] + 1
               and len(pa.evaluate(SONGS_FAIL_JS)) == 0, (gs['scrollW'], gs['scrollH'], pa.evaluate(SONGS_FAIL_JS)))
            pa.screenshot(path=SHOT + '/' + fname1)
            pa.click('#roomBadgeS'); pa.wait_for_timeout(450)
            gs2 = pa.evaluate(GEOM_SONGS_JS)
            ck('%dx%d %s — 방 팝오버: 방 코드·관전자·초대·공유 버튼이 화면 안에 다 들어옴' % (w, h, mode),
               gs2['popVisible'] and pa.inner_text('#roomPopCode') == lcode
               and gs2['pop']['t'] >= -1 and gs2['pop']['b'] <= gs2['H'] + 1
               and gs2['pop']['l'] >= -1 and gs2['pop']['r'] <= gs2['W'] + 1, gs2['pop'])
            pa.screenshot(path=SHOT + '/' + fname2)
            pa.click('#roomPopClose'); pa.wait_for_timeout(200)
            pa.click('#btnSongBack'); pa.wait_for_timeout(500)
            ck('%dx%d %s — ← 홈으로 → 방 닫힘' % (w, h, mode),
               pa.evaluate("() => RHYTHM_APP.api.room().on === false && PortalPresence.room() === ''"))
            fs_counts.append(pa.evaluate("() => window.__reqFs || 0"))
            pa.close(); ctxA.close()

        # ── 11. 오류 ──
        print('\n[11] 오류 확인', flush=True)
        ck('requestFullscreen() 호출 0회', len(fs_counts) >= 7 and max(fs_counts) == 0, fs_counts)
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
