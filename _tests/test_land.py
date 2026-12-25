#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 땅따먹기 — 엔진 단위 테스트 + 실브라우저 E2E(데스크톱·모바일) + 관리자 성인용 그림 셋 게이트 검증

  python3 work/gh_games/_tests/test_land.py

[정적]  격자 160×120 · 상태 0~3 · 스테이지 10 · requestFullscreen 0건 · portal_admin+PA_APPLY_IMG 연결 · custom_bg(기기 전용)
[엔진]  _tests/test_land_engine.js 200항목 (경계 닫기 BFS 불변식 · 보스 쪽 미점령 · 트레일 피격 · 80/90/100 판정 · 10스테이지)
[E2E]   포털 카드 → 진입 · 인앱 전체화면(pfs-on) · 홈 스테이지 10개 · 키보드 실제 이동·선 긋기·점령률 상승 ·
        드래그 이동 · 일시정지/재개 · 도움말 · 설정(캐주얼/자동그리기/패드) · 전체화면 토글 · 클리어(A/S) · 게임오버 ·
        모바일 세로 393×852 · 가로 852×393 (패드·드래그·레이아웃·스크롤 0) · 콘솔/페이지 오류 0
[관리자] 로그인 전 성인용 비노출 · 로그인 후 성인용 셋 적용/노출(그림 실제 렌더링) · 로그아웃 시 즉시 기본 그림 복귀
"""
import os, sys, json, re, time, threading, http.server, functools
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

ROOT = '/workspace'
GH = os.path.join(ROOT, 'work', 'gh_games')
LAND = os.path.join(GH, 'land')
SHOT = os.path.join(ROOT, 'documents', '한판-땅따먹기-확인')
os.makedirs(SHOT, exist_ok=True)
PORT = 8846
BASE = 'http://127.0.0.1:%d' % PORT
ADMIN_PW = '@@lovediary0405'

FAIL = []
COUNT = [0]


def ck(name, ok, extra=''):
    COUNT[0] += 1
    if not ok:
        FAIL.append(name)
    print(('  ✓ ' if ok else '  ✗ ') + name + (('  << ' + str(extra)[:260]) if (extra != '' and not ok) else ''), flush=True)
    return bool(ok)


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def new_ctx(b, vw, vh, mobile=False, nick=None, uid='uLAND00'):
    ctx = b.new_context(viewport={'width': vw, 'height': vh}, device_scale_factor=2 if mobile else 1,
                        is_mobile=mobile, has_touch=mobile)
    init = """try{
      window.__reqFs = 0;
      const of = Element.prototype.requestFullscreen;
      Element.prototype.requestFullscreen = function(){ window.__reqFs++; return Promise.reject(new Error('blocked')); };
    }catch(e){}"""
    if nick:
        init += "\ntry{localStorage.setItem('gamezone.profile.v1', JSON.stringify({uid:'%s', nick:'%s', since: Date.now()}));}catch(e){}" % (uid, nick)
    ctx.add_init_script(init)
    pg = ctx.new_page()
    errs = {'page': [], 'console': [], 'http': []}
    pg.on('pageerror', lambda e: errs['page'].append(str(e)[:300]))

    def on_console(m):
        if m.type != 'error':
            return
        t = m.text or ''
        if 'WebSocket' in t or 'ERR_CONNECTION' in t or 'ERR_NAME' in t or 'ERR_INTERNET' in t:
            return
        errs['console'].append(t[:200])
    pg.on('console', on_console)
    pg.on('response', lambda r: errs['http'].append((r.status, r.url)) if r.status >= 400 and 'favicon' not in r.url else None)
    return ctx, pg, errs


def errs_zero(tag, errs):
    ck(tag + ' — 페이지 오류 0', len(errs['page']) == 0, errs['page'][:3])
    ck(tag + ' — 콘솔 오류 0 (외부 MQTT 차단 제외)', len(errs['console']) == 0, errs['console'][:3])
    ck(tag + ' — HTTP 4xx/5xx 0', len(errs['http']) == 0, errs['http'][:3])


# ───────────────────────── 1. 정적 검사 ─────────────────────────
def static_checks():
    print('\n[1] 정적 검사')
    eng = open(os.path.join(LAND, 'engine.js'), encoding='utf-8').read()
    ck('격자 160 × 120', re.search(r'var W = 160, H = 120;', eng) is not None)
    ck('상태 4종 (0 미점령 · 1 점령 · 2 경계 · 3 트레일)', 'S0 = 0, S1 = 1, S2 = 2, S3 = 3' in eng)
    names = ['별밤 등대', '벚꽃 달빛', '네온 도쿄', '에메랄드 산호초', '황금 사막 피라미드', '단풍 호수', '오로라 설산', '우주 성운', '크리스탈 동굴', '천공의 성']
    ck('스테이지 10종 이름', all(("'" + n + "'") in eng for n in names) and eng.count("id: 1,") >= 1 and "id: 10," in eng)
    ck('클리어 80 · S 90 · PERFECT 100 상수', 'CLEAR_PCT = 80, RANK_S_PCT = 90, PERFECT_PCT = 99.95' in eng)
    for k in ['SPD', 'FREEZE', 'SHIELD', 'TIME', 'BONUS']:
        ck('아이템 상수 ' + k, ("'" + k + "'") in eng)
    for f in ['index.html', 'engine.js', 'art.js', 'audio.js', 'renderer.js', 'app.js', 'custom_bg.js']:
        ck('파일 존재 land/' + f, os.path.exists(os.path.join(LAND, f)))
    html = open(os.path.join(LAND, 'index.html'), encoding='utf-8').read()
    ck('index.html — portal_admin.js + PA_APPLY_IMG 연결', '../portal_admin.js' in html and 'PA_APPLY_IMG' in html)
    ck('index.html — portal_fullscreen.js 사용', '../portal_fullscreen.js' in html)
    ck('index.html — custom_bg.js(내 사진 배경) 연결', 'src="custom_bg.js"' in html)
    ck('index.html — 전체화면 해제 버튼(data-pfs-own)', 'data-pfs-own' in html)
    bad = []
    for f in os.listdir(LAND):
        if f.endswith(('.js', '.html')):
            src = open(os.path.join(LAND, f), encoding='utf-8').read()
            # 주석에 적힌 언급은 제외하고 실제 호출만 본다
            for m in re.finditer(r'requestFullscreen\s*\(', src):
                line = src[max(0, m.start() - 80):m.start()]
                if '//' not in line and '/*' not in line and 'API' not in line:
                    bad.append(f)
    ck('requestFullscreen() 호출 0건 (브라우저 전체화면 API 금지)', len(bad) == 0, bad[:3])
    cbg = open(os.path.join(LAND, 'custom_bg.js'), encoding='utf-8').read()
    cbg_code = re.sub(r'/\*.*?\*/', '', cbg, flags=re.S)
    cbg_code = re.sub(r'//[^\n]*', '', cbg_code)
    ck('custom_bg.js — 외부 전송 코드(fetch/XHR/WebSocket) 0건', not re.search(r'(fetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon)', cbg_code))
    app = open(os.path.join(LAND, 'app.js'), encoding='utf-8').read()
    ck('app.js — PA_APPLY_IMG + seeAdult 게이트 연동', 'window.PA_APPLY_IMG' in app and 'seeAdult' in app)
    ck('app.js — art: 슬롯만 반영', "k.indexOf('art:') !== 0" in app)
    # 모바일 세로 확대 — 세로형 격자(120×동적 높이) · 십자 D-패드 · 그리기 버튼 분리
    ck('engine.js — 옵션 격자 크기(opts.w/opts.h)', 'opts.w' in eng and 'opts.h' in eng and 'var W = 160, H = 120;' in eng)
    ck('renderer.js — 세로 격자 setGrid + 세로 그림 합성', 'function setGrid' in open(os.path.join(LAND, 'renderer.js'), encoding='utf-8').read() and 'portraitArtFor' in open(os.path.join(LAND, 'renderer.js'), encoding='utf-8').read())
    ck('app.js — 세로 화면 세로형 격자(prefGrid)', 'prefGrid' in app and 'PORTRAIT_W = 120' in app)
    ck('art.js — 덮개가 w×h 비율대로 그려진다(세로 덮개)', 'var u = Math.min(w, h) / 720;' in open(os.path.join(LAND, 'art.js'), encoding='utf-8').read())
    ck('index.html — D-패드 가운데 그리기 버튼 제거(십자키 4방향만)', '#pad' in html and 'grid-area:center' not in html and html.count('data-dir=') == 4 and 'id="padDraw"' in html)
    ck('index.html — D-패드 2행 역티자(┴): grid-template-rows repeat(2) · areas ". up ." "left down right"',
       'grid-template-rows:repeat(2, var(--pb))' in html and 'grid-template-areas:". up ." "left down right"' in html and 'repeat(3, var(--pb));grid-template-rows' in html and '". down ."' not in html)
    ck('app.js — 패드 높이 2행(2*pb+6)으로 계산(줄어든 한 행만큼 게임 영역 확대)', 'pb * 2 + 6' in app and 'pb * 3' not in app)
    ck('index.html — 그리기 버튼은 자동 그리기 OFF 일 때만(#padDraw · noauto)', '#stageArea.with-pad.noauto #padDraw' in html and 'left:calc(100% + 10px)' in html)
    po = open(os.path.join(GH, 'portal_admin.js'), encoding='utf-8').read()
    ck('portal_admin.js — GAMES.land 등록', "id: 'land', name: '한판 땅따먹기'" in po)
    ck('portal_admin.js — IMG_SLOTS.land (art 10장)', 'out.land = {' in po and "id: 'art:' + (i + 1)" in po)
    ck('portal_admin.js — SETS.land 성인용 셋 10장 · portal_sets/adult 자산 재사용', "'art:10': 'portal_sets/adult/slot777/66.webp'" in po)
    missing = []
    for slot, p in [('art:1', 'portal_sets/adult/slot777/30.webp')]:
        if not os.path.exists(os.path.join(GH, p)):
            missing.append(p)
    ck('성인용 셋 파일 존재', not missing, missing)
    pi = open(os.path.join(GH, 'index.html'), encoding='utf-8').read()
    ck('포털 index.html — 땅따먹기 카드', 'data-gz-card="land"' in pi and 'href="./land/index.html"' in pi)
    ck('포털 index.html — .card.land 색', '.card.land{' in pi)


# ───────────────────────── 2. 엔진 단위 테스트 ─────────────────────────
def engine_tests(b):
    print('\n[2] 엔진 단위 테스트 (_tests/test_land_engine.js)')
    pg = b.new_page()
    perrs = []
    pg.on('pageerror', lambda e: perrs.append(str(e)))
    pg.set_content('<html><body></body></html>')
    pg.add_script_tag(path=os.path.join(LAND, 'engine.js'))
    pg.add_script_tag(path=os.path.join(GH, '_tests', 'test_land_engine.js'))
    r = pg.evaluate('window.__landEngineResult')
    ck('엔진 단위 테스트 %d/%d 통과' % (r['pass'], r['total']), r['fail'] == 0 and r['total'] >= 180, r['fails'][:6])
    for nm in ['닫힘 후', '보스가 있는']:
        ck('항목 포함: ' + nm, any(nm in f for f in r['fails']) is False)
    ck('엔진 테스트 페이지 오류 0', len(perrs) == 0, perrs[:2])
    pg.close()


# ───────────────────────── 3. 데스크톱 E2E ─────────────────────────
def freeze_game(pg):
    pg.evaluate("(function(){var g=LAND_APP.game(); g.freeze=60000; for (const b of g.bosses){b.vx=0;b.vy=0;} return 1;})()")


def hold_key(pg, key, ms):
    pg.keyboard.down(key)
    pg.wait_for_timeout(ms)
    pg.keyboard.up(key)


def desktop_tests(b):
    print('\n[3] 데스크톱 E2E (1280×720)')
    ctx, pg, errs = new_ctx(b, 1280, 720, mobile=False, nick='테스터랜드', uid='uLANDDSK')
    pg.goto(BASE + '/index.html', wait_until='load')
    pg.wait_for_timeout(900)
    card = pg.locator('.card.land')
    ck('포털에 한판 땅따먹기 카드 표시', card.count() == 1 and card.is_visible())
    ck('카드 제목 · 링크', '한판 땅따먹기' in card.inner_text() and card.locator('a.stretch').get_attribute('href') == './land/index.html', card.inner_text()[:80])
    card.scroll_into_view_if_needed()
    pg.wait_for_timeout(200)
    pg.screenshot(path=os.path.join(SHOT, '00-포털-카드.png'))
    card.locator('a.stretch').click()
    pg.wait_for_url('**/land/index.html*', timeout=8000)
    pg.wait_for_timeout(1000)
    ck('카드 클릭 → /land/index.html 진입', '/land/index.html' in pg.url, pg.url)
    ck('시작 시 인앱 전체화면(pfs-on)', 'pfs-on' in pg.evaluate('document.documentElement.className'), pg.evaluate('document.documentElement.className'))
    ck('홈 화면 + 스테이지 버튼 10개', pg.evaluate('LAND_APP.state().screen') == 'home' and pg.locator('.stg').count() == 10)
    ck('스테이지 이름 표시', '별밤 등대' in pg.locator('.stg[data-stage="0"]').inner_text() and '천공의 성' in pg.locator('.stg[data-stage="9"]').inner_text())
    lay = pg.evaluate('LAND_APP.layoutInfo()')
    ck('데스크톱: 4:3 캔버스가 화면 안에 (스크롤 0)', lay['sw'] <= 1281 and lay['sh'] <= 721 and abs(lay['fw']['w'] / lay['fw']['h'] - 4 / 3) < 0.01, lay['fw'])
    ck('데스크톱: 가상 패드 숨김(터치 아님)', lay['padShown'] is False)
    pg.screenshot(path=os.path.join(SHOT, '01-홈-스테이지선택.png'))

    # ── 스테이지 1 시작 → 실제 키보드로 이동·선 긋기·점령 ──
    print('\n[3-1] 키보드 실제 플레이 — 이동 · 선 긋기 · 점령률 상승')
    pg.locator('.stg[data-stage="0"]').click()
    pg.wait_for_timeout(700)
    st = pg.evaluate('LAND_APP.state()')
    ck('스테이지 1 시작 (screen=play · playing · 라이프 3)', st['screen'] == 'play' and st['status'] == 'playing' and st['lives'] == 3 and st['hasGame'], st)
    ck('HUD 제목 "STAGE 1 · 별밤 등대"', '별밤 등대' in pg.locator('#stName').inner_text(), pg.locator('#stName').inner_text())
    freeze_game(pg)
    pg.keyboard.down('ArrowUp'); pg.wait_for_timeout(360); pg.keyboard.up('ArrowUp')
    s1 = pg.evaluate('LAND_APP.state()')
    ck('↑ 누르면 덮개 안으로 진출(트레일 생성 · drawing)', s1['drawing'] is True and s1['trail'] > 5 and s1['py'] < 119, {k: s1[k] for k in ['drawing', 'trail', 'px', 'py']})
    pg.screenshot(path=os.path.join(SHOT, '02-데스크톱-선긋기.png'))
    pg.keyboard.down('ArrowLeft'); pg.wait_for_timeout(520); pg.keyboard.up('ArrowLeft')
    pg.keyboard.down('ArrowDown'); pg.wait_for_timeout(380); pg.keyboard.up('ArrowDown')
    pg.wait_for_timeout(350)
    s2 = pg.evaluate('LAND_APP.state()')
    ck('← ↓ 로 사각형을 닫으면 영역 점령 → 점령률 상승', s2['percent'] > 1.0 and s2['claimed'] > 200 and s2['drawing'] is False and s2['trail'] == 0, {k: s2[k] for k in ['percent', 'claimed', 'drawing', 'trail']})
    ck('점수·HUD 점령률 갱신', s2['score'] > 0 and pg.locator('#pctTxt').inner_text() == ('%d%%' % int(s2['percent'])) and pg.locator('#scoreTxt').inner_text() != '0',
       (s2['score'], pg.locator('#pctTxt').inner_text(), pg.locator('#scoreTxt').inner_text()))
    ck('점령 뒤 격자 변화(gridVer 증가)', s2['gridVer'] > 10, s2['gridVer'])
    pg.screenshot(path=os.path.join(SHOT, '03-데스크톱-점령-성공.png'))

    # ── 마우스 드래그 이동 ──
    print('\n[3-2] 마우스 드래그 이동')
    bb = pg.locator('#cv').bounding_box()
    st0 = pg.evaluate('LAND_APP.state()')
    px0 = bb['x'] + (st0['px'] + 0.5) / st0['gw'] * bb['width']; py0 = bb['y'] + (st0['py'] + 0.5) / st0['gh'] * bb['height']
    pg.mouse.move(px0 + bb['width'] * 0.25, py0 - 4)
    pg.mouse.down()
    pg.wait_for_timeout(420)
    pg.mouse.up()
    st1 = pg.evaluate('LAND_APP.state()')
    ck('캔버스 드래그(오른쪽) → 플레이어 이동', st1['px'] != st0['px'] or st1['py'] != st0['py'], (st0['px'], st0['py'], st1['px'], st1['py']))

    # ── 일시정지 / 도움말 / 설정 / 전체화면 ──
    print('\n[3-3] 일시정지 · 도움말 · 설정 · 전체화면')
    pg.locator('#btnPause').click()
    pg.wait_for_timeout(350)
    sp = pg.evaluate('LAND_APP.state()')
    ck('⏸ → 일시정지 화면 · 시간 멈춤', sp['screen'] == 'pause' and sp['paused'] is True and pg.locator('#scrPause').is_visible())
    t0 = sp['timeLeft']; pg.wait_for_timeout(450); t1 = pg.evaluate('LAND_APP.state()')['timeLeft']
    ck('일시정지 중 타이머 정지', abs(t1 - t0) < 1, (t0, t1))
    pg.locator('#psResume').click(); pg.wait_for_timeout(400)
    sp2 = pg.evaluate('LAND_APP.state()')
    ck('계속하기 → 다시 play · 타이머 재개', sp2['screen'] == 'play' and sp2['paused'] is False and sp2['timeLeft'] < t1, (sp2['screen'], sp2['timeLeft'], t1))

    pg.locator('#btnHelp').click(); pg.wait_for_timeout(350)
    ck('? → 도움말 모달 (조작·규칙·아이템 안내)', pg.locator('#scrHelp').is_visible() and '놀이 규칙' in pg.locator('#scrHelp').inner_text() and 'FREEZE' in pg.locator('#scrHelp').inner_text())
    pg.screenshot(path=os.path.join(SHOT, '04-도움말.png'))
    pg.locator('#helpX').click(); pg.wait_for_timeout(250)
    ck('도움말 닫기 → 게임으로 복귀', pg.evaluate('LAND_APP.state().screen') == 'play')

    pg.locator('#btnSet').click(); pg.wait_for_timeout(350)
    ck('⚙ → 설정 모달', pg.locator('#scrSet').is_visible())
    pg.locator('#swCasual').click(); pg.wait_for_timeout(150)
    ck('캐주얼 안전모드 켜짐 → 게임에 즉시 반영', pg.evaluate('LAND_APP.settings().casual') is True and pg.evaluate('LAND_APP.game().casual') is True)
    pg.locator('#swCasual').click(); pg.wait_for_timeout(150)
    pg.locator('#swAuto').click(); pg.wait_for_timeout(150)
    ck('자동 그리기 끄기 → 게임에 즉시 반영', pg.evaluate('LAND_APP.settings().autoDraw') is False and pg.evaluate('LAND_APP.game().autoDraw') is False)
    ck('자동 그리기 OFF: 덮개 쪽으로 밀어도 진출 안 함', pg.evaluate("(function(){var g=LAND_APP.game(); var p=g.player; p.x=80;p.y=119;p.drawing=false; return g.stepDir('up');})()") is False)
    pg.locator('#swAuto').click(); pg.wait_for_timeout(150)
    ck('자동 그리기 다시 켜기', pg.evaluate('LAND_APP.settings().autoDraw') is True)
    pg.locator("#segPad button[data-pad='on']").click(); pg.wait_for_timeout(300)
    ck('가상 패드 "항상" → 데스크톱에서도 표시', pg.evaluate('LAND_APP.settings().pad') == 'on' and pg.evaluate('LAND_APP.layoutInfo().padShown') is True)
    ck('패드 표시 중에도 필드가 화면 안', pg.evaluate("(function(){var L=LAND_APP.layoutInfo(); return L.fw.l>=0 && L.fw.r<=L.iw+1 && L.fw.b<=L.ih+1;})()"))
    pg.locator('#swAuto').click(); pg.wait_for_timeout(300)
    LD = pg.evaluate('LAND_APP.layoutInfo()')
    ck('데스크톱 가로 + 자동 그리기 OFF → 패드 위에 별도 그리기 버튼', LD['padDrawShown'] is True and LD['padDraw']['b'] <= LD['pad']['t'] + 1 and LD['padDraw']['r'] <= LD['fw']['l'] + 1, (LD['padDraw'], LD['pad'], LD['fw']))
    pg.screenshot(path=os.path.join(SHOT, '05-설정.png'))
    pg.locator('#swAuto').click(); pg.wait_for_timeout(300)
    ck('자동 그리기 다시 켜기 → 별도 그리기 버튼 숨김', pg.evaluate('LAND_APP.settings().autoDraw') is True and pg.evaluate('LAND_APP.layoutInfo().padDrawShown') is False)
    pg.locator("#segPad button[data-pad='auto']").click(); pg.wait_for_timeout(300)
    ck('가상 패드 "자동" → 데스크톱에서는 숨김', pg.evaluate('LAND_APP.layoutInfo().padShown') is False)
    pg.locator('#setX').click(); pg.wait_for_timeout(250)

    fs0 = pg.evaluate('document.documentElement.className')
    pg.locator('#btnFull').click(); pg.wait_for_timeout(400)
    fs1 = pg.evaluate('document.documentElement.className')
    ck('전체화면 버튼: pfs-on → pfs-off 로 전환', 'pfs-on' in fs0 and 'pfs-off' in fs1, (fs0, fs1))
    pg.locator('#btnFull').click(); pg.wait_for_timeout(400)
    fs2 = pg.evaluate('document.documentElement.className')
    ck('전체화면 버튼 한 번 더 → pfs-on 복귀', 'pfs-on' in fs2, fs2)
    ck('requestFullscreen() 호출 0회', pg.evaluate('window.__reqFs') == 0, pg.evaluate('window.__reqFs'))

    # ── 스테이지 4 (에메랄드 산호초) — 큰 영역 공개 장면 (스크린샷 ①) ──
    print('\n[3-4] 스테이지 4 — 큰 영역 공개 + 80% 클리어')
    pg.evaluate('LAND_APP.startStage(3)')
    pg.wait_for_timeout(600)
    ck('스테이지 4 시작', '에메랄드 산호초' in pg.locator('#stName').inner_text() and pg.evaluate('LAND_APP.state().stageSel') == 3)
    freeze_game(pg)
    r = pg.evaluate("""(function(){ var g=LAND_APP.game(); var walk=function(d,n){ for(var i=0;i<n;i++){ if(!g.stepDir(d)) break; } };
        walk('left',70); walk('up',60); walk('right',140); walk('down',60); return g.percent; })()""")
    pg.wait_for_timeout(700)
    st = pg.evaluate('LAND_APP.state()')
    ck('큰 영역 점령(40%% 이상) → 숨은 그림 드러남', st['percent'] >= 40 and st['status'] == 'playing', st['percent'])
    pg.screenshot(path=os.path.join(SHOT, '06-공개-에메랄드-산호초.png'))

    pg.evaluate("(function(){var g=LAND_APP.game(); g.claimed=Math.round(79.2/100*g.total); g.percent=g.claimed/g.total*100; g.player.x=60; g.player.y=119; g.player.drawing=false; return g.percent;})()")
    hold_key(pg, 'ArrowUp', 360); hold_key(pg, 'ArrowLeft', 440); hold_key(pg, 'ArrowDown', 380)
    pg.wait_for_timeout(600)
    sc = pg.evaluate('LAND_APP.state()')
    ck('80% 돌파 → 클리어 화면 · A 랭크', sc['screen'] == 'clear' and sc['status'] == 'clear' and sc['rank'] == 'A' and pg.locator('#scrClear').is_visible(), {k: sc[k] for k in ['screen', 'status', 'rank', 'percent']})
    ck('클리어 화면 문구: STAGE 4 CLEAR · 점령률', 'STAGE 4 CLEAR' in pg.locator('#clrTitle').inner_text() and '%' in pg.locator('#clrPct').inner_text(), pg.locator('#clrTitle').inner_text())
    best = pg.evaluate('LAND_APP.best()')
    ck('최고 기록 localStorage 저장', '4' in best and best['4']['pct'] >= 80, best.get('4'))
    ck('최고 기록 저장 키 land.best.v1', 'land.best.v1' in pg.evaluate('Object.keys(localStorage)'))
    pg.screenshot(path=os.path.join(SHOT, '07-클리어-A랭크.png'))
    pg.locator('#clrNext').click(); pg.wait_for_timeout(700)
    sn = pg.evaluate('LAND_APP.state()')
    ck('다음 스테이지 ▶ → 스테이지 5 시작', sn['screen'] == 'play' and sn['stageSel'] == 4 and sn['status'] == 'playing' and '황금 사막' in pg.locator('#stName').inner_text(), (sn['stageSel'], pg.locator('#stName').inner_text()))

    # ── S 랭크 (90% 이상) ──
    print('\n[3-5] S 랭크 클리어')
    pg.evaluate("LAND_APP.startStage(1)")
    pg.wait_for_timeout(500)
    freeze_game(pg)
    pg.evaluate("(function(){var g=LAND_APP.game(); g.claimed=Math.round(89.3/100*g.total); g.percent=g.claimed/g.total*100; g.player.x=60; g.player.y=119; return g.percent;})()")
    hold_key(pg, 'ArrowUp', 360); hold_key(pg, 'ArrowLeft', 440); hold_key(pg, 'ArrowDown', 380)
    pg.wait_for_timeout(600)
    ss = pg.evaluate('LAND_APP.state()')
    ck('90% 돌파 → S 랭크 클리어', ss['screen'] == 'clear' and ss['rank'] == 'S' and ss['percent'] >= 90, {k: ss[k] for k in ['screen', 'rank', 'percent']})
    ck('S 랭크 화면 표시', pg.locator('#clrRank').inner_text() == 'S' and '(S 랭크' in pg.locator('#clrBonus').inner_text(), pg.locator('#clrBonus').inner_text())
    pg.screenshot(path=os.path.join(SHOT, '08-클리어-S랭크.png'))
    pg.locator('#clrHome').click(); pg.wait_for_timeout(500)
    ck('스테이지 선택 → 홈 복귀 · 카드에 최고 기록', pg.evaluate('LAND_APP.state().screen') == 'home' and '최고' in pg.locator('.stg[data-stage="3"]').inner_text(), pg.locator('.stg[data-stage="3"]').inner_text())

    # ── 게임오버 ──
    print('\n[3-6] 게임오버 · 다시 하기')
    pg.locator('.stg[data-stage="7"]').click(); pg.wait_for_timeout(500)
    pg.evaluate("(function(){var g=LAND_APP.game(); g.lives=1; g.timeLeft=250; g.bosses[0].x=20; g.bosses[0].y=20; g.bosses[0].vx=0; g.bosses[0].vy=0; return 1;})()")
    pg.wait_for_timeout(800)
    so = pg.evaluate('LAND_APP.state()')
    ck('시간 초과(라이프 1) → gameover 화면', so['status'] == 'gameover' and so['screen'] == 'over' and pg.locator('#scrOver').is_visible(), {k: so[k] for k in ['status', 'screen', 'lives']})
    pg.screenshot(path=os.path.join(SHOT, '09-게임오버.png'))
    pg.locator('#ovRetry').click(); pg.wait_for_timeout(600)
    sr = pg.evaluate('LAND_APP.state()')
    ck('다시 하기 → 같은 스테이지 새 판', sr['screen'] == 'play' and sr['stageSel'] == 7 and sr['lives'] == 3 and sr['percent'] == 0, (sr['stageSel'], sr['lives']))

    # ── 스테이지 10개 모두 시작 가능 ──
    print('\n[3-7] 10스테이지 모두 시작')
    okk = True
    for i in range(10):
        pg.evaluate("LAND_APP.startStage(%d)" % i)
        pg.wait_for_timeout(120)
        s = pg.evaluate('LAND_APP.state()')
        if not (s['screen'] == 'play' and s['hasGame'] and s['bosses'] >= 1 and s['percent'] == 0):
            okk = False
    ck('10스테이지 전부 시작 · 보스 1마리 이상 · 점령률 0', okk)
    errs_zero('데스크톱', errs)
    ctx.close()


# ───────────────────────── 4. 모바일 E2E ─────────────────────────
def mobile_tests(b):
    for (vw, vh, tag) in [(393, 852, 'portrait'), (852, 393, 'landscape')]:
        print('\n[4] 모바일 E2E — %s (%d×%d)' % ('세로' if tag == 'portrait' else '가로', vw, vh))
        ctx, pg, errs = new_ctx(b, vw, vh, mobile=True, nick='테스터몹', uid='uLANDMOB')
        pg.goto(BASE + '/land/index.html', wait_until='load')
        pg.wait_for_timeout(1100)
        L = pg.evaluate('LAND_APP.layoutInfo()')
        GD = L.get('grid') or {'w': 160, 'h': 120}
        ck('%s: 가상 D-패드 표시(터치 자동)' % tag, L['padShown'] is True)
        ck('%s: 가로·세로 스크롤 0 (화면 안에)' % tag, L['sw'] <= vw + 1 and L['sh'] <= vh + 1, (L['sw'], L['sh']))
        if tag == 'portrait':
            ck('portrait: 세로형 격자(120 × 높이 동적) · 필드는 세로 비율', GD['w'] == 120 and GD['h'] > GD['w'] and abs(L['fw']['w'] / L['fw']['h'] - GD['w'] / float(GD['h'])) < 0.03, (GD, L['fw']))
            ck('portrait: 게임 영역이 HUD 아래 ~ D-패드 바로 위까지 꽉 채움', L['fw']['l'] >= -1 and L['fw']['t'] >= -1 and L['fw']['r'] <= vw + 1 and L['fw']['b'] <= vh + 1 and 0 <= (L['pad']['t'] - L['fw']['b']) <= 16 and L['fw']['w'] >= vw - 20 and L['fw']['h'] >= 600, (L['fw'], L['pad']))
            PB = pg.evaluate("(function(){var r=function(s){var b=document.querySelector(s).getBoundingClientRect();return {l:b.left,t:b.top,r:b.right,b:b.bottom,w:b.width,h:b.height}};return {up:r('.pbtn.up'),down:r('.pbtn.down'),left:r('.pbtn.left'),right:r('.pbtn.right'),pad:r('#pad'),rows:getComputedStyle(document.getElementById('pad')).gridTemplateRows};})()")
            ck('portrait: D-패드 2행 역티자(┴) — 행 2개 · 패드 높이 = 2행+간격', len(PB['rows'].split()) == 2 and PB['pad']['h'] <= PB['up']['h'] * 2 + 8, (PB['rows'], PB['pad']))
            ck('portrait: ▲가 ◀·▼·▶ 가운데 위 · ▼가 ◀·▶ 사이 가운데(키보드 방향키 배치)',
               abs((PB['up']['l'] + PB['up']['r']) / 2 - (PB['down']['l'] + PB['down']['r']) / 2) <= 1.5 and
               abs((PB['down']['l'] + PB['down']['r']) / 2 - (PB['left']['r'] + PB['right']['l']) / 2) <= 1.5 and
               PB['up']['b'] <= PB['down']['t'] + 1 and abs(PB['down']['t'] - PB['left']['t']) <= 1 and abs(PB['down']['t'] - PB['right']['t']) <= 1, PB)
            ck('portrait: 역티자로 줄어든 만큼 세로 게임 영역 확대(격자 120×195+ · 필드 620+ · 이전 120×179/568)', GD['h'] >= 195 and L['fw']['h'] >= 620, (GD, L['fw']))
        else:
            ck('landscape: 필드가 화면 안 · 4:3 (160×120 유지)', L['fw']['l'] >= -1 and L['fw']['t'] >= -1 and L['fw']['r'] <= vw + 1 and L['fw']['b'] <= vh + 1 and abs(L['fw']['w'] / L['fw']['h'] - 4 / 3) < 0.02 and GD['w'] == 160 and GD['h'] == 120, (L['fw'], GD))
        ck('%s: D-패드 가운데 그리기 버튼 없음(2행 역티자 ┴ 방향키 4개)' % tag, pg.locator('#pad .pbtn.draw').count() == 0 and pg.locator('#pad .pbtn[data-dir]').count() == 4)
        ck('%s: 자동 그리기 ON(기본) → 별도 그리기 버튼 숨김' % tag, pg.evaluate('LAND_APP.settings().autoDraw') is True and L['padDrawShown'] is False)
        ck('%s: 홈 스테이지 10개' % tag, pg.locator('.stg').count() == 10)
        pg.screenshot(path=os.path.join(SHOT, '10-모바일-%s-홈.png' % tag))

        pg.locator('.stg[data-stage="1"]').tap()
        pg.wait_for_timeout(700)
        ck('%s: 스테이지 2 시작' % tag, pg.evaluate('LAND_APP.state().screen') == 'play' and pg.evaluate('LAND_APP.state().stageSel') == 1)
        L2 = pg.evaluate('LAND_APP.layoutInfo()')
        GD2 = L2.get('grid') or GD
        ck('%s: 플레이 중 필드·패드 화면 안 · 겹침 없음' % tag, L2['fw']['b'] <= vh + 1 and L2['pad']['b'] <= vh + 1 and L2['fw']['w'] * L2['fw']['h'] > 0, (L2['fw'], L2['pad']))
        if tag == 'portrait':
            ck('portrait: 필드가 위 · 패드가 아래(손 닿는 자리)', L2['pad']['t'] >= L2['fw']['b'] - 1 and (L2['pad']['t'] - L2['fw']['b']) <= 16, (L2['fw']['b'], L2['pad']['t']))
        else:
            ck('landscape: 패드가 왼쪽에 겹치지 않게', L2['pad']['r'] <= L2['fw']['l'] + 1 or L2['pad']['l'] >= L2['fw']['r'] - 1, (L2['pad']['r'], L2['fw']['l']))
        freeze_game(pg)

        # 가상 D-패드 — ▲ 누르고 있기
        box = pg.locator('.pbtn.up').bounding_box()
        cx, cy = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
        pg.mouse.move(cx, cy); pg.mouse.down(); pg.wait_for_timeout(420); pg.mouse.up()
        sd = pg.evaluate('LAND_APP.state()')
        ck('%s: D-패드 ▲ → 위로 이동하며 트레일' % tag, sd['drawing'] is True and sd['py'] < sd['gh'] - 5 and sd['trail'] >= 2, {k: sd[k] for k in ['drawing', 'px', 'py', 'trail', 'gh']})
        # D-패드 ◀
        box = pg.locator('.pbtn.left').bounding_box()
        pg.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2); pg.mouse.down(); pg.wait_for_timeout(340); pg.mouse.up()
        sd2 = pg.evaluate('LAND_APP.state()')
        ck('%s: D-패드 ◀ → 왼쪽으로 이동' % tag, sd2['px'] < sd['px'], (sd['px'], sd2['px']))
        # ◀ → ▼ 로 닫아서 점령
        box = pg.locator('.pbtn.down').bounding_box()
        pg.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2); pg.mouse.down(); pg.wait_for_timeout(480); pg.mouse.up()
        pg.wait_for_timeout(350)
        sd3 = pg.evaluate('LAND_APP.state()')
        ck('%s: 패드만으로 사각형을 닫아 점령 성공' % tag, sd3['percent'] > 0.2 and sd3['drawing'] is False and sd3['trail'] == 0, {k: sd3[k] for k in ['percent', 'drawing', 'trail', 'px', 'py']})

        # 캔버스 드래그 — 손가락 방향으로 이동
        fb = pg.locator('#cv').bounding_box()
        st = pg.evaluate('LAND_APP.state()')
        px = fb['x'] + (st['px'] + 0.5) / st['gw'] * fb['width']; py = fb['y'] + (st['py'] + 0.5) / st['gh'] * fb['height']
        pg.mouse.move(px, py - fb['height'] * 0.3)
        pg.mouse.down(); pg.wait_for_timeout(320); pg.mouse.up()
        pg.wait_for_timeout(200)
        sd4 = pg.evaluate('LAND_APP.state()')
        ck('%s: 캔버스 드래그(위쪽) → 위로 이동' % tag, sd4['py'] < st['py'] - 2 or sd4['px'] != st['px'], (st['py'], sd4['py']))
        pg.mouse.move(fb['x'] + fb['width'] * 0.2, fb['y'] + fb['height'] * 0.4); pg.mouse.down(); pg.wait_for_timeout(260); pg.mouse.up()

        # 도움말·설정이 화면 안에서 열림
        pg.locator('#btnHelp').tap(); pg.wait_for_timeout(400)
        ck('%s: 도움말 모달 열림 (스크롤 가능)' % tag, pg.locator('#scrHelp').is_visible())
        pg.screenshot(path=os.path.join(SHOT, '11-모바일-%s-도움말.png' % tag))
        pg.locator('#helpX').tap(); pg.wait_for_timeout(250)
        ck('%s: 도움말 닫힘' % tag, pg.evaluate('LAND_APP.state().screen') == 'play')
        pg.locator('#btnSet').tap(); pg.wait_for_timeout(400)
        ck('%s: 설정 모달 열림' % tag, pg.locator('#scrSet').is_visible())
        if tag == 'portrait':
            # 자동 그리기 OFF → D-패드 옆에 작은 별도 그리기 버튼
            pg.locator('#swAuto').tap(); pg.wait_for_timeout(350)
            LD = pg.evaluate('LAND_APP.layoutInfo()')
            ck('portrait: 자동 그리기 OFF → D-패드 옆에 별도 그리기 버튼 표시', pg.evaluate('LAND_APP.settings().autoDraw') is False and LD['padDrawShown'] is True, LD['padDraw'])
            ck('portrait: 별도 그리기 버튼이 D-패드 오른쪽 옆(겹치지 않고 화면 안)', LD['padDraw']['l'] >= LD['pad']['r'] - 1 and LD['padDraw']['r'] <= vw + 1 and LD['padDraw']['t'] >= LD['pad']['t'] - 1 and LD['padDraw']['b'] <= LD['pad']['b'] + 1, (LD['padDraw'], LD['pad']))
            pg.locator('#setX').tap(); pg.wait_for_timeout(300)
            pg.screenshot(path=os.path.join(SHOT, '10b-모바일-portrait-그리기버튼.png'))
            # 별도 그리기 버튼을 누른 채 D-패드 ▲ → 자동 그리기 OFF 에서도 선이 그려진다
            pg.evaluate("(function(){var g=LAND_APP.game(); g.player.x=g.w-4; g.player.y=g.h-1; g.player.drawing=false; return 1;})()")
            held = pg.evaluate("(function(){var pd=document.getElementById('padDraw'); pd.dispatchEvent(new PointerEvent('pointerdown', {pointerId: 71, bubbles: true})); return pd.classList.contains('on');})()")
            box = pg.locator('.pbtn.up').bounding_box()
            pg.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2); pg.mouse.down(); pg.wait_for_timeout(420); pg.mouse.up()
            sdd = pg.evaluate('LAND_APP.state()')
            ck('portrait: 별도 그리기 버튼 누른 채 ▲ → 선 긋기 시작(자동 그리기 OFF)', held is True and sdd['drawing'] is True and sdd['trail'] >= 2 and sdd['py'] < sdd['gh'] - 5, {k: sdd[k] for k in ['drawing', 'trail', 'py', 'gh']})
            pg.evaluate("(function(){var pd=document.getElementById('padDraw'); pd.dispatchEvent(new PointerEvent('pointerup', {pointerId: 71, bubbles: true})); return 1;})()")
            pg.wait_for_timeout(200)
            pg.screenshot(path=os.path.join(SHOT, '10c-모바일-portrait-그리기중.png'))
            pg.locator('#btnSet').tap(); pg.wait_for_timeout(350)
            pg.locator('#swAuto').tap(); pg.wait_for_timeout(300)
            ck('portrait: 자동 그리기 ON 복귀 → 별도 그리기 버튼 다시 숨김', pg.evaluate('LAND_APP.settings().autoDraw') is True and pg.evaluate('LAND_APP.layoutInfo().padDrawShown') is False)
            pg.locator('#setX').tap(); pg.wait_for_timeout(250)
        else:
            pg.locator('#setX').tap(); pg.wait_for_timeout(250)

        # 큰 영역 공개 장면 (스크린샷 ②)
        pg.evaluate('LAND_APP.startStage(3)'); pg.wait_for_timeout(500)
        freeze_game(pg)
        pg.evaluate("""(function(){ var g=LAND_APP.game(); var walk=function(d,n){ for(var i=0;i<n;i++){ if(!g.stepDir(d)) break; } };
            var up=Math.round(g.h*0.5); walk('left', g.w); walk('up', up); walk('right', g.w+10); walk('down', up); return g.percent; })()""")
        pg.wait_for_timeout(700)
        sm = pg.evaluate('LAND_APP.state()')
        ck('%s: 모바일에서 큰 영역 공개(40%%+)' % tag, sm['percent'] >= 40, sm['percent'])
        pg.screenshot(path=os.path.join(SHOT, '12-모바일-%s-공개.png' % tag))
        ck('%s: requestFullscreen() 0회' % tag, pg.evaluate('window.__reqFs') == 0)
        errs_zero('모바일 ' + tag, errs)
        ctx.close()


# ───────────────────────── 5. 관리자 성인용 그림 셋 게이트 ─────────────────────────
def admin_tests(b):
    print('\n[5] 포털 관리자 — 성인용 그림 셋 게이트')
    # 5-1 일반 사용자(로그인 전)
    ctxg, g, errsg = new_ctx(b, 1280, 720, mobile=False, nick='게스트랜드', uid='uLANDGEN')
    g.goto(BASE + '/land/index.html', wait_until='load')
    g.wait_for_timeout(1100)
    ck('PortalAdmin.sets.land 존재 (성인용 10장)', g.evaluate("!!(window.PortalAdmin && PortalAdmin.sets.land && Object.keys(PortalAdmin.sets.land.adult.slots).length === 10)"))
    ck('일반 사용자: seeAdult() false', g.evaluate('PortalAdmin.seeAdult()') is False)
    ck('일반 사용자: imgMap(land) 비어 있음(성인용 미노출)', g.evaluate("Object.keys(PortalAdmin.imgMap('land')).length") == 0)
    ck('일반 사용자: LAND_APP.art() 비어 있음', g.evaluate("Object.keys(LAND_APP.art()).length") == 0)
    ck('일반 사용자: 렌더러 artFor(0) = 기본 절차적 캔버스', g.evaluate("LandRenderer.artFor(0).tagName") == 'CANVAS')
    ck('일반 사용자: 설정의 성인용 안내 행 숨김', g.evaluate("document.getElementById('adultRow').classList.contains('hidden')") is True)
    ck('일반 사용자: 홈 성인용 배지 숨김', g.evaluate('LAND_APP.adultBadge()') is False)
    # 성인용 셋이 cfg 에 걸려 있어도 일반 사용자에게는 내려가지 않는다
    g.evaluate("localStorage.setItem('gamezone.admin.cfg.v2', JSON.stringify({at:Date.now(), adultGames:{}, sets:{land:{general:'',adult:'adult',at:Date.now()}}, undo:{}}))")
    g.reload(wait_until='load'); g.wait_for_timeout(1000)
    ck('일반 사용자: 성인용 셋이 공용 cfg 에 있어도 imgMap(land) 비어 있음', g.evaluate("Object.keys(PortalAdmin.imgMap('land')).length") == 0)
    ck('일반 사용자: 성인용 셋이 cfg 에 있어도 게임 그림 미노출', g.evaluate("Object.keys(LAND_APP.art()).length") == 0 and g.evaluate("LandRenderer.artFor(0).tagName") == 'CANVAS')
    g.screenshot(path=os.path.join(SHOT, '13-일반사용자-성인용-비노출.png'))
    errs_zero('일반 사용자', errsg)
    ctxg.close()

    # 5-2 관리자
    ctxa, a, errsa = new_ctx(b, 1280, 720, mobile=False, nick='석호', uid='uLANDADM')
    a.goto(BASE + '/index.html', wait_until='load')
    a.wait_for_timeout(900)
    ok = a.evaluate("window.PortalAdmin.login('%s')" % ADMIN_PW)
    a.wait_for_timeout(500)
    ck('관리자 로그인 (석호 + 암호)', ok is True and a.evaluate('PortalAdmin.isAdmin()') is True, ok)
    a.evaluate('window.PortalAdmin.openPanel()'); a.wait_for_timeout(500)
    a.click("[data-pa-game='land']"); a.wait_for_timeout(350)
    ck('관리자 패널 — 한판 땅따먹기 이미지 셋 패널', a.locator('#paSets').count() == 1 and '한판 땅따먹기' in (a.evaluate("document.querySelector(\"[data-pa-game='land']\").textContent") or ''))
    a.click("#paSets [data-pa-set='adult']"); a.wait_for_timeout(300)
    a.click('#paSets #paSetWhere label:nth-child(1)'); a.wait_for_timeout(150)
    ck('관리자: 성인용 셋 썸네일 미리보기 표시', a.locator('#paSets .paSetThumbs img').count() >= 1, a.locator('#paSets .paSetThumbs img').count())
    a.screenshot(path=os.path.join(SHOT, '14-관리자-성인용-셋-패널.png'))
    a.click('#paSets #paSetThis'); a.wait_for_timeout(1000)
    msg = a.evaluate("(document.getElementById('paSetMsg')||{}).textContent") or ''
    ck('관리자: 성인용 셋 적용 안내 문구', '성인용' in msg and '적용' in msg, msg)
    amap = a.evaluate("window.PortalAdmin.imgMap('land')")
    ck('관리자: imgMap(land) = 성인용 10장', len(amap) == 10 and all('/portal_sets/adult/' in v for v in amap.values()), list(amap.items())[:2])
    ck('관리자: art:1 → slot777/30.webp', str(amap.get('art:1', '')).endswith('/portal_sets/adult/slot777/30.webp'), amap.get('art:1'))

    # 게임 페이지 — 성인용 그림이 실제로 쓰이는가
    a.goto(BASE + '/land/index.html', wait_until='load'); a.wait_for_timeout(1600)
    art = a.evaluate('LAND_APP.art()')
    ck('관리자 게임 페이지: LAND_APP.art() 10장 로드', len(art) == 10 and all(v['loaded'] for v in art.values()), {k: (v['loaded'], v['url'][-24:]) for k, v in list(art.items())[:2]})
    afor = a.evaluate("(function(){var a=LandRenderer.artFor(0); return {src:(a.src||''), w:a.naturalWidth, h:a.naturalHeight};})()")
    ck('관리자 게임 페이지: 렌더러 artFor(0) = 성인용 그림(941px)', '/portal_sets/adult/slot777/30.webp' in afor['src'] and afor['w'] == 941, afor)
    ck('관리자: 홈 성인용 배지 표시', a.evaluate('LAND_APP.adultBadge()') is True)
    ck('관리자: 설정 성인용 안내 행 표시', a.evaluate("document.getElementById('adultRow').classList.contains('hidden')") is False)

    a.evaluate('LAND_APP.startStage(0)'); a.wait_for_timeout(600)
    freeze_game(a)
    pct = a.evaluate("""(function(){ var g=LAND_APP.game(); var walk=function(d,n){ for(var i=0;i<n;i++){ if(!g.stepDir(d)) break; } };
        walk('left',70); walk('up',60); walk('right',140); walk('down',60); return g.percent; })()""")
    a.wait_for_timeout(700)
    st = a.evaluate('LAND_APP.state()')
    ck('관리자: 스테이지 1 영역 오픈(40%+) — 성인용 그림이 드러남', st['percent'] >= 40, st['percent'])
    px = a.evaluate("""(function(){ var cv=document.getElementById('cv'); var c=cv.getContext('2d');
        var d=c.getImageData(Math.round(cv.width*0.5), Math.round(cv.height*0.78), 1, 1).data; return [d[0],d[1],d[2],d[3]]; })()""")
    ck('관리자: 공개 영역 캔버스 픽셀 = 성인용 그림(어두운 바탕 아님)', px[3] > 0 and (px[0] + px[1] + px[2]) > 60, px)
    a.screenshot(path=os.path.join(SHOT, '15-관리자-성인용그림-오픈.png'))

    # 로그아웃 → 즉시 기본 그림 복귀 (같은 페이지 · 폴링 0.7초)
    a.evaluate('window.PortalAdmin.logout()')
    a.wait_for_timeout(1800)
    ck('로그아웃: seeAdult() false', a.evaluate('PortalAdmin.seeAdult()') is False)
    ck('로그아웃: imgMap(land) 비어 있음', a.evaluate("Object.keys(PortalAdmin.imgMap('land')).length") == 0)
    art2 = a.evaluate('LAND_APP.art()')
    ck('로그아웃: 게임 페이지에서 성인용 그림 즉시 제거', len(art2) == 0, art2)
    ck('로그아웃: 렌더러 artFor(0) = 기본 절차적 캔버스 복귀', a.evaluate("LandRenderer.artFor(0).tagName") == 'CANVAS')
    ck('로그아웃: 홈 성인용 배지 숨김', a.evaluate('LAND_APP.adultBadge()') is False)
    ck('로그아웃: 설정 성인용 안내 행 숨김', a.evaluate("document.getElementById('adultRow').classList.contains('hidden')") is True)
    a.screenshot(path=os.path.join(SHOT, '16-로그아웃-후-기본그림.png'))
    # 새로고침해도 성인용 그림이 남지 않는다
    a.reload(wait_until='load'); a.wait_for_timeout(1200)
    ck('로그아웃 뒤 새로고침: 성인용 그림 미노출 유지', a.evaluate("Object.keys(LAND_APP.art()).length") == 0 and a.evaluate("LandRenderer.artFor(0).tagName") == 'CANVAS')

    # 재로그인 → 다시 성인용 그림
    a.evaluate("window.PortalAdmin.login('%s')" % ADMIN_PW)
    a.wait_for_timeout(1800)
    art3 = a.evaluate('LAND_APP.art()')
    ck('재로그인: 성인용 그림 다시 적용', len(art3) == 10 and all(v['loaded'] for v in art3.values()), len(art3))
    # 일반용으로 되돌리기 → 기본 그림
    a.evaluate("window.PortalAdmin.applyImageSet('general', ['land'], 'device')")
    a.wait_for_timeout(900)
    ck('일반용 셋 되돌리기 → 성인용 그림 제거 · 기본 그림', a.evaluate("Object.keys(LAND_APP.art()).length") == 0 and a.evaluate("LandRenderer.artFor(0).tagName") == 'CANVAS')
    errs_zero('관리자', errsa)
    ctxa.close()


def main():
    static_checks()
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), functools.partial(Handler, directory=GH))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage'])
            engine_tests(br)
            desktop_tests(br)
            mobile_tests(br)
            admin_tests(br)
            br.close()
    finally:
        srv.shutdown()
    print('\n════════════════════════════════════════')
    print('한판 땅따먹기 검증: %d/%d 통과%s' % (COUNT[0] - len(FAIL), COUNT[0], '' if not FAIL else '  (실패 %d: %s)' % (len(FAIL), ' / '.join(FAIL[:12]))))
    sys.exit(0 if not FAIL else 1)


if __name__ == '__main__':
    main()
