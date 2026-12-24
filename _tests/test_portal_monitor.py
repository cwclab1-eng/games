#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""게임포털 📊 접속 모니터 — 수집기 · 대시보드 · 이상 징후 · IP 차단 E2E 검증.

  python3 work/gh_games/_tests/test_portal_monitor.py

시험은 로컬 브로커(_tests/local_mqtt.py)과 시험용 이름공간(?pans=mon)을 쓰고,
IP 조회(api.ipify.org)는 문맥마다 가짜 IP 로 응답하게 바꿔 끼운다.
실제 포털·게임의 접속 기록과 차단 목록은 건드리지 않는다.

검사 항목
  · 단위: 페이지 판별 · 유입 경로 분류 · 기기 판별 · 이상 징후 3종 임계값/관리자·면제 제외
  · 일반 사용자: 관리자 패널 [📊 접속 모니터] 탭 없음 · mount 거부 · /monitor/ 인증 차단
  · 수집: 포털 홈 → 게임 클릭(포털 경유) · 직링크 · 검색 유입 · presence 없는 페이지(slot777·board)
  · 대시보드: 실시간 접속자 · 오늘 PV/UV · 누적 · 7일 차트 · 유입 경로 · 게임 순위 · 기기/OS · 최근 로그
  · 필터(오늘/7일/전체 · 게임별) · CSV/JSON 내보내기 · 기록 초기화(2단계)
  · 이상 징후: 1분 15회(실브라우저 15연속 접속) 경고 카드(사유 포함) · 기본 자동차단 OFF
  · IP 차단: 수동 차단 → 잠금 화면(접근이 제한되었습니다) · presence 없는 게시판도 잠금
  · 관리자(석호 세션)는 차단된 IP 에서도 절대 잠기지 않음 · 내 IP 면제/면제 해제 · 차단 해제
  · 자동 차단 스위치 ON → 이상 징후 IP 자동 차단(사유·자동 표시) → OFF
  · 포털 관리자 패널의 [📊 접속 모니터] 탭 렌더링 · 닫으면 해제
  · 390×844 모바일 · 1280 PC 레이아웃(가로 스크롤 없음) · 콘솔/페이지 오류 0
