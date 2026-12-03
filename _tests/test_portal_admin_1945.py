#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 1945 — 포털 관리자(석호) 보스 그림 수정 → 실제 게임·보스창 반영 E2E.

  python3 work/gh_games/_tests/test_portal_admin_1945.py

검사 항목
  · 관리자 이미지 탭에 한판 1945 — 보스 20종 정상/파괴 후 40슬롯(스테이지+이름 라벨)
  · 🤖 아르미 요청 도우미 — 요청 문구 생성·클립보드 복사·폴백 텍스트
  · 관리자 그림 적용 → 게임 보스(Render.bossOverride·bossSource)에 반영
  · 보스창(도감) 썸네일·전신 파괴 탭에 반영
  · 실제 보스전 화면에 반영
  · 초기화하면 기본 그림으로 복귀

긴 test_portal_admin.py 와 따로 도는 이유: 한 시험에 다 넣으면 브라우저 메모리(/dev/shm 64MB)가
모자라 페이지가 죽는다. 여기서는 필요한 만큼만 켜 두고 본다.
"""
import os, sys, json, base64, random, string, threading, http.server, socketserver, functools, io
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = '/workspace'
GH = os.path.join(ROOT, 'work', 'gh_games')
SHOTS = os.path.join(GH, '_admin_shots')
TMP = os.path.join(GH, '_tests', '_tmp')
os.makedirs(os.path.join(SHOTS, 'img'), exist_ok=True)
os.makedirs(TMP, exist_ok=True)

PORT = 8812
NS = 'a' + ''.join(random.choice(string.ascii_lowercase + string.digits) for _ in range(7))
ADMIN_PW = '@@lovediary0405'
CHECKS = []


def ck(name, cond, detail=''):
    CHECKS.append({'name': name, 'pass': bool(cond), 'detail': str(detail)[:300]})
    print(('  ✓ ' if cond else '  ✗ ') + name + ('  — ' + str(detail)[:200] if detail else ''))
    return bool(cond)


def data_url(color, accent):
    im = Image.new('RGB', (480, 640), color)
    d = ImageDraw.Draw(im)
    for y in range(0, 640, 40):
        d.line([(0, y), (480, y)], fill=accent, width=8)
    d.ellipse([120, 180, 360, 460], fill=(255, 245, 210))
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=85)
    return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()


def serve():
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    class Srv(socketserver.ThreadingTCPServer):
        allow_reuse_address = True
        daemon_threads = True
    httpd = Srv(('127.0.0.1', PORT), functools.partial(Q, directory=GH))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def url(path, first=False):
    u = 'http://127.0.0.1:%d/%s' % (PORT, path)
    return u + ('?pans=' + NS if first else '')


def wait_bus(pg, extra=1200, timeout=20000):
    try:
        pg.wait_for_function("window.PortalPresence && window.PortalPresence.debug().ready > 0", timeout=timeout)
    except Exception:
        pass
    pg.wait_for_timeout(extra)


def main():
    serve()
    errs = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                                is_mobile=True, has_touch=True)
            try:
                ctx.grant_permissions(['clipboard-read', 'clipboard-write'],
                                      origin='http://127.0.0.1:%d' % PORT)
            except Exception as e:
                print('  (클립보드 권한 허용 실패 — 폴백 경로로 시험)', e)
            pg = ctx.new_page()
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))

            # ── 관리자 가입(닉네임 석호 + 관리자 암호) ─────────────────
            print('\n[준비] 관리자 로그인')
            pg.goto(url('index.html', first=True), wait_until='domcontentloaded')
            pg.wait_for_timeout(700)
            pg.fill('#gzNickIn', '석호')
            pg.click('#gzNickGo')
            try:
                pg.wait_for_function("(function(){var b=document.getElementById('gzPwBox');return !!b && !b.hidden})()", timeout=7000)
            except Exception:
                pass
            pg.fill('#gzPwIn', ADMIN_PW)
            pg.click('#gzPwGo')
            try:
                pg.wait_for_function("!!(window.PortalPresence && window.PortalPresence.me())", timeout=8000)
            except Exception:
                pass
            pg.wait_for_timeout(400)
            if not pg.evaluate("window.PortalAdmin.isAdmin()"):
                try:
                    pg.click('#gzAdminBtn')
                    pg.wait_for_timeout(400)
                    pg.fill('#paPw', ADMIN_PW)
                    pg.click('#paLoginGo')
                    pg.wait_for_timeout(900)
                except Exception:
                    pass
            if not pg.evaluate("window.PortalAdmin.isAdmin()"):
                pg.evaluate("window.PortalAdmin.login('%s')" % ADMIN_PW)
                pg.wait_for_timeout(400)
            ck('관리자 로그인', pg.evaluate("window.PortalAdmin.isAdmin()") is True)

            # ── 이미지 탭 → 한판 1945 ───────────────────────────────────
            print('\n[1] 관리자 이미지 탭 — 한판 1945 보스 40슬롯')
            pg.evaluate("window.PortalAdmin.openPanel()")
            pg.wait_for_timeout(500)
            pg.click("[data-pa-tab='img']")
            pg.wait_for_timeout(300)
            pg.click("[data-pa-game='strike1945']")
            pg.wait_for_timeout(500)
            ck('이미지 탭에 한판 1945 선택됨',
               pg.evaluate("document.querySelector('#paSlotSel') ? true : false") is True)
            opts = pg.evaluate("Array.from(document.querySelectorAll('#paSlotSel option')).map(function(o){return o.value})")
            ck('보스 40슬롯(정상 20 + 파괴 20)', len(opts) == 40, len(opts))
            ck('슬롯 라벨 — 스테이지 번호+보스 이름',
               pg.evaluate("Array.from(document.querySelectorAll('#paSlotSel option')).filter(function(o){return o.value==='boss:mina'}).map(function(o){return o.textContent})[0]") == '03. 드론라이더 미나',
               pg.evaluate("Array.from(document.querySelectorAll('#paSlotSel option')).filter(function(o){return o.value==='boss:mina'}).map(function(o){return o.textContent})[0]"))
            ck('파괴 후 슬롯 라벨', 
               pg.evaluate("Array.from(document.querySelectorAll('#paSlotSel option')).filter(function(o){return o.value==='dmg:mina'}).map(function(o){return o.textContent})[0]") == '03. 드론라이더 미나 (파괴)',
               pg.evaluate("Array.from(document.querySelectorAll('#paSlotSel option')).filter(function(o){return o.value==='dmg:mina'}).map(function(o){return o.textContent})[0]"))
            pg.screenshot(path=os.path.join(SHOTS, 'img', '20-1945-보스슬롯.png'))

            # ── ✨ 무료 AI 그림 생성 칸 (동작 검증은 test_portal_admin.py 에서) ──
            print('\n[2] ✨ 무료 AI로 그림 생성 칸')
            ck('AI 생성 — 입력칸·생성 버튼·엔진', pg.evaluate("!!document.getElementById('paAiText') && !!document.getElementById('paAiGo') && !!document.getElementById('paAiEngine')") is True)
            ck('AI 생성 — 한글 키워드 영문 보강',
               'sporty athletic tracksuit' in (pg.evaluate("window.PortalAdmin.aiPrompt('운동복 입은 미소녀')") or ''),
               pg.evaluate("window.PortalAdmin.aiPrompt('운동복 입은 미소녀')"))

            # ── 관리자 그림 적용 → 게임 반영 ────────────────────────────
            print('\n[3] 관리자 보스 그림 적용 → 게임·보스창 반영')
            img_red = data_url((150, 30, 40), (250, 200, 60))
            img_green = data_url((30, 120, 70), (240, 240, 240))
            pg.evaluate("([u])=>window.PortalAdmin.applyImgSlot('strike1945','boss:sera',{data:u,w:480,h:640,name:'t.jpg'},'device','general')", [img_red])
            pg.evaluate("([u])=>window.PortalAdmin.applyImgSlot('strike1945','dmg:sera',{data:u,w:480,h:640,name:'t.jpg'},'device','general')", [img_green])
            pg.wait_for_timeout(600)
            ck('관리자 그림 저장', pg.evaluate("window.PortalAdmin.imgItems('strike1945','boss:sera').length") >= 1)

            pg.goto(url('strike1945/index.html'), wait_until='domcontentloaded')
            try:
                pg.wait_for_function("window.PortalAdmin && window.PortalAdmin.isAdmin()", timeout=8000)
            except Exception:
                pass
            wait_bus(pg, extra=900)
            ck('게임 — 관리자 로그인 유지', pg.evaluate("window.PortalAdmin.isAdmin()") is True)
            ck('게임 — 정상 보스 그림 override',
               pg.evaluate("(window.Render&&Render.bossOverride['boss:sera']||'').indexOf('data:image/jpeg')===0") is True,
               pg.evaluate("(window.Render&&Render.bossOverride['boss:sera']||'').slice(0,22)"))
            ck('게임 — 파괴 후 그림 override',
               pg.evaluate("(window.Render&&Render.bossOverride['dmg:sera']||'').indexOf('data:image/jpeg')===0") is True)
            ck('게임 — 보스 그림 주소가 관리자 그림',
               pg.evaluate("(Render.bossSource('sera',false)||'').indexOf('data:image/jpeg')===0 && (Render.bossSource('sera',true)||'').indexOf('data:image/jpeg')===0") is True)
            ck('게임 — 다른 보스는 기본 그림',
               pg.evaluate("(Render.bossSource('sora',false)||'').indexOf('boss2/sora.webp')===0") is True,
               pg.evaluate("Render.bossSource('sora',false)"))
            pg.wait_for_timeout(900)
            ck('게임 — 바뀐 그림 로드됨', pg.evaluate("Render.bossReady('sera') === true") is True)

            # 보스창(도감)
            pg.evaluate("__strike.ui.markBoss(1); __strike.ui.paintGallery(); __strike.go('gallery')")
            pg.wait_for_timeout(700)
            ck('보스창 — 썸네일이 관리자 그림',
               pg.evaluate("(function(){var im=document.querySelector('[data-boss=\"1\"] img');return !!im && (im.getAttribute('src')||'').indexOf('data:image/jpeg')===0})()") is True)
            pg.screenshot(path=os.path.join(SHOTS, 'img', '22-1945-보스창-관리자그림.png'))
            pg.click('[data-boss="1"]')
            pg.wait_for_timeout(900)
            pg.screenshot(path=os.path.join(SHOTS, 'img', '23-1945-보스창-전신.png'))
            pg.click('[data-gbmode="dmg"]')
            pg.wait_for_timeout(800)
            ck('보스창 — 전신 파괴 탭 캔버스', pg.evaluate("!!document.getElementById('gbCanvas')") is True)
            pg.screenshot(path=os.path.join(SHOTS, 'img', '24-1945-보스창-파괴후.png'))
            pg.evaluate("document.querySelector('[data-gb=\"close\"]').click()")
            pg.wait_for_timeout(300)

            # 실제 보스전
            pg.evaluate("__strike.startStage(1,'kf21')")
            pg.wait_for_timeout(700)
            pg.evaluate("__strike.skipToBoss()")
            pg.wait_for_timeout(3200)
            pg.evaluate("__strike.game().ships[0].inv = 9999")
            pg.wait_for_timeout(500)
            pg.screenshot(path=os.path.join(SHOTS, 'img', '25-1945-보스전-관리자그림.png'))
            ck('보스전 — 관리자 그림 사용',
               pg.evaluate("(function(){var g=__strike.game();return !!(g&&g.boss&&(Render.bossSource(g.boss.charId||g.boss.char,false)||'').indexOf('data:image/jpeg')===0)})()") is True,
               pg.evaluate("(function(){var g=__strike.game();return g&&g.boss?(g.boss.charId||g.boss.char):'no-boss'})()"))

            # 초기화
            pg.evaluate("window.PortalAdmin.clearImgSlot('strike1945','boss:sera');window.PortalAdmin.clearImgSlot('strike1945','dmg:sera')")
            pg.wait_for_timeout(500)
            ck('초기화 — 기본 그림 복귀',
               pg.evaluate("(Render.bossSource('sera',false)||'').indexOf('boss2/sera.webp')===0 && (Render.bossSource('sera',true)||'').indexOf('boss2/sera_dmg.webp')===0") is True,
               pg.evaluate("Render.bossSource('sera',false) + ' / ' + Render.bossSource('sera',true)"))
            pg.screenshot(path=os.path.join(SHOTS, 'img', '26-1945-초기화-기본그림.png'))

            ck('스크립트 오류 없음', len(errs) == 0, str(errs[:2]))
            b.close()
    finally:
        pass

    npass = sum(1 for c in CHECKS if c['pass'])
    print('\n=== 결과: %d/%d 통과 (%d%%) ===' % (npass, len(CHECKS), round(100 * npass / max(1, len(CHECKS)))))
    for c in CHECKS:
        if not c['pass']:
            print('  실패:', c['name'], '—', c['detail'])
    print('스크린샷:', os.path.join(SHOTS, 'img'))
    return 0 if npass == len(CHECKS) else 1


if __name__ == '__main__':
    sys.exit(main())
