#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🎰 한판 777 — 포털 관리자 [🎴 게임 그림] 변경이 실제 게임에 적용되는가 · 실브라우저 E2E (390×844)

  python3 work/gh_games/_tests/test_admin_gameimg_slot777.py

신고(2026-12-24 21:26): "한판777슬롯 관리자 그림변경해도 실제 게임에 적용이 안됨"
  · 2026-12-05 전체화면 재빌드(139b249)가 slot777·poker7·match3-swap·letter 의
    portal_admin.js 꼬리(PA_APPLY_IMG 훅)를 떨어뜨려, 포털 관리자 미리보기에는
    고른 그림이 보이지만 실제 게임에는 반영되지 않았다.

검사 항목
  [정의]  게임 그림 슬롯·훅 연결 상태 (전 게임)
  ① 관리자 로그인 → 게임 그림 → 한판 777 → 63. 부채 든 소녀 · 궁궐 → 나에게(이 기기만) + 성인용(관리자만) 적용
  ② 실제 /slot777/ 페이지에서 63번 배경이 바뀐 테스트 그림으로 렌더링(+ 새로고침 유지) / 릴 심볼 훅
  ③ 일반 사용자(다른 기기)에게 성인용 변경 그림이 안 보임
  ④ 이 그림 초기화(기본으로) → 기본 그림 복원
  ⑤ 관리자 로그아웃 뒤 같은 기기 일반 사용자 상태 → 성인용 이 기기 그림 미노출
  ⑥ 모두에게(공용) + 성인용 → 관리자·성인입장 권한자만, 일반 사용자 안 보임
  ⑦ 다른 게임(poker7·match3-swap·letter 복원분 + matgo) 실제 반영 대조
  ⑧ 페이지 자바스크립트 오류 없음

