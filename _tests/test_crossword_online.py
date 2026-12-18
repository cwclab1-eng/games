#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 한국사 낱말퍼즐 — 🌐 온라인 같이풀기 · 👀 관전 E2E 검증.

  python3 work/gh_games/_tests/test_crossword_online.py

검사 항목
  · 선택 화면 🌐 온라인 같이풀기 — 방 만들기 · 방 코드 참가 · 👀 관전 입력
  · 방장이 방을 만들면 4자리 코드 · 공유(링크·문자·카톡) · 참가자 칩
  · 참여자가 ?r=코드 로 들어오면 같은 방 — 방장 화면에 참여자 이름
  · 방장이 스테이지를 고르면 모든 참여자에게 같은 판·같은 보기 순서가 열린다
  · 누가 낱말을 맞히면 모두의 격자에 즉시 채워지고 주인 색·이름이 표시된다
  · 오답·힌트·현재 고른 낱말이 실시간 동기화된다
  · 8낱말을 다 풀면 클리어 팝업에 기여도 순위(누가 몇 개)와 역사 해설
  · 방장이 다음 스테이지를 누르면 방 전체가 다음 판으로 같이 이동
  · 관전(?watch=) — 읽기 전용, 보기·힌트 비활성, 관전 바(○○ 님 플레이 관전 중 · 관전자 N명) + [나가기]
  · 관전자 화면도 실시간 풀이를 따라온다 · 390×844 가로 스크롤 없음
  · 포털 [👀 관전] 버튼 → /crossword/index.html?watch=코드 로 이동
  · 포털 대전 신청 주소(?r=코드&host=1) 로 방장 입장
  · 페이지 오류 0 · 콘솔 오류 0
