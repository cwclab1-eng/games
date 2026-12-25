#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🎨 이미지 셋(일반용·성인용) 일괄 적용 — 실브라우저 E2E (390×844)

  python3 work/gh_games/_tests/test_image_sets.py

검사 항목
  · 셋 정의 — 게임별 성인용 셋 슬롯 수와 파일이 실제로 있는지
  · ① 일반용 셋 일괄 적용(기본 그림으로 되돌리기)
  · ② 성인용 셋 일괄 적용 — 관리자·성인입장 권한자 vs 일반 사용자 분리
  · ③ 셋 적용 후 개별 슬롯만 따로 바꾸기(개별이 셋보다 우선)
  · 셋 있는 게임 전체(777·7포커·Match3 두 판) 한 번에 적용
  · 화면 캡처 390×844

바깥 공개 MQTT 브로커로 나갈 수 없는 환경이라, 시험용 로컬 브로커(_tests/local_mqtt.py)를
띄우고 portal_presence.js 응답에서 BROKERS 목록만 그쪽으로 바꿔 끼운다.
게임·포털이 쓰는 공용 저장 경로(보존 메시지)는 그대로다.
"""
import os, sys, time, json, random, string, threading, http.server, socketserver, functools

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

PORT = 8824
BROKER_PORT = 9027
NS = 's' + ''.join(random.choice(string.ascii_lowercase) for _ in range(6))
NICK_A = 'S' + ''.join(random.choice('0123456789') for _ in range(5))
NICK_B = 'T' + ''.join(random.choice('0123456789') for _ in range(5))
ADMIN_PW = '@@lovediary0405'
CHECKS = []


def ck(name, cond, detail=''):
    CHECKS.append({'name': name, 'pass': bool(cond), 'detail': str(detail)[:300]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('  — ' + str(detail)[:180] if detail else ''))
    return bool(cond)


def make_img(path, color, accent):
    im = Image.new('RGB', (1200, 800), color)
    d = ImageDraw.Draw(im)
    for i in range(0, 1200, 80):
        d.line([(i, 0), (i, 800)], fill=accent, width=12)
    d.ellipse([420, 200, 780, 560], fill=(255, 245, 210))
    im.save(path, 'JPEG', quality=88)
    return path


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
    # 공개 브로커 대신 시험용 로컬 브로커를 쓰게 한다(게임·포털 코드는 그대로)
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


def open_panel(pg):
    if not pg.evaluate("!!document.getElementById('paPanel')"):
        pg.evaluate("window.PortalAdmin.openPanel()")
        pg.wait_for_timeout(450)


def pick_game(pg, gid):
    open_panel(pg)
    pg.click("[data-pa-game='%s']" % gid)
    pg.wait_for_timeout(250)


def apply_set(pg, gid, kind, shared):
    """kind: 'adult' | 'general' """
    pick_game(pg, gid)
    pg.click("#paSets [data-pa-set='%s']" % kind)
    pg.wait_for_timeout(250)
    pg.click('#paSets #paSetWhere label:nth-child(%d)' % (2 if shared else 1))
    pg.wait_for_timeout(120)
    pg.click('#paSets #paSetThis')
    pg.wait_for_timeout(900)
    return pg.evaluate("(document.getElementById('paSetMsg')||{}).textContent") or ''


def apply_set_all(pg, kind, shared):
    open_panel(pg)
    pg.click("#paSets [data-pa-set='%s']" % kind)
    pg.wait_for_timeout(200)
    pg.click('#paSets #paSetWhere label:nth-child(%d)' % (2 if shared else 1))
    pg.wait_for_timeout(120)
    pg.click('#paSets #paSetAll')
    pg.wait_for_timeout(1200)
    return pg.evaluate("(document.getElementById('paSetMsg')||{}).textContent") or ''


def state(pg):
    return pg.evaluate("""(function(){
      var games = ['slot777','poker7','match3','match3-swap'];
      var out = {};
      games.forEach(function(g){
        var L = window.PortalAdmin.setLayer(g);
        out[g] = { layer: L, map: window.PortalAdmin.imgMap(g),
                   cover: (window.PortalAdmin.findBg(g)||{}).src || '' };
      });
      return out;
    })()""")


def load(pg, path):
    pg.goto(q(path), wait_until='domcontentloaded')
    pg.wait_for_timeout(1600)


def main():
    img_slot = make_img(os.path.join(TMP, 'set_slot.jpg'), (40, 120, 200), (250, 220, 60))
    httpd = serve()
    broker = local_mqtt.serve(BROKER_PORT)
    errs = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            c_admin, admin = new_ctx(b, errs)
            c_gen, gen = new_ctx(b, errs)
            c_ad, ad = new_ctx(b, errs)

            # ── 셋 정의 확인 ─────────────────────────────────────
            print('\n[정의] 이미지 셋 데이터')
            admin.goto(q('index.html', True), wait_until='domcontentloaded')
            admin.wait_for_timeout(1200)
            sets = admin.evaluate("window.PortalAdmin.sets")
            ck('셋 정의가 6개 게임에 있음', sorted(sets.keys()) == ['land', 'match3', 'match3-swap', 'poker7', 'shanghai', 'slot777'], sorted(sets.keys()))
            counts = {g: len(sets[g]['adult']['slots']) for g in sets}
            ck('land 성인용 10장', counts['land'] == 10, counts['land'])
            ck('shanghai 성인용 12장', counts['shanghai'] == 12, counts['shanghai'])
            ck('slot777 성인용 40장', counts['slot777'] == 40, counts['slot777'])
            ck('poker7 성인용 48장', counts['poker7'] == 48, counts['poker7'])
            ck('match3 성인용 20장', counts['match3'] == 20, counts['match3'])
            ck('match3-swap 성인용 30장', counts['match3-swap'] == 30, counts['match3-swap'])
            missing = []
            for g in sets:
                for slot, path in sets[g]['adult']['slots'].items():
                    if not os.path.exists(os.path.join(GH, path)):
                        missing.append(path)
            ck('성인용 셋 파일 전부 존재', not missing, missing[:3])
            url0 = admin.evaluate("window.PortalAdmin.setSampleUrls('slot777','adult',1)[0]")
            ck('셋 그림 주소가 실주소(http)로 펼쳐짐', url0.startswith('http://127.0.0.1:%d/portal_sets/adult/slot777/' % PORT), url0)

            # ── 세 사용자 ─────────────────────────────────────────
            print('\n[준비] 관리자·일반·성인입장 사용자')
            register_admin(admin)
            ck('관리자 로그인', admin.evaluate("window.PortalAdmin.isAdmin()") is True)
            ck('일반 사용자 가입', register(gen, NICK_A, True) is True, NICK_A)
            ck('성인입장 사용자 가입', register(ad, NICK_B, True) is True, NICK_B)
            admin.evaluate("window.PortalAdmin.setPerm('%s','adult',true)" % NICK_B)
            admin.wait_for_timeout(700)
            ck('성인입장 권한이 그 사용자에게 전달됨',
               ad.evaluate("window.PortalAdmin.seeAdult()") is True,
               ad.evaluate("JSON.stringify(window.PortalAdmin.permOf('%s'))" % NICK_B))

            st = state(gen)
            ck('처음에는 셋 없음(기본 그림)', st['match3']['layer'] is None and 'bg:1' not in st['match3']['map'], st['match3']['layer'])

            # ── ① 성인용 셋 · 나에게 ──────────────────────────────
            print('\n[①] 성인용 셋 — 나에게(이 기기만)')
            msg = apply_set(admin, 'match3', 'adult', False)
            ck('적용 안내 문구', '성인용' in msg and '나에게' in msg, msg)
            m_admin = state(admin)['match3']
            ck('관리자 기기에는 성인용 셋이 걸림',
               m_admin['map'].get('bg:1', '').endswith('/portal_sets/adult/match3/1.webp'), m_admin['map'].get('bg:1'))
            ck('나에게 적용이라 공용 cfg 는 비어 있음',
               admin.evaluate("JSON.stringify((window.PortalAdmin.setLayer('match3')||{}).src)") == '"device"',
               admin.evaluate("JSON.stringify(window.PortalAdmin.setLayer('match3'))"))
            load(gen, 'index.html')
            ck('다른 기기(일반 사용자)에는 영향 없음', 'bg:1' not in state(gen)['match3']['map'])

            # ── ①-b 일반용 셋으로 되돌리기(나에게) ─────────────────
            msg = apply_set(admin, 'match3', 'general', False)
            ck('일반용 되돌리기 안내', '일반용' in msg, msg)
            ck('되돌리면 기본 그림', 'bg:1' not in state(admin)['match3']['map'])

            # ── ② 성인용 셋 · 모두에게 (권한 분리) ─────────────────
            print('\n[②] 성인용 셋 — 모두에게(관리자·성인입장 vs 일반)')
            msg = apply_set(admin, 'match3', 'adult', True)
            ck('모두에게 적용 안내', '모두에게' in msg, msg)
            admin.wait_for_timeout(1200)
            load(gen, 'index.html')
            load(ad, 'index.html')
            a_gen = state(gen)['match3']
            a_ad = state(ad)['match3']
            a_admin = state(admin)['match3']
            ck('관리자에게 성인용 셋 적용',
               a_admin['map'].get('bg:1', '').endswith('/portal_sets/adult/match3/1.webp'), a_admin['map'].get('bg:1'))
            ck('성인입장 권한자에게 성인용 셋 적용',
               a_ad['map'].get('bg:1', '').endswith('/portal_sets/adult/match3/1.webp'), a_ad['map'].get('bg:1'))
            ck('일반 사용자에게는 성인용 셋이 안 보임', 'bg:1' not in a_gen['map'], a_gen['map'].get('bg:1'))
            ck('일반 사용자 셋 상태는 성인용만(일반용 없음)',
               a_gen['layer'] and a_gen['layer']['adult'] == 'adult' and not a_gen['layer']['general'], a_gen['layer'])
            ck('일반 사용자 포털에는 성인용 셋 대표 그림이 안 붙음', a_gen['cover'] == '', a_gen['cover'])
            ck('관리자 포털 카드에는 성인용 셋 대표 그림', a_admin['cover'] == 'set', a_admin['cover'])
            ck('성인입장 포털 카드에도 성인용 셋 대표 그림', a_ad['cover'] == 'set', a_ad['cover'])

            # 실제 게임 화면에서도 다른지
            load(gen, 'match3/index.html')
            load(ad, 'match3/index.html')
            for pg in (gen, ad):
                try:
                    pg.click("text=혼자 하기 · 무한 점수", timeout=4000)
                except Exception:
                    pass
                pg.wait_for_timeout(1200)
            g_bg = gen.evaluate("(window.PA_IMG_STATE && window.PA_IMG_STATE.bg0) || ''")
            a_bg = ad.evaluate("(window.PA_IMG_STATE && window.PA_IMG_STATE.bg0) || ''")
            ck('일반 사용자 게임 화면 = 기본 그림', 'portal_sets/adult' not in g_bg, g_bg[:60])
            ck('성인입장 게임 화면 = 성인용 셋 그림', 'portal_sets/adult/match3/1.webp' in a_bg, a_bg[:80])
            ck('성인입장 게임 화면 그림이 실제로 로드됨',
               ad.evaluate("""new Promise(function(res){var im=new Image();im.onload=function(){res(im.naturalWidth>0)};im.onerror=function(){res(false)};im.src=window.PA_IMG_STATE.bg0;})"""))
            gen.screenshot(path=os.path.join(SHOTS, '30-셋-일반사용자-match3.png'))
            ad.screenshot(path=os.path.join(SHOTS, '31-셋-성인입장-match3.png'))

            # ── ③ 셋 적용 뒤 개별 슬롯만 바꾸기 ───────────────────
            print('\n[③] 셋 적용 뒤 개별 슬롯 수정')
            pick_game(admin, 'match3')
            admin.click("[data-pa-tab='img']")
            admin.wait_for_timeout(300)
            admin.select_option('#paSlotSel', 'bg:3')
            admin.wait_for_timeout(250)
            admin.set_input_files('#paImgFile', img_slot)
            admin.wait_for_timeout(900)
            admin.click('#paImgWhere label:nth-child(2)')
            admin.click('#paImgGrade label:nth-child(1)')
            admin.wait_for_timeout(120)
            admin.click('#paImgApply')
            admin.wait_for_timeout(1500)
            ck('개별 그림 적용 안내', '적용했습니다' in (admin.evaluate("(document.getElementById('paImgMsg')||{}).textContent") or ''),
               admin.evaluate("(document.getElementById('paImgMsg')||{}).textContent"))
            m = state(admin)['match3']['map']
            ck('개별로 바꾼 슬롯은 개별 그림', m.get('bg:3', '').startswith('data:image'), m.get('bg:3', '')[:40])
            ck('나머지 슬롯은 성인용 셋 그대로', m.get('bg:1', '').endswith('/portal_sets/adult/match3/1.webp'), m.get('bg:1'))
            load(gen, 'index.html')
            gm = state(gen)['match3']['map']
            ck('일반 사용자도 개별 그림은 봄', gm.get('bg:3', '').startswith('data:image'), gm.get('bg:3', '')[:40])
            ck('일반 사용자에게 성인용 셋은 여전히 안 보임', 'bg:1' not in gm)
            admin.screenshot(path=os.path.join(SHOTS, '32-셋-패널-개별수정.png'))

            # ── ④ 일반용 셋으로 전체 되돌리기 ──────────────────────
            print('\n[④] 일반용 셋 — 모두에게(되돌리기)')
            msg = apply_set(admin, 'match3', 'general', True)
            ck('되돌리기 안내', '일반용' in msg and '모두에게' in msg, msg)
            admin.wait_for_timeout(900)
            load(gen, 'index.html')
            load(ad, 'index.html')
            ck('일반 사용자 — 셋 없음', 'bg:1' not in state(gen)['match3']['map'])
            ck('성인입장 — 셋 없음', 'bg:1' not in state(ad)['match3']['map'])
            ck('셋을 걷으면 그 전 개별 그림도 셋에 밀림', 'bg:3' not in state(gen)['match3']['map'],
               state(gen)['match3']['map'].get('bg:3', '')[:40])

            # ── ⑤ 셋 있는 게임 모두 ────────────────────────────────
            print('\n[⑤] 셋 있는 게임 모두에 성인용 적용')
            msg = apply_set_all(admin, 'adult', True)
            ck('전체 적용 안내', '적용했습니다' in msg, msg)
            admin.wait_for_timeout(1500)
            load(ad, 'index.html')
            s_ad = state(ad)
            for gid, slot, path in [('slot777', 'bg:30', 'portal_sets/adult/slot777/30.webp'),
                                    ('poker7', 'bg:101', 'portal_sets/adult/poker7/101.webp'),
                                    ('match3', 'bg:1', 'portal_sets/adult/match3/1.webp'),
                                    ('match3-swap', 'bg:1', 'portal_sets/adult/match3-swap/1.webp')]:
                ck('%s 성인용 셋 적용' % gid, s_ad[gid]['map'].get(slot, '').endswith(path), s_ad[gid]['map'].get(slot, '')[-42:])
            ck('포털 카드 그림도 셋 대표 그림', s_ad['slot777']['cover'] == 'set' and s_ad['poker7']['cover'] == 'set', s_ad['slot777']['cover'])
            load(gen, 'index.html')
            ck('일반 사용자 포털 카드에는 셋 그림 없음', state(gen)['slot777']['cover'] == '', state(gen)['slot777']['cover'])

            # 게임 화면 — 777
            load(ad, 'slot777/index.html')
            bgs = ad.evaluate("(function(){var m=(window.SLOT_BG||[]).filter(function(x){return x.id===30})[0];return m?m.data:''})()")
            ck('777 게임 화면 배경 30번 = 성인용 셋', 'portal_sets/adult/slot777/30.webp' in bgs, bgs[:70])
            ad.screenshot(path=os.path.join(SHOTS, '33-셋-성인입장-slot777.png'))
            load(gen, 'slot777/index.html')
            bgs2 = gen.evaluate("(function(){var m=(window.SLOT_BG||[]).filter(function(x){return x.id===30})[0];return m?m.data:''})()")
            ck('777 일반 사용자 = 기본 그림', 'portal_sets/adult' not in bgs2, bgs2[:50])
            gen.screenshot(path=os.path.join(SHOTS, '34-셋-일반사용자-slot777.png'))

            # 7포커 테이블 — 배경이 크게 보이는 화면
            load(gen, 'poker7/index.html')
            try:
                gen.click('#btnStart', timeout=4000)
            except Exception:
                pass
            gen.wait_for_timeout(1500)
            gen.screenshot(path=os.path.join(SHOTS, '38-셋-일반사용자-poker7.png'))
            load(ad, 'poker7/index.html')
            try:
                ad.click('#btnStart', timeout=4000)
            except Exception:
                pass
            ad.wait_for_timeout(1500)
            ad.screenshot(path=os.path.join(SHOTS, '39-셋-성인입장-poker7.png'))

            load(admin, 'index.html')
            pick_game(admin, 'slot777')
            admin.wait_for_timeout(600)
            admin.screenshot(path=os.path.join(SHOTS, '35-셋-관리자-패널-전체적용.png'))
            admin.evaluate("(document.querySelector('#paPanel .paSheet')||{scrollTop:0}).scrollTop=0")
            admin.wait_for_timeout(300)
            admin.screenshot(path=os.path.join(SHOTS, '36-셋-관리자-패널-상단.png'))
            pick_game(admin, 'match3')
            admin.wait_for_timeout(400)
            admin.screenshot(path=os.path.join(SHOTS, '37-셋-관리자-패널-match3.png'))

            ck('페이지 자바스크립트 오류 없음', not errs, errs[:2])
            c_admin.close(); c_gen.close(); c_ad.close()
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
    json.dump(CHECKS, open(os.path.join(TMP, 'image_sets_result.json'), 'w'), ensure_ascii=False, indent=1)
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