바깥 공개 MQTT 브로커로 나갈 수 없는 환경이라 시험용 로컬 브로커(local_mqtt.py)를 띄우고
portal_presence.js 의 BROKERS 목록만 그쪽으로 바꿔 끼운다(게임·포털 코드는 그대로).
시험용 이름공간(?pans=)으로 실제 사용자의 기록과 섞이지 않는다.
"""
import os, sys, time, json, random, string, threading, http.server, socketserver, functools, base64

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright
import local_mqtt

ROOT = '/workspace'
GH = os.path.join(ROOT, 'work', 'gh_games')
SHOTS = os.path.join(GH, '_admin_shots')
TMP = os.path.join(GH, '_tests', '_tmp')
os.makedirs(SHOTS, exist_ok=True)
os.makedirs(TMP, exist_ok=True)

PORT = 8831
BROKER_PORT = 9031
NS = 'v' + ''.join(random.choice(string.ascii_lowercase) for _ in range(6))
NICK_A = 'G' + ''.join(random.choice('0123456789') for _ in range(5))
ADMIN_PW = '@@lovediary0405'
CHECKS = []
T0 = time.time()


def mark(msg):
    print('%6.1fs %s' % (time.time() - T0, msg))


def ck(name, cond, detail=''):
    CHECKS.append({'name': name, 'pass': bool(cond), 'detail': str(detail)[:300]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('  — ' + str(detail)[:180] if detail else ''))
    return bool(cond)


def make_img(path, color, accent, label=''):
    im = Image.new('RGB', (900, 1300), color)
    d = ImageDraw.Draw(im)
    for i in range(0, 900, 60):
        d.line([(i, 0), (i, 1300)], fill=accent, width=14)
    for j in range(0, 1300, 100):
        d.line([(0, j), (900, j)], fill=accent, width=10)
    d.ellipse([250, 420, 650, 820], fill=(255, 248, 220))
    im.save(path, 'JPEG', quality=90)
    return path


def data_url(path):
    with open(path, 'rb') as f:
        return 'data:image/jpeg;base64,' + base64.b64encode(f.read()).decode()


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=GH)

    class Srv(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True

    httpd = Srv(('127.0.0.1', PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def base(path='index.html'):
    return 'http://127.0.0.1:%d/%s' % (PORT, path)


def q(path, first=False):
    return base(path) + ('?pans=' + NS if first else '')


def new_ctx(b, errs):
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                        is_mobile=True, has_touch=True)
    with open(os.path.join(GH, 'portal_presence.js'), encoding='utf-8') as f:
        src = f.read()
    patched = src.replace(
        "var BROKERS = [\n    { name: 'TBMQ', url: 'wss://demo.tbmq.io/mqtt', user: 'demo' },\n"
        "    { name: 'EMQX', url: 'wss://broker.emqx.io:8084/mqtt' },\n"
        "    { name: 'HiveMQ', url: 'wss://broker.hivemq.com:8884/mqtt' },\n"
        "    { name: 'Mosquitto', url: 'wss://test.mosquitto.org:8081/mqtt' }\n  ];",
        "var BROKERS = [{ name: 'LOCAL', url: 'ws://127.0.0.1:%d/mqtt' }];" % BROKER_PORT)
    assert patched != src, 'BROKERS 패치 실패'
    ctx.route('**/portal_presence.js', lambda route: route.fulfill(
        status=200, content_type='application/javascript; charset=utf-8', body=patched))
    ctx.add_init_script("window.GZMON_BROKERS=[{name:'LOCAL',url:'ws://127.0.0.1:%d/mqtt'}];" % BROKER_PORT)
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: errs.append(str(e)[:240]))
    return ctx, pg


def register(pg, nick, first=False, pw='pw1234'):
    pg.goto(q('index.html', first), wait_until='domcontentloaded')
    pg.wait_for_timeout(700)
    pg.fill('#gzNickIn', nick)
    pg.click('#gzNickGo')
    try:
        pg.wait_for_function("(function(){var b=document.getElementById('gzPwBox');return !!b && !b.hidden})()", timeout=7000)
        pg.fill('#gzPwIn', pw)
        pg.click('#gzPwGo')
    except Exception:
        pass
    try:
        pg.wait_for_function("!!(window.PortalPresence && window.PortalPresence.me())", timeout=8000)
    except Exception:
        pass
    pg.wait_for_timeout(300)
    return pg.evaluate("!!window.PortalPresence.me()")


def register_admin(pg, first=True):
    pg.goto(q('index.html', first), wait_until='domcontentloaded')
    pg.wait_for_timeout(700)
    pg.fill('#gzNickIn', '석호')
    pg.click('#gzNickGo')
    pg.wait_for_timeout(400)
    pg.fill('#gzPwIn', ADMIN_PW)
    pg.click('#gzPwGo')
    try:
        pg.wait_for_function("!!(window.PortalPresence && window.PortalPresence.me())", timeout=9000)
    except Exception:
        pass
    pg.wait_for_timeout(400)


def wait_bus(pg, extra=900, timeout=20000):
    try:
        pg.wait_for_function("window.PortalPresence && window.PortalPresence.debug().ready > 0", timeout=timeout)
    except Exception:
        pass
    pg.wait_for_timeout(extra)


def open_img_tab(pg, gid):
    if not pg.evaluate("!!document.getElementById('paPanel')"):
        pg.evaluate("window.PortalAdmin.openPanel()")
        pg.wait_for_timeout(450)
    pg.click("[data-pa-tab='img']")
    pg.wait_for_timeout(300)
    pg.click("[data-pa-game='%s']" % gid)
    pg.wait_for_timeout(300)


def select_slot(pg, slot):
    pg.select_option('#paSlotSel', slot)
    pg.wait_for_timeout(300)


def upload_img(pg, path):
    pg.set_input_files('#paImgFile', path)
    pg.wait_for_timeout(1200)


def apply_img_ui(pg, where, grade):
    pg.click('#paImgWhere label:nth-child(%d)' % (2 if where == 'shared' else 1))
    pg.click('#paImgGrade label:nth-child(%d)' % (2 if grade == 'adult' else 1))
    pg.wait_for_timeout(120)
    pg.click('#paImgApply')
    pg.wait_for_timeout(1600)
    return pg.evaluate("(document.getElementById('paImgMsg')||{}).textContent") or ''


def open_game(pg, path, wait_ms=1800):
    pg.goto(q(path), wait_until='domcontentloaded')
    pg.wait_for_timeout(wait_ms)
    try:
        pg.wait_for_function("!!window.SLOT_READY", timeout=8000)
    except Exception:
        pass
    pg.wait_for_timeout(900)


def slot_bg_data(pg, n=63):
    return pg.evaluate("(function(){var x=(window.SLOT_BG||[]).filter(function(i){return i.id===%d})[0];return x?(x.data||'') : ''})()" % n)


def bg_layer_img(pg):
    return pg.evaluate("(function(){var l=document.getElementById('bgLayer');if(!l)return '';return getComputedStyle(l).backgroundImage||l.style.backgroundImage||''})()")


def wait_bg_layer(pg, needle, timeout=6000):
    try:
        pg.wait_for_function("(function(){var l=document.getElementById('bgLayer');if(!l)return false;var s=getComputedStyle(l).backgroundImage||'';return s.indexOf(%s)>=0})()" % json.dumps(needle), timeout=timeout)
        return True
    except Exception:
        return False


def img_ok(pg, url):
    return pg.evaluate("""(u)=>new Promise(function(res){var im=new Image();im.onload=function(){res(im.naturalWidth>0)};im.onerror=function(){res(false)};im.src=u;})""", url)


def main():
    img_a = make_img(os.path.join(TMP, 'slot777_admin_a.jpg'), (150, 30, 70), (255, 210, 60))
    img_b = make_img(os.path.join(TMP, 'slot777_admin_b.jpg'), (20, 110, 140), (250, 120, 30))
    img_g = make_img(os.path.join(TMP, 'slot777_admin_g.jpg'), (40, 140, 60), (240, 240, 200))
    url_a, url_b, url_g = data_url(img_a), data_url(img_b), data_url(img_g)
    httpd = serve()
    broker = local_mqtt.serve(BROKER_PORT)
    errs = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=['--disable-dev-shm-usage', '--disable-gpu', '--disable-software-rasterizer'])

            # ── [정의] 훅 연결 상태 — 파일 정적 확인 ───────────────────────
            print('\n[정의] 관리자 게임 그림 훅 연결 상태')
            for gid in ['strike1945', 'matgo', 'poker7', 'slot777', 'block-duel', 'match3', 'match3-swap',
                        'jigsaw', 'ladder', 'letter', 'shanghai', 'land']:
                txt = open(os.path.join(GH, gid, 'index.html'), encoding='utf-8').read()
                has_admin = '../portal_admin.js' in txt
                has_hook = 'PA_APPLY_IMG' in txt
                if gid == 'strike1945':
                    ck('%s — portal_admin + PA_APPLY_IMG 연결' % gid, has_admin and has_hook, 'admin=%s hook=%s' % (has_admin, has_hook))
                else:
                    ck('%s — portal_admin + PA_APPLY_IMG 연결' % gid, has_admin and has_hook, 'admin=%s hook=%s' % (has_admin, has_hook))

            c_admin, admin = new_ctx(b, errs)
            c_gen, gen = new_ctx(b, errs)

            print('\n[준비] 관리자·일반 사용자')
            register_admin(admin)
            wait_bus(admin, extra=600)
            ck('관리자 로그인', admin.evaluate("window.PortalAdmin.isAdmin()") is True)
            ck('일반 사용자 가입', register(gen, NICK_A, True) is True, NICK_A)
            wait_bus(gen, extra=600)

            # 슬롯 정의 확인
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=600)
            slot63 = admin.evaluate("(function(){var out=null;(window.PortalAdmin.imgSlots.slot777.cats||[]).forEach(function(c){c.slots.forEach(function(s){if(s.id==='bg:63')out=s.name})});return out})()")
            ck('게임 그림 슬롯에 63. 부채 든 소녀 · 궁궐 이 있음', slot63 == '63. 부채 든 소녀 · 궁궐', slot63)

            # ── ① 관리자: 게임 그림 → 한판 777 → bg:63 → 나에게 + 성인용 ──
            print('\n[①] 관리자 — 게임 그림 → 한판 777 → 63번 → 나에게 + 성인용')
            open_img_tab(admin, 'slot777')
            ck('게임 그림 탭 — 한판 777 선택됨',
               admin.evaluate("!!document.querySelector(\"[data-pa-game='slot777'].on\") || (document.querySelector(\"[data-pa-game='slot777']\")||{}).className.indexOf('on')>=0"))
            select_slot(admin, 'bg:63')
            upload_img(admin, img_a)
            ck('그림 고르기 — 준비 안내', '고른 그림' in (admin.evaluate("(document.getElementById('paImgMsg')||{}).textContent") or ''),
               admin.evaluate("(document.getElementById('paImgMsg')||{}).textContent"))
            admin.click('#paImgWhere label:nth-child(1)')
            admin.click('#paImgGrade label:nth-child(2)')
            admin.wait_for_timeout(150)
            admin.screenshot(path=os.path.join(SHOTS, '60-관리자-777-63-적용준비.png'))
            admin.click('#paImgApply')
            admin.wait_for_timeout(1800)
            msg = admin.evaluate("(document.getElementById('paImgMsg')||{}).textContent") or ''
            ck('적용 안내 — 나에게 적용했습니다', '나에게' in msg and '적용했습니다' in msg, msg)
            m63 = admin.evaluate("window.PortalAdmin.imgMap('slot777')['bg:63'] || ''")
            ck('관리자 기기 그림 맵에 bg:63 = 테스트 그림', m63.startswith('data:image/jpeg'), m63[:40])
            its = admin.evaluate("window.PortalAdmin.imgItems('slot777','bg:63').map(function(x){return {src:x.src, grade:x.item.grade, len:x.item.data.length}})")
            ck('이 기기(IndexedDB)에만 저장 — 공용 기록 없음',
               len(its) == 1 and its[0]['src'] == 'device' and its[0]['grade'] == 'adult',
               its)
            admin.screenshot(path=os.path.join(SHOTS, '60b-관리자-777-63-적용후.png'))

            # ── ② 실제 게임 /slot777/ 에서 63번 배경이 바뀐 그림으로 ─────────
            print('\n[②] 실제 게임 페이지 — 63번 배경에 바뀐 그림')
            open_game(admin, 'slot777/index.html')
            ck('게임 페이지에 portal_admin.js + PA_APPLY_IMG 로드됨',
               admin.evaluate("typeof window.PA_APPLY_IMG === 'function' && !!window.PortalAdmin && window.PortalAdmin.pageGame() === 'slot777'"),
               admin.evaluate("String(window.PortalAdmin && window.PortalAdmin.pageGame())"))
            try:
                admin.wait_for_function("(window.PA_IMG_STATE_SLOT777 && window.PA_IMG_STATE_SLOT777.keys.indexOf('bg:63')>=0)", timeout=8000)
            except Exception:
                pass
            st = admin.evaluate("window.PA_IMG_STATE_SLOT777 || null")
            ck('PA_APPLY_IMG 가 bg:63 을 넘김', bool(st) and 'bg:63' in (st or {}).get('keys', []), str(st)[:80])
            m63 = admin.evaluate("window.PortalAdmin.imgMap('slot777')['bg:63'] || ''")
            d63 = slot_bg_data(admin, 63)
            ck('SLOT_BG 63번 그림이 바뀐 테스트 그림(JPEG data)으로 바뀜', d63.startswith('data:image/jpeg') and d63 == m63, d63[:40])
            admin.evaluate("window.SlotUI.applyBg(63)")
            admin.wait_for_timeout(700)
            bg = bg_layer_img(admin)
            ck('#bgLayer 배경이 바뀐 테스트 그림으로 렌더링', 'data:image/jpeg' in bg, bg[:80])
            ck('렌더링된 그림이 실제로 로드됨(자연 크기 있음)', img_ok(admin, m63))
            admin.screenshot(path=os.path.join(SHOTS, '61-관리자-777-게임-63-바뀐그림.png'))

            # 63번 배경을 열고(티켓 해금 대신 저장 파일에 열린 배경으로) 적용해 둔 뒤 새로고침.
            #   ※ 게임 페이지에서 저장 파일을 고치면 pagehide 때 게임이 메모리 값으로 덮어쓴다 — 다른 페이지에서 고친다.
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            admin.wait_for_timeout(400)
            admin.evaluate("""(function(){var s=JSON.parse(localStorage.getItem('hanpan777.save.v3')||'{}');s.collect=s.collect||{};s.collect.unlocked=s.collect.unlocked||[];if(s.collect.unlocked.indexOf(63)<0)s.collect.unlocked.push(63);s.collect.applied=63;localStorage.setItem('hanpan777.save.v3',JSON.stringify(s));})()""")
            open_game(admin, 'slot777/index.html')
            ok_reload = wait_bg_layer(admin, 'data:image/jpeg', timeout=8000)
            ck('새로고침(재접속) 뒤에도 63번 배경 = 바뀐 그림', ok_reload, bg_layer_img(admin)[:80])
            ck('새로고침 뒤 SLOT_BG 63 = 바뀐 그림', slot_bg_data(admin, 63) == m63, slot_bg_data(admin, 63)[:40])
            ck('새로고침 뒤 적용 배경 번호 63 유지', admin.evaluate("JSON.parse(localStorage.getItem('hanpan777.save.v3')).collect.applied") == 63)

            # 릴 심볼 훅도 함께 확인 (sym:S7)
            admin.evaluate("(u)=>window.PortalAdmin.applyImgSlot('slot777','sym:S7',{data:u,w:64,h:64,name:'s7.jpg'},'device','general')", url_g)
            admin.wait_for_timeout(900)
            ck('릴 심볼(777) 그림도 바뀜 — #sym-S7 안에 <image>', admin.evaluate("!!document.querySelector('#sym-S7 image')") is True)
            admin.screenshot(path=os.path.join(SHOTS, '61b-관리자-777-심볼-바뀜.png'))

            # ── ③ 일반 사용자(다른 기기)에게 성인용 그림이 안 보임 ────────────
            print('\n[③] 일반 사용자 — 성인용 변경 그림 미노출')
            open_game(gen, 'slot777/index.html')
            ck('일반 사용자 페이지 — 관리자 아님·성인 미허용',
               gen.evaluate("window.PortalAdmin.isAdmin()") is False and gen.evaluate("window.PortalAdmin.seeAdult()") is False)
            gm = gen.evaluate("window.PortalAdmin.imgMap('slot777')")
            ck('일반 사용자 그림 맵에 bg:63 없음', 'bg:63' not in gm, list(gm.keys())[:6])
            gd63 = slot_bg_data(gen, 63)
            ck('일반 사용자 SLOT_BG 63 = 기본 그림(webp)', (not gd63.startswith('data:image/jpeg')) and gd63.startswith('data:image/'), gd63[:40])
            gen.evaluate("window.SlotUI.applyBg(63)")
            gen.wait_for_timeout(600)
            ck('일반 사용자 #bgLayer = 기본 그림', 'data:image/jpeg' not in bg_layer_img(gen), bg_layer_img(gen)[:80])
            gen.screenshot(path=os.path.join(SHOTS, '62-일반사용자-777-기본그림.png'))

            # ── ④ 이 그림 초기화(기본으로) ─────────────────────────────────
            print('\n[④] 이 그림 초기화(기본으로)')
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=700)
            open_img_tab(admin, 'slot777')
            select_slot(admin, 'bg:63')
            admin.screenshot(path=os.path.join(SHOTS, '63-관리자-초기화-전.png'))
            admin.click('#paImgClear')
            admin.wait_for_timeout(700)
            cmsg = admin.evaluate("(document.getElementById('paImgMsg')||{}).textContent") or ''
            ck('초기화 안내', '기본 그림' in cmsg, cmsg)
            ck('초기화 뒤 그림 맵에 bg:63 없음', 'bg:63' not in admin.evaluate("window.PortalAdmin.imgMap('slot777')"))
            select_slot(admin, 'sym:S7')
            admin.click('#paImgClear')
            admin.wait_for_timeout(500)
            open_game(admin, 'slot777/index.html')
            admin.wait_for_timeout(600)
            cd63 = slot_bg_data(admin, 63)
            ck('초기화 뒤 게임 SLOT_BG 63 = 기본 그림', (not cd63.startswith('data:image/jpeg')) and cd63.startswith('data:image/'), cd63[:40])
            admin.evaluate("window.SlotUI.applyBg(63)")
            admin.wait_for_timeout(600)
            ck('초기화 뒤 게임 #bgLayer = 기본 그림', 'data:image/jpeg' not in bg_layer_img(admin), bg_layer_img(admin)[:80])
            ck('초기화 뒤 릴 심볼(777) 원래 SVG 복원', admin.evaluate("!document.querySelector('#sym-S7 image')") is True)
            admin.screenshot(path=os.path.join(SHOTS, '63b-관리자-초기화후-777-기본그림.png'))

            # ── ⑤ 관리자 로그아웃 뒤 같은 기기 일반 사용자 상태 ──────────────
            print('\n[⑤] 같은 기기 — 관리자 로그아웃 상태에서 성인용 이 기기 그림 미노출')
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=700)
            open_img_tab(admin, 'slot777')
            select_slot(admin, 'bg:63')
            upload_img(admin, img_a)
            msg = apply_img_ui(admin, 'device', 'adult')
            ck('다시 나에게 + 성인용 적용', '적용했습니다' in msg, msg)
            admin.evaluate("window.PortalAdmin.logout()")
            admin.wait_for_timeout(600)
            ck('로그아웃 뒤 관리자 아님', admin.evaluate("window.PortalAdmin.isAdmin()") is False)
            open_game(admin, 'slot777/index.html')
            ck('로그아웃 상태 — seeAdult() false', admin.evaluate("window.PortalAdmin.seeAdult()") is False)
            hm = admin.evaluate("window.PortalAdmin.imgMap('slot777')")
            ck('로그아웃 상태 — 그림 맵에 성인용 bg:63 미노출', 'bg:63' not in hm, hm.get('bg:63', '')[:40])
            ck('로그아웃 상태 — SLOT_BG 63 = 기본 그림', not slot_bg_data(admin, 63).startswith('data:image/jpeg'), slot_bg_data(admin, 63)[:40])
            admin.screenshot(path=os.path.join(SHOTS, '64-로그아웃-후-성인그림-미노출.png'))

            # 다시 관리자로 (세션 복구)
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=600)
            admin.evaluate("window.PortalAdmin.login('%s')" % ADMIN_PW)
            admin.wait_for_timeout(700)
            ck('관리자 재로그인', admin.evaluate("window.PortalAdmin.isAdmin()") is True)

            # ── ⑥ 모두에게(공용) + 성인용 ────────────────────────────────
            print('\n[⑥] 모두에게(공용) + 성인용 — 관리자·성인입장만')
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=700)
            open_img_tab(admin, 'slot777')
            select_slot(admin, 'bg:63')
            upload_img(admin, img_b)
            msg = apply_img_ui(admin, 'shared', 'adult')
            ck('공용 적용 안내 — 모두에게 적용했습니다', '모두에게' in msg and '적용했습니다' in msg, msg)
            admin.wait_for_timeout(2600)   # 공용 게시(0.45초 간격·재게시) 기다림
            sv = admin.evaluate("window.PortalAdmin.imgMap('slot777')['bg:63'] || ''")
            ck('공용 그림 맵에 bg:63 = 두 번째 테스트 그림', sv.startswith('data:image/jpeg'), sv[:40])
            ck('공용 기록은 모두에게(src=shared)·성인용으로 저장',
               ('shared:adult' in admin.evaluate("window.PortalAdmin.imgItems('slot777','bg:63').map(function(x){return x.src+':'+x.item.grade})")),
               admin.evaluate("window.PortalAdmin.imgItems('slot777','bg:63').map(function(x){return x.src+':'+x.item.grade})"))
            open_game(admin, 'slot777/index.html')
            ok_admin_shared = wait_bg_layer(admin, 'data:image/jpeg', timeout=8000)
            ck('관리자 게임 화면 — 공용 성인용 그림 렌더링', ok_admin_shared and slot_bg_data(admin, 63) == sv, bg_layer_img(admin)[:60])
            admin.screenshot(path=os.path.join(SHOTS, '65-모두에게-성인용-관리자-777.png'))

            open_game(gen, 'slot777/index.html')
            gen.wait_for_timeout(900)
            ck('일반 사용자(다른 기기) — 공용 성인용 그림 미노출', 'bg:63' not in gen.evaluate("window.PortalAdmin.imgMap('slot777')"),
               gen.evaluate("window.PortalAdmin.imgMap('slot777')['bg:63'] || ''")[:40])
            ck('일반 사용자 SLOT_BG 63 = 기본 그림(공용 성인용 무시)', not slot_bg_data(gen, 63).startswith('data:image/jpeg'), slot_bg_data(gen, 63)[:40])
            gen.screenshot(path=os.path.join(SHOTS, '66-모두에게-성인용-일반사용자-777.png'))

            # 성인입장 권한을 주면 보인다
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=600)
            admin.evaluate("window.PortalAdmin.setPerm('%s','adult',true)" % NICK_A)
            admin.wait_for_timeout(1200)
            gen.wait_for_timeout(600)
            try:
                gen.wait_for_function("window.PortalAdmin.seeAdult && window.PortalAdmin.seeAdult() === true", timeout=6000)
            except Exception:
                pass
            open_game(gen, 'slot777/index.html')
            ck('성인입장 권한자 — seeAdult() true', gen.evaluate("window.PortalAdmin.seeAdult()") is True)
            ck('성인입장 권한자 — 공용 성인용 bg:63 을 받음', gen.evaluate("window.PortalAdmin.imgMap('slot777')['bg:63'] || ''") == sv,
               gen.evaluate("window.PortalAdmin.imgMap('slot777')['bg:63'] || ''")[:40])
            gen.evaluate("window.SlotUI.applyBg(63)")
            gen.wait_for_timeout(700)
            ck('성인입장 권한자 게임 화면 — 공용 그림 렌더링', 'data:image/jpeg' in bg_layer_img(gen), bg_layer_img(gen)[:60])
            gen.screenshot(path=os.path.join(SHOTS, '67-성인입장-권한자-공용그림-777.png'))

            # 공용 정리(다른 시험에 남지 않게) — bg:63 초기화
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=600)
            admin.evaluate("window.PortalAdmin.clearImgSlot('slot777','bg:63');window.PortalAdmin.clearImgSlot('slot777','sym:S7')")
            admin.wait_for_timeout(1800)

            # ── ⑦ 다른 게임 실제 반영 대조 ────────────────────────────────
            print('\n[⑦] 다른 게임 — 게임 그림 실제 반영')
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=600)

            def apply_api(gm, sl, u):
                return admin.evaluate("([g,s,u])=>window.PortalAdmin.applyImgSlot(g,s,{data:u,w:300,h:400,name:'t.jpg'},'device','general')",
                                      [gm, sl, u])

            apply_api('poker7', 'back', url_g); admin.wait_for_timeout(150)
            apply_api('poker7', 'deck', url_g); admin.wait_for_timeout(150)
            apply_api('poker7', 'bg:13', url_g); admin.wait_for_timeout(300)
            admin.goto(q('poker7/index.html'), wait_until='domcontentloaded'); wait_bus(admin, extra=700)
            ck('7포커 — 카드 뒷면 규칙·변수 반영',
               admin.evaluate("!!document.getElementById('paP7BackCss') && getComputedStyle(document.documentElement).getPropertyValue('--pa-cardback').indexOf('data:image/jpeg')>=0"))
            ck('7포커 — 카드 시트(--deck) 반영',
               'data:image/jpeg' in admin.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--deck')"))
            ck('7포커 — 배경 13번(--bga-13) 반영',
               admin.evaluate("!!document.getElementById('paP7BgCss') && document.getElementById('paP7BgCss').textContent.indexOf('--bga-13')>=0"))
            admin.screenshot(path=os.path.join(SHOTS, '68-7포커-게임그림-반영.png'))

            apply_api('match3-swap', 'gem:2', url_g); admin.wait_for_timeout(150)
            apply_api('match3-swap', 'bg:4', url_g); admin.wait_for_timeout(300)
            admin.goto(q('match3-swap/index.html'), wait_until='domcontentloaded'); wait_bus(admin, extra=1900)
            admin.wait_for_timeout(900)
            st2 = admin.evaluate("window.PA_IMG_STATE || null")
            ck('Match3 스왑형 — 보석 그림 반영', bool(st2) and st2.get('gems', [False, False])[1] is True, str(st2)[:120])
            ck('Match3 스왑형 — 배경 슬롯 반영', bool(st2) and ('bg:4' in st2.get('keys', [])), str(st2)[:120])
            admin.screenshot(path=os.path.join(SHOTS, '69-match3스왑-게임그림-반영.png'))

            apply_api('letter', 'design:spring', url_g); admin.wait_for_timeout(300)
            admin.goto(q('letter/index.html'), wait_until='domcontentloaded'); wait_bus(admin, extra=900)
            ck('편지지 — 디자인(봄·벚꽃) 반영',
               admin.evaluate("(typeof ART!=='undefined' && (ART['spring']||'').indexOf('data:image/jpeg')===0)") is True,
               admin.evaluate("String(typeof ART!=='undefined' ? (ART['spring']||'').slice(0,30) : 'no ART')"))
            ck('편지지 — 게임 페이지로 인식(PAGE_GAME=letter)', admin.evaluate("window.PortalAdmin.pageGame()") == 'letter',
               admin.evaluate("String(window.PortalAdmin.pageGame())"))
            admin.screenshot(path=os.path.join(SHOTS, '70-편지지-게임그림-반영.png'))

            apply_api('matgo', 'card:1-gwang-0', url_g); admin.wait_for_timeout(150)
            apply_api('matgo', 'bg:3', url_g); admin.wait_for_timeout(300)
            admin.goto(q('matgo/index.html'), wait_until='domcontentloaded'); wait_bus(admin, extra=700)
            ck('맞고 — 화투패 그림 반영',
               admin.evaluate("(function(){var im=document.querySelector('#cd-1-gwang-0 image');return !!im && (im.getAttribute('href')||'').indexOf('data:image/jpeg')===0})()") is True)
            ck('맞고 — 배경 반영', admin.evaluate("(window.HP.BG[2]||'').indexOf('data:image/jpeg')===0") is True)

            # 정리 (이 시험의 기기 저장분)
            admin.goto(q('index.html'), wait_until='domcontentloaded')
            wait_bus(admin, extra=500)
            for gm, sl in [('poker7', 'back'), ('poker7', 'deck'), ('poker7', 'bg:13'), ('match3-swap', 'gem:2'),
                           ('match3-swap', 'bg:4'), ('letter', 'design:spring'), ('matgo', 'card:1-gwang-0'), ('matgo', 'bg:3')]:
                admin.evaluate("window.PortalAdmin.clearImgSlot('%s','%s')" % (gm, sl))
                admin.wait_for_timeout(120)

            ck('페이지 자바스크립트 오류 없음', not errs, '; '.join(errs[:3]))
            c_admin.close(); c_gen.close()
            b.close()
    finally:
        try:
            broker.srv.close()
        except Exception:
            pass
        httpd.shutdown()

    ok = sum(1 for c in CHECKS if c['pass'])
    print('\n결과: %d/%d 통과' % (ok, len(CHECKS)))
    bad = [c for c in CHECKS if not c['pass']]
    if bad:
        print('실패:')
        for c in bad:
            print('  ✗', c['name'], '—', c['detail'])
    json.dump(CHECKS, open(os.path.join(TMP, 'admin_gameimg_slot777_result.json'), 'w'), ensure_ascii=False, indent=1)
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