"""
import os, sys, threading, http.server, socketserver, functools

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
sys.path.insert(0, '/workspace/work/gh_games/_tests')
from playwright.sync_api import sync_playwright
import local_mqtt

try:
    threading.stack_size(512 * 1024)
except Exception:
    pass

GH = '/workspace/work/gh_games'
PORT = 8876
BROKER_PORT = 8877
BASE = 'http://127.0.0.1:%d' % PORT
NS = 'cwon'
SHOT = '/workspace/documents/한판-한국사-낱말퍼즐-확인'
os.makedirs(SHOT, exist_ok=True)

CHECKS = []


def ck(name, ok, extra=''):
    CHECKS.append((name, bool(ok), str(extra)))
    print(('  ✓ ' if ok else '  ✗ ') + name + (('  << ' + str(extra)[:300]) if (extra and not ok) else ''), flush=True)
    return bool(ok)


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve():
    httpd = S(('127.0.0.1', PORT), functools.partial(H, directory=GH))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()


with open(os.path.join(GH, 'portal_presence.js'), encoding='utf-8') as f:
    _psrc = f.read()
PATCHED_PRESENCE = _psrc.replace(
    "var BROKERS = [\n    { name: 'TBMQ', url: 'wss://demo.tbmq.io/mqtt', user: 'demo' },\n"
    "    { name: 'EMQX', url: 'wss://broker.emqx.io:8084/mqtt' },\n"
    "    { name: 'HiveMQ', url: 'wss://broker.hivemq.com:8884/mqtt' },\n"
    "    { name: 'Mosquitto', url: 'wss://test.mosquitto.org:8081/mqtt' }\n  ];",
    "var BROKERS = [{ name: 'LOCAL', url: 'ws://127.0.0.1:%d/mqtt' }];" % BROKER_PORT)
assert 'LOCAL' in PATCHED_PRESENCE, 'portal_presence BROKERS 패치 실패'

with open(os.path.join(GH, 'crossword', 'net.js'), encoding='utf-8') as f:
    _nsrc = f.read()
PATCHED_NET = _nsrc.replace(
    "        { name: 'TBMQ', url: 'wss://demo.tbmq.io/mqtt', user: 'demo' },      // 443\n"
    "        { name: 'EMQX', url: 'wss://broker.emqx.io:8084/mqtt' },\n"
    "        { name: 'HiveMQ', url: 'wss://broker.hivemq.com:8884/mqtt' },\n"
    "        { name: 'Mosquitto', url: 'wss://test.mosquitto.org:8081/mqtt' }\n",
    "        { name: 'LOCAL', url: 'ws://127.0.0.1:%d/mqtt' }\n" % BROKER_PORT)
assert 'LOCAL' in PATCHED_NET, 'crossword net.js BROKERS 패치 실패'


def new_ctx(br, uid, nick):
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
    ctx.route('**/portal_presence.js', lambda r: r.fulfill(
        status=200, content_type='application/javascript; charset=utf-8', body=PATCHED_PRESENCE))
    ctx.route('**/crossword/net.js', lambda r: r.fulfill(
        status=200, content_type='application/javascript; charset=utf-8', body=PATCHED_NET))
    ctx.add_init_script("""try{
      localStorage.setItem('gamezone.profile.v1', JSON.stringify({uid:'%s', nick:'%s', since:1}));
      window.__reqFs = 0;
      const of = Element.prototype.requestFullscreen;
      Element.prototype.requestFullscreen = function(){ window.__reqFs++; return of ? of.apply(this, arguments) : Promise.reject(); };
    }catch(e){}""" % (uid, nick))
    return ctx


def watch_errs(pg, tag, errs):
    pg.on('pageerror', lambda e: errs.append('%s pageerror: %s' % (tag, str(e)[:200])))
    pg.on('console', lambda m: errs.append('%s console: %s' % (tag, (m.text or '')[:200]))
           if m.type == 'error' and not any(x in (m.text or '') for x in ('ERR_CONNECTION', 'ERR_NAME', 'ERR_INTERNET', 'Failed to load resource')) else None)


def wait_js(pg, js, timeout=12000, arg=None):
    try:
        pg.wait_for_function(js, arg=arg, timeout=timeout)
        return True
    except Exception:
        return False


def answer_of(pg, word_id=None):
    return pg.evaluate("""(wid) => { const s = CROSSWORD_APP.state(), i = CROSSWORD_APP.info();
      const id = wid == null ? s.selected : wid;
      return { id: id, word: i.words[id].word, sel: s.selected }; }""", word_id)


def solve_sel(pg, wait=900):
    a = answer_of(pg)
    pg.locator('.cand[data-word="%s"]' % a['word']).click()
    pg.wait_for_timeout(wait)
    return a


def main():
    serve()
    local_mqtt.serve(BROKER_PORT)
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu',
                                     '--disable-software-rasterizer', '--renderer-process-limit=2'])
        ctxH = new_ctx(br, 'uCWHOST01', '석호')
        ctxG = new_ctx(br, 'uCWGST001', '친구')
        ctxW = new_ctx(br, 'uCWWAT001', '관전러')
        errs = []
        ph = ctxH.new_page(); watch_errs(ph, 'host', errs)
        pg = ctxG.new_page(); watch_errs(pg, 'guest', errs)
        pw = ctxW.new_page(); watch_errs(pw, 'watch', errs)

        # ── 1. 선택 화면의 온라인 같이풀기 영역 ──
        print('\n[1] 선택 화면 — 🌐 온라인 같이풀기')
        ph.goto(BASE + '/crossword/index.html?pans=' + NS, wait_until='load')
        ph.wait_for_timeout(900)
        ck('온라인 같이풀기 카드 표시', ph.locator('#onlineCard').is_visible())
        ck('방 만들기 · 코드 입력 · 참가 · 관전 버튼', ph.locator('#btnRoomMake').is_visible()
           and ph.locator('#inpRoomCode').is_visible() and ph.locator('#btnRoomJoin').is_visible()
           and ph.locator('#btnRoomWatch').is_visible())
        ck('스테이지 15개 그대로 표시', ph.locator('.stage-btn').count() == 15)
        code_err = ph.evaluate("() => { const e=document.getElementById('roomErr'); return e ? e.textContent : 'none'; }")
        ph.fill('#inpRoomCode', 'ZZ')
        ph.click('#btnRoomJoin'); ph.wait_for_timeout(200)
        ck('짧은 방 코드로 참가 → 안내 문구', '4자' in ph.inner_text('#roomErr'), ph.inner_text('#roomErr'))
        ph.fill('#inpRoomCode', '')

        # ── 2. 방 만들기 ──
        print('\n[2] 방 만들기 — 코드 · 공유 · 방장')
        ph.click('#btnRoomMake')
        wait_js(ph, "() => !document.getElementById('roomPanel').classList.contains('hidden')", 6000)
        ph.wait_for_timeout(700)
        code = ph.inner_text('#rpCode').strip()
        ck('4자리 방 코드 생성', len(code) == 4 and code.isalnum(), code)
        ck('방장 칩 표시(석호 · 방장)', '석호' in ph.inner_text('#rpPlayers') and '방장' in ph.inner_text('#rpPlayers'), ph.inner_text('#rpPlayers'))
        sms = ph.get_attribute('#btnRoomSms', 'href') or ''
        ck('문자 공유 링크(sms:)에 코드·참가 주소', sms.startswith('sms:') and code in sms and '%3Fr%3D' + code in sms.replace(code.lower(), code), sms[:120])
        ck('링크 복사·카톡 공유 버튼', ph.locator('#btnRoomCopy').is_visible() and ph.locator('#btnRoomKakao').is_visible())
        ck('방장 안내 — 스테이지를 누르면 같이 시작', '스테이지를 누르면' in ph.inner_text('#rpHint'), ph.inner_text('#rpHint'))
        ph.screenshot(path=SHOT + '/12-온라인-방만들기.png')

        # ── 3. 참여자 입장(?r=코드) ──
        print('\n[3] 참여자 입장 — ?r=방코드')
        pg.goto(BASE + '/crossword/index.html?pans=' + NS + '&r=' + code, wait_until='load')
        pg.wait_for_timeout(1600)
        ck('참여자 — 같은 방 코드 표시', pg.inner_text('#rpCode').strip() == code, pg.inner_text('#rpCode'))
        ck('참여자 — 방장 이름 안내', '석호' in pg.inner_text('#rpMeta') or '석호' in pg.inner_text('#rpPlayers'),
           (pg.inner_text('#rpMeta'), pg.inner_text('#rpPlayers')))
        wait_js(ph, "(c) => document.getElementById('rpPlayers').innerText.includes('친구')", 8000, code)
        ck('방장 화면 참가자 칩에 친구', '친구' in ph.inner_text('#rpPlayers'), ph.inner_text('#rpPlayers'))
        ck('참여자 — 방장이 고를 때까지 대기 안내', '방장이 스테이지를 고르면' in pg.inner_text('#rpHint'), pg.inner_text('#rpHint'))

        # ── 4. 방장이 스테이지 시작 → 동일 판·동일 보기 ──
        print('\n[4] 방장 시작 — 같은 판 · 같은 보기 순서')
        ph.locator('.stage-btn[data-stage="ancient-1"]').click()
        ok = wait_js(pg, "() => !document.getElementById('scr-play').classList.contains('hidden') && CROSSWORD_APP.state().stageId === 'ancient-1'", 8000)
        ph.wait_for_timeout(500)
        ck('방장 시작 → 두 사람 모두 1판 플레이 화면', ok and ph.evaluate("() => CROSSWORD_APP.state().stageId") == 'ancient-1',
           pg.evaluate("() => CROSSWORD_APP.state().stageId"))
        bg_h = ph.evaluate("() => getComputedStyle(document.getElementById('playBg')).backgroundImage")
        bg_g = pg.evaluate("() => getComputedStyle(document.getElementById('playBg')).backgroundImage")
        ck('온라인 같이풀기 — 방장·참여자 모두 1판 일러스트 배경(ancient-1)',
           'bg/ancient-1.webp' in bg_h and 'bg/ancient-1.webp' in bg_g, (bg_h[:80], bg_g[:80]))
        sh = ph.evaluate("() => CROSSWORD_APP.state()")
        sg = pg.evaluate("() => CROSSWORD_APP.state()")
        ck('참여자 — 같은 보기 20개·같은 순서', sh['candidates'] == sg['candidates'] and len(sg['candidates']) == 20,
           (sh['candidates'][:5], sg['candidates'][:5]))
        ck('온라인 바 — 방 코드·참가자 배지(석호 0 · 친구 0)', ph.locator('#onlineBar').is_visible()
           and code in ph.inner_text('#obCode') and '석호' in ph.inner_text('#obPlayers') and '친구' in ph.inner_text('#obPlayers'), ph.inner_text('#obPlayers'))
        ck('포털 접속 표시 — playing · 방 코드 등록', ph.evaluate("() => PortalPresence.status() === 'playing' && PortalPresence.room() === '%s'" % code)
           and pg.evaluate("() => PortalPresence.status() === 'playing' && PortalPresence.room() === '%s'" % code))
        ck('body.in-game (포털 관전 버튼 대상)', ph.evaluate("() => document.body.classList.contains('in-game')")
           and pg.evaluate("() => document.body.classList.contains('in-game')"))

        # ── 5. 참여자가 낱말 정답 → 방장 격자에 즉시 반영 + 주인 표시 ──
        print('\n[5] 실시간 공유 — 정답 · 주인 색/이름 · 점수 배지')
        pg.wait_for_timeout(300)
        a1 = solve_sel(pg, 1000)
        wait_js(ph, "(id) => CROSSWORD_APP.state().solved.includes(id)", 6000, a1['id'])
        st_h = ph.evaluate("() => CROSSWORD_APP.state()")
        ck('참여자 정답 → 방장 격자에 즉시 채워짐', a1['id'] in st_h['solved'], (a1, st_h['solved']))
        sb = st_h['solvedBy'].get(str(a1['id']), {})
        ck('방장 solvedBy — 주인 이름 "친구"·색 인덱스', sb.get('n') == '친구' and sb.get('c') == 1, sb)
        cells_read = ph.evaluate("""(id) => { const i = CROSSWORD_APP.info(), w = i.words[id];
            const el = document.querySelector('.cell[data-r="' + w.cells[0].r + '"][data-c="' + w.cells[0].c + '"]');
            return { txt: el.querySelector('.ch').textContent, owned: el.classList.contains('owned'), owm: (el.querySelector('.owm') || {}).textContent || '',
                     bg: el.style.getPropertyValue('--ownbg'), bd: el.style.getPropertyValue('--ownb') }; }""", a1['id'])
        ck('방장 격자 칸 — 글자·주인 색·이름표(친)', cells_read['txt'] == a1['word'][0] and cells_read['owned'] and cells_read['owm'] == '친' and cells_read['bg'] != '', cells_read)
        ck('방장 배지 — 친구 1 · 석호 0', '친구 1' in ph.inner_text('#obPlayers') and '석호 0' in ph.inner_text('#obPlayers'), ph.inner_text('#obPlayers'))
        ck('참여자 배지 — 친구 1', '친구 1' in pg.inner_text('#obPlayers'), pg.inner_text('#obPlayers'))
        ph.screenshot(path=SHOT + '/13-온라인-같이풀기-방장.png')

        # 방장이 다른 낱말 정답 → 참여자에게 반영
        a2 = solve_sel(ph, 1000)
        wait_js(pg, "(id) => CROSSWORD_APP.state().solved.includes(id)", 6000, a2['id'])
        ck('방장 정답 → 참여자 격자에 반영', a2['id'] in pg.evaluate("() => CROSSWORD_APP.state().solved"))
        sb2 = pg.evaluate("(id) => CROSSWORD_APP.state().solvedBy[String(id)] || null", a2['id']) or {}
        ck('참여자 solvedBy — 주인 "석호"·색 0', sb2.get('n') == '석호' and sb2.get('c') == 0, sb2)
        ck('참여자 배지 — 석호 1 · 친구 1', '석호 1' in pg.inner_text('#obPlayers') and '친구 1' in pg.inner_text('#obPlayers'), pg.inner_text('#obPlayers'))

        # ── 6. 오답 · 힌트 · 고른 낱말 동기화 ──
        print('\n[6] 오답 · 힌트 · 현재 낱말 동기화')
        curg = pg.evaluate("() => { const s=CROSSWORD_APP.state(), i=CROSSWORD_APP.info(); return {id:s.selected, word:i.words[s.selected].word, cands:s.candidates}; }")
        wrong = next(c for c in curg['cands'] if c != curg['word'])
        before_m = ph.evaluate("() => CROSSWORD_APP.state().mistakes")
        pg.locator('.cand[data-word="%s"]' % wrong).click(); pg.wait_for_timeout(900)
        wait_js(ph, "(m) => CROSSWORD_APP.state().mistakes > m", 5000, before_m)
        ck('참여자 오답 → 방장 오답 수 +1', ph.evaluate("() => CROSSWORD_APP.state().mistakes") == before_m + 1,
           ph.evaluate("() => CROSSWORD_APP.state().mistakes"))
        # 고른 낱말 동기화
        pg.evaluate("() => { const i = CROSSWORD_APP.info(), s = CROSSWORD_APP.state(); const nid = i.words.find(w => !s.solved.includes(w.id)).id; CROSSWORD_APP.select(nid); }")
        pg.wait_for_timeout(700)
        selg = pg.evaluate("() => CROSSWORD_APP.state().selected")
        gsid = pg.evaluate("() => CROSSWORD_APP.online().sid")
        ok_sel = wait_js(ph, "([sid, w]) => { const o = CROSSWORD_APP.online(); return !!(o.state && o.state.sel && o.state.sel[sid] === w); }", 4000, [gsid, selg])
        st_sel = ph.evaluate("() => { const o = CROSSWORD_APP.online(); return o.state ? o.state.sel : {}; }")
        ck('참여자가 고른 낱말 → 방장 state.sel 에 반영', ok_sel and selg in list(st_sel.values()), (selg, st_sel))
        # 힌트
        rv_h = ph.evaluate("() => CROSSWORD_APP.state().revealed.length")
        pg.locator('#btnHint').click(); pg.wait_for_timeout(900)
        wait_js(ph, "(n) => CROSSWORD_APP.state().revealed.length > n", 5000, rv_h)
        ck('참여자 힌트 → 방장 격자에도 글자 공개·힌트 수 동기화',
           ph.evaluate("() => CROSSWORD_APP.state().revealed.length") > rv_h
           and ph.evaluate("() => CROSSWORD_APP.state().hints") == pg.evaluate("() => CROSSWORD_APP.state().hints"),
           (ph.evaluate("() => CROSSWORD_APP.state()"), pg.evaluate("() => CROSSWORD_APP.state()")))
        ck('힌트 줄어든 보기(오답 후보)도 양쪽 동일', ph.evaluate("() => JSON.stringify(CROSSWORD_APP.state().candidates)") == pg.evaluate("() => JSON.stringify(CROSSWORD_APP.state().candidates)"))

        # ── 7. 관전(?watch=) ──
        print('\n[7] 👀 관전 — 읽기 전용 · 실시간 따라오기')
        pw.goto(BASE + '/crossword/index.html?pans=' + NS + '&watch=' + code, wait_until='load')
        ok = wait_js(pw, "() => CROSSWORD_APP.state().stageId === 'ancient-1' && !document.getElementById('scr-play').classList.contains('hidden')", 8000)
        pw.wait_for_timeout(800)
        ck('관전자 입장 → 1판 화면·격자 표시', ok and pw.locator('.cell.word').count() >= 8, pw.evaluate("() => CROSSWORD_APP.state()"))
        bg_w = pw.evaluate("() => getComputedStyle(document.getElementById('playBg')).backgroundImage")
        ck('관전 — 관전자 화면에도 1판 일러스트 배경(ancient-1) 적용', 'bg/ancient-1.webp' in bg_w, bg_w[:80])
        ck('관전 — body.watch · scr-play.watchmode', pw.evaluate("() => document.body.classList.contains('watch') && document.getElementById('scr-play').classList.contains('watchmode')"))
        ban = pw.inner_text('#watchBanner')
        ck('관전 바 — "석호 님 플레이 관전 중 (관전자 1명)"', '석호' in ban and '님 플레이 관전 중' in ban and '관전자' in ban, ban)
        ck('관전 [나가기] 버튼', pw.locator('#obLeave').is_visible() and '나가기' in pw.inner_text('#obLeave'))
        ck('관전 — 보기 버튼 비활성(locked 20개)', pw.locator('.cand.locked').count() == 20, pw.locator('.cand.locked').count())
        ck('관전 — 힌트 버튼 비활성', pw.evaluate("() => document.getElementById('btnHint').disabled"))
        ck('관전 — 이미 맞힌 낱말·주인 표시 그대로 보임', pw.evaluate("(id) => CROSSWORD_APP.state().solved.includes(id)", a1['id'])
           and pw.locator('.cell.owned').count() >= 2, pw.locator('.cell.owned').count())
        ck('관전 — 참가자 배지(석호·친구) 보임', '석호' in pw.inner_text('#obPlayers') and '친구' in pw.inner_text('#obPlayers'), pw.inner_text('#obPlayers'))
        ck('방장 화면 관전자 수 👀 1명', '1' in ph.inner_text('#obWatch'), ph.inner_text('#obWatch'))
        # 관전자가 보기를 눌러도 아무 일 없음
        s_before = pw.evaluate("() => CROSSWORD_APP.state()")
        pw.evaluate("() => { const b = document.querySelector('.cand:not(.locked):not(.dim):not(.used)'); if (b) b.click(); }")
        pw.wait_for_timeout(300)
        pw.evaluate("() => { const h = document.getElementById('btnHint'); h.disabled = false; h.click(); h.disabled = true; }")
        pw.wait_for_timeout(300)
        s_after = pw.evaluate("() => CROSSWORD_APP.state()")
        ck('관전자 클릭·힌트 → 점수·풀이 변화 없음(읽기 전용)',
           s_after['solved'] == s_before['solved'] and s_after['hints'] == s_before['hints'] and s_after['mistakes'] == s_before['mistakes'], (s_before['solved'], s_after['solved']))
        ck('관전자 — 390×844 가로 넘침 없음', pw.evaluate("() => document.documentElement.scrollWidth <= innerWidth + 1"),
           pw.evaluate("() => [document.documentElement.scrollWidth, innerWidth]"))
        pw.screenshot(path=SHOT + '/14-온라인-관전.png')
        # 관전자가 붙은 뒤 방장이 정답 → 관전자 격자에 반영
        a3 = solve_sel(ph, 900)
        wait_js(pw, "(id) => CROSSWORD_APP.state().solved.includes(id)", 6000, a3['id'])
        ck('관전자 — 방장 정답이 실시간으로 격자에 채워짐', a3['id'] in pw.evaluate("() => CROSSWORD_APP.state().solved"))
        ck('관전자 진행 표시 갱신', pw.inner_text('#playProg') == '%d/8' % pw.evaluate("() => CROSSWORD_APP.state().solved.length"), pw.inner_text('#playProg'))

        # ── 8. 클리어 — 기여도 순위 · 다음 스테이지 ──
        print('\n[8] 클리어 — 기여도 순위 · 방장 다음 스테이지')
        guard = 0
        while guard < 12:
            guard += 1
            s = ph.evaluate("() => CROSSWORD_APP.state()")
            if s['finished']:
                break
            solve_sel(ph, 800)
            pg.wait_for_timeout(250)
        ph.wait_for_timeout(700)
        ck('방장 화면 클리어 팝업', ph.locator('#mClear').is_visible() and ph.evaluate("() => CROSSWORD_APP.state().finished"))
        wait_js(pg, "() => CROSSWORD_APP.state().finished", 6000)
        ck('참여자 화면도 클리어 팝업', pg.locator('#mClear').is_visible() and pg.evaluate("() => CROSSWORD_APP.state().finished"))
        rk = ph.locator('#clearRank')
        ck('기여도 순위 표시 — 두 사람 이름·낱말 수', rk.is_visible() and '석호' in rk.inner_text() and '친구' in rk.inner_text()
           and rk.inner_text().count('낱말') == 2, rk.inner_text())
        ck('순위 낱말 수 합 = 8', ph.evaluate("() => CROSSWORD_APP.ranking().reduce((a,p)=>a+p.count,0)") == 8, ph.evaluate("() => CROSSWORD_APP.ranking()"))
        ck('클리어 팝업 — 역사 해설 그대로', ph.locator('#clearSummary').inner_text().strip() != '' and '오답' in ph.locator('#clearStats').inner_text())
        ck('방장 — 다음 스테이지 버튼 활성', (not ph.locator('#btnNextStage').is_disabled()) and '다음 스테이지' in ph.inner_text('#btnNextStage'), ph.inner_text('#btnNextStage'))
        ck('참여자 — 방장 대기(다음 스테이지 버튼 비활성)', pg.locator('#btnNextStage').is_disabled() and '방장' in pg.inner_text('#btnNextStage'), pg.inner_text('#btnNextStage'))
        ph.screenshot(path=SHOT + '/15-온라인-클리어-순위.png')
        next_id = ph.locator('#btnNextStage').get_attribute('data-next')
        ph.locator('#btnNextStage').click()
        ok = wait_js(pg, "(nid) => CROSSWORD_APP.state().stageId === nid && !CROSSWORD_APP.state().finished", 7000, next_id)
        ph.wait_for_timeout(500)
        ck('방장 다음 스테이지 → 방 전체가 다음 판으로 이동', ok and ph.evaluate("() => CROSSWORD_APP.state().stageId") == next_id
           and not ph.locator('#mClear').is_visible(), (next_id, pg.evaluate("() => CROSSWORD_APP.state()")))
        wait_js(pw, "(nid) => CROSSWORD_APP.state().stageId === nid", 6000, next_id)
        ck('관전자도 다음 판으로 따라감', pw.evaluate("() => CROSSWORD_APP.state().stageId") == next_id
           and pw.evaluate("() => CROSSWORD_APP.state().solved.length") == 0)
        ck('새 판 — 보기 다시 20개·진행 0/8', pg.locator('.cand').count() == 20 and ph.inner_text('#playProg') == '0/8')

        # ── 9. 포털 [👀 관전] 버튼 · 대전 신청 주소(host=1) ──
        print('\n[9] 포털 [👀 관전] 버튼 · 방장 입장 주소(?r=&host=1)')
        ctxP = new_ctx(br, 'uCWPOR01', '포털러')
        pp = ctxP.new_page(); watch_errs(pp, 'portal', errs)
        pp.goto(BASE + '/index.html?pans=' + NS, wait_until='load')
        wait_js(pp, "(c) => !!document.querySelector('.gzwatch[data-gz-code=\"' + c + '\"]')", 12000, code)
        wbtn = pp.locator('.gzwatch[data-gz-code="%s"]' % code)
        ck('포털에 [👀 관전] 버튼 (한판 한국사 낱말퍼즐)', wbtn.count() >= 1 and '관전' in wbtn.first.inner_text(), wbtn.count())
        if wbtn.count():
            wbtn.first.click()
            try:
                pp.wait_for_url('**/crossword/index.html?watch=' + code + '*', timeout=7000)
            except Exception:
                pass
            pp.wait_for_timeout(900)
            ck('포털 [👀 관전] 클릭 → /crossword/index.html?watch=코드', ('/crossword/index.html' in pp.url) and ('watch=' + code in pp.url), pp.url)
            pp.close()
        ctxP.close()

        # 같은 방 코드로 새 방장 입장(포털 대전 신청 enterUrl: ?r=코드&host=1)
        ctxH2 = new_ctx(br, 'uCWHST02', '방장2')
        ctxG2 = new_ctx(br, 'uCWGST02', '손님2')
        ph2 = ctxH2.new_page(); watch_errs(ph2, 'host2', errs)
        pg2 = ctxG2.new_page(); watch_errs(pg2, 'guest2', errs)
        ph2.goto(BASE + '/crossword/index.html?pans=' + NS + '&r=' + code + '&host=1&name=' + '%EC%84%9D%ED%98%B8', wait_until='load')
        ph2.wait_for_timeout(1400)
        ck('?r=코드&host=1 → 그 코드의 방장으로 입장', ph2.inner_text('#rpCode').strip() == code and '방장' in ph2.inner_text('#rpMeta'), ph2.inner_text('#rpMeta'))
        pg2.goto(BASE + '/crossword/index.html?pans=' + NS + '&r=' + code + '&name=' + '%EC%86%90%EB%8B%98', wait_until='load')
        pg2.wait_for_timeout(1800)
        ck('초대받은 사람 ?r=코드 → 같은 방 참가', '손님' in ph2.inner_text('#rpPlayers') or '손님' in pg2.inner_text('#rpPlayers'), (ph2.inner_text('#rpPlayers'), pg2.inner_text('#rpPlayers')))
        # 방 나가기
        ph2.click('#btnRoomLeave'); ph2.wait_for_timeout(500)
        ck('방 나가기 → 온라인 카드 복귀·방 패널 숨김', ph2.locator('#onlineCard').is_visible() and not ph2.locator('#roomPanel').is_visible())
        ph2.close(); pg2.close(); ctxH2.close(); ctxG2.close()

        # ── 10. 관전 나가기 ──
        pw.click('#obLeave'); pw.wait_for_timeout(600)
        ck('관전 [나가기] → 선택 화면 복귀', pw.locator('#scr-select').is_visible() and pw.locator('#onlineCard').is_visible()
           and not pw.evaluate("() => document.body.classList.contains('watch')"))

        # ── 11. 오류 ──
        print('\n[10] 오류 확인')
        ck('requestFullscreen() 호출 0회', ph.evaluate("() => window.__reqFs || 0") == 0 and pg.evaluate("() => window.__reqFs || 0") == 0 and pw.evaluate("() => window.__reqFs || 0") == 0)
        ck('페이지 오류 0건', not [e for e in errs if 'pageerror' in e], [e for e in errs if 'pageerror' in e][:3])
        ck('콘솔 오류 0건', not [e for e in errs if 'console' in e], [e for e in errs if 'console' in e][:3])
        br.close()

    bad = [c for c in CHECKS if not c[1]]
    print('\n%s — %d/%d 통과' % ('전체 통과' if not bad else '실패: ' + ' | '.join(c[0] for c in bad), len(CHECKS) - len(bad), len(CHECKS)))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
