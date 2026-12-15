#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 장기·오목·맞고·7포커 — 👀 관전 모드 E2E 검증.

  python3 work/gh_games/_tests/test_spectate.py

검사 항목(게임마다)
  · 대국 중 방에 제3의 브라우저(관전자)가 ?watch=방코드 로 들어간다
  · 관전자는 방장이 뿌리는 상태만 받아 판이 따라온다
  · 관전자 화면은 읽기 전용 — 착수·베팅·무르기·기권 버튼이 없고 눌러도 아무 일이 없다
  · 상단(하단) 👀 관전 중 (관전자 N명) 배지와 [나가기]
  · 맞고·7포커는 양쪽 히든패가 뒷면(장수)으로만 보인다 — 앞면 카드 수로 확인
  · 관전자가 붙어 있어도 대국자 쪽 수 전달·타이머가 늦어지지 않는다
  · 390×844 레이아웃(가로 스크롤 없음) · 콘솔/페이지 오류 0
  · 포털 카드의 [👀 관전] 버튼 → 해당 게임 ?watch= 로 이동

시험은 로컬 브로커(_tests/local_mqtt.py)와 ?test=bc 를 쓰고, 접속 표시는 ?pans= 로
이름공간을 갈라 실제 사용자 채널을 건드리지 않는다.
"""
import os, sys, threading, http.server, socketserver, functools

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
sys.path.insert(0, '/workspace/work/gh_games/_tests')
from playwright.sync_api import sync_playwright
import local_mqtt

# 이 환경은 프로세스(스레드) 상한 256 — 스레드 한 개의 스택을 줄여 여유를 만든다
try:
    threading.stack_size(512 * 1024)
except Exception:
    pass

GH = '/workspace/work/gh_games'
PORT = 8891
BROKER_PORT = 8892
BASE = 'http://127.0.0.1:%d' % PORT
NS = 'spec'
SHOT = '/workspace/documents/한판-관전-확인'
os.makedirs(SHOT, exist_ok=True)

CHECKS = []


def mark(name, ok, extra=''):
    CHECKS.append((name, bool(ok), extra))
    print(('  OK   ' if ok else '  FAIL ') + name + (('  << ' + str(extra)[:240]) if (extra and not ok) else ''), flush=True)


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class S(socketserver.TCPServer):
    allow_reuse_address = True
    # 이 환경은 프로세스(스레드) 상한 256 이라, 정적 파일 서버는 한 줄로 처리한다
    # (SimpleHTTPRequestHandler 는 HTTP/1.0 이라 응답 뒤 연결을 닫는다)


def serve():
    httpd = S(('127.0.0.1', PORT), functools.partial(H, directory=GH))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()


with open(os.path.join(GH, 'portal_presence.js'), encoding='utf-8') as f:
    _src = f.read()
PATCHED_JS = _src.replace(
    "var BROKERS = [\n    { name: 'TBMQ', url: 'wss://demo.tbmq.io/mqtt', user: 'demo' },\n"
    "    { name: 'EMQX', url: 'wss://broker.emqx.io:8084/mqtt' },\n"
    "    { name: 'HiveMQ', url: 'wss://broker.hivemq.com:8884/mqtt' },\n"
    "    { name: 'Mosquitto', url: 'wss://test.mosquitto.org:8081/mqtt' }\n  ];",
    "var BROKERS = [{ name: 'LOCAL', url: 'ws://127.0.0.1:%d/mqtt' }];" % BROKER_PORT)
assert 'LOCAL' in PATCHED_JS, 'portal_presence BROKERS 패치 실패'

ADULT = ("localStorage.setItem('gamezone.admin.perm.v1', JSON.stringify({at:Date.now()+1e9,"
         "map:{'관전러':{nick:'관전러',adult:1,img:1,at:Date.now()},'방장':{nick:'방장',adult:1,at:Date.now()},"
         "'손님':{nick:'손님',adult:1,at:Date.now()},'포털러':{nick:'포털러',adult:1,at:Date.now()}}}));")


def profile(pg, uid, nick):
    pg.add_init_script(ADULT + "localStorage.setItem('gamezone.profile.v1', JSON.stringify({uid:'%s',nick:'%s',since:1}));"
                       % (uid, nick))


def no_hscroll(pg):
    return pg.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1")


def err0(errs, tag):
    mark(tag + ' — 콘솔·페이지 오류 0건', len(errs) == 0, errs[:3])


def main():
    serve()
    local_mqtt.serve(BROKER_PORT)
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu',
                                     '--disable-software-rasterizer', '--renderer-process-limit=2'])
        ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        ctx.route('**/portal_presence.js', lambda route: route.fulfill(
            status=200, content_type='application/javascript; charset=utf-8', body=PATCHED_JS))

        def newpages(tag):
            pages = [ctx.new_page() for _ in range(3)]
            errs = []
            for i, pg in enumerate(pages):
                pg.on('pageerror', lambda e, t=tag, i=i: errs.append('%s%d:%s' % (t, i, str(e)[:160])))
            profile(pages[0], 'uHOST0001', '방장')
            profile(pages[1], 'uGUEST001', '손님')
            profile(pages[2], 'uWATCH001', '관전러')
            return pages, errs

        # ══════════════════════════════════════════════════════════
        # 1. 한판 장기
        # ══════════════════════════════════════════════════════════
        print('== 한판 장기 — 관전 ==', flush=True)
        (pa, pb, pc), errs = newpages('janggi')
        pa.goto(BASE + '/janggi/index.html?pans=' + NS + '&test=bc', wait_until='load')
        pa.wait_for_timeout(700)
        pa.click('#btnOnline'); pa.wait_for_timeout(220)
        pa.click('#btnMake'); pa.wait_for_timeout(320)
        pa.wait_for_function("() => { const m = document.getElementById('mSc'); return !!m && !m.classList.contains('hidden'); }", timeout=10000)
        pa.evaluate("() => document.getElementById('btnScOk').click()")
        pa.wait_for_timeout(800)
        code = pa.inner_text('#lobbyCode').strip()
        mark('장기 — 방 코드 생성', len(code) == 4, code)
        pb.goto(BASE + '/janggi/index.html?pans=' + NS + '&test=bc&r=' + code, wait_until='load')
        pb.wait_for_function("() => { const m = document.getElementById('mSc'); return !!m && !m.classList.contains('hidden'); }", timeout=10000)
        pb.wait_for_timeout(200)
        pb.evaluate("() => document.getElementById('btnScOk').click()")
        pb.wait_for_timeout(1800)
        mark('장기 — 두 사람 대국 시작',
             pa.evaluate("() => window.JANGGI_TEST.app().screen") == 'scr-game'
             and pb.evaluate("() => window.JANGGI_TEST.app().screen") == 'scr-game')

        # 방장 첫 수
        pa.evaluate('() => window.JANGGI_TEST.move(4,3,4,4)')
        pb.wait_for_timeout(1200)
        mark('장기 — 관전 전 손님 수 수신', pb.evaluate('() => window.JANGGI_TEST.app().mv') == 1)

        pc.goto(BASE + '/janggi/index.html?pans=' + NS + '&test=bc&watch=' + code, wait_until='load')
        pc.wait_for_timeout(2600)
        w = pc.evaluate('() => window.JANGGI_TEST.watch()')
        mark('장기 — 관전자 입장(?watch=) · 대국 화면', w['on'] and w['role'] == 'watch' and w['code'] == code, w)
        mark('장기 — 관전 배지(관전자 N명)와 [나가기]', w['bar'] and '관전자' in w['barText'], w['barText'])
        mark('장기 — 조작 버튼 감춤(한수쉼·기권·무르기·놓아보기)', w['ctrl'] == 'none', w['ctrl'])
        mark('장기 — 착수 불가(읽기 전용)', w['canMove'] is False)
        mark('장기 — 방장·손님 이름이 관전 화면에 보인다',
             w['names']['1'] == '방장' and w['names']['2'] == '손님', w['names'])

        pb.evaluate('() => window.JANGGI_TEST.move(4,6,4,5)')
        pc.wait_for_timeout(2000)
        w = pc.evaluate('() => window.JANGGI_TEST.watch()')
        mv_w = pc.evaluate('() => window.JANGGI_TEST.app().mv')
        mv_g = pb.evaluate('() => window.JANGGI_TEST.app().mv')
        mark('장기 — 관전자 판이 대국과 동기화(방장·손님 수 2수)',
             mv_w == 2 and mv_g == 2 and mv_w == mv_g, (mv_w, mv_g))
        mark('장기 — 관전자 차례 표시가 바뀐다', w['chip'] in ('초 차례', '한 차례') or '관전' in w['chip'], w['chip'])
        # 관전자가 판을 눌러도 아무 일도 없다
        c1 = pc.evaluate('() => window.JANGGI_TEST.cellXY(3,6)')
        pc.mouse.click(c1['x'], c1['y']); pc.wait_for_timeout(350)
        mark('장기 — 관전자가 판을 눌러도 선택·착수 없음',
             pc.evaluate('() => window.JANGGI_TEST.app().sel') == -1
             and pc.evaluate('() => window.JANGGI_TEST.app().mv') == 2)
        mark('장기 — 390×844 레이아웃(가로 스크롤 없음)', no_hscroll(pc))
        # 대국자 지연 없음 — 시계가 계속 흐르고 손님이 늦지 않는다
        t1 = pa.evaluate('() => window.JANGGI_TEST.app().clock[1].ms')
        pa.wait_for_timeout(1100)
        t2 = pa.evaluate('() => window.JANGGI_TEST.app().clock[1].ms')
        mark('장기 — 관전자가 붙어도 대국자 시계가 정상 진행', t1 - t2 >= 700, t1 - t2)
        hb = pa.evaluate("""() => { const w = document.getElementById('watchBar');
            return { hidden: w.classList.contains('hidden'), txt: document.getElementById('watchN').textContent }; }""")
        mark('장기 — 대국자 화면에도 관전자 수가 보인다', (not hb['hidden']) and '1' in hb['txt'], hb)
        pc.screenshot(path=os.path.join(SHOT, '01-장기-관전.png'))
        err0(errs, '장기')
        for pg in (pa, pb, pc):
            pg.close()

        # ══════════════════════════════════════════════════════════
        # 2. 한판 오목
        # ══════════════════════════════════════════════════════════
        print('== 한판 오목 — 관전 ==', flush=True)
        (pa, pb, pc), errs = newpages('omok')
        pa.goto(BASE + '/omok/index.html?pans=' + NS + '&test=bc', wait_until='load')
        pa.wait_for_timeout(600)
        pa.click('#btnStart'); pa.wait_for_timeout(260)
        pa.click('#modeSeg button[data-mode="online"]'); pa.wait_for_timeout(180)
        pa.click('#btnGo'); pa.wait_for_timeout(900)
        code = pa.inner_text('#lobbyCode').strip()
        mark('오목 — 방 코드 생성', len(code) == 4, code)
        pb.goto(BASE + '/omok/index.html?pans=' + NS + '&test=bc&r=' + code + '&name=' + '%EC%86%90%EB%8B%98', wait_until='load')
        pb.wait_for_timeout(2200)
        mark('오목 — 두 사람 대국 시작',
             pa.evaluate('() => window.OMOK_TEST.app().screen') == 'scr-game'
             and pb.evaluate('() => window.OMOK_TEST.app().screen') == 'scr-game')
        pa.evaluate('() => window.OMOK_TEST.play(11, 11)')
        pa.wait_for_timeout(1200)
        pc.goto(BASE + '/omok/index.html?pans=' + NS + '&test=bc&watch=' + code, wait_until='load')
        pc.wait_for_timeout(2500)
        w = pc.evaluate('() => window.OMOK_TEST.watch()')
        mark('오목 — 관전자 입장 · 대국 화면', w['on'] and w['role'] == 'watch'
             and pc.evaluate('() => window.OMOK_TEST.app().screen') == 'scr-game', w)
        mark('오목 — 하단 조작줄(무르기·메뉴·기권) 감춤', w['bottb'] == 'none', w['bottb'])
        mark('오목 — 착수 불가(읽기 전용)', w['canWrite'] is False)
        mark('오목 — 관전 배지 표시', w['bar'] and '관전자' in w['barText'], w['barText'])
        mark('오목 — 기보가 관전 화면에 보인다', w['moveList'] >= 1, w['moveList'])
        mark('오목 — 관전자 화면에 두 사람 이름', w['names']['me'] and w['names']['op'], w['names'])
        pb.evaluate('() => window.OMOK_TEST.play(10, 10)')
        pc.wait_for_timeout(1800)
        mv_w = pc.evaluate('() => window.OMOK_TEST.app().mv')
        mv_a = pa.evaluate('() => window.OMOK_TEST.app().mv')
        mark('오목 — 관전자 판이 대국과 동기화(수 2)', mv_w == 2 and mv_a == 2, (mv_w, mv_a))
        c1 = pc.evaluate('() => window.OMOK_TEST.cellXY(14, 14)')
        pc.mouse.click(c1['x'], c1['y']); pc.wait_for_timeout(350)
        mark('오목 — 관전자가 눌러도 확대·착수 없음',
             pc.evaluate('() => window.OMOK_TEST.app().mv') == 2 and pc.evaluate('() => window.OMOK_TEST.app().focus') is False)
        mark('오목 — 390×844 레이아웃(가로 스크롤 없음)', no_hscroll(pc))
        pa.evaluate('() => window.OMOK_TEST.setTime(30)')  # 타이머 갱신 경로 확인
        pc.wait_for_timeout(1200)
        mark('오목 — 관전자 타이머 표시', '⏱' in (pc.evaluate("() => document.getElementById('timerPill').textContent") or ''))
        pc.screenshot(path=os.path.join(SHOT, '02-오목-관전.png'))
        err0(errs, '오목')
        for pg in (pa, pb, pc):
            pg.close()

        # ══════════════════════════════════════════════════════════
        # 3. 한판 맞고 — 양쪽 손패 가림
        # ══════════════════════════════════════════════════════════
        print('== 한판 맞고 — 관전(손패 가림) ==', flush=True)
        (pa, pb, pc), errs = newpages('matgo')
        pa.goto(BASE + '/matgo/index.html?pans=' + NS + '&test=bc', wait_until='load')
        pa.wait_for_timeout(900)
        pa.evaluate("() => HP.online.openLobby()")
        pa.wait_for_timeout(250)
        pa.click('#btnCreateRoom'); pa.wait_for_timeout(700)
        code = pa.inner_text('#roomCode').strip()
        mark('맞고 — 방 코드 생성', len(code) == 4, code)
        pb.goto(BASE + '/matgo/index.html?pans=' + NS + '&test=bc&r=' + code, wait_until='load')
        pb.wait_for_timeout(2600)
        mark('맞고 — 두 사람 대국 시작',
             pa.evaluate('() => !!HP.APP.S') and pb.evaluate('() => !!HP.APP.S'))
        pc.goto(BASE + '/matgo/index.html?pans=' + NS + '&test=bc&watch=' + code, wait_until='load')
        pc.wait_for_timeout(3000)
        w = pc.evaluate('() => HP.online.__t.watch()')
        mark('맞고 — 관전자 입장 · 테이블 화면', w['on'] and w['role'] == 'watch' and w['screen'] == 'table', w)
        mark('맞고 — 관전 배지 표시', w['bar'] and '관전자' in w['barText'], w['barText'])
        st = w['st'] or {}
        mark('맞고 — 내(아래) 손패는 감춘다', st.get('myHand') == 0 and st.get('handRows') == 0, st)
        mark('맞고 — 상대(위) 손패는 장수만(뒷면)', st.get('oppHand', 0) == 10, st.get('oppHand'))
        mark('맞고 — 바닥패가 보인다', st.get('floor', 0) >= 8, st.get('floor'))
        mark('맞고 — 양쪽 점수(먹은 패) 줄이 보인다',
             pc.evaluate("() => document.querySelectorAll('#myTaken .scorePill, #oppTaken .scorePill').length") == 2)
        mark('맞고 — 조작줄(내 손패·버튼) 감춤',
             pc.evaluate("() => getComputedStyle(document.querySelector('#table .handWrap')).display") == 'none')
        # 방장이 패를 내면 관전자 판이 따라온다
        tn0 = st.get('turnNo', 0)
        n0 = pa.evaluate("() => document.querySelectorAll('#hand .card').length")
        for attempt in range(3):
            if n0:
                pa.evaluate("() => { const c = document.querySelector('#hand .card'); if (c) c.click(); }")
            try:
                pc.wait_for_function("(t) => { const w = HP.online.__t.watch(); return !!(w.st && w.st.turnNo > t); }",
                                     arg=tn0, timeout=5000)
                break
            except Exception:
                pa.wait_for_timeout(600)
        w2 = pc.evaluate('() => HP.online.__t.watch().st')
        mark('맞고 — 관전자 판이 수와 함께 갱신', w2 and w2.get('turnNo', 0) == tn0 + 1, (tn0, (w2 or {}).get('turnNo')))
        mark('맞고 — 갱신 뒤에도 양쪽 손패는 뒷면',
             w2.get('myHand') == 0 and w2.get('oppHand', 0) == 9, w2)
        mark('맞고 — 390×844 레이아웃(가로 스크롤 없음)', no_hscroll(pc))
        pc.screenshot(path=os.path.join(SHOT, '03-맞고-관전-손패가림.png'))
        err0(errs, '맞고')
        for pg in (pa, pb, pc):
            pg.close()

        # ══════════════════════════════════════════════════════════
        # 4. 한판 7포커 — 히든카드 가림
        # ══════════════════════════════════════════════════════════
        print('== 한판 7포커 — 관전(히든카드 가림) ==', flush=True)
        (pa, pb, pc), errs = newpages('poker7')
        pa.goto(BASE + '/poker7/index.html?pans=' + NS + '&test=bc', wait_until='load')
        pa.wait_for_timeout(1100)
        pa.evaluate("() => P7.online.openLobby('create')")
        pa.wait_for_timeout(300)
        pa.evaluate("() => P7.online.createRoom('', 2)")
        pa.wait_for_timeout(1100)
        code = pa.inner_text('#roomCode').strip()
        mark('7포커 — 방 코드 생성', len(code) == 4, code)
        pb.goto(BASE + '/poker7/index.html?pans=' + NS + '&test=bc&r=' + code, wait_until='load')
        pb.wait_for_timeout(2800)
        mark('7포커 — 두 사람 입장', pa.evaluate('() => P7.online.seats.length') == 2
             and pb.evaluate('() => P7.online.role') == 'guest')
        pa.evaluate("() => document.getElementById('btnGameStart').click()")
        pa.wait_for_timeout(2600)
        mark('7포커 — 판 시작', pa.evaluate('() => !!P7.online.h') and pb.evaluate('() => !!P7.online.h'))
        pc.goto(BASE + '/poker7/index.html?pans=' + NS + '&test=bc&watch=' + code, wait_until='load')
        pc.wait_for_timeout(3000)
        w = pc.evaluate('() => P7.online.__t.watch()')
        mark('7포커 — 관전자 입장 · 관전 화면', w['on'] and w['role'] == 'watch' and w['screen'] == 'scrWatch', w)
        mark('7포커 — 관전 배지 표시', w['bar'] and '관전자' in w['barText'], w['barText'])
        mark('7포커 — 좌석 2명이 보인다', w['seats'] == 2, w['seats'])
        mark('7포커 — 히든카드는 뒷면만(앞면 0장)', w['faces'] == 0 and w['backs'] == 8, (w['faces'], w['backs']))
        mark('7포커 — 팟이 보인다', w['pot'] not in ('', '0'), w['pot'])
        mark('7포커 — 라운드 표시', w['round'] == '초이스', w['round'])
        # 초이스 → 베팅으로 넘어가며 오픈 패가 드러나는지
        for pg in (pa, pb):
            pg.evaluate("() => { const a = document.getElementById('btnAuto'); if (a) a.click(); const c = document.getElementById('btnConfirm'); if (c) c.click(); }")
        pa.wait_for_timeout(1400)
        for pg in (pa, pb):
            pg.evaluate("() => { const a = document.getElementById('btnAuto'); if (a) a.click(); const c = document.getElementById('btnConfirm'); if (c) c.click(); }")
        pa.wait_for_timeout(2200)
        w2 = pc.evaluate('() => P7.online.__t.watch()')
        mark('7포커 — 초이스 뒤 라운드가 바뀐다', w2['round'] != '초이스', w2['round'])
        mark('7포커 — 오픈 패(구)가 앞면으로 보인다', w2['faces'] >= 2, (w2['faces'], w2['backs']))
        mark('7포커 — 390×844 레이아웃(가로 스크롤 없음)', no_hscroll(pc))
        pc.screenshot(path=os.path.join(SHOT, '04-7포커-관전-히든가림.png'))
        err0(errs, '7포커')
        for pg in (pa, pb, pc):
            pg.close()

        # ══════════════════════════════════════════════════════════
        # 5. 포털 — [👀 관전] 버튼
        # ══════════════════════════════════════════════════════════
        print('== 게임 포털 — [👀 관전] 버튼 ==', flush=True)
        br.close()
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'])
        ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        ctx.route('**/portal_presence.js', lambda route: route.fulfill(
            status=200, content_type='application/javascript; charset=utf-8', body=PATCHED_JS))
        pp = ctx.new_page(); pa = ctx.new_page(); pb = ctx.new_page()
        errs = []
        for tag, pg in (('portal', pp), ('host', pa), ('guest', pb)):
            pg.on('pageerror', lambda e, t=tag: errs.append(t + ':' + str(e)[:160]))
        profile(pp, 'uPORTAL01', '포털러')
        profile(pa, 'uHOST0001', '방장')
        profile(pb, 'uGUEST001', '손님')
        pp.goto(BASE + '/index.html?pans=' + NS, wait_until='load')
        pp.wait_for_timeout(1800)
        pa.goto(BASE + '/omok/index.html?pans=' + NS + '&test=bc', wait_until='load')
        pa.wait_for_timeout(600)
        pa.click('#btnStart'); pa.wait_for_timeout(250)
        pa.click('#modeSeg button[data-mode="online"]'); pa.wait_for_timeout(160)
        pa.click('#btnGo'); pa.wait_for_timeout(800)
        code = pa.inner_text('#lobbyCode').strip()
        pb.goto(BASE + '/omok/index.html?pans=' + NS + '&test=bc&r=' + code + '&name=' + '%EC%86%90%EB%8B%98', wait_until='load')
        pb.wait_for_timeout(2200)
        pa.bring_to_front(); pa.wait_for_timeout(200)
        pa.evaluate('() => PortalPresence.refresh()')
        pa.wait_for_timeout(500)
        pp.bring_to_front(); pp.wait_for_timeout(1800)
        peers = pp.evaluate('() => PortalPresence.peers().map(p => [p.nick, p.loc, p.st, p.code])')
        mark('포털 — 오목 대전 중인 방이 코드와 함께 보인다',
             any(x[1] == 'omok' and x[2] == 'playing' and x[3] == code for x in peers), peers)
        nbtn = pp.evaluate('() => document.querySelectorAll("[data-gz-watch]").length')
        mark('포털 — [👀 관전] 버튼이 카드에 붙는다', nbtn >= 1, nbtn)
        box = pp.evaluate('() => { const b = document.querySelector("[data-gz-who=omok]"); return b ? b.innerHTML : ""; }')
        mark('포털 — 대전 중 표시 옆에 관전 버튼', '⚔️ 대전 중' in box and 'data-gz-watch' in box, box[:200])
        pp.screenshot(path=os.path.join(SHOT, '05-포털-관전버튼.png'))
        pp.click('[data-gz-watch]')
        pp.wait_for_timeout(2600)
        mark('포털 — 관전 버튼이 게임 ?watch= 로 이동',
             ('watch=' + code) in pp.url and pp.evaluate("() => window.OMOK_TEST ? window.OMOK_TEST.app().role : ''") == 'watch', pp.url)
        mark('포털 경로 — 390×844 레이아웃(가로 스크롤 없음)', no_hscroll(pp))
        err0(errs, '포털')
        for pg in (pp, pa, pb):
            pg.close()
        br.close()

    fails = [c for c in CHECKS if not c[1]]
    print('\n총 %d건 — 통과 %d, 실패 %d' % (len(CHECKS), len(CHECKS) - len(fails), len(fails)), flush=True)
    for n, _, e in fails:
        print('  FAIL ' + n + '  ' + str(e)[:200])
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