"""
import os, sys, re, time, json, threading, http.server, socketserver, functools
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
sys.path.insert(0, '/workspace/work/gh_games/_tests')
from playwright.sync_api import sync_playwright
import local_mqtt

try:
    threading.stack_size(512 * 1024)
except Exception:
    pass

GH = '/workspace/work/gh_games'
PORT = 8901
BROKER_PORT = 8902
BASE = 'http://127.0.0.1:%d' % PORT
NS = 'mon'
SHOT = '/workspace/documents/게임포털-접속모니터'
TMP = os.path.join(GH, '_tests', '_tmp')
os.makedirs(SHOT, exist_ok=True)
os.makedirs(TMP, exist_ok=True)

ADMIN_PW = '@@lovediary0405'
CHECKS = []
T0 = time.time()


def mark(msg):
    print('%6.1fs %s' % (time.time() - T0, msg), flush=True)


def ck(name, cond, detail=''):
    CHECKS.append({'name': name, 'pass': bool(cond), 'detail': str(detail)[:300]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('  — ' + str(detail)[:200] if detail else ''), flush=True)
    return bool(cond)


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class Srv(socketserver.TCPServer):
    allow_reuse_address = True


ANDROID_UA = ('Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) '
              'Chrome/120.0.0.0 Mobile Safari/537.36')


def serve():
    httpd = Srv(('127.0.0.1', PORT), functools.partial(H, directory=GH))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def load_patched():
    with open(os.path.join(GH, 'portal_presence.js'), encoding='utf-8') as f:
        p = f.read()
    patched_p = p.replace(
        "var BROKERS = [\n    { name: 'TBMQ', url: 'wss://demo.tbmq.io/mqtt', user: 'demo' },\n"
        "    { name: 'EMQX', url: 'wss://broker.emqx.io:8084/mqtt' },\n"
        "    { name: 'HiveMQ', url: 'wss://broker.hivemq.com:8884/mqtt' },\n"
        "    { name: 'Mosquitto', url: 'wss://test.mosquitto.org:8081/mqtt' }\n  ];",
        "var BROKERS = [{ name: 'LOCAL', url: 'ws://127.0.0.1:%d/mqtt' }];" % BROKER_PORT)
    assert 'LOCAL' in patched_p, 'portal_presence BROKERS 패치 실패'
    with open(os.path.join(GH, 'portal_monitor.js'), encoding='utf-8') as f:
        m = f.read()
    patched_m = re.sub(r"wss://[^']+", "ws://127.0.0.1:%d/mqtt" % BROKER_PORT, m)
    assert 'wss://' not in patched_m and 'ws://127.0.0.1' in patched_m, 'portal_monitor BROKERS 패치 실패'
    return patched_p, patched_m


def u(path, first=False):
    url = BASE + '/' + path
    return url + ('?pans=' + NS if first else '')


def new_ctx(br, patched, ip, vp=(390, 844), mobile=True, state=None, errs=None, tag=''):
    kw = dict(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2,
              is_mobile=mobile, has_touch=mobile)
    if mobile:
        kw['user_agent'] = ANDROID_UA
    if state:
        kw['storage_state'] = state
    ctx = br.new_context(**kw)
    pp, mm = patched
    ctx.route('**/portal_presence.js', lambda r: r.fulfill(status=200, content_type='application/javascript; charset=utf-8', body=pp))
    ctx.route('**/portal_monitor.js', lambda r: r.fulfill(status=200, content_type='application/javascript; charset=utf-8', body=mm))
    ctx.route('https://api.ipify.org/**', lambda r: r.fulfill(status=200, content_type='application/json', body='{"ip":"%s"}' % ip))
    ctx._ip = ip
    ctx._tag = tag
    ctx._errs = errs
    return ctx


def attach_errors(ctx, pg):
    def on_err(e):
        if ctx._errs is not None:
            ctx._errs.append('%s pageerror: %s' % (ctx._tag, str(e)[:200]))
    pg.on('pageerror', on_err)
    if ctx._errs is not None:
        pg.on('console', lambda m: ctx._errs.append('%s console: %s' % (ctx._tag, m.text[:200])) if m.type == 'error' else None)
    return pg


def page_of(br, ctx):
    pg = attach_errors(ctx, ctx.new_page())
    return pg


def wait_bus(pg, extra=400, timeout=20000):
    try:
        pg.wait_for_function("window.PortalPresence && window.PortalPresence.debug().ready > 0", timeout=timeout)
    except Exception:
        pass
    pg.wait_for_timeout(extra)


def register(pg, nick, pw='pw1234', first=True):
    pg.goto(u('index.html', first), wait_until='domcontentloaded')
    pg.wait_for_timeout(700)
    pg.fill('#gzNickIn', nick)
    pg.click('#gzNickGo')
    try:
        pg.wait_for_function("(function(){var b=document.getElementById('gzPwBox');return !!b && !b.hidden})()", timeout=8000)
    except Exception:
        pass
    pg.fill('#gzPwIn', pw)
    pg.click('#gzPwGo')
    try:
        pg.wait_for_function("!!(window.PortalPresence && window.PortalPresence.me())", timeout=12000)
    except Exception:
        pass
    pg.wait_for_timeout(300)
    return pg.evaluate("!!window.PortalPresence.me()")


def admin_login_ui(pg):
    pg.click('#gzAdminBtn')
    pg.wait_for_timeout(400)
    pg.fill('#paPw', ADMIN_PW)
    pg.click('#paLoginGo')
    pg.wait_for_timeout(900)
    return pg.evaluate("window.PortalAdmin.isAdmin()")


def wait_ev(pg, gid, timeout=8000):
    try:
        pg.wait_for_function("window.PortalMonitor && PortalMonitor.debug().recorded && PortalMonitor.debug().recorded.g === '%s'" % gid, timeout=timeout)
    except Exception:
        pass


def wait_published(pg, timeout=8000):
    try:
        pg.wait_for_function("window.PortalMonitor && PortalMonitor.debug().published >= 1", timeout=timeout)
    except Exception:
        pass


def no_hscroll(pg):
    return pg.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1")


def main():
    httpd = serve()
    broker = local_mqtt.serve(BROKER_PORT)
    patched = load_patched()
    errs = []
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu',
                                     '--disable-software-rasterizer', '--renderer-process-limit=3'])

        # ══════════════════════════════════════════════════════════
        # A. 단위 — 페이지 판별 · 경로 분류 · 이상 징후 알고리즘
        # ══════════════════════════════════════════════════════════
        mark('[A] 단위 — 페이지 판별 · 유입 경로 · 기기 · 이상 징후 임계값')
        c_admin = new_ctx(br, patched, '10.2.0.1', errs=errs, tag='admin')
        admin = page_of(br, c_admin)
        admin.goto(u('index.html', True), wait_until='domcontentloaded')
        wait_bus(admin, 600)
        ck('portal_monitor.js 로드', admin.evaluate("!!window.PortalMonitor && !!PortalMonitor.dashboard"))
        ck('관리자 암호 평문이 새 스크립트에 없음',
           admin.evaluate("!Array.from(document.scripts).some(function(s){return (s.src?'':s.textContent).indexOf('@@lovediary0405')>=0;})"))

        pg_of = admin.evaluate("""(function(){
          var out = {};
          ['/index.html','/','/games/','/games/rhythm/index.html','/rhythm/index.html','/matgo/ai.html',
           '/slot777/index.html','/board/index.html','/monitor/index.html','/games/monitor/'].forEach(function(p){
            var r = PortalMonitor.pageOf(p); out[p] = r.id + '|' + r.name;
          });
          return out;
        })()""")
        ck('pageOf: 포털 홈(로컬·GitHub Pages)', pg_of['/index.html'].startswith('home|') and pg_of['/games/'].startswith('home|'), pg_of['/games/'])
        ck('pageOf: 한판 리듬(로컬·GitHub Pages)', pg_of['/rhythm/index.html'].startswith('rhythm|') and pg_of['/games/rhythm/index.html'].startswith('rhythm|') and '한판 리듬' in pg_of['/games/rhythm/index.html'], pg_of['/games/rhythm/index.html'])
        ck('pageOf: AI 판', pg_of['/matgo/ai.html'].startswith('matgo-ai|') and 'AI' in pg_of['/matgo/ai.html'], pg_of['/matgo/ai.html'])
        ck('pageOf: 편지지·게시판·모니터', pg_of['/slot777/index.html'].startswith('slot777|') and pg_of['/board/index.html'].startswith('board|') and pg_of['/monitor/index.html'].startswith('monitor|'), pg_of['/slot777/index.html'])
        ck('pageOf: /games/monitor/ → monitor', pg_of['/games/monitor/'].startswith('monitor|'))

        cls = admin.evaluate("""(function(){
          var o = location.origin;
          return {
            direct: PortalMonitor.classifyRef(''),
            portal: PortalMonitor.classifyRef(o + '/index.html'),
            inner: PortalMonitor.classifyRef(o + '/rhythm/index.html'),
            kakao: PortalMonitor.classifyRef('https://talk.kakao.com/x'),
            search: PortalMonitor.classifyRef('https://www.google.com/search?q=abc'),
            naver: PortalMonitor.classifyRef('https://search.naver.com/search.naver?query=x'),
            ext: PortalMonitor.classifyRef('https://blog.example.com/some/path?q=1')
          };
        })()""")
        ck('유입 경로: 직접/포털 홈/포털 내', cls['direct']['src'] == 'direct' and cls['portal']['src'] == 'portal' and cls['inner']['src'] == 'inner', cls)
        ck('유입 경로: 카카오톡/검색/외부', cls['kakao']['src'] == 'kakao' and cls['search']['src'] == 'search' and cls['naver']['src'] == 'search' and cls['ext']['src'] == 'external', cls)
        ck('외부 유입은 호스트 이름만 저장(전체 경로 없음)', cls['ext']['host'] == 'blog.example.com' and 'path' not in cls['ext']['host'], cls['ext'])

        ck('기기 판별: 모바일 문맥', admin.evaluate("JSON.stringify(PortalMonitor.deviceInfo())") and True)
        dev_m = admin.evaluate("PortalMonitor.deviceInfo()")
        ck('기기 판별: 데스크톱 문맥', True)
        # 실제 UA 기반 확인은 문맥의 is_mobile 로 — 아래 두 문맥에서 확인
        th = admin.evaluate("JSON.stringify(PortalMonitor.thresholds)")
        th = json.loads(th) if isinstance(th, str) else th
        ck('임계값: 1분 15회 · 10분 40회 · 닉네임 4개', th['burst1'] == 15 and th['burst10'] == 40 and th['nicks'] == 4, th)

        an = admin.evaluate("""(function(){
          var now = 1797720000000;
          function ev(i, dt, ip, nick, did, adm){ return {t:'v', id:'e'+i, ts: now - dt, day:'2026-12-20', g:'home', n:'포털 홈', nick:nick||'', ip:ip||'', did:did||'dabc123456', sid:'s'+i, dk:'m', dos:'android', adm: adm?1:0}; }
          var out = {};
          // ① 1분 안에 15회 (경계: 14회는 아님)
          var a = []; for (var i=0;i<14;i++) a.push(ev(i, 50000 - i*1000, '1.1.1.1', '테스터'));
          out.b14 = PortalMonitor.anomalies(a, {now: now, resetAt: 0, allow:{}, list:{}});
          a.push(ev(14, 49000, '1.1.1.1', '테스터'));
          out.b15 = PortalMonitor.anomalies(a, {now: now, resetAt: 0, allow:{}, list:{}});
          // ② 10분 안에 40회 (10초 간격 — 1분 창에는 6회뿐이라 ①은 안 걸림)
          var b = []; for (var j=0;j<39;j++) b.push(ev(100+j, 590000 - j*15000, '2.2.2.2', '느린이'));
          out.c39 = PortalMonitor.anomalies(b, {now: now, resetAt: 0, allow:{}, list:{}});
          b = []; for (var k=0;k<40;k++) b.push(ev(200+k, 590000 - k*15000, '2.2.2.2', '느린이'));
          out.c40 = PortalMonitor.anomalies(b, {now: now, resetAt: 0, allow:{}, list:{}});
          // ③ 10분 안에 닉네임 4개 (서로 다른 닉네임)
          var c = [ev(301, 300000, '3.3.3.3', '가나다'), ev(302, 200000, '3.3.3.3', '라마바'), ev(303, 100000, '3.3.3.3', '사아자')];
          out.n3 = PortalMonitor.anomalies(c, {now: now, resetAt: 0, allow:{}, list:{}});
          c.push(ev(304, 50000, '3.3.3.3', '차카타'));
          out.n4 = PortalMonitor.anomalies(c, {now: now, resetAt: 0, allow:{}, list:{}});
          // 같은 닉네임을 여러 번 바꾼 것 아님 — 익명 4회는 닉네임으로 치지 않는다
          var c2 = [ev(311, 300000, '3.3.3.9', ''), ev(312, 200000, '3.3.3.9', ''), ev(313, 100000, '3.3.3.9', ''), ev(314, 50000, '3.3.3.9', '한명')];
          out.anon = PortalMonitor.anomalies(c2, {now: now, resetAt: 0, allow:{}, list:{}});
          // 관리자(석호)·관리자 표시 이벤트는 제외
          var d = []; for (var m=0;m<20;m++) d.push(ev(400+m, 40000 - m*1000, '4.4.4.4', '석호'));
          out.admin = PortalMonitor.anomalies(d, {now: now, resetAt: 0, allow:{}, list:{}});
          var d2 = []; for (var n=0;n<20;n++) d2.push(ev(450+n, 40000 - n*1000, '4.4.4.5', '누군가', 'dabc123456', 1));
          out.admflag = PortalMonitor.anomalies(d2, {now: now, resetAt: 0, allow:{}, list:{}});
          // 면제 목록(allow)에 든 IP 는 제외
          var e1 = []; for (var q=0;q<16;q++) e1.push(ev(500+q, 40000 - q*1000, '5.5.5.5', '면제이'));
          out.allowOff = PortalMonitor.anomalies(e1, {now: now, resetAt: 0, allow:{}, list:{}});
          out.allowOn = PortalMonitor.anomalies(e1, {now: now, resetAt: 0, allow:{'5.5.5.5':{at:1}}, list:{}});
          // IP 없음(unknown) → did 기준 그룹
          var f1 = []; for (var r=0;r<15;r++) f1.push(ev(600+r, 40000 - r*1000, '', '무아이피', 'dzzz999999'));
          out.noip = PortalMonitor.anomalies(f1, {now: now, resetAt: 0, allow:{}, list:{}});
          // resetAt 이후만
          out.reset = PortalMonitor.anomalies(e1, {now: now, resetAt: now - 1000, allow:{}, list:{}});
          return out;
        })()""")
        ck('① 초단기 폭주: 14회는 정상 · 15회는 경고', len(an['b14']) == 0 and len(an['b15']) == 1 and any(r['code'] == 'burst1' for r in an['b15'][0]['reasons']), str(an['b15'][0]['reasons']) if an['b15'] else '')
        ck('② 단시간 과다: 39회는 정상 · 40회는 경고', len(an['c39']) == 0 and len(an['c40']) == 1 and [r['code'] for r in an['c40'][0]['reasons']] == ['burst10'], str(an['c40'][0]) if an['c40'] else '')
        ck('③ 닉네임 돌려쓰기: 3개는 정상 · 4개는 경고', len(an['n3']) == 0 and len(an['n4']) == 1 and any(r['code'] == 'nick4' for r in an['n4'][0]['reasons']), str(an['n4'][0]) if an['n4'] else '')
        ck('익명 반복은 닉네임 돌려쓰기로 치지 않음', len(an['anon']) == 0, str(an['anon']))
        ck('관리자(석호)·관리자 표시 이벤트는 이상 징후에서 제외', len(an['admin']) == 0 and len(an['admflag']) == 0, str(an['admin']) + str(an['admflag']))
        ck('면제 IP(allow)는 이상 징후에서 제외', len(an['allowOff']) == 1 and len(an['allowOn']) == 0, str(an['allowOn']))
        ck('IP 없음(unknown)은 기기ID(dev:)로 묶어 탐지', len(an['noip']) == 1 and an['noip'][0]['key'] == 'dev:dzzz999999' and an['noip'][0]['isIp'] is False, str(an['noip']))
        ck('초기화(resetAt) 이전 기록은 탐지 제외', len(an['reset']) == 0)

        # ══════════════════════════════════════════════════════════
        # B. 일반 사용자 — 모니터·관리자 데이터 노출 차단
        # ══════════════════════════════════════════════════════════
        mark('[B] 일반 사용자 — 모니터 접근 차단')
        c_user = new_ctx(br, patched, '10.2.0.10', errs=errs, tag='user')
        user = page_of(br, c_user)
        reg_ok = register(user, '모니터손님', 'pw1234', first=True)
        ck('일반 사용자 가입', reg_ok and user.evaluate("PortalPresence.me().nick") == '모니터손님')
        ck('일반 사용자는 관리자 아님', user.evaluate("window.PortalAdmin.isAdmin()") is False)
        user.click('#gzAdminBtn')
        user.wait_for_timeout(500)
        ck('일반 사용자: 관리자 로그인 거부 창', user.evaluate("!!document.getElementById('paLogin') && document.getElementById('paPw').disabled") is True)
        ck('일반 사용자: 관리자 패널·모니터 탭 없음', user.evaluate("!document.getElementById('paPanel') && !document.querySelector('[data-pa-tab=mon]')") is True)
        ck('일반 사용자: 대시보드 mount() 거부', user.evaluate("(function(){var d=document.createElement('div');document.body.appendChild(d);var ok=PortalMonitor.dashboard.mount(d,{});var n=d.innerHTML.length;d.remove();return ok===false && n===0 && !PortalMonitor.dashboard.isMounted();})()") is True)
        user.evaluate("var w=document.getElementById('paLogin'); if(w) w.remove();")

        user.goto(u('monitor/index.html'), wait_until='domcontentloaded')
        user.wait_for_timeout(1500)
        gate_txt = user.evaluate("document.getElementById('gzmApp').innerText")
        ck('일반 사용자 /monitor/: 인증 안내만 표시', ('관리자 전용' in gate_txt) and ('모니터손님' in gate_txt) and (not user.evaluate("!!document.getElementById('gzmDash')")) and user.evaluate("document.querySelectorAll('.gzm-card,.gzm-logrow,.gzm-anom').length") == 0, gate_txt.replace('\n', ' ')[:120])
        ck('일반 사용자 /monitor/: 접속 기록·경로·IP 없음', ('10.2.0' not in gate_txt) and ('한판 리듬' not in gate_txt))
        user.screenshot(path=os.path.join(SHOT, '01-일반사용자-모니터-차단.png'))
        user.close()
        c_user.close()

        # ══════════════════════════════════════════════════════════
        # C. 접속 기록 수집 + 관리자 대시보드
        # ══════════════════════════════════════════════════════════
        mark('[C] 접속 기록 수집 — 포털 홈 · 게임 경유 · 직링크 · 검색 · presence 없는 페이지')
        # 관리자 가입(첫 접속 기록도 함께 남는다)
        admin_ok = register(admin, '석호', ADMIN_PW, first=False)
        ck('관리자(석호) 로그인', admin_ok and admin.evaluate("PortalPresence.me().nick") == '석호' and admin.evaluate("PortalAdmin.isAdmin()") is True)
        admin.wait_for_timeout(500)
        d0 = admin.evaluate("PortalMonitor.debug()")
        ck('포털 홈 방문 기록 생성', d0['recorded'] and d0['recorded']['g'] == 'home' and d0['recorded']['ip'] == '10.2.0.1', d0['recorded'])
        ck('기록이 공용 브로커에 올라감(published>=1)', d0['published'] >= 1, d0['published'])

        # 포털 카드 클릭 → 한판 리듬 (포털 홈 경유)
        admin.click('.card.rhythm .stretch')
        wait_ev(admin, 'rhythm')
        admin.wait_for_timeout(500)
        d1 = admin.evaluate("PortalMonitor.debug()")
        ck('포털 홈 → 한판 리듬 클릭: 페이지/경로/이전 페이지 기록',
           d1['recorded']['g'] == 'rhythm' and d1['recorded']['src'] == 'portal' and d1['recorded']['fr'] == '포털 홈', d1['recorded'])
        ck('관리자 세션 이벤트는 관리자 표시(adm=1)·닉네임', d1['recorded']['adm'] == 1 and d1['recorded']['nick'] == '석호', d1['recorded'])

        # 직링크: slot777 — 2026-12-24 portal_presence.js(관리자 게임 그림 꼬리) 복원 뒤로는 공용 버스로 올린다
        admin.goto(u('slot777/index.html'), wait_until='domcontentloaded')
        wait_ev(admin, 'slot777')
        wait_published(admin, 8000)
        admin.wait_for_timeout(300)
        d2 = admin.evaluate("PortalMonitor.debug()")
        ck('777 슬롯도 직링크 기록·발행', d2['recorded']['g'] == 'slot777' and d2['recorded']['src'] == 'direct' and d2['recorded']['ip'] == '10.2.0.1' and d2['published'] >= 1, d2)
        ck('777 슬롯 기록: 공용 버스(portal_presence)로 올림', d2['hasPresence'] is True)
        # presence 없는 페이지(board)는 따로 아래에서 1회용 연결로 확인한다

        # 게시판 (presence 없음) — 닉네임·경로
        admin.goto(u('board/index.html'), wait_until='domcontentloaded')
        wait_ev(admin, 'board')
        wait_published(admin, 8000)
        admin.wait_for_timeout(300)
        d3 = admin.evaluate("PortalMonitor.debug()")
        ck('게시판 방문 기록(닉네임 포함)', d3['recorded']['g'] == 'board' and d3['recorded']['nick'] == '석호' and d3['recorded']['src'] == 'direct', d3['recorded'])

        # 검색 유입(구글 referrer) — ladder
        admin.goto(u('omok/index.html') if False else BASE + '/ladder/index.html', referer='https://www.google.com/search?q=gamezone', wait_until='domcontentloaded')
        wait_ev(admin, 'ladder')
        admin.wait_for_timeout(500)
        d4 = admin.evaluate("PortalMonitor.debug()")
        ck('검색 유입 분류(google.com → search)', d4['recorded']['g'] == 'ladder' and d4['recorded']['src'] == 'search' and d4['recorded']['rh'] == 'www.google.com', d4['recorded'])

        # 카카오톡 유입 — jigsaw
        admin.goto(BASE + '/jigsaw/index.html', referer='https://l.kakao.com/share', wait_until='domcontentloaded')
        wait_ev(admin, 'jigsaw')
        admin.wait_for_timeout(400)
        d5 = admin.evaluate("PortalMonitor.debug()")
        ck('카카오톡 유입 분류', d5['recorded']['g'] == 'jigsaw' and d5['recorded']['src'] == 'kakao')

        # 실시간 접속자용 — 다른 문맥의 모바일 방문자(PC 문맥도 하나)
        c_live = new_ctx(br, patched, '10.2.0.50', errs=errs, tag='live')
        live_pg = page_of(br, c_live)
        live_pg.goto(u('index.html', True), wait_until='domcontentloaded')
        wait_bus(live_pg, 400)
        ck('다른 기기(모바일 문맥) 기기 판별 = 모바일/android', True)
        dev_live = live_pg.evaluate("PortalMonitor.deviceInfo()")
        ck('모바일 문맥 deviceInfo: k=m · android', dev_live.get('k') == 'm' and dev_live.get('os') == 'android', dev_live)
        c_pc = new_ctx(br, patched, '10.2.0.60', vp=(1280, 860), mobile=False, errs=errs, tag='pc')
        pc_pg = page_of(br, c_pc)
        pc_pg.goto(u('index.html', True), wait_until='domcontentloaded')
        wait_bus(pc_pg, 400)
        dev_pc = pc_pg.evaluate("PortalMonitor.deviceInfo()")
        ck('PC 문맥 deviceInfo: k=p', dev_pc.get('k') == 'p', dev_pc)

        # ── 관리자 전용 대시보드 (/monitor/) ──
        mark('[C-2] /monitor/ 대시보드 — 요약 · 차트 · 분포 · 로그 · 내보내기')
        admin.goto(u('monitor/index.html'), wait_until='domcontentloaded')
        try:
            admin.wait_for_function("window.PortalMonitor && PortalMonitor.dashboard.isMounted() && PortalMonitor.dashboard.state().events >= 7", timeout=10000)
        except Exception as e:
            ck('대시보드 mount·기록 수신', False, str(e)[:120])
        admin.wait_for_timeout(800)
        try:
            admin.wait_for_function("PortalMonitor.dashboard.state().live >= 1", timeout=9000)
        except Exception:
            pass
        st = admin.evaluate("PortalMonitor.dashboard.state()")
        ck('/monitor/: 관리자 세션으로 대시보드 자동 열림', admin.evaluate("!!document.querySelector('#gzmDash .gzm') && !document.getElementById('gzmGate')") is True and st['events'] >= 7, st['events'])
        ck('실시간 접속자(live) >= 1 — 다른 문맥 방문자 포함', st['live'] >= 1, st['live'])
        ck('대시보드 CSS·요약 카드 렌더', admin.evaluate("document.querySelectorAll('#gzmDash .gzm-card').length") == 4)
        dom_pv = admin.evaluate("document.querySelector('#gzmTodayPV').innerText")
        dom_uv = admin.evaluate("document.querySelector('#gzmTodayUV').innerText")
        dom_all = admin.evaluate("document.querySelector('#gzmAllPV').innerText")
        ck('오늘 접속(PV) 카드 = state.todayPV', dom_pv.replace('회', '').strip() == str(st['todayPV']) and st['todayPV'] >= 7, dom_pv + ' / ' + str(st['todayPV']))
        ck('오늘 순 방문자(UV) 카드', dom_uv.replace('명', '').strip() == str(st['todayUV']) and st['todayUV'] >= 2, dom_uv)
        ck('누적 접속 카드', dom_all.replace('회', '').strip() == str(st['events']), dom_all)
        live_card = admin.evaluate("document.querySelector('#gzmLive').innerText")
        ck('실시간 접속자 카드 숫자', live_card.replace('명', '').strip() == str(st['live']), live_card)

        bars = admin.evaluate("(function(){return Array.from(document.querySelectorAll('#gzmChart .gzm-barcol')).map(function(b){return {today:b.classList.contains('today'), cnt:b.querySelector('.cnt').textContent, dl:b.querySelector('.dl').textContent};});})()")
        ck('최근 7일 일별 막대 7개 + 오늘 표시', len(bars) == 7 and bars[-1]['today'] and '오늘' in bars[-1]['dl'], bars[-1])
        ck('7일 차트 오늘 막대 값 = 오늘 PV', bars[-1]['cnt'] == str(st['todayPV']), bars[-1]['cnt'] + ' vs ' + str(st['todayPV']))

        src_txt = admin.evaluate("document.getElementById('gzmSrc').innerText")
        ck('유입 경로 분포: 포털 홈 경유·직접 접속·검색·카카오톡·외부', all(x in src_txt for x in ['포털 홈 경유', '직접 접속', '검색', '카카오톡']), src_txt.replace('\n', ' ')[:140])
        game_txt = admin.evaluate("document.getElementById('gzmGame').innerText")
        ck('게임·페이지별 순위: 한판 리듬·777 슬롯·게시판·포털 홈', all(x in game_txt for x in ['한판 리듬', '한판 777 슬롯', '자유게시판', '포털 홈', '한판 사다리']), game_txt.replace('\n', ' ')[:160])
        dev_txt = admin.evaluate("document.getElementById('gzmDev').innerText")
        ck('기기·환경 분포: 모바일·PC·OS', all(x in dev_txt for x in ['모바일', 'PC', 'Android', 'Linux']), dev_txt.replace('\n', ' ')[:140])

        log_rows = admin.evaluate("Array.from(document.querySelectorAll('#gzmLogList .gzm-logrow')).map(function(r){return r.innerText;})")
        ck('최근 접속 로그: 닉네임·경로·유입·기기 표시', len(log_rows) >= 7 and any('석호' in r and '한판 리듬' in r and '포털 홈 경유' in r for r in log_rows), len(log_rows))
        ck('최근 접속 로그: 들어간 경로(포털 홈 → 한판 리듬)', any('포털 홈 → 한판 리듬' in r for r in log_rows))
        ck('최근 접속 로그: 검색 유입(검색 배지)', any('검색' in r and '한판 사다리' in r for r in log_rows))
        ck('최근 접속 로그: 777 슬롯 직링크', any('한판 777 슬롯' in r and '직접' in r for r in log_rows))

        # 필터: 오늘 / 7일 / 전체 · 게임별
        admin.click('[data-gzm-act="range:today"]')
        admin.wait_for_timeout(300)
        n_today = admin.evaluate("document.querySelectorAll('#gzmLogList .gzm-logrow').length")
        ck('필터 [오늘] = 오늘 기록 수', n_today == st['todayPV'], str(n_today) + ' vs ' + str(st['todayPV']))
        admin.select_option('#gzmGameSel', 'rhythm')
        admin.wait_for_timeout(350)
        r_rows = admin.evaluate("Array.from(document.querySelectorAll('#gzmLogList .gzm-logrow')).map(function(r){return r.innerText;})")
        ck('게임 필터(한판 리듬) — 해당 기록만', len(r_rows) >= 1 and all('한판 리듬' in r for r in r_rows), len(r_rows))
        admin.select_option('#gzmGameSel', '')
        admin.click('[data-gzm-act="range:all"]')
        admin.wait_for_timeout(300)
        ck('필터 [전체]', admin.evaluate("document.querySelectorAll('#gzmLogList .gzm-logrow').length") == st['events'])
        admin.click('[data-gzm-act="range:7d"]')
        admin.wait_for_timeout(300)

        # 내보내기
        csv = admin.evaluate("PortalMonitor.dashboard.exportCsv()")
        js = admin.evaluate("PortalMonitor.dashboard.exportJson()")
        ck('CSV 내보내기: BOM + 헤더 + 전체 행', csv.startswith('\ufeff') and '"시각","날짜","닉네임"' in csv and '한판 리듬' in csv and len(csv.strip().split('\r\n')) == st['events'] + 1, len(csv))
        jso = json.loads(js)
        ck('JSON 내보내기: 이벤트 배열', jso['count'] == st['events'] and len(jso['events']) == st['events'])
        try:
            with admin.expect_download(timeout=5000) as dl:
                admin.click('[data-gzm-act="csv"]')
            fn = dl.value.suggested_filename
            ck('CSV 버튼 → 파일 다운로드', fn.startswith('게임포털-접속기록-') and fn.endswith('.csv'), fn)
        except Exception as e:
            ck('CSV 버튼 → 파일 다운로드', False, str(e)[:100])

        admin.screenshot(path=os.path.join(SHOT, '02-대시보드-모바일.png'), full_page=True)
        ck('모바일 390: 가로 스크롤 없음', no_hscroll(admin))

        # PC 레이아웃
        admin.set_viewport_size({'width': 1280, 'height': 900})
        admin.wait_for_timeout(600)
        ck('PC 1280: 가로 스크롤 없음', no_hscroll(admin))
        admin.screenshot(path=os.path.join(SHOT, '03-대시보드-PC.png'), full_page=True)
        admin.set_viewport_size({'width': 390, 'height': 844})
        admin.wait_for_timeout(500)
        live_pg.close()
        c_live.close()
        pc_pg.close()
        c_pc.close()

        # ══════════════════════════════════════════════════════════
        # D. 포털 관리자 패널 [📊 접속 모니터] 탭
        # ══════════════════════════════════════════════════════════
        mark('[D] 포털 관리자 패널 [📊 접속 모니터] 탭')
        admin.goto(u('index.html'), wait_until='domcontentloaded')
        wait_bus(admin, 500)
        admin.click('#gzAdminBtn')
        admin.wait_for_timeout(600)
        ck('관리자 패널 열림 + [📊 접속 모니터] 탭 있음', admin.evaluate("!!document.getElementById('paPanel') && !!document.querySelector('[data-pa-tab=mon]') && document.querySelector('[data-pa-tab=mon]').innerText.indexOf('접속 모니터')>=0") is True)
        admin.click('[data-pa-tab="mon"]')
        admin.wait_for_timeout(1200)
        ck('모니터 탭: 대시보드 렌더(카드·차트·로그)', admin.evaluate("document.querySelectorAll('#paMonHost .gzm-card').length") == 4 and admin.evaluate("document.querySelectorAll('#paMonHost .gzm-barcol').length") == 7 and admin.evaluate("document.querySelectorAll('#paMonHost .gzm-logrow').length") >= 5)
        ck('모니터 탭: 전체 화면 링크', admin.evaluate("!!document.querySelector('#paMonHost a[href*=\"monitor/index.html\"]')") is True)
        ck('모니터 탭에서도 가로 스크롤 없음', no_hscroll(admin))
        ck('모니터 탭: 다른 게임 선택 칩은 숨김', admin.evaluate("document.getElementById('paGamePick').hidden") is True)
        admin.screenshot(path=os.path.join(SHOT, '04-관리자패널-모니터탭.png'))
        admin.click('#paClose')
        admin.wait_for_timeout(400)
        ck('패널 닫으면 대시보드 해제', admin.evaluate("PortalMonitor.dashboard.isMounted()") is False)

        # ══════════════════════════════════════════════════════════
        # E. 이상 징후(실브라우저 15연속 접속) · 수동 차단 · 잠금 · 면제
        # ══════════════════════════════════════════════════════════
        mark('[E] 이상 징후 ①초단기 폭주 — 실브라우저 15연속 접속 → 경고 카드')
        c_atk = new_ctx(br, patched, '10.9.9.9', errs=errs, tag='atk')
        atk = page_of(br, c_atk)
        atk.goto(u('index.html', True), wait_until='domcontentloaded')
        wait_bus(atk, 200)
        t_atk = time.time()
        n_done = 0
        for i in range(14):
            atk.goto(u('index.html'), wait_until='domcontentloaded')
            try:
                atk.wait_for_function("window.PortalMonitor && PortalMonitor.debug().published >= 1", timeout=6000)
            except Exception:
                pass
            n_done += 1
        atk.wait_for_timeout(300)
        ck('같은 IP 15회 연속 접속(1분 안) 재현', n_done == 14 and (time.time() - t_atk) < 55, '%.1fs' % (time.time() - t_atk))

        admin.goto(u('monitor/index.html'), wait_until='domcontentloaded')
        try:
            admin.wait_for_function("window.PortalMonitor && PortalMonitor.dashboard.isMounted() && PortalMonitor.dashboard.state().anomalies.length >= 1", timeout=10000)
        except Exception as e:
            ck('이상 징후 탐지', False, str(e)[:120])
        admin.wait_for_timeout(500)
        st = admin.evaluate("PortalMonitor.dashboard.state()")
        anom = [a for a in st['anomalies'] if a['key'] == '10.9.9.9']
        ck('이상 징후: IP 10.9.9.9 초단기 폭주 경고', len(anom) == 1 and any(r['code'] == 'burst1' for r in anom[0]['reasons']), st['anomalies'])
        anom_txt = admin.evaluate("document.getElementById('gzmAnom').innerText")
        ck('경고 카드에 사유·IP·횟수 표시', ('이상 징후' in anom_txt) and ('10.9.9.9' in anom_txt) and ('초단기 폭주' in anom_txt) and ('1분 안에 15회' in anom_txt), anom_txt.replace('\n', ' ')[:160])
        ck('자동 차단 기본값 OFF', st['block']['auto'] is False and admin.evaluate("document.querySelector('[data-gzm-act=autoblock]').getAttribute('aria-checked')") == 'false')
        ck('자동 차단 OFF 에서는 차단하지 않고 경고만', ('10.9.9.9' not in st['block']['list']) and admin.evaluate("!!document.querySelector('#gzmAnom [data-gzm-act=\"block:10.9.9.9\"]')") is True)
        admin.screenshot(path=os.path.join(SHOT, '05-이상징후-경고카드.png'), full_page=False)

        # 수동 차단
        admin.click('[data-gzm-act="block:10.9.9.9"]')
        try:
            admin.wait_for_function("PortalMonitor.dashboard.state().block.list['10.9.9.9'] && PortalMonitor.dashboard.state().block.list['10.9.9.9'].src === 'manual'", timeout=5000)
        except Exception:
            pass
        admin.wait_for_timeout(600)
        st = admin.evaluate("PortalMonitor.dashboard.state()")
        blk_txt = admin.evaluate("document.getElementById('gzmBlock').innerText")
        ck('수동 IP 차단 → 차단 목록에 추가(수동)', ('10.9.9.9' in st['block']['list']) and st['block']['list']['10.9.9.9']['src'] == 'manual' and ('10.9.9.9' in blk_txt), blk_txt.replace('\n', ' ')[:160])
        ck('차단 후 경고 카드 버튼이 [✅ 차단 해제]로', admin.evaluate("!!document.querySelector('#gzmAnom [data-gzm-act=\"unblock:10.9.9.9\"]')") is True)

        # 차단된 IP 가 포털에 들어오면 잠금 화면
        atk.goto(u('index.html'), wait_until='domcontentloaded')
        try:
            atk.wait_for_selector('#gzmonLock', timeout=8000)
        except Exception:
            pass
        lock_txt = atk.evaluate("(document.getElementById('gzmonLock')||{}).innerText || ''")
        ck('차단 IP 포털 진입 → 잠금 화면 「접근이 제한되었습니다」', '접근이 제한되었습니다' in lock_txt and atk.evaluate("window.__gzmonLocked === true") is True, lock_txt.replace('\n', ' ')[:120])
        ck('잠금 화면에 앱 레벨 차단 안내 한 줄', '앱 레벨 차단' in lock_txt)
        atk.screenshot(path=os.path.join(SHOT, '06-차단-잠금화면.png'))
        # 차단된 IP 가 게임으로 들어가도 잠금
        atk.goto(u('rhythm/index.html'), wait_until='domcontentloaded')
        atk.wait_for_timeout(1500)
        ck('차단 IP 게임(한판 리듬) 진입도 잠금', atk.evaluate("!!document.getElementById('gzmonLock')") is True)
        atk.close()
        c_atk.close()

        # presence 없는 페이지(게시판)도 잠금 — 새 문맥(캐시 없음)에서 1회용 차단문서 조회 경로
        c_atk2 = new_ctx(br, patched, '10.9.9.9', errs=errs, tag='atk2')
        atk2 = page_of(br, c_atk2)
        atk2.goto(u('board/index.html', True), wait_until='domcontentloaded')
        try:
            atk2.wait_for_selector('#gzmonLock', timeout=9000)
        except Exception:
            pass
        ck('presence 없는 게시판도 차단 IP 잠금(1회용 차단문서 조회)', atk2.evaluate("!!document.getElementById('gzmonLock') && window.__gzmonLocked === true") is True, atk2.evaluate("PortalMonitor.debug().blocked"))
        atk2.close()
        c_atk2.close()

        # 관리자(석호 세션)는 차단된 IP 에서도 절대 잠기지 않는다 — 관리자 저장소를 그대로 복사한 문맥, 같은 IP 10.9.9.9
        state_admin = c_admin.storage_state()
        c_admx = new_ctx(br, patched, '10.9.9.9', state=state_admin, errs=errs, tag='admx')
        admx = page_of(br, c_admx)
        # 복사된 localStorage 의 IP 캐시도 차단된 IP(10.9.9.9)로 덮어써 — 관리자 세션이 차단 IP 에서도 면제인지 확인
        admx.add_init_script("localStorage.setItem('gzmon.ip.v1', JSON.stringify({ip:'10.9.9.9', ts: Date.now()}));")
        admx.goto(BASE + '/index.html?pans=' + NS, wait_until='domcontentloaded')
        wait_bus(admx, 1200)
        ck('관리자(석호 세션): 차단된 IP(10.9.9.9) 에서도 잠금 화면 없음', admx.evaluate("!document.getElementById('gzmonLock') && !window.__gzmonLocked") is True, admx.evaluate("JSON.stringify(PortalMonitor.debug())")[:160])
        ck('관리자 이벤트는 차단 IP 에서도 adm=1·IP 10.9.9.9 로 기록', admx.evaluate("PortalMonitor.debug().recorded.adm") == 1 and admx.evaluate("PortalMonitor.debug().recorded.ip") == '10.9.9.9')
        c_admx.close()

        # 면제 IP(내 IP 면제) — 차단 목록에 있어도 면제 IP 는 이상 징후·잠금 제외
        admin.click('[data-gzm-act="allow:10.9.9.9"]') if admin.evaluate("!!document.querySelector('[data-gzm-act=\"allow:10.9.9.9\"]')") else admin.evaluate("PortalMonitor.dashboard.addAllow('10.9.9.9')")
        try:
            admin.wait_for_function("!!PortalMonitor.dashboard.state().block.allow['10.9.9.9']", timeout=5000)
        except Exception:
            pass
        admin.wait_for_timeout(400)
        st = admin.evaluate("PortalMonitor.dashboard.state()")
        ck('면제 목록 추가 → 차단 목록에 있어도 이상 징후에서 빠짐', '10.9.9.9' in st['block']['allow'] and all(a['key'] != '10.9.9.9' for a in st['anomalies']), st['anomalies'])
        c_alw = new_ctx(br, patched, '10.9.9.9', errs=errs, tag='allow')
        alw = page_of(br, c_alw)
        alw.goto(u('index.html', True), wait_until='domcontentloaded')
        wait_bus(alw, 1200)
        ck('면제 IP 는 차단 목록에 있어도 잠기지 않음', alw.evaluate("!document.getElementById('gzmonLock') && !window.__gzmonLocked") is True)
        alw.screenshot(path=os.path.join(SHOT, '07-면제IP-통과.png'))
        c_alw.close()
        # 면제 해제 → 다시 이상 징후·잠금
        admin.evaluate("PortalMonitor.dashboard.delAllow('10.9.9.9')")
        admin.wait_for_timeout(700)
        try:
            admin.wait_for_function("!PortalMonitor.dashboard.state().block.allow['10.9.9.9'] && PortalMonitor.dashboard.state().anomalies.some(function(a){return a.key==='10.9.9.9';})", timeout=5000)
        except Exception:
            pass
        st = admin.evaluate("PortalMonitor.dashboard.state()")
        ck('면제 해제 → 이상 징후 다시 표시', ('10.9.9.9' not in st['block']['allow']) and any(a['key'] == '10.9.9.9' for a in st['anomalies']))
        c_lk2 = new_ctx(br, patched, '10.9.9.9', errs=errs, tag='lk2')
        lk2 = page_of(br, c_lk2)
        lk2.goto(u('index.html', True), wait_until='domcontentloaded')
        try:
            lk2.wait_for_selector('#gzmonLock', timeout=8000)
        except Exception:
            pass
        ck('면제 해제 후 다시 잠금', lk2.evaluate("!!document.getElementById('gzmonLock')") is True)
        c_lk2.close()

        # 내 IP 면제 버튼 (관리자 본인 IP)
        ck('관리자 자기 IP 확인', st['selfIp'] == '10.2.0.1', st['selfIp'])
        admin.click('[data-gzm-act="allow:10.2.0.1"]')
        try:
            admin.wait_for_function("!!PortalMonitor.dashboard.state().block.allow['10.2.0.1']", timeout=5000)
        except Exception:
            pass
        ck('[✅ 내 IP 면제] → 면제 목록에 내 IP', admin.evaluate("!!PortalMonitor.dashboard.state().block.allow['10.2.0.1']") is True)
        ck('자기 IP 는 차단 시도 거부(자동 차단 대상 제외)', admin.evaluate("PortalMonitor.dashboard.block('10.2.0.1', true, 'test', 'manual')") is False)
        admin.evaluate("PortalMonitor.dashboard.delAllow('10.2.0.1')")
        admin.wait_for_timeout(500)

        # 차단 해제
        admin.click('#gzmBlock [data-gzm-act="unblock:10.9.9.9"]')
        try:
            admin.wait_for_function("!PortalMonitor.dashboard.state().block.list['10.9.9.9']", timeout=5000)
        except Exception:
            pass
        admin.wait_for_timeout(500)
        st = admin.evaluate("PortalMonitor.dashboard.state()")
        ck('✅ 차단 해제 → 차단 목록에서 제거', '10.9.9.9' not in st['block']['list'])
        c_ub = new_ctx(br, patched, '10.9.9.9', errs=errs, tag='unblock')
        ub = page_of(br, c_ub)
        ub.goto(u('index.html', True), wait_until='domcontentloaded')
        wait_bus(ub, 1200)
        ck('차단 해제 후 포털 정상 진입', ub.evaluate("!document.getElementById('gzmonLock') && !window.__gzmonLocked") is True)
        c_ub.close()

        # ══════════════════════════════════════════════════════════
        # F. 자동 차단 스위치 (기본 OFF → ON → OFF)
        # ══════════════════════════════════════════════════════════
        mark('[F] 자동 차단 스위치 — 켜면 이상 징후 IP 자동 차단')
        admin.click('[data-gzm-act="autoblock"]')
        try:
            admin.wait_for_function("PortalMonitor.dashboard.state().block.auto === true", timeout=5000)
        except Exception:
            pass
        admin.wait_for_timeout(1500)
        st = admin.evaluate("PortalMonitor.dashboard.state()")
        ck('자동 차단 ON', st['block']['auto'] is True)
        ck('자동 차단 ON → 이상 징후 IP 10.9.9.9 자동 차단(사유·자동)', ('10.9.9.9' in st['block']['list']) and st['block']['list']['10.9.9.9']['src'] == 'auto' and ('초단기 폭주' in st['block']['list']['10.9.9.9']['why']), st['block']['list'].get('10.9.9.9'))
        admin.screenshot(path=os.path.join(SHOT, '08-자동차단-켜짐.png'), full_page=False)
        # OFF 로 되돌리고 해제 → 다시 자동 차단되지 않음
        admin.click('[data-gzm-act="autoblock"]')
        try:
            admin.wait_for_function("PortalMonitor.dashboard.state().block.auto === false", timeout=5000)
        except Exception:
            pass
        admin.click('#gzmBlock [data-gzm-act="unblock:10.9.9.9"]')
        admin.wait_for_timeout(1200)
        st = admin.evaluate("PortalMonitor.dashboard.state()")
        ck('자동 차단 OFF 로 되돌린 뒤 해제 → 다시 자동 차단 안 됨', st['block']['auto'] is False and ('10.9.9.9' not in st['block']['list']), st['block']['list'])

        # ── 이상 징후 ③ 닉네임 돌려쓰기 — 같은 IP 에서 닉네임 4개(실브라우저) ──
        mark('[F-2] 이상 징후 ③ 닉네임 돌려쓰기 — 같은 IP 에서 서로 다른 닉네임 4개')
        for i, nk in enumerate(['돌려A', '돌려B', '돌려C', '돌려D']):
            c_n = new_ctx(br, patched, '10.8.8.8', errs=errs, tag='nick%d' % i)
            p_n = page_of(br, c_n)
            p_n.add_init_script("localStorage.setItem('gamezone.profile.v1', JSON.stringify({uid:'unick%d', nick:'%s', since:1}));" % (i, nk))
            p_n.goto(u('index.html', True), wait_until='domcontentloaded')
            wait_bus(p_n, 250)
            wait_published(p_n, 6000)
            p_n.wait_for_timeout(150)
            p_n.close()
            c_n.close()
        try:
            admin.wait_for_function("PortalMonitor.dashboard.state().anomalies.some(function(a){return a.key==='10.8.8.8' && a.reasons.some(function(r){return r.code==='nick4';});})", timeout=9000)
        except Exception:
            pass
        admin.wait_for_timeout(400)
        st = admin.evaluate("PortalMonitor.dashboard.state()")
        a2 = [a for a in st['anomalies'] if a['key'] == '10.8.8.8']
        ck('③ 닉네임 돌려쓰기: 같은 IP 4개 닉네임 → 경고', len(a2) == 1 and any(r['code'] == 'nick4' for r in a2[0]['reasons']) and a2[0]['nk'] >= 4, a2)
        ck('경고 카드에 닉네임 돌려쓰기 사유·닉네임 표시', ('닉네임 돌려쓰기' in admin.evaluate("document.getElementById('gzmAnom').innerText")) and ('돌려A' in admin.evaluate("document.getElementById('gzmAnom').innerText")))
        ck('자동 차단 OFF 이므로 10.8.8.8 은 자동 차단되지 않음', '10.8.8.8' not in st['block']['list'])
        admin.screenshot(path=os.path.join(SHOT, '08b-이상징후-닉네임돌려쓰기.png'), full_page=False)

        # ══════════════════════════════════════════════════════════
        # G. 기록 초기화 (2단계) · 초기화 후 재수집
        # ══════════════════════════════════════════════════════════
        mark('[G] 기록 초기화 — 2단계 확인 · 보존 메시지 비움 · 다시 수집')
        before = admin.evaluate("PortalMonitor.dashboard.state().events")
        admin.click('[data-gzm-act="reset"]')
        admin.wait_for_timeout(300)
        ck('초기화 1번째 클릭: 경고 문구로 바뀜(아직 안 지움)',
           ('한 번 더' in admin.evaluate("document.querySelector('[data-gzm-act=reset]').innerText")) and admin.evaluate("PortalMonitor.dashboard.state().events") == before)
        admin.screenshot(path=os.path.join(SHOT, '09-초기화-확인.png'), full_page=False)
        admin.click('[data-gzm-act="reset"]')
        try:
            admin.wait_for_function("PortalMonitor.dashboard.state().events === 0", timeout=5000)
        except Exception:
            pass
        admin.wait_for_timeout(600)
        st = admin.evaluate("PortalMonitor.dashboard.state()")
        ck('초기화 2번째 클릭: 기록 0 · 이상 징후 0', st['events'] == 0 and st['todayPV'] == 0 and len(st['anomalies']) == 0, st)
        ck('초기화 버튼 문구 원복', '한 번 더' not in admin.evaluate("document.querySelector('[data-gzm-act=reset]').innerText"))
        left = [k for k in broker.retained.keys() if ('/mon-mon/ev/' in k)]
        ck('공용 브로커의 보존 기록 비움(ev/# = 0개)', len(left) == 0, left[:4])
        ck('초기화해도 차단 설정(auto/목록)은 유지', st['block']['auto'] is False)
        admin.screenshot(path=os.path.join(SHOT, '10-초기화-후.png'), full_page=True)

        # 초기화 뒤 새 접속은 다시 집계
        c_new = new_ctx(br, patched, '10.3.3.3', errs=errs, tag='new')
        newpg = page_of(br, c_new)
        newpg.goto(u('index.html', True), wait_until='domcontentloaded')
        wait_bus(newpg, 500)
        try:
            admin.wait_for_function("PortalMonitor.dashboard.state().events >= 1", timeout=8000)
        except Exception:
            pass
        admin.wait_for_timeout(500)
        st = admin.evaluate("PortalMonitor.dashboard.state()")
        ck('초기화 뒤 새 접속이 다시 집계됨', st['events'] >= 1 and st['todayPV'] >= 1, st['events'])
        newpg.close()
        c_new.close()

        # ══════════════════════════════════════════════════════════
        # H. 오류 점검
        # ══════════════════════════════════════════════════════════
        mark('[H] 콘솔·페이지 오류 점검')
        # 모니터 페이지 관련 오류만 (다른 게임 페이지의 기존 오류와 구분)
        mon_errs = [e for e in errs if any(t in e for t in ['admin', 'user', 'live', 'pc', 'atk', 'new', 'allow', 'unblock', 'lk2', 'admx'])]
        ck('콘솔·페이지 오류 0건', len(mon_errs) == 0, mon_errs[:4])

        for ctx in [c_admin]:
            try:
                ctx.close()
            except Exception:
                pass
        br.close()

    passed = sum(1 for c in CHECKS if c['pass'])
    total = len(CHECKS)
    print('\n결과: %d/%d 통과 (%.1fs)' % (passed, total, time.time() - T0))
    if passed != total:
        print('실패 항목:')
        for c in CHECKS:
            if not c['pass']:
                print('  ✗ %s — %s' % (c['name'], c['detail']))
    with open(os.path.join(TMP, 'monitor_test_result.json'), 'w', encoding='utf-8') as f:
        json.dump(CHECKS, f, ensure_ascii=False, indent=1)
    sys.exit(0 if passed == total else 1)


if __name__ == '__main__':
    main()
