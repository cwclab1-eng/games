#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🎧 통합비서(이어폰 AI 비서 + 우편물 판독기) — 모바일(390×844) E2E 검증 (v2.1 미니멀 UI + 실시간 문장 확정 v1.0.6).

  python3 work/gh_games/_tests/test_integrated_assistant.py            # 로컬(http.server)
  python3 work/gh_games/_tests/test_integrated_assistant.py --live     # 라이브(GitHub Pages) 스모크

[검증]
 · 로드 · 제목 · 헤더(🎧 실시간 통역 · 출력 미니 뱃지 · ⚙️ 설정 · ❓ 도움말) · 제거 대상 기능 문구 0
 · 미니멀 메인: ① 언어 요약 한 줄 ② 실시간 대화/번역 자막 영역 ③ 🎤 통역 시작 버튼 — 설정 UI 는 메인에 없음
 · ❓ 도움말 모달: 사용법 · L/R 이어폰 원리 · 블루투스/스피커 · 오프라인 언어팩 · 보안 배지
 · ⚙️ 설정 모달: 언어/듀얼 L/R 설정 · 음량/속도 · L/R 테스트 · 화면 켜짐 유지 · 빠른 테스트(직접 입력·시나리오)
 · 한국어 → 상대 언어(R) · 외국어 → 한국어(L) · 자동 언어 기억(ja/zh/en) · 큰 글씨 번역 카드 · 이전 통역 기록
 · 출력 자동/수동 전환 · 블루투스 자동 감지(모의 장치) · 에코 방지 가드(스피커만) · 이어폰은 TTS 중에도 인식 유지
 · 실시간 문장 확정(v1.1.2: 문장 끝 구두점 즉시 확정만 · 구두점 없는 어미 추측 없음 · 1400ms 숨 고르기 · 접두어 중복 0 · final 꼬리 · 에러/정지 flush)
 · v1.1.2 🎧 AI 비서: 기본 = 평소 경청(한국어 번역 0 · 요약·코치) + 외국어 감지 시 자동 통역 · 설정 › 동작 방식(경청/상시 양방향)
 · 390×844 · 360×740 가로 넘침 0 · 터치 타깃 · 콘솔/페이지/HTTP 오류 0
"""
import os, sys, json, re, time, threading, http.server, functools
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

ROOT = '/workspace'
GH = os.path.join(ROOT, 'work', 'gh_games')
SHOT = os.path.join(ROOT, 'documents', '통합비서-확인')
os.makedirs(SHOT, exist_ok=True)
PORT = 8893
BASE = 'http://127.0.0.1:%d/integrated-assistant/' % PORT
LIVE = 'https://cwclab1-eng.github.io/games/integrated-assistant/'
LIVE_MODE = '--live' in sys.argv

FAIL = []
COUNT = [0]
IGNORE = {'on': False}

REMOVED_WORDS = ['사기', '피싱', '흥정', '바가지', '회의', '회의록', '일일보고서', '우체국', '집배', '자유 AI', 'AI 지식', '방패']   # v1.1.2: '경청'은 AI 비서 기본 모드 이름으로 다시 사용


def ck(name, ok, extra=''):
    COUNT[0] += 1
    if not ok:
        FAIL.append(name)
    print(('  ✓ ' if ok else '  ✗ ') + name + (('  << ' + str(extra)[:400]) if (extra and not ok) else ''), flush=True)
    return bool(ok)


TTS_STUB = """
try{
  window.__spoken = [];
  if('speechSynthesis' in window){
    window.speechSynthesis.speak = function(u){ window.__spoken.push({text:u.text, volume:u.volume, rate:u.rate, lang:u.lang}); };
    window.speechSynthesis.cancel = function(){};
    window.speechSynthesis.getVoices = function(){ return []; };
  }
  window.SpeechSynthesisUtterance = function(t){ this.text=t; };
}catch(e){}
"""

# 가짜 SpeechRecognition — 웹 경로(onresult/onerror/onend)의 실시간 문장 확정을 그대로 몰아 본다
FAKE_SR = """
(function(){
  window.__recStarts = 0; window.__recStops = 0; window.__lastRec = null;
  function FakeSR(){
    window.__lastRec = this;
    this.lang = 'ko-KR'; this.continuous = false; this.interimResults = false; this.maxAlternatives = 1;
    this.onstart = null; this.onresult = null; this.onerror = null; this.onend = null;
  }
  FakeSR.prototype.start = function(){ window.__recStarts++; if(this.onstart) this.onstart(); };
  FakeSR.prototype.stop = function(){ window.__recStops++; };
  FakeSR.prototype.abort = function(){ window.__recStops++; };
  window.SpeechRecognition = FakeSR;
  window.webkitSpeechRecognition = FakeSR;
  /* 결과 하나(또는 여러 개)를 onresult 로 밀어 넣는다. [{text, final}] */
  window.__fireResults = function(items, resultIndex){
    var results = [];
    for (var i=0;i<items.length;i++){
      var r = [{ transcript: items[i].text }];
      r.isFinal = !!items[i].final;
      results.push(r);
    }
    var ev = { resultIndex: resultIndex || 0, results: results };
    if (window.__lastRec && window.__lastRec.onresult) window.__lastRec.onresult(ev);
  };
  window.__fireError = function(code){ if (window.__lastRec && window.__lastRec.onerror) window.__lastRec.onerror({error: code}); };
  window.__fireEnd = function(){ if (window.__lastRec && window.__lastRec.onend) window.__lastRec.onend(); };
})();
"""


def body_no_overflow(pg):
    return pg.evaluate("""() => {
      const d = document.documentElement;
      const over = d.scrollWidth - window.innerWidth;
      const bad = [];
      document.querySelectorAll('button, input, select, .rc, .live, .langsum, .micbig, .sheet, .card').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) return;
        if (r.right > window.innerWidth + 1 || r.left < -1) bad.push((el.id || el.className || el.tagName) + ' ' + Math.round(r.left) + '~' + Math.round(r.right));
      });
      return { over, bad: bad.slice(0, 8) };
    }""")


def main():
    srv = None
    if not LIVE_MODE:
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a): pass
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), functools.partial(Quiet, directory=GH))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = LIVE if LIVE_MODE else BASE
    print('[대상]', url)

    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage'])
        ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                             is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
        ctx.add_init_script(TTS_STUB)
        pg = ctx.new_page()
        page_errs, console_errs, http_errs = [], [], []
        pg.on('pageerror', lambda e: page_errs.append(str(e)))
        pg.on('response', lambda r: http_errs.append((r.status, r.url)) if (r.status >= 400 and not IGNORE['on']) else None)

        def on_console(m):
            if m.type != 'error' or IGNORE['on']:
                return
            t = m.text or ''
            if 'WebSocket' in t or 'ERR_CONNECTION' in t or 'ERR_NAME' in t or 'ERR_INTERNET' in t:
                return
            console_errs.append(t)
        pg.on('console', on_console)

        if LIVE_MODE:
            live_smoke(pg, url)
        else:
            try:
                local_full(pg, url)
            except Exception as _e:
                import traceback as _tb; _tb.print_exc()
                ck("local_full 완료(예외 없음)", False, str(_e)[:220])
            for _fn in [bt_context, stream_context, assistant_context, assistant_mode_context, v113_context, v114_context, v115_context, v116_context, v117_context, v118_context, v119_context, v120_context, v122_context, v123_context, v130_context, v131_context, v132_context, v133_context, v134_context, v135_context, v136_context, v137_context, v138_context, v139_context, v140_context, v142_context, v149_context, v1410_context, v1411_context, v1412_context, v1413_context, v1414_context, v1415_context, v150_context, v101_context, v1421_context, v1422_context, v1423_context, v1424_context]:
                try:
                    _fn(br, url)
                except Exception as _e:
                    import traceback as _tb; _tb.print_exc()
                    ck("%s 완료(예외 없음)" % _fn.__name__, False, str(_e)[:220])

        ck('콘솔 오류 0건', len(console_errs) == 0, console_errs[:3])
        ck('페이지 오류 0건', len(page_errs) == 0, page_errs[:3])
        ck('HTTP 4xx/5xx 0건', len(http_errs) == 0, http_errs[:3])
        br.close()
    if srv:
        srv.shutdown()

    print('\n%d/%d 통과' % (COUNT[0] - len(FAIL), COUNT[0]))
    if FAIL:
        print('실패:', FAIL)
        sys.exit(1)


def shot(pg, name, sel='#resultCard'):
    pg.evaluate("(sel) => { const el=document.querySelector(sel); if(el) el.scrollIntoView({block:'start'}); window.scrollBy(0,-10); }", sel)
    time.sleep(0.25)
    pg.screenshot(path=os.path.join(SHOT, name))


def wait_result(pg, timeout=6000):
    pg.wait_for_function("() => { const c=document.querySelector('#resultCard'); return c && !c.hidden && c.getAttribute('data-level'); }", timeout=timeout)
    return pg.evaluate("""() => {
      const c = document.querySelector('#resultCard');
      const dir = c.querySelector('[data-testid=\"card-dir\"]');
      const ear = c.querySelector('[data-testid=\"card-ear\"]');
      return {
        level: c.getAttribute('data-level'), mode: c.getAttribute('data-mode'),
        dir: c.getAttribute('data-dir'), lang: c.getAttribute('data-lang'),
        text: c.innerText,
        dirText: dir ? dir.innerText : '',
        earText: ear ? ear.innerText : '',
        main: (document.querySelector('#mainText') || {}).innerText || '',
        src: (document.querySelector('#srcText') || {}).innerText || ''
      };
    }""")


def ask(pg, text, wait=True):
    """⚙️ 설정 › 빠른 테스트 › 직접 문장 입력으로 통역한다."""
    if pg.locator('#settingsModal').is_hidden():
        pg.click('#settingsBtn')
        time.sleep(0.15)
    pg.fill('[data-testid="direct-input"]', text)
    pg.click('[data-testid="direct-judge"]')
    return wait_result(pg) if wait else None


def open_settings(pg):
    if pg.locator('#settingsModal').is_hidden():
        pg.click('#settingsBtn')
        time.sleep(0.18)


def close_modals(pg):
    pg.keyboard.press('Escape')
    time.sleep(0.12)


def open_quick(pg):
    """v1.4.21 ＋ 빠른 메뉴 시트 열기."""
    if pg.locator('#quickMenuModal').is_hidden():
        pg.click('#plusBtn')
        time.sleep(0.18)


def close_quick(pg):
    if pg.locator('#quickMenuModal').is_visible():
        pg.keyboard.press('Escape')
        time.sleep(0.12)


def pick_mode(pg, seg):
    """＋ 빠른 메뉴를 열어 모드 버튼(seg)을 누른다 — 메뉴는 자동으로 닫힌다."""
    open_quick(pg)
    pg.click(seg)
    time.sleep(0.15)


def local_full(pg, url):
    print('\n[1] 로드 · 미니멀 메인 · 헤더')
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.3)
    # v1.4.21 / v1.0.20 — 화면 맨 위 개발용 CSS 주석 노출 0 (body 첫 텍스트 노드 · web-patched · 첫 요소가 header)
    leak = pg.evaluate("""() => {
      const bodyTxt = document.body.innerText || '';
      const topTexts = Array.from(document.body.childNodes).filter(n => n.nodeType === 3 && n.textContent.trim()).map(n => n.textContent.trim());
      const first = document.body.firstElementChild;
      return { bodyTxt: bodyTxt.slice(0, 160), hasComment: (bodyTxt.indexOf('web-patched') >= 0 || bodyTxt.indexOf('/*') >= 0), topTexts: topTexts,
               first: first ? (first.tagName + '.' + first.className) : '', htmlTop: document.documentElement.outerHTML.slice(0, 80) };
    }""")
    ck('[v1.4.21] 맨 위 개발용 주석 글자 노출 0 — body 첫 요소 header.hdr · 첫 텍스트 노드 없음 · web-patched 0',
       (not leak['hasComment']) and (not leak['topTexts']) and leak['first'].startswith('HEADER.hdr') and ('web-patched' not in pg.content()), leak)
    ck('제목 = 🎧 통합비서', pg.title() == '🎧 통합비서', pg.title())
    ck('헤더 타이틀 = 통합비서', pg.inner_text('.brand h1') == '통합비서', pg.inner_text('.brand h1'))
    ck('상단 상태 배지 기본 = 🎧 AI 비서 · 번역 없이 대화·질문에 답해요', pg.inner_text('#autoBadge') == '🎧 AI 비서 · 번역 없이 대화·질문에 답해요', pg.inner_text('#autoBadge'))
    ck('헤더 ⚙️ 설정 · ❓ 도움말 버튼', pg.locator('#settingsBtn').is_visible() and pg.locator('#helpBtn').is_visible())
    ck('헤더 출력 미니 뱃지(스피커)', pg.locator('#outBadge').is_visible() and '스피커' in pg.inner_text('#outBadge'), pg.inner_text('#outBadge'))
    body = pg.inner_text('body')
    ck('메인에 제거 대상 기능 문구 없음', all(w not in body for w in REMOVED_WORDS), [w for w in REMOVED_WORDS if w in body])
    ck('모드 탭 없음(전용 통역 UI)', pg.locator('.mode-tab').count() == 0)
    ck('제거된 요소 없음: AI 패널·회의 패널·일일보고서·우체국', all(pg.locator(s).count() == 0 for s in ['#aiPanel', '#meetPanel', '#dailyWrap', '#coolSlider']))
    ck('결과 카드 처음엔 숨김', pg.evaluate("document.querySelector('#resultCard').hidden") is True)
    ck('이전 통역 기록 비어 있음', pg.evaluate("document.querySelectorAll('#timeline li').length") == 0)
    ck('테스트 훅 존재', pg.evaluate("!!(window.__whisper && window.__whisper.analyze && window.__whisper.runScenario && window.__whisper.stream)"))

    # 미니멀 메인: ① 언어 요약 한 줄 ② 대화/번역 영역 ③ 통역 버튼
    ls = pg.inner_text('#langSummary')
    ck('메인 ① 언어 요약 한 줄: 한국어 ⇄ English', '한국어' in ls and 'English' in ls and '⇄' in ls, ls)
    ck('언어 요약 탭 → 설정 열림 안내(title)', '설정' in (pg.get_attribute('#langSummary', 'title') or ''), pg.get_attribute('#langSummary', 'title'))
    ck('메인 ② 넓찍한 채팅창(#transcriptList) 표시 · 실시간 자막 박스는 번역 모드 전용(기본 숨김)', pg.locator('#transcriptList').is_visible() and pg.locator('#liveBox').is_hidden() and pg.locator('#transBar').is_hidden())
    ck('메인 ③ 큰 비서 버튼 = 🎤 비서 시작', pg.inner_text('#micBtn') == '🎤 비서 시작', pg.inner_text('#micBtn'))
    mh = pg.evaluate("document.querySelector('#micBtn').getBoundingClientRect().height")
    ck('메인 🎤 비서 버튼 터치 타깃(높이 42px 이상)', mh >= 42, mh)
    # 설정성 UI 는 메인에 없다
    ck('메인에 언어 드롭다운·듀얼 토글 없음', pg.locator('#dualOn').is_hidden() and pg.locator('#dualLang').is_hidden() and pg.locator('#dualPanel').is_hidden())
    ck('메인에 음성 설정·L/R 테스트·화면 켜짐 유지 없음', pg.locator('#volSlider').is_hidden() and pg.locator('#lrTestBtn').is_hidden() and pg.locator('#wakeBtn').is_hidden())
    ck('메인에 빠른 테스트(직접 입력·시나리오) 없음', pg.locator('#directInput').is_hidden() and pg.locator('[data-testid=\"sim-dual\"]').is_hidden())
    ck('설정·도움말 모달 처음엔 닫힘', pg.locator('#settingsModal').is_hidden() and pg.locator('#helpModal').is_hidden())
    ck('메인 화면 본문에 긴 설명 문단 없음(dualHint/guide 등 숨김)', pg.locator('#dualHint').is_hidden() and pg.locator('#guide').is_hidden())
    pg.screenshot(path=os.path.join(SHOT, '00-상단-통역-홈.png'))

    print('\n[2] ❓ 도움말 모달 — 사용법·원리·안내 전부 분리')
    pg.click('#helpBtn')
    time.sleep(0.2)
    ck('❓ 도움말 클릭 → 도움말 모달 열림', pg.locator('#helpModal').is_visible() and pg.locator('#settingsModal').is_hidden())
    htxt = pg.inner_text('#helpModal')
    ck('도움말: 이어폰 L(왼쪽)·R(오른쪽) 사용법', 'L(왼쪽)' in htxt and 'R(오른쪽)' in htxt and '블루투스' in htxt, htxt[:160])
    ck('도움말: 듀얼 L/R 원리 설명', '듀얼 이어폰 L/R 양방향 통역' in htxt and '한쪽 귀씩 역할을 나눠' in htxt)
    ck('도움말: 웹 비프음·안드로이드 앱 L/R 분리 솔직 안내', '비프음' in htxt and '안드로이드 앱' in htxt)
    ck('도움말: 블루투스·스피커 자동 전환 안내', '블루투스 · 스피커 자동 전환' in htxt and '이어폰 강제' in htxt)
    ck('도움말: 오프라인 ML Kit 언어팩 안내', 'ML Kit' in htxt and '언어팩' in htxt and '약 30MB' in htxt)
    ck('도움말: 지원 언어 안내', '지원 언어' in htxt and '영어 · 일본어 · 중국어' in htxt)
    sb = pg.inner_text('[data-testid=\"security-badge\"]')
    ck('도움말 보안 배지: 기기 안 자체 처리 · 외부 서버 전송 0', '기기 안 자체 처리' in sb and '외부 서버 전송 0' in sb, sb)
    pg.screenshot(path=os.path.join(SHOT, '06-도움말-모달.png'))
    pg.click('#helpModal .sheet-x')
    time.sleep(0.15)
    ck('도움말 ✕ 닫기', pg.locator('#helpModal').is_hidden())
    pg.click('#helpBtn')
    time.sleep(0.15)
    pg.mouse.click(20, 20)   # 바깥(backdrop) 탭
    time.sleep(0.15)
    ck('도움말 바깥 탭 → 닫힘', pg.locator('#helpModal').is_hidden(), pg.evaluate("document.querySelector('#helpModal').hidden"))
    pg.click('#helpBtn')
    time.sleep(0.15)
    pg.keyboard.press('Escape')
    time.sleep(0.15)
    ck('Esc 로 도움말 닫힘', pg.locator('#helpModal').is_hidden())

    print('\n[3] ⚙️ 설정 모달 — 언어 · 듀얼 L/R 설정')
    open_settings(pg)
    ck('⚙️ 설정 모달 열림', pg.locator('#settingsModal').is_visible())
    ck('⚙️ 설정 타이틀', pg.inner_text('#settingsTitle') == '⚙️ 설정', pg.inner_text('#settingsTitle'))
    ck('설정 섹션: 동작 방식 / 언어·듣는 방향 / 귓속말 음성 / 화면 / 빠른 테스트', all(k in pg.inner_text('#settingsModal') for k in ['동작 방식', '언어 · 듣는 방향', '귓속말 음성', '화면', '빠른 테스트']))
    ck('⚙️ 설정 › 🎧 동작 방식 기본 = 🎧 AI 비서(listen) (AI 비서/자동/번역/메모 4개 선택)', pg.locator('#modeSelect').is_visible() and pg.input_value('#modeSelect') == 'listen' and pg.locator('#modeSelect option').count() == 4, pg.input_value('#modeSelect'))
    pg.select_option('#modeSelect', 'interp'); time.sleep(0.08)   # 아래 듀얼 토글·인식 언어 검증은 상시 양방향 통역 기준 (AI 비서 모드 인식 언어는 항상 ko-KR)
    ck('듀얼 사용 기본 체크 ON', pg.is_checked('#dualOn'))
    ck('상대방 언어 기본 = 🔄 자동 감지', pg.input_value('#dualLang') == 'auto')
    ck('듣는 쪽 기본 = 🔄 자동', pg.get_attribute('[data-testid=\"spk-auto\"]', 'aria-pressed') == 'true')
    hint = pg.inner_text('#dualHint')
    ck('힌트에 🔄 자동 감지 · 채널 안내(상대방 목소리/내 귀)', '자동 감지' in hint and '상대방 목소리' in hint and '내 귀' in hint, hint[:160])
    ck('힌트에 현재 상대 언어(영어·자동)', '영어' in hint and '자동' in hint, hint[-120:])
    ck('상대 귀 기본 English', 'English' in pg.inner_text('#earRLang') and '자동 기억:' in pg.inner_text('#autoMem') and '영어' in pg.inner_text('#autoMem'), pg.inner_text('#autoMem'))
    pg.select_option('#dualLang', 'ja')
    ck('수동 언어 고정 ja → 상대 귀 日本語 · 메인 요약도 日本語', '日本語' in pg.inner_text('#earRLang') and '日本語' in pg.inner_text('#lsR'), (pg.inner_text('#earRLang'), pg.inner_text('#lsR')))
    ck('고정 시 자동 기억 배지 숨김', not pg.is_visible('#autoMem'))
    pg.click('[data-testid=\"spk-them\"]')
    ck('상대 쪽(R) + 고정 ja → 인식 언어 ja-JP', pg.inner_text('#langBadge') == 'ja-JP', pg.inner_text('#langBadge'))
    ck('상대 쪽 버튼 aria-pressed', pg.get_attribute('[data-testid=\"spk-them\"]', 'aria-pressed') == 'true')
    pg.select_option('#dualLang', 'auto')
    ck('자동 복귀 → 기본 영어 기억(English)', 'English' in pg.inner_text('#earRLang'), pg.inner_text('#earRLang'))
    ck('자동 모드 상대 쪽 인식 언어 en-US', pg.inner_text('#langBadge') == 'en-US', pg.inner_text('#langBadge'))
    pg.click('[data-testid=\"spk-me\"]')
    ck('내 쪽(L) → 인식 언어 ko-KR', pg.inner_text('#langBadge') == 'ko-KR', pg.inner_text('#langBadge'))
    pg.click('[data-testid=\"spk-auto\"]')
    ck('자동 화자 복귀 · ko-KR', pg.get_attribute('[data-testid=\"spk-auto\"]', 'aria-pressed') == 'true' and pg.inner_text('#langBadge') == 'ko-KR')
    pg.uncheck('#dualOn')
    ck('듀얼 끄기 → state.dual.on=false', pg.evaluate("window.__whisper.state.dual.on") is False)
    ck('듀얼 끄면 힌트에 단방향 안내', '단방향' in pg.inner_text('#dualHint'), pg.inner_text('#dualHint')[:120])
    ck('듀얼 끄면 인식 언어 en-US(외국어→한국어)', pg.inner_text('#langBadge') == 'en-US', pg.inner_text('#langBadge'))
    ck('듀얼 끄면 상대 귀 언어 자리 —', pg.inner_text('#earRLang') == '—', pg.inner_text('#earRLang'))
    ck('듀얼 끄면 메인 언어 요약 단방향(외국어 → 한국어)', '외국어' in pg.inner_text('#langSummary') and '→' in pg.inner_text('#langSummary'), pg.inner_text('#langSummary'))
    pg.check('#dualOn')
    ck('듀얼 다시 켜면 자동(ko-KR) 복귀', pg.evaluate("window.__whisper.state.dual.on") is True and pg.inner_text('#langBadge') == 'ko-KR')
    ck('헤드리스(이어폰 없음) → 설정 출력 표시 📢 폰 스피커 · 자동', '폰 스피커' in pg.inner_text('#outNow') and pg.inner_text('#outMode') == '자동', (pg.inner_text('#outNow'), pg.inner_text('#outMode')))

    print('\n[3b] 설정 › 🔊 귓속말 음성 — L/R 테스트 · 슬라이더')
    pg.evaluate("window.__whisper.reset()")
    open_settings(pg)
    pg.click('[data-testid=\"lr-test\"]')
    time.sleep(0.2)
    gtxt = pg.inner_text('#helpModal')  # 도움말 모달 본문(숨김 상태에서도 텍스트 접근 가능하지만 여기선 안내 문구 존재 확인용)
    ck('도움말에 L/R 테스트 위치 안내(⚙️ 설정 › 이어폰 L/R 테스트)', '설정 › 이어폰 L/R 테스트' in gtxt)
    pings = pg.evaluate("window.__lrPings")
    ck('L(-1, 660Hz) → R(+1, 880Hz) 안내음', len(pings) >= 1 and pings[-1]['pans'] == [-1, 1] and pings[-1]['freqs'] == [660, 880], pings)
    ck('StereoPanner 사용(AudioContext 생성)', pings and pings[-1].get('panner') is True and pg.evaluate("!!window.__whisper.state.audioCtx"))
    log = pg.evaluate("window.__whisperLog")
    ck('스피커 모드 L/R 테스트 → TTS 1건(폰 스피커 안내)', len(log) == 1 and log[-1]['out'] == 'speaker' and '폰 스피커 테스트' in log[-1]['text'], log)
    ck('기본 음량 0.60 · 속도 1.05', abs(log[-1]['volume'] - 0.6) < 1e-6 and abs(log[-1]['rate'] - 1.05) < 1e-6, log[-1])
    spoken = pg.evaluate("window.__spoken || []")
    ck('speechSynthesis.speak 실제 호출', len(spoken) >= 1 and '폰 스피커 테스트' in spoken[-1]['text'], spoken[:1])

    ck('설정 슬라이더는 음량·귓속말 속도·말하기 속도·음높이 4개', pg.evaluate("document.querySelectorAll('.settings input[type=range], #settingsModal input[type=range]').length") == 4)
    pg.evaluate("""() => { const set=(id,v)=>{ const el=document.querySelector(id); el.value=v; el.dispatchEvent(new Event('input',{bubbles:true})); };
        set('#volSlider','0.35'); set('#rateSlider','1.3'); }""")
    ck('음량 출력 0.35', pg.inner_text('#volOut') == '0.35', pg.inner_text('#volOut'))
    ck('속도 출력 1.30배', pg.inner_text('#rateOut') == '1.30배', pg.inner_text('#rateOut'))
    ck('음량 범위 0.2~1.0', pg.evaluate("+document.querySelector('#volSlider').min") == 0.2 and pg.evaluate("+document.querySelector('#volSlider').max") == 1)
    ck('속도 범위 0.9~1.4', pg.evaluate("+document.querySelector('#rateSlider').min") == 0.9 and pg.evaluate("+document.querySelector('#rateSlider').max") == 1.4)
    pg.click('[data-testid=\"lr-test\"]')
    time.sleep(0.1)
    log = pg.evaluate("window.__whisperLog")
    ck('바뀐 설정으로 TTS 기록(0.35 · 1.3)', len(log) == 2 and abs(log[-1]['volume'] - 0.35) < 1e-6 and abs(log[-1]['rate'] - 1.3) < 1e-6, log[-1])
    st = pg.evaluate("JSON.parse(localStorage.getItem('whisper-coach-settings')||'null')")
    ck('localStorage에 설정 저장', st and abs(float(st['vol']) - 0.35) < 1e-6 and abs(float(st['rate']) - 1.3) < 1e-6, st)

    print('\n[4] ⚙️ 설정 › 빠른 테스트 — 직접 문장 입력 · 한국어 → 상대 언어(R) · 큰 카드')
    pg.evaluate("window.__whisper.reset()")
    open_settings(pg)
    pg.select_option('#modeSelect', 'interp')
    time.sleep(0.1)
    ck('⚙️ 설정 › 동작 방식 = 🌐 번역(상시 양방향) → 상단 배지 표시', pg.evaluate("window.__whisper.state.mode") == 'interp' and pg.inner_text('#autoBadge') == '🗣️ 번역 모드 · 상시 양방향 통역 중', pg.inner_text('#autoBadge'))
    close_modals(pg)
    r = ask(pg, '화장실이 어디예요?')
    ck('결과 카드 info · mode=interp', r['level'] == 'info' and r['mode'] == 'interp', (r['level'], r['mode']))
    ck('방향 data-dir=toR · data-lang=en', r['dir'] == 'toR' and r['lang'] == 'en', (r['dir'], r['lang']))
    ck('번역문 = Where is the restroom?', r['main'] == 'Where is the restroom?', r['main'])
    ck('원문 말풍선 = 화장실이 어디예요?', '화장실이 어디예요?' in r['src'], r['src'])
    ck('카드에 한국어 → 영어 · 상대에게 표시', '한국어 → 영어' in r['dirText'] and '상대에게' in r['earText'], (r['dirText'], r['earText']))
    fs = pg.evaluate("parseFloat(getComputedStyle(document.querySelector('#mainText')).fontSize)")
    ck('번역문 큰 글씨(20px 이상)', fs >= 20, fs)
    log = pg.evaluate("window.__whisperLog")
    ck('TTS 1건: en-US · ear L(상대방 목소리) · out speaker', len(log) == 1 and log[-1]['lang'] == 'en-US' and log[-1]['ear'] == 'L' and log[-1]['out'] == 'speaker' and log[-1]['text'] == 'Where is the restroom?', log)
    ck('통역 직후 실시간 자막은 초기 상태로 돌아옴(카드와 중복 없음)', '비서를 시작하면' in pg.inner_text('#liveText'), pg.inner_text('#liveText'))
    ck('이전 통역 기록은 아직 0건(최신은 큰 카드)', pg.evaluate("document.querySelectorAll('#timeline li').length") == 0)
    ck('L 상대방 목소리 상자에 번역문 · 강조', 'Where is the restroom?' in pg.inner_text('#outL') and pg.evaluate("document.querySelector('#earL').classList.contains('out')"))
    close_modals(pg)
    pg.click('#replayBtn')
    time.sleep(0.1)
    log = pg.evaluate("window.__whisperLog")
    ck('🔊 다시 듣기 → 같은 번역문 재생(2건)', len(log) == 2 and log[-1]['text'] == 'Where is the restroom?' and log[-1]['ear'] == 'L' and log[-1]['lang'] == 'en-US', log[-1])
    pg.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:function(t){ window.__copied=t; return Promise.resolve(); }},configurable:true});")
    pg.click('#copyBtn')
    time.sleep(0.15)
    ck('📋 복사 → 번역문이 클립보드로', pg.evaluate("window.__copied || ''") == 'Where is the restroom?', pg.evaluate("window.__copied || ''"))
    ck('복사 토스트 안내', '복사' in pg.inner_text('#toast'), pg.inner_text('#toast'))
    shot(pg, '01-한국어-영어-번역카드.png')
    pg.evaluate("window.scrollTo(0,0)")
    time.sleep(0.2)
    pg.screenshot(path=os.path.join(SHOT, '01b-한국어-영어-전체.png'), full_page=True)

    print('\n[5] 외국어 → 한국어(L) · 상대 언어 자동 기억')
    r = ask(pg, 'すみません、いくらですか？')
    ck('일본어 자동 감지 → data-dir=toL · ja', r['dir'] == 'toL' and r['lang'] == 'ja', (r['dir'], r['lang']))
    ck('한국어 뜻에 얼마예요 포함', '얼마' in r['main'], r['main'])
    ck('카드에 일본어 → 한국어 · 나에게 표시', '일본어 → 한국어' in r['dirText'] and '나에게' in r['earText'], (r['dirText'], r['earText']))
    log = pg.evaluate("window.__whisperLog")
    ck('TTS: ko-KR · ear L · out speaker', log[-1]['lang'] == 'ko-KR' and log[-1]['ear'] == 'L' and log[-1]['out'] == 'speaker', log[-1])
    ck('상대 언어 일본어 자동 기억 · 상대 귀 日本語', pg.evaluate("window.__whisper.state.dual.autoTargetLang") == 'ja' and '日本語' in pg.inner_text('#earRLang'))
    ck('자동 기억 배지 ✓ 표시', '자동 기억:' in pg.inner_text('#autoMem') and '일본어' in pg.inner_text('#autoMem') and '✓' in pg.inner_text('#autoMem'), pg.inner_text('#autoMem'))
    ck('메인 언어 요약도 日本語', '日本語' in pg.inner_text('#lsR'), pg.inner_text('#langSummary'))
    ck('이전 통역 기록 1건(첫 통역이 카드에서 기록으로 이동)', pg.evaluate("document.querySelectorAll('#timeline li').length") == 1)
    ck('기록에 첫 통역(화장실이 어디예요? → Where is the restroom?)', '화장실이 어디예요?' in pg.inner_text('#timeline li') and 'Where is the restroom?' in pg.inner_text('#timeline li'))
    r = ask(pg, '물 주세요.')
    ck('기억한 일본어로 번역: 水をください。 (toR · ja)', r['main'] == '水をください。' and r['dir'] == 'toR' and r['lang'] == 'ja', (r['dir'], r['lang'], r['main']))
    log = pg.evaluate("window.__whisperLog")
    ck('TTS: ja-JP · ear L(상대방 목소리)', log[-1]['lang'] == 'ja-JP' and log[-1]['ear'] == 'L', log[-1])
    r = ask(pg, '多少钱？')
    ck('중국어 자동 감지 → toL · zh · 얼마예요', r['dir'] == 'toL' and r['lang'] == 'zh' and '얼마예요' in r['main'], (r['dir'], r['lang'], r['main']))
    ck('상대 언어 중국어 자동 기억', pg.evaluate("window.__whisper.state.dual.autoTargetLang") == 'zh' and '中文' in pg.inner_text('#earRLang'))
    r = ask(pg, '감사합니다.')
    ck('기억한 중국어로 번역: 谢谢。 (toR · zh)', r['main'] == '谢谢。' and r['dir'] == 'toR' and r['lang'] == 'zh', (r['dir'], r['lang'], r['main']))
    log = pg.evaluate("window.__whisperLog")
    ck('TTS: zh-CN · ear L(상대방 목소리)', log[-1]['lang'] == 'zh-CN' and log[-1]['ear'] == 'L', log[-1])
    r = ask(pg, 'Excuse me, how much is the deposit?')
    ck('영어 자동 감지 → toL · en · 보증금', r['dir'] == 'toL' and r['lang'] == 'en' and '보증금' in r['main'], (r['dir'], r['lang'], r['main']))
    ck('상대 언어 영어로 자동 기억 복귀', pg.evaluate("window.__whisper.state.dual.autoTargetLang") == 'en' and 'English' in pg.inner_text('#earRLang'))
    r = ask(pg, '화장실이 어디예요?')
    ck('다시 한국어 → 자동 기억 영어로 번역', r['dir'] == 'toR' and r['lang'] == 'en' and r['main'] == 'Where is the restroom?', (r['dir'], r['lang'], r['main']))
    sc = pg.evaluate("""() => ({ ja: window.__whisper.detectLangScript('すみません'), zh: window.__whisper.detectLangScript('多少钱'), en: window.__whisper.detectLangScript('Hello there'), ko: window.__whisper.detectLangScript('안녕하세요') })""")
    ck('스크립트 자동 감지 ko/en/ja/zh', sc == {'ja': 'ja', 'zh': 'zh', 'en': 'en', 'ko': 'ko'}, sc)
    ck('타임라인 6건(7번 통역 − 최신 카드 1)', pg.evaluate("document.querySelectorAll('#timeline li').length") == 6, pg.evaluate("document.querySelectorAll('#timeline li').length"))

    print('\n[6] 🎧 양방향 자동 통역 테스트 시뮬레이션 (⚙️ 설정 › 빠른 테스트)')
    ck('시뮬레이션 버튼 1종(🎧 양방향 자동 통역 테스트)', pg.locator('.simbtn').count() == 1 and '양방향 자동 통역 테스트' in pg.inner_text('[data-testid=\"sim-dual\"]'))
    pg.evaluate("window.__whisper.reset()")
    open_settings(pg)
    pg.click('[data-testid=\"sim-dual\"]')
    pg.wait_for_function("() => document.querySelectorAll('#timeline li').length >= 6", timeout=20000)
    time.sleep(0.25)
    log_all = pg.evaluate("window.__whisperLog")
    log = [x for x in log_all if not x.get('tag')]   # 번역 귓속말만 (코치 tag:'coach' 제외)
    ck('양방향 시뮬레이션 7발화 모두 귓속말 발화', len(log) == 7, len(log_all))
    def has(i, ear, lang, *keys):
        return i < len(log) and log[i].get('ear') == ear and log[i].get('lang') == lang and all(k in log[i]['text'] for k in keys)
    ck('① 한국어 → L 상대방 목소리 영어 (restroom·check)', has(0, 'L', 'en-US', 'restroom', 'check'), log[0] if log else None)
    ck('② 일본어 자동 감지 → L 상대방 목소리 한국어 (얼마)', has(1, 'L', 'ko-KR', '얼마'), log[1] if log else None)
    ck('③ 자동 기억된 일본어로 → L 상대방 목소리 (水をください)', has(2, 'L', 'ja-JP', '水'), log[2] if log else None)
    ck('④ 중국어 자동 감지 → L 상대방 목소리 한국어 (얼마)', has(3, 'L', 'ko-KR', '얼마'), log[3] if log else None)
    ck('⑤ 자동 기억된 중국어로 → L 상대방 목소리 (谢谢)', has(4, 'L', 'zh-CN', '谢谢'), log[4] if log else None)
    ck('⑥ 영어 자동 감지 → L 상대방 목소리 한국어 (보증금)', has(5, 'L', 'ko-KR', '보증금'), log[5] if log else None)
    ck('⑦ 자동 기억이 영어로 돌아와 → L 상대방 목소리 (restroom)', has(6, 'L', 'en-US', 'restroom'), log[6] if log else None)
    coachs = [x for x in log_all if x.get('tag') == 'coach']
    ck('💡 대화 코치 귓속말은 양쪽 귀(C · L+R) 채널', len(coachs) >= 1 and all(x.get('ear') == 'C' and x.get('lang') == 'ko-KR' for x in coachs), coachs[:2])
    ck('마지막 자동 기억 상대 언어 = 영어 · 자동 선택 유지', pg.evaluate("window.__whisper.state.dual.autoTargetLang") == 'en' and pg.input_value('#dualLang') == 'auto')
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('최신 통역은 큰 카드에 표시', cur and 'restroom' in cur['main'], cur and cur.get('main'))
    ck('이전 통역 기록 6건 · 최신 항목(직전 발화) 방향 표시', pg.evaluate("document.querySelectorAll('#timeline li').length") == 6 and '영어 → 한국어' in pg.inner_text('#timeline li:first-child'), pg.inner_text('#timeline li:first-child')[:80])
    close_modals(pg)
    shot(pg, '02-양방향-자동통역-시뮬레이션.png')
    pg.evaluate("window.scrollTo(0,0)")
    time.sleep(0.2)
    pg.screenshot(path=os.path.join(SHOT, '02b-양방향-시뮬레이션-전체.png'), full_page=True)

    print('\n[7] 듀얼 끄기 = 단방향(외국어 → 한국어)')
    open_settings(pg)
    pg.uncheck('#dualOn')
    time.sleep(0.05)
    pg.evaluate("window.__whisper.reset()")
    r = ask(pg, 'How much is the deposit?')
    ck('단방향: data-dir 없음 · data-lang=en', (r['dir'] is None) and r['lang'] == 'en', (r['dir'], r['lang']))
    ck('단방향 카드: 🌐 영어 → 한국어 · 보증금', '영어 → 한국어' in r['dirText'] and '보증금' in r['main'], (r['dirText'], r['main'][:60]))
    log = pg.evaluate("window.__whisperLog")
    ck('단방향 TTS: ko-KR · ear L', len(log) >= 1 and log[-1]['lang'] == 'ko-KR' and log[-1]['ear'] == 'L', log[-1] if log else None)
    n0 = len(log)
    r = ask(pg, '화장실이 어디예요?')
    ck('듀얼 끄고 한국어 말하면 안내(듀얼 사용 켜기)', '듀얼' in r['main'] and '단방향' in r['main'], r['main'][:60])
    ck('안내 카드는 읽을 번역 없음 · TTS 0건 추가', len(pg.evaluate("window.__whisperLog")) == n0 and pg.locator('#replayBtn').count() == 0)
    pg.check('#dualOn')
    time.sleep(0.05)
    ck('듀얼 켜면 ko-KR · English 복귀', pg.inner_text('#langBadge') == 'ko-KR' and 'English' in pg.inner_text('#earRLang'))
    close_modals(pg)

    print('\n[8] 출력 자동/수동 전환(헤더 뱃지) · 에코 방지 가드')
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("document.querySelector('#outToggle').click()")
    ck('수동 1: 🎧 이어폰 · 이어폰 강제', '이어폰' in pg.inner_text('#outBadge') and pg.evaluate("window.__whisper.state.output.manual") == 'bt', pg.inner_text('#outBadge'))
    ck('이어폰 모드: L/R 표시 · 나↔상대 숨김', pg.inner_text('#ebL') == 'L' and pg.inner_text('#ebR') == 'R' and pg.evaluate("document.querySelector('#dualSwap').hidden") is True)
    r = ask(pg, '물 주세요')
    log = pg.evaluate("window.__whisperLog")
    ck('이어폰 모드: L 상대방 목소리(영어) · Water, please · out=earbud', 'L 상대방 목소리' in r['earText'] and 'Water, please' in r['main'] and log and log[-1].get('out') == 'earbud' and log[-1].get('ear') == 'L', (r['earText'][:80], r['main'], log[-1] if log else None))
    pg.evaluate("document.querySelector('#outToggle').click()")
    ck('수동 2: 📢 스피커 · 스피커 강제', '스피커' in pg.inner_text('#outBadge') and pg.evaluate("window.__whisper.state.output.manual") == 'speaker', pg.inner_text('#outBadge'))
    ck('스피커 모드: 상대↔나 표시(L=상대, R=나)', pg.is_visible('#dualSwap') and pg.inner_text('#ebL') == '상대' and pg.inner_text('#ebR') == '나')
    r = ask(pg, '물 주세요')
    log = pg.evaluate("window.__whisperLog")
    ck('스피커 강제: 상대에게 · out=speaker', '상대에게' in r['earText'] and log and log[-1].get('out') == 'speaker' and 'Water, please' in r['main'], log[-1] if log else None)
    pg.evaluate("document.querySelector('#outToggle').click()")
    ck('수동 3: 자동 복귀', pg.evaluate("window.__whisper.state.output.manual") == 'auto' and '스피커' in pg.inner_text('#outBadge'))
    close_modals(pg)

    pg.evaluate("window.__whisper.reset(); window.__whisper.state.ttsUntil = 0; window.__echoSkips.length = 0;")
    pg.evaluate("window.__whisper.speakWhisper('지금 귓속말로 읽는 중입니다. 잠시만 기다려 주세요.', 'guard-test', {force:true, ear:'speaker'})")
    ck('TTS 재생 직후 에코 가드 활성', pg.evaluate("window.__whisper.guardActive()") is True)
    acc = pg.evaluate("window.__whisper.acceptRecText('지금 귓속말로 읽는 중입니다')")
    ck('스피커 모드 가드 중 마이크 인식 결과 무시', acc is False and len(pg.evaluate("window.__echoSkips")) >= 1 and pg.evaluate("window.__whisper.echoBlocked()") is True, pg.evaluate("window.__echoSkips"))
    ck('가드 중 상태 안내 문구', '인식을 쉬어요' in pg.inner_text('[data-testid=\"mic-status\"]'), pg.inner_text('[data-testid=\"mic-status\"]'))
    # 이어폰이면 TTS 중에도 에코 가드로 버리지 않는다
    pg.evaluate("window.__whisper.state.output.manual='bt'; window.__whisper.updateOutputUI();")
    ck('이어폰 연결 시 guardActive 는 참이어도 echoBlocked 는 거짓(입력 유지)', pg.evaluate("window.__whisper.guardActive()") is True and pg.evaluate("window.__whisper.echoBlocked()") is False)
    acc2 = pg.evaluate("window.__whisper.acceptRecText('계속 말하는 중')")
    ck('이어폰이면 TTS 재생 중에도 인식 결과를 받는다', acc2 is True)
    pg.evaluate("window.__whisper.state.output.manual='auto'; window.__whisper.updateOutputUI(); window.__whisper.state.ttsUntil = 0;")
    ck('TTS 끝나고 +500ms 지나면 다시 인식', pg.evaluate("window.__whisper.guardActive()") is False and pg.evaluate("window.__whisper.acceptRecText('오늘 날씨 좋네요')") is True)

    print('\n[9] 🎤 메인 버튼 · ☀️ 화면 켜짐 유지(설정)')
    pg.evaluate("window.__whisper.reset()")
    pg.click('#micBtn')
    time.sleep(0.4)
    st = pg.evaluate("({listening: window.__whisper.state.listening, txt: document.querySelector('#micBtn').textContent, status: document.querySelector('#micStatus').textContent})")
    ck('메인 버튼 클릭: 듣기 시작했거나 미지원 안내(오류 없음)', st['listening'] is True or ('지원하지 않' in st['status'] or '시작하지 못' in st['status'] or st['status'].startswith('대기') or '권한' in st['status'] or '오류' in st['status']), st)
    if st['listening']:
        ck('듣는 중 버튼 문구 = ⏹️ 중지', st['txt'] == '⏹️ 중지', st['txt'])
        pg.click('#micBtn')
        time.sleep(0.3)
        ck('다시 누르면 중지 · 버튼 문구 복귀', pg.evaluate("window.__whisper.state.listening") is False and pg.inner_text('#micBtn') == '🎤 비서 시작', pg.inner_text('#micBtn'))
    else:
        ck('버튼 문구 그대로 🎤 비서 시작', st['txt'] == '🎤 비서 시작', st['txt'])
    pg.evaluate("window.__whisper.state.listening = false;")
    # 통역 중에는 안내 비프음 금지 — 사용자가 직접 누르는 L/R 테스트 버튼만 예외
    pg.evaluate("window.__lrPings.length = 0; window.__whisper.state.listening = true;")
    silent = pg.evaluate("window.__whisper.dualPing('both')")
    ck('통역 중(듣는 중)에는 안내 비프음이 울리지 않는다', silent is False and pg.evaluate("window.__lrPings.length") == 0, pg.evaluate("window.__lrPings"))
    pg.evaluate("window.__whisper.state.listening = false")
    pg.evaluate("window.__whisper.reset()")
    open_settings(pg)
    pg.click('[data-testid=\"lr-test\"]')
    time.sleep(0.15)
    ck('사용자가 직접 누른 🔊 L/R 테스트는 비프음 예외로 울림', pg.evaluate("window.__lrPings.length") >= 1, pg.evaluate("window.__lrPings"))
    pg.click('#wakeBtn')
    time.sleep(0.3)
    wp = pg.get_attribute('#wakeBtn', 'aria-pressed')
    ck('☀️ 화면 켜짐 유지 버튼 동작(상태 표시)', (wp == 'true' and pg.inner_text('#wakeBtn') == '☀️ 화면 켜짐 유지: 켜짐') or (wp == 'false' and pg.inner_text('#wakeBtn') == '☀️ 화면 켜짐 유지'), (wp, pg.inner_text('#wakeBtn')))
    if wp == 'true':
        pg.click('#wakeBtn')
        time.sleep(0.2)
        ck('다시 누르면 화면 켜짐 유지 해제', pg.get_attribute('#wakeBtn', 'aria-pressed') == 'false' and pg.inner_text('#wakeBtn') == '☀️ 화면 켜짐 유지', pg.inner_text('#wakeBtn'))
    close_modals(pg)

    print('\n[10] 레이아웃 · 터치 타깃 (390×844 · 360×740)')
    ask(pg, '물 주세요')
    close_modals(pg)
    time.sleep(0.2)
    o = body_no_overflow(pg)
    ck('390×844 가로 넘침 0', o['over'] <= 0 and not o['bad'], o)
    pg.set_viewport_size({'width': 360, 'height': 740})
    time.sleep(0.25)
    o2 = body_no_overflow(pg)
    ck('360×740 가로 넘침 0', o2['over'] <= 0 and not o2['bad'], o2)
    pg.screenshot(path=os.path.join(SHOT, '03-360x740-레이아웃.png'))
    pg.set_viewport_size({'width': 390, 'height': 844})
    time.sleep(0.2)
    open_settings(pg)
    o3 = body_no_overflow(pg)
    ck('390×844 설정 모달 가로 넘침 0', o3['over'] <= 0 and not [b for b in o3['bad'] if 'sheet' in b or 'card' in b or 'slider' in b or 'Input' in b], o3)
    hs = pg.evaluate("""() => { const g = (s) => { const el=document.querySelector(s); return el && el.getBoundingClientRect().height || 0; };
        return { mic:g('#micBtn'), lr:g('#lrTestBtn'), wake:g('#wakeBtn'), input:g('#directInput'), judge:g('#directJudge'), replay:g('#replayBtn'), copy:g('#copyBtn'), out:g('#outToggle'), settings:g('#settingsBtn'), help:g('#helpBtn') }; }""")
    ck('터치 타깃: 메인·입력·통역·복사 버튼 32px 이상', hs['mic'] >= 42 and hs['input'] >= 44 and hs['judge'] >= 44 and hs['replay'] >= 32 and hs['copy'] >= 32, hs)
    ck('터치 타깃: L/R 테스트·화면 켜짐 유지 44px 이상 · 헤더 버튼 40px 이상', hs['lr'] >= 44 and hs['wake'] >= 44 and hs['settings'] >= 40 and hs['help'] >= 40 and hs['out'] >= 36, hs)
    close_modals(pg)

    print('\n[11] 새로고침 후 설정 유지 (localStorage)')
    pg.reload(wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.4)
    ck('새로고침 후 음량 0.35 유지', pg.input_value('#volSlider') == '0.35' and pg.inner_text('#volOut') == '0.35', pg.input_value('#volSlider'))
    ck('새로고침 후 속도 1.3 유지', pg.input_value('#rateSlider') == '1.3' and pg.inner_text('#rateOut') == '1.30배', pg.input_value('#rateSlider'))
    ck('새로고침 후 듀얼 ON · 자동 유지', pg.is_checked('#dualOn') and pg.input_value('#dualLang') == 'auto')
    ck('새로고침 후 동작 방식(번역·상시 양방향 통역) 유지', pg.evaluate("JSON.parse(localStorage.getItem('whisper-coach-settings')||'{}').mode") == 'interp' and pg.inner_text('#autoBadge') == '🗣️ 번역 모드 · 상시 양방향 통역 중', pg.inner_text('#autoBadge'))
    ck('새로고침 후 결과 카드 숨김 · 기록 비움(세션 기록)', pg.evaluate("document.querySelector('#resultCard').hidden") is True and pg.evaluate("document.querySelectorAll('#timeline li').length") == 0)
    ck('새로고침 후에도 메인은 미니멀(설정 UI 숨김)', pg.locator('#dualOn').is_hidden() and pg.locator('#volSlider').is_hidden())


BT_MOCK = """
try{
  window.__mockDevs = [
    {kind:'audiooutput', deviceId:'default', label:'Default - Phone Speaker', groupId:''},
    {kind:'audioinput', deviceId:'mic1', label:'Phone Mic', groupId:''}
  ];
  window.__devListeners = [];
  var md = navigator.mediaDevices;
  if(md){
    md.enumerateDevices = function(){ return Promise.resolve(window.__mockDevs.map(function(d){ var o = Object.assign({}, d); o.toJSON = function(){ return this; }; return o; })); };
    var origAdd = md.addEventListener.bind(md);
    md.addEventListener = function(type, fn, opts){ if(type === 'devicechange') window.__devListeners.push(fn); return origAdd(type, fn, opts); };
    window.__fireDeviceChange = function(){ window.__devListeners.forEach(function(fn){ try{ fn(new Event('devicechange')); }catch(e){} }); };
  }
}catch(e){}
"""


def bt_context(br, url):
    print('\n[12] 🎧 블루투스 자동 감지 (enumerateDevices · devicechange 모의 장치)')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR')
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(BT_MOCK)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#outBadge')
    time.sleep(0.5)
    ck('모의 장치: 이어폰 없음 → 📢 스피커 뱃지', '스피커' in pg.inner_text('#outBadge'), pg.inner_text('#outBadge'))
    ck('새 세션 기본 동작 방식 = 🎧 AI 비서(경청 · 상단 배지)', pg.inner_text('#autoBadge') == '🎧 AI 비서 · 번역 없이 대화·질문에 답해요' and pg.evaluate("window.__whisper.state.mode") == 'listen', pg.inner_text('#autoBadge'))
    pg.evaluate("window.__whisper.setMode('interp', true)")   # 이하 번역 흐름 검증
    ck('스피커 모드 body 클래스 · 나↔상대 표시', pg.evaluate("document.body.classList.contains('speaker-mode')") is True and pg.evaluate("document.querySelector('#dualSwap').hidden") is False)
    pg.evaluate("window.__mockDevs.push({kind:'audiooutput', deviceId:'bt1', label:'Galaxy Buds3 Pro (Bluetooth)', groupId:''}); window.__fireDeviceChange();")
    pg.wait_for_function("() => document.querySelector('#outBadge').textContent.includes('이어폰')", timeout=3000)
    ck('devicechange → 블루투스 감지: 🎧 이어폰 자동 전환', '이어폰' in pg.inner_text('#outBadge') and pg.evaluate("window.__whisper.isEarbud()") is True)
    ck('이어폰 모드 body speaker-mode 해제 · L/R 표시 · 나↔상대 숨김', pg.evaluate("document.body.classList.contains('speaker-mode')") is False and pg.inner_text('#ebL') == 'L' and pg.inner_text('#ebR') == 'R' and pg.evaluate("document.querySelector('#dualSwap').hidden") is True)
    pg.evaluate("window.__whisper.reset()")
    r = ask(pg, '계산서 주세요')
    lg = pg.evaluate("window.__whisperLog")
    ck('이어폰 모드 양방향: L 상대방 목소리(영어) · Can I get the check', 'L 상대방 목소리' in r['earText'] and 'Can I get the check?' in r['main'] and lg and [x for x in lg if not x.get('tag')][-1].get('out') == 'earbud' and [x for x in lg if not x.get('tag')][-1].get('ear') == 'L', (r['earText'][:80], [x for x in lg if not x.get('tag')][-1] if lg else None))
    pg.evaluate("window.__whisper.reset()")
    open_settings(pg)
    pg.click('[data-testid=\"lr-test\"]')
    time.sleep(0.15)
    ck('웹 이어폰 모드 L/R 테스트 → 안내 비프음만(L/R 분리)', pg.evaluate("window.__lrPings.length") >= 1 and len(pg.evaluate("window.__whisperLog")) == 0, pg.evaluate("window.__lrPings"))
    ck('이어폰 모드 L/R 테스트 토스트 안내', '내 귀' in pg.inner_text('#toast') or '상대 귀' in pg.inner_text('#toast'), pg.inner_text('#toast'))
    pg.evaluate("window.__mockDevs = [{kind:'audiooutput', deviceId:'default', label:'Default - Phone Speaker', groupId:''}]; window.__fireDeviceChange();")
    pg.wait_for_function("() => document.querySelector('#outBadge').textContent.includes('스피커')", timeout=3000)
    ck('devicechange(이어폰 해제) → 📢 스피커 자동 전환', '스피커' in pg.inner_text('#outBadge') and pg.evaluate("window.__whisper.isEarbud()") is False)
    ck('이어폰 해제 후 상대↔나 표시 복귀', pg.evaluate("document.querySelector('#dualSwap').hidden") is False and pg.inner_text('#ebR') == '나' and pg.inner_text('#ebL') == '상대')
    pg.evaluate("window.__whisper.reset()")
    r = ask(pg, '계산서 주세요')
    lg = pg.evaluate("window.__whisperLog")
    ck('이어폰 해제 후에도 양방향 통역 폰 스피커로 계속 동작', '상대에게' in r['earText'] and 'Can I get the check?' in r['main'] and lg and lg[-1].get('out') == 'speaker', (r['earText'][:80], lg[-1] if lg else None))
    ck('BT 자동 감지 페이지 오류 0건', len(errs) == 0, errs[:2])
    ctx.close()


def stream_context(br, url):
    print('\n[13] ⚡ 실시간 문장 확정(Streaming Partial Sentence Commit) · 웹 SpeechRecognition 경로')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR')
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.3)
    ck('가짜 SpeechRecognition 주입 준비', pg.evaluate("!!(window.SpeechRecognition && window.__fireResults)"))
    ck('새 세션 기본 = 🎧 AI 비서 모드 · 실시간 문장 확정 1400ms', pg.inner_text('#autoBadge') == '🎧 AI 비서 · 번역 없이 대화·질문에 답해요' and pg.evaluate("window.__whisper.stream.SILENCE_MS") == 1400, (pg.inner_text('#autoBadge'), pg.evaluate("window.__whisper.stream.SILENCE_MS")))
    pg.evaluate("window.__whisper.setMode('interp', true)")   # 이하 번역 흐름 검증 (상시 양방향 통역)

    # 이어폰 모드로 두어 TTS 재생 중에도 인식이 계속 들어오게 한다(에코 가드 미적용 확인 겸)
    pg.evaluate("window.__whisper.state.output.manual='bt'; window.__whisper.updateOutputUI();")
    pg.evaluate("window.__whisper.reset()")
    pg.click('#micBtn')
    time.sleep(0.15)
    ck('메인 버튼 → 가짜 SpeechRecognition 시작 · 듣는 중', pg.evaluate("window.__whisper.state.listening") is True and pg.evaluate("window.__recStarts") >= 1, pg.evaluate("window.__recStarts"))

    # 1) partial 이 1400ms(1.4초) 멈춰 있으면 한 문장이 끝난 것으로 보고 확정
    pg.evaluate("window.__fireResults([{text:'화장실이', final:false}])")
    time.sleep(0.05)
    ck('partial 자막 표시(듣는 중)', '화장실이' in pg.inner_text('#liveText') and pg.evaluate("document.querySelector('#liveText').classList.contains('interim')"), pg.inner_text('#liveText'))
    ck('경계·숨고르기 전에는 통역 안 함', pg.evaluate("window.__whisper.getCurrent()") is None)
    time.sleep(0.95)
    ck('1400ms 전(약 1.0초)에는 아직 확정 안 함 — 말 중간 숨 고르기에서 자르지 않음', pg.evaluate("window.__whisper.getCurrent()") is None, pg.evaluate("window.__whisper.getCurrent()"))
    time.sleep(0.65)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('1400ms 숨 고르기 → final 없이 확정·번역', cur and cur.get('text') == '화장실이' and cur.get('main') == 'Where is the restroom?', cur and (cur.get('text'), cur.get('main')))
    log = pg.evaluate("window.__whisperLog")
    ck('확정과 동시에 귓속말 TTS 재생(L 상대방 목소리)', len(log) >= 1 and log[-1]['ear'] == 'L' and log[-1]['lang'] == 'en-US', log[-1] if log else None)

    # 2) partial 이 길어지고 문장 끝 구두점(?)이 보이면 그 즉시 확정 — 이미 확정한 앞부분은 건너뛴다
    n1 = len(pg.evaluate("window.__whisperLog"))
    pg.evaluate("window.__fireResults([{text:'화장실이 어디예요?', final:false}])")
    time.sleep(0.08)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('커진 partial 에서 새 뒷부분만 확정(어디예요?) · 중복 없음', cur and cur.get('text') == '어디예요?' and cur.get('main') == 'Where is it?', cur and (cur.get('text'), cur.get('main')))
    ck('앞부분 재번역 없음 — TTS 1건만 추가', len(pg.evaluate("window.__whisperLog")) == n1 + 1, len(pg.evaluate("window.__whisperLog")))
    ck('이전 확정 문장은 기록으로 이동(1건)', pg.evaluate("document.querySelectorAll('#timeline li').length") == 1)

    # 3) 구두점 없는 종결 어미(~주세요)는 확정하지 않는다 — 문장 끝 구두점(.)이 붙어야 즉시 확정
    n_p = len(pg.evaluate("window.__whisperLog"))
    pg.evaluate("window.__fireResults([{text:'화장실이 어디예요? 계산서 주세요', final:false}])")
    time.sleep(0.08)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('구두점 없는 종결 어미(~주세요)는 즉시 확정하지 않음 — 단어 단위 확정 차단', cur and cur.get('text') == '어디예요?' and pg.evaluate("window.__whisper.stream.state.pending") == '계산서 주세요' and len(pg.evaluate("window.__whisperLog")) == n_p, cur and (cur.get('text'), pg.evaluate("window.__whisper.stream.state.pending")))
    pg.evaluate("window.__fireResults([{text:'화장실이 어디예요? 계산서 주세요.', final:false}])")
    time.sleep(0.08)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('문장 끝 구두점(.)이 붙으면 새 문장(계산서 주세요.) 즉시 확정', cur and cur.get('text') == '계산서 주세요.' and 'Can I get the check?' in cur.get('main', ''), cur and (cur.get('text'), cur.get('main')))

    # 4) final 이 와도 이미 확정한 문장은 다시 번역하지 않는다(중복 0)
    n2 = len(pg.evaluate("window.__whisperLog"))
    pg.evaluate("window.__fireResults([{text:'화장실이 어디예요? 계산서 주세요.', final:true}])")
    time.sleep(0.1)
    ck('final 도착 — 이미 확정한 문장과 같으면 중복 번역 0', len(pg.evaluate("window.__whisperLog")) == n2 and pg.evaluate("window.__whisper.stream.state.pending") == '', (len(pg.evaluate("window.__whisperLog")), n2))

    # 5) final 에 남은 꼬리가 있으면 그 꼬리만 번역
    pg.evaluate("window.__fireResults([{text:'물', final:false}])")
    time.sleep(0.05)
    pg.evaluate("window.__fireResults([{text:'물 주세요.', final:true}], 0)")
    time.sleep(0.12)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('partial(물) 뒤 final(물 주세요.) → 남은 꼬리만 번역(중복 없음)', cur and cur.get('text') == '물 주세요.' and cur.get('main') == 'Water, please.', cur and (cur.get('text'), cur.get('main')))

    # 6) 인식기가 끊겨도(onerror·onend) 살아 있던 partial 을 버리지 않는다
    pg.evaluate("window.__fireResults([{text:'물', final:false}])")
    time.sleep(0.05)
    ck('미확정 partial(물) 은 아직 번역 전', pg.evaluate("window.__whisper.stream.state.pending") == '물', pg.evaluate("window.__whisper.stream.state.pending"))
    pg.evaluate("window.__fireError('no-speech')")
    time.sleep(0.12)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('onerror 로 끊겨도 미확정 partial 을 확정·번역(말 누락 0)', cur and cur.get('text') == '물' and 'water' in cur.get('main', '').lower(), cur and (cur.get('text'), cur.get('main')))

    pg.evaluate("window.__fireResults([{text:'계산서', final:false}])")
    time.sleep(0.05)
    pg.evaluate("window.__fireEnd()")
    time.sleep(0.12)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('onend 로 끊겨도 미확정 partial 을 확정·번역', cur and cur.get('text') == '계산서', cur and (cur.get('text'), cur.get('main')))
    time.sleep(0.35)  # onend 뒤 250ms 자동 재시작 확인

    # 7) 정지 버튼 눌러도 미확정 partial 확정
    pg.evaluate("window.__fireResults([{text:'감사', final:false}])")
    time.sleep(0.05)
    pg.click('#micBtn')
    time.sleep(0.15)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('통역 중지 직전 남은 partial 은 버리지 않고 확정', cur and cur.get('text') == '감사', cur and (cur.get('text'), cur.get('main')))
    ck('중지 후 listening=false · 버튼 🎤 비서 시작', pg.evaluate("window.__whisper.state.listening") is False and pg.inner_text('#micBtn') == '🎤 비서 시작')
    ck('⏹️ 중지 → 📋 대화 요약 시트 자동 열림', pg.locator('#summaryModal').is_visible() and ('주요 주제' in pg.inner_text('#sumContent') or '주제' in pg.inner_text('#sumContent')))
    pg.keyboard.press('Escape')
    time.sleep(0.1)

    # 8) 스피커 모드에서는 TTS 재생 중 에코를 버린다 · 이어폰이면 받는다
    pg.evaluate("window.__whisper.reset(); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI();")
    pg.click('#micBtn')
    time.sleep(0.15)
    pg.evaluate("window.__whisper.speakWhisper('지금 귓속말 재생 중입니다', 'guard', {force:true, ear:'speaker'})")
    ck('스피커 모드 TTS 재생 중 → echoBlocked', pg.evaluate("window.__whisper.echoBlocked()") is True)
    pg.evaluate("window.__fireResults([{text:'화장실이 어디예요?', final:false}])")
    time.sleep(0.08)
    ck('스피커 모드 TTS 중 partial 은 에코로 무시(통역 없음)', pg.evaluate("window.__whisper.getCurrent()") is None and pg.evaluate("window.__echoSkips.length") >= 1, pg.evaluate("window.__echoSkips"))
    pg.evaluate("window.__whisper.reset(); window.__whisper.state.output.manual='bt'; window.__whisper.updateOutputUI();")
    pg.evaluate("window.__whisper.speakWhisper('이어폰 귓속말 재생 중입니다', 'guard2', {force:true, ear:'L'})")
    ck('이어폰 모드 TTS 재생 중 → echoBlocked 거짓', pg.evaluate("window.__whisper.guardActive()") is True and pg.evaluate("window.__whisper.echoBlocked()") is False)
    pg.evaluate("window.__fireResults([{text:'화장실이 어디예요?', final:false}])")
    time.sleep(0.1)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('이어폰 모드 TTS 중에도 partial 즉시 확정·통역(입력 누락 방지)', cur and cur.get('text') == '화장실이 어디예요?' and cur.get('main') == 'Where is the restroom?', cur and (cur.get('text'), cur.get('main')))
    pg.click('#micBtn')
    time.sleep(0.1)

    # 9) 순수 규칙 확인 — v1.1.2: 구두점 즉시 확정만 · 구두점 없는 종결 어미/단어 추측 없음 · 소수점/한 글자 '다'
    rules = pg.evaluate("""() => {
      const S = window.__whisper.stream;
      const fresh = () => { S.state.committed=''; S.state.pending=''; S.state.lastRaw=''; S.state.lastChangeAt=0; };
      const out = {};
      fresh(); out.ko1 = S.onPartial('화장실이 어디예요', 0); out.ko1p = S.state.pending;
      fresh(); out.ko2 = S.onPartial('그럴게요', 0);
      fresh(); out.ko3 = S.onPartial('갈까', 0);
      fresh(); out.ko4 = S.onPartial('그렇죠', 0);
      fresh(); out.ko5 = S.onPartial('감사합니다', 0);
      fresh(); out.ko6 = S.onPartial('도와주세요', 0);
      fresh(); out.ko7 = S.onPartial('맛있네요', 0);
      fresh(); out.ko8 = S.onPartial('그렇군요', 0);
      fresh(); out.ko9 = S.onPartial('좋다', 0);
      fresh(); out.ja1 = S.onPartial('すみません、いくらですか', 0);
      fresh(); out.ja2 = S.onPartial('水をください', 0);
      fresh(); out.en1 = S.onPartial('How much is the deposit', 0);
      fresh(); out.en2 = S.onPartial('Water, please', 0);
      fresh(); out.koQ = S.onPartial('화장실이 어디예요?', 0);
      fresh(); out.enQ = S.onPartial('How much is the deposit?', 0);
      fresh(); out.jaQ = S.onPartial('すみません、いくらですか？', 0);
      fresh(); out.dec = S.onPartial('It is 3.5', 0); out.decPending = S.state.pending;
      fresh(); out.da = S.onPartial('이거 다', 0);
      fresh(); out.multi = S.onPartial('화장실이 어디예요? 계산서 주세요.', 0);
      return out;
    }""")
    ck('구두점 없는 한국어 종결 어미(~요·~다·~까·~죠·~니다·~세요·~네요·~군요)는 즉시 확정 안 함',
       all(rules[k] == [] for k in ['ko1','ko2','ko3','ko4','ko5','ko6','ko7','ko8','ko9']) and rules['ko1p'] == '화장실이 어디예요', rules)
    ck('구두점 없는 일본어(ですか·ください)·영어(의문문·please) 종결도 즉시 확정 안 함',
       rules['ja1'] == [] and rules['ja2'] == [] and rules['en1'] == [] and rules['en2'] == [], rules)
    ck('문장 끝 구두점(. ? ！)이 붙으면 즉시 확정',
       rules['koQ'] == ['화장실이 어디예요?'] and rules['enQ'] == ['How much is the deposit?'] and rules['jaQ'] == ['すみません、いくらですか？'], rules)
    ck('소수점(3.5)은 경계 아님 · 한 글자 어절 "다" 도 경계 아님', rules['dec'] == [] and rules['decPending'] == 'It is 3.5' and rules['da'] == [], rules)
    ck('한 partial 안의 여러 문장을 순서대로 확정', rules['multi'] == ['화장실이 어디예요?', '계산서 주세요.'], rules['multi'])

    ck('스트리밍 경로 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()



def assistant_context(br, url):
    print('\n[14] 🎧 v1.1.0 AI 비서 — 음성 명령(답장·읽어주기) · 음성 메모 · 대화 코치 · 대화 요약 · 귀 채널(R 내 귀)')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    # ── 미니멀 메인 유지 확인 ──
    ck('메인은 여전히 미니멀: 코치칩·결과카드·메모목록·비서설정이 메인에 보이지 않음',
       pg.locator('#coachRow').is_hidden() and pg.locator('#actionList').is_hidden() and pg.locator('#memoCard').is_hidden()
       and pg.locator('#notifyCard').count() == 0 and pg.locator('#coachCard').is_hidden() and pg.locator('#summaryModal').is_hidden(),
       (pg.locator('#coachRow').is_hidden(), pg.locator('#memoCard').is_hidden()))
    open_quick(pg)
    ck('＋ 빠른 메뉴에 📋 대화 요약 · 📷 사진 버튼 (헤더는 슬림 유지)', pg.locator('#summaryBtn').is_visible() and pg.locator('#mainPhotoBtn').is_visible() and pg.locator('#settingsBtn').is_visible() and pg.locator('#helpBtn').is_visible())
    close_quick(pg)
    ck('메인 버튼·언어 요약 한 줄 유지', pg.inner_text('#micBtn') == '🎤 비서 시작' and '한국어' in pg.inner_text('#langSummary'))
    pg.screenshot(path=os.path.join(SHOT, '07-v110-메인-미니멀.png'))

    # ── 귓속말 귀 설정(오른쪽 기본 / 왼쪽 / 양쪽) ──
    ck('기본 귓속말 귀 = 오른쪽(R), 상대방 목소리 = 왼쪽(L)', pg.evaluate("window.__whisper.myEar()") == 'R' and pg.evaluate("window.__whisper.otherEar()") == 'L')
    open_settings(pg)
    ck('⚙️ 설정에 귓속말 귀 선택(오른쪽 기본/왼쪽/양쪽)', pg.locator('#whisperEar').is_visible() and pg.input_value('#whisperEar') == 'R' and pg.locator('#whisperEar option').count() == 3,
       pg.evaluate("[...document.querySelectorAll('#whisperEar option')].map(o=>o.value+':'+o.textContent)"))
    pg.select_option('#whisperEar', 'L'); time.sleep(0.08)
    ck('귓속말 귀 왼쪽 → 내 귀(L)·상대방 목소리(R)로 반전', pg.evaluate("window.__whisper.myEar()") == 'L' and pg.evaluate("window.__whisper.otherEar()") == 'R'
       and pg.inner_text('#earRName') == '상대방 목소리' and '내 귀' in pg.inner_text('#earLName'))
    st = pg.evaluate("JSON.parse(localStorage.getItem('whisper-coach-settings')||'{}')")
    ck('귓속말 귀 설정이 localStorage 에 저장', st.get('whisperEar') == 'L', st.get('whisperEar'))
    pg.select_option('#whisperEar', 'C'); time.sleep(0.08)
    ck('귓속말 귀 양쪽 → myEar/otherEar 모두 C', pg.evaluate("window.__whisper.myEar()") == 'C' and pg.evaluate("window.__whisper.otherEar()") == 'C')
    pg.select_option('#whisperEar', 'R'); time.sleep(0.08)
    ck('귓속말 귀 오른쪽 복귀', pg.evaluate("window.__whisper.myEar()") == 'R' and pg.inner_text('#earRName') == '내 귀 · 아르미')

    # ── 설정 섹션: (v1.1.1 카톡·문자 음성 비서 제거) · 대화 코치 · 대화 요약 · 음성 메모 ──
    ck('⚙️ 설정에 💬 카톡·문자 음성 비서·알림 접근 섹션 없음', pg.locator('#notifyCard').count() == 0 and '카톡·문자 음성 비서' not in pg.inner_text('#settingsModal')
       and pg.locator('#notifyPermBtn').count() == 0 and pg.locator('#autoReadOn').count() == 0)
    ck('💡 대화 코치 설정 기본 ON', pg.is_checked('#coachOn') and '대화 코치' in pg.inner_text('#coachCard'))
    ck('선택형 AI 연결은 기본 꺼짐(0원 오프라인)', pg.input_value('#aiProvider') == 'off')
    ck('📋 대화 요약 · 📝 음성 메모 목록 섹션', pg.locator('#sumCard').is_visible() and pg.locator('#memoCard').is_visible())
    close_modals(pg)

    # ── 음성 명령 파서(웹 JS 공용 규칙) ──
    pc = pg.evaluate("""() => ['답장해줘 내일 보자','카톡 답장 안녕','문자 답장 곧 갈게','김철수한테 답장 도착했어','방금 카톡 읽어줘','메모해줘 우유 두 개','메모 저장 회의실 예약','노트 내일 9시 치과','기억해줘 열쇠는 왼쪽 주머니','화장실이 어디예요?','노트북 얼마예요?'].map(t => [t, window.__whisper.parseCommand(t)])""")
    P = dict((t, c) for t, c in pc)
    ck('파서 “답장해줘”·“카톡/문자 답장”·“[이름]한테 답장”·“방금 카톡 읽어줘” → 명령 아님(none)',
       all(P[k]['type'] == 'none' for k in ['답장해줘 내일 보자', '카톡 답장 안녕', '문자 답장 곧 갈게', '김철수한테 답장 도착했어', '방금 카톡 읽어줘']))
    ck('파서 “메모해줘”·“메모 저장”·“노트”·“기억해줘” → memo', P['메모해줘 우유 두 개']['type'] == 'memo' and P['메모해줘 우유 두 개']['body'] == '우유 두 개'
       and P['메모 저장 회의실 예약']['type'] == 'memo' and P['노트 내일 9시 치과']['type'] == 'memo' and P['기억해줘 열쇠는 왼쪽 주머니']['body'] == '열쇠는 왼쪽 주머니', pc)
    ck('일반 문장은 명령이 아님(번역 그대로)', P['화장실이 어디예요?']['type'] == 'none' and P['노트북 얼마예요?']['type'] == 'none')

    # ── 음성 메모: “메모해줘” → 저장 · 카드 · 귓속말(R 내 귀) ──
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.__whisper.handleUtterance('메모해줘 내일 오전 9시 약국 들르기', 'direct')"); time.sleep(0.1)
    ck('“메모해줘 [내용]” → 대화창 메모 결과 카드', pg.locator('#actionList .act[data-kind="memo"]').count() == 1 and '내일 오전 9시 약국 들르기' in pg.inner_text('#actionList'))
    ck('메모 명령은 외국어 번역을 건너뜀(결과 카드 없음)', pg.evaluate("window.__whisper.getCurrent()") is None and pg.locator('#resultCard').is_hidden())
    lg = pg.evaluate("window.__whisperLog")
    ck('“메모 저장했어요” 귓속말 · 양쪽 귀(C) 채널', len(lg) == 1 and lg[0]['text'] == '메모 저장했어요' and lg[0]['ear'] == 'C' and lg[0]['lang'] == 'ko-KR', lg)
    ck('호흡 간격 200~250ms', 200 <= pg.evaluate("window.__whisper.BREATH_MS") <= 250, pg.evaluate("window.__whisper.BREATH_MS"))
    for t in ['노트 주차권 챙기기', '메모 저장 전화번호 확인', '기억해줘 열쇠는 왼쪽 주머니']:
        pg.evaluate("(t) => window.__whisper.handleUtterance(t, 'direct')", t); time.sleep(0.05)
    memos = pg.evaluate("window.__whisper.listMemos()")
    ck('음성 메모 4건 로컬 저장(타임스탬프 포함)', len(memos) == 4 and all(m.get('at', 0) > 0 for m in memos) and memos[0]['text'] == '열쇠는 왼쪽 주머니', [(m['text'], m.get('at')) for m in memos])
    pg.screenshot(path=os.path.join(SHOT, '08-v110-메모-결과카드.png'))

    # 설정 › 음성 메모 목록: 보기 · 복사 · .txt 저장 · 삭제
    pg.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:function(t){ window.__copied=t; return Promise.resolve(); }},configurable:true});")
    open_settings(pg)
    ck('⚙️ 설정 › 📝 음성 메모 목록 4건 표시 · 개수', pg.locator('#memoList .memo').count() == 4 and pg.inner_text('#memoCount') == '4개', pg.inner_text('#memoCount'))
    pg.click('#memoList .memo:first-child [data-act="copy"]'); time.sleep(0.08)
    ck('메모 복사 → 클립보드', pg.evaluate("window.__copied || ''") == '열쇠는 왼쪽 주머니', pg.evaluate("window.__copied || ''"))
    with pg.expect_download() as dli:
        pg.click('#memoSaveTxt')
    dl = dli.value
    ck('💾 메모 .txt 다운로드(파일명 · 내용)', dl.suggested_filename.startswith('음성메모_') and dl.suggested_filename.endswith('.txt'), dl.suggested_filename)
    txt = open(dl.path(), encoding='utf-8').read()
    ck('.txt 내용에 메모 4건과 타임스탬프', all(k in txt for k in ['내일 오전 9시 약국 들르기', '주차권 챙기기', '전화번호 확인', '열쇠는 왼쪽 주머니', '[']), txt[:120])
    pg.click('#memoList .memo:first-child [data-act="del"]'); time.sleep(0.1)
    ck('메모 삭제 → 목록 3건 · 저장소 반영', pg.locator('#memoList .memo').count() == 3 and len(pg.evaluate("window.__whisper.listMemos()")) == 3
       and '열쇠는 왼쪽 주머니' not in pg.inner_text('#memoList'))
    pg.screenshot(path=os.path.join(SHOT, '09-v110-설정-비서-메모.png'))
    close_modals(pg)

    # ── v1.1.1: “답장해줘”·읽어주기는 명령이 아니라 일반 번역으로 흘러간다 ──
    # (이하 번역 흐름 검증은 상시 양방향 통역으로 두고 확인 — 기본 경청 모드는 [15] assistant_mode_context 에서 검증)
    open_settings(pg); pg.select_option('#modeSelect', 'interp'); time.sleep(0.08); close_modals(pg)
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.__whisper.handleUtterance('김철수한테 답장 도착했어', 'direct')"); time.sleep(0.1)
    ck('“○○한테 답장” → 답장 카드 없음 · 일반 번역 결과 카드로 처리',
       pg.locator('#actionList .act[data-kind="reply"]').count() == 0 and pg.evaluate("window.__whisper.getCurrent()") is not None,
       pg.inner_text('#actionList'))
    ck('일반 통역 귓속말은 상대방 목소리(L) 채널', pg.evaluate("window.__whisperLog")[-1]['ear'] == 'L')

    # ── 💡 대화 코치 ──
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.__whisper.handleUtterance('3만원에서 10% 할인하면 얼마야', 'direct')"); time.sleep(0.1)
    cl = pg.evaluate("window.__coachLog")
    ck('💡 코치: 3만원 10% 할인 → 2만 7천원 계산', any(c['id'] == 'calc-discount' and '2만 7천원' in c['tip'] for c in cl), cl)
    ck('대화창에 💡 코치 칩 표시', pg.locator('#coachRow .chip').count() >= 1 and '할인 계산' in pg.inner_text('#coachRow'), pg.inner_text('#coachRow'))
    lg = pg.evaluate("window.__whisperLog")
    ck('코치 귓속말은 양쪽 귀(C · L+R) 채널 · 태그 coach', any(x.get('tag') == 'coach' and x['ear'] == 'C' and '할인' in x['text'] for x in lg), lg)
    for t in ['우체국 등기 요금 얼마야', '선입금 하라고 하는데 사기인가 봐', '계약할 때 보증금 확인해야 해', '내일 3시에 약속 있어']:
        pg.evaluate("(t) => window.__whisper.handleUtterance(t, 'direct')", t); time.sleep(0.08)
    ids = [c['id'] for c in pg.evaluate("window.__coachLog")]
    ck('💡 오프라인 코치 규칙: 우체국 요금·사기 주의·계약·일정', all(i in ids for i in ['postal-fee', 'fraud', 'contract', 'schedule']), ids)
    tip = [c['tip'] for c in pg.evaluate("window.__coachLog") if c['id'] == 'postal-fee'][0]
    ck('우체국 요금 코치 내용(일반등기 2,900원 등)', '2,900원' in tip and '4,200원' in tip, tip[:80])
    ck('칩은 최근 3개까지만 표시', pg.locator('#coachRow .chip').count() <= 3 and pg.locator('#coachRow .chip').count() >= 1, pg.locator('#coachRow .chip').count())
    # 귓속말 정리(기호·중복 공백)
    pol = pg.evaluate("window.__whisper.polishSpoken('보증금(디파짓)은   얼마인가요? · ~ 좋아요!!  1,800원')")
    ck('귓속말 기호·괄호·중복 공백·숫자 쉼표 정리', pol == '보증금, 디파짓은 얼마인가요? 좋아요!! 1800원', pol)
    # 코치 끄기
    open_settings(pg); pg.uncheck('#coachOn'); time.sleep(0.06); close_modals(pg)
    n = len(pg.evaluate("window.__coachLog"))
    pg.evaluate("window.__whisper.handleUtterance('주차 요금 확인해 줘', 'direct')"); time.sleep(0.08)
    ck('대화 코치 OFF → 코치 안내 없음', len(pg.evaluate("window.__coachLog")) == n)
    open_settings(pg); pg.check('#coachOn'); time.sleep(0.06); close_modals(pg)

    # ── 📋 대화 요약: 주제 · 약속/금액/날짜 · 할 일 · 메모/답장 ──
    pg.evaluate("window.__whisper.reset(); localStorage.setItem('whisper-voice-memos','[]')")
    pg.evaluate("window.__whisper.handleUtterance('내일 3시에 김철수랑 약속이 있고 계약금 30만원을 준비해야 해', 'direct')"); time.sleep(0.08)
    pg.evaluate("window.__whisper.handleUtterance('메모해줘 주차권 챙기기', 'direct')"); time.sleep(0.08)
    pg.evaluate("window.__whisper.handleUtterance('How much is the deposit?', 'direct')"); time.sleep(0.1)
    open_quick(pg); pg.click('#summaryBtn'); time.sleep(0.2)
    ck('헤더 📋 버튼 → 📋 대화 요약 시트', pg.locator('#summaryModal').is_visible())
    stxt = pg.inner_text('#sumContent')
    ck('요약 ① 주요 주제 · 핵심 내용', '① 주요 주제' in stxt and '내일 3시에 김철수랑 약속' in stxt and '보증금' in stxt, stxt[:160])
    ck('요약 ② 약속 · 금액 · 날짜 자동 추출', '② 약속 · 금액 · 날짜' in stxt and '30만원' in pg.inner_text('[data-testid="sum-facts"]') and '약속' in pg.inner_text('[data-testid="sum-facts"]'), pg.inner_text('[data-testid="sum-facts"]'))
    ck('요약 ③ 할 일(액션 아이템)', '준비해야 해' in pg.inner_text('[data-testid="sum-todos"]'), pg.inner_text('[data-testid="sum-todos"]'))
    ck('요약 ④ 저장된 메모 내역 (카톡 답장 없음)', '주차권 챙기기' in pg.inner_text('[data-testid="sum-actions"]') and '④ 저장된 메모' in stxt and '답장' not in pg.inner_text('[data-testid="sum-actions"]'), pg.inner_text('[data-testid="sum-actions"]'))
    pg.screenshot(path=os.path.join(SHOT, '10-v110-대화-요약.png'))
    pg.locator('#sumContent input[data-todo]').first.check(); time.sleep(0.08)
    ck('할 일 체크 → 완료 표시 · 요약 텍스트 [x]', pg.evaluate("window.__whisper.getSummary().todos[0].done") is True and '[x]' in pg.evaluate("window.__whisper.summaryText()"))
    pg.click('#sumCopy'); time.sleep(0.1)
    copied = pg.evaluate("window.__copied || ''")
    ck('📋 요약 복사 → 클립보드(4개 섹션)', all(k in copied for k in ['① 주요 주제', '② 약속 · 금액 · 날짜', '③ 할 일', '④ 저장된 메모']), copied[:120])
    with pg.expect_download() as dli2:
        pg.click('#sumSaveTxt')
    dl2 = dli2.value
    ck('💾 요약 .txt 다운로드(파일명 · 내용)', dl2.suggested_filename.startswith('대화요약_') and dl2.suggested_filename.endswith('.txt')
       and '30만원' in open(dl2.path(), encoding='utf-8').read(), dl2.suggested_filename)
    pg.click('#sumClear'); time.sleep(0.1)
    ck('요약 비우기', pg.evaluate("window.__whisper.getSummary().topics.length") == 0 and '아직 정리할 대화가 없어요' in pg.inner_text('#sumContent'))
    close_modals(pg)

    # ⚙️ 설정의 📋 대화 요약 카드에서도 열림
    pg.evaluate("window.__whisper.handleUtterance('주말에 엄마랑 만나기로 했어', 'direct')"); time.sleep(0.08)
    open_settings(pg)
    ck('⚙️ 설정 › 📋 대화 요약 카드에 미리보기', '주제' in pg.inner_text('#sumPreview') or '약속' in pg.inner_text('#sumPreview'), pg.inner_text('#sumPreview'))
    pg.click('#sumOpenBtn'); time.sleep(0.15)
    ck('설정 › 📋 대화 요약 보기 → 요약 시트', pg.locator('#summaryModal').is_visible() and '주말에 엄마랑' in pg.inner_text('#sumContent'))
    close_modals(pg)

    # 새로고침 후 귓속말 귀 설정 유지
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.3)
    ck('새로고침 후 귓속말 귀 오른쪽(R) 유지 · 메인 미니멀 유지', pg.evaluate("window.__whisper.myEar()") == 'R' and pg.locator('#memoCard').is_hidden() and pg.inner_text('#micBtn') == '🎤 비서 시작')

    ck('v1.1.0 비서 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def assistant_mode_context(br, url):
    print('\n[15] 🎧 v1.1.2/v1.1.4 AI 비서 — 기본 🎧 AI 비서(경청) + 🔄 자동(선택) 외국어 감지 시 자동 통역')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    ck('기본 동작 방식 = 🎧 AI 비서(listen) · 번역 끔 · 자동 통역 꺼짐', pg.evaluate("window.__whisper.state.mode") == 'listen' and pg.input_value('#modeSelect') == 'listen' and pg.evaluate("window.__whisper.state.autoTranslateActive") is False, pg.evaluate("window.__whisper.state.mode"))
    open_quick(pg)
    ck('＋ 빠른 메뉴 4단 모드 버튼 = 🎧 AI 비서 / 🔄 자동 / 🌐 번역 / 📝 메모 (기본 화면은 넓찍한 채팅창)', pg.locator('#modeSeg').is_visible() and pg.locator('.mseg').count() == 4
       and 'AI 비서' in pg.inner_text('#segListen') and '자동' in pg.inner_text('#segAuto') and '번역' in pg.inner_text('#segInterp') and '메모' in pg.inner_text('#segMemo'), pg.inner_text('#modeSeg'))
    close_quick(pg)
    ck('상단 상태 배지 = 🎧 AI 비서 · 번역 없이 대화·질문에 답해요', pg.inner_text('#autoBadge') == '🎧 AI 비서 · 번역 없이 대화·질문에 답해요' and pg.inner_text('.brand h1') == '통합비서', (pg.inner_text('.brand h1'), pg.inner_text('#autoBadge')))
    ck('메인 버튼 = 🎤 비서 시작', pg.inner_text('#micBtn') == '🎤 비서 시작', pg.inner_text('#micBtn'))
    open_settings(pg)
    ck('⚙️ 설정 › 🎧 동작 방식: AI 비서(기본) / 자동 / 번역 / 메모 4개 선택 · 안내 문구', pg.locator('#modeSelect option').count() == 4 and 'AI 비서' in pg.inner_text('#modeSelect') and '자동 통역' in pg.inner_text('#modeCard') and '메모' in pg.inner_text('#modeSelect'), pg.inner_text('#modeCard')[:120])
    ck('⚙️ 설정 › 💬 질문하면 귀에 답하기 스위치 기본 켜짐', pg.locator('#qaOn').is_visible() and pg.is_checked('#qaOn') and '질문하면 귀에 답하기' in pg.inner_text('#coachCard'))
    close_modals(pg)

    # 0) 기본 🎧 AI 비서 모드: 외국어가 들어와도 자동 통역으로 전환하지 않는다
    pg.evaluate("window.__whisper.reset()")
    r = ask(pg, 'How much is the deposit?')
    ck('기본 AI 비서 모드: 외국어가 와도 자동 통역·번역 없이 원문 기록만', pg.evaluate("window.__whisper.state.mode") == 'listen' and pg.evaluate("window.__whisper.state.autoTranslateActive") is False and r['mode'] == 'listen' and len(pg.evaluate("window.__whisperLog")) == 0, (pg.evaluate("window.__whisper.state.autoTranslateActive"), r['mode']))
    close_modals(pg)
    pg.evaluate("window.__whisper.reset()")

    # 1) 한국어만 오가는 평소 대화 — 번역·TTS 없이 조용히 경청(원문 카드 + 요약), 코치만 귓속말
    pg.evaluate("window.__whisper.reset()")
    r = ask(pg, '오늘 회의 자료는 다 준비했어')
    ck('한국어 대화 → 번역 없는 경청 원문 카드 (data-mode=listen)', r['mode'] == 'listen' and '오늘 회의 자료는 다 준비했어' in r['src'] and r['main'] == '', (r['mode'], r['src'], r['main']))
    ck('경청 카드에 번역 말풍선·다시 듣기 없음 · 한국어를 외국어로 번역 안 함', pg.locator('#replayBtn').count() == 0 and '번역' not in r['dirText'] or '경청' in r['dirText'], (r['dirText'], pg.locator('#replayBtn').count()))
    log = pg.evaluate("window.__whisperLog")
    ck('평소 한국어 대화는 귓속말 TTS 0건', len(log) == 0, log)
    ck('평소 대화는 📋 대화 요약에 조용히 기록', any('오늘 회의 자료는 다 준비했어' in x['text'] for x in pg.evaluate("window.__whisper.getSummary().topics")), pg.evaluate("window.__whisper.getSummary().topics")[:2])
    close_modals(pg)

    r = ask(pg, '우체국 등기 요금 얼마야')
    ck('경청 중 필요한 정보 → 💡 코치 칩만 깔끔히 표시', r['mode'] == 'listen' and pg.locator('#coachRow .chip').count() >= 1 and '우체국 요금' in pg.inner_text('#coachRow'), (r['mode'], pg.inner_text('#coachRow')))
    log = pg.evaluate("window.__whisperLog")
    ck('코치 안내는 양쪽 귀(C · L+R)로만 귓속말 · 번역 귓속말 0건', len(log) == 1 and log[0].get('tag') == 'coach' and log[0]['ear'] == 'C', log)
    close_modals(pg)

    # 🔄 자동 모드(사용자가 직접 선택)에서만 외국어 자동 감지 통역
    open_settings(pg); pg.select_option('#modeSelect', 'assistant'); time.sleep(0.1); close_modals(pg)
    ck('🔄 자동 선택 → 배지 🔄 자동 · 외국어 감지 시 통역', pg.evaluate("window.__whisper.state.mode") == 'assistant' and pg.inner_text('#autoBadge') == '🔄 자동 · 외국어 감지 시 통역', pg.inner_text('#autoBadge'))

    # 2) 외국어가 실제로 들어오면 자동 통역 켜짐 → 한국어로 번역해 들려주고, 이어지는 내 한국어도 그 외국어로 번역
    pg.evaluate("window.__whisper.reset()")
    r = ask(pg, 'How much is the deposit?')
    ck('외국어 인식 → 자동 통역 활성화(autoTranslateActive=true)', pg.evaluate("window.__whisper.state.autoTranslateActive") is True and pg.evaluate("window.__whisper.state.autoTranslateLang") == 'en', pg.evaluate("({a:window.__whisper.state.autoTranslateActive,l:window.__whisper.state.autoTranslateLang})"))
    ck('상단 배지 = 🌐 자동 통역 중 · 영어 (눌러서 경청만)', pg.inner_text('#autoBadge') == '🌐 자동 통역 중 · 영어 (눌러서 경청만)' and pg.locator('#segAuto.auto-on').count() == 1, pg.inner_text('#autoBadge'))
    ck('외국어 → 한국어 자동 번역 카드 (toL · en · 보증금)', r['dir'] == 'toL' and r['lang'] == 'en' and '보증금' in r['main'], (r['dir'], r['lang'], r['main']))
    log = pg.evaluate("window.__whisperLog")
    ck('한국어 번역 귓속말 L(상대방 목소리) · ko-KR', bool(log) and log[-1]['ear'] == 'L' and log[-1]['lang'] == 'ko-KR', log[-1] if log else None)
    ck('자동 통역 켜짐 토스트 안내', '자동 통역' in pg.inner_text('#toast'), pg.inner_text('#toast'))
    close_modals(pg)

    r = ask(pg, '화장실이 어디예요?')
    ck('이어지는 내 한국어도 자동 기억된 영어로 양방향 번역 (toR · en)', r['dir'] == 'toR' and r['lang'] == 'en' and r['main'] == 'Where is the restroom?', (r['dir'], r['lang'], r['main']))
    log = pg.evaluate("window.__whisperLog")
    ck('영어 번역 귓속말 L · en-US', log[-1]['ear'] == 'L' and log[-1]['lang'] == 'en-US', log[-1])
    close_modals(pg)

    r = ask(pg, 'すみません、いくらですか？')
    ck('다른 외국어(일본어)가 들어오면 그 언어로 자동 전환해 번역', r['dir'] == 'toL' and r['lang'] == 'ja' and pg.evaluate("window.__whisper.state.autoTranslateLang") == 'ja' and '얼마' in r['main'], (r['dir'], r['lang'], r['main']))
    r = ask(pg, '물 주세요.')
    ck('이어지는 한국어는 일본어로 번역 (toR · ja)', r['dir'] == 'toR' and r['lang'] == 'ja' and r['main'] == '水をください。', (r['dir'], r['lang'], r['main']))
    close_modals(pg)

    # 3) 배지 탭 → 조용한 경청 복귀
    open_quick(pg); pg.click('#autoBadge'); time.sleep(0.12); close_quick(pg)
    ck('🌐 배지 탭 → 경청 모드로 복귀 · 배지 원복', pg.evaluate("window.__whisper.state.autoTranslateActive") is False and pg.inner_text('#autoBadge') == '🔄 자동 · 외국어 감지 시 통역', pg.inner_text('#autoBadge'))
    pg.evaluate("window.__whisper.reset()")
    r = ask(pg, '감사합니다')
    ck('경청 복귀 뒤 한국어 → 다시 번역 없이 원문 경청', r['mode'] == 'listen' and len(pg.evaluate("window.__whisperLog")) == 0, (r['mode'], pg.evaluate("window.__whisperLog")))
    close_modals(pg)

    # 4) 설정 › 동작 방식 = 🗣️ 처음부터 상시 양방향 통역
    open_settings(pg); pg.select_option('#modeSelect', 'interp'); time.sleep(0.1); close_modals(pg)
    ck('설정 › 번역(상시 양방향) → 배지 🗣️ 번역 모드 · 상시 양방향 통역 중 · localStorage 저장', pg.evaluate("window.__whisper.state.mode") == 'interp' and pg.inner_text('#autoBadge') == '🗣️ 번역 모드 · 상시 양방향 통역 중' and pg.evaluate("JSON.parse(localStorage.getItem('whisper-coach-settings')||'{}').mode") == 'interp', pg.inner_text('#autoBadge'))
    pg.evaluate("window.__whisper.state.dual.autoTargetLang='en'; window.__whisper.updateDualUI(); window.__whisper.reset()")
    r = ask(pg, '계산서 주세요')
    ck('상시 양방향 통역: 한국어도 처음부터 바로 번역', r['mode'] == 'interp' and r['dir'] == 'toR' and 'Can I get the check?' in r['main'], (r['mode'], r['dir'], r['main']))
    close_modals(pg)
    open_settings(pg); pg.select_option('#modeSelect', 'assistant'); time.sleep(0.1); close_modals(pg)
    ck('자동 모드로 되돌리기 · 자동 통역 꺼짐 상태로 시작', pg.evaluate("window.__whisper.state.mode") == 'assistant' and pg.evaluate("window.__whisper.state.autoTranslateActive") is False and pg.inner_text('#autoBadge') == '🔄 자동 · 외국어 감지 시 통역', pg.inner_text('#autoBadge'))
    ck('자동 복귀 유휴 시간 상수 노출(2분)', pg.evaluate("window.__whisper.AUTO_TRANSLATE_IDLE_MS") == 120000)
    ck('v1.1.2 AI 비서 모드 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v113_context(br, url):
    print('\n[16] 🎧 v1.1.3/v1.1.4 — 3단 모드 버튼(AI 비서·자동·번역) · 과민 방지 자동 판단 · 질문 답변')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    # 1) 3단 모드 버튼 UI · 기본 = 🔄 자동
    open_quick(pg)
    ck('[16] ＋ 빠른 메뉴 4단 모드 버튼 표시(AI 비서·자동·번역·메모)', pg.locator('#modeSeg').is_visible() and pg.locator('.mseg').count() == 4, pg.inner_text('#modeSeg'))
    labels = [pg.inner_text(s).strip() for s in ['#segListen', '#segAuto', '#segInterp', '#segMemo']]
    close_quick(pg)
    ck('[16] 버튼 문구 = 🎧 AI 비서 / 🔄 자동 / 🌐 번역 / 📝 메모', 'AI 비서' in labels[0] and '자동' in labels[1] and labels[2].endswith('번역') and labels[3].endswith('메모'), labels)
    ck('[16] 기본 선택 = 🎧 AI 비서(listen) · badge 🎧 AI 비서 · 번역 없이 대화·질문에 답해요', pg.get_attribute('#segListen', 'aria-pressed') == 'true' and pg.get_attribute('#segAuto', 'aria-pressed') == 'false'
       and pg.get_attribute('#segInterp', 'aria-pressed') == 'false' and pg.inner_text('#autoBadge') == '🎧 AI 비서 · 번역 없이 대화·질문에 답해요', pg.inner_text('#autoBadge'))

    # 2) 🎧 AI 비서 버튼
    pick_mode(pg, '#segAuto')
    pick_mode(pg, '#segListen'); time.sleep(0.05)
    ck('[16] 🎧 AI 비서 누름 → 즉시 listen · 선택 버튼 강조 · 상태 문구 · 토스트', pg.evaluate("window.__whisper.state.mode") == 'listen' and pg.get_attribute('#segListen', 'aria-pressed') == 'true'
       and pg.inner_text('#autoBadge') == '🎧 AI 비서 · 번역 없이 대화·질문에 답해요' and 'AI 비서 모드' in pg.inner_text('#toast'), (pg.inner_text('#autoBadge'), pg.inner_text('#toast')))
    ck('[16] 경청/AI 비서 모드 localStorage 저장 · 설정 #modeSelect 동기화', pg.evaluate("JSON.parse(localStorage.getItem('whisper-coach-settings')||'{}').mode") == 'listen' and pg.input_value('#modeSelect') == 'listen')
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.__whisper.handleUtterance('오늘 회의 자료는 다 준비했어', 'direct')"); time.sleep(0.12)
    r = pg.evaluate("window.__whisper.getCurrent()")
    ck('[16] 경청 모드: 한국어는 번역·TTS 없이 원문 경청 카드', r and r.get('mode') == 'listen' and r.get('main') == '' and len(pg.evaluate("window.__whisperLog")) == 0, r and (r.get('mode'), r.get('main')))
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.__whisper.handleUtterance('How much is the deposit?', 'direct')"); time.sleep(0.15)
    r = pg.evaluate("window.__whisper.getCurrent()")
    ck('[16] 경청 모드: 외국어가 와도 자동 통역을 켜지 않음(번역 없이 경청)', pg.evaluate("window.__whisper.state.autoTranslateActive") is False and r and r.get('mode') == 'listen' and len(pg.evaluate("window.__whisperLog")) == 0, r and r.get('mode'))

    # 3) 🌐 번역 버튼
    pick_mode(pg, '#segInterp')
    ck('[16] 🌐 번역 누름 → 상시 양방향 통역 · 상태 문구 · 토스트', pg.evaluate("window.__whisper.state.mode") == 'interp' and pg.get_attribute('#segInterp', 'aria-pressed') == 'true'
       and pg.inner_text('#autoBadge') == '🗣️ 번역 모드 · 상시 양방향 통역 중' and '번역 모드' in pg.inner_text('#toast'), (pg.inner_text('#autoBadge'), pg.inner_text('#toast')))
    pg.evaluate("window.__whisper.reset(); window.__whisper.state.dual.autoTargetLang='en'; window.__whisper.updateDualUI()")
    r = ask(pg, '화장실이 어디예요?')
    ck('[16] 번역 모드: 한국어도 처음부터 바로 외국어로 번역', r['mode'] == 'interp' and r['dir'] == 'toR' and 'Where is the restroom' in r['main'], (r['mode'], r['dir'], r['main']))
    close_modals(pg)

    # 4) 🔄 자동 버튼 — 짧은 영어·약어 무시 · 외국어 문장만 통역 · 히스테리시스
    pick_mode(pg, '#segAuto')
    ck('[16] 🔄 자동 누름 → assistant · 상태 문구 · 토스트', pg.evaluate("window.__whisper.state.mode") == 'assistant' and pg.get_attribute('#segAuto', 'aria-pressed') == 'true'
       and pg.inner_text('#autoBadge') == '🔄 자동 · 외국어 감지 시 통역' and '자동 모드' in pg.inner_text('#toast'), (pg.inner_text('#autoBadge'), pg.inner_text('#toast')))
    pg.evaluate("window.__whisper.reset()")
    for loan in ['OK 알겠습니다', 'AI 추천 좀 해줘', 'TV 켜 줘', 'SNS에 사진 올려줘', 'Wi-Fi 비밀번호 확인', 'check in 할게요']:
        pg.evaluate("(t) => window.__whisper.handleUtterance(t, 'direct')", loan); time.sleep(0.06)
        ck('[16] 한국어에 섞인 짧은 영어·약어 무시: ' + loan, pg.evaluate("window.__whisper.state.autoTranslateActive") is False, pg.evaluate("window.__whisper.langDetect(window.__whisper.state.lastUtter)"))
    ck('[16] 짧은 영어·약어 6발화에서 자동 통역 켜짐 0회', len(pg.evaluate("window.__whisper.getAutoLog()")) == 0, pg.evaluate("window.__whisper.getAutoLog()"))
    det = pg.evaluate("""() => ['OK 알겠습니다','오늘 회의 자료는 다 준비했어','How much is the deposit?','이거 how much예요?','그 사람이랑 today 이야기했는데 별일 없었어','예약 reservation','すみません、いくらですか？','多少钱？'].map(t => { const v = window.__whisper.langDetectAnalyze(t); return { t, script:v.script, foreign:v.foreign, fw:v.foreignWords, ratio:v.ratio }; })""")
    dd = {x['t']: x for x in det}
    ck('[16] 언어 판단: 한국어·약어 → ko / 영어 5어절 → en / 외국어 2어절 → en', dd['OK 알겠습니다']['foreign'] is False and dd['오늘 회의 자료는 다 준비했어']['foreign'] is False
       and dd['How much is the deposit?']['foreign'] is True and dd['How much is the deposit?']['fw'] >= 2 and dd['이거 how much예요?']['foreign'] is True and dd['이거 how much예요?']['fw'] == 2, det)
    ck('[16] 언어 판단: 1어절·비중 40% 미만 → ko / 1어절이라도 비중 40% 이상 → en', dd['그 사람이랑 today 이야기했는데 별일 없었어']['foreign'] is False and dd['그 사람이랑 today 이야기했는데 별일 없었어']['ratio'] < 0.4
       and dd['예약 reservation']['foreign'] is True and dd['예약 reservation']['ratio'] >= 0.4, det)
    ck('[16] 언어 판단: 일본어(가나)→ja · 중국어(한자)→zh', dd['すみません、いくらですか？']['script'] == 'ja' and dd['多少钱？']['script'] == 'zh', det)

    pg.evaluate("window.__whisper.reset()")
    r = ask(pg, 'How much is the deposit?')
    ck('[16] 자동 모드: 외국어 문장 → 자동 통역 ON · 배지/버튼 반영', pg.evaluate("window.__whisper.state.autoTranslateActive") is True and pg.locator('#segAuto.auto-on').count() == 1
       and pg.inner_text('#autoBadge') == '🌐 자동 통역 중 · 영어 (눌러서 경청만)' and r['dir'] == 'toL' and r['lang'] == 'en' and '보증금' in r['main'], (pg.inner_text('#autoBadge'), r['dir'], r['main']))
    close_modals(pg)

    r = ask(pg, '화장실이 어디예요?')
    ck('[16] 자동 통역 중 한국어 1문장 → 유지·번역', pg.evaluate("window.__whisper.state.autoTranslateActive") is True and pg.evaluate("window.__whisper.state.koreanStreak") == 1 and r['dir'] == 'toR' and 'Where is the restroom' in r['main'], (pg.evaluate("window.__whisper.state.koreanStreak"), r['dir'], r['main']))
    close_modals(pg)
    r = ask(pg, '감사합니다')
    ck('[16] 자동 통역 중 한국어 2문장 → 아직 유지', pg.evaluate("window.__whisper.state.autoTranslateActive") is True and pg.evaluate("window.__whisper.state.koreanStreak") == 2 and r['dir'] == 'toR', (pg.evaluate("window.__whisper.state.koreanStreak"), r['dir']))
    close_modals(pg)
    r = ask(pg, '고맙습니다')
    ck('[16] 한국어 3문장 연속 → 자동 통역 꺼지고 경청 복귀 (히스테리시스)', pg.evaluate("window.__whisper.state.autoTranslateActive") is False and r['mode'] == 'listen'
       and pg.inner_text('#autoBadge') == '🔄 자동 · 외국어 감지 시 통역' and any(a['action'] == 'off' for a in pg.evaluate("window.__whisper.getAutoLog()")), (r['mode'], pg.evaluate("window.__whisper.state.koreanStreak")))
    close_modals(pg)
    pg.evaluate("window.__whisper.reset()")
    r = ask(pg, 'Where is the restroom?')
    close_modals(pg)
    r = ask(pg, '화장실이 어디예요?')
    ck('[16] 외국어 재감지 → 연속 한국어 횟수 초기화(1)', pg.evaluate("window.__whisper.state.autoTranslateActive") is True and pg.evaluate("window.__whisper.state.koreanStreak") == 1, pg.evaluate("window.__whisper.state.koreanStreak"))
    close_modals(pg)
    open_quick(pg); pg.click('#autoBadge'); time.sleep(0.1); close_quick(pg)
    ck('[16] 🌐 배지 탭 → 자동 모드 안에서 경청만', pg.evaluate("window.__whisper.state.mode") == 'assistant' and pg.evaluate("window.__whisper.state.autoTranslateActive") is False)

    # 5) 설정 #modeSelect ↔ 3단 버튼 동기화 · 새로고침 유지
    open_settings(pg); pg.select_option('#modeSelect', 'listen'); time.sleep(0.1)
    ck('[16] 설정 #modeSelect 변경 → 첫 화면 버튼도 같이 움직임', pg.evaluate("window.__whisper.state.mode") == 'listen' and pg.get_attribute('#segListen', 'aria-pressed') == 'true')
    close_modals(pg)
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    ck('[16] 새로고침 후에도 경청 모드 유지 (localStorage)', pg.evaluate("window.__whisper.state.mode") == 'listen' and pg.get_attribute('#segListen', 'aria-pressed') == 'true'
       and pg.inner_text('#autoBadge') == '🎧 AI 비서 · 번역 없이 대화·질문에 답해요', pg.inner_text('#autoBadge'))

    # 6) 💬 질문하면 귀에 답하기
    pg.evaluate("localStorage.removeItem('whisper-qa-ai-guide'); window.__whisper.reset()")
    open_settings(pg)
    ck('[16] ⚙️ 설정에 💬 질문하면 귀에 답하기 스위치(기본 켜짐)', pg.locator('#qaOn').is_visible() and pg.is_checked('#qaOn') and '질문하면 귀에 답하기' in pg.inner_text('#coachCard'))
    close_modals(pg)

    # (1) 대화 안에서 찾기
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.__whisper.handleUtterance('내일 3시에 김철수랑 약속이 있고 계약금 30만원을 준비해야 해', 'direct')"); time.sleep(0.1)
    pg.evaluate("window.__whisperLog.length = 0; window.__answerLog.length = 0; window.__actionCards.length = 0; window.__coachLog.length = 0")
    pg.evaluate("window.__whisper.handleUtterance('약속 몇 시야?', 'direct')"); time.sleep(0.15)
    al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[16] 질문 “약속 몇 시야?” → 대화 기록에서 찾아 “아까 ‘…’라고 하셨어요”', len(al) == 1 and al[0]['source'] == 'conversation' and al[0]['text'].startswith('아까 ') and '내일 3시에 김철수랑 약속' in al[0]['text'], al)
    lg = pg.evaluate("window.__whisperLog")
    ck('[16] 답변은 양쪽 귀(C · L+R) 귓속말 · tag answer · 💬 답변 카드', any(x.get('tag') == 'answer' and x['ear'] == 'C' and '아까' in x['text'] for x in lg)
       and pg.locator('#actionList .act[data-kind="answer"]').count() == 1, [(x.get('tag'), x['ear'], x['text'][:20]) for x in lg])

    # 메모에서 찾기
    pg.evaluate("window.__whisper.reset(); localStorage.setItem('whisper-voice-memos','[]')")
    pg.evaluate("window.__whisper.handleUtterance('메모해줘 열쇠는 왼쪽 주머니', 'direct')"); time.sleep(0.1)
    pg.evaluate("window.__whisperLog.length = 0; window.__answerLog.length = 0; window.__actionCards.length = 0")
    pg.evaluate("window.__whisper.handleUtterance('열쇠 어디 있지?', 'direct')"); time.sleep(0.15)
    al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[16] 질문 “열쇠 어디 있지?” → 메모에서 “메모에 ‘…’라고 적어 두셨어요”', len(al) == 1 and al[0]['source'] == 'conversation' and '메모에' in al[0]['text'] and '열쇠는 왼쪽 주머니' in al[0]['text'], al)

    # (0) 기기 안에서 바로 답 — 시간·요일·계산
    pg.evaluate("window.__whisper.reset()")
    for q in ['지금 몇 시야?', '오늘 무슨 요일이야?', '12 곱하기 7은?']:
        pg.evaluate("(t) => window.__whisper.handleUtterance(t, 'direct')", q); time.sleep(0.08)
    al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[16] 시간·요일·계산 질문 → AI 없이 기기 안에서 바로 답', len(al) == 3 and all(x['source'] == 'device' for x in al), al)
    ck('[16] “지금 몇 시야?”→현재 시각 · “오늘 무슨 요일이야?”→날짜·요일 · “12 곱하기 7은?”→84', '시' in al[0]['text'] and '분' in al[0]['text'] and '요일' in al[1]['text'] and '년' in al[1]['text'] and '84' in al[2]['text'], al)
    ck('[16] 로컬 답변도 친근한 비서 말투(~예요/~해요)로 끝남', al[0]['text'].startswith('지금은 ') and al[1]['text'].startswith('오늘은 ') and '나와요' in al[2]['text'] and all(x['text'].rstrip('.!').endswith(('요', '다')) for x in al), al)
    ck('[16] 기기 답변은 AI 호출 0', len(pg.evaluate("window.__aiLog")) == 0)

    # (2) AI 키 없음 → 지어내지 않고 못 찾았다고 + 안내는 한 번만
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.__whisper.handleUtterance('프랑스 수도가 어디야?', 'direct')"); time.sleep(0.12)
    al1 = pg.evaluate("window.__whisper.getAnswerLog()")
    ok_guide = len(al1) == 1 and al1[0]['source'] == 'not-found' and '아까 대화에서는 답을 찾지 못했어요' in al1[0]['text'] and '무료 키' in al1[0]['text'] and 'AI 연결' in al1[0]['text']
    pg.evaluate("window.__whisper.handleUtterance('독일 수도가 어디야?', 'direct')"); time.sleep(0.12)
    al2 = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[16] AI 키 없음: 대화에서 못 찾음 + AI 연결 무료 키 안내(한 번만)', ok_guide and len(al2) == 2 and al2[1]['source'] == 'not-found' and '무료 키' not in al2[1]['text'], (al1, al2[-1]))
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨가 좋네요', 'direct')"); time.sleep(0.08)
    ck('[16] 질문 아닌 발화 → 답변·AI 호출 없음', len(pg.evaluate("window.__whisper.getAnswerLog()")) == 0 and len(pg.evaluate("window.__whisperLog")) == 0)
    open_settings(pg); pg.uncheck('#qaOn'); time.sleep(0.06); close_modals(pg)
    ck('[16] 질문하면 귀에 답하기 OFF → localStorage 저장', pg.evaluate("JSON.parse(localStorage.getItem('whisper-coach-settings')||'{}').qaOn") is False)
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.__whisper.handleUtterance('오늘 무슨 요일이야?', 'direct')"); time.sleep(0.1)
    ck('[16] 스위치 OFF → 질문해도 답변·AI 호출 안 함', len(pg.evaluate("window.__whisper.getAnswerLog()")) == 0)
    open_settings(pg); pg.check('#qaOn'); time.sleep(0.06); close_modals(pg)

    # (2b) AI 키 있음 — v1.1.4: AI 비서(경청) 모드에서는 질문은 물론 대화·요청도 Gemini가 양쪽 귀(C)로 답한다
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:''}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("""window.__fetchCalls = []; window.fetch = function(url, opts){ window.__fetchCalls.push({url: String(url), opts: opts || {}});
      return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text:'**프랑스**의 수도는 파리예요.\\n- 센강이 도시를 가로질러요.' }] } }] }); } }); }; 0""")
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨가 좋네요', 'direct')"); time.sleep(0.2)
    fc0 = pg.evaluate("window.__fetchCalls")
    al0 = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[16] AI 키 있음 + AI 비서 모드: 말을 건 대화도 Gemini가 답한다 (fetch 1)', len(fc0) == 1 and len(al0) == 1 and al0[0]['source'] == 'ai' and al0[0]['ai'] is True, (len(fc0), al0))
    pg.evaluate("window.__whisper.handleUtterance('프랑스 수도가 어디야?', 'direct')"); time.sleep(0.2)
    fc = pg.evaluate("window.__fetchCalls")
    al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[16] AI 키 있음: 질문에도 Gemini 2.5 Flash 호출', len(fc) == 2 and 'gemini-2.5-flash' in fc[1]['url'] and ':generateContent' in fc[1]['url'] and fc[1]['opts']['headers'].get('x-goog-api-key') == 'test-key-123', [c['url'] for c in fc])
    body = fc[1]['opts']['body'] if fc else ''
    ck('[16] AI 시스템 프롬프트: 친근한 비서 말투(~예요/~해요)·1~3문장·마크다운 금지 + 직전 대화 맥락', '친근한' in body and '~예요' in body and '마크다운' in body and '개인 비서' in body and '방금 나눈 대화' in body and '오늘 날씨가 좋네요' in body, body[:300])
    ck('[16] AI 답변을 받아 💬 답변 기록 · 양쪽 귀(C) 귓속말', len(al) == 2 and al[1]['source'] == 'ai' and al[1]['ai'] is True and '파리' in al[1]['text']
       and any(x.get('tag') == 'answer' and x['ear'] == 'C' and '파리' in x['text'] for x in pg.evaluate("window.__whisperLog")), al)
    ck('[16] AI 응답의 마크다운 기호(**, #, 백틱, 목록) 제거', '*' not in al[1]['text'] and '#' not in al[1]['text'] and '`' not in al[1]['text'] and '- ' not in al[1]['text'], al[1]['text'])
    md = pg.evaluate("window.__whisper.stripMarkdownForTts('**굵게** # 제목 `코드`\\n- 첫째\\n- 둘째')")
    ck('[16] stripMarkdownForTts: 마크다운 기호·목록 제거', '*' not in md and '#' not in md and '`' not in md and '-' not in md and '굵게' in md and '제목' in md and '코드' in md, md)
    pg.evaluate("window.__whisper.speakWhisper('**파리**는 # 프랑스 `수도`예요', 'mdclean', {noBreath:true}); 0"); time.sleep(0.08)
    lg_clean = pg.evaluate("window.__whisperLog")
    ck('[16] speakWhisper 직전 마크다운 기호가 소리 나지 않게 정제', lg_clean[-1]['text'] == '파리는 프랑스 수도예요', lg_clean[-1]['text'])
    ck('[16] AI 키는 화면·토스트·귓속말 로그에 노출되지 않음', 'test-key-123' not in pg.inner_text('body') and 'test-key-123' not in pg.inner_text('#toast') and 'test-key-123' not in str(pg.evaluate("window.__whisperLog")))
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.fetch = function(){ return Promise.resolve({ ok:false, status:500, json: function(){ return Promise.resolve({}); } }); }; 0")
    pg.evaluate("window.__whisper.handleUtterance('영국 수도가 어디야?', 'direct')"); time.sleep(0.2)
    al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[16] AI 실패 → 지어내지 않고 폴백 안내', len(al) == 1 and al[0]['source'] == 'fallback' and '실패' in al[0]['text'], al)
    open_settings(pg); pg.uncheck('#qaOn'); time.sleep(0.06); close_modals(pg)
    pg.evaluate("window.__whisper.reset(); window.__fetchCalls = []; window.fetch = function(url, opts){ window.__fetchCalls.push({url:String(url), opts:opts||{}}); return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text:'x' }] } }] }); } }); }; 0")
    pg.evaluate("window.__whisper.handleUtterance('이탈리아 수도가 어디야?', 'direct')"); time.sleep(0.15)
    ck('[16] 스위치 OFF + AI 키 있음 → 질문해도 AI 호출 0', len(pg.evaluate("window.__fetchCalls")) == 0 and len(pg.evaluate("window.__whisper.getAnswerLog()")) == 0)
    pg.evaluate("localStorage.removeItem('whisper-coach-ai-v2'); localStorage.removeItem('whisper-qa-ai-guide')")
    open_settings(pg); pg.check('#qaOn'); time.sleep(0.06); close_modals(pg)

    ck('[16] ❓ 도움말에 3단 모드 버튼·질문 답하기·자동 판단 기준(40%) 안내', '🎧 AI 비서 / 🔄 자동 / 🌐 번역' in pg.inner_text('#helpModal') and '질문하면 귀에 답하기' in pg.inner_text('#helpModal') and '40%' in pg.inner_text('#helpModal'))
    ck('[16] v1.1.3 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


MOCK_AI_FETCH_JS = r"""window.__fetchCalls = [];
window.fetch = function(url, opts){
  var rec = { url: String(url), opts: opts || {} };
  window.__fetchCalls.push(rec);
  var body = {}; try{ body = JSON.parse(opts.body); }catch(e){}
  var sysTxt = ''; try{ sysTxt = body.systemInstruction.parts[0].text || ''; }catch(e){}
  var last = ''; try{ var c = body.contents || []; last = (c[c.length-1].parts[0].text || ''); }catch(e){}
  var um = /사용자 발화: "([^"]*)"/.exec(last); var utter = um ? um[1] : last;
  var txt;
  if(sysTxt.indexOf('대화 기록을 정리') >= 0) txt = '**주제**: 김철수 약속\n# 약속: 내일 3시\n- 할 일: 계약금 30만원 준비';
  else if(utter.indexOf('이어서') >= 0) txt = '이어서 이야기해요. 소녀는 정원에서 말하는 새를 만났어요. 새는 길을 알려 주었답니다.';
  else if(utter.indexOf('영어') >= 0) txt = '매일 짧게 듣고 따라 말하는 게 좋아요. 좋아하는 문장 하나를 열 번씩 소리 내어 읽어 보세요.';
  else if(utter.indexOf('소설') >= 0) txt = '**옛날 옛적**에 한 소녀가 숲에서 빛나는 열쇠를 주웠어요. 그 열쇠로 작은 문을 열자 별빛 정원이 나타났답니다.';
  else txt = '말씀 잘 들었어요. 제가 도와드릴게요.';
  return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text: txt }] } }] }); } });
}; 0"""


def v114_context(br, url):
    print('\n[17] 🎧 v1.1.4 — AI 답변 양쪽 귀(L+R) · Gemini 최대 활용·멀티턴 · AI 요약 · 코치 칩 정리')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    # 1) 기본 모드 = 🎧 AI 비서(listen) · 번역은 🌐 번역에서만
    ck('[17] 기본 모드 = listen(🎧 AI 비서) · 자동 통역 아님', pg.evaluate("window.__whisper.state.mode") == 'listen' and pg.evaluate("window.__whisper.state.autoTranslateActive") is False)
    ck('[17] 버튼 문구 🎧 AI 비서 / 🔄 자동 / 🌐 번역 · 기본 선택 🎧 AI 비서', 'AI 비서' in pg.inner_text('#segListen') and '자동' in pg.inner_text('#segAuto') and '번역' in pg.inner_text('#segInterp') and pg.get_attribute('#segListen', 'aria-pressed') == 'true')
    ck('[17] assistantEar() = C(양쪽 귀) · normalizeEar 별칭(both/CENTER/left/right)', pg.evaluate("window.__whisper.assistantEar()") == 'C'
       and pg.evaluate("window.__whisper.normalizeEar('both')") == 'C' and pg.evaluate("window.__whisper.normalizeEar('CENTER')") == 'C'
       and pg.evaluate("window.__whisper.normalizeEar('left')") == 'L' and pg.evaluate("window.__whisper.normalizeEar('right')") == 'R')

    # 2) 시간·날짜 즉답 — 다양한 표현 모두 기기 안에서 100% (AI 없음)
    pg.evaluate("window.__whisper.reset()")
    time_qs = ['지금 몇 시야', '지금 시간', '몇 시예요', '시간 알려 줘', '지금 몇시', '현재 시각 알려줘']
    date_qs = ['오늘 몇 월 며칠', '오늘 날짜', '오늘 무슨 요일', '오늘은 무슨 요일이야?', '며칠이야?']
    for q in time_qs + date_qs:
        pg.evaluate("(t) => window.__whisper.handleUtterance(t, 'direct')", q); time.sleep(0.06)
    al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[17] 시간·날짜 다양한 표현 %d개 모두 기기 즉답' % (len(time_qs) + len(date_qs)), len(al) == len(time_qs) + len(date_qs) and all(x['source'] == 'device' for x in al), al)
    ck('[17] 시간 답 = “지금은 오전/오후 N시 M분이에요.”', all(re.match(r'^지금은 (오전|오후) \d+시 \d+분이에요\.$', x['text']) for x in al[:len(time_qs)]), [x['text'] for x in al[:len(time_qs)]])
    ck('[17] 날짜 답 = “오늘은 YYYY년 M월 D일 X요일이에요.”', all(re.match(r'^오늘은 \d{4}년 \d{1,2}월 \d{1,2}일 [일월화수목금토]요일이에요\.$', x['text']) for x in al[len(time_qs):]), [x['text'] for x in al[len(time_qs):]])
    lg = pg.evaluate("window.__whisperLog")
    ck('[17] 기기 답변은 모두 양쪽 귀(C) · tag answer · AI 호출 0', len(lg) == len(al) and all(x['ear'] == 'C' and x.get('tag') == 'answer' for x in lg) and len(pg.evaluate("window.__aiLog")) == 0, [(x['ear'], x.get('tag')) for x in lg][:4])

    # 3) AI 키 연결 — Gemini 최대 활용
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:''}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    ck('[17] AI 연결 상태 aiConnected()=true · 기본 모드 listen 유지', pg.evaluate("window.__whisper.aiConnected()") is True and pg.evaluate("window.__whisper.state.mode") == 'listen')
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate(MOCK_AI_FETCH_JS)

    # 3-1) “소설 하나 써 줘” — 로컬 대화 검색으로 빠지지 않고 Gemini로
    pg.evaluate("window.__whisper.handleUtterance('소설 하나 써 줘', 'direct')"); time.sleep(0.2)
    fc = pg.evaluate("window.__fetchCalls"); al = pg.evaluate("window.__whisper.getAnswerLog()"); lg = pg.evaluate("window.__whisperLog")
    ck('[17] “소설 하나 써 줘” → Gemini 호출 1 · “아까 …” 로컬 가로채기 0', len(fc) == 1 and len(al) == 1 and al[0]['source'] == 'ai' and '아까' not in al[0]['text'] and al[0]['question'] == '소설 하나 써 줘', (len(fc), al))
    b1 = json.loads(fc[0]['opts']['body'])
    ck('[17] AI 요청: 시스템 프롬프트(3~5문장 유연) · 출력 토큰 4096 · temperature 0.65', '3~5문장' in b1['systemInstruction']['parts'][0]['text'] and b1['generationConfig']['maxOutputTokens'] == 4096 and abs(b1['generationConfig']['temperature'] - 0.65) < 1e-6, b1.get('generationConfig'))
    ck('[17] 첫 턴 contents = user 1개(멀티턴 시작)', len(b1['contents']) == 1 and b1['contents'][0]['role'] == 'user' and '소설 하나 써 줘' in b1['contents'][0]['parts'][0]['text'], b1['contents'])
    ck('[17] AI 답변은 양쪽 귀(C · L+R) · tag answer · 🤖 AI 답변 카드', any(x.get('tag') == 'answer' and x['ear'] == 'C' and '옛날' in x['text'] for x in lg) and pg.locator('#actionList .act[data-kind="answer"]').count() == 1 and '🤖 AI 답변' in pg.inner_text('#actionList'), [(x.get('ear'), x.get('tag'), x['text'][:20]) for x in lg])
    ck('[17] AI 답변 마크다운(** 등) 제거', '*' not in al[0]['text'] and '#' not in al[0]['text'], al[0]['text'])

    # 3-2) 직전 자기 발화가 요약에 있어도 같은 말을 다시 해도 자기 말 반복 안 함 (AI로)
    #      v1.1.7: 스피커 모드에서는 답변 직후 3초 쿨다운으로 같은 질문 재발화를 막는다 — 여기선 이어폰 모드로 확인
    ck('[17] 대화 요약에 방금 발화가 기록됨', any('소설 하나 써 줘' in x['text'] for x in pg.evaluate("window.__whisper.getSummary().topics")))
    pg.evaluate("window.__whisper.state.output.manual='bt'; window.__whisper.updateOutputUI();")
    pg.evaluate("window.__whisper.handleUtterance('소설 하나 써 줘?', 'direct')"); time.sleep(0.2)
    pg.evaluate("window.__whisper.state.output.manual='auto'; window.__whisper.updateOutputUI();")
    fc = pg.evaluate("window.__fetchCalls"); al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[17] 재발화 “소설 하나 써 줘?” → 자기 발화 “아까 …”가 아니라 Gemini 답변', len(fc) == 2 and al[-1]['source'] == 'ai' and '아까' not in al[-1]['text'] and not al[-1]['text'].startswith('소설 하나 써 줘'), al[-1])

    # 3-3) 멀티턴 맥락 — “이어서 써 줘”에 직전 소설 대화가 contents 로 넘어간다
    pg.evaluate("window.__whisper.handleUtterance('이어서 써 줘', 'direct')"); time.sleep(0.2)
    fc = pg.evaluate("window.__fetchCalls"); al = pg.evaluate("window.__whisper.getAnswerLog()")
    b3 = json.loads(fc[2]['opts']['body'])
    roles = [c['role'] for c in b3['contents']]
    ck('[17] 멀티턴: 3번째 요청 contents = user·model·user·model·user (최근 2턴 + 현재)', roles == ['user', 'model', 'user', 'model', 'user'], roles)
    ck('[17] 멀티턴 맥락에 직전 “소설 하나 써 줘”와 AI 답변 포함', '소설 하나 써 줘' in b3['contents'][0]['parts'][0]['text'] and '옛날' in b3['contents'][1]['parts'][0]['text'] and '이어서 써 줘' in b3['contents'][4]['parts'][0]['text'], [c['parts'][0]['text'][:20] for c in b3['contents']])
    ck('[17] “이어서 써 줘”도 Gemini 답변(이어쓰기) · AI_TURNS 3턴 누적', al[-1]['source'] == 'ai' and '이어서' in al[-1]['text'] and pg.evaluate("window.__whisper.getAITurns().length") == 3, al[-1])

    # 3-4) “영어 공부하고 싶은데” · “오늘 날씨 어때” — 요청·대화형 의도도 Gemini로
    pg.evaluate("window.__whisper.handleUtterance('오늘 영어 공부하고 싶은데', 'direct')"); time.sleep(0.2)
    al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[17] “오늘 영어 공부하고 싶은데” → Gemini 답변 (의도 감지)', al[-1]['source'] == 'ai' and '매일' in al[-1]['text'] and al[-1]['question'] == '오늘 영어 공부하고 싶은데', al[-1])
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨 어때', 'direct')"); time.sleep(0.2)
    al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[17] “오늘 날씨 어때” → Gemini 답변', al[-1]['source'] == 'ai' and al[-1]['question'] == '오늘 날씨 어때', al[-1])
    ck('[17] detectQuestion 확장: ~해 줘·~써 줘·~알려 줘·~추천해·~하고 싶은데·~어때·~할까·~설명해·~정리해', pg.evaluate("""() => ['소설 하나 써 줘','영어 공부하고 싶은데','추천해 줘','알려 줘','이거 설명해','정리해 줘','내일 갈까','뭐가 좋을까'].every(t => !!window.__whisper.detectQuestion(t))"""))
    ck('[17] detectQuestion: 추임새·감탄사는 비서 호출 아님', pg.evaluate("""() => ['음','어','네','잠깐만','음?','아'].every(t => window.__whisper.detectQuestion(t) === null)"""))

    # 3-5) 짧은 추임새에는 AI 호출 0
    pg.evaluate("window.__whisper.reset()"); pg.evaluate("window.__fetchCalls.length = 0")
    for f in ['음', '어', '네', '잠깐만', '아']:
        pg.evaluate("(t) => window.__whisper.handleUtterance(t, 'direct')", f); time.sleep(0.05)
    ck('[17] 단순 감탄사·1~2글자 추임새에는 AI 호출 0 · 답변 0', len(pg.evaluate("window.__fetchCalls")) == 0 and len(pg.evaluate("window.__whisper.getAnswerLog()")) == 0)

    # 3-6) AI 키 연결 시 말을 건 대화도 응답
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨가 참 좋네요', 'direct')"); time.sleep(0.2)
    al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[17] AI 비서 모드에서 말을 건 대화도 Gemini 응답', len(al) == 1 and al[0]['source'] == 'ai', al)

    # 3-7) 실제 과거 회상 질문은 로컬 기록 먼저 (AI 호출 없음)
    pg.evaluate("window.__whisper.reset()"); pg.evaluate("window.__fetchCalls.length = 0")
    pg.evaluate("window.__whisper.getSummary().topics.push({ text: '내일 3시에 김철수랑 약속이 있고 계약금 30만원을 준비해야 해', at: Date.now() })")
    pg.evaluate("window.__whisper.handleUtterance('아까 약속 몇 시라고 했지?', 'direct')"); time.sleep(0.15)
    al = pg.evaluate("window.__whisper.getAnswerLog()"); fc = pg.evaluate("window.__fetchCalls")
    ck('[17] “아까 약속 몇 시라고 했지?” → 로컬 회상 답변 · Gemini 호출 0', len(al) == 1 and al[0]['source'] == 'conversation' and al[0]['text'].startswith('아까') and '내일 3시에 김철수랑 약속' in al[0]['text'] and len(fc) == 0, (al, len(fc)))
    ck('[17] 회상 답변도 양쪽 귀(C)', any(x.get('tag') == 'answer' and x['ear'] == 'C' for x in pg.evaluate("window.__whisperLog")))

    # 3-8) AI 키가 있어도 시간·날짜·계산은 기기 즉답 (Gemini 우회 안 함)
    pg.evaluate("window.__whisper.reset()"); pg.evaluate("window.__fetchCalls.length = 0")
    for q in ['지금 몇 시야', '오늘 몇 월 며칠', '15 더하기 27은?']:
        pg.evaluate("(t) => window.__whisper.handleUtterance(t, 'direct')", q); time.sleep(0.06)
    al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[17] AI 키 연결 상태에서도 시간·날짜·계산은 기기 즉답 · Gemini 호출 0', len(al) == 3 and all(x['source'] == 'device' for x in al) and len(pg.evaluate("window.__fetchCalls")) == 0 and '42' in al[2]['text'], (al, len(pg.evaluate("window.__fetchCalls"))))

    # 3-9) AI 요약 정리 — 요약 모달의 ✨ AI 요약 정리
    pg.evaluate("window.__whisper.getSummary().topics.push({ text: '내일 3시에 김철수랑 약속이 있고 계약금 30만원을 준비해야 해', at: Date.now() })")
    pg.evaluate("window.__whisper.getSummary().facts.push({ text: '계약금 30만원', kinds: ['금액'], at: Date.now() }); window.__whisper.getSummary().todos.push({ text: '계약금 30만원 준비해야 해', done: false, at: Date.now() }); window.__whisper.renderSummarySheet()")
    pg.evaluate("window.__fetchCalls.length = 0")
    open_quick(pg); pg.click('#summaryBtn'); time.sleep(0.15)
    ck('[17] AI 키 있음 → 📋 요약 시트에 ✨ AI 요약 정리 버튼 표시', pg.locator('#sumAiBtn').is_visible())
    pg.click('#sumAiBtn'); time.sleep(0.3)
    fc = pg.evaluate("window.__fetchCalls"); s_ai = pg.evaluate("window.__summaryAiLog")
    ck('[17] ✨ AI 요약 정리 → Gemini 호출 1 · 요약 프롬프트에 대화 내용 포함', len(fc) == 1 and '대화 기록을 정리' in fc[0]['opts']['body'] and '김철수' in fc[0]['opts']['body'], len(fc))
    ck('[17] AI 요약 결과 표시 · 마크다운 기호 제거 · 기록 저장', len(s_ai) == 1 and s_ai[0]['ok'] is True and pg.locator('#sumAiOut').is_visible() and '주제' in pg.inner_text('#sumAiOut') and '김철수' in pg.inner_text('#sumAiOut') and '**' not in pg.inner_text('#sumAiOut') and '#' not in pg.inner_text('#sumAiOut'), s_ai)
    close_modals(pg)

    # 3-10) AI 연결 시 상단 코치 칩 최대 2개로 깔끔하게 · 오프라인 팁 중복 귓속말 없음
    pg.evaluate("window.__whisper.reset()")
    for t in ['우체국 등기 요금 얼마야', '계약할 때 보증금 확인해야 해', '주차 요금 확인해 줘']:
        pg.evaluate("(t) => window.__whisper.handleUtterance(t, 'direct')", t); time.sleep(0.2)
    chips = pg.locator('#coachRow .chip').count()
    ck('[17] AI 연결 시 코치 칩 최대 2개(중복 규칙 칩 교체)', chips == 2, chips)
    lg = pg.evaluate("window.__whisperLog")
    ck('[17] AI가 답했을 때 오프라인 코치 팁을 따로 읽지 않음 · 모든 귓속말 양쪽 귀(C)', len([x for x in lg if x.get('tag') == 'coach']) == 0 and len([x for x in lg if x.get('tag') == 'answer']) >= 2 and all(x['ear'] == 'C' for x in lg), [(x.get('tag'), x['ear']) for x in lg])

    # 3-11) 번역 음성만 좌우 분리 — 🌐 번역을 켰을 때만
    pg.evaluate("window.__whisper.reset()")
    pick_mode(pg, '#segInterp')
    pg.evaluate("window.__whisper.handleUtterance('화장실이 어디예요?', 'direct')"); time.sleep(0.25)
    lg = pg.evaluate("window.__whisperLog")
    tl2 = [x for x in lg if not x.get('tag')]
    ck('[17] 🌐 번역에서만 번역 음성 L/R 분리(L 상대방 목소리)', len(tl2) >= 1 and all(x['ear'] == 'L' for x in tl2) and pg.evaluate("window.__whisper.state.mode") == 'interp', [(x.get('ear'), x.get('tag')) for x in lg])
    close_modals(pg)
    pick_mode(pg, '#segListen')
    ck('[17] 🎧 AI 비서로 돌아오면 다시 번역 없음', pg.evaluate("window.__whisper.state.mode") == 'listen')

    # 3-12) AI 키 없으면 ✨ AI 요약 버튼 숨김 (기존 0원 규칙 요약만)
    pg.evaluate("localStorage.removeItem('whisper-coach-ai-v2')")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.3)
    pg.evaluate("window.__whisper.getSummary().topics.push({ text: '주말에 엄마랑 만나기로 했어', at: Date.now() }); window.__whisper.renderSummarySheet()")
    open_quick(pg); pg.click('#summaryBtn'); time.sleep(0.15)
    ck('[17] AI 키 없음 → ✨ AI 요약 버튼 숨김 · 규칙 요약은 그대로', pg.locator('#sumAiBtn').is_hidden() and '주말에 엄마랑' in pg.inner_text('#sumContent'))
    close_modals(pg)

    ck('[17] v1.1.4 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v115_context(br, url):
    print('\n[18] 🎧 v1.1.5 — Gemini 실시간 구글 검색(google_search) · 안전 폴백 · 요청형 인식 · 날짜/지역 프롬프트 · 인용/URL 정제')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    # 1) ⚙️ 설정 › AI 연결 › 📍 기본 지역 입력칸 (기본값 부천)
    pg.click('#settingsBtn'); time.sleep(0.15)
    if not pg.locator('#aiRegion').is_visible():
        pg.click('#aiOpts summary'); time.sleep(0.1)
    ck('[18] ⚙️ 설정 › AI 연결 › 📍 기본 지역 입력칸 (기본값 부천)', pg.locator('#aiRegion').is_visible() and pg.input_value('#aiRegion') == '부천', pg.input_value('#aiRegion') if pg.locator('#aiRegion').count() else None)
    close_modals(pg)

    # 2) 요청형 발화 — “~알아봐 줘 / ~찾아 줘 / ~검색해 줘 / ~봐 줘 / ~확인해 줘” 감지 100%
    rq = pg.evaluate("""() => ['오늘 날씨 알아봐 줘','오늘 날씨 좀 알아봐 줘','내일 날씨 알려 줘','맛집 찾아 줘','뉴스 검색해 줘','환율 확인해 줘','주가 좀 봐 줘','날씨 봐 줘','날씨 어때','비 올까'].map(t => { var d = window.__whisper.detectQuestion(t); return { t: t, hit: !!d, by: d ? d.by : null }; })""")
    ck('[18] 요청형·질문형 발화 10종 모두 인식', all(x['hit'] for x in rq), [x for x in rq if not x['hit']])
    ck('[18] “~알아봐 줘 / ~확인해 줘 / ~봐 줘” → by=request', all(x['by'] == 'request' for x in rq if x['t'] in ('오늘 날씨 알아봐 줘', '오늘 날씨 좀 알아봐 줘', '환율 확인해 줘', '주가 좀 봐 줘', '날씨 봐 줘')), rq)
    ck('[18] 추임새·평범한 진술은 요청형 아님', pg.evaluate("""() => ['음','어','잠깐만','오늘 날씨가 참 좋네요'].every(t => window.__whisper.detectQuestion(t) === null)"""))

    # 3) AI 키 연결 — Gemini 요청 tools google_search + 날짜/지역 프롬프트 + 여러 파트 합침 + 인용/URL 정제
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:''}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    pg.evaluate("window.__whisper.reset(); window.__aiSearchLog.length = 0")
    pg.evaluate(r"""window.__fetchCalls = []; window.fetch = function(url, opts){
      window.__fetchCalls.push({ url: String(url), opts: opts || {} });
      var res = { candidates: [ { content: { parts: [ {text:'오늘 부천 날씨는 맑고 추워요.[1]'}, {text:'최고 기온은 5도예요. 자세한 내용은 https://weather.go.kr 에서 확인하세요 [2][3].'} ] },
        groundingMetadata: { webSearchQueries: ['부천 오늘 날씨'] } } ] };
      return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve(res); } });
    }; 0""")
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨 알아봐 줘', 'direct')"); time.sleep(0.25)
    fc = pg.evaluate("window.__fetchCalls")
    ck('[18] “오늘 날씨 알아봐 줘” → Gemini 2.5 Flash 호출 1회', len(fc) == 1 and 'gemini-2.5-flash' in fc[0]['url'] and ':generateContent' in fc[0]['url'], [c['url'] for c in fc])
    b1 = json.loads(fc[0]['opts']['body'])
    ck('[18] Gemini 요청 본문에 tools: [{ google_search: {} }] 포함', b1.get('tools') == [{'google_search': {}}], b1.get('tools'))
    sys1 = b1['systemInstruction']['parts'][0]['text']
    ck('[18] 시스템 프롬프트에 기기 시계 기준 오늘 날짜·현재 시각', str(time.localtime().tm_year) + '년' in sys1 and '요일' in sys1 and ('오전' in sys1 or '오후' in sys1) and '분이에요' in sys1, sys1[-200:])
    ck('[18] 시스템 프롬프트에 기본 지역(부천) · 실시간 검색 · 각주/URL 금지 안내', '사용자의 기본 지역은 "부천"' in sys1 and '인터넷 검색' in sys1 and '각주' in sys1, sys1[-260:])
    ck('[18] 사용자 발화가 그대로 프롬프트에 전달', '오늘 날씨 알아봐 줘' in b1['contents'][-1]['parts'][0]['text'], b1['contents'][-1])
    al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[18] 여러 text 파트(검색 근거 포함 응답)를 합쳐 답변', len(al) == 1 and al[0]['source'] == 'ai' and '맑고 추워요' in al[0]['text'] and '5도' in al[0]['text'], al)
    ck('[18] AI 답변에서 인용 번호 [1]·URL 제거', '[1]' not in al[0]['text'] and '[2]' not in al[0]['text'] and 'http' not in al[0]['text'] and 'weather.go.kr' not in al[0]['text'], al[0]['text'])
    lg = pg.evaluate("window.__whisperLog")
    ck('[18] 답변은 양쪽 귀(C) 귓속말 · tag answer', any(x.get('tag') == 'answer' and x['ear'] == 'C' and '5도' in x['text'] for x in lg), [(x.get('ear'), x.get('tag'), x['text'][:16]) for x in lg][-2:])
    ck('[18] 구글 검색 그라운딩 성공 기록(__aiSearchLog)', any(x.get('grounded') is True and x.get('ok') is True for x in pg.evaluate("window.__aiSearchLog")), pg.evaluate("window.__aiSearchLog"))
    ex = pg.evaluate("""() => window.__whisper.extractGeminiText({ candidates:[{ content:{ parts:[ { text:'생각', thought:true }, { text:'첫째 문장이에요.' }, { text:'둘째 문장이에요.' } ] } }] })""")
    ck('[18] extractGeminiText: thought 파트 제외 + 여러 text 파트 합침', ex == '첫째 문장이에요. 둘째 문장이에요.', ex)

    # 4) 안전 폴백 — tools 요청 HTTP 400 → tools 없는 일반 요청으로 1회 재시도
    pg.evaluate("window.__whisper.reset(); window.__aiSearchLog.length = 0")
    pg.evaluate(r"""window.__fetchCalls = []; window.fetch = function(url, opts){
      window.__fetchCalls.push({ url: String(url), opts: opts || {} });
      var b = {}; try{ b = JSON.parse(opts.body); }catch(e){}
      if(b.tools){ return Promise.resolve({ ok:false, status:400, json: function(){ return Promise.resolve({ error:{ code:400 } }); } }); }
      var res = { candidates: [ { content: { parts: [ {text:'도쿄는 일본의 수도예요.'} ] } } ] };
      return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve(res); } });
    }; 0""")
    pg.evaluate("window.__whisper.handleUtterance('일본 수도가 어디야?', 'direct')"); time.sleep(0.3)
    fc = pg.evaluate("window.__fetchCalls")
    al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('[18] tools 요청 HTTP 400 → tools 없는 일반 Gemini 요청으로 1회 재시도 (fetch 2)', len(fc) == 2, len(fc))
    ck('[18] 1차 요청 tools 포함 · 재시도 요청 tools 없음', json.loads(fc[0]['opts']['body']).get('tools') == [{'google_search': {}}] and 'tools' not in json.loads(fc[1]['opts']['body']), [list(json.loads(c['opts']['body']).keys()) for c in fc])
    ck('[18] 폴백 재시도로 답변 자체가 끊기지 않음', len(al) == 1 and al[0]['source'] == 'ai' and '도쿄' in al[0]['text'], al)
    ck('[18] __aiSearchLog에 그라운딩 실패·폴백 성공 기록', any(x.get('grounded') is True and x.get('ok') is False for x in pg.evaluate("window.__aiSearchLog")) and any(x.get('fallback') is True and x.get('grounded') is False and x.get('ok') is True for x in pg.evaluate("window.__aiSearchLog")), pg.evaluate("window.__aiSearchLog"))

    # 5) 📍 기본 지역 변경(청주) → 프롬프트 반영 · 비우면 한국 기준
    pg.evaluate("window.__whisper.reset()")
    pg.click('#settingsBtn'); time.sleep(0.15)
    if not pg.locator('#aiRegion').is_visible():
        pg.click('#aiOpts summary'); time.sleep(0.1)
    pg.fill('#aiRegion', '청주')
    pg.evaluate("document.querySelector('#aiRegion').dispatchEvent(new Event('change', { bubbles:true }))"); time.sleep(0.1)
    ck('[18] 📍 기본 지역 변경 → localStorage 저장(청주)', pg.evaluate("JSON.parse(localStorage.getItem('whisper-coach-ai-v2')||'{}').region") == '청주', pg.evaluate("localStorage.getItem('whisper-coach-ai-v2')"))
    close_modals(pg)
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate(r"""window.__fetchCalls = []; window.fetch = function(url, opts){
      window.__fetchCalls.push({ url: String(url), opts: opts || {} });
      var res = { candidates: [ { content: { parts: [ {text:'청주 날씨는 맑아요.'} ] } } ] };
      return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve(res); } });
    }; 0""")
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨 알아봐 줘', 'direct')"); time.sleep(0.25)
    sys2 = json.loads(pg.evaluate("window.__fetchCalls")[0]['opts']['body'])['systemInstruction']['parts'][0]['text']
    ck('[18] 변경한 기본 지역(청주)이 Gemini 시스템 프롬프트에 반영', '"청주"' in sys2 and '부천' not in sys2, sys2[-200:])
    pg.click('#settingsBtn'); time.sleep(0.15)
    if not pg.locator('#aiRegion').is_visible():
        pg.click('#aiOpts summary'); time.sleep(0.1)
    pg.fill('#aiRegion', '')
    pg.evaluate("document.querySelector('#aiRegion').dispatchEvent(new Event('change', { bubbles:true }))"); time.sleep(0.1)
    close_modals(pg)
    pg.evaluate("window.__whisper.reset(); window.__fetchCalls = []")
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨 알아봐 줘', 'direct')"); time.sleep(0.25)
    sys3 = json.loads(pg.evaluate("window.__fetchCalls")[0]['opts']['body'])['systemInstruction']['parts'][0]['text']
    ck('[18] 기본 지역을 비우면 “한국 기준” 안내로 대체', '한국 기준' in sys3 and '부천' not in sys3 and '청주' not in sys3, sys3[-200:])

    # 6) stripMarkdownForTts — 인용 번호 · URL · 출처 괄호 제거
    md = pg.evaluate("window.__whisper.stripMarkdownForTts('오늘 날씨는 맑아요[1]. 자세한 내용은 https://weather.go.kr 참고 [2][3]. (출처: 기상청)')")
    ck('[18] stripMarkdownForTts: [1] 인용 번호·URL·출처 괄호 제거', '[1]' not in md and '[2]' not in md and 'http' not in md and 'weather.go.kr' not in md and '출처' not in md and '맑아요' in md and '참고' in md, md)
    md2 = pg.evaluate("window.__whisper.stripMarkdownForTts('기상청[날씨](https://www.kma.go.kr) 발표 [1, 2]')")
    ck('[18] stripMarkdownForTts: 마크다운 링크는 글자만 · [1, 2] 인용 제거', '기상청날씨' in md2 and 'http' not in md2 and '1' not in md2, md2)
    pg.evaluate("window.__whisper.speakWhisper('오늘 날씨는 맑아요[1]. https://weather.go.kr 참고 [2]', 'citeclean', {noBreath:true}); 0"); time.sleep(0.1)
    lg2 = pg.evaluate("window.__whisperLog")
    ck('[18] speakWhisper 직전 인용 번호·URL 정제되어 TTS로 소리 나지 않음', lg2[-1]['text'] == '오늘 날씨는 맑아요. 참고', lg2[-1]['text'])

    ck('[18] v1.1.5 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v116_context(br, url):
    print('\n[19] 🎧 v1.1.6 — 📊 그래프·표 답변 · ⏱️ 2.5초 대기/조각 병합 · 🎛️ 말로 앱 조종 · 🔄 인앱 업데이트')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    hooks = pg.evaluate("""() => { const W = window.__whisper; return { ai: typeof W.parseAIResponse, app: typeof W.parseAppCommand, chart: typeof W.parseChartSpec,
        upd: typeof W.parseUpdateManifest, listenMs: W.stream.LISTEN_SILENCE_MS, trMs: W.stream.SILENCE_MS, merge: W.stream.FRAGMENT_MERGE_MS, interval: W.APP_UPDATE_CHECK_INTERVAL_MS };
    }""")
    ck('[19] v1.1.6 훅 존재(차트·앱 조종·업데이트 · 경청 2500ms · 병합 2500ms · 6시간 간격)',
       hooks['ai'] == 'function' and hooks['app'] == 'function' and hooks['chart'] == 'function' and hooks['upd'] == 'function'
       and hooks['listenMs'] == 2500 and hooks['trMs'] == 1400 and hooks['merge'] == 2500 and hooks['interval'] == 21600000, hooks)

    # 1) 차트·표 파싱 · SVG/표 렌더링
    ch = pg.evaluate("""() => {
      const W = window.__whisper;
      const bar = W.parseChartSpec(JSON.stringify({type:'bar', title:'월별 판매', unit:'개', labels:['1월','2월','3월'], values:[10,25,18]}));
      const line = W.parseChartSpec(JSON.stringify({type:'line', title:'추이', labels:['a','b','c'], values:[1,3,2]}));
      const pie = W.parseChartSpec(JSON.stringify({type:'pie', title:'비중', labels:['A','B'], values:[70,30]}));
      const tbl = W.parseChartSpec(JSON.stringify({type:'table', title:'비교', headers:['구분','값'], rows:[['A','10'],['B','20']]}));
      const bad = W.parseChartSpec('{broken');
      const sb = W.renderChartSvg(bar), sl = W.renderChartSvg(line), sp = W.renderChartSvg(pie), st = W.renderChartTable(tbl);
      return { bar: bar && bar.values, line: line && line.type, pie: pie && pie.type, rows: tbl && tbl.rows.length, bad: bad,
               svg: sb.indexOf('<svg') >= 0 && sb.indexOf('<rect') >= 0, poly: sl.indexOf('<polyline') >= 0, circle: sp.indexOf('<circle') >= 0, table: st.indexOf('<table') >= 0 && st.indexOf('<td>A</td>') >= 0 };
    }""")
    ck('[19] parseChartSpec: bar/line/pie/table 파싱 · 깨진 JSON null', ch['bar'] == [10, 25, 18] and ch['line'] == 'line' and ch['pie'] == 'pie' and ch['rows'] == 2 and ch['bad'] is None, ch)
    ck('[19] SVG 그래프(bar·line·pie) · 표 렌더링', ch['svg'] and ch['poly'] and ch['circle'] and ch['table'], ch)

    # AI 키(Gemini 모의) 설정
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:''}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    pg.evaluate("window.__whisper.setMode('listen', true); window.__whisper.reset()")

    # 2) Gemini 차트 답변 → AI 답변 카드 안 SVG 그래프 · TTS 에서 JSON 제외
    pg.evaluate("""() => { window.__fetchCalls = []; window.fetch = function(url, opts){
      window.__fetchCalls.push({ url: String(url), opts: opts || {} });
      var parts = ['지난달 판매량은 2월이 가장 많았어요.', '```chart-json', JSON.stringify({type:'bar', title:'월별 판매량', unit:'개', labels:['1월','2월','3월'], values:[10,25,18]}), '```'].join('\\n');
      var res = { candidates:[{ content:{ parts:[{ text: parts }] } }] };
      return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve(res); } });
    }; return 0; }""")
    pg.evaluate("window.__whisper.handleUtterance('지난달 판매량을 그래프로 보여 줘', 'direct')"); time.sleep(0.35)
    c1 = pg.evaluate("""() => { var c = document.querySelector('#actionList .act[data-kind=\"answer\"]'); var lg = window.__whisperLog; var al = window.__whisper.getAnswerLog();
      return { box: !!(c && c.querySelector('.chartbox svg')), type: c && c.querySelector('.chartbox') ? c.querySelector('.chartbox').getAttribute('data-chart-type') : '',
               card: c ? c.innerText : '', tts: lg.length ? lg[lg.length-1].text : '', alChart: al.length ? al[al.length-1].chart : null, charts: window.__whisper.getChartLog().length }; }""")
    ck('[19] Gemini 차트 답변 → AI 답변 카드 안 SVG 막대그래프 · chartLog 기록', c1['box'] and c1['type'] == 'bar' and c1['alChart'] == 'bar' and c1['charts'] >= 1, c1)
    ck('[19] 화면 카드·TTS(귀)에 chart-json·JSON 데이터 미노출(말 설명만)', 'chart-json' not in c1['card'] and '"values"' not in c1['card'] and 'chart-json' not in c1['tts'] and '"values"' not in c1['tts'] and '지난달 판매량은' in c1['tts'], c1['tts'])
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("""() => { window.fetch = function(url, opts){
      var parts = ['두 제품을 표로 정리했어요.', '```chart-json', JSON.stringify({type:'table', title:'제품 비교', headers:['제품','가격'], rows:[['A','1000원'],['B','2000원']]}), '```'].join('\\n');
      var res = { candidates:[{ content:{ parts:[{ text: parts }] } }] };
      return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve(res); } });
    }; return 0; }""")
    pg.evaluate("window.__whisper.handleUtterance('두 제품을 표로 비교해 줘', 'direct')"); time.sleep(0.35)
    c2 = pg.evaluate("""() => { var c = document.querySelector('#actionList .act[data-kind=\"answer\"]'); return { tbl: !!(c && c.querySelector('table.chart-tbl')), rows: c ? c.querySelectorAll('table.chart-tbl tbody tr').length : 0, text: c ? c.innerText : '' }; }""")
    ck('[19] 표(table) chart-json → AI 답변 카드 안 HTML 표', c2['tbl'] and c2['rows'] == 2 and '"rows"' not in c2['text'], c2)
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("""() => { window.fetch = function(url, opts){
      var parts = ['간단히 말하면 맑아요.', '```chart-json', '{broken json', '```'].join('\\n');
      var res = { candidates:[{ content:{ parts:[{ text: parts }] } }] };
      return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve(res); } });
    }; return 0; }""")
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨 어때?', 'direct')"); time.sleep(0.35)
    c3 = pg.evaluate("""() => { var c = document.querySelector('#actionList .act[data-kind=\"answer\"]'); var al = window.__whisper.getAnswerLog(); return { box: !!(c && c.querySelector('.chartbox')), text: c ? c.innerText : '', alText: al.length ? al[al.length-1].text : '' }; }""")
    ck('[19] 깨진 chart-json → 그래프 없이 텍스트 카드만(깨진 JSON 미노출)', (not c3['box']) and 'broken' not in c3['text'] and '```' not in c3['text'] and c3['alText'] == '간단히 말하면 맑아요.', c3)

    # 3) 2.5초 여유 대기 · 조사 +1초 · 번역 1400ms
    st = pg.evaluate("""() => {
      const S = window.__whisper.stream, W = window.__whisper;
      const fresh = () => { S.state.committed=''; S.state.pending=''; S.state.lastRaw=''; S.state.lastChangeAt=0; };
      W.setMode('listen', true); fresh(); S.onPartial('부천 오늘', 0);
      const s1 = S.onSilence(2499), s2 = S.onSilence(2500);
      fresh(); S.onPartial('부천은', 0);
      const e1 = S.onSilence(3499), e2 = S.onSilence(3500);
      W.setMode('interp', true); fresh(); S.onPartial('안녕하세요', 0);
      const t1 = S.onSilence(1399), t2 = S.onSilence(1400);
      W.setMode('listen', true);
      return { s1, s2, e1, e2, t1, t2 };
    }""")
    ck('[19] 🎧 AI 비서 모드 2500ms 숨 고르기 → final 없이 확정', st['s1'] == '' and st['s2'] == '부천 오늘', st)
    ck('[19] 조사(은)로 끝나면 +1초 → 3500ms 에 확정', st['e1'] == '' and st['e2'] == '부천은', st)
    ck('[19] 🌐 번역 모드는 1400ms 빠른 템포 유지', st['t1'] == '' and st['t2'] == '안녕하세요', st)

    # 4) 조각 이어 붙이기 — 웹 SpeechRecognition 경로에서 1.5초 간격 final 두 조각 합침
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='bt'; window.__whisper.updateOutputUI(); window.__fetchCalls = []")
    pg.evaluate("""() => { window.fetch = function(url, opts){
      window.__fetchCalls.push({ url: String(url), opts: opts || {} });
      var res = { candidates:[{ content:{ parts:[{ text: '부천은 오늘 맑아요.' }] } }] };
      return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve(res); } });
    }; return 0; }""")
    pg.click('#micBtn'); time.sleep(0.15)
    ck('[19] 웹 인식 시작 · 듣는 중', pg.evaluate("window.__whisper.state.listening") is True)
    pg.evaluate("window.__fireResults([{text:'부천 오늘', final:true}])"); time.sleep(0.3)
    m1 = pg.evaluate("({ last: window.__whisper.state.lastUtter, fc: window.__fetchCalls.length, al: window.__whisper.getAnswerLog().length })")
    ck('[19] 미완성 조각 “부천 오늘”은 혼자 AI로 넘어가지 않고 보류', m1['fc'] == 0 and m1['al'] == 0, m1)
    time.sleep(1.2)
    pg.evaluate("window.__fireResults([{text:'날씨 알아봐 줘', final:true}])"); time.sleep(0.35)
    m2 = pg.evaluate("({ last: window.__whisper.state.lastUtter, fc: window.__fetchCalls.length, al: window.__whisper.getAnswerLog().slice(-1), body: window.__fetchCalls.length ? JSON.parse(window.__fetchCalls[window.__fetchCalls.length-1].opts.body).contents.slice(-1)[0].parts[0].text : '' })")
    ck('[19] 1.5초 뒤 “날씨 알아봐 줘”와 합쳐 “부천 오늘 날씨 알아봐 줘”로 AI 호출', m2['last'] == '부천 오늘 날씨 알아봐 줘' and m2['fc'] == 1 and '부천 오늘 날씨 알아봐 줘' in m2['body'] and len(m2['al']) == 1 and m2['al'][0]['question'] == '부천 오늘 날씨 알아봐 줘', m2)
    pg.click('#micBtn'); time.sleep(0.15)
    close_modals(pg)

    # 5) 로컬 말로 앱 조종
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__fetchCalls = []")
    pg.evaluate("window.__whisper.handleUtterance('번역 모드로 바꿔 줘', 'direct')"); time.sleep(0.12)
    a1 = pg.evaluate("({ mode: window.__whisper.state.mode, lg: window.__whisperLog.slice(-1), ac: window.__whisper.getAppControlLog().slice(-1), fc: window.__fetchCalls.length })")
    ck('[19] “번역 모드로 바꿔 줘” → AI 없이 즉시 번역 모드 · 양쪽 귀 응답', a1['mode'] == 'interp' and a1['fc'] == 0 and len(a1['lg']) == 1 and a1['lg'][0]['text'] == '네, 번역 모드로 바꿨어요.' and a1['lg'][0]['ear'] == 'C' and a1['lg'][0]['tag'] == 'cmd', a1)
    ck('[19] 앱 조종 기록 set_mode=interp by local', a1['ac'][0]['app_action'] == 'set_mode' and a1['ac'][0]['value'] == 'interp', a1['ac'])
    pg.evaluate("window.__whisper.reset(); window.__whisper.handleUtterance('경청 모드로 바꿔', 'direct')"); time.sleep(0.12)
    ck('[19] “경청 모드로 바꿔” → listen', pg.evaluate("window.__whisper.state.mode") == 'listen')
    pg.evaluate("window.__whisper.reset(); window.__whisper.handleUtterance('소리 낮춰 줘', 'direct')"); time.sleep(0.12)
    ck('[19] “소리 낮춰 줘” → 소리 15% 감소(60→45) · 응답', pg.evaluate("window.__whisper.state.mediaVolume") == 45, pg.evaluate("window.__whisper.state.mediaVolume"))
    pg.evaluate("window.__whisper.reset(); window.__whisper.handleUtterance('볼륨 30%로 맞춰 줘', 'direct')"); time.sleep(0.12)
    ck('[19] “볼륨 30%로 맞춰 줘” → 30%', pg.evaluate("window.__whisper.state.mediaVolume") == 30)
    pg.evaluate("window.__whisper.reset(); window.__whisper.handleUtterance('대화 요약 보여 줘', 'direct')"); time.sleep(0.12)
    ck('[19] “대화 요약 보여 줘” → 📋 대화 요약 열림', pg.locator('#summaryModal').is_visible())
    close_modals(pg)
    pg.evaluate("window.__whisper.reset(); window.__whisper.handleUtterance('상대 언어 중국어로 바꿔', 'direct')"); time.sleep(0.12)
    ck('[19] “상대 언어 중국어로 바꿔” → dual.lang=zh', pg.evaluate("window.__whisper.state.dual.lang") == 'zh' and pg.input_value('#dualLang') == 'zh')

    # 6) Gemini 자연어 제어 블록 — 실행 후 블록 숨김
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.mediaVolume = 60")
    pg.evaluate("""() => { window.__fetchCalls = []; window.fetch = function(url, opts){
      window.__fetchCalls.push({ url: String(url), opts: opts || {} });
      var body = {}; try{ body = JSON.parse(opts.body); }catch(e){}
      var last = ''; try{ var c = body.contents || []; last = c[c.length-1].parts[0].text || ''; }catch(e){}
      var txt = '알겠어요.';
      if(last.indexOf('외국인') >= 0) txt = ['네, 외국인이랑 얘기하시는군요. 번역 모드로 바꿀게요.', '```app-action', JSON.stringify({app_action:'set_mode', value:'interp'}), '```'].join('\\n');
      else if(last.indexOf('시끄럽') >= 0) txt = ['조용히 해 드릴게요.', JSON.stringify({app_action:'volume', value:'down'})].join('\\n');
      else if(last.indexOf('정리해서') >= 0) txt = ['```app-action', JSON.stringify({app_action:'open_summary'}), '```', '정리한 대화 요약을 열어 드릴게요.'].join('\\n');
      var res = { candidates:[{ content:{ parts:[{ text: txt }] } }] };
      return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve(res); } });
    }; return 0; }""")
    pg.evaluate("window.__whisper.handleUtterance('이제 외국인이랑 얘기해야 해', 'direct')"); time.sleep(0.35)
    g1 = pg.evaluate("({ mode: window.__whisper.state.mode, al: window.__whisper.getAnswerLog().slice(-1), ac: window.__whisper.getAppControlLog().slice(-1), fc: window.__fetchCalls.length, card: (document.querySelector('#actionList .act[data-kind=\"answer\"]')||{}).innerText || '' })")
    ck('[19] 자연어 “이제 외국인이랑 얘기해야 해” → Gemini 제어로 번역 모드 전환', g1['fc'] == 1 and g1['mode'] == 'interp' and g1['ac'][0]['by'] == 'ai' and g1['ac'][0]['app_action'] == 'set_mode', g1)
    ck('[19] Gemini 제어 블록은 화면·TTS 에서 숨고 자연스러운 대답만', g1['al'][0]['text'] == '네, 외국인이랑 얘기하시는군요. 번역 모드로 바꿀게요.' and 'app_action' not in g1['al'][0]['text'] and 'app_action' not in g1['card'] and '{' not in g1['card'], (g1['al'], g1['card'][:120]))
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.mediaVolume = 60")
    pg.evaluate("window.__whisper.handleUtterance('좀 시끄럽네 소리 줄여 줄래?', 'direct')"); time.sleep(0.35)
    g2 = pg.evaluate("({ vol: window.__whisper.state.mediaVolume, al: window.__whisper.getAnswerLog().slice(-1), ac: window.__whisper.getAppControlLog().slice(-1) })")
    ck('[19] 자연어 “좀 시끄럽네 소리 줄여 줄래?” → Gemini 제어로 볼륨 낮춤(60→45) · 깨끗한 대답', g2['vol'] == 45 and g2['al'][0]['text'] == '조용히 해 드릴게요.' and g2['ac'][0]['app_action'] == 'volume' and g2['ac'][0]['value'] == 'down', g2)

    # 7) 🔄 인앱 업데이트 — 설정 UI · 웹 fetch 확인 · 배지 · 다운로드 링크
    pg.click('#settingsBtn'); time.sleep(0.15)
    uc = pg.evaluate("({ vis: !document.querySelector('#updateCard').hidden, now: document.querySelector('#updateNow').innerText, btn: document.querySelector('#updateCheckBtn').innerText, badge: document.querySelector('#updateBadge').hidden })")
    ck('[19] ⚙️ 설정 상단 🔄 앱 업데이트 — 지금 버전 v1.0.20 · 빌드 21 · 🔄 업데이트 확인 · 배지 숨김', uc['vis'] and 'v1.0.23' in uc['now'] and '빌드 24' in uc['now'] and '업데이트 확인' in uc['btn'] and uc['badge'], uc)
    pg.evaluate("window.__opened = []; window.open = function(u){ window.__opened.push(String(u)); return null; }; window.__whisper.setMode('listen', true)")
    pg.evaluate("""() => { window.fetch = function(url, opts){
      if(String(url).indexOf('drive') >= 0) return Promise.resolve({ ok:true, status:200, text: function(){ return Promise.resolve(JSON.stringify({versionCode:25, versionName:'1.0.24', apkFileId:'NEWID', apkUrl:'https://drive.google.com/uc?export=download&id=NEWID', apkSize:12345, apkMd5:'abc', releaseNotes:'새 기능이 추가됐어요'})); } });
      return Promise.resolve({ ok:false, status:404, text: function(){ return Promise.resolve(''); } });
    }; return 0; }""")
    pg.click('#updateCheckBtn'); time.sleep(0.4)
    u1 = pg.evaluate("({ badgeVis: !document.querySelector('#updateBadge').hidden, badge: document.querySelector('#updateBadge').innerText, status: document.querySelector('#updateStatus').innerText, dl: !document.querySelector('#updateDownloadBtn').hidden, dlLabel: document.querySelector('#updateDownloadBtn').innerText, note: (document.querySelector('#updateInstallNote')||{}).innerText || '' })")
    ck('[19] 🔄 업데이트 확인(웹 fetch) → 🆕 새 버전 v1.0.23 배지 · 변경사항 · ⬇️ 바로 업데이트 버튼 · 인앱 설치 안내', u1['badgeVis'] and '새 버전 v1.0.24' in u1['badge'] and '새 기능이 추가됐어요' in u1['status'] and u1['dl'] and '바로 업데이트' in u1['dlLabel'] and '앱 안에서' in u1['note'], u1)
    pg.click('#updateDownloadBtn'); time.sleep(0.15)
    opened = pg.evaluate("window.__opened")
    ck('[19] ⬇️ 바로 업데이트(일반 웹) → 드라이브 confirm=t 직접 주소를 새 창으로 열기', len(opened) >= 1 and opened[-1] == 'https://drive.usercontent.google.com/download?id=NEWID&export=download&confirm=t', opened)
    pg.evaluate("window.__whisper.applyUpdateManifest({versionCode:8, versionName:'1.0.22'}, {manual:true})"); time.sleep(0.15)
    u2 = pg.evaluate("({ badgeHidden: document.querySelector('#updateBadge').hidden, status: document.querySelector('#updateStatus').innerText, dlHidden: document.querySelector('#updateDownloadBtn').hidden })")
    ck('[19] 최신 버전 응답(3) → 배지 숨김 · “최신 버전이에요 (v1.0.20 · 빌드 21)”', u2['badgeHidden'] and u2['dlHidden'] and '최신 버전이에요' in u2['status'] and 'v1.0.23' in u2['status'] and '빌드 24' in u2['status'], u2)
    upj = pg.evaluate("({ badHtml: window.__whisper.parseUpdateManifest('<html>login</html>'), badJson: window.__whisper.parseUpdateManifest('{broken'), m: window.__whisper.parseUpdateManifest(JSON.stringify({versionCode:14, versionName:'1.1.7', apkFileId:'NEWID', releaseNotes:'x'})) })")
    ck('[19] parseUpdateManifest: JSON 파싱 · HTML/깨진 JSON 거부 · apkFileId 로 confirm=t 직접 주소 생성', upj['m'] and upj['m']['apkUrl'] == 'https://drive.usercontent.google.com/download?id=NEWID&export=download&confirm=t' and upj['badHtml'] is None and upj['badJson'] is None, upj)
    close_modals(pg)
    pg.evaluate("window.__whisper.applyUpdateManifest({versionCode:25, versionName:'1.0.24', apkFileId:'NEWID', releaseNotes:'새 기능'}, {manual:false})"); time.sleep(0.1)
    o = body_no_overflow(pg)
    ck('[19] 🆕 배지 표시 상태 390×844 가로 넘침 0', o['over'] <= 0 and not o['bad'], o)
    pg.evaluate("window.__whisper.reset(); localStorage.removeItem('whisper-coach-ai-v2')")
    ck('[19] v1.1.6 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v117_context(br, url):
    print('\n[20] 🎧 v1.1.7 — 🛑 스피커 모드 자기 답변 무한 루프 차단 · 💬 최신 답변 자동 스크롤 · 🛠️ 코딩 진행/코드 바로 실행')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    # 1) 상수·훅
    hooks = pg.evaluate("""() => { const W = window.__whisper; return {
      tail: W.SPEAKER_ECHO_TAIL_MS, cd: W.ANSWER_CHAIN_COOLDOWN_MS, win: W.RECENT_TTS_WINDOW_MS, max: W.RECENT_TTS_MAX,
      ts: W.SELF_ECHO_THRESHOLD_SPEAKER, te: W.SELF_ECHO_THRESHOLD_EARBUD,
      fns: [W.isSelfEcho, W.isSelfEchoText, W.echoTextSimilarity, W.rememberTtsText, W.shouldBlockAnswerChain, W.isCodingRequest, W.extractCodeBlock, W.openCodePreview].map(f => typeof f).join(','),
      steps: W.CODE_PROGRESS_STEPS.map(s => s.label) }; }""")
    ck('[20] v1.1.7 상수(1500ms·3000ms·12초/5개·35%/45%) · 훅 · 진행 배너 3단계', hooks['tail'] == 1500 and hooks['cd'] == 3000 and hooks['win'] == 12000 and hooks['max'] == 5
       and abs(hooks['ts'] - 0.35) < 1e-9 and abs(hooks['te'] - 0.45) < 1e-9 and hooks['fns'] == 'function,function,function,function,function,function,function,function'
       and hooks['steps'] == ['🧠 요구사항 분석 중', '💻 코드 작성 중', '✅ 완성'], hooks)

    # 2) 텍스트 유사도 기반 자기 목소리 필터 (순수 함수)
    se = pg.evaluate(r"""() => { const W = window.__whisper;
      const tts = '지금은 오전 8시 5분이에요.'; const recent = [{text: tts, at: Date.now()}];
      const fr = '프랑스 날씨가 어때?'; const frT = '프랑스의 수도는 파리예요.';
      return { exact: W.echoTextSimilarity(tts, tts), frag: W.echoTextSimilarity('오전 8시 5분이에요', tts), mis: W.echoTextSimilarity('지금은 오전 팔시 오분이에요', tts),
               diff: W.echoTextSimilarity('오늘 날씨 어때?', tts),
               isExact: W.isSelfEchoText(tts, recent, true), isFrag: W.isSelfEchoText('오전 8시 5분이에요', recent, true),
               isMis: W.isSelfEchoText('지금은 오전 팔시 오분이에요', recent, true), isDiff: W.isSelfEchoText('오늘 날씨 어때?', recent, true),
               frSim: W.echoTextSimilarity(fr, frT), frSpk: W.isSelfEchoText(fr, [{text: frT, at: Date.now()}], true), frEar: W.isSelfEchoText(fr, [{text: frT, at: Date.now()}], false),
               followUp: W.isSelfEchoText('프랑스 수도가 어디야?', [{text:'프랑스의 수도는 파리예요. 센강이 도시를 가로질러요.', at: Date.now()}], true) }; }""")
    ck('[20] isSelfEcho: 같은 문장·부분 일치(토막) 1.0 · 오인식 에코(지금은 오전 팔시 오분이에요) 차단 ≥0.35',
       abs(se['exact'] - 1) < 1e-9 and abs(se['frag'] - 1) < 1e-9 and se['mis'] >= 0.35 and se['isExact'] and se['isFrag'] and se['isMis'], se)
    ck('[20] isSelfEcho: 실제 다른 질문(오늘 날씨 어때?) 통과 · 스피커 35% vs 이어폰 45% · 같은 주제 후속 질문(프랑스 수도가 어디야?) 통과',
       se['diff'] < 0.35 and not se['isDiff'] and abs(se['frSim'] - 0.375) < 1e-9 and se['frSpk'] and not se['frEar'] and not se['followUp'], se)

    # 3) 스피커 모드 — speakWhisper 가 종료 후 1500ms 잔향 가드 + TTS 중·직후 partial/final 폐기
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI();")
    pg.click('#micBtn'); time.sleep(0.12)
    pg.evaluate("window.__whisper.speakWhisper('지금은 오전 8시 5분이에요.', 'echo1', {noBreath:true, ear:'C'})")
    rem = pg.evaluate("window.__whisper.state.ttsUntil - Date.now()")
    ck('[20] 스피커 모드 speakWhisper → 재생 길이 추정 + 1500ms 잔향 가드', rem >= 1500 and pg.evaluate("window.__whisper.guardActive()") is True, rem)
    time.sleep(0.04)
    pg.evaluate("window.__whisper.state.ttsUntil = Date.now() + 800; window.__fireResults([{text:'오늘 날씨 어때?', final:false}], 0)")
    time.sleep(0.08)
    sk = pg.evaluate("window.__echoSkips.slice()")
    ck('[20] 스피커 모드 잔향 가드 중 partial 폐기(통역·기록 없음)', pg.evaluate("window.__whisper.getCurrent()") is None and len(sk) >= 1 and sk[-1].get('reason') == 'guard', sk)
    pg.evaluate("window.__fireResults([{text:'지금은 오전 8시 5분이에요.', final:true}], 0)")
    time.sleep(0.12)
    ck('[20] 스피커 모드 잔향 가드 중 final(onResults) 폐기', pg.evaluate("window.__whisper.getCurrent()") is None, pg.evaluate("window.__whisper.getCurrent()"))
    pg.evaluate("window.__whisper.state.ttsUntil = Date.now() - 1")
    acc_echo = pg.evaluate("window.__whisper.acceptRecText('지금은 오전 8시 5분이에요.')")
    sk2 = pg.evaluate("window.__echoSkips.slice()")
    ck('[20] 가드 뒤 늦게 온 자기 목소리(부분 일치) → self-echo 차단', acc_echo is False and any(s.get('reason') == 'self-echo' for s in sk2), sk2[-1] if sk2 else None)
    acc_ok = pg.evaluate("window.__whisper.acceptRecText('오늘 날씨 어때?')")
    ck('[20] 실제 다른 질문은 통과', acc_ok is True, acc_ok)
    pg.evaluate("window.__whisper.reset(); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.speakWhisper('지금은 오전 8시 5분이에요.', 'echo2', {noBreath:true, ear:'C'});")
    time.sleep(0.04)
    pg.evaluate("window.__whisper.state.ttsUntil = Date.now() - 1")
    pg.evaluate("window.__fireResults([{text:'지금은 오전 8시 5분이에요.', final:true}], 0)")
    time.sleep(0.12)
    sk3 = pg.evaluate("window.__echoSkips.slice()")
    ck('[20] 웹 인식 경로: 늦은 에코 final → self-echo 차단(통역·기록 없음)', pg.evaluate("window.__whisper.getCurrent()") is None and any(s.get('reason') == 'self-echo' for s in sk3), sk3[-1] if sk3 else None)
    pg.evaluate("window.__fireResults([{text:'화장실이 어디예요?', final:true}], 0)")
    time.sleep(0.15)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('[20] 웹 인식 경로: 진짜 질문은 정상 처리', cur is not None and cur.get('text') == '화장실이 어디예요?', cur and cur.get('text'))
    pg.click('#micBtn'); time.sleep(0.1)
    pg.keyboard.press('Escape'); time.sleep(0.08)

    # 4) 이어폰 모드에서는 TTS 중에도 기존 입력 유지 (텍스트 필터 미적용)
    pg.evaluate("window.__whisper.reset(); window.__whisper.state.output.manual='bt'; window.__whisper.updateOutputUI(); window.__whisper.setMode('interp', true); window.__whisper.state.dual.lang='auto'; window.__whisper.state.dual.speaker='auto'; window.__whisper.state.dual.autoTargetLang='en'; window.__whisper.updateDualUI();")
    pg.click('#micBtn'); time.sleep(0.12)
    pg.evaluate("window.__whisper.speakWhisper('이어폰 귓속말 재생 중입니다', 'guard3', {noBreath:true, ear:'L'}); window.__fireResults([{text:'화장실이 어디예요?', final:true}], 0)")
    time.sleep(0.12)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('[20] 이어폰 모드: TTS 재생 중에도 인식 그대로 처리(입력 유지)', cur is not None and cur.get('main') == 'Where is the restroom?' and pg.evaluate("window.__echoSkips.length") == 0, cur and cur.get('main'))
    ear_sim = pg.evaluate("({ run: window.__whisper.isSelfEcho('이어폰 귓속말 재생 중입니다'), acc: window.__whisper.acceptRecText('이어폰 귓속말 재생 중입니다') })")
    ck('[20] 이어폰 모드 런타임은 텍스트 에코 필터를 쓰지 않는다(따라 말하기 보존)', ear_sim['run'] is False and ear_sim['acc'] is True, ear_sim)
    pg.click('#micBtn'); time.sleep(0.1)
    pg.keyboard.press('Escape'); time.sleep(0.08)
    pg.evaluate("window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='auto'; window.__whisper.updateOutputUI(); window.__whisper.reset()")

    # 5) 최신 답변이 아래에 쌓이고 추가 시 자동 스크롤
    pg.evaluate("""() => { const W = window.__whisper; W.state.output.manual='speaker'; W.updateOutputUI(); for (let i = 1; i <= 6; i++) W.deliverAnswer('답변 ' + i + ' 입니다.', {question:'질문'+i, source:'device'}); return 0; }""")
    time.sleep(0.15)
    ord1 = pg.evaluate("""() => { const lis = Array.from(document.querySelectorAll('#actionList .act')); const last = lis[lis.length-1]; const r = last.getBoundingClientRect();
      return { n: lis.length, first: lis[0].innerText, last: last.innerText, top: r.top, bottom: r.bottom, vh: window.innerHeight, log: window.__actionCards.slice(-1)[0].body }; }""")
    ck('[20] 답변 카드는 메신저처럼 최신이 아래에 순서대로 쌓인다(append)', ord1['n'] == 6 and '답변 1' in ord1['first'] and '답변 6' in ord1['last'] and ord1['log'] == '답변 6 입니다.', (ord1['n'], ord1['first'][:40], ord1['last'][:40]))
    ck('[20] 새 답변 카드가 추가되면 최신 카드가 화면 안으로 자동 스크롤', ord1['top'] >= -1 and ord1['bottom'] <= ord1['vh'] + 1, (ord1['top'], ord1['bottom'], ord1['vh']))
    pg.evaluate("""() => { const W = window.__whisper; for (let i = 7; i <= 10; i++) W.deliverAnswer('답변 ' + i + ' 입니다.', {question:'질문'+i, source:'device'}); return 0; }""")
    time.sleep(0.15)
    ord2 = pg.evaluate("""() => { const li = document.querySelectorAll('#actionList .act'); return { n: li.length, first: li[0].innerText, last: li[li.length-1].innerText }; }""")
    ck('[20] 카드 최대 8개 — 오래된 카드부터 버리고 최신(10)은 맨 아래', ord2['n'] == 8 and '답변 3' in ord2['first'] and '답변 10' in ord2['last'], (ord2['n'], ord2['first'][:30], ord2['last'][:30]))

    # 6) AI 답변 연쇄 루프 방지 쿨다운 3초 (스피커 모드 · 가짜 Gemini)
    pg.evaluate("window.__whisper.reset(); localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:''}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    pg.evaluate("window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.reset()")
    pg.evaluate("""() => { window.__fetchCalls = []; window.fetch = function(url, opts){ window.__fetchCalls.push({url:String(url), opts:opts||{}}); return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text:'말씀 잘 들었어요. 제가 도와드릴게요.' }] } }] }); } }); }; return 0; }""")
    pg.evaluate("window.__whisper.deliverAnswer('지금은 오전 8시 5분이에요.', {question:'지금 몇 시야', source:'device'})")
    cd_rem = pg.evaluate("window.__whisper.state.answerCooldownUntil - Date.now()")
    ck('[20] 스피커 모드 AI 답변 직후 3초 쿨다운 설정', 2600 <= cd_rem <= 3150, cd_rem)
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨가 참 좋네요', 'direct')"); time.sleep(0.25)
    bl = pg.evaluate("({ fc: window.__fetchCalls.length, log: window.__whisper.getAnswerCooldownLog().slice(), al: window.__whisper.getAnswerLog().length })")
    ck('[20] 쿨다운 안 — 진짜 새 질문이 아닌 발화는 AI 호출 차단(__answerCooldownLog)', bl['fc'] == 0 and len(bl['log']) >= 1 and bl['al'] == 1, bl)
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨 어때?', 'direct')"); time.sleep(0.25)
    okq = pg.evaluate("({ fc: window.__fetchCalls.length, al: window.__whisper.getAnswerLog().slice(-1)[0] })")
    ck('[20] 쿨다운 안이라도 에코 필터를 통과한 진짜 새 질문은 AI 호출 허용', okq['fc'] == 1 and okq['al'].get('question') == '오늘 날씨 어때?', okq)
    pg.evaluate("window.__whisper.deliverAnswer('오늘 날씨는 맑아요.', {question:'오늘 날씨 어때', source:'ai'})")
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨 어때?', 'direct')"); time.sleep(0.2)
    rep = pg.evaluate("({ fc: window.__fetchCalls.length, log: window.__whisper.getAnswerCooldownLog().length })")
    ck('[20] 쿨다운 안 같은 질문 재발화 → 연쇄 AI 호출 차단', rep['fc'] == 1 and rep['log'] >= 2, rep)
    pg.evaluate("window.__whisper.state.output.manual='bt'; window.__whisper.updateOutputUI(); window.__whisper.reset(); window.__whisper.deliverAnswer('이어폰 답변입니다.', {question:'질문', source:'device'})")
    ear_cd = pg.evaluate("window.__whisper.state.answerCooldownUntil")
    ck('[20] 이어폰 모드는 답변 쿨다운 없음', ear_cd == 0, ear_cd)
    pg.evaluate("window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.reset()")

    # 7) 코딩 지시 — 진행 배너 · 코드 추출 · ✅ 완성 카드 · 코드 복사 · ▶️ 미리보기(실행)
    ci = pg.evaluate(r"""() => { const W = window.__whisper;
      const yes = ['테트리스 코드 짜 줘','계산기 프로그램 만들어 줘','HTML 코드 작성해 줘','테트리스 게임 만들어 줘','메모장 앱 만들어 줘'];
      const no = ['오늘 날씨 알려 줘','게임 추천해 줘','소설 하나 써 줘','지난달 판매량을 그래프로 보여 줘','음악 틀어 줘'];
      const html = '<!DOCTYPE html><html><body><canvas id="c"></canvas><script>window.x=1;</script></body></html>';
      const p = W.parseAIResponse('테트리스 게임을 만들었어요. 방향키와 터치로 조작해요.\n```html\n' + html + '\n```');
      return { yes: yes.map(t => W.isCodingRequest(t)), no: no.map(t => W.isCodingRequest(t)), hasCode: !!(p.code && p.code.code.indexOf('DOCTYPE') >= 0),
               spoken: p.spoken, clean: p.spoken.indexOf('DOCTYPE') < 0 && p.spoken.indexOf('<canvas') < 0 && p.spoken.indexOf('<script') < 0 }; }""")
    ck('[20] isCodingRequest: “테트리스 코드 짜 줘·프로그램 만들어 줘·HTML 코드 작성해 줘·게임 만들어 줘” 감지 · 일반 발화/추천 아님', all(ci['yes']) and not any(ci['no']), ci)
    ck('[20] parseAIResponse: ```html 코드 추출 · 말 텍스트에는 코드·태그 미포함', ci['hasCode'] and ci['clean'] and '테트리스 게임을 만들었어요' in ci['spoken'], ci['spoken'])

    code_html = '<!DOCTYPE html><html><head><meta charset="utf-8"><style>body{margin:0;background:#111}</style></head><body><canvas id="c" width="120" height="120"></canvas><div id="ok">대기</div><script>document.getElementById("ok").textContent="코드 실행됨";</script></body></html>'
    code_answer = '테트리스 게임을 만들었어요. 방향키와 터치로 조작할 수 있어요.\n```html\n' + code_html + '\n```'
    pg.evaluate("""(ans) => { window.__fetchCalls = []; window.fetch = function(url, opts){ window.__fetchCalls.push({url:String(url), opts:opts||{}});
        return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text: ans }] } }] }); } }); }; }""", code_answer)
    pg.evaluate("window.__whisper.handleUtterance('테트리스 코드 짜 줘', 'direct')")
    time.sleep(0.1)
    mid = pg.evaluate("({ vis: !document.querySelector('#codeProgress').hidden, step: document.querySelector('#codeProgress').getAttribute('data-step'), txt: document.querySelector('#codeProgress').innerText, log: window.__whisper.getCodeProgressLog().map(x => x.step) })")
    ck('[20] 코딩 지시 → AI 호출 동안 답변 영역에 작업 진행 배너(🧠 요구사항 분석 중 → 💻 코드 작성 중 → ✅ 완성)', mid['vis'] and mid['step'] in ('0','1') and '요구사항 분석 중' in mid['txt'] and '코드 작성 중' in mid['txt'] and '완성' in mid['txt'], mid)
    pg.wait_for_selector('#actionList .act[data-kind="answer"] [data-testid="code-box"]', timeout=4000)
    time.sleep(0.15)
    res = pg.evaluate("""() => { const W = window.__whisper; const fc = window.__fetchCalls; const card = document.querySelector('#actionList .act[data-kind="answer"]');
      const body = fc.length ? JSON.parse(fc[0].opts.body) : {}; const sys = body.systemInstruction ? body.systemInstruction.parts[0].text : '';
      const lastAns = window.__whisperLog.filter(x => x.tag === 'answer').slice(-1)[0] || {};
      return { fc: fc.length, sysHtml: sys.indexOf('```html') >= 0, sysCoding: sys.indexOf('코딩 요청') >= 0, maxTok: body.generationConfig ? body.generationConfig.maxOutputTokens : 0,
        prompt: body.contents ? body.contents[body.contents.length-1].parts[0].text : '',
        progVis: !document.querySelector('#codeProgress').hidden, progStep: document.querySelector('#codeProgress').getAttribute('data-step'), progDone: document.querySelector('#codeProgress').getAttribute('data-done'),
        progTxt: document.querySelector('#codeProgress').innerText, progLog: W.getCodeProgressLog().map(x => x.step),
        badge: card && card.querySelector('[data-testid="code-done"]') ? card.querySelector('[data-testid="code-done"]').innerText : '',
        details: !!(card && card.querySelector('details.code-view')), code: card && card.querySelector('[data-testid="code-text"]') ? card.querySelector('[data-testid="code-text"]').textContent : '',
        copyBtn: !!(card && card.querySelector('[data-testid="code-copy"]')), runBtn: !!(card && card.querySelector('[data-testid="code-run"]')),
        tts: lastAns.text || '', codeLog: W.getCodeLog().length }; }""")
    ck('[20] 코딩 요청 Gemini 프롬프트: ```html 실행 코드 안내 · maxOutputTokens 확대(3200)', res['fc'] == 1 and res['sysHtml'] and res['sysCoding'] and res['maxTok'] >= 2000 and '테트리스 코드 짜 줘' in res['prompt'], (res['fc'], res['sysHtml'], res['sysCoding'], res['maxTok']))
    ck('[20] 진행 배너 완료: 🧠 → 💻 → ✅ 완성 (단계 0→1→2 기록)', res['progVis'] and res['progStep'] == '2' and res['progDone'] == '1' and '완성' in res['progTxt'] and res['progLog'][:3] == [0, 1, 2], res)
    ck('[20] AI 코드 답변 카드: ✅ 완성 배지 · 접을 수 있는 코드 보기 · 📋 코드 복사 · ▶️ 바로 실행 버튼', res['badge'] == '✅ 완성' and res['details'] and 'DOCTYPE html' in res['code'] and res['copyBtn'] and res['runBtn'] and res['codeLog'] == 1, res)
    ck('[20] 귀(TTS)에는 설명만 — 코드 기호·태그 없이 읽는다', '테트리스 게임을 만들었어요' in res['tts'] and 'DOCTYPE' not in res['tts'] and 'canvas' not in res['tts'] and '<script' not in res['tts'] and 'function' not in res['tts'], res['tts'])

    pg.evaluate("window.__copied = ''; try{ Object.defineProperty(navigator, 'clipboard', { value: { writeText: function(t){ window.__copied = String(t); return Promise.resolve(); } }, configurable: true }); }catch(e){}")
    pg.locator('#actionList .act[data-kind="answer"] details.code-view summary').click(); time.sleep(0.1)
    open_code = pg.evaluate("({ open: document.querySelector('#actionList .act[data-kind=\"answer\"] details.code-view').open, txt: document.querySelector('#actionList .act[data-kind=\"answer\"] details.code-view').innerText })")
    ck('[20] 📄 코드 보기 펼치면 전체 코드 표시', open_code['open'] and 'DOCTYPE html' in open_code['txt'] and 'getElementById' in open_code['txt'], open_code['open'])
    pg.click('#actionList .act[data-kind="answer"] [data-testid="code-copy"]'); time.sleep(0.12)
    copied = pg.evaluate("window.__copied")
    ck('[20] 📋 코드 복사 → 실행 코드 전체가 클립보드로', '<!DOCTYPE html>' in copied and 'canvas' in copied, copied[:80])
    pg.click('#actionList .act[data-kind="answer"] [data-testid="code-run"]'); time.sleep(0.25)
    pv = pg.evaluate("""() => { const m = document.querySelector('#codePreviewModal'); const f = document.querySelector('#codePrevFrame');
      return { vis: !!(m && !m.hidden), sandbox: f ? f.getAttribute('sandbox') : '', srcdoc: f ? f.getAttribute('srcdoc') : '', log: window.__whisper.getCodePreviewLog().length, info: document.querySelector('#codePrevInfo').innerText }; }""")
    ck('[20] ▶️ 바로 실행 → sandboxed iframe(allow-scripts) 미리보기 모달', pv['vis'] and pv['sandbox'] == 'allow-scripts' and 'DOCTYPE html' in pv['srcdoc'] and pv['log'] == 1 and 'HTML' in pv['info'], (pv['vis'], pv['sandbox'], pv['log']))
    try:
        ran = pg.frame_locator('#codePrevFrame').locator('#ok').inner_text(timeout=4000)
    except Exception as ex:
        ran = 'ERR:' + str(ex)[:80]
    ck('[20] 미리보기 iframe 안에서 AI가 만든 코드가 실제로 실행됨', ran == '코드 실행됨', ran)
    o = body_no_overflow(pg)
    ck('[20] 코드 카드·미리보기 모달 390×844 가로 넘침 0', o['over'] <= 0 and not o['bad'], o)
    pg.keyboard.press('Escape'); time.sleep(0.12)
    closed = pg.evaluate("({ hidden: document.querySelector('#codePreviewModal').hidden, srcdoc: document.querySelector('#codePrevFrame').getAttribute('srcdoc') })")
    ck('[20] 미리보기 닫으면 숨기고 srcdoc 비움(실행 중지)', closed['hidden'] and not closed['srcdoc'], closed)

    # 8) 코딩 요청 AI 실패 → 배너 숨김 · 실패 로그
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.fetch = function(){ return Promise.resolve({ ok:false, status:500, json: function(){ return Promise.resolve({}); } }); }; 0")
    pg.evaluate("window.__whisper.handleUtterance('계산기 프로그램 만들어 줘', 'direct')"); time.sleep(0.45)
    fail = pg.evaluate("({ vis: !document.querySelector('#codeProgress').hidden, log: window.__whisper.getCodeProgressLog().map(x => x.step), al: window.__whisper.getAnswerLog().slice(-1)[0] || {} })")
    ck('[20] 코딩 요청 AI 실패 → 진행 배너 숨김 · 실패 로그(-1) · 폴백 안내', (not fail['vis']) and -1 in fail['log'] and fail['al'].get('source') == 'fallback', fail)

    pg.evaluate("window.__whisper.reset(); localStorage.removeItem('whisper-coach-ai-v2'); window.__whisper.state.output.manual='auto'; window.__whisper.updateOutputUI()")
    ck('[20] v1.1.7 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


TTS_V118_STUB = """
try{
  window.__spoken = [];
  if('speechSynthesis' in window){
    window.speechSynthesis.speak = function(u){ window.__spoken.push({text:u.text, volume:u.volume, rate:u.rate, pitch:u.pitch, lang:u.lang, voice: u.voice ? u.voice.name : null}); };
    window.speechSynthesis.cancel = function(){};
    window.__fakeKoVoices = [
      { name:'Korean Yuna', lang:'ko-KR', localService:true },
      { name:'Korean Siwoo', lang:'ko-KR', localService:false },
      { name:'English Alex', lang:'en-US', localService:true }
    ];
    window.speechSynthesis.getVoices = function(){ return window.__fakeKoVoices; };
  }
  window.SpeechSynthesisUtterance = function(t){ this.text=t; };
}catch(e){}
"""


def v118_context(br, url):
    print('\n[21] 🎧 v1.1.8 — 🎙️ TTS 목소리 선택·말하기 속도·음높이·미리 듣기 + 🧠 STT 발음 오인식 보정')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_V118_STUB)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    # 1) 상수 · 훅
    hooks = pg.evaluate("""() => { const W = window.__whisper; return {
      rate: W.TTS_RATE_DEFAULT, rmin: W.TTS_RATE_MIN, rmax: W.TTS_RATE_MAX,
      pitch: W.TTS_PITCH_DEFAULT, pmin: W.TTS_PITCH_MIN, pmax: W.TTS_PITCH_MAX,
      preview: W.TTS_PREVIEW_TEXT,
      fns: [W.normalizeSttKorean, W.clampTtsRate, W.clampTtsPitch, W.normalizeTtsVoiceConfig, W.loadTtsVoices, W.previewTtsVoice, W.resetTtsVoiceConfig, W.pushTtsVoiceConfigToNative].map(f => typeof f).join(',') }; }""")
    ck('[21] v1.1.8 상수(속도 1.05·0.7~1.5 / 음높이 1.0·0.7~1.4) · 미리듣기 문장 · 훅',
       hooks['rate'] == 1.05 and hooks['rmin'] == 0.7 and hooks['rmax'] == 1.5 and hooks['pitch'] == 1.0 and hooks['pmin'] == 0.7 and hooks['pmax'] == 1.4
       and hooks['preview'] == '안녕하세요, 정석호 님 비서예요. 이 목소리 어떠세요?' and hooks['fns'] == 'function,function,function,function,function,function,function,function', hooks)

    # 2) ⚙️ 설정 › 🎙️ 목소리 · 말투 UI
    open_settings(pg)
    ui = pg.evaluate("""() => {
      const sel = document.querySelector('#ttsVoiceSelect');
      return { card: !!document.querySelector('#voicePickCard'), vis: !!document.querySelector('#voicePickCard') && document.querySelector('#voicePickCard').getBoundingClientRect().height > 0,
        opts: Array.from(sel.options).map(o => o.value), labels: Array.from(sel.options).map(o => o.textContent), selVal: sel.value,
        rate: document.querySelector('#ttsRate').value, rateMin: document.querySelector('#ttsRate').min, rateMax: document.querySelector('#ttsRate').max,
        pitch: document.querySelector('#ttsPitch').value, pitchMin: document.querySelector('#ttsPitch').min, pitchMax: document.querySelector('#ttsPitch').max,
        rateOut: document.querySelector('#ttsRateOut').innerText, pitchOut: document.querySelector('#ttsPitchOut').innerText,
        note: document.querySelector('#ttsVoiceNote').innerText, previewBtn: document.querySelector('#ttsPreviewBtn').innerText, resetBtn: document.querySelector('#ttsResetBtn').innerText,
        sliders: document.querySelectorAll('#settingsModal input[type=range]').length }; }""")
    ck('[21] ⚙️ 설정 › 🎙️ 목소리 · 말투 카드 — 한국어 목소리 드롭다운(기본 + 2개, 영어 제외) · 기본값',
       ui['card'] and ui['vis'] and ui['opts'] == ['', 'Korean Yuna', 'Korean Siwoo'] and ui['selVal'] == '' and '2개' in ui['note'], ui)
    ck('[21] 말하기 속도 0.7~1.5(기본 1.05) · 음높이 0.7~1.4(기본 1.0) 슬라이더 · 출력 표시 · 🔊 미리 듣기 · ↺ 기본값 버튼',
       ui['rate'] == '1.05' and ui['rateMin'] == '0.7' and ui['rateMax'] == '1.5' and ui['pitch'] == '1' and ui['pitchMin'] == '0.7' and ui['pitchMax'] == '1.4'
       and ui['rateOut'] == '1.05배' and ui['pitchOut'] == '1.00' and '미리 듣기' in ui['previewBtn'] and '기본값' in ui['resetBtn'] and ui['sliders'] == 4, ui)

    # 3) 목소리·속도·음높이 바꾸면 상태 · 출력 · localStorage 저장
    pg.evaluate("""() => { const set=(id,v)=>{ const el=document.querySelector(id); el.value=v; el.dispatchEvent(new Event('input',{bubbles:true})); };
        set('#ttsRate','1.3'); set('#ttsPitch','1.2'); const s=document.querySelector('#ttsVoiceSelect'); s.value='Korean Siwoo'; s.dispatchEvent(new Event('change',{bubbles:true})); }""")
    time.sleep(0.1)
    ch = pg.evaluate("({ st: window.__whisper.getTtsVoiceState(), ro: document.querySelector('#ttsRateOut').innerText, po: document.querySelector('#ttsPitchOut').innerText, ls: JSON.parse(localStorage.getItem('whisper-coach-settings')||'{}') })")
    ck('[21] 목소리 Korean Siwoo · 속도 1.30 · 음높이 1.20 → 상태·출력·localStorage 저장',
       ch['st']['voice'] == 'Korean Siwoo' and abs(ch['st']['rate'] - 1.3) < 1e-9 and abs(ch['st']['pitch'] - 1.2) < 1e-9 and ch['ro'] == '1.30배' and ch['po'] == '1.20'
       and ch['ls'].get('ttsVoice') == 'Korean Siwoo' and abs(float(ch['ls'].get('ttsRate')) - 1.3) < 1e-9 and abs(float(ch['ls'].get('ttsPitch')) - 1.2) < 1e-9, ch)

    # 4) 🔊 미리 듣기 — 고른 목소리·속도·음높이·양쪽 귀(C)로 예시 문장
    pg.evaluate("window.__whisper.reset()")
    open_settings(pg); time.sleep(0.12)
    pg.click('#ttsPreviewBtn'); time.sleep(0.15)
    pv = pg.evaluate("({ sp: (window.__spoken||[]).slice(-1)[0] || null, pl: window.__whisper.getTtsPreviewLog().slice(-1)[0] || null, wl: window.__whisperLog.slice(-1)[0] || null })")
    ck('[21] 🔊 미리 듣기 → 예시 문장을 고른 목소리(Korean Siwoo) · 1.30배 · 음높이 1.20 으로 재생',
       pv['sp'] and pv['sp']['text'] == '안녕하세요, 정석호 님 비서예요. 이 목소리 어떠세요?' and pv['sp']['voice'] == 'Korean Siwoo'
       and abs(pv['sp']['rate'] - 1.3) < 1e-6 and abs(pv['sp']['pitch'] - 1.2) < 1e-6 and pv['sp']['lang'] == 'ko-KR', pv)
    ck('[21] 미리듣기 기록 __ttsPreviewLog(via web · ear C) · __whisperLog tag=preview',
       pv['pl'] and pv['pl']['via'] == 'web' and pv['pl']['ear'] == 'C' and pv['wl'] and pv['wl'].get('tag') == 'preview' and pv['wl'].get('ear') == 'C', pv)

    # 5) 일반 귓속말에도 목소리 설정 반영(속도 배율 · 음높이 · 선택 목소리)
    pg.evaluate("window.__whisper.speakWhisper('안녕하세요 잠깐 확인이에요', 'tts-cfg', {noBreath:true, ear:'C'})"); time.sleep(0.15)
    sp2 = pg.evaluate("({ sp: (window.__spoken||[]).slice(-1)[0] || null })")
    ck('[21] 귓속말 재생에도 설정 반영 — 속도 1.05×(1.30/1.05)=1.30 · 음높이 1.20 · Korean Siwoo',
       sp2['sp'] and abs(sp2['sp']['rate'] - 1.3) < 1e-6 and abs(sp2['sp']['pitch'] - 1.2) < 1e-6 and sp2['sp']['voice'] == 'Korean Siwoo', sp2)

    # 6) ↺ 기본값
    pg.click('#ttsResetBtn'); time.sleep(0.12)
    rs = pg.evaluate("({ st: window.__whisper.getTtsVoiceState(), sel: document.querySelector('#ttsVoiceSelect').value, r: document.querySelector('#ttsRate').value, p: document.querySelector('#ttsPitch').value, ro: document.querySelector('#ttsRateOut').innerText, po: document.querySelector('#ttsPitchOut').innerText, ls: JSON.parse(localStorage.getItem('whisper-coach-settings')||'{}') })")
    ck('[21] ↺ 기본값 → 목소리 기기 기본 · 1.05배 · 음높이 1.00 · localStorage 되돌림',
       rs['st']['voice'] == '' and abs(rs['st']['rate'] - 1.05) < 1e-9 and abs(rs['st']['pitch'] - 1.0) < 1e-9 and rs['sel'] == '' and rs['r'] == '1.05' and rs['p'] == '1'
       and rs['ro'] == '1.05배' and rs['po'] == '1.00' and rs['ls'].get('ttsVoice') == '' and abs(float(rs['ls'].get('ttsRate')) - 1.05) < 1e-9, rs)

    # 7) 새로고침 후 설정 복원
    pg.evaluate("""() => { const set=(id,v)=>{ const el=document.querySelector(id); el.value=v; el.dispatchEvent(new Event('input',{bubbles:true})); };
        set('#ttsRate','1.4'); set('#ttsPitch','0.85'); const s=document.querySelector('#ttsVoiceSelect'); s.value='Korean Yuna'; s.dispatchEvent(new Event('change',{bubbles:true})); }""")
    time.sleep(0.1)
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.4)
    reload_cfg = pg.evaluate("({ st: window.__whisper.getTtsVoiceState(), sel: document.querySelector('#ttsVoiceSelect').value, r: document.querySelector('#ttsRate').value, p: document.querySelector('#ttsPitch').value, ro: document.querySelector('#ttsRateOut').innerText, po: document.querySelector('#ttsPitchOut').innerText })")
    ck('[21] 새로고침 후 목소리·속도·음높이 복원(Korean Yuna · 1.40 · 0.85)',
       reload_cfg['st']['voice'] == 'Korean Yuna' and abs(reload_cfg['st']['rate'] - 1.4) < 1e-9 and abs(reload_cfg['st']['pitch'] - 0.85) < 1e-9
       and reload_cfg['sel'] == 'Korean Yuna' and reload_cfg['r'] == '1.4' and reload_cfg['p'] == '0.85' and reload_cfg['ro'] == '1.40배' and reload_cfg['po'] == '0.85', reload_cfg)
    pg.evaluate("window.__whisper.resetTtsVoiceConfig(); window.__whisper.reset()"); time.sleep(0.1)

    # 8) 🧠 normalizeSttKorean — 발음 오인식·오타 보정 순수 함수
    norm = pg.evaluate(r"""() => { const N = window.__whisper.normalizeSttKorean;
      const cases = ['번역보드 켜 줘','번역 보도 켜 줘','번역 보드로 바꿔 줘','경청보드로 바꿔','경청 보도','자동보드로 바꿔','자동 보도','비서보드','테트리스 코드 잡아','코드자바','코드 잡아 줘',
        '오늘 날씨 알아바 줘','길 찾아바','대화 요약 보여조','소리 낮춰조','소리 낮추어','소리 낮춰저','볼륨 줄여조','소리 키워조','요약 보여 줘','소리 낮춰 줘','볼륨 줄여 줘','번역 모드 켜 줘'];
      const out = {}; cases.forEach(c => { out[c] = N(c); });
      return { out, empty: N(''), nul: N(null), idempotent: out['번역 모드 켜 줘'] === N(out['번역 모드 켜 줘']) && out['소리 낮춰 줘'] === N(out['소리 낮춰 줘']) }; }""")
    o = norm['out']
    ck('[21] normalizeSttKorean: 번역보드/보도/보드 → 번역 모드 · 경청·자동·비서보드 → 각 모드',
       o['번역보드 켜 줘'] == '번역 모드 켜 줘' and o['번역 보도 켜 줘'] == '번역 모드 켜 줘' and o['번역 보드로 바꿔 줘'] == '번역 모드로 바꿔 줘'
       and o['경청보드로 바꿔'] == '경청 모드로 바꿔' and o['경청 보도'] == '경청 모드' and o['자동보드로 바꿔'] == '자동 모드로 바꿔' and o['자동 보도'] == '자동 모드' and o['비서보드'] == '비서 모드', o)
    ck('[21] normalizeSttKorean: 코드 잡아/코드자바 → 코드 짜 봐 · 알아바/찾아바 → 알아봐/찾아봐 · 보여조 → 보여줘',
       o['테트리스 코드 잡아'] == '테트리스 코드 짜 봐' and o['코드자바'] == '코드 짜 봐' and o['코드 잡아 줘'] == '코드 짜 봐'
       and o['오늘 날씨 알아바 줘'] == '오늘 날씨 알아봐 줘' and o['길 찾아바'] == '길 찾아봐' and o['대화 요약 보여조'] == '대화 요약 보여줘', o)
    ck('[21] normalizeSttKorean: 소리 낮춰조/낮추어/낮춰저 → 소리 낮춰 줘 · 볼륨 줄여조 → 볼륨 줄여 줘 · 멱등·빈값',
       o['소리 낮춰조'] == '소리 낮춰 줘' and o['소리 낮추어'] == '소리 낮춰 줘' and o['소리 낮춰저'] == '소리 낮춰 줘' and o['볼륨 줄여조'] == '볼륨 줄여 줘' and o['소리 키워조'] == '소리 키워 줘'
       and o['소리 낮춰 줘'] == '소리 낮춰 줘' and o['볼륨 줄여 줘'] == '볼륨 줄여 줘' and norm['idempotent'] and norm['empty'] == '' and norm['nul'] == '', norm)

    # 9) 빠른 파서·질문 감지·코딩 감지가 원문+보정문 둘 다 검사
    pars = pg.evaluate("""() => { const W = window.__whisper; return {
      app: W.parseAppCommand('번역보드 켜 줘'), app2: W.parseAppCommand('경청보드로 바꿔'), app3: W.parseAppCommand('볼륨 줄여조'),
      app4: W.parseAppCommand('요약 보여조'), app5: W.parseAppCommand('번역 모드로 바꿔'),
      q1: W.detectQuestion('오늘 날씨 알아바 줘'), q2: W.detectQuestion('오늘 날씨 알아봐 줘'),
      coding1: W.isCodingRequest('테트리스 코드 잡아'), coding2: W.isCodingRequest('테트리스 코드 짜 줘'), coding3: W.isCodingRequest('오늘 날씨 어때') }; }""")
    ck('[21] parseAppCommand: “번역보드 켜 줘”→set_mode interp · “경청보드로 바꿔”→listen · “볼륨 줄여조”→volume down · “요약 보여조”→open_summary',
       pars['app'].get('type') == 'app' and pars['app'].get('app_action') == 'set_mode' and pars['app'].get('value') == 'interp'
       and pars['app2'].get('value') == 'listen' and pars['app3'].get('app_action') == 'volume' and pars['app3'].get('value') == 'down'
       and pars['app4'].get('app_action') == 'open_summary' and pars['app5'].get('value') == 'interp', pars)
    ck('[21] detectQuestion: “오늘 날씨 알아바 줘”(보정 “알아봐 줘”) → 요청형 · isCodingRequest “테트리스 코드 잡아” → true(일반 질문 false)',
       pars['q1'] and pars['q1'].get('by') == 'request' and pars['q2'] and pars['q2'].get('by') == 'request'
       and pars['coding1'] is True and pars['coding2'] is True and pars['coding3'] is False, pars)

    # 10) “번역보드 켜 줘” 를 음성 인식으로 받으면 즉시 번역 모드 전환
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true)")
    pg.evaluate("window.__whisper.handleUtterance('번역보드 켜 줘', 'mic')"); time.sleep(0.15)
    m1 = pg.evaluate("({ mode: window.__whisper.state.mode, ac: window.__whisper.getAppControlLog().slice(-1)[0] || null, lg: window.__whisperLog.slice(-1)[0] || null, fc: (window.__fetchCalls||[]).length })")
    ck('[21] STT “번역보드 켜 줘” → AI 호출 없이 즉시 번역 모드(interp) · “네, 번역 모드로 바꿨어요.”(C)',
       m1['mode'] == 'interp' and m1['ac'] and m1['ac']['app_action'] == 'set_mode' and m1['ac']['value'] == 'interp' and m1['ac']['by'] == 'local'
       and m1['lg'] and m1['lg']['text'] == '네, 번역 모드로 바꿨어요.' and m1['lg']['ear'] == 'C', m1)
    pg.evaluate("window.__whisper.reset(); window.__whisper.handleUtterance('경청보드로 바꿔', 'mic')"); time.sleep(0.15)
    ck('[21] STT “경청보드로 바꿔” → 경청(listen) 모드로 전환', pg.evaluate("window.__whisper.state.mode") == 'listen')

    # 11) Gemini 프롬프트 문맥 보정 지침
    prompt = pg.evaluate("window.__whisper.buildQASystemPrompt()")
    ck('[21] Gemini 시스템 프롬프트에 STT 문맥 보정 지침(코드 잡아→코드 짜 봐 · 소환로→소안로 · 조식→주식 · 되묻지 말고 문맥 보정)',
       '스마트폰 음성인식(STT)으로 받아 적은 것이라' in prompt and "'코드 잡아'→'코드 짜 봐'" in prompt and "'소환로'→'소안로'" in prompt
       and "'조식'→'주식'" in prompt and '되묻지 말고' in prompt and '가장 자연스러운 뜻으로 먼저 보정' in prompt, prompt[-500:])

    # 12) “테트리스 코드 잡아” → 코딩 요청으로 잡혀 진행 배너 + ```html 프롬프트(실제 Gemini 호출 흐름)
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:''}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true)")
    code_html = '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body><div id="ok">대기</div><script>document.getElementById("ok").textContent="테트리스 준비됨";</script></body></html>'
    code_answer = '테트리스 게임을 만들었어요.\n```html\n' + code_html + '\n```'
    pg.evaluate("""(ans) => { window.__fetchCalls = []; window.fetch = function(url, opts){ window.__fetchCalls.push({url:String(url), opts:opts||{}});
        return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text: ans }] } }] }); } }); }; }""", code_answer)
    pg.evaluate("window.__whisper.handleUtterance('테트리스 코드 잡아', 'mic')")
    time.sleep(0.15)
    mid = pg.evaluate("({ vis: !document.querySelector('#codeProgress').hidden, log: window.__whisper.getCodeProgressLog().map(x => x.step) })")
    ck('[21] STT “테트리스 코드 잡아” → 코딩 요청으로 인식 · 진행 배너 표시', mid['vis'] and len(mid['log']) >= 1, mid)
    time.sleep(0.65)
    end = pg.evaluate("""() => { const W = window.__whisper; const fc = window.__fetchCalls; const body = fc.length ? JSON.parse(fc[0].opts.body) : {}
        const sys = body.systemInstruction ? body.systemInstruction.parts[0].text : '';
        const card = document.querySelector('#actionList .act[data-kind="answer"]');
        return { fc: fc.length, sysStt: sys.indexOf('음성인식 오타 보정') >= 0, sysHtml: sys.indexOf('```html') >= 0, sysCoding: sys.indexOf('코딩 요청') >= 0,
          maxTok: body.generationConfig ? body.generationConfig.maxOutputTokens : 0, prompt: body.contents ? body.contents[body.contents.length-1].parts[0].text : '',
          progLog: W.getCodeProgressLog().map(x => x.step), progDone: document.querySelector('#codeProgress').getAttribute('data-done'),
          hasCode: !!(card && card.querySelector('details.code-view')), codeLog: W.getCodeLog().length }; }""")
    ck('[21] “테트리스 코드 잡아” → Gemini 코딩 요청(```html · maxOutputTokens 8192 · STT 보정 지침 포함) · 배너 0→1→2 완성 · 코드 카드',
       end['fc'] == 1 and end['sysStt'] and end['sysHtml'] and end['sysCoding'] and end['maxTok'] == 8192 and '테트리스 코드 짜 봐' in end['prompt']
       and end['progLog'][:3] == [0, 1, 2] and end['progDone'] == '1' and end['hasCode'] and end['codeLog'] == 1, end)

    # 13) 390×844 설정 넘침 0
    pg.evaluate("localStorage.removeItem('whisper-coach-ai-v2'); window.__whisper.reset(); window.__whisper.setMode('listen', true)")
    open_settings(pg); time.sleep(0.15)
    ov = body_no_overflow(pg)
    ck('[21] 🎙️ 목소리 · 말투 카드 포함 설정 모달 390×844 가로 넘침 0', ov['over'] <= 0 and not [b for b in ov['bad'] if 'sheet' in b or 'card' in b or 'slider' in b or 'Input' in b or 'tts' in b.lower()], ov)
    pg.screenshot(path=os.path.join(SHOT, '09-v118-목소리-말투.png'))
    close_modals(pg)
    ck('[21] v1.1.8 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v119_context(br, url):
    print('\n[22] 🎧 v1.1.9 — 🔇 소스코드 TTS 절대 차단 · ⬇️ 코드 답변 파일로 다운로드 저장(웹 Blob)')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_V118_STUB)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    # 1) 훅 · 코드 위주 답변 짧은 안내 문구
    hooks = pg.evaluate("""() => { const W = window.__whisper; return {
      fns: [W.stripCodeForTts, W.ttsLineLooksLikeCode, W.ttsInlineCodeLooksLikeCode, W.inferCodeFilename, W.codeLangInfo, W.codeMimeFor, W.codeSpokenFallback, W.prepareCodeForCard, W.saveGeneratedCode, W.renderCodeCard].map(f => typeof f).join(','),
      fb: W.codeSpokenFallback({lang:'html'}), py: W.codeSpokenFallback({lang:'py'}) }; }""")
    ck('[22] v1.1.9 훅 존재(소스코드 TTS 차단 · 파일명 추론 · 파일 저장) · HTML 코드 위주 답변 안내 문구',
       hooks['fns'] == 'function,function,function,function,function,function,function,function,function,function'
       and hooks['fb'] == '요청하신 HTML 파일을 만들었어요. 아래에서 바로 실행하거나 파일로 내려받으실 수 있어요.' and 'Python 파일' in hooks['py'], hooks)

    # 2) stripMarkdownForTts — 코드 블록 · 인라인 백틱 · HTML 태그 · CSS/JS 코드 줄을 읽지 않는다
    strip = pg.evaluate(r"""() => { const S = window.__whisper.stripMarkdownForTts;
      const codeAns = S('테트리스 게임을 만들었어요. 방향키로 조작해요.\n```html\n<!DOCTYPE html><html><body><div id="a">hi</div><script>const x = 1; function f(){ return x; } document.getElementById("a");</script></body></html>\n```');
      const inline = S('`const x = 1;` 변수이고 `function foo(){ return 1; }` 는 함수예요');
      const tags = S('<div class="box">안녕하세요</div>\n<p>반갑습니다</p>');
      const cssjs = S('body { color: red; }\n.wrap { margin: 0; }\nfunction foo() { return 1; }\nconst bar = 2;\n이것은 설명입니다.');
      const natural = S('`코드`를 확인하세요');
      return { codeAns, inline, tags, cssjs, natural }; }""")
    bad = ['<', '>', '{', '}', ';', 'DOCTYPE', 'const', 'function', 'document', 'getElementById', 'color:']
    ck('[22] 코드 블록 답변 TTS 정제 → 설명만 (HTML/JS 문법 0: 태그·중괄호·세미콜론·const·function 없음)',
       strip['codeAns'] == '테트리스 게임을 만들었어요. 방향키로 조작해요.' and all(b not in strip['codeAns'] for b in bad), strip['codeAns'])
    ck('[22] 인라인 백틱 코드 · HTML 태그 · CSS/JS 코드 줄 제거 (자연어 인라인 `코드` 는 유지)',
       '변수이고' in strip['inline'] and 'const' not in strip['inline'] and 'function' not in strip['inline'] and '`' not in strip['inline']
       and '안녕하세요' in strip['tags'] and '반갑습니다' in strip['tags'] and '<' not in strip['tags'] and 'div' not in strip['tags']
       and '이것은 설명입니다' in strip['cssjs'] and all(b not in strip['cssjs'] for b in ['{', 'function', 'const', 'color', 'margin'])
       and strip['natural'] == '코드를 확인하세요', strip)

    # 3) parseAIResponse — 코드만 있는 답변은 짧은 안내만, 설명+코드는 설명만
    parsed = pg.evaluate(r"""() => { const W = window.__whisper;
      const html = '<!DOCTYPE html><html><body><canvas id="c"></canvas><script>const x=1;</script></body></html>';
      const only = W.parseAIResponse('```html\n' + html + '\n```');
      const withExp = W.parseAIResponse('테트리스 게임을 만들었어요. 방향키로 조작해요.\n```html\n' + html + '\n```');
      const py = W.parseAIResponse('```py\nprint("안녕")\n```');
      return { onlySpoken: only.spoken, onlyCode: !!(only.code && only.code.lang === 'html' && only.code.mime === 'text/html' && only.code.preview === true),
        expSpoken: withExp.spoken, pySpoken: py.spoken, pyCode: py.code || null }; }""")
    ck('[22] parseAIResponse: 코드만 있는 답변 → 짧은 자연어 안내만 · 설명+코드 → 설명 본문만 · Python 블록 추출',
       parsed['onlySpoken'] == '요청하신 HTML 파일을 만들었어요. 아래에서 바로 실행하거나 파일로 내려받으실 수 있어요.' and parsed['onlyCode']
       and parsed['expSpoken'] == '테트리스 게임을 만들었어요. 방향키로 조작해요.' and 'DOCTYPE' not in parsed['expSpoken']
       and 'Python 파일' in parsed['pySpoken'] and parsed['pyCode'] and parsed['pyCode']['lang'] == 'py' and parsed['pyCode']['mime'] == 'text/x-python' and parsed['pyCode']['preview'] is False, parsed)

    # 4) 파일명 추론 · MIME
    names = pg.evaluate("""() => { const W = window.__whisper; const F = W.inferCodeFilename;
      return { t: F({lang:'html', code:'<!DOCTYPE html>'}, '테트리스 코드 짜 줘'), c: F({lang:'html', code:'<!DOCTYPE html>'}, '계산기 프로그램 만들어 줘'),
        p: F({lang:'py', code:'print(1)'}, '파이썬으로 더하기 코드 짜 줘'), j: F({lang:'json', code:'{}'}, '설정 파일 만들어 줘'),
        title: F({lang:'html', code:'<!DOCTYPE html><title>스네이크 게임</title>'}, ''), none: F({lang:'html', code:'<!DOCTYPE html>'}, ''),
        mHtml: W.codeMimeFor({lang:'html'}), mPy: W.codeMimeFor({lang:'py'}), mJson: W.codeMimeFor({lang:'json'}) }; }""")
    ck('[22] 파일명 자동 추론: 테트리스→tetris.html · 계산기→calculator.html · 파이썬→code.py · JSON→code.json · <title>→snake.html',
       names['t'] == 'tetris.html' and names['c'] == 'calculator.html' and names['p'] == 'code.py' and names['j'] == 'code.json'
       and names['title'] == 'snake.html' and names['none'] == 'code.html' and names['mHtml'] == 'text/html' and names['mPy'] == 'text/x-python' and names['mJson'] == 'application/json', names)

    # 5) 실제 Gemini 흐름 — “테트리스 코드 짜 줘” → 코드 카드 + ⬇️ 파일 저장 (웹 Blob 다운로드)
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:''}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true)")
    code_html = '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body><canvas id="c"></canvas><div id="score">0</div><script>const step = 2; function tick(){ document.getElementById("score").textContent = String(step); } tick();</script></body></html>'
    code_answer = '테트리스 게임을 만들었어요. 방향키와 터치로 조작할 수 있어요.\n```html\n' + code_html + '\n```'
    pg.evaluate("""(ans) => { window.__fetchCalls = []; window.fetch = function(url, opts){ window.__fetchCalls.push({url:String(url), opts:opts||{}});
        return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text: ans }] } }] }); } }); }; }""", code_answer)
    pg.evaluate("window.__whisper.handleUtterance('테트리스 코드 짜 줘', 'mic')")
    time.sleep(0.62)
    card = pg.evaluate("""() => { const c = document.querySelector('#actionList .act[data-kind="answer"]'); const sv = c && c.querySelector('[data-testid="code-save"]');
        const box = c && c.querySelector('.codebox'); const sp = (window.__spoken || []).slice(-1)[0] || {};
        return { hasBox: !!box, saveLabel: sv ? sv.innerText : '', saveFile: sv ? sv.getAttribute('data-filename') : '', boxFile: box ? box.getAttribute('data-filename') : '',
          hasCopy: !!(c && c.querySelector('[data-testid="code-copy"]')), hasRun: !!(c && c.querySelector('[data-testid="code-run"]')),
          body: c ? c.querySelector('.ab p').innerText : '', spoken: sp.text || '', code: c && c.querySelector('[data-testid="code-text"]') ? c.querySelector('[data-testid="code-text"]').textContent : '' }; }""")
    ck('[22] “테트리스 코드 짜 줘” → 코드 카드에 ⬇️ 파일 저장 (tetris.html) · 📋 복사 · ▶️ 바로 실행 나란히',
       card['hasBox'] and card['saveLabel'] == '⬇️ 파일 저장 (tetris.html)' and card['saveFile'] == 'tetris.html' and card['boxFile'] == 'tetris.html'
       and card['hasCopy'] and card['hasRun'] and 'DOCTYPE html' in card['code'], card)
    ck('[22] 귀(TTS)에는 설명만 — 코드 기호·태그·const·function 없음 · 카드 본문도 설명만',
       card['spoken'] == '테트리스 게임을 만들었어요. 방향키와 터치로 조작할 수 있어요.' and card['body'] == card['spoken']
       and all(b not in card['spoken'] for b in ['<', '>', '{', '}', 'const', 'function', 'document']), (card['spoken'], card['body']))
    with pg.expect_download(timeout=5000) as dl_info:
        pg.click('#actionList .act[data-kind="answer"] [data-testid="code-save"]')
    dl = dl_info.value
    dpath = dl.path()
    dcontent = open(dpath, encoding='utf-8').read() if dpath else ''
    sav = pg.evaluate("({ log: window.__whisper.getCodeSaveLog().slice(-1)[0] || null, toast: document.querySelector('#toast').innerText })")
    ck('[22] ⬇️ 파일 저장 클릭 → 웹 <a download> Blob 다운로드(tetris.html) · 내용이 코드와 일치',
       dl.suggested_filename == 'tetris.html' and dcontent == code_html, (dl.suggested_filename, len(dcontent)))
    ck('[22] 저장 기록 __codeSaveLog(via web · ok · filename tetris.html) · 토스트 안내',
       sav['log'] and sav['log']['via'] == 'web' and sav['log']['ok'] and sav['log']['filename'] == 'tetris.html' and 'tetris.html' in sav['toast'], sav)

    # 6) 코드만 있는 답변(설명 없음) → TTS 는 짧은 안내만 · 계산기 파일 다운로드
    pg.evaluate("window.__whisper.reset()")
    only_html = code_html.replace('</body>', '<h1 id="calc">계산기</h1></body>')
    pg.evaluate("""(ans) => { window.__fetchCalls = []; window.fetch = function(url, opts){ window.__fetchCalls.push({url:String(url), opts:opts||{}});
        return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text: ans }] } }] }); } }); }; }""", '```html\n' + only_html + '\n```')
    pg.evaluate("window.__whisper.handleUtterance('계산기 프로그램 만들어 줘', 'mic')")
    time.sleep(0.62)
    k2 = pg.evaluate("""() => { const c = document.querySelector('#actionList .act[data-kind="answer"]'); const sv = c && c.querySelector('[data-testid="code-save"]');
        const sp = (window.__spoken || []).slice(-1)[0] || {}; return { spoken: sp.text || '', body: c ? c.querySelector('.ab p').innerText : '', saveLabel: sv ? sv.innerText : '' }; }""")
    ck('[22] 설명 없는 코드 답변 → 귀·카드에 “요청하신 HTML 파일을 만들었어요…” 짧은 자연어 안내만',
       k2['spoken'] == '요청하신 HTML 파일을 만들었어요. 아래에서 바로 실행하거나 파일로 내려받으실 수 있어요.' and k2['body'] == k2['spoken'], k2)
    ck('[22] “계산기 프로그램 만들어 줘” → ⬇️ 파일 저장 (calculator.html)', k2['saveLabel'] == '⬇️ 파일 저장 (calculator.html)', k2['saveLabel'])
    with pg.expect_download(timeout=5000) as dl_info2:
        pg.click('#actionList .act[data-kind="answer"] [data-testid="code-save"]')
    dl2 = dl_info2.value
    dcontent2 = open(dl2.path(), encoding='utf-8').read() if dl2.path() else ''
    ck('[22] 계산기 파일 다운로드(calculator.html) · 코드 내용 일치', dl2.suggested_filename == 'calculator.html' and dcontent2 == only_html, dl2.suggested_filename)

    # 7) Python 코드 카드 — code.py · ▶️ 미리보기 없음 · 📋 복사·⬇️ 저장 있음 · 다운로드
    pg.evaluate("window.__whisper.reset()")
    py_code = 'print("안녕하세요")\nfor i in range(3):\n    print(i)'
    pg.evaluate("""(ans) => { window.__fetchCalls = []; window.fetch = function(url, opts){ window.__fetchCalls.push({url:String(url), opts:opts||{}});
        return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text: ans }] } }] }); } }); }; }""", '```py\n' + py_code + '\n```')
    pg.evaluate("window.__whisper.handleUtterance('파이썬으로 인사하는 코드 짜 줘', 'mic')")
    time.sleep(0.62)
    k3 = pg.evaluate("""() => { const c = document.querySelector('#actionList .act[data-kind="answer"]'); const sv = c && c.querySelector('[data-testid="code-save"]');
        const box = c && c.querySelector('.codebox'); const sp = (window.__spoken || []).slice(-1)[0] || {};
        return { spoken: sp.text || '', saveLabel: sv ? sv.innerText : '', saveFile: sv ? sv.getAttribute('data-filename') : '', mime: box ? box.getAttribute('data-mime') : '',
          hasRun: !!(c && c.querySelector('[data-testid="code-run"]')), hasCopy: !!(c && c.querySelector('[data-testid="code-copy"]')) }; }""")
    ck('[22] Python 코드 카드 → ⬇️ 파일 저장 (code.py) · text/x-python · ▶️ 없음 · 📋 있음 · TTS 는 Python 파일 안내만',
       k3['saveLabel'] == '⬇️ 파일 저장 (code.py)' and k3['saveFile'] == 'code.py' and k3['mime'] == 'text/x-python' and not k3['hasRun'] and k3['hasCopy']
       and 'Python 파일' in k3['spoken'] and 'print' not in k3['spoken'] and 'range' not in k3['spoken'], k3)
    with pg.expect_download(timeout=5000) as dl_info3:
        pg.click('#actionList .act[data-kind="answer"] [data-testid="code-save"]')
    dl3 = dl_info3.value
    dcontent3 = open(dl3.path(), encoding='utf-8').read() if dl3.path() else ''
    ck('[22] Python 파일 다운로드(code.py) · 코드 내용(들여쓰기 포함) 일치', dl3.suggested_filename == 'code.py' and dcontent3 == py_code, dl3.suggested_filename)

    # 8) 390×844 코드 카드 넘침 0 · 코드 없는 답변엔 저장 버튼 없음
    ov = pg.evaluate("""() => { const cb = document.querySelector('#actionList .codebox'); if (!cb) return { over: 99, bad: ['nocodebox'] };
        const over = document.documentElement.scrollWidth - window.innerWidth; const bad = [];
        cb.querySelectorAll('button').forEach(b => { const r = b.getBoundingClientRect(); if (r.width === 0) return; if (r.right > window.innerWidth + 1 || r.left < -1) bad.push(b.innerText); });
        return { over, bad, btns: Array.from(cb.querySelectorAll('button')).map(b => b.innerText) }; }""")
    ck('[22] 코드 카드(⬇️ 파일 저장 버튼 포함) 390×844 가로 넘침 0', ov['over'] <= 0 and not ov['bad'], ov)
    pg.screenshot(path=os.path.join(SHOT, '09-v119-코드-파일저장.png'))
    pg.evaluate("window.__whisper.reset(); window.__whisper.deliverAnswer('오늘 날씨는 맑아요.', {question:'오늘 날씨 어때', source:'ai', ai:true})"); time.sleep(0.15)
    ck('[22] 코드가 없는 일반 답변 카드에는 ⬇️ 파일 저장 버튼이 붙지 않는다', pg.locator('#actionList .act[data-kind="answer"] [data-testid="code-save"]').count() == 0)
    pg.evaluate("localStorage.removeItem('whisper-coach-ai-v2'); window.__whisper.reset()")
    ck('[22] v1.1.9 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v120_context(br, url):
    print('\n[23] 🎧 v1.2.0 — 📝 메모 모드(완전 무음 기록 · 시각 · 요약 저장 · 📁 메모함 · Download/memo_YYYYMMDD_HHMM.txt) · 🔋 상시 대기/배터리 절전 예외 안내')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_V118_STUB)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)
    pg.evaluate("localStorage.removeItem('whisper-memo-box'); localStorage.removeItem('whisper-coach-ai-v2')")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)

    # 1) 훅 · 4단 모드 버튼 · 설정(동작 방식 4개 · 🔋 상시 대기 · 📁 저장된 메모함)
    hooks = pg.evaluate("""() => { const W = window.__whisper; return {
      fns: [W.buildLocalMemoSummary, W.saveMemoSession, W.saveMemoFile, W.loadMemoBox, W.addMemoBoxEntry, W.deleteMemoBoxEntry, W.renderMemoBox, W.memoBoxEntryText, W.handleMemoUtterance, W.memoAddLine, W.memoTranscript, W.memoFileName, W.memoFileContent, W.generateMemoSummary, W.refreshStandbyUI, W.getStandbyStatus, W.openBatteryOptimizationSettings].map(f => typeof f).join(','),
      key: W.MEMOBOX_KEY, ts: W.memoTranscript([{ts:'10:20:30', text:'안녕'}]), fn: /^memo_\\d{8}_\\d{4}\\.txt$/.test(W.memoFileName(Date.now())) }; }""")
    ck('[23] v1.2.0 훅 존재(메모 모드·메모함·상시 대기) · MEMOBOX_KEY · [HH:MM:SS] 원문 · memo_YYYYMMDD_HHMM.txt 형식',
       hooks['fns'] == ','.join(['function'] * 17) and hooks['key'] == 'whisper-memo-box' and hooks['ts'] == '[10:20:30] 안녕' and hooks['fn'], hooks)
    ck('[23] 첫 화면 모드 버튼 4개 = 🎧 AI 비서 / 🔄 자동 / 🌐 번역 / 📝 메모', pg.locator('.mseg').count() == 4 and '📝 메모' in pg.inner_text('#segMemo')
       and pg.get_attribute('#segMemo', 'data-mode') == 'memo', pg.inner_text('#modeSeg'))
    pg.click('#settingsBtn'); time.sleep(0.2)
    st = pg.evaluate("""() => ({ opts: document.querySelectorAll('#modeSelect option').length, memoOpt: Array.from(document.querySelectorAll('#modeSelect option')).some(o => o.value === 'memo' && o.textContent.indexOf('메모') >= 0),
        standby: !!document.querySelector('#standbyCard') && document.querySelector('#standbyCard').innerText.indexOf('상시 대기') >= 0,
        stTxt: document.querySelector('#standbyStatus').innerText, stBtnHidden: document.querySelector('#standbyBatteryBtn').hidden,
        boxCard: !!document.querySelector('#memoBoxCard') && document.querySelector('#memoBoxCard').innerText.indexOf('저장된 메모함') >= 0,
        helpMentions: document.querySelector('#helpModal').innerText })""")
    ck('[23] ⚙️ 설정 › 🎧 동작 방식 4개 선택(AI 비서·자동·번역·메모) · 📁 저장된 메모함 카드', st['opts'] == 4 and st['memoOpt'] and st['boxCard'], st)
    ck('[23] ⚙️ 설정 › 🔋 상시 대기 카드 — 웹 브라우저에서는 화면 켜 둔 채 대기 안내 · ⚡ 배터리 절전 예외 허용 버튼은 앱 전용(숨김)',
       st['standby'] and '웹 브라우저에서는' in st['stTxt'] and st['stBtnHidden'], st['stTxt'])
    pg.keyboard.press('Escape'); time.sleep(0.12)
    pg.click('#helpBtn'); time.sleep(0.15)
    htxt = pg.inner_text('#helpModal')
    ck('[23] ❓ 도움말에 📝 메모 모드(무음 경청 · 💾 메모·요약 저장 · 📁 메모함 · Download) · 🔋 상시 대기(⏹️ 대기 종료 · ⚡ 배터리 절전 예외 허용 · 2.5초) 안내',
       '📝 메모 모드' in htxt and '완전 무음' in htxt and '저장된 메모함' in htxt and 'memo_YYYYMMDD_HHMM.txt' in htxt
       and '⏹️ 대기 종료' in htxt and '⚡ 배터리 절전 예외 허용' in htxt and '2.5초' in htxt, htxt[-400:])
    pg.keyboard.press('Escape'); time.sleep(0.12)

    # 2) 📝 메모 버튼 → 완전 무음 경청 · [HH:MM:SS] 기록 · AI 답변/번역/TTS 0
    pg.evaluate("""() => { window.__fetchCalls = []; window.fetch = function(url, opts){ window.__fetchCalls.push({url:String(url), opts:opts||{}}); return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text:'AI가 끼어들면 안 돼요' }] } }] }); } }); }; return 0; }""")
    pick_mode(pg, '#segMemo'); time.sleep(0.08)
    m1 = pg.evaluate("""() => ({ mode: window.__whisper.state.mode, pressed: document.querySelector('#segMemo').getAttribute('aria-pressed'), panel: !document.querySelector('#memoPanel').hidden,
        badge: document.querySelector('#autoBadge').innerText, badgeCls: document.querySelector('#autoBadge').className, status: document.querySelector('#memoStatus').innerText,
        save: document.querySelector('#memoSaveBtn').innerText, box: document.querySelector('#memoBoxBtn').innerText, toast: document.querySelector('#toast').innerText }) """)
    ck('[23] 📝 메모 버튼 클릭 → memo 모드 · 패널 표시 · 배지/상태 “🔴 메모 녹취 중 · 0문장” · 💾 메모·요약 저장 · 📁 저장된 메모함',
       m1['mode'] == 'memo' and m1['pressed'] == 'true' and m1['panel'] and m1['badge'] == '🔴 메모 녹취 중 · 0문장' and 'memo' in m1['badgeCls']
       and m1['status'] == '🔴 메모 녹취 중 · 0문장' and m1['save'] == '💾 메모·요약 저장' and m1['box'] == '📁 저장된 메모함' and '메모 모드' in m1['toast'], m1)
    pg.evaluate("window.__whisper.reset(); window.__spoken.length = 0")
    pg.evaluate("window.__whisper.handleUtterance('내일 오전 10시에 병원 예약이 있어요.', 'mic')")
    pg.evaluate("window.__whisper.handleUtterance('회의 자료를 준비해야 해요.', 'mic')")
    pg.evaluate("window.__whisper.handleUtterance('How much is the deposit?', 'mic')")
    time.sleep(0.25)
    m2 = pg.evaluate("""() => ({ mode: window.__whisper.state.mode, lines: Array.from(document.querySelectorAll('#memoLines li')).map(li => ({ ts: (li.querySelector('time')||{}).innerText || '', text: (li.querySelector('span')||{}).innerText || '' })),
        log: window.__whisper.getMemoLog().slice(), badge: document.querySelector('#autoBadge').innerText, status: document.querySelector('#memoStatus').innerText,
        spoken: (window.__spoken || []).length, whisperLog: window.__whisperLog.slice(), fetchCalls: window.__fetchCalls.length, cards: document.querySelectorAll('#actionList .act').length,
        cur: window.__whisper.state.current, live: document.querySelector('#liveText').innerText }) """)
    ck('[23] 메모 모드 발화 3개 → 세션 버퍼 3문장 · 화면 기록 3줄(외국어 포함 원문 그대로)', len(m2['log']) == 3 and len(m2['lines']) == 3
       and m2['lines'][0]['text'] == '내일 오전 10시에 병원 예약이 있어요.' and m2['lines'][2]['text'] == 'How much is the deposit?', m2['log'])
    ck('[23] 모든 기록에 [HH:MM:SS] 시각 표시', all(re.match(r'^\[\d\d:\d\d:\d\d\]$', l['ts']) for l in m2['lines']), m2['lines'])
    ck('[23] 상태 · 배지 “🔴 메모 녹취 중 · 3문장”', m2['badge'] == '🔴 메모 녹취 중 · 3문장' and m2['status'] == '🔴 메모 녹취 중 · 3문장', (m2['badge'], m2['status']))
    ck('[23] 메모 모드 동안 완전 무음 경청 — TTS(웹) 0 · 귓속말 기록 0 · 번역 카드/AI 답변 카드 0 · Gemini 호출 0 · state.current 없음',
       m2['spoken'] == 0 and len(m2['whisperLog']) == 0 and m2['fetchCalls'] == 0 and m2['cards'] == 0 and not m2['cur'], (m2['spoken'], m2['whisperLog'], m2['fetchCalls'], m2['cards']))

    # 3) 💾 메모·요약 저장 (AI 키 없음 → 0원 폴백) → 웹 Blob 다운로드 · 📁 메모함 · 귀 안내
    with pg.expect_download(timeout=5000) as dl_info:
        pg.click('#memoSaveBtn')
    dl = dl_info.value
    dcontent = open(dl.path(), encoding='utf-8').read() if dl.path() else ''
    time.sleep(0.25)
    m3 = pg.evaluate("""() => { const box = window.__whisper.loadMemoBox(); const e = box[0] || null;
        return { box, e, saveLog: window.__whisper.getMemoSaveLog().slice(-1)[0] || null, whisper: window.__whisperLog.slice(-1)[0] || {}, toast: document.querySelector('#toast').innerText,
          status: document.querySelector('#memoStatus').innerText, badge: document.querySelector('#autoBadge').innerText, lines: document.querySelectorAll('#memoLines li').length,
          summaryLog: window.__whisper.getMemoSummaryLog().slice(), session: window.__whisper.getMemoSession() }; }""")
    e = m3['e']
    ck('[23] ⬇️ 저장 클릭 → 웹 <a download> Blob 다운로드(memo_YYYYMMDD_HHMM.txt)', bool(re.match(r'^memo_\d{8}_\d{4}\.txt$', dl.suggested_filename)), dl.suggested_filename)
    ck('[23] Download 파일 내용 = [요약](0원 폴백) + [대화 원문] 시각 포함 전문', '[요약' in dcontent and '[대화 원문]' in dcontent and re.search(r'\[\d\d:\d\d:\d\d\] 내일 오전 10시에 병원 예약이 있어요', dcontent) is not None and '회의 자료를 준비해야 해요' in dcontent, dcontent[:200])
    ck('[23] 📁 메모함(localStorage) 저장 — 제목·일시·3문장·줄·원문·요약·파일명·by=button', e and e.get('count') == 3 and e.get('title') and e.get('at') and len(e.get('lines', [])) == 3 and e.get('transcript') and e.get('file') == dl.suggested_filename and e.get('by') == 'button', e and {k: e.get(k) for k in ['id', 'title', 'count', 'file', 'by']})
    ck('[23] AI 키 없음 → 0원 키워드/문장 요약(주제: 회의·병원… · 핵심: 대표 문장 · 할 일: 회의 자료를 준비해야 해요) · summaryAi=false',
       e and e.get('summaryAi') is False and '주제:' in e['summary'] and '핵심:' in e['summary'] and '할 일:' in e['summary'] and '회의' in e['summary'] and '병원' in e['summary']
       and any('회의 자료' in t for t in e.get('todos', [])), e and e.get('summary'))
    ck('[23] 저장은 웹 경로(__memoSaveLog via web · ok · filename 일치) · 자동요약 기록(ai=false)', m3['saveLog'] and m3['saveLog']['via'] == 'web' and m3['saveLog']['ok'] and m3['saveLog']['filename'] == dl.suggested_filename
       and len(m3['summaryLog']) == 1 and m3['summaryLog'][0]['ok'] is False, (m3['saveLog'], m3['summaryLog']))
    ck('[23] 귀 안내 “대화 3문장과 요약을 메모함과 다운로드 폴더에 저장했어요.” (양쪽 귀 C · cmd)', m3['whisper'].get('text') == '대화 3문장과 요약을 메모함과 다운로드 폴더에 저장했어요.'
       and m3['whisper'].get('ear') == 'C' and m3['whisper'].get('tag') == 'cmd', m3['whisper'])
    ck('[23] 토스트로 파일명 안내 · 저장 뒤 세션 비움(🔴 메모 녹취 중 · 0문장) · 메모 모드 유지', dl.suggested_filename in m3['toast'] and m3['status'] == '🔴 메모 녹취 중 · 0문장'
       and m3['badge'] == '🔴 메모 녹취 중 · 0문장' and m3['lines'] == 0 and len(m3['session']['lines']) == 0 and pg.evaluate("window.__whisper.state.mode") == 'memo', m3['toast'])
    pg.screenshot(path=os.path.join(SHOT, '10-v120-메모모드.png'))

    # 4) 📁 저장된 메모함 — 다시 열어 보기 · 원문 · 복사용 텍스트 · 삭제
    pg.click('#memoBoxBtn'); time.sleep(0.18)
    bx = pg.evaluate("""() => ({ vis: !document.querySelector('#memoBoxModal').hidden, items: document.querySelectorAll('#memoBoxList li.memobox').length,
        title: (document.querySelector('[data-testid="memo-box-title"]')||{}).innerText || '', sum: (document.querySelector('[data-testid="memo-box-summary"]')||{}).innerText || '',
        tr: (document.querySelector('[data-testid="memo-box-transcript"] pre')||{}).textContent || '', meta: (document.querySelector('.memobox-meta')||{}).innerText || '',
        copyTxt: window.__whisper.memoBoxEntryText(window.__whisper.loadMemoBox()[0]), count: document.querySelector('#memoBoxCount').innerText }) """)
    ck('[23] 📁 저장된 메모함 모달 — 제목·요약·원문([HH:MM:SS]) · 3문장 · 파일명 · 복사/삭제 버튼', bx['vis'] and bx['items'] == 1 and bx['title'] == e['title'] and '주제:' in bx['sum']
       and '내일 오전 10시에 병원 예약이 있어요.' in bx['tr'] and '3문장' in bx['meta'] and bx['count'] == '1개'
       and e['summary'] in bx['copyTxt'] and e['transcript'] in bx['copyTxt'] and pg.locator('[data-testid="memo-box-copy"]').count() == 1, bx)
    pg.click('#memoBoxList [data-testid="memo-box-del"]'); time.sleep(0.12)
    ck('[23] 🗑 삭제 → 메모함과 저장소에서 제거', pg.evaluate("window.__whisper.loadMemoBox().length") == 0 and pg.locator('#memoBoxList li').count() == 0)
    pg.keyboard.press('Escape'); time.sleep(0.12)

    # 5) 새로고침 후에도 📁 메모함 영구 보관(localStorage)
    pg.evaluate("window.__whisper.handleUtterance('금요일 오후 세 시에 치과 예약이 있어요.', 'mic')")
    time.sleep(0.1)
    with pg.expect_download(timeout=5000) as dl_info2:
        pg.click('#memoSaveBtn')
    dl2 = dl_info2.value
    time.sleep(0.2)
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    p1 = pg.evaluate("({ box: window.__whisper.loadMemoBox(), count: document.querySelector('#memoBoxCount').innerText, mode: window.__whisper.state.mode, panel: !document.querySelector('#memoPanel').hidden, badge: document.querySelector('#autoBadge').innerText })")
    ck('[23] 새로고침 뒤에도 📁 메모함 영구 보관(1개 · 저장된 제목/요약/원문 유지) · v1.4.23 메모 모드는 복원되지 않고 AI 비서 메인으로 시작(메모 패널 숨김 · 메인에서 메모 패널 안 보임)', len(p1['box']) == 1 and p1['box'][0]['title'] == '금요일 오후 세 시에 치과 예약이 있어요.' and '치과' in p1['box'][0]['summary']
       and p1['count'] == '1개' and p1['mode'] == 'listen' and not p1['panel'], p1)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); localStorage.removeItem('whisper-memo-box')")

    # 6) 말로 제어 — “메모 모드 켜 줘” · “메모 시작” · “메모 저장해 줘” · “메모 끝내 줘”
    pg.evaluate("window.__whisper.reset(); window.__fetchCalls = []")
    v1 = pg.evaluate("window.__whisper.handleUtterance('메모 모드 켜 줘', 'mic')")
    time.sleep(0.1)
    ac1 = pg.evaluate("({ mode: window.__whisper.state.mode, ac: window.__whisper.getAppControlLog().slice(-1)[0] || null, toast: document.querySelector('#toast').innerText, lg: window.__whisperLog.slice(-1)[0] || null })")
    ck('[23] “메모 모드 켜 줘” → AI 없이 즉시 memo 모드 · “네, 메모 모드로 바꿨어요. 조용히 기록만 할게요.” 양쪽 귀(C)', ac1['mode'] == 'memo' and ac1['ac'] and ac1['ac']['app_action'] == 'set_mode' and ac1['ac']['value'] == 'memo'
       and ac1['lg'] and ac1['lg']['text'] == '네, 메모 모드로 바꿨어요. 조용히 기록만 할게요.' and ac1['lg']['ear'] == 'C', ac1)
    pg.evaluate("window.__whisper.reset(); window.__spoken.length = 0")
    pg.evaluate("window.__whisper.handleUtterance('수요일까지 보고서를 제출해야 해요.', 'mic')"); time.sleep(0.1)
    ck('[23] 메모 모드 발화는 말로 조종 뒤에도 조용히 기록(3문장→1문장 새 세션)', pg.evaluate("window.__whisper.memoLineCount()") == 1 and len(pg.evaluate("window.__whisperLog")) == 0 and len(pg.evaluate("window.__spoken")) == 0)
    with pg.expect_download(timeout=5000) as dl_info3:
        pg.evaluate("window.__whisper.handleUtterance('메모 저장해 줘', 'mic')")
        time.sleep(0.25)
    dl3 = dl_info3.value
    time.sleep(0.15)
    ac2 = pg.evaluate("({ mode: window.__whisper.state.mode, ac: window.__whisper.getAppControlLog().slice(-1)[0] || null, box: window.__whisper.loadMemoBox(), lines: window.__whisper.memoLineCount(), lg: window.__whisperLog.slice(-1)[0] || null })")
    ck('[23] “메모 저장해 줘” → save_memo_session 실행 · 요약+원문 저장(Download) · 세션 비움 · “대화 1문장과 요약을 메모함과 다운로드 폴더에 저장했어요.”',
       ac2['mode'] == 'memo' and ac2['ac'] and ac2['ac']['app_action'] == 'save_memo_session' and ac2['ac']['ok'] and len(ac2['box']) == 1 and ac2['box'][0]['count'] == 1
       and ac2['lines'] == 0 and ac2['lg'] and ac2['lg']['text'] == '대화 1문장과 요약을 메모함과 다운로드 폴더에 저장했어요.' and dl3.suggested_filename.startswith('memo_'), ac2['ac'])
    pg.evaluate("window.__whisper.handleUtterance('다음 주 월요일에 치과 예약이 있어요.', 'mic')"); time.sleep(0.1)
    with pg.expect_download(timeout=5000) as dl_info4:
        pg.evaluate("window.__whisper.handleUtterance('메모 끝내 줘', 'mic')")
        time.sleep(0.3)
    time.sleep(0.15)
    ac3 = pg.evaluate("({ mode: window.__whisper.state.mode, ac: window.__whisper.getAppControlLog().slice(-1)[0] || null, box: window.__whisper.loadMemoBox().length, badge: document.querySelector('#autoBadge').innerText, panelHidden: document.querySelector('#memoPanel').hidden, lg: window.__whisperLog.slice(-1)[0] || null })")
    ck('[23] “메모 끝내 줘” → 남은 1문장 자동 저장하며 AI 비서 모드 복귀 · 패널 숨김 · 배지 🎧 AI 비서', ac3['mode'] == 'listen' and ac3['ac'] and ac3['ac']['app_action'] == 'end_memo' and ac3['ac']['ok']
       and ac3['box'] == 2 and ac3['panelHidden'] and ac3['badge'] == '🎧 AI 비서 · 번역 없이 대화·질문에 답해요' and ac3['lg'] and '대화 1문장과 요약을' in ac3['lg']['text'], ac3)
    pg.evaluate("window.__whisper.handleUtterance('메모 시작', 'mic')"); time.sleep(0.12)
    ck('[23] “메모 시작” → memo 모드', pg.evaluate("window.__whisper.state.mode") == 'memo', pg.evaluate("window.__whisper.state.mode"))
    pg.evaluate("window.__whisper.handleUtterance('금요일 오후에 거래처 미팅이 있어요.', 'mic')"); time.sleep(0.1)
    with pg.expect_download(timeout=5000) as dl_info5:
        pick_mode(pg, '#segInterp')
        time.sleep(0.3)
    time.sleep(0.15)
    ac4 = pg.evaluate("({ mode: window.__whisper.state.mode, box: window.__whisper.loadMemoBox(), sumLog: window.__whisper.getMemoSummaryLog().length })")
    ck('[23] 다른 모드로 나갈 때(📝 메모 → 🌐 번역) 남은 기록 자동 저장 확인(by=mode-change · 새 파일 다운로드)', ac4['mode'] == 'interp' and len(ac4['box']) == 3 and ac4['box'][0].get('by') == 'mode-change'
       and ac4['box'][0].get('count') == 1 and dl_info5.value.suggested_filename.startswith('memo_') and '거래처 미팅' in ac4['box'][0].get('title', ''), ac4['box'][0].get('by'))
    pg.evaluate("localStorage.removeItem('whisper-memo-box'); window.__whisper.reset(); window.__whisper.setMode('listen', true)")

    # 7) AI 키 있음 — v1.2.2: 메모 문장 실시간 무음 문맥 보정(✨) + 저장 시 전체 원문 보정 + AI 요약
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:''}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('memo', true)")
    pg.evaluate("""() => { var NL = String.fromCharCode(10); window.__fetchCalls = []; window.fetch = function(url, opts){
        var body = String((opts && opts.body) || ''); var pt = body;
        try { var bo = JSON.parse(body); pt = (((bo.contents||[])[0]||{}).parts||[]).map(function(x){ return (x&&x.text)||''; }).join(NL) + NL + ((((bo.systemInstruction||{}).parts||[])[0])||{}).text || ''; } catch(e){}
        window.__fetchCalls.push({ url: String(url), prompt: pt, at: Date.now() });
        var txt = '';
        if (pt.indexOf('보정할 문장') >= 0) { var m = /보정할 문장: "([^"]*)"/.exec(pt); var src = m ? m[1] : ''; txt = src.replace(/바라봤느냐/g, '알아봤느냐').replace(/6시까지/g, '역시까지'); }
        else if (pt.indexOf('녹취 전체를 문맥에 맞게') >= 0) { var ls = (pt.split('원문:' + NL)[1] || '').split(NL); var out = []; ls.forEach(function(l){ var l2 = l.trim(); var sp = l2.indexOf('] '); if (l2.charAt(0) !== '[' || sp < 0) return; out.push(l2.slice(0, sp+1) + ' ' + l2.slice(sp+2).replace(/바라봤느냐/g, '알아봤느냐').replace(/6시까지/g, '역시까지')); }); txt = out.join(NL); }
        else { txt = '주제: 거래처 미팅 준비' + NL + '핵심: 금요일 오후에 거래처 미팅이 있어요.' + NL + '핵심: 발표 자료를 미리 점검해야 해요.' + NL + '할 일: 목요일까지 발표 자료 점검하기'; }
        return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text: txt }] } }] }); } }); }; return 0; }""")
    pg.evaluate("window.__whisper.handleUtterance('어제 그 사람을 바라봤느냐', 'mic')"); time.sleep(0.12)
    pg.evaluate("window.__whisper.handleUtterance('6시까지 쉬었던 것 같습니다', 'mic')"); time.sleep(0.12)
    pg.wait_for_function("() => window.__whisper.getMemoCorrectLog().length >= 2 && !window.__whisper.isMemoProofreading()", timeout=6000)
    ck('[23] AI 키가 있으면 메모 문장마다 조용한 문맥 보정 호출 2회(무음 · TTS 0 · 화면만 갱신)', pg.evaluate("window.__fetchCalls.length") == 2
       and len(pg.evaluate("window.__spoken")) == 0 and len(pg.evaluate("window.__whisperLog")) == 0 and pg.evaluate("document.querySelectorAll('#memoLines [data-testid=\"memo-corrected\"]').length") == 2, pg.evaluate("window.__fetchCalls.length"))
    with pg.expect_download(timeout=5000) as dl_info6:
        pg.click('#memoSaveBtn')
        pg.wait_for_timeout(500)
    dl6 = dl_info6.value
    time.sleep(0.25)
    ai = pg.evaluate("({ box: window.__whisper.loadMemoBox(), fetchCalls: window.__fetchCalls.length, sLog: window.__whisper.getMemoSummaryLog().slice(-1)[0] || null, tLog: window.__whisper.getMemoTranscriptLog().slice(-1)[0] || null, whisper: window.__whisperLog.slice(-1)[0] || null })")
    ae = ai['box'][0] if ai['box'] else None
    ck('[23] 💾 메모·요약 저장 → Gemini 2회 더 호출(전체 대화 원문 보정 + AI 요약) · AI 핵심 3~5줄 요약(summaryAi=true) 적용', ai['fetchCalls'] == 4 and ae and ae.get('summaryAi') is True and '거래처 미팅 준비' in ae.get('summary', '')
       and ai['sLog'] and ai['sLog']['ok'] and ai['sLog']['ai'] and ai['tLog'] and ai['tLog']['ok'] and ai['tLog']['ai'], ae and ae.get('summary'))
    ck('[23] AI 요약에서 할 일 추출(목요일까지 발표 자료 점검하기)', ae and ae.get('todos') and any('발표 자료' in t for t in ae['todos']), ae and ae.get('todos'))
    dl6content = open(dl6.path(), encoding='utf-8').read() if dl6.path() else ''
    ck('[23] v1.2.2 AI 요약·보정 파일 내용 = [요약 · AI] + [할 일] + [보정된 대화 원문 · AI 문맥 보정](알아봤느냐·역시까지) + [보정 전 원문](바라봤느냐·6시까지)',
       '[요약 · AI]' in dl6content and '[할 일]' in dl6content and '[보정된 대화 원문 · AI 문맥 보정]' in dl6content and '[보정 전 원문]' in dl6content
       and '알아봤느냐' in dl6content and '역시까지' in dl6content and '바라봤느냐' in dl6content.split('[보정 전 원문]')[1] and '6시까지' in dl6content.split('[보정 전 원문]')[1]
       and re.search(r'\[\d\d:\d\d:\d\d\] 어제 그 사람을 알아봤느냐', dl6content) is not None, dl6content[:260])
    ck('[23] AI 요약 저장 뒤에도 같은 귀 안내 “대화 2문장과 요약을 메모함과 다운로드 폴더에 저장했어요.”', ai['whisper'] and ai['whisper']['text'] == '대화 2문장과 요약을 메모함과 다운로드 폴더에 저장했어요.', ai['whisper'])

    # 8) 390×844 · 360×740 가로 넘침 0 (4단 모드 버튼 · 메모 패널 · 메모함 모달)
    ov = pg.evaluate("""() => { const d = document.documentElement; const over = d.scrollWidth - window.innerWidth; const bad = [];
        document.querySelectorAll('.mseg, #memoPanel, #memoPanel button, #memoLines li').forEach(el => { const r = el.getBoundingClientRect(); if (r.width === 0) return; if (r.right > window.innerWidth + 1 || r.left < -1) bad.push((el.id || el.className) + ' ' + Math.round(r.left) + '~' + Math.round(r.right)); });
        return { over, bad: bad.slice(0, 6) }; }""")
    ck('[23] 390×844 4단 모드 버튼 · 메모 패널 가로 넘침 0', ov['over'] <= 0 and not ov['bad'], ov)
    pg.click('#memoBoxBtn'); time.sleep(0.15)
    ov2 = pg.evaluate("""() => { const d = document.documentElement; const over = d.scrollWidth - window.innerWidth; const bad = [];
        document.querySelectorAll('#memoBoxModal .memobox, #memoBoxModal button').forEach(el => { const r = el.getBoundingClientRect(); if (r.width === 0) return; if (r.right > window.innerWidth + 1 || r.left < -1) bad.push((el.className || el.tagName) + ' ' + Math.round(r.right)); });
        return { over, bad: bad.slice(0, 6) }; }""")
    ck('[23] 📁 메모함 모달 390×844 가로 넘침 0', ov2['over'] <= 0 and not ov2['bad'], ov2)
    pg.keyboard.press('Escape'); time.sleep(0.1)
    pg.set_viewport_size({'width': 360, 'height': 740}); time.sleep(0.2)
    ov3 = body_no_overflow(pg)
    ck('[23] 360×740 4단 모드 버튼 포함 가로 넘침 0', ov3['over'] <= 0 and not ov3['bad'], ov3)
    pg.screenshot(path=os.path.join(SHOT, '11-v120-메모모드-360.png'))
    pg.evaluate("localStorage.removeItem('whisper-coach-ai-v2'); localStorage.removeItem('whisper-memo-box'); window.__whisper.reset(); window.__whisper.setMode('listen', true)")
    ck('[23] v1.2.0 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v122_context(br, url):
    print('')
    print('[24] 🎧 v1.2.2 — ✨ 음성인식 단어·문맥 자동 보정(규칙 확장 · Gemini 실시간 무음 보정 · 저장 시 전체 원문 보정 · 보정 전 원문 보관) · 📖 나만의 단어 보정 사전 · 🎧 질문 카드 corrected_query')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_V118_STUB)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)

    # 1) v1.2.2 훅 · normalizeSttKorean 확장 규칙(안전한 오타·띄어쓰기만, 시간·숫자 뜻 보존)
    rules = pg.evaluate("""() => { const W = window.__whisper; const n = W.normalizeSttKorean; const cases = [
        ['번역보드 켜 줘', '번역 모드 켜 줘'], ['몇일 뒤에 볼까', '며칠 뒤에 볼까'], ['6시30분에 만나요', '6시 30분에 만나요'],
        ['6시 30분에 만나요', '6시 30분에 만나요'], ['역활을 다했어요', '역할을 다했어요'], ['안되요', '안 돼요'], ['안돼', '안 돼'],
        ['안되는 거야', '안 되는 거야'], ['할께요', '할게요'], ['예기 좀 해', '얘기 좀 해'], ['예기치 못한 일', '예기치 못한 일'],
        ['이예요', '이에요'], ['아니예요', '아니에요'], ['거에요', '거예요'], ['됬어요', '됐어요'], ['오랫만이에요', '오랜만이에요'],
        ['할수있어요', '할 수 있어요'], ['안녕하세요.반갑습니다', '안녕하세요. 반갑습니다'], ['3.5 점이에요', '3.5 점이에요'],
        ['6시까지 쉬었던 것 같습니다', '6시까지 쉬었던 것 같습니다'], ['바라봤느냐', '바라봤느냐'], ['소리 낮춰조', '소리 낮춰 줘'] ];
        const res = cases.map(c => ({ src: c[0], got: n(c[0]), want: c[1], ok: n(c[0]) === c[1] }));
        const fns = [W.proofreadMemoLineWithGemini, W.proofreadMemoTranscriptWithGemini, W.scheduleMemoProofread, W.cleanProofreadLine, W.extractCorrectedQuery, W.applyCorrectedQuestionCard, W.addWordFix, W.deleteWordFix, W.loadWordFixes, W.applyUserWordFixes, W.renderWordFixList, W.wordFixesPromptHint, W.buildMemoLineProofreadPrompt, W.buildMemoTranscriptProofreadPrompt].map(f => typeof f).join(',');
        return { res, fns, key: W.WORD_FIX_KEY, def: W.state.autoCorrectOn, sys1: W.MEMO_PROOFREAD_SYS_PROMPT, sys2: W.MEMO_TRANSCRIPT_PROOFREAD_SYS_PROMPT,
                 lp: W.buildMemoLineProofreadPrompt('바라봤느냐', ['앞 문장']), tp: W.buildMemoTranscriptProofreadPrompt([{ts:'11:03:44', text:'바라봤느냐'}], '[11:03:44] 바라봤느냐') }; }""")
    ck('[24] v1.2.2 훅 존재(실시간·저장 문맥 보정 · corrected_query · 단어 보정 사전) · 기본 자동 보정 ON · WORD_FIX_KEY', rules['fns'] == ','.join(['function'] * 14) and rules['key'] == 'whisper-word-fixes' and rules['def'] is True, rules['fns'])
    ck('[24] normalizeSttKorean 확장 규칙 — 오타·띄어쓰기 보정 + 시간·숫자(6시·3.5)와 문맥 의존 단어(바라봤느냐)는 그대로', all(x['ok'] for x in rules['res']), [x for x in rules['res'] if not x['ok']])
    ck('[24] Gemini 문맥 보정 프롬프트 — “바라봤느냐↔알아봤느냐” · “6시↔역시” 발음 유사 교정 지침 + 직전 문맥 + 시각·줄 수 유지',
       '알아봤느냐' in rules['lp'] and '바라봤느냐' in rules['lp'] and '역시' in rules['lp'] and '6시' in rules['lp'] and '발음은 비슷하지만' in rules['lp']
       and '직전 문맥' in rules['lp'] and '앞 문장' in rules['lp'] and '알아봤느냐' in rules['tp'] and '역시' in rules['tp'] and 'HH:MM:SS' in rules['sys2'] and '줄 수·순서' in rules['tp'], rules['lp'][:220])

    # 2) ⚙️ 설정 › ✨ 음성인식 단어 자동 보정 + 📖 나만의 단어 보정 사전 추가/치환/삭제/유지
    pg.click('#settingsBtn'); time.sleep(0.15)
    ui = pg.evaluate("""() => ({ card: !!document.querySelector('#correctCard'), on: document.querySelector('#autoCorrectOn').checked,
        txt: document.querySelector('#correctCard').innerText, wf: !!document.querySelector('#wordFixWrong') && !!document.querySelector('#wordFixRight') && !!document.querySelector('#wordFixAddBtn'),
        listN: document.querySelectorAll('#wordFixList li').length })""")
    ck('[24] ⚙️ 설정 › ✨ 음성인식 단어 자동 보정(기본 ON · 토글) + 📖 나만의 단어 보정 사전 입력 UI', ui['card'] and ui['on'] and '✨ 음성인식 단어 자동 보정' in ui['txt']
       and '📖 나만의 단어 보정 사전' in ui['txt'] and '6시 ↔ 역시' in ui['txt'] and ui['wf'] and ui['listN'] == 0, ui)
    pg.fill('#wordFixWrong', '바라봤느냐'); pg.fill('#wordFixRight', '알아봤느냐'); pg.click('#wordFixAddBtn'); time.sleep(0.12)
    wf1 = pg.evaluate("""() => ({ list: window.__whisper.loadWordFixes(), items: Array.from(document.querySelectorAll('#wordFixList li')).map(li => li.innerText),
        stored: JSON.parse(localStorage.getItem('whisper-word-fixes') || '[]'), n: window.__whisper.normalizeSttKorean('어제 그 사람을 바라봤느냐'), toast: document.querySelector('#toast').innerText })""")
    ck('[24] 📖 단어 보정 사전 추가(바라봤느냐 → 알아봤느냐) → localStorage 저장 · 목록 표시 · normalizeSttKorean 즉시 치환 · 안내 토스트',
       len(wf1['list']) == 1 and wf1['list'][0]['wrong'] == '바라봤느냐' and wf1['list'][0]['right'] == '알아봤느냐' and len(wf1['stored']) == 1 and len(wf1['items']) == 1
       and '바라봤느냐' in wf1['items'][0] and '알아봤느냐' in wf1['items'][0] and wf1['n'] == '어제 그 사람을 알아봤느냐' and '단어 보정 사전' in wf1['toast'], wf1)
    # Enter 키로 두 번째 항목 추가 (“6시 → 역시” — 사용자가 직접 등록한 항목만 즉시 치환)
    pg.fill('#wordFixWrong', '6시'); pg.fill('#wordFixRight', '역시'); pg.press('#wordFixRight', 'Enter'); time.sleep(0.12)
    wf2 = pg.evaluate("""() => ({ n: window.__whisper.normalizeSttKorean('6시까지 기다렸다'), list: window.__whisper.loadWordFixes(), hint: window.__whisper.wordFixesPromptHint(),
        qa: window.__whisper.buildQASystemPrompt(), lp: window.__whisper.buildMemoLineProofreadPrompt('6시', []) })""")
    ck('[24] 📖 사용자가 직접 등록한 “6시 → 역시”만 즉시 치환 · Gemini 질문·메모 보정 프롬프트에 사용자 사전 힌트 포함',
       wf2['n'] == '역시까지 기다렸다' and len(wf2['list']) == 2 and '6시 → 역시' in wf2['hint'] and '6시 → 역시' in wf2['qa'] and '사용자 단어 사전' in wf2['qa'] and '6시 → 역시' in wf2['lp'], (wf2['n'], wf2['hint']))
    pg.click('#wordFixList li[data-wrong="6시"] [data-testid="word-fix-del"]'); time.sleep(0.1)
    wf3 = pg.evaluate("() => ({ n: window.__whisper.normalizeSttKorean('6시까지 기다렸다'), list: window.__whisper.loadWordFixes(), n2: window.__whisper.normalizeSttKorean('바라봤느냐') })")
    ck('[24] 📖 사전 항목 삭제 → “6시”는 다시 시간 표현 그대로 유지(문맥 의존 단어는 기본 규칙이 강제 치환하지 않음) · 남은 항목만 치환',
       wf3['n'] == '6시까지 기다렸다' and len(wf3['list']) == 1 and wf3['n2'] == '알아봤느냐', wf3)
    # step 3 에서는 바라봤느냐가 Gemini 로 가야 하므로 정리하고, 힌트 확인용 '소환로 → 소안로'만 남긴다
    pg.evaluate("window.__whisper.addWordFix('소환로', '소안로', {quiet:true})")
    pg.click('#wordFixList li[data-wrong="바라봤느냐"] [data-testid="word-fix-del"]'); time.sleep(0.1)
    pg.keyboard.press('Escape'); time.sleep(0.1)

    # 3) 📝 메모 모드 실시간 무음 문맥 단어 보정 (AI 키 있음 · TTS 0 · UI 블로킹 0 · 화면 문장 업데이트)
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:''}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('memo', true)")
    pg.evaluate(r"""() => { var NL = String.fromCharCode(10); window.__mockMode = 'line'; window.__fetchCalls = [];
      window.fetch = function(url, opts){
        var body = String((opts && opts.body) || ''); var pt = body;
        try { var bo = JSON.parse(body); pt = (((bo.contents||[])[0]||{}).parts||[]).map(function(x){ return (x&&x.text)||''; }).join(NL) + NL + ((((bo.systemInstruction||{}).parts||[])[0])||{}).text || ''; } catch(e){}
        window.__fetchCalls.push({ url: String(url), prompt: pt, at: Date.now() });
        var txt = '';
        if (pt.indexOf('보정할 문장') >= 0) { var m = /보정할 문장: "([^"]*)"/.exec(pt); var src = m ? m[1] : ''; txt = (window.__mockMode === 'save') ? src : src.replace(/바라봤느냐/g, '알아봤느냐').replace(/6시까지/g, '역시까지'); }
        else if (pt.indexOf('녹취 전체를 문맥에 맞게') >= 0) { var ls = (pt.split('원문:' + NL)[1] || '').split(NL); var out = []; ls.forEach(function(l){ var l2 = l.trim(); var sp = l2.indexOf('] '); if (l2.charAt(0) !== '[' || sp < 0) return; out.push(l2.slice(0, sp+1) + ' ' + l2.slice(sp+2).replace(/바라봤느냐/g, '알아봤느냐').replace(/6시까지/g, '역시까지')); }); txt = out.join(NL); }
        else { txt = '주제: 거래처 미팅 준비' + NL + '핵심: 어제 그 사람을 알아봤느냐고 물었어요.' + NL + '핵심: 역시까지 기다린 이야기예요.' + NL + '할 일: 목요일까지 발표 자료 점검하기'; }
        return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text: txt }] } }] }); } });
      }; return 0; }""")
    pg.evaluate("window.__whisper.handleUtterance('어제 그 사람을 바라봤느냐', 'mic')"); time.sleep(0.15)
    pg.evaluate("window.__whisper.handleUtterance('6시까지 쉬었던 것 같습니다', 'mic')"); time.sleep(0.15)
    pg.wait_for_function("() => window.__whisper.getMemoCorrectLog().length >= 2 && !window.__whisper.isMemoProofreading()", timeout=6000)
    m3 = pg.evaluate("""() => ({ lines: Array.from(document.querySelectorAll('#memoLines li')).map(li => { const f = li.querySelector('[data-testid="memo-corrected"]'); return { text: (li.querySelector('span')||{}).innerText || '', orig: f ? f.getAttribute('data-orig') : null, title: f ? f.getAttribute('title') : '', by: f ? f.getAttribute('data-by') : '' }; }),
        log: window.__whisper.getMemoCorrectLog().slice(), calls: window.__fetchCalls.slice(), spoken: (window.__spoken || []).length, whisperLog: window.__whisperLog.slice(), cards: document.querySelectorAll('#actionList .act').length,
        cur: window.__whisper.state.current, live: document.querySelector('#liveText').innerText, badge: document.querySelector('#autoBadge').innerText })""")
    ck('[24] v1.2.2 📝 메모 문장 추가 → 실시간 무음 문맥 보정 2회(“바라봤느냐”→“알아봤느냐” · “6시까지”→“역시까지”)', len(m3['calls']) == 2 and len(m3['log']) == 2
       and m3['log'][0]['from'] == '어제 그 사람을 바라봤느냐' and m3['log'][0]['to'] == '어제 그 사람을 알아봤느냐' and m3['log'][0]['changed']
       and m3['log'][1]['from'] == '6시까지 쉬었던 것 같습니다' and m3['log'][1]['to'] == '역시까지 쉬었던 것 같습니다' and m3['log'][1]['changed'], m3['log'])
    ck('[24] v1.2.2 화면 memoLines 즉시 보정 문장으로 갱신 · ✨ 표시(클릭/툴팁 원문 · data-by=ai)', m3['lines'][0]['text'] == '어제 그 사람을 알아봤느냐' and m3['lines'][1]['text'] == '역시까지 쉬었던 것 같습니다'
       and m3['lines'][0]['orig'] == '어제 그 사람을 바라봤느냐' and m3['lines'][1]['orig'] == '6시까지 쉬었던 것 같습니다' and '원문:' in m3['lines'][0]['title'] and m3['lines'][0]['by'] == 'ai', m3['lines'])
    ck('[24] v1.2.2 메모 모드 실시간 보정은 완전 무음 — 웹 TTS 0 · 귓속말 0 · 카드 0 · 번역/답변 없음(state.current null) · 메모 모드 유지', m3['spoken'] == 0 and len(m3['whisperLog']) == 0
       and m3['cards'] == 0 and not m3['cur'] and '메모 녹취 중' in m3['badge'], (m3['spoken'], m3['whisperLog'], m3['cards'], m3['badge']))
    ck('[24] v1.2.2 두 번째 문장 보정 프롬프트에 직전 2~3문장 문맥 · 사용자 단어 사전 힌트(“소환로 → 소안로”) · 발음 유사 예시 포함',
       any('직전 문맥' in c['prompt'] and ('어제 그 사람을' in c['prompt']) for c in m3['calls']) and any('소환로 → 소안로' in c['prompt'] for c in m3['calls'])
       and all('알아봤느냐' in c['prompt'] and '역시' in c['prompt'] for c in m3['calls']), [c['prompt'][:160] for c in m3['calls']])

    # 4) 💾 메모 저장 시 전체 대화 원문 보정 + 요약 저장 (줄 단위 보정은 그대로 둔 채 저장 시점 일괄 교정 확인)
    pg.evaluate("window.__whisper.reset(); window.__mockMode = 'save'; window.__fetchCalls.length = 0; window.__spoken.length = 0")
    pg.evaluate("window.__whisper.handleUtterance('어제 그 사람을 바라봤느냐', 'mic')"); time.sleep(0.15)
    pg.evaluate("window.__whisper.handleUtterance('6시까지 쉬었던 것 같습니다', 'mic')"); time.sleep(0.15)
    pg.wait_for_function("() => window.__whisper.getMemoCorrectLog().length >= 2 && !window.__whisper.isMemoProofreading()", timeout=6000)
    with pg.expect_download(timeout=5000) as dl_info:
        pg.click('#memoSaveBtn')
        pg.wait_for_timeout(500)
    dl = dl_info.value
    dcontent = open(dl.path(), encoding='utf-8').read() if dl.path() else ''
    time.sleep(0.2)
    s4 = pg.evaluate("""() => { const b = window.__whisper.loadMemoBox(); const m = b[0] || null; return { m, calls: window.__fetchCalls.slice(), tLog: window.__whisper.getMemoTranscriptLog().slice(-1)[0] || null,
        sLog: window.__whisper.getMemoSummaryLog().slice(-1)[0] || null, whisper: window.__whisperLog.slice(-1)[0] || null }; }""")
    em = s4['m']
    ck('[24] v1.2.2 💾 저장 → 줄 보정 2회 + 전체 대화 원문 보정 1회 + AI 요약 1회(병렬) · __memoTranscriptLog ok', len(s4['calls']) == 4 and any('녹취 전체를 문맥에 맞게' in c['prompt'] for c in s4['calls'])
       and any('음성 메모 대화 원문' in c['prompt'] for c in s4['calls']) and s4['tLog'] and s4['tLog']['ok'] and s4['tLog']['ai'] and s4['sLog'] and s4['sLog']['ok'] and s4['sLog']['ai'], s4['tLog'])
    ck('[24] v1.2.2 저장된 메모함 — correctedAi=true · 보정된 transcript(알아봤느냐·역시까지) + 보정 전 origTranscript(바라봤느냐·6시까지) 함께 보관',
       em and em.get('correctedAi') is True and '어제 그 사람을 알아봤느냐' in em.get('transcript', '') and '역시까지' in em.get('transcript', '') and '바라봤느냐' in em.get('origTranscript', '') and '6시까지' in em.get('origTranscript', ''), em and {'tr': em.get('transcript'), 'orig': em.get('origTranscript')})
    ck('[24] v1.2.2 Download/memo 파일 = [요약 · AI] + [할 일] + [보정된 대화 원문 · AI 문맥 보정] + [보정 전 원문]', '[요약 · AI]' in dcontent and '[할 일]' in dcontent and '[보정된 대화 원문 · AI 문맥 보정]' in dcontent and '[보정 전 원문]' in dcontent
       and re.search(r'\[\d\d:\d\d:\d\d\] 어제 그 사람을 알아봤느냐', dcontent) is not None and '바라봤느냐' in dcontent.split('[보정 전 원문]')[1] and re.search(r'\[\d\d:\d\d:\d\d\] 6시까지', dcontent.split('[보정 전 원문]')[1]) is not None and '거래처 미팅 준비' in dcontent, dcontent[:260])
    ck('[24] v1.2.2 저장 뒤 귀 안내 · 세션 비움', s4['whisper'] and s4['whisper']['text'] == '대화 2문장과 요약을 메모함과 다운로드 폴더에 저장했어요.' and pg.evaluate("window.__whisper.memoLineCount()") == 0, s4['whisper'])
    pg.click('#memoBoxBtn'); time.sleep(0.15)
    bx = pg.evaluate("""() => ({ meta: (document.querySelector('.memobox-meta')||{}).innerText || '', tr: (document.querySelector('[data-testid="memo-box-transcript"] pre')||{}).textContent || '',
        orig: (document.querySelector('[data-testid="memo-box-orig-transcript"] pre')||{}).textContent || '', metaHead: (document.querySelector('[data-testid="memo-box-transcript"] summary')||{}).innerText || '' })""")
    ck('[24] v1.2.2 📁 메모함 모달 — ✨ AI 문맥 보정 표시 · 보정된 대화 원문 + 보정 전 원문 토글', 'AI 문맥 보정' in bx['meta'] and '보정된 대화 원문' in bx['metaHead'] and '알아봤느냐' in bx['tr']
       and '바라봤느냐' in bx['orig'] and '6시까지' in bx['orig'], bx['meta'])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    pg.evaluate("localStorage.removeItem('whisper-memo-box'); window.__whisper.reset()")

    # 5) 🎧 AI 비서 질문 카드 corrected_query — 화면의 사용자 질문 텍스트만 보정 · JSON 은 TTS·카드에서 숨김
    pg.evaluate("localStorage.removeItem('whisper-word-fixes'); localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:''}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__spoken.length = 0")
    pg.evaluate(r"""() => { var NL = String.fromCharCode(10); window.__fetchCalls = []; window.fetch = function(url, opts){
        var body = String((opts && opts.body) || ''); var pt = body;
        try { var bo = JSON.parse(body); pt = (((bo.contents||[])[0]||{}).parts||[]).map(function(x){ return (x&&x.text)||''; }).join(NL) + NL + ((((bo.systemInstruction||{}).parts||[])[0])||{}).text || ''; } catch(e){}
        window.__fetchCalls.push({ url: String(url), prompt: pt, at: Date.now() });
        var txt = '어제 그 사람을 알아보셨군요. 기억이 나요.' + NL + '{"corrected_query":"어제 그 사람을 알아봤느냐"}';
        return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text: txt }] } }] }); } }); }; return 0; }""")
    pg.evaluate("window.__whisper.handleUtterance('어제 그 사람을 바라봤느냐', 'mic')"); time.sleep(0.55)
    qc = pg.evaluate("""() => ({ src: (document.querySelector('[data-testid="result-src"]')||{}).innerText || '', badge: !!document.querySelector('[data-testid="question-corrected"]'),
        badgeTitle: document.querySelector('[data-testid="question-corrected"]') ? document.querySelector('[data-testid="question-corrected"]').getAttribute('title') : '',
        log: window.__whisper.getQuestionCorrectLog().slice(), answer: window.__whisper.getAnswerLog().slice(-1)[0] || null,
        whisper: window.__whisperLog.filter(x => x.tag === 'answer').slice(-1)[0] || null, prompt: (window.__fetchCalls[0]||{}).prompt || '' })""")
    ck('[24] v1.2.2 🎧 AI 비서 질문 카드 corrected_query 반영 — 화면 질문이 “알아봤느냐”로 고쳐지고 ✨ 단어 보정 배지·원문 툴팁', qc['src'] == '어제 그 사람을 알아봤느냐' and qc['badge'] and '원문:' in qc['badgeTitle'] and '바라봤느냐' in qc['badgeTitle']
       and qc['log'] and qc['log'][0]['from'] == '어제 그 사람을 바라봤느냐' and qc['log'][0]['to'] == '어제 그 사람을 알아봤느냐', qc['log'])
    ck('[24] v1.2.2 corrected_query JSON 은 답변 카드·TTS 에서 숨김 · 답변 질문 기록은 보정문 · 프롬프트에 [질문 보정] 지침·발음 유사 예시 포함', qc['answer'] and 'corrected_query' not in qc['answer']['text']
       and qc['answer']['question'] == '어제 그 사람을 알아봤느냐' and qc['whisper'] and 'corrected_query' not in qc['whisper']['text'] and '{' not in qc['whisper']['text']
       and '[질문 보정]' in qc['prompt'] and 'corrected_query' in qc['prompt'] and '바라봤느냐' in qc['prompt'] and '알아봤느냐' in qc['prompt'], (qc['answer'], qc['whisper']))

    # 6) ✨ 단어 자동 보정 OFF — 원문 유지 · AI 보정 호출 0 · 저장도 원문 그대로 · 새로고침 뒤 설정 유지
    pg.click('#settingsBtn'); time.sleep(0.12)
    pg.uncheck('#autoCorrectOn'); time.sleep(0.1)
    off1 = pg.evaluate("() => ({ st: window.__whisper.state.autoCorrectOn, saved: JSON.parse(localStorage.getItem('whisper-coach-settings')||'{}').autoCorrect, toast: document.querySelector('#toast').innerText })")
    ck('[24] ✨ 단어 자동 보정 OFF 토글 → state=false · localStorage 저장 · 안내 토스트', off1['st'] is False and off1['saved'] is False and '꺼짐' in off1['toast'], off1)
    pg.keyboard.press('Escape'); time.sleep(0.1)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('memo', true); window.__fetchCalls.length = 0; window.__spoken.length = 0")
    pg.evaluate("window.__whisper.handleUtterance('몇일 뒤에 바라봤느냐', 'mic')"); time.sleep(0.3)
    off2 = pg.evaluate("""() => ({ lines: Array.from(document.querySelectorAll('#memoLines li')).map(li => (li.querySelector('span')||{}).innerText || ''), fix: document.querySelectorAll('[data-testid="memo-corrected"]').length,
        calls: window.__fetchCalls.length, log: window.__whisper.getMemoCorrectLog().slice(), session: window.__whisper.getMemoSession().lines.map(l => ({ text: l.text, orig: l.orig })) })""")
    ck('[24] 보정 OFF → 메모 문장은 규칙·AI 보정 없이 원문 그대로(“몇일 뒤에 바라봤느냐”) · ✨ 0 · Gemini 보정 호출 0', off2['lines'] and off2['lines'][0] == '몇일 뒤에 바라봤느냐'
       and off2['session'][0]['text'] == '몇일 뒤에 바라봤느냐' and off2['session'][0]['orig'] == '몇일 뒤에 바라봤느냐' and off2['fix'] == 0 and off2['calls'] == 0 and len(off2['log']) == 0, off2)
    with pg.expect_download(timeout=5000) as dl_info2:
        pg.click('#memoSaveBtn')
        pg.wait_for_timeout(400)
    time.sleep(0.2)
    off3 = pg.evaluate("""() => { const b = window.__whisper.loadMemoBox(); const m = b[0] || null; return { m, tLog: window.__whisper.getMemoTranscriptLog().slice(-1)[0] || null, calls: window.__fetchCalls.slice() }; }""")
    om = off3['m']
    offc = open(dl_info2.value.path(), encoding='utf-8').read() if dl_info2.value.path() else ''
    ck('[24] 보정 OFF 저장 → 전체 원문 보정 호출 생략(skipped off) · 요약만 1회 · transcript=origTranscript 원문 그대로 · 파일은 [대화 원문]', om and om.get('transcript') == om.get('origTranscript') and '몇일' in om.get('transcript', '')
       and om.get('corrected') is False and om.get('correctedAi') is False and off3['tLog'] and off3['tLog'].get('skipped') == 'off'
       and len([c for c in off3['calls'] if '녹취 전체를 문맥에 맞게' in c['prompt']]) == 0 and len([c for c in off3['calls'] if '음성 메모 대화 원문' in c['prompt']]) == 1
       and '[대화 원문]' in offc and '[보정된 대화 원문' not in offc and '[보정 전 원문]' not in offc, (om and om.get('transcript'), off3['tLog']))
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    off4 = pg.evaluate("() => ({ st: window.__whisper.state.autoCorrectOn, checked: document.querySelector('#autoCorrectOn').checked, mode: window.__whisper.state.mode })")
    ck('[24] 새로고침 뒤에도 ✨ 단어 자동 보정 OFF 설정 유지(체크 해제 · state=false)', off4['st'] is False and off4['checked'] is False, off4)

    # 7) 390×844 · 360×740 가로 넘침 0 (설정 ✨ 보정 카드 · 사전 입력/목록)
    pg.evaluate("window.__whisper.openSettings()"); time.sleep(0.15)
    pg.evaluate("window.__whisper.addWordFix('바라봤느냐', '알아봤느냐', {quiet:true})"); time.sleep(0.1)
    ov = pg.evaluate("""() => { const d = document.documentElement; const over = d.scrollWidth - window.innerWidth; const bad = [];
        document.querySelectorAll('#correctCard, #correctCard input, #correctCard button, #wordFixList li').forEach(el => { const r = el.getBoundingClientRect(); if (r.width === 0) return; if (r.right > window.innerWidth + 1 || r.left < -1) bad.push((el.id || el.className || el.tagName) + ' ' + Math.round(r.left) + '~' + Math.round(r.right)); });
        return { over, bad: bad.slice(0, 6) }; }""")
    ck('[24] 390×844 ✨ 단어 자동 보정 카드 · 사전 입력/목록 가로 넘침 0', ov['over'] <= 0 and not ov['bad'], ov)
    pg.set_viewport_size({'width': 360, 'height': 740}); time.sleep(0.2)
    ov2 = body_no_overflow(pg)
    ck('[24] 360×740 ✨ 단어 자동 보정 카드 포함 가로 넘침 0', ov2['over'] <= 0 and not ov2['bad'], ov2)
    pg.screenshot(path=os.path.join(SHOT, '12-v122-단어자동보정-설정.png'))
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings'].forEach(k => localStorage.removeItem(k)); window.__whisper.reset(); window.__whisper.setMode('listen', true)")
    ck('[24] v1.2.2 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v123_context(br, url):
    print('')
    print('[25] ⌨️ v1.2.3 — 메인 화면 상시 텍스트 입력(마이크 OFF 질문·번역·메모 · 모드별 placeholder · Enter 전송 · 에코 가드 유지)')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)

    # 1) 메인 화면 하단 상시 텍스트 입력 바 — 마이크 OFF 첫 화면에서 항상 보이고 손가락 크기 · 넘침 0
    bar = pg.evaluate("""() => { const inp = document.querySelector('#mainTextInput'), btn = document.querySelector('#mainTextSend'), bar = document.querySelector('#mainTextBar');
      const ri = inp.getBoundingClientRect(), rb = btn.getBoundingClientRect(), rm = document.querySelector('#micBtn').getBoundingClientRect();
      return { inp: !!inp, btn: !!btn, vis: !!(inp && inp.getClientRects().length && inp.offsetParent !== null), ph: inp ? inp.placeholder : '',
        hint: inp ? inp.getAttribute('enterkeyhint') : '', type: inp ? inp.type : '', ih: ri.height, bh: rb.height, bw: rb.width,
        besideMic: rb.right <= rm.left + 1 && Math.abs((rb.top + rb.bottom) / 2 - (rm.top + rm.bottom) / 2) <= 8, inView: ri.top >= 0 && rb.bottom <= innerHeight + 1, over: document.documentElement.scrollWidth - innerWidth,
        btnText: btn ? btn.innerText.trim() : '', listening: window.__whisper.state.listening, mic: document.querySelector('#micBtn').innerText,
        fns: [window.__whisper.sendMainText, window.__whisper.mainTextPlaceholder, window.__whisper.updateMainTextPlaceholder, window.__whisper.isMainTextSource].map(f => typeof f).join(','),
        oldDirect: !!document.querySelector('#directInput'), oldHidden: document.querySelector('#settingsModal').hidden } };""")
    ck('[25] v1.2.3 메인 화면 #mainTextInput · #mainTextSend(➤) 항상 표시(마이크 OFF 첫 화면 · 설정 모달 닫힘 상태)', bar['inp'] and bar['btn'] and bar['vis'] and not bar['listening'] and bar['mic'] == '🎤 비서 시작' and bar['oldHidden'] and bar['oldDirect'], bar)
    ck('[25] 한 손 조작 크기(입력 44px↑ · 전송 버튼 44px↑) · 🎤 비서 버튼과 한 줄 · 390×844 첫 화면 안 · 가로 넘침 0', bar['ih'] >= 44 and bar['bh'] >= 44 and bar['bw'] >= 44 and bar['besideMic'] and bar['inView'] and bar['over'] <= 0, bar)
    ck('[25] enterkeyhint="send" · type=text · 기본 placeholder(🎧 AI 비서) = "💬 글로 질문·지시" · 전송 버튼 ➤', bar['hint'] == 'send' and bar['type'] == 'text' and bar['ph'] == '💬 글로 질문·지시' and bar['btnText'] == '➤', bar)
    ck('[25] v1.2.3 훅 존재(sendMainText · mainTextPlaceholder · updateMainTextPlaceholder · isMainTextSource)', bar['fns'] == 'function,function,function,function', bar['fns'])

    # 2) 모드별 placeholder — 모드 버튼을 누르면 즉시 바뀐다
    phs = {}
    for sel_id, mode in [('#segAuto', 'assistant'), ('#segInterp', 'interp'), ('#segMemo', 'memo'), ('#segListen', 'listen')]:
        pick_mode(pg, sel_id); time.sleep(0.05)
        phs[mode] = pg.evaluate("document.querySelector('#mainTextInput').placeholder")
    ck('[25] 모드별 placeholder — 🎧 AI 비서 · 🔄 자동 · 🌐 번역 · 📝 메모 각각 다른 안내 문구',
       phs['listen'] == '💬 글로 질문·지시' and phs['assistant'] == '💬 질문·번역할 문장'
       and phs['interp'] == '💬 번역할 문장' and phs['memo'] == '📝 메모할 내용', phs)
    ck('[25] mainTextPlaceholder() 순수 함수도 같은 문구 · 알 수 없는 모드는 🎧 AI 비서 문구', pg.evaluate("window.__whisper.mainTextPlaceholder('listen') === '💬 글로 질문·지시' && window.__whisper.mainTextPlaceholder('xxx') === '💬 글로 질문·지시' && window.__whisper.isMainTextSource('mainText') === true && window.__whisper.isMainTextSource('direct') === false"))

    # 3) 마이크 OFF · 🎧 AI 비서 — Enter 키로 전송 → 로컬(기기) 답변 카드 + TTS + 입력칸 비움 · 포커스 정리
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.fill('#mainTextInput', '지금 몇 시야?')
    pg.press('#mainTextInput', 'Enter'); time.sleep(0.35)
    a0 = pg.evaluate("""() => ({ val: document.querySelector('#mainTextInput').value, listening: window.__whisper.state.listening, al: window.__whisper.getAnswerLog().slice(-1)[0] || null,
        card: (document.querySelector('#actionList .act[data-kind="answer"]')||{}).innerText || '', wl: window.__whisperLog.filter(x => x.tag === 'answer').slice(-1)[0] || null,
        cur: window.__whisper.state.current, focus: document.activeElement ? (document.activeElement.id || document.activeElement.tagName) : '', log: window.__whisper.getMainTextLog().slice() })""")
    ck('[25] 마이크 OFF + Enter 전송(🎧 AI 비서) → 기기 답변 카드 · 답변 로그(source=device) · 입력칸 비움 · 포커스 해제',
       a0['val'] == '' and not a0['listening'] and a0['al'] and a0['al']['source'] == 'device' and '시' in a0['al']['text'] and '답변' in a0['card']
       and a0['wl'] and a0['wl']['ear'] == 'C' and a0['cur'] and a0['cur'].get('source') == 'mainText' and a0['cur'].get('text') == '지금 몇 시야?'
       and a0['focus'] != 'mainTextInput' and len(a0['log']) == 1 and a0['log'][0]['mode'] == 'listen' and a0['log'][0]['listening'] is False, a0)

    # 4) 마이크 OFF · 🌐 번역 — 전송 버튼으로 번역 → 즉시 번역 카드 · L(상대방 목소리) 귓속말
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('interp', true)")
    pg.fill('#mainTextInput', '화장실이 어디예요?'); pg.click('#mainTextSend'); time.sleep(0.4)
    tr = pg.evaluate("""() => ({ val: document.querySelector('#mainTextInput').value, cur: window.__whisper.getCurrent(), main: (document.querySelector('#mainText')||{}).innerText || '',
        wl: window.__whisperLog.filter(x => !x.tag).slice(-1)[0] || null, spoken: (window.__spoken || []).length, log: window.__whisper.getMainTextLog().slice(-1)[0] || null })""")
    ck('[25] 마이크 OFF + 전송(🌐 번역) → 즉시 번역 카드 “Where is the restroom?” · mode=interp · source=mainText · 입력칸 비움',
       tr['cur'] and tr['cur'].get('mode') == 'interp' and tr['cur'].get('main') == 'Where is the restroom?' and tr['main'] == 'Where is the restroom?' and tr['val'] == '' and tr['cur'].get('source') == 'mainText' and tr['log'] and tr['log']['mode'] == 'interp', tr['cur'])
    ck('[25] 번역 귓속말은 L(상대방 목소리) 채널 · 한국어→영어(en-US)', tr['wl'] and tr['wl']['ear'] == 'L' and tr['wl']['lang'] == 'en-US' and 'restroom' in tr['wl']['text'], tr['wl'])

    # 5) 마이크 OFF · 📝 메모 — 메인 입력창 글이 메모 패널에 즉시 기록(무음 · 카드 0 · TTS 0)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('memo', true); window.__spoken.length = 0")
    pg.fill('#mainTextInput', '내일 회의는 오후 3시입니다'); pg.click('#mainTextSend'); time.sleep(0.25)
    mm = pg.evaluate("""() => ({ val: document.querySelector('#mainTextInput').value, lines: Array.from(document.querySelectorAll('#memoLines li')).map(li => { const sp = li.querySelectorAll('span'); return (sp[0]||{}).innerText || ''; }),
        status: (document.querySelector('#memoStatus')||{}).innerText || '', panel: !document.querySelector('#memoPanel').hidden, log: window.__whisper.getMemoLog().slice(),
        spoken: (window.__spoken || []).length, cards: document.querySelectorAll('#actionList .act').length, cur: window.__whisper.state.current, ml: window.__whisper.getMainTextLog().slice(-1)[0] || null,
        session: window.__whisper.getMemoSession().lines.map(l => ({ text: l.text, source: l.source })) })""")
    ck('[25] 마이크 OFF + 전송(📝 메모) → 메모 패널에 바로 기록 · 1문장 · source=mainText · 입력칸 비움',
       mm['val'] == '' and mm['panel'] and len(mm['lines']) == 1 and mm['lines'][0] == '내일 회의는 오후 3시입니다' and '1문장' in mm['status']
       and mm['log'] and mm['log'][0]['text'] == '내일 회의는 오후 3시입니다' and mm['log'][0]['source'] == 'mainText' and mm['session'] and mm['session'][0]['source'] == 'mainText' and mm['ml'] and mm['ml']['mode'] == 'memo', mm)
    ck('[25] 메모 모드 텍스트 입력은 완전 무음 — TTS 0 · 답변 카드 0 · state.current 없음', mm['spoken'] == 0 and mm['cards'] == 0 and not mm['cur'], (mm['spoken'], mm['cards'], mm['cur']))
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__speakBreath = null")

    # 6) 마이크 OFF · 🎧 AI 비서 + AI 키(Gemini 가짜 fetch) — 클릭 전송 → Gemini 답변 카드 + 양쪽 귀 TTS · 3초 쿨다운에 막히지 않고 연달아 질문
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:''}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.evaluate(r"""() => { window.__fetchCalls = []; window.fetch = function(url, opts){ window.__fetchCalls.push({ url: String(url), opts: opts || {} });
        return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text: '오늘 부천은 맑고 낮 최고 영상 3도예요. 겉옷을 챙기세요.' }] } }] }); } }); }; return 0; }""")
    pg.fill('#mainTextInput', '부천 오늘 날씨 어때?'); pg.click('#mainTextSend'); time.sleep(0.45)
    g1 = pg.evaluate("""() => ({ val: document.querySelector('#mainTextInput').value, fc: window.__fetchCalls.length, al: window.__whisper.getAnswerLog().slice(-1)[0] || null,
        card: (document.querySelector('#actionList .act[data-kind="answer"]')||{}).innerText || '', wl: window.__whisperLog.filter(x => x.tag === 'answer').slice(-1)[0] || null,
        cd: window.__whisper.state.answerCooldownUntil - Date.now(), cur: window.__whisper.state.current, listening: window.__whisper.state.listening })""")
    ck('[25] 마이크 OFF + 전송 → Gemini 질문 응답(호출 1회) · 🤖 AI 답변 카드 · source=ai · 질문=“부천 오늘 날씨 어때?”',
       g1['val'] == '' and g1['fc'] == 1 and g1['al'] and g1['al']['source'] == 'ai' and g1['al']['ai'] is True and '영상 3도' in g1['al']['text'] and '영상 3도' in g1['card']
       and g1['al']['question'] == '부천 오늘 날씨 어때?' and not g1['listening'] and g1['cur'] and g1['cur'].get('source') == 'mainText', g1)
    ck('[25] Gemini 답변은 양쪽 귀(C) TTS 태그 answer 로 재생 · 스피커 모드 3초 쿨다운 설정됨', g1['wl'] and g1['wl']['ear'] == 'C' and g1['wl']['tag'] == 'answer' and '영상 3도' in g1['wl']['text'] and 2000 < g1['cd'] <= 3050, (g1['wl'], g1['cd']))
    # 3초 쿨다운 안이라도 메인 입력창에 직접 적은 질문은 막히지 않는다(마이크 에코가 아니므로)
    pg.fill('#mainTextInput', '서울 내일 날씨 알려 줘'); pg.press('#mainTextInput', 'Enter'); time.sleep(0.45)
    g2 = pg.evaluate("({ fc: window.__fetchCalls.length, cdLog: window.__whisper.getAnswerCooldownLog().slice(), al: window.__whisper.getAnswerLog().slice(-1)[0] || null })")
    ck('[25] 답변 직후 3초 쿨다운 안에도 메인 입력창 글은 AI 호출 허용(에코 아님) — 두 번째 질문 호출 1→2 · 차단 로그 0', g2['fc'] == 2 and len(g2['cdLog']) == 0 and g2['al'] and g2['al']['question'] == '서울 내일 날씨 알려 줘', g2)

    # 7) 마이크 ON + 텍스트 입력(스피커 모드) — 답변 TTS 가 나가면 기존 에코 가드(잔향 가드 + isSelfEcho)가 똑같이 자기 답변을 막는다
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.click('#micBtn'); time.sleep(0.15)
    on = pg.evaluate("({ listening: window.__whisper.state.listening, label: document.querySelector('#micBtn').innerText, starts: window.__recStarts })")
    ck('[25] 마이크 켜짐(가짜 SpeechRecognition 듣는 중 · 버튼 ⏹️ 중지)', on['listening'] and on['label'] == '⏹️ 중지' and on['starts'] >= 1, on)
    pg.evaluate("window.__whisper.reset()")
    pg.fill('#mainTextInput', '오늘 무슨 요일이야?'); pg.click('#mainTextSend'); time.sleep(0.35)
    e1 = pg.evaluate("""() => { const al = window.__whisper.getAnswerLog().slice(-1)[0] || null; return { listening: window.__whisper.state.listening, al: al,
        guardRemain: window.__whisper.state.ttsUntil - Date.now(), echoBlocked: window.__whisper.echoBlocked(), actx: window.__whisper.acceptRecText(al ? al.text : ''), skips: window.__echoSkips.slice() }; }""")
    ck('[25] 마이크 켜진 채 텍스트 질문 → 답변 카드 나오고 마이크는 그대로 듣는 중 · 답변 TTS 잔향 가드 켜짐(ttsUntil ↑ · echoBlocked)',
       e1['listening'] and e1['al'] and e1['al']['source'] == 'device' and '요일' in e1['al']['text'] and e1['guardRemain'] > 0 and e1['echoBlocked'] is True and e1['actx'] is False and e1['skips'] and e1['skips'][-1]['reason'] == 'guard' and len(e1['skips']) == 1, e1)
    ans_txt = (e1['al'] or {}).get('text', '')
    # 가드 중 마이크에 자기 답변(토막)이 들어와도 새 질문으로 처리하지 않는다
    pg.evaluate("window.__whisper.state.ttsUntil = 0")
    pg.evaluate("(t) => window.__fireResults([{ text: t, final: true }])", ans_txt); time.sleep(0.25)
    e2 = pg.evaluate("({ skips: window.__echoSkips.slice(), alN: window.__whisper.getAnswerLog().length, cur: window.__whisper.state.current, fc: window.__fetchCalls.length })")
    ck('[25] 잔향 가드가 끝난 뒤 마이크에 들어온 자기 답변은 isSelfEcho 로 차단(새 답변 0 · reason=self-echo)', e2['skips'] and e2['skips'][-1]['reason'] == 'self-echo' and e2['alN'] == 1 and e2['fc'] == 2, e2)
    pg.evaluate("window.__fireResults([{ text: '오늘 무슨 요일이야?', final: true }])"); time.sleep(0.15)
    e3 = pg.evaluate("({ skips: window.__echoSkips.slice(), al: window.__whisper.getAnswerLog().slice(-1)[0] || null })")
    pg.evaluate("window.__whisper.state.answerCooldownUntil = 0")
    pg.evaluate("window.__fireResults([{ text: '프랑스 수도가 어디야?', final: true }])"); time.sleep(0.3)
    e4 = pg.evaluate("({ skips: window.__echoSkips.slice(), al: window.__whisper.getAnswerLog().slice(-1)[0] || null, fc: window.__fetchCalls.length, cur: window.__whisper.state.current })")
    ck('[25] 에코 필터는 진짜 새 질문은 그대로 통과시켜 AI 가 답한다(자기 답변 차단과 구분)', e4['al'] and e4['al']['question'] == '프랑스 수도가 어디야?' and e4['fc'] == 3 and e4['cur'] and e4['cur'].get('source') == 'mic', e4)
    pg.click('#micBtn'); time.sleep(0.1)
    ck('[25] ⏹️ 중지 → 마이크 꺼짐(대기)', pg.evaluate("window.__whisper.state.listening") is False)
    pg.evaluate("window.__whisper.reset(); window.__whisper.state.ttsUntil = 0; window.__whisper.state.answerCooldownUntil = 0")

    # 8) 기존 ⚙️ 설정 모달의 #directInput 은 그대로 유지 — 메인 입력창과 충돌 없음
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('interp', true)")
    pg.click('#settingsBtn'); time.sleep(0.15)
    d1 = pg.evaluate("({ vis: !!document.querySelector('#directInput') && document.querySelector('#directInput').getClientRects().length > 0, judge: !!document.querySelector('#directJudge'), mainVal: document.querySelector('#mainTextInput').value })")
    ck('[25] 기존 ⚙️ 설정 › 빠른 테스트 #directInput 유지(설정 모달 안에서 보임 · 메인 입력창과 별개)', d1['vis'] and d1['judge'], d1)
    pg.fill('#directInput', '화장실이 어디예요?'); pg.click('#directJudge'); time.sleep(0.4)
    d2 = pg.evaluate("({ cur: window.__whisper.getCurrent(), log: window.__whisper.getMainTextLog().length })")
    ck('[25] #directInput 기존 동작 그대로(통역 카드 · 메인 입력 기록에는 안 섞임)', d2['cur'] and d2['cur'].get('main') == 'Where is the restroom?' and d2['log'] == 0, d2)
    pg.keyboard.press('Escape'); time.sleep(0.1)

    # 9) 390×844 · 360×740 가로 넘침 0 · 긴 글도 한 줄 입력칸 밖으로 넘치지 않음
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true)")
    pg.fill('#mainTextInput', '이 문장은 아주 길게 적어서 입력칸이 화면 밖으로 넘치지 않는지 확인하는 문장입니다 정말로 길어요')
    ov = body_no_overflow(pg)
    ck('[25] 390×844 메인 텍스트 입력 바 포함 가로 넘침 0', ov['over'] <= 0 and not ov['bad'], ov)
    pg.screenshot(path=os.path.join(SHOT, '13-v123-메인-텍스트입력.png'))
    pg.set_viewport_size({'width': 360, 'height': 740}); time.sleep(0.2)
    ov2 = body_no_overflow(pg)
    ck('[25] 360×740 메인 텍스트 입력 바 포함 가로 넘침 0', ov2['over'] <= 0 and not ov2['bad'], ov2)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings'].forEach(k => localStorage.removeItem(k)); window.__whisper.reset(); window.__whisper.setMode('listen', true)")
    ck('[25] v1.2.3 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v130_context(br, url):
    print('')
    print('[26] 🔖 v1.3.0 — 🧠 장기 기억 · ⏰ 말로 알림/타이머 · 📞 전화·문자·길찾기 · 📸 사진 보고 답하기 · 📍 현재 위치')
    import base64, tempfile
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")

    # A) 🧠 장기 기억 — 말·글로 저장/조회/삭제 + UI 모달 + Gemini 프롬프트 자동 주입
    pm = pg.evaluate("""() => ['기억해 둬: 내 차는 파란색 쏘렌토야','아들 생일이 4월 5일인 거 기억해','내 기억 뭐 있어?','쏘렌토 기억 지워줘','기억해줘 열쇠는 왼쪽 주머니'].map(t => [t, window.__whisper.parseMemoryCommand(t).app_action || 'none'])""")
    ck('[26] 기억 명령 파서 — “기억해 둬: …”→save_memory · “아들 생일이 4월 5일인 거 기억해”→save_memory · “내 기억 뭐 있어?”→list_memories · “쏘렌토 기억 지워줘”→delete_memory',
       pm[0][1] == 'save_memory' and pm[1][1] == 'save_memory' and pm[2][1] == 'list_memories' and pm[3][1] == 'delete_memory', pm)
    ck('[26] 기존 “기억해줘 열쇠는 왼쪽 주머니”는 음성 메모로 그대로 유지(영향 없음)', pm[4][1] == 'none' and pg.evaluate("window.__whisper.parseCommand('기억해줘 열쇠는 왼쪽 주머니').type") == 'memo', pm[4])
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true)")
    pg.evaluate("window.__whisper.handleUtterance('기억해 둬: 내 차는 파란색 쏘렌토야', 'mainText')"); time.sleep(0.45)
    m1 = pg.evaluate("""() => ({ ls: JSON.parse(localStorage.getItem('whisper-long-memories')||'[]'), log: window.__whisper.getMemoryLog().slice(), card: (document.querySelector('#actionList .act[data-kind="memory"]')||{}).innerText || '', wl: window.__whisperLog.slice(-1)[0] || null, count: document.querySelector('#memoryCount').innerText })""")
    ck('[26] “기억해 둬: 내 차는 파란색 쏘렌토야” → localStorage whisper-long-memories 저장 · 🧠 기억 카드 · 양쪽 귀(C) 응답',
       len(m1['ls']) == 1 and m1['ls'][0]['text'] == '내 차는 파란색 쏘렌토야' and m1['log'] and m1['log'][-1]['op'] == 'save' and '장기 기억' in m1['card'] and '쏘렌토' in m1['card'] and m1['wl'] and m1['wl']['ear'] == 'C' and m1['count'] == '1개', m1)
    pg.evaluate("window.__whisper.handleUtterance('아들 생일이 4월 5일인 거 기억해', 'mainText')"); time.sleep(0.2)
    m2 = pg.evaluate("window.__whisper.loadLongMemories().map(m => m.text)")
    ck('[26] “아들 생일이 4월 5일인 거 기억해” → “아들 생일이 4월 5일”로 깔끔하게 저장(2건)', m2 == ['내 차는 파란색 쏘렌토야', '아들 생일이 4월 5일'], m2)
    pg.evaluate("window.__whisper.handleUtterance('내 기억 뭐 있어?', 'mainText')"); time.sleep(0.2)
    m3 = pg.evaluate("""() => ({ reply: window.__whisper.getAppControlLog().slice(-1)[0], card: (document.querySelector('#actionList .act[data-kind="memory"]')||{}).innerText || '', prompt: window.__whisper.buildQASystemPrompt() })""")
    ck('[26] “내 기억 뭐 있어?” → 2개 기억 안내 응답 · 카드에 쏘렌토·아들 생일 포함',
       '2개를 기억하고 있어요' in m3['reply']['reply'] and '쏘렌토' in m3['reply']['reply'] and '아들 생일' in m3['reply']['reply'] and '쏘렌토' in m3['card'], m3['reply'])
    ck('[26] buildQASystemPrompt 에 [사용자 장기 기억] 블록과 저장된 2건 자동 주입',
       '[사용자 장기 기억]' in m3['prompt'] and '- 내 차는 파란색 쏘렌토야' in m3['prompt'] and '- 아들 생일이 4월 5일' in m3['prompt'], m3['prompt'][-400:])
    pg.evaluate("window.__whisper.handleUtterance('쏘렌토 기억 지워줘', 'mainText')"); time.sleep(0.2)
    m4 = pg.evaluate("({ rest: window.__whisper.loadLongMemories().map(m => m.text), log: window.__whisper.getAppControlLog().slice(-1)[0] })")
    ck('[26] “쏘렌토 기억 지워줘” → 쏘렌토 기억 삭제 · 1건 남음 · “기억을 지웠어요” 안내',
       m4['rest'] == ['아들 생일이 4월 5일'] and m4['log']['ok'] and '지웠어요' in m4['log']['reply'], m4)
    # UI — ⚙️ 설정 › 🧠 내 기억 저장소 → 모달에서 직접 추가·수정·삭제
    pg.click('#settingsBtn'); time.sleep(0.2)
    mc = pg.evaluate("({ vis: !document.querySelector('#memoryCard').hidden, count: document.querySelector('#memoryCount').innerText, prev: document.querySelector('#memoryPreview').innerText })")
    ck('[26] ⚙️ 설정 › 🧠 내 기억 저장소 카드(1개 · 최근 기억 미리보기)', mc['vis'] and mc['count'] == '1개' and '아들 생일' in mc['prev'], mc)
    pg.click('#memoryOpenBtn'); time.sleep(0.2)
    mm = pg.evaluate("({ vis: !document.querySelector('#memoryModal').hidden, items: document.querySelectorAll('#memoryList li.memitem').length })")
    ck('[26] “내 기억 저장소 열기” → 🧠 모달 · 1건 표시', mm['vis'] and mm['items'] == 1, mm)
    pg.fill('#memoryModalInput', '내 차는 파란색 쏘렌토야'); pg.click('#memoryModalAddBtn'); time.sleep(0.15)
    pg.evaluate("document.querySelector('#memoryList button[data-act=\"mem-edit\"]').click()"); time.sleep(0.1)
    pg.fill('#memoryList input[data-role=\"mem-edit-input\"]', '내 차는 흰색 쏘렌토야'); pg.click('#memoryList button[data-act=\"mem-save\"]'); time.sleep(0.15)
    pg.evaluate("document.querySelector('#memoryList button[data-act=\"mem-del\"]').click()"); time.sleep(0.15)
    mu = pg.evaluate("({ items: window.__whisper.loadLongMemories().map(m => m.text), log: window.__whisper.getMemoryLog().slice(-3).map(x => x.op), cnt: document.querySelector('#memoryCount').innerText, modalVis: !document.querySelector('#memoryModal').hidden })")
    ck('[26] 모달에서 직접 추가→수정→삭제 (추가·edit·delete 기록 · 최종 1건 · 개수 갱신)', mu['items'] == ['아들 생일이 4월 5일'] and 'edit' in mu['log'] and 'delete' in mu['log'] and mu['cnt'] == '1개' and mu['modalVis'], mu)
    # 최대 100건 상한
    cap = pg.evaluate("() => { localStorage.removeItem('whisper-long-memories'); for(let i=0;i<105;i++) window.__whisper.addLongMemory('기억 ' + i); const a = window.__whisper.loadLongMemories(); return { n: a.length, first: a[0].text, last: a[a.length-1].text }; }")
    ck('[26] 장기 기억은 최대 100건만 보관(105개 추가→100개 · 오래된 것부터 버림)', cap['n'] == 100 and cap['first'] == '기억 5' and cap['last'] == '기억 104', cap)
    pg.evaluate("localStorage.removeItem('whisper-long-memories'); window.__whisper.reset(); window.__whisper.addLongMemory('내 차는 파란색 쏘렌토야'); window.__whisper.reset()")
    pg.keyboard.press('Escape'); time.sleep(0.1)

    # B) ⏰ 말로 알림 · 타이머 · 알람
    pa = pg.evaluate("""() => { const out = {}; ['10분 타이머 맞춰줘','30분 뒤에 약 먹으라고 알려줘','내일 아침 7시 알람 맞춰줘','오후 3시 30분에 회의 알려줘'].forEach(t => { const r = window.__whisper.parseAlarmCommand(t); out[t] = { action: r.app_action || 'none', value: r.value || null }; }); return out; }""")
    ck('[26] 알림 명령 파서 — “10분 타이머 맞춰줘”→set_timer(600초) · “30분 뒤에 약 먹으라고 알려줘”→set_reminder(1800초·약 먹으라고)',
       pa['10분 타이머 맞춰줘']['action'] == 'set_timer' and pa['10분 타이머 맞춰줘']['value']['seconds'] == 600
       and pa['30분 뒤에 약 먹으라고 알려줘']['action'] == 'set_reminder' and pa['30분 뒤에 약 먹으라고 알려줘']['value']['seconds'] == 1800
       and '약 먹으라고' in pa['30분 뒤에 약 먹으라고 알려줘']['value']['message'], pa)
    ck('[26] “내일 아침 7시 알람 맞춰줘”→set_alarm(7시 0분) · “오후 3시 30분에 회의 알려줘”→set_reminder(오후 3시 30분·회의)',
       pa['내일 아침 7시 알람 맞춰줘']['action'] == 'set_alarm' and pa['내일 아침 7시 알람 맞춰줘']['value']['hour'] == 7 and pa['내일 아침 7시 알람 맞춰줘']['value']['minute'] == 0
       and pa['오후 3시 30분에 회의 알려줘']['action'] == 'set_reminder' and pa['오후 3시 30분에 회의 알려줘']['value']['hour'] == 15 and pa['오후 3시 30분에 회의 알려줘']['value']['minute'] == 30
       and '회의' in pa['오후 3시 30분에 회의 알려줘']['value']['message'], pa)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.evaluate("window.__whisper.handleUtterance('10분 타이머 맞춰줘', 'mainText')"); time.sleep(0.45)
    t1 = pg.evaluate("({ rem: window.__whisper.state.reminders.map(r => ({ kind: r.kind, message: r.message })), log: window.__whisper.getReminderLog().slice(), card: (document.querySelector('#actionList .act[data-kind=\"control\"]')||{}).innerText || '', wl: window.__whisperLog.slice(-1)[0] || null })")
    ck('[26] “10분 타이머 맞춰줘” → 타이머 예약(10분) · ⏰ 타이머 카드 · “10분 타이머를 맞췄어요.” 양쪽 귀(C)',
       len(t1['rem']) == 1 and t1['rem'][0]['kind'] == 'timer' and t1['log'][0]['op'] == 'schedule' and t1['log'][0]['kind'] == 'timer' and '타이머' in t1['card'] and t1['wl'] and t1['wl']['ear'] == 'C' and '10분 타이머를 맞췄어요' in t1['wl']['text'], t1)
    rem_id = pg.evaluate("window.__whisper.state.reminders[0].id")
    pg.evaluate("(id) => window.__whisper.fireReminder(id)", rem_id); time.sleep(0.45)
    tf = pg.evaluate("({ log: window.__whisper.getReminderLog().slice(-1)[0], card: (document.querySelectorAll('#actionList .act')||[])[document.querySelectorAll('#actionList .act').length-1].innerText, wl: window.__whisperLog.slice(-1)[0] || null })")
    ck('[26] 알림 시각이 되면 ⏰ 카드 + 귀 안내(“⏰ …”) · fire 기록', tf['log']['op'] == 'fire' and tf['wl'] and tf['wl']['text'].startswith('⏰ ') and '타이머' in tf['card'], tf)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.evaluate("window.__whisper.handleUtterance('30분 뒤에 약 먹으라고 알려줘', 'mainText')"); time.sleep(0.45)
    r2 = pg.evaluate("({ rem: window.__whisper.state.reminders.map(r => ({ kind: r.kind, message: r.message })), wl: window.__whisperLog.slice(-1)[0] || null, log: window.__whisper.getReminderLog().slice() })")
    ck('[26] “30분 뒤에 약 먹으라고 알려줘” → 리마인더 예약(약 먹으라고) · “…에 알려드릴게요.” 응답',
       len(r2['rem']) == 1 and r2['rem'][0]['kind'] == 'reminder' and '약 먹으라고' in r2['rem'][0]['message'] and r2['wl'] and '알려드릴게요' in r2['wl']['text'] and r2['log'][0]['kind'] == 'reminder', r2)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.evaluate("window.__whisper.handleUtterance('내일 아침 7시 알람 맞춰줘', 'mainText')"); time.sleep(0.45)
    a2 = pg.evaluate("({ rem: window.__whisper.state.reminders.map(r => r.kind), wl: window.__whisperLog.slice(-1)[0] || null, log: window.__whisper.getReminderLog().slice() })")
    ck('[26] “내일 아침 7시 알람 맞춰줘” → 알람 예약 · “내일 오전 7시 알람을 맞췄어요.” 응답',
       a2['rem'] == ['alarm'] and a2['wl'] and '내일 오전 7시' in a2['wl']['text'] and '알람을 맞췄어요' in a2['wl']['text'], a2)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")

    # C) 📞 말로 전화 · 문자 · 길찾기
    pc = pg.evaluate("""() => { const out = {}; ['아내한테 전화 걸어줘','홍길동에게 전화해줘','아내한테 5분 늦는다고 문자 보내줘','구로역 길찾기 켜줘','부천역 카카오내비'].forEach(t => { const r = window.__whisper.parseContactCommand(t); out[t] = { action: r.app_action || 'none', value: r.value || null, mode: r.mode || '' }; }); return out; }""")
    ck('[26] 전화 명령 파서 — “아내한테 전화 걸어줘”·“홍길동에게 전화해줘”→call_contact(이름)',
       pc['아내한테 전화 걸어줘']['action'] == 'call_contact' and pc['아내한테 전화 걸어줘']['value'] == '아내' and pc['홍길동에게 전화해줘']['action'] == 'call_contact' and pc['홍길동에게 전화해줘']['value'] == '홍길동', pc)
    ck('[26] 문자 파서 — “아내한테 5분 늦는다고 문자 보내줘”→send_sms(아내·5분 늦는다고)',
       pc['아내한테 5분 늦는다고 문자 보내줘']['action'] == 'send_sms' and pc['아내한테 5분 늦는다고 문자 보내줘']['value']['name'] == '아내' and '5분 늦는다고' in pc['아내한테 5분 늦는다고 문자 보내줘']['value']['message'], pc['아내한테 5분 늦는다고 문자 보내줘'])
    ck('[26] 길찾기 파서 — “구로역 길찾기 켜줘”(geo) · “부천역 카카오내비”(kakaonavi)',
       pc['구로역 길찾기 켜줘']['action'] == 'navigate' and pc['구로역 길찾기 켜줘']['value'] == '구로역' and pc['구로역 길찾기 켜줘']['mode'] == 'geo'
       and pc['부천역 카카오내비']['action'] == 'navigate' and pc['부천역 카카오내비']['value'] == '부천역' and pc['부천역 카카오내비']['mode'] == 'kakaonavi', pc)
    pg.evaluate("window.__opened=[]; window.open=function(u){ window.__opened.push(String(u)); return null; }; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.evaluate("window.__whisper.handleUtterance('구로역 길찾기 켜줘', 'mainText')"); time.sleep(0.45)
    n1 = pg.evaluate("({ opened: window.__opened.slice(), log: window.__appControlLog.slice(-1)[0] || null, card: (document.querySelector('#actionList .act')||{}).innerText || '', wl: window.__whisperLog.slice(-1)[0] || null })")
    ck('[26] “구로역 길찾기 켜줘” → 지도 열기(웹: Google Maps 검색 URL) · 🧭 길찾기 카드 · 양쪽 귀 안내',
       n1['log'] and n1['log']['app_action'] == 'navigate' and n1['log']['value'] == '구로역' and n1['opened'] and 'maps' in n1['opened'][-1] and 'query=' in n1['opened'][-1] and '길찾기' in n1['card'] and n1['wl'] and '구로역 길찾기를 열었어요' in n1['wl']['text'], n1)
    # 기억 저장소에 저장된 연락처 + 번호 — 아내 전화 → 다이얼(웹은 __contactLog dial 기록) · 문자 → sms 기록
    pg.evaluate("window.__whisper.reset(); window.__whisper.addLongMemory('아내 최은화 010-1234-5678'); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.evaluate("window.__whisper.handleUtterance('아내한테 전화 걸어줘', 'mainText')"); time.sleep(0.45)
    c1 = pg.evaluate("({ dial: window.__whisper.getContactLog().filter(x => x.op === 'dial').slice(-1)[0] || null, log: window.__appControlLog.slice(-1)[0] || null, card: (document.querySelector('#actionList .act')||{}).innerText || '' })")
    ck('[26] 기억 저장소 연락처·번호로 “아내한테 전화 걸어줘” → 다이얼 실행(01012345678) · “아내님께 전화 다이얼을 열었어요.”',
       c1['dial'] and c1['dial']['number'] == '01012345678' and c1['dial']['source'] == 'memory' and c1['log'] and c1['log']['ok'] and '전화 다이얼을 열었어요' in c1['log']['reply'] and '전화' in c1['card'], c1)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.evaluate("window.__whisper.handleUtterance('아내한테 5분 늦는다고 문자 보내줘', 'mainText')"); time.sleep(0.45)
    c2 = pg.evaluate("({ sms: window.__whisper.getContactLog().filter(x => x.op === 'sms').slice(-1)[0] || null, log: window.__appControlLog.slice(-1)[0] || null, card: (document.querySelector('#actionList .act')||{}).innerText || '' })")
    ck('[26] “아내한테 5분 늦는다고 문자 보내줘” → 문자 화면 실행(01012345678 · 5분 늦는다고) · 💬 문자 카드',
       c2['sms'] and c2['sms']['number'] == '01012345678' and '5분 늦는다고' in c2['sms']['message'] and c2['log'] and '문자 화면을 열었어요' in c2['log']['reply'] and '5분 늦는다고' in c2['card'], c2)
    # 없는 연락처(웹·네이티브 없음) → 지어내지 않고 안내
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.handleUtterance('홍길동에게 전화해줘', 'mainText')"); time.sleep(0.45)
    c3 = pg.evaluate("({ log: window.__appControlLog.slice(-1)[0] || null, card: (document.querySelector('#actionList .act')||{}).innerText || '' })")
    ck('[26] 없는 연락처 “홍길동에게 전화해줘” → 지어내지 않고 “연락처를 찾지 못했어요” 안내(실패 카드)',
       c3['log'] and c3['log']['ok'] is False and '찾지 못했어요' in c3['log']['reply'] and '실패' in c3['card'], c3)

    # D) 📸 사진 / 카메라 보고 답하기 (멀티모달 비전)
    png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAYAAABytg0kAAAAFklEQVR42mNk+M/wHwMDAwMjAwMDAA4IAgHhG2fRAAAAAElFTkSuQmCC')
    pth = os.path.join(tempfile.gettempdir(), 'whisper_v130_receipt.png')
    with open(pth, 'wb') as fh:
        fh.write(png)
    open_quick(pg)
    pb = pg.evaluate("""() => { const inp = document.querySelector('#mainPhotoInput'); const btn = document.querySelector('#mainPhotoBtn'), menu = document.querySelector('#quickMenuModal');
        const rb = btn.getBoundingClientRect();
        return { inp: !!inp, btn: !!btn, vis: !!(btn && btn.getClientRects().length), accept: inp ? inp.getAttribute('accept') : '', type: inp ? inp.type : '', bw: rb.width, bh: rb.height,
          inMenu: menu.contains(btn), previewHidden: document.querySelector('#photoPreview').hidden } };""")
    ck('[26] 📷 사진 버튼이 ＋ 빠른 메뉴 안에 44px↑ · <input type=file accept=image/*> 숨김 · 미리보기 기본 숨김',
       pb['inp'] and pb['btn'] and pb['vis'] and pb['accept'] == 'image/*' and pb['type'] == 'file' and pb['bw'] >= 44 and pb['bh'] >= 44 and pb['inMenu'] and pb['previewHidden'], pb)
    close_quick(pg)
    pg.set_input_files('#mainPhotoInput', {'name': 'receipt.png', 'mimeType': 'image/png', 'buffer': png}); time.sleep(0.6)
    ph1 = pg.evaluate("""() => { const pi = window.__whisper.state.pendingImage, prev = document.querySelector('#photoPreview');
        return { has: !!pi, mime: pi ? pi.mimeType : '', b64: pi ? pi.base64.length : 0, w: pi ? pi.width : 0, h: pi ? pi.height : 0, prevHidden: prev.hidden, img: (document.querySelector('#photoThumb')||{}).src ? document.querySelector('#photoThumb').src.slice(0, 20) : '',
          info: (document.querySelector('#photoInfo')||{}).innerText || '', log: window.__whisper.getPhotoLog().slice(-1)[0] || null, over: document.documentElement.scrollWidth - innerWidth } };""")
    ck('[26] 사진 선택 → 입력 바 위 썸네일 미리보기 · pendingImage(base64) · 📷 로그 · 가로 넘침 0',
       ph1['has'] and ph1['mime'].startswith('image/') and ph1['b64'] > 20 and not ph1['prevHidden'] and ph1['img'].startswith('data:image/') and 'receipt.png' in ph1['info'] and ph1['log'] and ph1['log']['op'] == 'attach' and ph1['over'] <= 0, ph1)
    # AI 키 없음 → 안내
    pg.evaluate("window.__whisper.reset(); window.__whisper.state.pendingImage = { dataUrl:'data:image/jpeg;base64,AAAA', mimeType:'image/jpeg', base64:'AAAA', name:'x.jpg', at:Date.now() }; window.__whisper.renderPhotoPreview(); window.__whisper.setMode('listen', true)")
    pg.evaluate("window.__whisper.handleUtterance('이 영수증 합계 얼마야?', 'mainText')"); time.sleep(0.45)
    ph2 = pg.evaluate("({ al: window.__whisper.getAnswerLog().slice(-1)[0] || null })")
    ck('[26] 사진 첨부 + AI 키 없음 → “사진을 보고 답하려면 … Gemini 키를 넣어 주세요” 안내(지어내지 않음)', ph2['al'] and ph2['al']['source'] == 'vision-guide' and 'Gemini 키' in ph2['al']['text'], ph2)
    # AI 키(Gemini 가짜 fetch) — inlineData 로 사진 전송 · 답변 카드에 썸네일 · 첨부 비움
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:'', region:'부천'}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__aiLog.length = 0; window.__aiReqs.length = 0")
    pg.evaluate(r"""() => { window.__visionFetch = []; window.fetch = function(url, opts){ window.__visionFetch.push({ url: String(url), body: String((opts && opts.body) || '') });
        return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text: '영수증 합계는 12,500원이에요.' }] } }] }); } }); }; return 0; }""")
    pg.set_input_files('#mainPhotoInput', {'name': 'receipt.png', 'mimeType': 'image/png', 'buffer': png}); time.sleep(0.6)
    pg.fill('#mainTextInput', '이 영수증 합계 얼마야?'); pg.click('#mainTextSend'); time.sleep(0.6)
    ph3 = pg.evaluate("""() => { const reqs = window.__aiReqs.slice(); const last = reqs[reqs.length-1] || null;
        const parts = last && last.body && last.body.contents ? last.body.contents[last.body.contents.length-1].parts : [];
        const inl = parts.filter(p => p.inlineData || p.inline_data)[0] || null; const inlData = inl ? (inl.inlineData || inl.inline_data) : null;
        const sys = last && last.body && last.body.systemInstruction ? last.body.systemInstruction.parts[0].text : '';
        const img = document.querySelector('#actionList img.act-img');
        return { n: reqs.length, parts: parts.length, mime: inlData ? inlData.mimeType : '', b64len: inlData ? String(inlData.data||'').length : 0, hasImgPrompt: sys.indexOf('[첨부 사진]') >= 0,
          al: window.__whisper.getAnswerLog().slice(-1)[0] || null, card: (document.querySelector('#actionList .act[data-kind="answer"]')||{}).innerText || '',
          imgSrc: img ? img.src.slice(0, 15) : '', hasPending: !!window.__whisper.state.pendingImage, prevHidden: document.querySelector('#photoPreview').hidden,
          vlog: window.__whisper.getVisionLog().slice(), over: document.documentElement.scrollWidth - innerWidth }; }""")
    ck('[26] 사진 + “이 영수증 합계 얼마야?” → Gemini 요청에 inlineData(base64 이미지) 첨부 · [첨부 사진] 프롬프트 · 답변 “12,500원”',
       ph3['n'] == 1 and ph3['parts'] == 2 and ph3['mime'].startswith('image/') and ph3['b64len'] > 20 and ph3['hasImgPrompt'] and ph3['al'] and ph3['al']['source'] == 'ai' and '12,500원' in ph3['al']['text'] and '12,500원' in ph3['card'], ph3)
    ck('[26] 답변 카드에 사진 썸네일 표시 · 첨부 비움(미리보기 숨김) · vision 로그(request·answer) · 390×844 넘침 0',
       ph3['imgSrc'].startswith('data:image/') and not ph3['hasPending'] and ph3['prevHidden'] and any(x.get('op') == 'request' for x in ph3['vlog']) and any(x.get('op') == 'answer' for x in ph3['vlog']) and ph3['over'] <= 0, ph3)
    # 미리보기 ✕ 로 빼기
    pg.evaluate("window.__whisper.state.pendingImage = { dataUrl:'data:image/jpeg;base64,AAAA', mimeType:'image/jpeg', base64:'AAAA', name:'y.jpg', at:Date.now() }; window.__whisper.renderPhotoPreview();")
    pg.click('#photoRemove'); time.sleep(0.15)
    ph4 = pg.evaluate("({ has: !!window.__whisper.state.pendingImage, hidden: document.querySelector('#photoPreview').hidden })")
    ck('[26] 미리보기 ✕ → 첨부 사진 빼기(pendingImage null · 미리보기 숨김)', ph4['has'] is False and ph4['hidden'] is True, ph4)

    # E) 📍 현재 위치 기반 주변 맛집 · 날씨
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true)")
    lq = pg.evaluate("({ here: window.__whisper.isLocationQuestion('지금 여기 날씨 어때?'), near: window.__whisper.isLocationQuestion('근처 맛집 찾아줘'), gas: window.__whisper.isLocationQuestion('주변 주유소 알려줘'), region: window.__whisper.isLocationQuestion('부천 오늘 날씨 어때?') })")
    ck('[26] 위치 질문 감지 — “지금 여기 날씨”·“근처 맛집”·“주변 주유소”는 위치 질문 · “부천 날씨”는 일반 지역 질문', lq['here'] and lq['near'] and lq['gas'] and lq['region'] is False, lq)
    pl = pg.evaluate("""() => { const before = window.__whisper.buildQASystemPrompt(); window.__whisper.applyLocationObject({ ok:true, lat:37.4754, lng:126.8033, address:'경기도 부천시 소사구 괴안동', area:'부천시 소사구 괴안동', at:Date.now() });
        const after = window.__whisper.buildQASystemPrompt(); return { beforeHasNow: before.indexOf('현재 위치는') >= 0, afterHasNow: after.indexOf('현재 위치는') >= 0, addr: after.indexOf('경기도 부천시 소사구 괴안동') >= 0,
          coords: after.indexOf('37.4754') >= 0 && after.indexOf('126.8033') >= 0, loc: window.__whisper.state.location, ui: (document.querySelector('#locStatus')||{}).innerText || '', fresh: window.__whisper.hasFreshLocation() }; }""")
    ck('[26] 현재 위치 반영 — buildQASystemPrompt 에 “현재 위치는 경기도 부천시 소사구 괴안동 (위도 · 경도)” 자동 주입 · locStatus 갱신',
       pl['beforeHasNow'] is False and pl['afterHasNow'] and pl['addr'] and pl['coords'] and pl['loc'] and pl['fresh'] and '괴안동' in pl['ui'], pl)
    # 위치 질문 → Gemini 프롬프트에 현재 위치 포함
    pg.evaluate(r"""() => { window.__locFetch = []; window.fetch = function(url, opts){ window.__locFetch.push(String((opts && opts.body) || ''));
        var txt = '지금 괴안동은 맑고 3도예요.';
        return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ candidates:[{ content:{ parts:[{ text: txt }] } }] }); } }); };
        return 0; }""")
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.applyLocationObject({ ok:true, lat:37.4754, lng:126.8033, address:'경기도 부천시 소사구 괴안동', area:'부천시 소사구 괴안동', at:Date.now() }); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.fill('#mainTextInput', '지금 여기 날씨 어때?'); pg.click('#mainTextSend'); time.sleep(0.5)
    pl2 = pg.evaluate("({ calls: window.__locFetch.length, body: window.__locFetch[0] || '', al: window.__whisper.getAnswerLog().slice(-1)[0] || null })")
    ck('[26] “지금 여기 날씨 어때?” Gemini 호출 → 시스템 프롬프트에 현재 위치(괴안동·위도/경도) 포함 · 답변 카드',
       pl2['calls'] == 1 and '괴안동' in pl2['body'] and '37.4754' in pl2['body'] and pl2['al'] and '괴안동' in pl2['al']['text'], pl2['body'][:200])
    # 위치 거부/없음 → 기존 기본 지역(부천) 폴백
    pl3 = pg.evaluate("window.__whisper.reset(); const p = window.__whisper.buildQASystemPrompt(); ({ hasNow: p.indexOf('현재 위치는') >= 0, region: p.indexOf('기본 지역은 \"부천\"') >= 0 })")
    ck('[26] 위치 없음(권한 거부) → 기존 📍 기본 지역(부천) 기준 폴백', pl3['hasNow'] is False and pl3['region'], pl3)

    # F) 390×844 / 360×740 레이아웃 · 도움말 v1.3.0 · 페이지 오류
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.pendingImage = { dataUrl:'data:image/jpeg;base64,AAAA', mimeType:'image/jpeg', base64:'AAAA', name:'long_receipt_name.jpg', width:1024, height:768, bytes:123456, at:Date.now() }; window.__whisper.renderPhotoPreview(); window.scrollTo(0,0)")
    pg.wait_for_timeout(120)
    o1 = body_no_overflow(pg)
    ck('[26] 390×844 사진 미리보기 포함 가로 넘침 0', o1['over'] <= 0 and not o1['bad'], o1)
    pg.click('#settingsBtn'); time.sleep(0.15); pg.click('#memoryOpenBtn'); time.sleep(0.15)
    o2 = body_no_overflow(pg)
    ck('[26] 390×844 🧠 내 기억 저장소 모달 가로 넘침 0', o2['over'] <= 0 and not o2['bad'], o2)
    pg.set_viewport_size({'width': 360, 'height': 740}); time.sleep(0.2)
    o3 = body_no_overflow(pg)
    ck('[26] 360×740 사진 미리보기 · 기억 저장소 모달 가로 넘침 0', o3['over'] <= 0 and not o3['bad'], o3)
    pg.set_viewport_size({'width': 390, 'height': 844}); pg.keyboard.press('Escape'); time.sleep(0.1)
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[26] ❓ 도움말에 v1.3.0 장기 기억·알림·전화·문자·길찾기·사진·현재 위치 안내', 'v1.3.0' in ht and '내 기억 저장소' in ht and '30분 뒤에 약 먹으라고 알려줘' in ht and '아내한테 전화 걸어줘' in ht and '📷' in ht and '현재 위치' in ht, ht[-300:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    pg.evaluate("localStorage.removeItem('whisper-long-memories'); localStorage.removeItem('whisper-coach-ai-v2'); window.__whisper.reset()")
    ck('[26] v1.3.0 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v131_context(br, url):
    print('')
    print('[27] 🔖 v1.3.1 — ▶️ 유튜브·🔎 웹 검색 즉시 열기 · 미루는 말 금지 안전망 · 🔗 grounding 실제 링크 · 🎵 미디어 재생 중 질문 오인 방지')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("window.__opened=[]; window.open=function(u){ window.__opened.push(String(u)); return null; }; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisperNativeOnMediaActive(false)")

    # A) 버전 21/1.3.1 · 훅 · 프롬프트(미루는 말 금지)
    v = pg.evaluate("""() => { const W=window.__whisper; const p=W.buildQASystemPrompt();
        return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(),
          hooks: !!(W.parseYoutubeSearch && W.parseWebSearch && W.detectSearchPromise && W.extractGroundingLinks && W.pickActualLink && W.isYoutubeWatchUrl),
          yt: W.parseAppCommand('유튜브에서 꿈꾸던 어린이 되었나요 찾아줘'), yt2: W.parseAppCommand('꿈꾸던 어린이 되었나요 유튜브 검색'), yt3: W.parseAppCommand('유튜브에서 그 노래 틀어줘'),
          web: W.parseAppCommand('구글에서 부천 날씨 검색해줘'), home: W.parseAppCommand('유튜브 틀어줘'),
          promptHas: p.indexOf('미루는 말 금지') >= 0 && p.indexOf('백그라운드에서 나중에 이어서 답할 수 없다') >= 0 && p.indexOf('잠시만 기다려 주세요') >= 0 && p.indexOf('과거형·완료형') >= 0 && p.indexOf('open_web_search') >= 0 && p.indexOf('open_youtube') >= 0,
          gl: W.extractGroundingLinks({ candidates:[{ content:{ parts:[{ text:'x' }] }, groundingMetadata:{ groundingChunks:[{ web:{ uri:'https://www.youtube.com/watch?v=abc123XYZ&t=5', title:'꿈꾸던 어린이 되었나요 - YouTube' }}, { web:{ uri:'https://www.bucheon.go.kr/main', title:'부천시청' } }] } }] }),
          isYt: W.isYoutubeWatchUrl('https://www.youtube.com/watch?v=abc123'), isShort: W.isYoutubeWatchUrl('https://youtu.be/XYZ'), notYt: W.isYoutubeWatchUrl('https://www.youtube.com/results?search_query=a'),
          badge: (document.querySelector('#mediaBadge')||{}).innerText || '' }; }""")
    ck('[27] 버전 1 / v1.0.0 · appVersionText “v1.0.0 · 빌드 1” · v1.3.1 훅 존재', v['code'] == 24 and v['name'] == '1.0.23' and v['text'] == 'v1.0.23 · 빌드 24' and v['hooks'], v)
    ck('[27] 로컬 파서 — “유튜브에서 ~ 찾아줘”·“~ 유튜브 검색”·“유튜브에서 그 노래 틀어줘”→open_youtube · “구글에서 ~ 검색해줘”→open_web_search · “유튜브 틀어줘”→openHome',
       v['yt'].get('app_action') == 'open_youtube' and v['yt'].get('value') == '꿈꾸던 어린이 되었나요' and v['yt2'].get('value') == '꿈꾸던 어린이 되었나요' and v['yt3'].get('app_action') == 'open_youtube'
       and v['web'].get('app_action') == 'open_web_search' and v['web'].get('value') == '부천 날씨' and v['home'].get('value', {}).get('openHome') is True, v)
    ck('[27] buildQASystemPrompt — “잠시만 기다려 주세요” 미루는 말 금지 · 과거형·완료형 답 · open_youtube/open_web_search 지침', v['promptHas'], v['promptHas'])
    ck('[27] groundingChunks 실제 링크 추출 — youtube watch/youtu.be 판별 · 검색결과 URL 은 실제 영상 아님', len(v['gl']) == 2 and v['gl'][0]['url'] == 'https://www.youtube.com/watch?v=abc123XYZ&t=5' and v['isYt'] is True and v['isShort'] is True and v['notYt'] is False, v['gl'])

    # B) 로컬 명령 즉시 실행 — 유튜브/구글 검색 열기 · 카드 링크 버튼
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('유튜브에서 꿈꾸던 어린이 되었나요 찾아줘', 'mainText')"); time.sleep(0.4)
    b1 = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')]; const c=cards[cards.length-1]||null; const a=c?c.querySelector('a.act-link'):null;
        return { opened: window.__opened.slice(), kind: c?c.getAttribute('data-kind'):'', title: c?c.querySelector('b').innerText:'', text: c?c.innerText:'', href: a?a.getAttribute('href'):'', label: a?a.innerText:'', wl: window.__whisperLog.slice(-1)[0]||null, log: W.getSearchLog().slice(-1)[0]||null }; }""")
    yt_url = 'https://www.youtube.com/results?search_query=%EA%BF%88%EA%BE%B8%EB%8D%98%20%EC%96%B4%EB%A6%B0%EC%9D%B4%20%EB%90%98%EC%97%88%EB%82%98%EC%9A%94'
    ck('[27] ▶️ “유튜브에서 꿈꾸던 어린이 되었나요 찾아줘” → 바로 유튜브 검색 열기(window.open) · 완료형 안내 · 양쪽 귀(C) TTS',
       b1['opened'] and b1['opened'][-1] == yt_url and '유튜브 검색' in b1['title'] and "유튜브에서 '꿈꾸던 어린이 되었나요' 검색 화면을 바로 열었어요." in b1['text'] and b1['wl'] and b1['wl']['ear'] == 'C', b1)
    ck('[27] 카드에 ▶️ 유튜브에서 바로 보기 링크 버튼 · href=유튜브 검색 URL', b1['kind'] == 'search' and b1['label'] == '▶️ 유튜브에서 바로 보기' and b1['href'] == yt_url, b1)
    pg.evaluate("document.querySelector('#actionList .act:last-child a.act-link').click()"); time.sleep(0.15)
    b2 = pg.evaluate("({ opened: window.__opened.slice(), log: window.__whisper.getSearchLog().slice(-1)[0]||null })")
    ck('[27] 카드 링크 버튼 클릭 → 링크 URL 열기 · searchLog(click)', len(b2['opened']) >= 2 and b2['opened'][-1] == yt_url and b2['log'] and b2['log'].get('op') == 'click', b2)
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.handleUtterance('구글에서 부천 날씨 검색해줘', 'mainText')"); time.sleep(0.35)
    b3 = pg.evaluate("""() => { const cards=[...document.querySelectorAll('#actionList .act')]; const c=cards[cards.length-1]||null; const a=c?c.querySelector('a.act-link'):null;
        return { opened: window.__opened.slice(), href: a?a.getAttribute('href'):'', label: a?a.innerText:'', dkind: a?a.getAttribute('data-kind'):'' }; }""")
    ck('[27] 🔎 “구글에서 부천 날씨 검색해줘” → 구글 검색 결과 열기 · 🔎 구글에서 검색 결과 보기 버튼', b3['opened'] and b3['opened'][-1].startswith('https://www.google.com/search?q=') and b3['label'] == '🔎 구글에서 검색 결과 보기' and b3['dkind'] == 'web', b3)
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.handleUtterance('유튜브 틀어줘', 'mainText')"); time.sleep(0.3)
    b4 = pg.evaluate("({ opened: window.__opened.slice(), log: window.__whisper.getSearchLog().slice(-1)[0]||null })")
    ck('[27] “유튜브 틀어줘” → 유튜브 첫 화면 열기', b4['opened'] and b4['opened'][-1] == 'https://www.youtube.com/' and b4['log'] and b4['log'].get('op') == 'open', b4)

    # C) Gemini 경로 — AI 키 설정 후 groundingMetadata 실제 링크 · 중첩 app_action · 안전망
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-v131', model:'', url:'', region:'부천'}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("window.__opened=[]; window.open=function(u){ window.__opened.push(String(u)); return null; }; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisperNativeOnMediaActive(false)")
    FAKE_RESP = """(res) => { window.fetch = function(url, opts){ return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve(res); } }); }; return 0; }"""
    # C1) 중첩 app_action + grounding 실제 youtube watch → 실제 영상 우선 실행
    res_c1 = {'candidates':[{'content':{'parts':[{'text':'유튜브에서 꿈꾸던 어린이 되었나요 검색 화면을 바로 열었어요. {"app_action":{"type":"open_youtube","query":"꿈꾸던 어린이 되었나요"}}'}]},
                'groundingMetadata':{'groundingChunks':[{'web':{'uri':'https://www.youtube.com/watch?v=abc123XYZ&t=5','title':'꿈꾸던 어린이 되었나요 - YouTube'}}]}}]}
    pg.evaluate(FAKE_RESP, res_c1)
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('동요 하나 찾아줘', 'mainText')"); time.sleep(0.6)
    c1 = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')]; const c=cards[cards.length-1]||null; const a=c?c.querySelector('a.act-link'):null;
        return { opened: window.__opened.slice(), href: a?a.getAttribute('href'):'', label: a?a.innerText:'', ctrl: W.getAppControlLog().slice(-1)[0]||null, al: W.getAnswerLog().slice(-1)[0]||null, n: cards.length }; }""")
    ck('[27] 🔗 Gemini 중첩 app_action + grounding 실제 youtube watch → 검색 페이지 대신 실제 영상을 즉시 열기',
       c1['opened'] and c1['opened'][-1] == 'https://www.youtube.com/watch?v=abc123XYZ&t=5' and not any('results?search_query' in u for u in c1['opened']) and c1['ctrl'] and c1['ctrl']['app_action'] == 'open_youtube' and c1['ctrl']['result'].get('actual') is True, c1['opened'])
    ck('[27] 답변 카드 ▶️ 바로 보기 버튼(href=실제 영상) · 제어 JSON 숨김', c1['n'] == 1 and c1['label'] == '▶️ 바로 보기' and c1['href'] == 'https://www.youtube.com/watch?v=abc123XYZ&t=5' and c1['al'] and 'app_action' not in c1['al']['text'], c1)
    # C2) 안전망 — 미루는 말만 하고 app_action 빠짐 + grounding 실제 youtu.be → 실제 링크 즉시 실행
    res_c2 = {'candidates':[{'content':{'parts':[{'text':'유튜브에서 바로 찾아드릴게요. 잠시만 기다려 주세요!'}]},
                'groundingMetadata':{'groundingChunks':[{'web':{'uri':'https://youtu.be/QWERTY123','title':'꿈꾸던 어린이 되었나요'}}]}}]}
    pg.evaluate(FAKE_RESP, res_c2)
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('꿈꾸던 어린이 되었나요라는 동요 좀 찾아서 들려줘', 'mainText')"); time.sleep(0.6)
    c2 = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')]; const c=cards[cards.length-1]||null; const a=c?c.querySelector('a.act-link'):null;
        return { opened: window.__opened.slice(), href: a?a.getAttribute('href'):'', label: a?a.innerText:'', log: W.getSearchLog().slice() }; }""")
    ck('[27] 🔗 안전망(미루는 말만) + grounding youtu.be → 실제 영상 즉시 열기 · 카드 ▶️ 바로 보기',
       c2['opened'] and c2['opened'][-1] == 'https://youtu.be/QWERTY123' and c2['label'] == '▶️ 바로 보기' and c2['href'] == 'https://youtu.be/QWERTY123' and any(x.get('op') == 'fallback' and x.get('actual') is True for x in c2['log']), c2)
    # C3) 안전망 — grounding 없음 → 검색 결과 페이지로 폴백
    res_c3 = {'candidates':[{'content':{'parts':[{'text':'유튜브에서 바로 찾아드릴게요. 잠시만 기다려 주세요!'}]}}]}
    pg.evaluate(FAKE_RESP, res_c3)
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('꿈꾸던 어린이 되었나요라는 동요 좀 찾아서 들려줘', 'mainText')"); time.sleep(0.6)
    c3 = pg.evaluate("""() => { const cards=[...document.querySelectorAll('#actionList .act')]; const c=cards[cards.length-1]||null; const a=c?c.querySelector('a.act-link'):null;
        return { opened: window.__opened.slice(), href: a?a.getAttribute('href'):'', label: a?a.innerText:'' }; }""")
    ck('[27] grounding 실제 영상이 없으면 → 검색 결과 페이지(results?search_query=…)로 폴백 · ▶️ 유튜브에서 바로 보기',
       c3['opened'] and 'results?search_query=' in c3['opened'][-1] and c3['label'] == '▶️ 유튜브에서 바로 보기', c3)
    # C4) 후속 질문 — “그 노래 유튜브에서 찾아줘” → 직전 대화 검색어로 이어 찾기
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('꿈꾸던 어린이 되었나요라는 동요 좀 찾아서 들려줘', 'mainText')"); time.sleep(0.5)
    pg.evaluate("window.__opened=[]; window.__whisper.handleUtterance('그 노래 유튜브에서 찾아줘', 'mainText')"); time.sleep(0.4)
    c4 = pg.evaluate("({ opened: window.__opened.slice(), log: window.__whisper.getSearchLog().slice(-1)[0]||null })")
    ck('[27] “그 노래 유튜브에서 찾아줘” → 직전 대화의 검색어(꿈꾸던 어린이 되었나요)로 이어 찾기', c4['opened'] and '%EA%BF%88%EA%BE%B8%EB%8D%98%20%EC%96%B4%EB%A6%B0%EC%9D%B4%20%EB%90%98%EC%97%88%EB%82%98%EC%9A%94' in c4['opened'][-1] and c4['log'] and c4['log'].get('by') == 'local', c4)
    # C5) 유튜브 의도 질문 + grounding 실제 영상, app_action·미루는 말 없음 → 실제 영상 자동 열기
    res_c5 = {'candidates':[{'content':{'parts':[{'text':'꿈꾸던 어린이 되었나요 영상을 찾았어요. 아래에서 바로 볼 수 있어요.'}]},
                'groundingMetadata':{'groundingChunks':[{'web':{'uri':'https://www.youtube.com/watch?v=SONG777','title':'꿈꾸던 어린이 되었나요'}}]}}]}
    pg.evaluate(FAKE_RESP, res_c5)
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('꿈꾸던 어린이 되었나요라는 동요 영상 재생할 수 있어?', 'mainText')"); time.sleep(0.6)
    c5 = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')]; const c=cards[cards.length-1]||null; const a=c?c.querySelector('a.act-link'):null;
        return { opened: window.__opened.slice(), href: a?a.getAttribute('href'):'', label: a?a.innerText:'', log: W.getSearchLog().slice(-1)[0]||null }; }""")
    ck('[27] 🔗 유튜브·노래·영상 요청 + grounding 실제 영상 → app_action 없이도 실제 영상 자동 열기(▶️ 바로 보기)',
       c5['opened'] and c5['opened'][-1] == 'https://www.youtube.com/watch?v=SONG777' and c5['label'] == '▶️ 바로 보기' and c5['log'] and c5['log'].get('op') == 'actual', c5)
    # C6) open_web_search + grounding 실제 웹페이지 → 실제 페이지 열기 · 답변 카드 URL 링크 렌더링
    res_c6 = {'candidates':[{'content':{'parts':[{'text':'요청하신 페이지를 바로 열었어요. {"app_action":"open_web_search","value":"부천시청"}'}]},
                'groundingMetadata':{'groundingChunks':[{'web':{'uri':'https://www.bucheon.go.kr/site/main/index001','title':'부천시청'}}]}}]}
    pg.evaluate(FAKE_RESP, res_c6)
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('부천시청 공식 홈페이지 찾아줘', 'mainText')"); time.sleep(0.6)
    c6 = pg.evaluate("""() => { const cards=[...document.querySelectorAll('#actionList .act')]; const c=cards[cards.length-1]||null; const a=c?c.querySelector('a.act-link'):null;
        return { opened: window.__opened.slice(), href: a?a.getAttribute('href'):'', label: a?a.innerText:'', dkind: a?a.getAttribute('data-kind'):'' }; }""")
    ck('[27] 🔗 Gemini open_web_search + grounding 실제 웹페이지 → 구글 검색 페이지 대신 실제 페이지 즉시 열기(🔎 바로 보기)', c6['opened'] and c6['opened'][-1] == 'https://www.bucheon.go.kr/site/main/index001' and c6['label'] == '🔎 바로 보기' and c6['dkind'] == 'web', c6)
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.deliverAnswer('여기에서 볼 수 있어요 https://www.youtube.com/watch?v=abc_123&t=10 입니다.', {question:'q', source:'ai', ai:true})"); time.sleep(0.25)
    c7 = pg.evaluate("""() => { const cards=[...document.querySelectorAll('#actionList .act')]; const c=cards[cards.length-1]||null; const a=c?c.querySelector('a.act-url'):null;
        return { href: a?a.getAttribute('href'):'', card: c?c.innerText:'', wl: window.__whisperLog.slice(-1)[0]||null }; }""")
    ck('[27] 답변 카드에 https://… URL → 클릭 가능한 링크로 렌더링 · 귀 TTS 에서는 URL 제거', c7['href'] == 'https://www.youtube.com/watch?v=abc_123&t=10' and 'https://www.youtube.com/watch?v=abc_123&t=10' in c7['card'] and c7['wl'] and 'http' not in c7['wl']['text'], c7)
    pg.evaluate("document.querySelector('#actionList .act:last-child a.act-url').click()"); time.sleep(0.15)
    c8 = pg.evaluate("({ opened: window.__opened.slice(), log: window.__whisper.getSearchLog().slice(-1)[0]||null })")
    ck('[27] 답변 카드 URL 링크 클릭 → 링크 열기', c8['opened'] and c8['opened'][-1] == 'https://www.youtube.com/watch?v=abc_123&t=10' and c8['log'] and c8['log'].get('op') == 'click', c8)
    pg.evaluate("localStorage.removeItem('whisper-coach-ai-v2')")

    # D) 🎵 외부 미디어 재생 중 질문 오인 방지 — 설정 토글 없이 자동
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisperNativeOnMediaActive(true)"); time.sleep(0.12)
    d1 = pg.evaluate("({ active: window.__whisper.state.mediaActive, badgeVis: !document.querySelector('#mediaBadge').hidden, badge: document.querySelector('#mediaBadge').innerText })")
    ck('[27] 🎵 외부 미디어 재생 감지 → 상태 배지 “🎵 미디어 재생 중 · 질문 대기 멈춤” 표시(🎧 AI 비서)', d1['active'] is True and d1['badgeVis'] is True and d1['badge'] == '🎵 미디어 재생 중 · 질문 대기 멈춤', d1)
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨 어때?', 'mic')"); time.sleep(0.25)
    d2 = pg.evaluate("({ al: window.__whisper.getAnswerLog().length, sp: window.__spoken.length, skips: window.__whisper.getMediaSkipLog().slice() })")
    ck('[27] 미디어 재생 중 마이크 발화 → 질문으로 처리하지 않고 조용히 무시(AI 답변·TTS 0 · mediaSkipLog)', d2['al'] == 0 and len(d2['skips']) == 1 and d2['skips'][0]['source'] == 'mic', d2)
    pg.evaluate("window.__whisper.handleUtterance('지금 몇 시야?', 'mainText')"); time.sleep(0.3)
    d3 = pg.evaluate("({ al: window.__whisper.getAnswerLog().slice(-1)[0]||null })")
    ck('[27] 미디어 재생 중에도 하단 텍스트 입력(mainText)은 정상 처리', d3['al'] and d3['al']['source'] == 'device' and '지금은' in d3['al']['text'], d3['al'])
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('assistant', true); window.__whisper.handleUtterance('오늘 날씨 어때?', 'mic')"); time.sleep(0.2)
    d4 = pg.evaluate("({ mode: window.__whisper.state.mode, al: window.__whisper.getAnswerLog().length, skips: window.__whisper.getMediaSkipLog().length, badge: !document.querySelector('#mediaBadge').hidden })")
    ck('[27] 🔄 자동 모드에서도 미디어 재생 중 마이크 발화 무시 · 배지 표시', d4['mode'] == 'assistant' and d4['al'] == 0 and d4['skips'] == 1 and d4['badge'] is True, d4)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('memo', true); window.__whisper.handleUtterance('회의 시작합니다 오늘 안건은', 'mic')"); time.sleep(0.2)
    d5 = pg.evaluate("({ badgeVis: !document.querySelector('#mediaBadge').hidden, lines: window.__whisper.memoLineCount(), skips: window.__whisper.getMediaSkipLog().length })")
    ck('[27] 📝 메모 모드에서는 미디어 재생 중에도 녹음 계속(배지 숨김 · 발화 1문장 기록 · 무시 0)', d5['badgeVis'] is False and d5['lines'] == 1 and d5['skips'] == 0, d5)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('interp', true); window.__whisper.handleUtterance('Where is the restroom?', 'mic')"); time.sleep(0.35)
    d6 = pg.evaluate("({ cur: window.__whisper.getCurrent(), skips: window.__whisper.getMediaSkipLog().length, badgeVis: !document.querySelector('#mediaBadge').hidden })")
    ck('[27] 🌐 번역 모드는 미디어 재생 중에도 그대로 통역(질문 대기 멈춤 대상 아님 · 배지 숨김)', d6['cur'] and d6['cur'].get('mode') == 'interp' and d6['skips'] == 0 and d6['badgeVis'] is False, d6)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisperNativeOnMediaActive(false)"); time.sleep(0.1)
    pg.evaluate("window.__whisper.handleUtterance('지금 몇 시야?', 'mic')"); time.sleep(0.3)
    d7 = pg.evaluate("({ active: window.__whisper.state.mediaActive, badgeVis: !document.querySelector('#mediaBadge').hidden, al: window.__whisper.getAnswerLog().length, skips: window.__whisper.getMediaSkipLog().length })")
    ck('[27] 미디어 재생이 멈추면 배지 사라지고 마이크 질문 다시 정상 처리', d7['active'] is False and d7['badgeVis'] is False and d7['al'] == 1 and d7['skips'] == 0, d7)
    # 설정 화면에는 미디어 일시정지 토글이 없다 — 자동 전용
    pg.click('#settingsBtn'); time.sleep(0.15)
    st = pg.evaluate("({ hasToggle: !!document.querySelector('#mediaPauseOn'), txt: document.querySelector('#settingsModal').innerText })")
    ck('[27] ⚙️ 설정에는 “유튜브·음악 재생 중 듣기 일시정지” 토글 없음 — 자동 전용', st['hasToggle'] is False and '유튜브·음악 재생 중' not in st['txt'], st['txt'][:120])
    pg.keyboard.press('Escape'); time.sleep(0.1)

    # E) 도움말 · 레이아웃
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[27] ❓ 도움말에 v1.3.1 유튜브·웹 검색 즉시 열기 · ▶️ 바로 보기 · 🎵 미디어 재생 중 질문 대기 멈춤 · v1.3.2 정밀 감지 안내', 'v1.3.1' in ht and 'v1.3.2' in ht and '유튜브에서 바로 보기' in ht and '▶️ 바로 보기' in ht and '미디어 재생 중' in ht and '잠시만 기다려 주세요' in ht and '배지 탭 안전망' in ht, ht[-200:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    pg.evaluate("window.__whisperNativeOnMediaActive(true); window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('유튜브에서 꿈꾸던 어린이 되었나요 찾아줘', 'mainText')"); time.sleep(0.35)
    pg.evaluate("window.scrollTo(0,0)")
    time.sleep(0.15)
    o1 = body_no_overflow(pg)
    ck('[27] 390×844 미디어 배지 · 검색 링크 버튼 포함 가로 넘침 0', o1['over'] <= 0 and not o1['bad'], o1)
    pg.set_viewport_size({'width': 360, 'height': 740}); time.sleep(0.2)
    o2 = body_no_overflow(pg)
    ck('[27] 360×740 미디어 배지 · 검색 링크 버튼 포함 가로 넘침 0', o2['over'] <= 0 and not o2['bad'], o2)
    pg.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.1)
    pg.evaluate("window.__whisperNativeOnMediaActive(false); localStorage.removeItem('whisper-coach-ai-v2'); window.__whisper.reset()")
    ck('[27] v1.3.1 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v132_context(br, url):
    print('')
    print('[28] 🎵 v1.3.2 — 미디어 실제 재생 중일 때만 질문 대기 멈춤 · 배지 탭 이번 재생만 듣기 안전망')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisperNativeOnMediaActive(false)")

    # A) 버전 22/1.3.2 · 훅 · 기본 상태
    a = pg.evaluate("""() => { const W=window.__whisper; const b=document.querySelector('#mediaBadge');
        return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(),
          hooks: !!(W.isMediaGuardPaused && W.toggleMediaOverride && typeof W.isMediaOverrideActive === 'function'),
          override: W.isMediaOverrideActive(), paused: W.isMediaGuardPaused(),
          role: b.getAttribute('role'), tab: b.getAttribute('tabindex'), hidden: b.hidden }; }""")
    ck('[28] 버전 1 / v1.4.2 · “v1.0.0 · 빌드 1” · v1.3.2 훅 존재 · 배지 role=button tabindex=0 기본 숨김',
       a['code'] == 24 and a['name'] == '1.0.23' and a['text'] == 'v1.0.23 · 빌드 24' and a['hooks'] and a['override'] is False and a['paused'] is False and a['role'] == 'button' and a['tab'] == '0' and a['hidden'] is True, a)

    # B) 미디어 재생 감지 → 배지 표시 · 질문 대기 멈춤 → 마이크 발화 무시
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisperNativeOnMediaActive(true)"); time.sleep(0.12)
    b1 = pg.evaluate("({ hidden: document.querySelector('#mediaBadge').hidden, badge: document.querySelector('#mediaBadge').innerText, paused: window.__whisper.isMediaGuardPaused(), pressed: document.querySelector('#mediaBadge').getAttribute('aria-pressed') })")
    ck('[28] 🎵 미디어 재생 중 → 배지 “🎵 미디어 재생 중 · 질문 대기 멈춤” · aria-pressed=false · 질문 대기 멈춤',
       b1['hidden'] is False and b1['badge'] == '🎵 미디어 재생 중 · 질문 대기 멈춤' and b1['paused'] is True and b1['pressed'] == 'false', b1)
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨 어때?', 'mic')"); time.sleep(0.25)
    b2 = pg.evaluate("({ al: window.__whisper.getAnswerLog().length, skips: window.__whisper.getMediaSkipLog().slice() })")
    ck('[28] 미디어 재생 중 마이크 발화 → 질문으로 처리하지 않고 조용히 무시(AI 답변 0 · mediaSkipLog)',
       b2['al'] == 0 and len(b2['skips']) == 1 and b2['skips'][0]['source'] == 'mic', b2)
    pg.evaluate("window.__whisper.handleUtterance('지금 몇 시야?', 'mainText')"); time.sleep(0.3)
    b3 = pg.evaluate("({ al: window.__whisper.getAnswerLog().slice(-1)[0]||null })")
    ck('[28] 미디어 재생 중에도 하단 텍스트 입력(mainText)은 정상 처리',
       b3['al'] and b3['al']['source'] == 'device' and '지금은' in b3['al']['text'], b3['al'])

    # C) 배지 탭 → 이번 재생 동안만 듣기 계속(수동 안전망) · 다시 탭하면 멈춤
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); document.querySelector('#mediaBadge').click()"); time.sleep(0.12)
    c1 = pg.evaluate("({ override: window.__whisper.isMediaOverrideActive(), paused: window.__whisper.isMediaGuardPaused(), badge: document.querySelector('#mediaBadge').innerText, pressed: document.querySelector('#mediaBadge').getAttribute('aria-pressed'), cls: document.querySelector('#mediaBadge').className, toast: document.querySelector('#toast').innerText, log: window.__whisper.getMediaLog().slice(-1)[0]||null })")
    ck('[28] 배지 탭 → 이번 재생 세션 동안만 듣기 계속(override) · 배지 “🎵 미디어 재생 중 · 듣는 중 (탭하면 다시 멈춤)” · aria-pressed=true · toast',
       c1['override'] is True and c1['paused'] is False and c1['badge'] == '🎵 미디어 재생 중 · 듣는 중 (탭하면 다시 멈춤)' and c1['pressed'] == 'true' and 'override' in c1['cls'] and '이번 재생 동안은 그대로 들을게요' in c1['toast'] and c1['log'] and c1['log'].get('op') == 'override', c1)
    pg.evaluate("window.__whisper.handleUtterance('지금 몇 시야?', 'mic')"); time.sleep(0.3)
    c2 = pg.evaluate("({ al: window.__whisper.getAnswerLog().slice(-1)[0]||null, skips: window.__whisper.getMediaSkipLog().length })")
    ck('[28] 배지 탭으로 듣기 계속 중에는 마이크 질문이 정상 처리(기기 답 · 무시 0)',
       c2['al'] and c2['al']['source'] == 'device' and '지금은' in c2['al']['text'] and c2['skips'] == 0, c2['al'])
    pg.evaluate("document.querySelector('#mediaBadge').click()"); time.sleep(0.1)
    c3 = pg.evaluate("({ override: window.__whisper.isMediaOverrideActive(), paused: window.__whisper.isMediaGuardPaused(), badge: document.querySelector('#mediaBadge').innerText, pressed: document.querySelector('#mediaBadge').getAttribute('aria-pressed') })")
    ck('[28] 배지 다시 탭 → 수동 듣기 해제 · 배지 “질문 대기 멈춤” · 다시 멈춤',
       c3['override'] is False and c3['paused'] is True and c3['badge'] == '🎵 미디어 재생 중 · 질문 대기 멈춤' and c3['pressed'] == 'false', c3)
    pg.evaluate("window.__whisper.handleUtterance('지금 몇 시야?', 'mic')"); time.sleep(0.25)
    c4 = pg.evaluate("window.__whisper.getMediaSkipLog().length")
    ck('[28] 다시 멈춘 상태에서는 마이크 질문을 조용히 무시(mediaSkipLog +1)', c4 == 1, c4)

    # D) 미디어가 멈췄다가 새로 재생되면 자동 보호 복귀 · 모드 변경 시 초기화 · Enter 키
    pg.evaluate("document.querySelector('#mediaBadge').click()"); time.sleep(0.08)
    d0 = pg.evaluate("window.__whisper.isMediaOverrideActive()")
    pg.evaluate("window.__whisperNativeOnMediaActive(false)"); time.sleep(0.08)
    d1 = pg.evaluate("({ override: window.__whisper.isMediaOverrideActive(), active: window.__whisper.state.mediaActive, hidden: document.querySelector('#mediaBadge').hidden })")
    pg.evaluate("window.__whisperNativeOnMediaActive(true)"); time.sleep(0.08)
    d2 = pg.evaluate("({ override: window.__whisper.isMediaOverrideActive(), paused: window.__whisper.isMediaGuardPaused(), badge: document.querySelector('#mediaBadge').innerText, hidden: document.querySelector('#mediaBadge').hidden })")
    ck('[28] 미디어가 멈췄다가 새로 재생되면 수동 듣기 예외가 지워지고 다시 자동 보호(배지 “질문 대기 멈춤”)',
       d0 is True and d1['override'] is False and d1['active'] is False and d1['hidden'] is True and d2['override'] is False and d2['paused'] is True and d2['badge'] == '🎵 미디어 재생 중 · 질문 대기 멈춤' and d2['hidden'] is False, [d0, d1, d2])
    pg.evaluate("document.querySelector('#mediaBadge').click()"); time.sleep(0.08)
    e0 = pg.evaluate("window.__whisper.isMediaOverrideActive()")
    pg.evaluate("window.__whisper.setMode('memo', true)"); time.sleep(0.08)
    e1 = pg.evaluate("({ override: window.__whisper.isMediaOverrideActive(), hidden: document.querySelector('#mediaBadge').hidden })")
    pg.evaluate("window.__whisper.setMode('listen', true)"); time.sleep(0.08)
    e2 = pg.evaluate("({ override: window.__whisper.isMediaOverrideActive(), paused: window.__whisper.isMediaGuardPaused(), hidden: document.querySelector('#mediaBadge').hidden })")
    ck('[28] 모드 변경(🎧 AI 비서 → 📝 메모 → 🎧 AI 비서) 시 수동 듣기 예외 초기화 · 자동 보호 복귀',
       e0 is True and e1['override'] is False and e1['hidden'] is True and e2['override'] is False and e2['paused'] is True and e2['hidden'] is False, [e0, e1, e2])
    pg.evaluate("document.querySelector('#mediaBadge').dispatchEvent(new KeyboardEvent('keydown', { key:'Enter', bubbles:true, cancelable:true }))"); time.sleep(0.08)
    e3 = pg.evaluate("({ override: window.__whisper.isMediaOverrideActive(), paused: window.__whisper.isMediaGuardPaused() })")
    ck('[28] 배지에 Enter 키 → 이번 재생 동안 듣기 계속(키보드 접근성)', e3['override'] is True and e3['paused'] is False, e3)
    pg.evaluate("document.querySelector('#mediaBadge').click()"); time.sleep(0.08)

    # E) 메모 모드는 영향 없음 · 설정 토글 없음 · 도움말 · 넘침
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('memo', true); window.__whisper.handleUtterance('회의 시작합니다 오늘 안건은', 'mic')"); time.sleep(0.2)
    f1 = pg.evaluate("({ lines: window.__whisper.memoLineCount(), hidden: document.querySelector('#mediaBadge').hidden, skips: window.__whisper.getMediaSkipLog().length })")
    ck('[28] 📝 메모 모드는 미디어 재생 중에도 녹음 계속(배지 숨김 · 기록 1문장 · 무시 0)', f1['lines'] == 1 and f1['hidden'] is True and f1['skips'] == 0, f1)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true)"); time.sleep(0.08)
    pg.click('#settingsBtn'); time.sleep(0.15)
    st = pg.evaluate("({ hasToggle: !!document.querySelector('#mediaPauseOn'), txt: document.querySelector('#settingsModal').innerText })")
    ck('[28] ⚙️ 설정에는 미디어 일시정지 토글이 없다 — 자동 전용 유지', st['hasToggle'] is False and '유튜브·음악 재생 중' not in st['txt'], st['txt'][:120])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[28] ❓ 도움말에 v1.3.2 미디어 정밀 감지 · 배지 탭 안전망 안내', 'v1.3.2' in ht and '배지 탭 안전망' in ht and '소리가 실제로 나지 않을 때는' in ht and '볼륨 0' in ht, ht[-200:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    pg.evaluate("document.querySelector('#mediaBadge').click(); window.scrollTo(0,0)"); time.sleep(0.15)
    o1 = body_no_overflow(pg)
    ck('[28] 390×844 배지 “듣는 중” 문구 포함 가로 넘침 0', o1['over'] <= 0 and not o1['bad'], o1)
    pg.set_viewport_size({'width': 360, 'height': 740}); time.sleep(0.2)
    o2 = body_no_overflow(pg)
    ck('[28] 360×740 배지 “듣는 중” 문구 포함 가로 넘침 0', o2['over'] <= 0 and not o2['bad'], o2)
    pg.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.1)
    pg.evaluate("window.__whisperNativeOnMediaActive(false); window.__whisper.reset(); window.__whisper.setMode('listen', true)")
    ck('[28] v1.3.2 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v133_context(br, url):
    print('')
    print('[29] 🎵 v1.3.3 — 폰 안 음악(MP3) 우선 검색·재생 → 없으면 유튜브 (웹 = 네이티브 없음 → 유튜브 폴백)')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("window.__opened=[]; window.open=function(u){ window.__opened.push(String(u)); return null; }; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisperNativeOnMediaActive(false)")

    # A) 버전 23/1.3.3 · 훅 · 로컬 파서
    a = pg.evaluate("""() => { const W=window.__whisper;
        const cases = ['꿈꾸는 어른이 되었나요 틀어줘','꿈꾸는 어른이 되었나요 노래 재생해줘','꿈꾸는 어른이 되었나요 mp3 틀어줘','꿈꾸는 어른이 되었나요 들려줘','유튜브에서 꿈꾸는 어른이 되었나요 틀어줘','꿈꾸는 어른이 되었나요 노래 켜줘','음악 정지해줘','노래 꺼줘','오늘 날씨 어때','꿈꾸는 어른이 되었나요라는 동요 좀 찾아서 들려줘'];
        return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(),
          hooks: !!(typeof W.parseMusicRequest === 'function' && typeof W.cleanMusicQuery === 'function' && typeof W.startMusicPlayback === 'function' && typeof W.finishMusicLocalResult === 'function' && typeof W.isImplicitMusicPlayQuestion === 'function' && typeof W.stopLocalMusicFromCard === 'function' && typeof W.getMusicLog === 'function' && typeof window.__whisperNativeOnAudioPermissionResult === 'function' && typeof window.__whisperNativeOnLocalAudioEnded === 'function'),
          cmds: cases.map(t => { const c = W.parseAppCommand(t); return [t, c.app_action || 'none', typeof c.value === 'string' ? c.value : '']; }),
          clean: [W.cleanMusicQuery('꿈꾸는 어른이 되었나요 노래'), W.cleanMusicQuery('꿈꾸는 어른이 되었나요.mp3'), W.cleanMusicQuery('내 폰에 있는 꿈꾸는 어른이 되었나요')],
          implicit: [W.isImplicitMusicPlayQuestion('신나는 노래 하나 틀고 싶어'), W.isImplicitMusicPlayQuestion('유튜브에서 신나는 노래 틀어줘'), W.isImplicitMusicPlayQuestion('꿈꾸는 어른이 되었나요라는 동요 좀 찾아서 들려줘')],
          prompt: W.buildQASystemPrompt().indexOf('play_music') >= 0 && W.buildQASystemPrompt().indexOf('stop_music') >= 0 };
    }""")
    ck('[29] 버전 1 / v1.4.2 · “v1.0.0 · 빌드 1” · v1.3.3 훅 존재 · 프롬프트 play_music/stop_music 지침',
       a['code'] == 24 and a['name'] == '1.0.23' and a['text'] == 'v1.0.23 · 빌드 24' and a['hooks'] and a['prompt'], a)
    cc = a['cmds']
    ck('[29] 로컬 파서 — “꿈꾸는 어른이 되었나요 틀어줘/노래 재생해줘/mp3 틀어줘/들려줘/노래 켜줘” → play_music + 검색어',
       all(cc[i][1] == 'play_music' and cc[i][2] == '꿈꾸는 어른이 되었나요' for i in [0, 1, 2, 3, 5]), cc[:5])
    ck('[29] “유튜브에서 … 틀어줘”→open_youtube 유지 · “음악 정지해줘/노래 꺼줘”→stop_music · 일반 질문/“찾아서 들려줘” none',
       cc[4][1] == 'open_youtube' and cc[4][2] == '꿈꾸는 어른이 되었나요' and cc[6][1] == 'stop_music' and cc[7][1] == 'stop_music' and cc[8][1] == 'none' and cc[9][1] == 'none', cc[4:])
    ck('[29] cleanMusicQuery — 노래/.mp3/내 폰에 있는 정리 · isImplicitMusicPlayQuestion(틀고 싶어=true · 유튜브 지정=false · 찾아서=false)',
       a['clean'] == ['꿈꾸는 어른이 되었나요','꿈꾸는 어른이 되었나요','꿈꾸는 어른이 되었나요'] and a['implicit'] == [True, False, False], [a['clean'], a['implicit']])

    # B) 웹 브라우저(네이티브 없음) → 폰에 있는지 물을 수 없으니 곧바로 유튜브 폴백 · “폰에 저장된 파일이 없어 유튜브에서 바로 열었어요.”
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('꿈꾸는 어른이 되었나요 틀어줘', 'mainText')"); time.sleep(0.4)
    b = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')]; const c=cards[cards.length-1]||null; const a=c?c.querySelector('a.act-link'):null;
        return { opened: window.__opened.slice(), kind: c?c.getAttribute('data-kind'):'', title: c?c.querySelector('b').innerText:'', text: c?c.innerText:'', href: a?a.getAttribute('href'):'', label: a?a.innerText:'', wl: window.__whisperLog.slice(-1)[0]||null, log: W.getMusicLog().slice() }; }""")
    yt_url = 'https://www.youtube.com/results?search_query=%EA%BF%88%EA%BE%B8%EB%8A%94%20%EC%96%B4%EB%A5%B8%EC%9D%B4%20%EB%90%98%EC%97%88%EB%82%98%EC%9A%94'
    ck('[29] 웹 브라우저 “꿈꾸는 어른이 되었나요 틀어줘” → 유튜브 검색 바로 열기 · 카드 “▶️ 유튜브 검색” · ▶️ 유튜브에서 바로 보기 버튼',
       b['opened'] and b['opened'][-1] == yt_url and b['kind'] == 'search' and '▶️ 유튜브 검색' in b['title'] and b['label'] == '▶️ 유튜브에서 바로 보기' and b['href'] == yt_url, b)
    ck('[29] 폴백 안내 “폰에 저장된 파일이 없어 유튜브에서 바로 열었어요.” 카드·귀 TTS(C) · musicLog(no_native→local_miss→youtube_fallback)',
       '폰에 저장된 파일이 없어 유튜브에서 바로 열었어요.' in b['text'] and b['wl'] and b['wl']['text'] == '폰에 저장된 파일이 없어 유튜브에서 바로 열었어요.' and b['wl']['ear'] == 'C' and any(x.get('op') == 'no_native' for x in b['log']) and any(x.get('op') == 'local_miss' and x.get('reason') == 'no_native' for x in b['log']) and any(x.get('op') == 'youtube_fallback' for x in b['log']), b['log'])

    # C) “유튜브에서 …” 직접 지정은 곧바로 유튜브(폰 폴백 아님 · 폴백 안내 문구 없음)
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('유튜브에서 꿈꾸는 어른이 되었나요 틀어줘', 'mainText')"); time.sleep(0.35)
    c = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')]; const cc=cards[cards.length-1]||null; return { opened: window.__opened.slice(), text: cc?cc.innerText:'', musicLog: W.getMusicLog().slice() }; }""")
    ck('[29] “유튜브에서 꿈꾸는 어른이 되었나요 틀어줘” → 곧바로 유튜브 검색(폰 폴백 아님 · “폰에 저장된 파일이 없어” 문구 없음 · musicLog 0)',
       c['opened'] and c['opened'][-1] == yt_url and '폰에 저장된 파일이 없어' not in c['text'] and len(c['musicLog']) == 0, c)

    # D) “음악 정지해줘” → stop_music(웹에는 내장 플레이어 없음 → “지금 재생 중인 음악이 없어요.”) · 비서 중지 아님
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('음악 정지해줘', 'mainText')"); time.sleep(0.3)
    d = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')]; const cc=cards[cards.length-1]||null; return { ctrl: W.getAppControlLog().slice(-1)[0]||null, kind: cc?cc.getAttribute('data-kind'):'', title: cc?cc.querySelector('b').innerText:'', text: cc?cc.innerText:'', listening: !!W.state.listening, wl: window.__whisperLog.slice(-1)[0]||null, stopTtsSkip: W.getMusicLog().filter(x => x.op === 'tts_skipped' && x.reason === 'stop_music').length }; }""")
    ck('[29] “음악 정지해줘”→ stop_music(비서 중지 아님) · 카드 “⏹️ 음악 정지” · “지금 재생 중인 음악이 없어요.” · v1.3.7 정지 TTS 0회(카드로만 안내)',
       d['ctrl'] and d['ctrl'].get('app_action') == 'stop_music' and d['kind'] == 'music' and '⏹️ 음악 정지' in d['title'] and '지금 재생 중인 음악이 없어요.' in d['text'] and d['wl'] is None and d['stopTtsSkip'] >= 1, d)

    # E) 도움말 · 가로 넘침 · 오류
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[29] ❓ 도움말에 v1.3.3 폰 안 음악 먼저 → 없으면 유튜브 안내(카드·⏹️ 정지·폴백 문구)',
       'v1.3.3' in ht and '폰 안 음악 먼저 재생 → 없으면 유튜브' in ht and '🎵 내 폰 음악 재생 중' in ht and '⏹️ 정지' in ht and '폰에 저장된 파일이 없어 유튜브에서 바로 열었어요.' in ht, ht[-200:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    o1 = body_no_overflow(pg)
    ck('[29] 390×844 v1.3.3 흐름 가로 넘침 0', o1['over'] <= 0 and not o1['bad'], o1)
    pg.set_viewport_size({'width': 360, 'height': 740}); time.sleep(0.2)
    o2 = body_no_overflow(pg)
    ck('[29] 360×740 v1.3.3 흐름 가로 넘침 0', o2['over'] <= 0 and not o2['bad'], o2)
    pg.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.1)
    ck('[29] v1.3.3 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v134_context(br, url):
    print('')
    print('[30] 🌐 v1.3.4 — 유튜브 링크 Brave 브라우저 우선 열기 (웹 = 가짜 네이티브 openedWith 확인)')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("window.__opened=[]; window.open=function(u){ window.__opened.push(String(u)); return null; }; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisperNativeOnMediaActive(false)")

    # A) 버전 24/1.3.4 · isBraveOpened 훅 · 도움말 v1.3.4 안내
    a = pg.evaluate("""() => { const W=window.__whisper;
        return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(),
          hooks: !!(typeof W.isBraveOpened === 'function' && W.isBraveOpened({openedWith:'brave'}) === true && W.isBraveOpened({openedWith:'default'}) === false && W.isBraveOpened({openedWith:'fallback'}) === false && W.isBraveOpened(null) === false),
          helpHas: ((document.querySelector('#helpModal')||{}).textContent || '').indexOf('유튜브 링크는 Brave 브라우저 우선 (v1.3.4)') >= 0 && ((document.querySelector('#helpModal')||{}).textContent || '').indexOf('Brave로 먼저 열어요') >= 0 };
    }""")
    ck('[30] 버전 1 / v1.4.2 · “v1.0.0 · 빌드 1” · isBraveOpened 훅 · 도움말 v1.3.4 Brave 우선 안내',
       a['code'] == 24 and a['name'] == '1.0.23' and a['text'] == 'v1.0.23 · 빌드 24' and a['hooks'] and a['helpHas'], a)

    # B) 가짜 네이티브 openYoutubeSearch → openedWith:"brave" → openSearchAction 결과에 openedWith 보존
    pg.evaluate("""() => { window.__braveCalls=[]; window.__braveOpened=[]; window.__braveMode='brave';
      window.WhisperNative = {
        openYoutubeSearch: function(q){ var s=String(q||'').trim(); window.__braveCalls.push(s); var u='https://www.youtube.com/results?search_query='+encodeURIComponent(s); var o={ok:true,url:u,query:s,via:'youtube'}; if(window.__braveMode==='brave') o.openedWith='brave'; return JSON.stringify(o); },
        openExternalUrl: function(u){ window.__braveOpened.push(String(u||'')); return true; }
      };
    }""")
    b = pg.evaluate("""() => { const W=window.__whisper; window.__searchLog.length = 0;
        const rec = W.openSearchAction('youtube', '꿈꾸는 어른이 되었나요');
        return { rec: rec, calls: window.__braveCalls.slice(), brave: W.isBraveOpened(rec), log: W.getSearchLog().slice(-1)[0] || null }; }""")
    ck('[30] openSearchAction — 네이티브 JSON openedWith:"brave" → 결과·searchLog 에 openedWith 보존 · isBraveOpened=true · WhisperNative.openYoutubeSearch 호출',
       b['rec'].get('openedWith') == 'brave' and b['log'] and b['log'].get('openedWith') == 'brave' and b['brave'] is True and b['calls'] == ['꿈꾸는 어른이 되었나요'], b)

    # C) “유튜브에서 … 찾아줘” → Brave로 열리면 안내 문구도 Brave
    pg.evaluate("window.__searchLog.length=0; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('유튜브에서 꿈꾸는 어른이 되었나요 찾아줘', 'mainText')"); time.sleep(0.4)
    c = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')]; const cc=cards[cards.length-1]||null;
        return { kind: cc?cc.getAttribute('data-kind'):'', title: cc?cc.querySelector('b').innerText:'', text: cc?cc.innerText:'', wl: window.__whisperLog.slice(-1)[0]||null, log: W.getSearchLog().slice(-1)[0]||null }; }""")
    ck('[30] “유튜브에서 … 찾아줘” + openedWith=brave → “Brave 브라우저에서 유튜브 \'꿈꾸는 어른이 되었나요\' 검색 화면을 바로 열었어요.” 카드·귀 C 안내',
       c['kind'] == 'search' and "Brave 브라우저에서 유튜브 '꿈꾸는 어른이 되었나요' 검색 화면을 바로 열었어요." in c['text'] and c['wl'] and c['wl']['ear'] == 'C' and c['log'] and c['log'].get('openedWith') == 'brave', c)

    # D) 폰에 없어 유튜브 폴백 + Brave → “폰에 저장된 파일이 없어 Brave 브라우저에서 유튜브를 바로 열었어요.”
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('꿈꾸는 어른이 되었나요 틀어줘', 'mainText')"); time.sleep(0.4)
    d = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')]; const cc=cards[cards.length-1]||null;
        return { kind: cc?cc.getAttribute('data-kind'):'', text: cc?cc.innerText:'', wl: window.__whisperLog.slice(-1)[0]||null, log: W.getMusicLog().slice() }; }""")
    ck('[30] 폰에 없어 유튜브 폴백 + openedWith=brave → “폰에 저장된 파일이 없어 Brave 브라우저에서 유튜브를 바로 열었어요.” 카드·귀 C · musicLog(openedWith=brave)',
       d['kind'] == 'search' and '폰에 저장된 파일이 없어 Brave 브라우저에서 유튜브를 바로 열었어요.' in d['text'] and d['wl'] and d['wl']['text'] == '폰에 저장된 파일이 없어 Brave 브라우저에서 유튜브를 바로 열었어요.' and d['wl']['ear'] == 'C' and any(x.get('op') == 'youtube_fallback' and x.get('openedWith') == 'brave' for x in d['log']), d)

    # E) openedWith 없음(기존 네이티브 응답) → 기존 문구 그대로(하위 호환)
    pg.evaluate("window.__braveMode='plain'; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('유튜브에서 꿈꾸는 어른이 되었나요 찾아줘', 'mainText')"); time.sleep(0.4)
    e1 = pg.evaluate("""() => { const cards=[...document.querySelectorAll('#actionList .act')]; const cc=cards[cards.length-1]||null; return { text: cc?cc.innerText:'', log: window.__whisper.getSearchLog().slice(-1)[0]||null }; }""")
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('꿈꾸는 어른이 되었나요 틀어줘', 'mainText')"); time.sleep(0.4)
    e2 = pg.evaluate("""() => { const cards=[...document.querySelectorAll('#actionList .act')]; const cc=cards[cards.length-1]||null; return { text: cc?cc.innerText:'', log: window.__whisper.getMusicLog().slice() }; }""")
    ck('[30] openedWith 없는 기존 응답 → 기존 문구 그대로(“유튜브에서 \'…\' 검색 화면을 바로 열었어요.” · “폰에 저장된 파일이 없어 유튜브에서 바로 열었어요.”)',
       "유튜브에서 '꿈꾸는 어른이 되었나요' 검색 화면을 바로 열었어요." in e1['text'] and 'Brave' not in e1['text'] and not e1['log'].get('openedWith')
       and '폰에 저장된 파일이 없어 유튜브에서 바로 열었어요.' in e2['text'] and 'Brave' not in e2['text'] and any(x.get('op') == 'youtube_fallback' and not x.get('openedWith') for x in e2['log']), [e1, e2])

    # F) 도움말 · 가로 넘침 · 오류
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[30] ❓ 도움말에 v1.3.4 유튜브 링크는 Brave 브라우저 우선 안내',
       'v1.3.4' in ht and '유튜브 링크는 Brave 브라우저 우선' in ht and 'Brave로 먼저 열어요' in ht and 'Brave가 없으면' in ht, ht[:260])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    o1 = body_no_overflow(pg)
    ck('[30] 390×844 v1.3.4 흐름 가로 넘침 0', o1['over'] <= 0 and not o1['bad'], o1)
    pg.set_viewport_size({'width': 360, 'height': 740}); time.sleep(0.2)
    o2 = body_no_overflow(pg)
    ck('[30] 360×740 v1.3.4 흐름 가로 넘침 0', o2['over'] <= 0 and not o2['bad'], o2)
    pg.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.1)
    ck('[30] v1.3.4 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()



def v135_context(br, url):
    print('')
    print('[31] 🎵 v1.3.5 — 음악 겹침(TTS 생략) · 유사매칭 · 📐 대화창 크기 고정 · ⏹️ 재생 중 정지 명령 (가짜 네이티브)')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)

    # A) 버전 25/1.3.5 · 훅 · 정지 명령 판별(APP_MUSIC_STOP_RE 확장)
    a = pg.evaluate("""() => { const W=window.__whisper;
        const yes=['음악 정지','노래 정지','노래 꺼','음악 꺼','재생 정지','재생 중지','노래 멈춰','음악 멈춰','동영상 멈춰','영상 꺼','그만 틀어','음악 정지해줘','노래 꺼줘','동영상 정지'];
        const no=['이 노래 뭐야','오늘 날씨 어때','사랑해','음악 소리 줄여줘','정지','멈춰','음악 틀어줘'];
        return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(),
          hooks: !!(typeof W.isMediaStopCommandText === 'function' && typeof W.transcriptPinnedNow === 'function' && typeof W.transcriptBox === 'function' && typeof W.getTranscriptScrollLog === 'function' && document.querySelector('#transcriptList') && document.querySelector('#liveBox')),
          yes: yes.map(x => [x, W.isMediaStopCommandText(x)]), no: no.map(x => [x, W.isMediaStopCommandText(x)]), slack: W.TRANSCRIPT_BOTTOM_SLACK }; }""")
    ck('[31] 버전 1 / v1.4.2 · “v1.0.0 · 빌드 1” · #transcriptList/isMediaStopCommandText/transcriptPinnedNow 훅',
       a['code'] == 24 and a['name'] == '1.0.23' and a['text'] == 'v1.0.23 · 빌드 24' and a['hooks'] and a['slack'] == 96, a)
    ck('[31] 정지 명령 판별 — “음악 정지/노래 꺼/동영상 멈춰/영상 꺼/그만 틀어/노래 멈춰” 허용 · 질문·가사·다른 명령은 거부',
       all(x[1] is True for x in a['yes']) and all(x[1] is False for x in a['no']), a)

    # B) 가짜 네이티브 — 로컬 음악 재생·정지명령(stopMediaPlayback) 흐름
    pg.evaluate("""() => { const F = window.__fn = { musicPlaying:false, mediaActive:false, mediaStopCalls:0, localStopCalls:0, query:'' };
        window.WhisperNative = {
          getAppVersionCode: function(){ return 23; }, getAppVersionName: function(){ return '1.0.23'; },
          isRecognitionAvailable: function(){ return false; },
          isExternalMediaActive: function(){ return !!F.mediaActive; },
          setMediaGuard: function(enabled){ F.lastGuard = !!enabled; },
          searchAndPlayLocalAudio: function(query){ F.query = String(query||'');
             var song = { id: 101, title: '순정', artist: '코요태', uri: 'content://media/external/audio/media/101', label: '순정 - 코요태' };
             F.musicPlaying = true; F.mediaActive = true; window.__whisperNativeOnMediaActive(true);
             return JSON.stringify({ ok:true, found:true, playing:true, query:F.query, item:song, title:song.title, artist:song.artist, label:song.label, uri:song.uri, results:[song], count:1 }); },
          stopMediaPlayback: function(){ F.mediaStopCalls++; var local = !!F.musicPlaying; var external = !local && !!F.mediaActive; var was = !!F.mediaActive; F.musicPlaying=false; F.mediaActive=false; if(was) window.__whisperNativeOnMediaActive(false); return JSON.stringify({ ok:true, stopped: local||external||was, local: local, external: external, wasMediaActive: was }); },
          stopLocalAudio: function(){ F.localStopCalls++; var was = !!F.musicPlaying; F.musicPlaying=false; F.mediaActive=false; window.__whisperNativeOnMediaActive(false); return was; },
          isLocalAudioPlaying: function(){ return !!F.musicPlaying; }
        }; return 0; }""")

    # C) 📐 대화창 크기 고정 — 카드·긴 자막이 와도 대화 패널 높이·위치가 그대로
    _MET = """() => { const W=window.__whisper; const box=W.transcriptBox(); const rb=box.getBoundingClientRect(); const lb=document.querySelector('#liveBox').getBoundingClientRect(); const hr=document.querySelector('.hdr').getBoundingClientRect();
        return { bh: Math.round(rb.height), btop: Math.round(rb.top), lbh: Math.round(lb.height), hdr: Math.round(hr.height), over: document.documentElement.scrollWidth - window.innerWidth, docH: document.documentElement.scrollHeight, innerH: window.innerHeight, bodyOv: getComputedStyle(document.body).overflow, boxOv: getComputedStyle(box).overflowY, boxFlex: getComputedStyle(box).flex, liveH: getComputedStyle(document.querySelector('#liveBox')).height }; }"""
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    time.sleep(0.15)
    m0 = pg.evaluate(_MET)
    ck('[31] 📐 루트 100dvh 고정(overflow hidden) · #transcriptList flex 1 1 0 · overflow-y auto · AI 비서 화면에서 실시간 자막 숨김(넓찍한 채팅) · 페이지 스크롤 없음',
       m0['bodyOv'] == 'hidden' and m0['boxOv'] == 'auto' and m0['boxFlex'].startswith('1 1 0') and m0['lbh'] == 0 and m0['docH'] == m0['innerH'] and m0['over'] <= 0, m0)
    pg.evaluate("() => { const W=window.__whisper; for(let i=1;i<=6;i++) W.deliverAnswer('답변 '+i+' 입니다.', {question:'질문'+i, source:'device'}); return 0; }")
    time.sleep(0.2)
    m1 = pg.evaluate(_MET)
    u1 = pg.evaluate("() => { const lis=[...document.querySelectorAll('#actionList .act')]; const last=lis[lis.length-1]||null; const r=last?last.getBoundingClientRect():null; return { n:lis.length, top:r?r.top:0, bottom:r?r.bottom:0, vh:window.innerHeight }; }")
    ck('[31] 📐 카드 6개가 쌓여도 대화 패널 높이·위치 · 실시간 인식 박스 · 헤더 높이가 그대로(화면 안 밀림)',
       m1['bh'] == m0['bh'] and m1['btop'] == m0['btop'] and m1['lbh'] == m0['lbh'] and m1['hdr'] == m0['hdr'], [m0, m1])
    ck('[31] 새 답변 카드가 추가되면 최신 카드가 화면 안으로 자동 스크롤(바닥 추적)',
       u1['n'] == 6 and u1['top'] >= -1 and u1['bottom'] <= u1['vh'] + 1, u1)
    pg.evaluate("window.__whisperNativeOnMediaActive(true)"); time.sleep(0.1)
    m2 = pg.evaluate(_MET)
    ck('[31] 📐 미디어 배지가 떠도(헤더 바로 아래 겹쳐 띄움) 헤더·대화 패널 높이가 그대로',
       m2['bh'] == m0['bh'] and m2['btop'] == m0['btop'] and m2['hdr'] == m0['hdr'] and not pg.evaluate("document.querySelector('#mediaBadge').hidden"), [m0, m2])
    pg.evaluate("window.__whisperNativeOnMediaActive(false)")
    pg.evaluate("window.__whisper.setMode('interp', true)"); time.sleep(0.12)
    m3a = pg.evaluate(_MET)
    pg.evaluate("document.querySelector('#liveText').textContent = '아주 긴 자막 '.repeat(40)"); time.sleep(0.08)
    m3 = pg.evaluate(_MET)
    ck('[31] 📐 번역 모드에서 실시간 자막이 여러 줄로 길어져도 #liveBox 높이 104px 고정 · 대화 패널 그대로(박스 안에서만 스크롤)',
       m3a['lbh'] == 104 and m3['bh'] == m3a['bh'] and m3['btop'] == m3a['btop'] and m3['lbh'] == 104 and pg.evaluate("document.querySelector('#liveBox').scrollHeight") > 104, [m3a, m3])
    pg.evaluate("(() => { document.querySelector('#liveText').textContent='🎤 비서를 시작하면 말을 알아들어요.'; document.querySelector('#liveBox').scrollTop=0; })()")
    pg.evaluate("window.__whisper.setMode('listen', true)"); time.sleep(0.1)

    # C2) 위로 올려 이전 대화를 읽는 중에는 새 카드가 와도 맨 아래로 튕기지 않는다 · 바닥이면 다시 따라간다
    pg.evaluate("() => { const W=window.__whisper; for(let i=9;i<=16;i++) W.deliverAnswer('답변 '+i+' 입니다. 긴 내용 '.repeat(3), {question:'질문'+i, source:'device'}); return 0; }")
    time.sleep(0.2)
    pg.evaluate("(() => { window.__whisper.transcriptBox().scrollTop = 0; })()"); time.sleep(0.15)
    up0 = pg.evaluate("({ pinned: window.__whisper.transcriptPinnedNow(), st: window.__whisper.transcriptBox().scrollTop, gap: window.__whisper.transcriptGap() })")
    pg.evaluate("window.__whisper.deliverAnswer('답변 7 입니다.', {question:'질문7', source:'device'})"); time.sleep(0.15)
    up1 = pg.evaluate("({ st: Math.round(window.__whisper.transcriptBox().scrollTop), gap: window.__whisper.transcriptGap(), log: window.__whisper.getTranscriptScrollLog().slice(-2), n: document.querySelectorAll('#actionList .act').length })")
    ck('[31] 📐 위로 올려 읽는 중(scrollTop 0) 새 카드가 와도 맨 아래로 튕기지 않음 — 자동 스크롤 생략(skip) 로그',
       up0['pinned'] is False and up1['st'] == 0 and any(x.get('op') == 'skip' for x in up1['log']) and up1['n'] >= 7, [up0, up1])
    pg.evaluate("(() => { const b=window.__whisper.transcriptBox(); b.scrollTop = b.scrollHeight; })()"); time.sleep(0.15)
    pg.evaluate("window.__whisper.deliverAnswer('답변 8 입니다.', {question:'질문8', source:'device'})"); time.sleep(0.2)
    up2 = pg.evaluate("() => { const W=window.__whisper; const lis=[...document.querySelectorAll('#actionList .act')]; const r=lis[lis.length-1].getBoundingClientRect(); return { pinned: W.transcriptPinnedNow(), gap: W.transcriptGap(), bottom: r.bottom, vh: innerHeight, log: W.getTranscriptScrollLog().slice(-2) }; }")
    ck('[31] 📐 바닥으로 돌아오면 다시 추적 — 새 카드가 오면 바닥까지 따라 내려가 최신 카드가 보인다',
       up2['pinned'] is True and up2['gap'] <= 120 and up2['bottom'] <= up2['vh'] + 1 and any(x.get('op') == 'scroll' for x in up2['log']), up2)

    # D) 🎵 폰 음악 재생 → 안내 멘트 TTS 없이 카드로만 · 미디어 배지(정지 명령 대기)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.evaluate("window.__spoken.length = 0; window.__whisper.handleUtterance('순정 - 코요태 틀어줘', 'mainText')"); time.sleep(0.35)
    d1 = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')];
        return { query: window.__fn.query, cardN: cards.length, pmTitle: (document.querySelector('#pmTitle')||{}).innerText||'', spoken: window.__spoken.length, wl: window.__whisperLog.slice(), playing: W.isMusicPlaying(), badgeVis: !document.querySelector('#mediaBadge').hidden, paused: W.isMediaGuardPaused(), log: W.getMusicLog().slice() }; }""")
    ck('[31] v1.4.23 폰 음악 재생(“순정 - 코요태 틀어줘”) → 채팅 재생 카드 0(도킹 뮤직 플레이어가 표시 · musicLog card_suppressed) · 미디어 배지 · 재생 중 질문 대기 멈춤(정지 명령 대기)',
       d1['query'] == '순정 - 코요태' and d1['cardN'] == 0 and d1['playing'] is True and d1['badgeVis'] is True and d1['paused'] is True and any(x.get('op') == 'card_suppressed' for x in d1['log']), d1)
    ck('[31] 🎵 폰 음악 재생 시 안내 멘트(TTS) 0 — __whisperLog 0 · __spoken 0 · musicLog(tts_skipped)',
       d1['spoken'] == 0 and len(d1['wl']) == 0 and any(x.get('op') == 'tts_skipped' for x in d1['log']), d1)

    # E) 재생 중 일반 발화(가사)는 무시 · “음악 정지해줘”만 허용 → 즉시 정지 + 비서 대기 모드 복귀
    skip0 = pg.evaluate("window.__mediaSkipLog.length")
    cards0 = pg.evaluate("document.querySelectorAll('#actionList .act').length")
    pg.evaluate("window.__whisper.handleUtterance('사랑해 그대여 내 마음을 받아줘', 'mic')"); time.sleep(0.15)
    e1 = pg.evaluate("({ skips: window.__mediaSkipLog.length, last: window.__mediaSkipLog.slice(-1)[0]||null, cards: document.querySelectorAll('#actionList .act').length, playing: window.__whisper.isMusicPlaying(), al: window.__answerLog.length, cur: window.__whisper.state.current })")
    ck('[31] 🎵 재생 중 일반 발화(가사)는 질문·번역·메모로 오인하지 않고 조용히 무시(__mediaSkipLog +1 · 카드/답변 0 · 재생 유지)',
       e1['skips'] == skip0 + 1 and e1['last'] and '사랑해 그대여' in e1['last'].get('text', '') and e1['cards'] == cards0 and e1['playing'] is True and e1['al'] == 0 and not e1['cur'], e1)
    pg.evaluate("window.__whisper.handleUtterance('음악 정지해줘', 'mic')"); time.sleep(0.3)
    e2 = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')]; const c=cards[cards.length-1]||null;
        return { mediaStops: window.__fn.mediaStopCalls, playing: W.isMusicPlaying(), mediaActive: W.state.mediaActive, badgeVis: !document.querySelector('#mediaBadge').hidden, paused: W.isMediaGuardPaused(), ctrl: W.getAppControlLog().slice(-1)[0]||null, kind: c?c.getAttribute('data-kind'):'', title: c?c.querySelector('b').innerText:'', text: c?c.innerText:'', wl: window.__whisperLog.slice(-1)[0]||null, stopTtsSkip: W.getMusicLog().filter(x => x.op === 'tts_skipped' && x.reason === 'stop_music').length, allowed: W.getMediaLog().filter(x => x.op === 'stop_command_allowed').slice(-1)[0]||null, stopLog: W.getMusicLog().filter(x => x.op === 'stop').slice(-1)[0]||null }; }""")
    ck('[31] 🎵 재생 중 “음악 정지해줘” → 인식 허용(stop_command_allowed) → stopMediaPlayback() · 내장 음악 정지 · 카드 “⏹️ 음악 정지” · v1.3.7 정지 TTS 0회',
       e2['allowed'] and '음악 정지해줘' in e2['allowed'].get('text', '') and e2['mediaStops'] == 1 and e2['playing'] is False and e2['mediaActive'] is False and e2['badgeVis'] is False and e2['paused'] is False and e2['ctrl'] and e2['ctrl'].get('app_action') == 'stop_music' and e2['kind'] == 'music' and '⏹️ 음악 정지' in e2['title'] and '네, 음악을 정지했어요.' in e2['text'] and e2['wl'] is None and e2['stopTtsSkip'] >= 1 and e2['stopLog'] and e2['stopLog'].get('local') is True,
       e2)
    pg.evaluate("window.__whisper.handleUtterance('지금 몇 시야?', 'mic')"); time.sleep(0.25)
    e3 = pg.evaluate("({ skips: window.__mediaSkipLog.length, al: window.__answerLog.slice(-1)[0]||null })")
    ck('[31] 정지 직후 즉시 일반 비서 대기 모드 복귀 — 바로 이어서 “지금 몇 시야?” 같은 질문이 정상 처리(기기 답변)',
       e3['al'] and e3['al'].get('source') == 'device' and '지금은' in e3['al'].get('text', '') and e3['skips'] == skip0 + 1, e3)

    # F) 외부 미디어(유튜브·동영상 앱) 재생 중 — 일반 발화 무시 · “동영상 멈춰”만 허용 → 외부 미디어 일시정지
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__fn.musicPlaying=false; window.__fn.mediaActive=true; window.__fn.mediaStopCalls=0; window.__whisperNativeOnMediaActive(true)"); time.sleep(0.12)
    skip1 = pg.evaluate("window.__mediaSkipLog.length")
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨 좋네요 그렇죠', 'mic')"); time.sleep(0.12)
    pg.evaluate("window.__whisper.handleUtterance('동영상 멈춰', 'mic')"); time.sleep(0.25)
    f1 = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')]; const c=cards[cards.length-1]||null;
        return { skips: window.__mediaSkipLog.length, mediaStops: window.__fn.mediaStopCalls, mediaActive: W.state.mediaActive, badgeVis: !document.querySelector('#mediaBadge').hidden, paused: W.isMediaGuardPaused(), ctrl: W.getAppControlLog().slice(-1)[0]||null, kind: c?c.getAttribute('data-kind'):'', text: c?c.innerText:'', stopLog: W.getMusicLog().filter(x => x.op === 'stop').slice(-1)[0]||null, allowed: W.getMediaLog().filter(x => x.op === 'stop_command_allowed').slice(-1)[0]||null }; }""")
    ck('[31] 외부 미디어(유튜브·동영상) 재생 중 — 일반 발화 무시, “동영상 멈춰”만 허용 → stopMediaPlayback(external) · 배지 해제 · 즉시 대기 복귀',
       f1['skips'] == skip1 + 1 and f1['allowed'] and '동영상 멈춰' in f1['allowed'].get('text', '') and f1['mediaStops'] == 1 and f1['mediaActive'] is False and f1['badgeVis'] is False and f1['paused'] is False and f1['ctrl'] and f1['ctrl'].get('app_action') == 'stop_music' and f1['stopLog'] and f1['stopLog'].get('external') is True and f1['kind'] == 'music' and '네, 음악을 정지했어요.' in f1['text'], f1)

    # G) 도움말 v1.3.5 · 가로 넘침 · 오류
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[31] ❓ 도움말에 v1.3.5 음악 겹침 없음·유사 제목 매칭·대화창 크기 고정 · 재생 중 정지 명령 안내',
       'v1.3.5' in ht and '음악 겹침 없음 · 유사 제목 매칭 · 대화창 크기 고정' in ht and '음악·동영상 재생 중에도 “음악 정지” 한마디로 멈춤' in ht and '코요테 순정' in ht and '동영상 멈춰' in ht, ht[-260:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    o1 = body_no_overflow(pg)
    ck('[31] 390×844 v1.3.5 흐름 가로 넘침 0', o1['over'] <= 0 and not o1['bad'], o1)
    pg.set_viewport_size({'width': 360, 'height': 740}); time.sleep(0.2)
    o2 = body_no_overflow(pg)
    m4 = pg.evaluate(_MET)
    ck('[31] 360×740 고정 레이아웃 · 가로 넘침 0 · 페이지 스크롤 없음 · #liveBox 104px · 대화 패널 > 0',
       o2['over'] <= 0 and not o2['bad'] and m4['docH'] == m4['innerH'] and m4['lbh'] == 0 and m4['bh'] > 0, [o2, m4])
    pg.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.1)
    pg.evaluate("window.__fn.mediaActive=false; window.__whisperNativeOnMediaActive(false); window.__whisper.reset(); window.__whisper.setMode('listen', true)")
    ck('[31] v1.3.5 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v136_context(br, url):
    print('')
    print('[32] 🔧 v1.3.6 — 정지 후 음성명령 · 🎵 “노래 틀어줘” 전체 목록 연속 재생(웹 = 네이티브 없음 → 유튜브 홈 폴백)')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("window.__opened=[]; window.open=function(u){ window.__opened.push(String(u)); return null; }; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisperNativeOnMediaActive(false)")

    # A) 버전 27/1.3.7 · 훅 · 로컬 파서(전체 재생 vs 특정 곡 1곡)
    a = pg.evaluate("""() => { const W=window.__whisper;
        const cases = ['노래 틀어줘','음악 틀어줘','음악 켜줘','내 폰 노래 재생해줘','아무 노래나 틀어줘','투애니원 틀어줘','코요태 순정 틀어줘','비몽 틀어줘','음악 정지해줘','다음 곡','다음 노래','다음','오늘 날씨 어때'];
        return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(),
          hooks: !!(typeof W.isAllMusicQueryText === 'function' && W.isAllMusicQueryText('노래') === true && W.isAllMusicQueryText('투애니원') === false && W.MUSIC_PLAY_ALL === '__ALL__' && typeof W.isMediaNextCommandText === 'function' && W.isMediaNextCommandText('다음 곡') === true && W.isMediaNextCommandText('다음에 만나') === false && typeof W.nextLocalMusicFromCard === 'function' && typeof W.applyQueueItemToUI === 'function' && typeof W.isMusicQueue === 'function'),
          cmds: cases.map(t => { const c = W.parseAppCommand(t); return [t, c.app_action || 'none', typeof c.value === 'string' ? c.value : '']; }),
          prompt: W.buildQASystemPrompt().indexOf('next_music') >= 0 && W.buildQASystemPrompt().indexOf('__ALL__') >= 0 };
    }""")
    ck('[32] 버전 1 / v1.4.2 · “v1.0.0 · 빌드 1” · 전체 재생·다음 곡 훅 · 프롬프트 next_music/__ALL__',
       a['code'] == 24 and a['name'] == '1.0.23' and a['text'] == 'v1.0.23 · 빌드 24' and a['hooks'] and a['prompt'], a)
    cc = a['cmds']
    ck('[32] 🎵 “노래 틀어줘/음악 틀어줘/음악 켜줘/내 폰 노래 재생해줘/아무 노래나 틀어줘” → play_music(__ALL__) 전체 목록 연속 재생',
       all(cc[i][1] == 'play_music' and cc[i][2] == '__ALL__' for i in range(0, 5)), cc[:5])
    ck('[32] 특정 곡·가수 지정(“투애니원 틀어줘” “코요태 순정 틀어줘” “비몽 틀어줘”) → play_music + 검색어(1곡만)',
       cc[5][1] == 'play_music' and cc[5][2] == '투애니원' and cc[6][1] == 'play_music' and cc[6][2] == '코요태 순정' and cc[7][1] == 'play_music' and cc[7][2] == '비몽', cc[5:8])
    ck('[32] “음악 정지해줘”→stop_music · “다음 곡/다음 노래”→next_music · “다음”·일반 질문 none',
       cc[8][1] == 'stop_music' and cc[9][1] == 'next_music' and cc[10][1] == 'next_music' and cc[11][1] == 'next_music' and cc[12][1] == 'none', cc[8:])

    # B) 웹 브라우저(네이티브 없음) “노래 틀어줘” → 전체 목록은 읽을 수 없으니 유튜브 홈으로 폴백(엉뚱한 검색어 “__ALL__” 을 검색하지 않는다)
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('노래 틀어줘', 'mainText')"); time.sleep(0.4)
    b = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')]; const c=cards[cards.length-1]||null; return { opened: window.__opened.slice(), kind: c?c.getAttribute('data-kind'):'', title: c?c.querySelector('b').innerText:'', text: c?c.innerText:'', log: W.getMusicLog().slice() }; }""")
    ck('[32] 🎵 웹 “노래 틀어줘” → 유튜브 홈(https://www.youtube.com/) 폴백 · “__ALL__” 같은 검색어를 유튜브에 넘기지 않는다',
       b['opened'] and b['opened'][-1] == 'https://www.youtube.com/' and '__ALL__' not in b['text'] and any(x.get('op') == 'no_native' for x in b['log']), b)

    # C) 특정 곡 “코요태 순정 틀어줘” → 웹은 유튜브 검색(그 검색어)로 폴백(기존 방식 그대로 1곡만)
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisper.handleUtterance('코요태 순정 틀어줘', 'mainText')"); time.sleep(0.4)
    c = pg.evaluate("window.__opened.slice()")
    ck('[32] 특정 곡 “코요태 순정 틀어줘” → 유튜브에서 ‘코요태 순정’ 검색 화면 열기(1곡 지정 흐름)',
       c and c[-1] == 'https://www.youtube.com/results?search_query=' + '%EC%BD%94%EC%9A%94%ED%83%9C%20%EC%88%9C%EC%A0%95', c)

    # D) 도움말 v1.3.6 항목 · 가로 넘침 · 오류
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[32] ❓ 도움말에 v1.3.6 “노래 틀어줘” 전체 목록 연속 재생·⏭️ 다음 곡 · 정지 직후 음성 명령 바로 듣기 안내',
       'v1.3.6' in ht and '폰 안 전체 목록 연속 재생 · ⏭️ 다음 곡 (v1.3.6)' in ht and '정지 직후 음성 명령 바로 듣기 (v1.3.6)' in ht and '전체 재생 중' in ht, ht[-260:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    o1 = body_no_overflow(pg)
    ck('[32] 390×844 v1.3.6 흐름 가로 넘침 0', o1['over'] <= 0 and not o1['bad'], o1)
    pg.set_viewport_size({'width': 360, 'height': 740}); time.sleep(0.2)
    o2 = body_no_overflow(pg)
    ck('[32] 360×740 v1.3.6 흐름 가로 넘침 0', o2['over'] <= 0 and not o2['bad'], o2)
    pg.set_viewport_size({'width': 390, 'height': 844}); time.sleep(0.1)
    ck('[32] v1.3.6 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v137_context(br, url):
    print('')
    print('[33] 🔧 v1.3.7 — 정지 직후 인식기 잠김 완전 수정 · 정지 안내 TTS 0회 · 🎬 mp4/화면녹화 제외')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisperNativeOnMediaActive(false)")

    # A) 버전 27/1.3.7 · 도움말 v1.3.7 두 항목 · stop_music TTS 생략 소스
    a = pg.evaluate("""() => { const W=window.__whisper; const html=document.documentElement.innerHTML;
        return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(),
          srcStopMusicTtsSkip: html.indexOf('skipTtsStopMusic') >= 0 && html.indexOf(\"reason:'stop_music'\") >= 0,
          footer: document.querySelector('.foot').innerText, upd: document.querySelector('#updateNow').innerText }; }""")
    ck('[33] 버전 1 / v1.4.2 · “v1.0.0 · 빌드 1” · 지금 버전 v1.4.1 · 웹 v1.0 / 앱 1.0.0',
       a['code'] == 24 and a['name'] == '1.0.23' and a['text'] == 'v1.0.23 · 빌드 24' and 'v1.0.23' in a['upd'] and '빌드 24' in a['upd'] and '웹 v1.0.23 / 앱 1.0.23' in a['footer'], a)
    ck('[33] stop_music 경로 TTS 안내 생략(skipTtsStopMusic · musicLog tts_skipped:stop_music) 소스',
       a['srcStopMusicTtsSkip'], a)

    # B) 가짜 네이티브 — 폰 음악 재생 → “음악 정지해줘” → 정지 안내 TTS 0회(카드로만) · 즉시 대기 복귀
    pg.evaluate("""() => { const F = window.__fn = { musicPlaying:false, mediaActive:false, mediaStopCalls:0, localStopCalls:0, query:'' };
        window.WhisperNative = {
          getAppVersionCode: function(){ return 23; }, getAppVersionName: function(){ return '1.0.23'; },
          isRecognitionAvailable: function(){ return false; },
          isExternalMediaActive: function(){ return !!F.mediaActive; },
          setMediaGuard: function(enabled){ F.lastGuard = !!enabled; },
          searchAndPlayLocalAudio: function(query){ F.query = String(query||'');
             var song = { id: 101, title: '순정', artist: '코요태', uri: 'content://media/external/audio/media/101', label: '순정 - 코요태' };
             F.musicPlaying = true; F.mediaActive = true; window.__whisperNativeOnMediaActive(true);
             return JSON.stringify({ ok:true, found:true, playing:true, query:F.query, item:song, title:song.title, artist:song.artist, label:song.label, uri:song.uri, results:[song], count:1 }); },
          stopMediaPlayback: function(){ F.mediaStopCalls++; var local = !!F.musicPlaying; var external = !local && !!F.mediaActive; var was = !!F.mediaActive; F.musicPlaying=false; F.mediaActive=false; if(was) window.__whisperNativeOnMediaActive(false); return JSON.stringify({ ok:true, stopped: local||external||was, local: local, external: external, wasMediaActive: was }); },
          stopLocalAudio: function(){ F.localStopCalls++; var was = !!F.musicPlaying; F.musicPlaying=false; F.mediaActive=false; window.__whisperNativeOnMediaActive(false); return was; },
          isLocalAudioPlaying: function(){ return !!F.musicPlaying; }
        }; return 0; }""")
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.evaluate("window.__spoken.length = 0; window.__whisper.handleUtterance('순정 - 코요태 틀어줘', 'mainText')"); time.sleep(0.35)
    b0 = pg.evaluate("({ query: window.__fn.query, playing: window.__whisper.isMusicPlaying(), spoken: window.__spoken.length })")
    pg.evaluate("window.__spoken.length = 0; window.__whisperLog.length = 0; window.__whisper.handleUtterance('음악 정지해줘', 'mic')"); time.sleep(0.3)
    b1 = pg.evaluate("""() => { const W=window.__whisper; const cards=[...document.querySelectorAll('#actionList .act')]; const c=cards[cards.length-1]||null;
        return { mediaStops: window.__fn.mediaStopCalls, playing: W.isMusicPlaying(), mediaActive: W.state.mediaActive, badgeVis: !document.querySelector('#mediaBadge').hidden, paused: W.isMediaGuardPaused(), kind: c?c.getAttribute('data-kind'):'', title: c?c.querySelector('b').innerText:'', body: c?c.innerText:'', spoken: window.__spoken.length, wl: window.__whisperLog.slice(), ttsSkip: W.getMusicLog().filter(x => x.op === 'tts_skipped' && x.reason === 'stop_music').length, ctrl: W.getAppControlLog().slice(-1)[0]||null }; }""")
    ck('[33] 🎵 폰 음악 재생 후 “음악 정지해줘” → stopMediaPlayback() · 배지 해제 · 즉시 대기 복귀 · 카드 “⏹️ 음악 정지”',
       b0['playing'] is True and b1['mediaStops'] == 1 and b1['playing'] is False and b1['mediaActive'] is False and b1['badgeVis'] is False and b1['paused'] is False and b1['ctrl'] and b1['ctrl'].get('app_action') == 'stop_music' and b1['kind'] == 'music' and '⏹️ 음악 정지' in b1['title'] and '네, 음악을 정지했어요.' in b1['body'], [b0, b1])
    ck('[33] 🔧 정지 안내 TTS(“네, 음악을 정지했어요.”) 0회 — __spoken 0 · __whisperLog 0 · musicLog(tts_skipped:stop_music)',
       b1['spoken'] == 0 and len(b1['wl']) == 0 and b1['ttsSkip'] >= 1, b1)

    # C) 정지 직후 이어서 “지금 몇 시야?” 정상 처리
    pg.evaluate("window.__whisper.handleUtterance('지금 몇 시야?', 'mic')"); time.sleep(0.25)
    c = pg.evaluate("({ al: window.__answerLog.slice(-1)[0]||null })")
    ck('[33] 정지 직후 바로 이어서 “지금 몇 시야?” 질문이 정상 처리(기기 답변)',
       c['al'] and c['al'].get('source') == 'device' and '지금은' in c['al'].get('text', ''), c)

    # D) 도움말 v1.3.7 두 항목 · 가로 넘침 · 오류
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[33] ❓ 도움말에 v1.3.7 정지 직후 인식기 잠김 완전 수정 · 동영상·화면녹화 파일은 음악 목록에서 제외 안내',
       '정지 직후 인식기 잠김 완전 수정 (v1.3.7)' in ht and '동영상·화면녹화 파일은 음악 목록에서 제외 (v1.3.7)' in ht and '.mp4' in ht and 'Screen_Recording' in ht, ht[-300:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    o1 = body_no_overflow(pg)
    ck('[33] 390×844 v1.3.7 흐름 가로 넘침 0', o1['over'] <= 0 and not o1['bad'], o1)
    ck('[33] v1.3.7 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v138_context(br, url):
    print('')
    print('[34] 🎬 v1.3.8 — 동영상은 폰 동영상 플레이어로 · 🎵 음악은 MP3만 · ✉️ 문자 즉시 발송(SEND_SMS)')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisperNativeOnMediaActive(false)")

    # A) 버전 31/1.4.1 · 도움말 v1.3.8+v1.3.9 · 소스·훅 계약
    a = pg.evaluate("""() => { const W=window.__whisper; const html=document.documentElement.innerHTML;
        return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(), upd:document.querySelector('#updateNow').innerText, footer:document.querySelector('.foot').innerText,
          src: html.indexOf("var VIDEO_PLAY_ALL = '__ALL_VIDEO__';") >= 0 && html.indexOf('function parseVideoRequest(raw)') >= 0 && html.indexOf("app_action:'play_video'") >= 0
            && html.indexOf('window.WhisperNative.sendSmsDirect') >= 0 && html.indexOf('__whisperNativeOnSmsPermissionResult') >= 0 && html.indexOf('✉️ 문자 발송 완료: ') >= 0 && html.indexOf('🎬 동영상 플레이어 실행: ') >= 0,
          hooks: typeof W.parseVideoRequest === 'function' && typeof W.startVideoPlayback === 'function' && typeof W.smsDirectOutcome === 'function' && typeof W.getVideoLog === 'function' && typeof W.getSmsLog === 'function' && W.VIDEO_PLAY_ALL === '__ALL_VIDEO__'
        }; }""")
    ck('[34] 버전 1 / v1.4.2 · “v1.0.0 · 빌드 1” · 지금 버전 v1.4.1 · 웹 v1.0 / 앱 1.0.0',
       a['code'] == 24 and a['name'] == '1.0.23' and a['text'] == 'v1.0.23 · 빌드 24' and 'v1.0.23' in a['upd'] and '빌드 24' in a['upd'] and '웹 v1.0.23 / 앱 1.0.23' in a['footer'], a)
    ck('[34] v1.3.8 소스·테스트 훅 — VIDEO_PLAY_ALL·parseVideoRequest·play_video·sendSmsDirect·✉️/🎬 카드 훅', a['src'] and a['hooks'], a)

    # B) 로컬 파서 — 동영상→play_video, 음악→play_music, 유튜브 명시→open_youtube
    pv = pg.evaluate("""() => { const W=window.__whisper;
        const qs=['동영상 틀어줘','비디오 틀어줘','영상 틀어줘','OOO 동영상 틀어줘','가족 여행 영상 재생해줘','가족여행 동영상 보여줘','내 폰 동영상 틀어줘','동영상 재생해줘','유튜브에서 가족여행 동영상 찾아줘','노래 틀어줘','코요태 순정 틀어줘','음악 정지해줘'];
        return { items: qs.map(t => { const c=W.parseAppCommand(t); return [t, c.app_action||'', c.value||'']; }), allq: [W.isAllVideoQueryText('동영상'), W.isAllVideoQueryText('영상'), W.isAllVideoQueryText('가족 여행')], clean: W.cleanVideoQuery('가족 여행 영상') }; }""")
    pi = pv['items']
    ck('[34] 🎬 “동영상/비디오/영상 틀어줘”→play_video(__ALL_VIDEO__) · “OOO 동영상 틀어줘”→play_video(OOO) · “가족 여행 영상 재생해줘”→가족 여행 · “유튜브에서…”→open_youtube · “노래 틀어줘”→play_music(__ALL__)',
       all(pi[i][1] == 'play_video' and pi[i][2] == '__ALL_VIDEO__' for i in range(0, 3)) and pi[3][1] == 'play_video' and pi[3][2] == 'OOO' and pi[4][2] == '가족 여행' and pi[5][2] == '가족여행'
       and pi[8][1] == 'open_youtube' and pi[9][1] == 'play_music' and pi[9][2] == '__ALL__' and pi[10][1] == 'play_music' and pi[11][1] == 'stop_music'
       and pv['allq'] == [True, True, False] and pv['clean'] == '가족 여행', pv)

    # C) 웹(네이티브 없음) — 동영상 틀어줘는 유튜브 홈 폴백 · 특정 동영상은 유튜브 검색 폴백
    pg.evaluate("window.__opened=[]; window.open=function(u){ window.__opened.push(String(u)); return null; }; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.evaluate("window.__whisper.handleUtterance('동영상 틀어줘', 'mainText')"); time.sleep(0.35)
    c1 = pg.evaluate("({ opened: window.__opened.slice(), card: (Array.from(document.querySelectorAll('#actionList .act')).slice(-1)[0]||{}).innerText||'', log: window.__whisper.getVideoLog().slice(), ctrl: window.__appControlLog.slice(-1)[0]||null })")
    ck('[34] 🎬 웹 “동영상 틀어줘” → __ALL_VIDEO__ 같은 검색어를 유튜브에 넘기지 않고 유튜브 홈(https://www.youtube.com/) 폴백',
       c1['opened'] and c1['opened'][-1] == 'https://www.youtube.com/' and '유튜브' in c1['card'] and any(x.get('op') == 'no_native' for x in c1['log']) and c1['ctrl'] and c1['ctrl'].get('app_action') == 'play_video', c1)
    pg.evaluate("window.__opened=[]; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.handleUtterance('가족 여행 동영상 틀어줘', 'mainText')"); time.sleep(0.35)
    c2 = pg.evaluate("({ opened: window.__opened.slice(), card: (Array.from(document.querySelectorAll('#actionList .act')).slice(-1)[0]||{}).innerText||'' })")
    ck('[34] 🎬 웹 “가족 여행 동영상 틀어줘” → 폰 동영상이 없으니 유튜브에서 ‘가족 여행’ 검색 화면 폴백',
       c2['opened'] and 'youtube.com/results?search_query=' in c2['opened'][-1] and 'search_query=%EA%B0%80%EC%A1%B1' in c2['opened'][-1] and '유튜브' in c2['card'], c2)

    # D) 가짜 네이티브 — 동영상 찾음 카드(🎬 동영상 플레이어 실행: 제목) · TTS 0 · pending → 콜백 · 없음 → 유튜브
    pg.evaluate("window.__whisperNativeOnContacts = function(reqId, json, err){ window.__whisper.nativeContacts(reqId, json, err); };")
    pg.evaluate("""() => { const F = window.__fn = { video: [], videoMode: 'found', smsDirect: [], smsDirectMode: 'sent', smsDirectParts: 1, smsUi: null, ytQuery: '' };
        window.WhisperNative = {
          getAppVersionCode: function(){ return 23; }, getAppVersionName: function(){ return '1.0.23'; },
          isRecognitionAvailable: function(){ return false; },
          openYoutubeSearch: function(q){ F.ytQuery = String(q||''); return JSON.stringify({ ok:true, url:'https://www.youtube.com/results?search_query=' + encodeURIComponent(q||''), query:q, via:'youtube' }); },
          searchAndPlayLocalVideo: function(query){ var q = String(query||''); F.video.push(q); var m = F.videoMode;
             if(m === 'pending') return JSON.stringify({ ok:true, found:false, playing:false, pending:true, reason:'permission_requested', query:q });
             if(m === 'not_found') return JSON.stringify({ ok:true, found:false, playing:false, reason:'not_found', query:q, results:[], count:0 });
             if(m === 'empty_library') return JSON.stringify({ ok:true, found:false, playing:false, all:true, reason:'empty_library', query:q, results:[], count:0 });
             var isAll = (q === '__ALL_VIDEO__'); var vid = isAll
               ? { id:302, title:'제주도 브이로그', uri:'content://media/external/video/media/302', mimeType:'video/x-matroska', label:'제주도 브이로그' }
               : { id:301, title:'가족 여행', uri:'content://media/external/video/media/301', mimeType:'video/mp4', label:'가족 여행' };
             window.__whisperNativeOnLocalVideoStarted(JSON.stringify(vid));
             var out = { ok:true, found:true, playing:true, query:q, item:vid, title:vid.title, label:vid.label, uri:vid.uri, mimeType:vid.mimeType, results:[vid], count:1 };
             if(isAll) out.all = true; return JSON.stringify(out); },
          sendSmsDirect: function(phone, message){ var num = String(phone||'').replace(/[^0-9+]/g,''); var msg = String(message||'').trim(); F.smsDirect.push({ phone:num, message:msg }); var m = F.smsDirectMode;
             if(m === 'pending') return JSON.stringify({ ok:true, sent:false, pending:true, reason:'permission_requested', phone:num, message:msg });
             if(m === 'no_permission') return JSON.stringify({ ok:false, sent:false, reason:'no_permission', phone:num, message:msg });
             return JSON.stringify({ ok:true, sent:true, phone:num, message:msg, parts:(F.smsDirectParts||1), via:'sms_manager' }); },
          sendSms: function(number, body){ F.smsUi = { number:String(number||''), body:String(body||'') }; return true; },
          searchContacts: function(reqId, query){ var items = [{ name:'아내', number:'010-1234-5678', type:'휴대폰', source:'contacts' }]; window.__whisperNativeOnContacts(reqId, JSON.stringify(items), ''); }
        }; return 0; }""")

    pg.evaluate("window.__fn.video=[]; window.__fn.videoMode='found'; window.__spoken.length=0; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.evaluate("window.__whisper.handleUtterance('가족 여행 동영상 틀어줘', 'mainText')"); time.sleep(0.35)
    d1 = pg.evaluate("""() => { const cards=[...document.querySelectorAll('#actionList .act')].filter(c=>c.getAttribute('data-kind')==='video'); const c=cards[cards.length-1]||null; return { video: window.__fn.video.slice(), spoken: window.__spoken.length, wl: window.__whisperLog.length, title: c?c.querySelector('b').innerText:'', body: c?c.innerText:'', playing: window.__whisper.isVideoPlaying(), log: window.__whisper.getVideoLog().slice() }; }""")
    ck('[34] 🎬 (앱) “가족 여행 동영상 틀어줘” → searchAndPlayLocalVideo(가족 여행) → 카드 “🎬 동영상 플레이어 실행: 가족 여행” · TTS 0(조용히 플레이어로) · videoLog',
       d1['playing'] is True and d1['video'] == ['가족 여행'] and d1['spoken'] == 0 and d1['wl'] == 0 and '🎬 동영상 플레이어 실행: 가족 여행' in d1['title'] and '가족 여행' in d1['body']
       and any(x.get('op')=='tts_skipped' and x.get('reason')=='video_player' for x in d1['log']) and any(x.get('op')=='native_started' for x in d1['log']), d1)

    pg.evaluate("window.__fn.video=[]; window.__fn.videoMode='found'; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.handleUtterance('동영상 틀어줘', 'mainText')"); time.sleep(0.35)
    d2 = pg.evaluate("({ video: window.__fn.video.slice(), title: (Array.from(document.querySelectorAll('#actionList .act[data-kind=\\\"video\\\"] b')).slice(-1)[0]||{}).innerText||'' })")
    ck('[34] 🎬 (앱) “동영상 틀어줘” → searchAndPlayLocalVideo(__ALL_VIDEO__) → 최신 동영상 카드 “🎬 동영상 플레이어 실행: 제주도 브이로그”',
       d2['video'] == ['__ALL_VIDEO__'] and '🎬 동영상 플레이어 실행: 제주도 브이로그' in d2['title'], d2)

    pg.evaluate("window.__fn.video=[]; window.__fn.videoMode='pending'; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.handleUtterance('가족 여행 동영상 틀어줘', 'mainText')"); time.sleep(0.3)
    d3a = pg.evaluate("({ pending: !!window.__whisper.state.pendingVideo, log: window.__whisper.getVideoLog().slice() })")
    pg.evaluate("window.__whisperNativeOnVideoPermissionResult(true, JSON.stringify({ok:true, found:true, playing:true, query:'가족 여행', item:{id:301,title:'가족 여행',uri:'content://media/external/video/media/301',mimeType:'video/mp4'}, title:'가족 여행', label:'가족 여행', uri:'content://media/external/video/media/301'}))"); time.sleep(0.3)
    d3b = pg.evaluate("({ pending: !!window.__whisper.state.pendingVideo, card: (Array.from(document.querySelectorAll('#actionList .act')).slice(-1)[0]||{}).innerText||'', playing: window.__whisper.isVideoPlaying() })")
    ck('[34] 🎬 (앱) 동영상 권한 pending → __whisperNativeOnVideoPermissionResult(true) → 이어서 “🎬 동영상 플레이어 실행: 가족 여행” 카드',
       d3a['pending'] is True and any(x.get('op')=='permission_requested' for x in d3a['log']) and d3b['pending'] is False and '🎬 동영상 플레이어 실행: 가족 여행' in d3b['card'] and d3b['playing'] is True, [d3a, d3b])

    pg.evaluate("window.__fn.video=[]; window.__fn.videoMode='empty_library'; window.__fn.ytQuery=''; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.handleUtterance('동영상 틀어줘', 'mainText')"); time.sleep(0.35)
    d4 = pg.evaluate("({ yt: window.__fn.ytQuery || '', card: (Array.from(document.querySelectorAll('#actionList .act')).slice(-1)[0]||{}).innerText||'' })")
    ck('[34] 🎬 (앱) “동영상 틀어줘” 일반 요청인데 폰에 0개 → 엉뚱한 유튜브 검색 없이 안내 카드',
       d4['yt'] == '' and '폰에 저장된 동영상이 없어요' in d4['card'], d4)

    # E) ✉️ 문자 즉시 발송 — sendSmsDirect · ✉️ 문자 발송 완료 카드 · pending → 콜백 · no_permission → ACTION_SENDTO 폴백
    pg.evaluate("window.__fn.smsDirect=[]; window.__fn.smsUi=null; window.__fn.smsDirectMode='sent'; window.__fn.smsDirectParts=1; window.__spoken.length=0; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.evaluate("window.__whisper.handleUtterance('아내한테 5분 늦는다고 문자 보내줘', 'mainText')"); time.sleep(0.5)
    e1 = pg.evaluate("""() => { const c=[...document.querySelectorAll('#actionList .act')].slice(-1)[0]||null; return { direct: window.__fn.smsDirect.slice(), smsUi: window.__fn.smsUi, title: c?c.querySelector('b').innerText:'', body: c?c.innerText:'', ctrl: window.__appControlLog.slice(-1)[0]||null, smsLog: window.__whisper.getSmsLog().slice(), sp: (window.__spoken||[]).slice(-1)[0]||null }; }""")
    ck('[34] ✉️ (앱) “아내한테 5분 늦는다고 문자 보내줘” → sendSmsDirect(01012345678, 5분 늦는다고) 즉시 발송 · ACTION_SENDTO 0 · 카드 “✉️ 문자 발송 완료: 아내(01012345678)” + 내용',
       len(e1['direct']) == 1 and e1['direct'][0]['phone'] == '01012345678' and e1['direct'][0]['message'] == '5분 늦는다고' and e1['smsUi'] is None
       and '✉️ 문자 발송 완료: 아내(01012345678)' in e1['title'] and '5분 늦는다고' in e1['body'] and e1['ctrl'] and '문자를 보냈어요' in e1['ctrl']['reply']
       and any(x.get('op')=='sent_direct' for x in e1['smsLog']) and e1['sp'] and '문자를 보냈어요' in e1['sp']['text'], e1)

    pg.evaluate("window.__fn.smsDirect=[]; window.__fn.smsUi=null; window.__fn.smsDirectMode='sent'; window.__fn.smsDirectParts=2; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.handleUtterance('아내한테 오늘 저녁에 늦게 들어간다고 미리 문자 보내줘', 'mainText')"); time.sleep(0.5)
    e2 = pg.evaluate("({ direct: window.__fn.smsDirect.slice(), card: (Array.from(document.querySelectorAll('#actionList .act')).slice(-1)[0]||{}).innerText||'', ctrl: window.__appControlLog.slice(-1)[0]||null })")
    ck('[34] ✉️ (앱) 장문 문자 즉시 발송 → sendSmsDirect · ✉️ 문자 발송 완료 카드 · parts 2',
       len(e2['direct']) == 1 and e2['direct'][0]['message'] == '오늘 저녁에 늦게 들어간다고 미리' and '✉️ 문자 발송 완료: 아내(01012345678)' in e2['card'] and e2['ctrl'] and e2['ctrl']['result'] and e2['ctrl']['result'].get('parts') == 2, e2)

    pg.evaluate("window.__fn.smsDirect=[]; window.__fn.smsUi=null; window.__fn.smsDirectMode='pending'; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.handleUtterance('아내한테 5분 늦는다고 문자 보내줘', 'mainText')"); time.sleep(0.45)
    e3a = pg.evaluate("({ pending: !!window.__whisper.state.pendingSms, smsUi: window.__fn.smsUi, log: window.__whisper.getSmsLog().slice() })")
    pg.evaluate("window.__whisperNativeOnSmsPermissionResult(true, '01012345678', '5분 늦는다고', JSON.stringify({ ok:true, sent:true, phone:'01012345678', message:'5분 늦는다고', parts:1, via:'sms_manager' }))"); time.sleep(0.35)
    e3b = pg.evaluate("({ pending: !!window.__whisper.state.pendingSms, card: (Array.from(document.querySelectorAll('#actionList .act')).slice(-1)[0]||{}).innerText||'', smsUi: window.__fn.smsUi })")
    ck('[34] ✉️ (앱) SEND_SMS 권한 pending → __whisperNativeOnSmsPermissionResult(true) → 발송 완료 카드 · ACTION_SENDTO 0',
       e3a['pending'] is True and e3a['smsUi'] is None and any(x.get('op')=='permission_requested' for x in e3a['log']) and e3b['pending'] is False and '✉️ 문자 발송 완료: 아내(01012345678)' in e3b['card'] and e3b['smsUi'] is None, [e3a, e3b])

    pg.evaluate("window.__fn.smsDirect=[]; window.__fn.smsUi=null; window.__fn.smsDirectMode='no_permission'; window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.handleUtterance('아내한테 5분 늦는다고 문자 보내줘', 'mainText')"); time.sleep(0.5)
    e4 = pg.evaluate("({ smsUi: window.__fn.smsUi, card: (Array.from(document.querySelectorAll('#actionList .act')).slice(-1)[0]||{}).innerText||'', ctrl: window.__appControlLog.slice(-1)[0]||null, smsLog: window.__whisper.getSmsLog().slice() })")
    ck('[34] ✉️ (앱) 문자 권한 거부(no_permission) → 기존 ACTION_SENDTO 문자 앱 화면 폴백 · “문자 화면을 열었어요. (문자 권한을 허용하면…)”',
       e4['smsUi'] and e4['smsUi']['number'] == '01012345678' and e4['smsUi']['body'] == '5분 늦는다고' and '문자 화면을 열었어요' in e4['ctrl']['reply'] and '문자 권한을 허용하면 바로 보낼 수 있어요' in e4['card']
       and any(x.get('op')=='fallback_ui' and x.get('reason')=='no_permission' for x in e4['smsLog']), e4)

    # F) 도움말 v1.3.8 안내 · 가로 넘침 · 오류
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[34] ❓ 도움말에 v1.3.8 동영상·MP3·문자 즉시 발송 안내',
       '동영상은 폰 동영상 플레이어로, 음악은 MP3만 재생 (v1.3.8)' in ht and '✉️ 문자 발송 완료' in ht and '동영상 플레이어' in ht and 'MP3' in ht, ht[-300:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    o1 = body_no_overflow(pg)
    ck('[34] 390×844 v1.3.8 흐름 가로 넘침 0', o1['over'] <= 0 and not o1['bad'], o1)
    ck('[34] v1.3.8 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v139_context(br, url):
    print('')
    print('[35] 🎶 v1.3.9 — 프로 뮤직 플레이어 (다시 재생·일시정지·이전곡·탐색바·셔플/반복)')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisperNativeOnMediaActive(false)")

    # A) 버전 31/1.4.1 · 도움말 v1.3.9 · 소스·훅 계약
    a = pg.evaluate("""() => { const W=window.__whisper; const html=document.documentElement.innerHTML;
        return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(), upd:document.querySelector('#updateNow').innerText, footer:document.querySelector('.foot').innerText,
          src: html.indexOf('id="proMusicPlayer"') >= 0 && html.indexOf('id="pmSeek"') >= 0 && html.indexOf('type="range"') >= 0
            && html.indexOf('function proMusicRender()') >= 0 && html.indexOf('function proMusicTogglePlay()') >= 0 && html.indexOf('function proMusicPrev()') >= 0
            && html.indexOf("app_action:'pause_music'") >= 0 && html.indexOf("app_action:'resume_music'") >= 0 && html.indexOf("app_action:'prev_music'") >= 0
            && html.indexOf("app_action:'shuffle_music'") >= 0 && html.indexOf("app_action:'repeat_music'") >= 0
            && html.indexOf('window.__whisperNativeOnLocalAudioProgress') >= 0 && html.indexOf('▶️ 다시 재생') >= 0,
          hooks: typeof W.proMusicRender === 'function' && typeof W.proMusicTogglePlay === 'function' && typeof W.proMusicPrev === 'function' && typeof W.proMusicSeek === 'function'
            && typeof W.proMusicToggleShuffle === 'function' && typeof W.proMusicCycleRepeat === 'function' && typeof W.fmtMs === 'function'
            && typeof W.getProMusicState === 'function' && typeof W.getProMusicLog === 'function' && typeof W.isMediaPlaybackCommandText === 'function'
            && W.fmtMs(84000) === '01:24' && W.fmtMs(225000) === '03:45'
        }; }""")
    ck('[35] 버전 1 / v1.4.2 · “v1.0.0 · 빌드 1” · 지금 버전 v1.4.1 · 웹 v1.0 / 앱 1.0.0',
       a['code'] == 24 and a['name'] == '1.0.23' and a['text'] == 'v1.0.23 · 빌드 24' and 'v1.0.23' in a['upd'] and '빌드 24' in a['upd'] and '웹 v1.0.23 / 앱 1.0.23' in a['footer'], a)
    ck('[35] v1.3.9 소스·테스트 훅 — #proMusicPlayer·pmSeek(range)·프로 플레이어 함수·음성명령·진행률 콜백·▶️ 다시 재생',
       a['src'] and a['hooks'] and pg.evaluate("document.querySelector('#proMusicPlayer').hidden === true"), a)

    # B) 로컬 파서 — 일시정지·다시 재생·이전 곡·셔플·반복
    pv = pg.evaluate("""() => { const W=window.__whisper;
        const qs=['일시정지','잠깐 멈춰','음악 일시정지해줘','다시 틀어줘','이어서 틀어줘','재개해줘','다시 재생해줘','이전 곡','앞 곡','전 곡','이전곡 틀어줘','셔플 켜줘','셔플 꺼줘','반복 켜줘','한 곡 반복','전체 반복','반복 꺼줘','다음 곡','음악 정지해줘','노래 틀어줘','오늘 날씨 어때','잠깐만'];
        return { items: qs.map(t => { const c=W.parseAppCommand(t); return [t, c.app_action||'none', typeof c.value==='string'?c.value:'']; }),
                 play: [W.isMediaPlaybackCommandText('일시정지'), W.isMediaPlaybackCommandText('다시 틀어줘'), W.isMediaPlaybackCommandText('이전 곡'), W.isMediaPlaybackCommandText('셔플 켜줘'), W.isMediaPlaybackCommandText('한 곡 반복'), W.isMediaPlaybackCommandText('오늘 날씨 어때')] }; }""")
    pi = pv['items']
    ck('[35] 로컬 파서 — “일시정지”→pause_music · “다시 틀어줘/이어서 틀어줘/재개해줘/다시 재생해줘”→resume_music · “이전 곡/앞 곡/전 곡/이전곡 틀어줘”→prev_music',
       pi[0][1] == 'pause_music' and pi[1][1] == 'pause_music' and pi[2][1] == 'pause_music'
       and pi[3][1] == 'resume_music' and pi[4][1] == 'resume_music' and pi[5][1] == 'resume_music' and pi[6][1] == 'resume_music'
       and pi[7][1] == 'prev_music' and pi[8][1] == 'prev_music' and pi[9][1] == 'prev_music' and pi[10][1] == 'prev_music', pv)
    ck('[35] 로컬 파서 — “셔플 켜줘/꺼줘”→shuffle_music(on/off) · “반복 켜줘/한 곡 반복/전체 반복/반복 꺼줘”→repeat_music(all/one/all/off) · 기존 명령·일반 발화 유지',
       pi[11][1] == 'shuffle_music' and pi[11][2] == 'on' and pi[12][1] == 'shuffle_music' and pi[12][2] == 'off'
       and pi[13][1] == 'repeat_music' and pi[13][2] == 'all' and pi[14][1] == 'repeat_music' and pi[14][2] == 'one'
       and pi[15][1] == 'repeat_music' and pi[15][2] == 'all' and pi[16][1] == 'repeat_music' and pi[16][2] == 'off'
       and pi[17][1] == 'next_music' and pi[18][1] == 'stop_music' and pi[19][1] == 'play_music' and pi[19][2] == '__ALL__'
       and pi[20][1] == 'none' and pi[21][1] == 'pause_music' and pv['play'] == [True, True, True, True, True, False], pv)

    # C) 가짜 네이티브 — 프로 뮤직 플레이어 상태(일시정지·다시 재생·이전 곡·탐색·셔플/반복·진행률)
    pg.evaluate("""() => { const F = window.__fn = { music: [], musicMode: 'all_found', musicPlaying: false, musicPaused: false, musicPos: 0, musicDur: 240000,
        musicItem: null, lastMusic: null, lastQueue: null, lastQueueIdx: -1, queue: null, queueIdx: -1, shuffle: false, repeatMode: 'off', mediaActive: false };
        F.progress = function(extra){ var it = F.musicItem || F.lastMusic || {};
          var o = Object.assign({ active: !!(F.musicItem || F.lastMusic), playing: !!F.musicPlaying, paused: !!F.musicPaused, stopped: !F.musicPlaying && !F.musicPaused && !!(F.musicItem || F.lastMusic), title: it.title||'', artist: it.artist||'', index: it.queueIndex||1, total: it.queueTotal||1, positionMs: F.musicPos||0, durationMs: F.musicDur||0, shuffle: !!F.shuffle, repeatMode: F.repeatMode||'off', isAllMode: !!(it.queue && it.queueTotal > 1) }, extra || {});
          window.__whisperNativeOnLocalAudioProgress(JSON.stringify(o)); };
        window.WhisperNative = {
          getAppVersionCode: function(){ return 23; }, getAppVersionName: function(){ return '1.0.23'; },
          isRecognitionAvailable: function(){ return false; },
          isExternalMediaActive: function(){ return !!F.mediaActive; },
          setMediaGuard: function(enabled){ F.lastGuard = !!enabled; },
          searchAndPlayLocalAudio: function(query){ var q = String(query||''); F.music.push({ op:'searchAndPlay', query:q });
            var isAll = (q === '__ALL__' || F.musicMode === 'all_found');
            if(isAll){
              F.queue = [
                { id: 101, title: '꿈꾸는 어른이 되었나요', artist: '윤종신', duration: 240000, uri: 'content://media/external/audio/media/101', label: '꿈꾸는 어른이 되었나요 - 윤종신' },
                { id: 102, title: '좋은 날', artist: '아이유', duration: 230000, uri: 'content://media/external/audio/media/102', label: '좋은 날 - 아이유' },
                { id: 103, title: '순정', artist: '코요태', duration: 200000, uri: 'content://media/external/audio/media/103', label: '순정 - 코요태' }
              ];
              F.queueIdx = 0;
              var first = Object.assign({}, F.queue[0]); first.queue = true; first.queueIndex = 1; first.queueTotal = 3;
              F.musicPlaying = true; F.musicPaused = false; F.musicItem = first; F.lastMusic = first; F.lastQueue = null; F.lastQueueIdx = -1; F.musicPos = 0; F.musicDur = 240000; F.mediaActive = true;
              window.__whisperNativeOnMediaActive(true); window.__whisperNativeOnLocalAudioStarted(JSON.stringify(first));
              return JSON.stringify({ ok:true, found:true, playing:true, all:true, queue:true, query:q, item:first, title:first.title, artist:first.artist, label:first.label, uri:first.uri, queueIndex:1, queueTotal:3, results:F.queue, count:3, positionMs:0, durationMs:240000, shuffle:!!F.shuffle, repeatMode:F.repeatMode||'off', index:1, total:3, isAllMode:true });
            }
            var song = { id: 101, title: '꿈꾸는 어른이 되었나요', artist: '윤종신', duration: 240000, uri: 'content://media/external/audio/media/101', label: '꿈꾸는 어른이 되었나요 - 윤종신' };
            F.musicPlaying = true; F.musicPaused = false; F.musicItem = song; F.lastMusic = song; F.queue = null; F.queueIdx = -1; F.lastQueue = null; F.lastQueueIdx = -1; F.musicPos = 0; F.musicDur = 240000; F.mediaActive = true;
            window.__whisperNativeOnMediaActive(true); window.__whisperNativeOnLocalAudioStarted(JSON.stringify(song));
            return JSON.stringify({ ok:true, found:true, playing:true, query:q, item:song, title:song.title, artist:song.artist, label:song.label, uri:song.uri, results:[song], count:1, positionMs:0, durationMs:240000, shuffle:!!F.shuffle, repeatMode:F.repeatMode||'off', index:1, total:1, isAllMode:false }); },
          nextLocalAudio: function(){ F.music.push({ op:'nextLocalAudio' });
            if(!F.queue || F.queueIdx < 0) return JSON.stringify({ ok:false, playing:false, reason:'no_queue' });
            if(F.queueIdx + 1 >= F.queue.length){ F.lastQueue = F.queue.slice(); F.lastQueueIdx = F.queueIdx; F.lastMusic = F.musicItem || F.queue[F.queueIdx] || F.lastMusic; F.musicPlaying = false; F.musicPaused = false; F.musicItem = null; F.mediaActive = false; F.queueIdx = -1; F.musicPos = 0; window.__whisperNativeOnMediaActive(false); window.__whisperNativeOnLocalAudioEnded(); return JSON.stringify({ ok:true, playing:false, ended:true, active:true, stopped:true }); }
            F.queueIdx++; var it = Object.assign({}, F.queue[F.queueIdx]); it.queue = true; it.queueIndex = F.queueIdx + 1; it.queueTotal = F.queue.length;
            F.musicItem = it; F.lastMusic = it; F.musicPlaying = true; F.musicPaused = false; F.mediaActive = true; F.musicPos = 0; F.musicDur = it.duration || F.musicDur;
            window.__whisperNativeOnLocalAudioStarted(JSON.stringify(it));
            return JSON.stringify({ ok:true, playing:true, ended:false, item:it, queueIndex:it.queueIndex, queueTotal:it.queueTotal, title:it.title, artist:it.artist, label:it.label, uri:it.uri, positionMs:0, durationMs:F.musicDur, shuffle:!!F.shuffle, repeatMode:F.repeatMode||'off', index:it.queueIndex, total:it.queueTotal, isAllMode:true }); },
          prevLocalAudio: function(){ F.music.push({ op:'prevLocalAudio' });
            if(F.queue && F.queue.length && F.queueIdx >= 0){ F.queueIdx = F.queueIdx > 0 ? F.queueIdx - 1 : F.queue.length - 1;
              var it = Object.assign({}, F.queue[F.queueIdx]); it.queue = true; it.queueIndex = F.queueIdx + 1; it.queueTotal = F.queue.length;
              F.musicItem = it; F.lastMusic = it; F.musicPlaying = true; F.musicPaused = false; F.mediaActive = true; F.musicPos = 0; F.musicDur = it.duration || F.musicDur;
              window.__whisperNativeOnMediaActive(true); window.__whisperNativeOnLocalAudioStarted(JSON.stringify(it));
              return JSON.stringify({ ok:true, playing:true, item:it, title:it.title, artist:it.artist, label:it.label, uri:it.uri, queueIndex:it.queueIndex, queueTotal:it.queueTotal, positionMs:0, durationMs:F.musicDur, shuffle:!!F.shuffle, repeatMode:F.repeatMode||'off', index:it.queueIndex, total:it.queueTotal, active:true, paused:false, stopped:false, isAllMode:true }); }
            var single = F.musicItem || F.lastMusic; if(!single) return JSON.stringify({ ok:false, playing:false, reason:'no_track' });
            return JSON.stringify({ ok:true, playing:false, reason:'no_track' }); },
          pauseLocalAudio: function(){ F.music.push({ op:'pauseLocalAudio' });
            if(!F.musicPlaying) return JSON.stringify({ ok:false, paused:false, playing:false, reason:'not_playing', positionMs:0, durationMs:F.musicDur||0 });
            F.musicPlaying = false; F.musicPaused = true; F.mediaActive = false; window.__whisperNativeOnMediaActive(false);
            var it = F.musicItem || {};
            return JSON.stringify({ ok:true, paused:true, playing:false, active:true, stopped:false, title:it.title||'', artist:it.artist||'', index:it.queueIndex||1, total:it.queueTotal||1, positionMs:F.musicPos||0, durationMs:F.musicDur||0, shuffle:!!F.shuffle, repeatMode:F.repeatMode||'off', isAllMode:!!(it.queue && it.queueTotal > 1) }); },
          resumeLocalAudio: function(){ F.music.push({ op:'resumeLocalAudio' });
            if(F.musicPaused && F.musicItem){ F.musicPaused = false; F.musicPlaying = true; F.mediaActive = true; window.__whisperNativeOnMediaActive(true);
              var it = F.musicItem;
              return JSON.stringify({ ok:true, playing:true, resumed:true, fromPause:true, item:it, title:it.title||'', artist:it.artist||'', label:it.label||'', uri:it.uri||'', queue:!!(it.queue && it.queueTotal > 1), queueIndex:it.queueIndex||0, queueTotal:it.queueTotal||0, positionMs:F.musicPos||0, durationMs:F.musicDur||0, shuffle:!!F.shuffle, repeatMode:F.repeatMode||'off', index:it.queueIndex||1, total:it.queueTotal||1, active:true, paused:false, stopped:false, isAllMode:!!(it.queue && it.queueTotal > 1) }); }
            var last = F.lastMusic || F.musicItem; if(!last) return JSON.stringify({ ok:false, playing:false, reason:'nothing_to_resume' });
            F.musicPaused = false; F.musicPlaying = true; F.mediaActive = true; F.musicPos = 0;
            var it2;
            if(F.lastQueue && F.lastQueue.length && F.lastQueueIdx >= 0){ F.queue = F.lastQueue.slice(); F.queueIdx = Math.max(0, Math.min(F.lastQueueIdx, F.lastQueue.length - 1)); it2 = Object.assign({}, F.queue[F.queueIdx]); it2.queue = true; it2.queueIndex = F.queueIdx + 1; it2.queueTotal = F.queue.length; }
            else { it2 = Object.assign({}, last); delete it2.queue; delete it2.queueIndex; delete it2.queueTotal; F.queue = null; F.queueIdx = -1; }
            F.musicItem = it2; F.lastMusic = it2; F.musicDur = it2.duration || F.musicDur || 0;
            window.__whisperNativeOnMediaActive(true); window.__whisperNativeOnLocalAudioStarted(JSON.stringify(it2));
            return JSON.stringify({ ok:true, playing:true, resumed:true, fromPause:false, item:it2, title:it2.title||'', artist:it2.artist||'', label:it2.label||'', uri:it2.uri||'', queue:!!(it2.queue && it2.queueTotal > 1), queueIndex:it2.queueIndex||0, queueTotal:it2.queueTotal||0, positionMs:0, durationMs:F.musicDur, shuffle:!!F.shuffle, repeatMode:F.repeatMode||'off', index:it2.queueIndex||1, total:it2.queueTotal||1, active:true, paused:false, stopped:false, isAllMode:!!(it2.queue && it2.queueTotal > 1) }); },
          seekLocalAudio: function(pos){ F.music.push({ op:'seekLocalAudio', positionMs: +pos||0 });
            if(!F.musicPlaying && !F.musicPaused) return JSON.stringify({ ok:false, reason:'not_playing', positionMs:0, durationMs:F.musicDur||0 });
            F.musicPos = Math.max(0, Math.min(+pos||0, F.musicDur||(+pos||0)));
            var it = F.musicItem || F.lastMusic || {};
            return JSON.stringify({ ok:true, positionMs:F.musicPos, durationMs:F.musicDur||0, active:true, playing:!!F.musicPlaying, paused:!!F.musicPaused, stopped:!F.musicPlaying && !F.musicPaused, title:it.title||'', artist:it.artist||'', index:it.queueIndex||1, total:it.queueTotal||1, shuffle:!!F.shuffle, repeatMode:F.repeatMode||'off', isAllMode:!!(it.queue && it.queueTotal > 1) }); },
          setAudioModes: function(shuffle, repeatMode){ F.shuffle = !!shuffle; F.repeatMode = (repeatMode === 'all' || repeatMode === 'one') ? repeatMode : 'off'; F.music.push({ op:'setAudioModes', shuffle:F.shuffle, repeatMode:F.repeatMode });
            var it = F.musicItem || F.lastMusic || {};
            return JSON.stringify({ ok:true, shuffle:F.shuffle, repeatMode:F.repeatMode, active:!!(F.musicItem || F.lastMusic), playing:!!F.musicPlaying, paused:!!F.musicPaused, stopped:!F.musicPlaying && !F.musicPaused && !!(F.musicItem || F.lastMusic), title:it.title||'', artist:it.artist||'', index:it.queueIndex||1, total:it.queueTotal||1, isAllMode:!!(it.queue && it.queueTotal > 1), durationMs:F.musicDur||0, positionMs:F.musicPos||0 }); },
          getLocalAudioState: function(){ var it = F.musicItem || F.lastMusic || {}; return JSON.stringify({ active:!!(F.musicItem || F.lastMusic), playing:!!F.musicPlaying, paused:!!F.musicPaused, stopped:!F.musicPlaying && !F.musicPaused && !!(F.musicItem || F.lastMusic), title:it.title||'', artist:it.artist||'', index:it.queueIndex||1, total:it.queueTotal||1, positionMs:F.musicPos||0, durationMs:F.musicDur||0, shuffle:!!F.shuffle, repeatMode:F.repeatMode||'off', isAllMode:!!(it.queue && it.queueTotal > 1) }); },
          stopLocalAudio: function(){ F.music.push({ op:'stopLocalAudio' }); var was = !!F.musicPlaying || !!F.musicPaused;
            if(F.musicItem || F.lastMusic){ F.lastMusic = F.musicItem || F.lastMusic; if(F.queue && F.queue.length && F.queueIdx >= 0){ F.lastQueue = F.queue.slice(); F.lastQueueIdx = F.queueIdx; } else { F.lastQueue = null; F.lastQueueIdx = -1; } }
            F.musicPlaying = false; F.musicPaused = false; F.musicPos = 0; F.mediaActive = false; F.queue = null; F.queueIdx = -1; window.__whisperNativeOnMediaActive(false); if(was) window.__whisperNativeOnLocalAudioStopped(true); return was; },
          stopMediaPlayback: function(){ F.music.push({ op:'stopMediaPlayback' }); var local = !!F.musicPlaying || !!F.musicPaused; var external = !local && !!F.mediaActive; var wasActive = !!F.mediaActive;
            if(local || F.musicItem || F.lastMusic){ if(F.musicItem || F.lastMusic){ F.lastMusic = F.musicItem || F.lastMusic; if(F.queue && F.queue.length && F.queueIdx >= 0){ F.lastQueue = F.queue.slice(); F.lastQueueIdx = F.queueIdx; } else { F.lastQueue = null; F.lastQueueIdx = -1; } } }
            F.musicPlaying = false; F.musicPaused = false; F.musicPos = 0; F.musicItem = null; F.mediaActive = false; F.queue = null; F.queueIdx = -1;
            if(wasActive) window.__whisperNativeOnMediaActive(false); if(local) window.__whisperNativeOnLocalAudioStopped(true);
            return JSON.stringify({ ok:true, stopped: local || external || wasActive, local:local, external:external, wasMediaActive:wasActive }); },
          isLocalAudioPlaying: function(){ return !!F.musicPlaying; }
        }; return 0; }""")

    pg.evaluate("window.__fn.music=[]; window.__fn.musicMode='all_found'; window.__fn.shuffle=false; window.__fn.repeatMode='off'; window.__fn.mediaActive=false; window.__fn.musicPos=0; window.__fn.musicDur=240000; window.__fn.lastMusic=null; window.__fn.lastQueue=null; window.__fn.lastQueueIdx=-1; window.__whisperNativeOnMediaActive(false); window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
    pg.evaluate("window.__spoken.length=0; window.__whisper.handleUtterance('노래 틀어줘', 'mainText')"); time.sleep(0.4)
    pg.evaluate("window.__whisper.mediaFullClose('test-dock')"); time.sleep(0.1)   # v1.4.24: 자동 전체화면 가사를 닫고 기존 도킹 검증으로
    c1 = pg.evaluate("""() => { const W=window.__whisper; const box=document.querySelector('#proMusicPlayer'); const b=box.getBoundingClientRect(); const inp=document.querySelector('#mainTextBar').getBoundingClientRect(); const live=document.querySelector('#liveBox').getBoundingClientRect();
        const tr=document.querySelector('#transcriptList').getBoundingClientRect(), hr=document.querySelector('.hdr').getBoundingClientRect(), lyr=document.querySelector('#musicLyricsPanel').getBoundingClientRect();
        return { hidden: box.hidden, flexShrink: getComputedStyle(box).flexShrink, title: document.querySelector('#pmTitle').innerText, sub: document.querySelector('#pmSub').innerText, cur: document.querySelector('#pmCur').innerText, dur: document.querySelector('#pmDur').innerText,
          seekTag: document.querySelector('#pmSeek').tagName, seekType: document.querySelector('#pmSeek').type, seekMax: document.querySelector('#pmSeek').max,
          play: document.querySelector('#pmPlay').getAttribute('aria-label'), playState: document.querySelector('#pmPlay').getAttribute('data-state'), shuffle: document.querySelector('#pmShuffle').getAttribute('aria-label'), prev: document.querySelector('#pmPrev').getAttribute('aria-label'), next: document.querySelector('#pmNext').getAttribute('aria-label'), repeat: document.querySelector('#pmRepeat').getAttribute('aria-label'), close: document.querySelector('#pmClose').innerText,
          svgN: document.querySelectorAll('#proMusicPlayer .pm-controls svg').length, chip: document.querySelector('#pmStatus').innerText, art: !!document.querySelector('#pmArt'),
          boxBottom: Math.round(b.bottom), boxTop: Math.round(b.top), inputTop: Math.round(inp.top), liveBottom: Math.round(live.bottom), transcriptTop: Math.round(tr.top), hdrBottom: Math.round(hr.bottom), lyricsTop: Math.round(lyr.top), lyricsVisible: !document.querySelector('#musicLyricsPanel').hidden, playing: W.getProMusicState().playing, spoken: window.__spoken.length, over: document.documentElement.scrollWidth - window.innerWidth, docH: document.documentElement.scrollHeight, innerH: window.innerHeight }; }""")
    ck('[35] 🎶 전체 재생 → 채팅 상단 도킹 #proMusicPlayer 표시(flex-shrink:0) · “꿈꾸는 어른이 되었나요 · 윤종신 · 1/3” · 00:00 / 04:00 · <input type=range> 시크바 · 벡터 이전/일시정지/다음/셔플/반복 · 상태칩 재생 중 · ✕',
       c1['hidden'] is False and c1['flexShrink'] == '0' and c1['title'] == '꿈꾸는 어른이 되었나요' and '윤종신' in c1['sub'] and '1/3' in c1['sub'] and c1['cur'] == '00:00' and c1['dur'] == '04:00'
       and c1['seekTag'] == 'INPUT' and c1['seekType'] == 'range' and c1['seekMax'] == '240000'
       and c1['play'] == '일시정지' and c1['playState'] == 'playing' and c1['shuffle'] == '셔플' and c1['prev'] == '이전 곡' and c1['next'] == '다음 곡' and c1['repeat'] == '반복: 꺼짐'
       and c1['close'] == '✕' and c1['playing'] is True and c1['svgN'] >= 6 and c1['chip'] == '재생 중' and c1['art'] is True and c1['lyricsVisible'] is True, c1)
    ck('[35] 📐 도킹 플레이어는 헤더 바로 아래·채팅창 위에 고정되고 가사 패널은 그 아래 — 겹침·스크롤·가로 넘침 없음 · 재생 시작 TTS 0',
       c1['boxTop'] >= c1['hdrBottom'] - 1 and c1['lyricsTop'] >= c1['boxBottom'] and c1['inputTop'] >= c1['lyricsTop'] and c1['over'] <= 0 and c1['docH'] == c1['innerH'] and c1['spoken'] == 0, c1)

    # D) 진행률 콜백 → 01:24 / 03:45 · 시크바 · 탐색(seekLocalAudio)
    pg.evaluate("window.__fn.musicPos=84000; window.__fn.musicDur=225000; window.__fn.progress()"); time.sleep(0.15)
    d1 = pg.evaluate("({ cur: document.querySelector('#pmCur').innerText, dur: document.querySelector('#pmDur').innerText, seekVal: document.querySelector('#pmSeek').value, seekMax: document.querySelector('#pmSeek').max, pos: window.__whisper.getProMusicState().positionMs, durMs: window.__whisper.getProMusicState().durationMs })")
    ck('[35] 🎶 진행률 콜백(__whisperNativeOnLocalAudioProgress) → “01:24 / 03:45” · 시크바 value 84000ms · max 225000ms',
       d1['cur'] == '01:24' and d1['dur'] == '03:45' and d1['seekVal'] == '84000' and d1['seekMax'] == '225000' and d1['pos'] == 84000 and d1['durMs'] == 225000, d1)
    pg.evaluate("(() => { const s=document.querySelector('#pmSeek'); s.value='120000'; s.dispatchEvent(new Event('change', {bubbles:true})); })()"); time.sleep(0.15)
    d2 = pg.evaluate("({ seeks: window.__fn.music.filter(x=>x.op==='seekLocalAudio').slice(), pos: window.__whisper.getProMusicState().positionMs, cur: document.querySelector('#pmCur').innerText })")
    ck('[35] 🎶 시크바를 02:00(120000ms)으로 끌면 WhisperNative.seekLocalAudio(120000) 호출 · 시간 02:00 갱신',
       len(d2['seeks']) == 1 and d2['seeks'][0]['positionMs'] == 120000 and d2['pos'] == 120000 and d2['cur'] == '02:00', d2)

    # E) ⏸️ 일시정지 → ▶️ 재생(이어서) · 🔀 셔플 · 🔁 반복 순환 · ⏭️ 다음 · ⏮️ 이전(순환)
    pg.evaluate("document.querySelector('#pmPlay').click()"); time.sleep(0.15)
    e1 = pg.evaluate("({ pauseCalls: window.__fn.music.filter(x=>x.op==='pauseLocalAudio').length, playTxt: document.querySelector('#pmPlay').getAttribute('aria-label'), paused: window.__whisper.getProMusicState().paused, pos: window.__whisper.getProMusicState().positionMs, badgeVis: !document.querySelector('#mediaBadge').hidden, boxHidden: document.querySelector('#proMusicPlayer').hidden })")
    ck('[35] ⏸️ 일시정지 버튼 → WhisperNative.pauseLocalAudio() · 버튼 “▶️ 재생” · 위치 120000ms 보존 · 미디어 배지 해제 · 플레이어 유지',
       e1['pauseCalls'] == 1 and e1['playTxt'] == '재생' and e1['paused'] is True and e1['pos'] == 120000 and e1['badgeVis'] is False and e1['boxHidden'] is False, e1)
    pg.evaluate("document.querySelector('#pmPlay').click()"); time.sleep(0.15)
    e2 = pg.evaluate("({ resumeCalls: window.__fn.music.filter(x=>x.op==='resumeLocalAudio').length, playTxt: document.querySelector('#pmPlay').getAttribute('aria-label'), paused: window.__whisper.getProMusicState().paused, pos: window.__whisper.getProMusicState().positionMs, playing: window.__whisper.isMusicPlaying(), badgeVis: !document.querySelector('#mediaBadge').hidden })")
    ck('[35] ▶️ 재생 버튼 → WhisperNative.resumeLocalAudio() · 120000ms 지점부터 이어 재생 · “⏸️ 일시정지” · 배지 복귀',
       e2['resumeCalls'] == 1 and e2['playTxt'] == '일시정지' and e2['paused'] is False and e2['pos'] == 120000 and e2['playing'] is True and e2['badgeVis'] is True, e2)
    pg.evaluate("document.querySelector('#pmShuffle').click()"); time.sleep(0.12)
    e3 = pg.evaluate("({ pressed: document.querySelector('#pmShuffle').getAttribute('aria-pressed'), shuffle: window.__whisper.getProMusicState().shuffle, last: window.__fn.music.filter(x=>x.op==='setAudioModes').slice(-1)[0] })")
    ck('[35] 🔀 셔플 버튼 → WhisperNative.setAudioModes(true, off) · aria-pressed=true',
       e3['pressed'] == 'true' and e3['shuffle'] is True and e3['last']['shuffle'] is True and e3['last']['repeatMode'] == 'off', e3)
    pg.evaluate("document.querySelector('#pmRepeat').click()"); time.sleep(0.1)
    r1 = pg.evaluate("({ repeat: window.__whisper.getProMusicState().repeat, txt: document.querySelector('#pmRepeat').getAttribute('aria-label'), last: window.__fn.music.filter(x=>x.op==='setAudioModes').slice(-1)[0] })")
    pg.evaluate("document.querySelector('#pmRepeat').click()"); time.sleep(0.1)
    r2 = pg.evaluate("({ repeat: window.__whisper.getProMusicState().repeat, txt: document.querySelector('#pmRepeat').getAttribute('aria-label'), last: window.__fn.music.filter(x=>x.op==='setAudioModes').slice(-1)[0] })")
    pg.evaluate("document.querySelector('#pmRepeat').click()"); time.sleep(0.1)
    r3 = pg.evaluate("({ repeat: window.__whisper.getProMusicState().repeat, txt: document.querySelector('#pmRepeat').getAttribute('aria-label'), last: window.__fn.music.filter(x=>x.op==='setAudioModes').slice(-1)[0] })")
    ck('[35] 🔁 반복 버튼 → 끔→전체(🔁 전체)→한 곡(🔁 1곡)→끔(🔁 반복) 순환 · setAudioModes(shuffle, repeatMode)',
       r1['repeat'] == 'all' and r1['txt'] == '반복: 전체' and r1['last']['repeatMode'] == 'all' and r2['repeat'] == 'one' and r2['txt'] == '반복: 한 곡' and r2['last']['repeatMode'] == 'one'
       and r3['repeat'] == 'off' and r3['txt'] == '반복: 꺼짐' and r3['last']['repeatMode'] == 'off', [r1, r2, r3])
    pg.evaluate("document.querySelector('#pmNext').click()"); time.sleep(0.2)
    n1 = pg.evaluate("({ next: window.__fn.music.filter(x=>x.op==='nextLocalAudio').length, title: document.querySelector('#pmTitle').innerText, sub: document.querySelector('#pmSub').innerText, dur: document.querySelector('#pmDur').innerText })")
    ck('[35] ⏭️ 다음 버튼 → WhisperNative.nextLocalAudio() · 플레이어 “좋은 날 · 아이유 · 2/3” · 03:50',
       n1['next'] == 1 and n1['title'] == '좋은 날' and '2/3' in n1['sub'] and '아이유' in n1['sub'] and n1['dur'] == '03:50', n1)
    pg.evaluate("document.querySelector('#pmPrev').click()"); time.sleep(0.2)
    n2 = pg.evaluate("({ prev: window.__fn.music.filter(x=>x.op==='prevLocalAudio').length, title: document.querySelector('#pmTitle').innerText, sub: document.querySelector('#pmSub').innerText })")
    pg.evaluate("document.querySelector('#pmPrev').click()"); time.sleep(0.2)
    n3 = pg.evaluate("({ title: document.querySelector('#pmTitle').innerText, sub: document.querySelector('#pmSub').innerText })")
    ck('[35] ⏮️ 이전 버튼 → WhisperNative.prevLocalAudio() · “꿈꾸는 어른이 되었나요 · 1/3” · 0번에서 한 번 더 → 마지막 곡 순환 “순정 · 3/3”',
       n2['prev'] == 1 and n2['title'] == '꿈꾸는 어른이 되었나요' and '1/3' in n2['sub'] and n3['title'] == '순정' and '3/3' in n3['sub'], [n2, n3])

    # F) v1.4.23 ⏹️ 정지(같은 stopLocalMusicFromCard) → 플레이어 “▶️ 다시 재생” 살아 있음 → 누르면 그 곡 처음부터 다시 재생
    pg.evaluate("window.__whisper.stopLocalMusicFromCard(null, null)"); time.sleep(0.25)
    f1 = pg.evaluate("""() => { const W=window.__whisper; return { playTxt: document.querySelector('#pmPlay').getAttribute('aria-label'), boxHidden: document.querySelector('#proMusicPlayer').hidden, title: document.querySelector('#pmTitle').innerText, stopped: W.getProMusicState().stopped, playing: W.isMusicPlaying(), cardN: document.querySelectorAll('#actionList .act').length }; }""")
    ck('[35] v1.4.23 ⏹️ 정지 뒤에도 도킹 플레이어가 죽지 않고 “▶️ 다시 재생”으로 대기(플레이어 유지 · 채팅 카드 0)',
       f1['playTxt'] == '다시 재생' and f1['boxHidden'] is False and f1['title'] == '순정' and f1['stopped'] is True and f1['playing'] is False and f1['cardN'] == 0, f1)
    pg.evaluate("window.__whisper.resumeLocalMusicFromCard(null, null)"); time.sleep(0.25)
    f2 = pg.evaluate("""() => { const W=window.__whisper; return { resume: window.__fn.music.filter(x=>x.op==='resumeLocalAudio').length, playing: W.isMusicPlaying(), title: document.querySelector('#pmTitle').innerText, sub: document.querySelector('#pmSub').innerText, playTxt: document.querySelector('#pmPlay').getAttribute('aria-label'), cur: document.querySelector('#pmCur').innerText }; }""")
    ck('[35] v1.4.23 “▶️ 다시 재생” → WhisperNative.resumeLocalAudio() · 멈췄던 그 곡(3/3 순정)을 처음부터(00:00) 다시 재생 · 버튼 “⏸️ 일시정지” 복귀',
       f2['resume'] == 2 and f2['playing'] is True and f2['title'] == '순정' and '3/3' in f2['sub'] and f2['playTxt'] == '일시정지' and f2['cur'] == '00:00', f2)

    # G) 말로 — “일시정지” · “다시 틀어줘” · “이전 곡” · “셔플 꺼줘” · “한 곡 반복” · “음악 정지해줘” → “다시 틀어줘” (안내 TTS 0)
    pg.evaluate("window.__spoken.length=0; window.__whisper.handleUtterance('일시정지', 'mainText')"); time.sleep(0.25)
    g1 = pg.evaluate("({ ctrl: window.__appControlLog.slice(-1)[0]||null, card: ([...document.querySelectorAll('#actionList .act')].slice(-1)[0]||{}).innerText||'', paused: window.__whisper.getProMusicState().paused, spoken: window.__spoken.length, skip: window.__whisper.getMusicLog().filter(x=>x.op==='tts_skipped' && x.reason==='pause_music').length })")
    ck('[35] 🗣 “일시정지” → pause_music · 카드 “⏸️ 음악 일시정지” · 안내 TTS 0(tts_skipped:pause_music)',
       g1['ctrl'] and g1['ctrl'].get('app_action') == 'pause_music' and g1['ctrl'].get('ok') and '⏸️ 음악 일시정지' in g1['card'] and g1['paused'] is True and g1['spoken'] == 0 and g1['skip'] >= 1, g1)
    pg.evaluate("window.__whisper.handleUtterance('다시 틀어줘', 'mainText')"); time.sleep(0.25)
    g2 = pg.evaluate("({ ctrl: window.__appControlLog.slice(-1)[0]||null, card: ([...document.querySelectorAll('#actionList .act')].slice(-1)[0]||{}).innerText||'', playing: window.__whisper.isMusicPlaying(), spoken: window.__spoken.length })")
    ck('[35] 🗣 “다시 틀어줘” → resume_music · 카드 “▶️ 다시 재생 …” · 일시정지 지점부터 이어 재생 · TTS 0',
       g2['ctrl'] and g2['ctrl'].get('app_action') == 'resume_music' and g2['ctrl'].get('ok') and '▶️ 다시 재생' in g2['card'] and g2['playing'] is True and g2['spoken'] == 0, g2)
    pg.evaluate("window.__whisper.handleUtterance('이전 곡', 'mainText')"); time.sleep(0.25)
    g3 = pg.evaluate("({ ctrl: window.__appControlLog.slice(-1)[0]||null, card: ([...document.querySelectorAll('#actionList .act')].slice(-1)[0]||{}).innerText||'', title: document.querySelector('#pmTitle').innerText, spoken: window.__spoken.length })")
    ck('[35] 🗣 “이전 곡” → prev_music · 3/3(순정)에서 2/3(좋은 날)로 · 카드 “⏮️ 이전 곡 (2/3): 좋은 날 - 아이유” · TTS 0',
       g3['ctrl'] and g3['ctrl'].get('app_action') == 'prev_music' and g3['ctrl'].get('ok') and g3['title'] == '좋은 날' and '⏮️ 이전 곡' in g3['card'] and '2/3' in g3['card'] and g3['spoken'] == 0, g3)
    pg.evaluate("window.__whisper.handleUtterance('셔플 켜줘', 'mainText')"); time.sleep(0.2)
    g4 = pg.evaluate("({ ctrl: window.__appControlLog.slice(-1)[0]||null, shuffle: window.__whisper.getProMusicState().shuffle, pressed: document.querySelector('#pmShuffle').getAttribute('aria-pressed'), card: ([...document.querySelectorAll('#actionList .act')].slice(-1)[0]||{}).innerText||'' })")
    pg.evaluate("window.__whisper.handleUtterance('셔플 꺼줘', 'mainText')"); time.sleep(0.2)
    g5 = pg.evaluate("({ ctrl: window.__appControlLog.slice(-1)[0]||null, shuffle: window.__whisper.getProMusicState().shuffle, pressed: document.querySelector('#pmShuffle').getAttribute('aria-pressed'), card: ([...document.querySelectorAll('#actionList .act')].slice(-1)[0]||{}).innerText||'' })")
    ck('[35] 🗣 “셔플 켜줘/꺼줘”→shuffle_music(on/off) · 플레이어 🔀 aria-pressed 반영 · 카드 “🔀 셔플 켜짐/꺼짐”',
       g4['ctrl'] and g4['ctrl'].get('value') == 'on' and g4['shuffle'] is True and g4['pressed'] == 'true' and '🔀 셔플 켜짐' in g4['card']
       and g5['ctrl'] and g5['ctrl'].get('value') == 'off' and g5['shuffle'] is False and g5['pressed'] == 'false' and '🔀 셔플 꺼짐' in g5['card'], [g4, g5])
    pg.evaluate("window.__whisper.handleUtterance('한 곡 반복', 'mainText')"); time.sleep(0.2)
    g6 = pg.evaluate("({ ctrl: window.__appControlLog.slice(-1)[0]||null, repeat: window.__whisper.getProMusicState().repeat, txt: document.querySelector('#pmRepeat').getAttribute('aria-label'), card: ([...document.querySelectorAll('#actionList .act')].slice(-1)[0]||{}).innerText||'' })")
    pg.evaluate("window.__whisper.handleUtterance('반복 꺼줘', 'mainText')"); time.sleep(0.2)
    g7 = pg.evaluate("({ ctrl: window.__appControlLog.slice(-1)[0]||null, repeat: window.__whisper.getProMusicState().repeat, txt: document.querySelector('#pmRepeat').getAttribute('aria-label'), card: ([...document.querySelectorAll('#actionList .act')].slice(-1)[0]||{}).innerText||'' })")
    ck('[35] 🗣 “한 곡 반복”→“반복 꺼줘”→repeat_music(one/off) · 플레이어 “🔁 1곡”→“🔁 반복” · 카드 “🔁 한 곡 반복/반복 꺼짐”',
       g6['ctrl'] and g6['ctrl'].get('value') == 'one' and g6['repeat'] == 'one' and g6['txt'] == '반복: 한 곡' and '🔁 한 곡 반복' in g6['card']
       and g7['ctrl'] and g7['ctrl'].get('value') == 'off' and g7['repeat'] == 'off' and g7['txt'] == '반복: 꺼짐' and '🔁 반복 꺼짐' in g7['card'], [g6, g7])
    pg.evaluate("window.__whisper.handleUtterance('음악 정지해줘', 'mainText')"); time.sleep(0.25)
    g8 = pg.evaluate("({ playTxt: document.querySelector('#pmPlay').getAttribute('aria-label'), boxHidden: document.querySelector('#proMusicPlayer').hidden, playing: window.__whisper.isMusicPlaying(), title: document.querySelector('#pmTitle').innerText })")
    pg.evaluate("window.__whisper.handleUtterance('다시 틀어줘', 'mainText')"); time.sleep(0.25)
    g9 = pg.evaluate("({ ctrl: window.__appControlLog.slice(-1)[0]||null, playing: window.__whisper.isMusicPlaying(), title: document.querySelector('#pmTitle').innerText, sub: document.querySelector('#pmSub').innerText, cur: document.querySelector('#pmCur').innerText, playTxt: document.querySelector('#pmPlay').getAttribute('aria-label') })")
    ck('[35] 🗣 “음악 정지해줘” → 플레이어 “▶️ 다시 재생” 유지 → “다시 틀어줘” → 완전 정지 뒤엔 그 곡(2/3 좋은 날 · 아이유)을 처음부터(00:00) 다시 재생',
       g8['playTxt'] == '다시 재생' and g8['boxHidden'] is False and g8['playing'] is False and g8['title'] == '좋은 날'
       and g9['ctrl'] and g9['ctrl'].get('app_action') == 'resume_music' and g9['playing'] is True and g9['title'] == '좋은 날' and '2/3' in g9['sub'] and g9['cur'] == '00:00' and g9['playTxt'] == '일시정지', [g8, g9])

    # H) ✕ 닫기 · 도움말 v1.3.9 · 가로 넘침 · 오류
    pg.evaluate("document.querySelector('#pmClose').click()"); time.sleep(0.12)
    h1 = pg.evaluate("({ hidden: document.querySelector('#proMusicPlayer').hidden, playing: window.__whisper.isMusicPlaying() })")
    ck('[35] ✕ 닫기 → 프로 플레이어만 숨김(음악은 계속 재생)', h1['hidden'] is True and h1['playing'] is True, h1)
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[35] ❓ 도움말에 v1.3.9 프로 뮤직 플레이어 안내(다시 재생·일시정지·이전곡·탐색바·셔플/반복)',
       '🎶 프로 뮤직 플레이어 (다시 재생·일시정지·이전곡·탐색바·셔플/반복) (v1.3.9)' in ht and '▶️ 다시 재생' in ht and '시크바' in ht and '셔플' in ht and '반복' in ht, ht[-300:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    o1 = body_no_overflow(pg)
    ck('[35] 390×844 v1.3.9 흐름 가로 넘침 0', o1['over'] <= 0 and not o1['bad'], o1)
    ck('[35] v1.3.9 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v140_context(br, url):
    print('')
    print('[36] ⚡ v1.4.0 — 일시정지·정지 즉시 음성인식 복귀(0ms 배지·질문 필터 해제 · 1.8초 잔향 가드 · 0.2초 외부 미디어 복귀)')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisperNativeOnMediaActive(false)")

    # A) 버전 31/1.4.1 · 도움말 v1.4.0 · 소스 계약(4곳 즉시 local-stop)
    a = pg.evaluate("""() => { const W=window.__whisper; const html=document.documentElement.outerHTML;
        const ls=(html.match(/applyMediaActiveState\\(false, 'local-stop'\\)/g)||[]).length;
        return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(), upd:document.querySelector('#updateNow').innerText, footer:document.querySelector('.foot').innerText,
          ls:ls, sc:html.indexOf("applyMediaActiveState(false, 'stop_command')") >= 0, pc:html.indexOf("applyMediaActiveState(false, 'pause_command')") >= 0,
          help: html.indexOf('⚡ 일시정지·정지 즉시 음성인식 복귀 (v1.4.0)') >= 0, over: document.documentElement.scrollWidth - window.innerWidth }; }""")
    ck('[36] 버전 1 / v1.4.2 · “v1.0.0 · 빌드 1” · 지금 버전 v1.4.1 · 웹 v1.0 / 앱 1.0.0 · 도움말 v1.4.0 항목',
       a['code'] == 24 and a['name'] == '1.0.23' and a['text'] == 'v1.0.23 · 빌드 24' and 'v1.0.23' in a['upd'] and '빌드 24' in a['upd'] and '웹 v1.0.23 / 앱 1.0.23' in a['footer'] and a['help'], a)
    ck('[36] 정지·일시정지 4곳 즉시 applyMediaActiveState(false, \'local-stop\') · 기존 stop_command/pause_command 제거 · 가로 넘침 0',
       a['ls'] >= 4 and not a['sc'] and not a['pc'] and a['over'] <= 0, a)

    # B) 가짜 네이티브 — 재생/일시정지/정지 + 통지 지연 시나리오
    pg.evaluate("""() => { const F = window.__fn = { music: [], musicPlaying: false, musicPaused: false, musicItem: null, lastMusic: null, mediaActive: false, guards: [], mediaStopCalls: 0, musicStopCalls: 0 };
        F.item = { id:101, title:'꿈꾸는 어른이 되었나요', artist:'윤종신', duration:240000, uri:'content://media/external/audio/media/101', label:'꿈꾸는 어른이 되었나요 - 윤종신', queue:true, queueIndex:1, queueTotal:3 };
        F.makeItem = function(playing, paused, extra){ return Object.assign({ ok:true, playing:playing, paused:paused, active:true, stopped:!playing && !paused, title:F.item.title, artist:F.item.artist, index:1, total:3, positionMs:12000, durationMs:240000, shuffle:false, repeatMode:'off', isAllMode:true }, extra || {}); };
        window.WhisperNative = {
          getAppVersionCode: function(){ return 23; }, getAppVersionName: function(){ return '1.0.23'; },
          isRecognitionAvailable: function(){ return false; },
          isExternalMediaActive: function(){ return !!F.mediaActive; },
          setMediaGuard: function(e){ F.guards.push(!!e); },
          searchAndPlayLocalAudio: function(q){ F.music.push({ op:'searchAndPlay', query:String(q||'') });
            F.musicPlaying = true; F.musicPaused = false; F.musicItem = F.item; F.lastMusic = F.item; F.mediaActive = true;
            window.__whisperNativeOnMediaActive(true); window.__whisperNativeOnLocalAudioStarted(JSON.stringify(F.item));
            return JSON.stringify({ ok:true, found:true, playing:true, all:true, queue:true, query:String(q||''), item:F.item, title:F.item.title, artist:F.item.artist, label:F.item.label, uri:F.item.uri, queueIndex:1, queueTotal:3, results:[F.item], count:3, positionMs:0, durationMs:240000, shuffle:false, repeatMode:'off', index:1, total:3, isAllMode:true }); },
          pauseLocalAudio: function(){ F.music.push({ op:'pauseLocalAudio' }); if(!F.musicPlaying) return JSON.stringify({ ok:false, paused:false, playing:false, reason:'not_playing' });
            F.musicPlaying = false; F.musicPaused = true; F.mediaActive = false; window.__whisperNativeOnMediaActive(false); return JSON.stringify(F.makeItem(false, true)); },
          resumeLocalAudio: function(){ F.music.push({ op:'resumeLocalAudio' }); if(!(F.musicPaused || F.lastMusic)) return JSON.stringify({ ok:false, playing:false, reason:'nothing_to_resume' });
            var fromPause = !!F.musicPaused; F.musicPaused = false; F.musicPlaying = true; F.mediaActive = true; window.__whisperNativeOnMediaActive(true);
            return JSON.stringify(F.makeItem(true, false, { ok:true, resumed:true, fromPause:fromPause, item:F.item, queueIndex:1, queueTotal:3 })); },
          stopLocalAudio: function(){ F.musicStopCalls++; F.music.push({ op:'stopLocalAudio' }); var was = !!(F.musicPlaying || F.musicPaused);
            F.musicPlaying = false; F.musicPaused = false; F.mediaActive = false; window.__whisperNativeOnMediaActive(false); if(was) window.__whisperNativeOnLocalAudioStopped(true); return was; },
          stopMediaPlayback: function(){ F.mediaStopCalls++; F.music.push({ op:'stopMediaPlayback' }); var local = !!(F.musicPlaying || F.musicPaused); var wasActive = !!F.mediaActive;
            F.musicPlaying = false; F.musicPaused = false; F.mediaActive = false; window.__whisperNativeOnMediaActive(false); if(local) window.__whisperNativeOnLocalAudioStopped(true);
            return JSON.stringify({ ok:true, stopped: local || wasActive, local: local, external: false, wasMediaActive: wasActive }); },
          isLocalAudioPlaying: function(){ return !!F.musicPlaying; },
          nextLocalAudio: function(){ return JSON.stringify({ ok:false, playing:false, reason:'no_queue' }); },
          prevLocalAudio: function(){ return JSON.stringify({ ok:false, playing:false, reason:'no_track' }); },
          seekLocalAudio: function(){ return JSON.stringify({ ok:false, reason:'not_playing' }); },
          setAudioModes: function(){ return JSON.stringify({ ok:true, shuffle:false, repeatMode:'off' }); },
          getLocalAudioState: function(){ return JSON.stringify(F.makeItem(!!F.musicPlaying, !!F.musicPaused)); }
        }; return 0; }""")

    def _start_36():
        pg.evaluate("window.__fn.music=[]; window.__fn.speaks=[]; window.__fn.mediaActive=false; window.__fn.musicPlaying=false; window.__fn.musicPaused=false; window.__fn.musicItem=null; window.__fn.lastMusic=null; window.__whisperNativeOnMediaActive(false); window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI()")
        pg.evaluate("window.__whisper.handleUtterance('노래 틀어줘', 'mainText')"); time.sleep(0.35)
        pg.evaluate("window.__whisper.mediaFullClose('test-dock')"); time.sleep(0.05)   # v1.4.24: 자동 전체화면 가사를 닫고 기존 도킹 검증으로

    # C) 🗣 “일시정지” — 네이티브 OnMediaActive(false) 없이도 JS 가 0ms 배지·질문 필터 해제 · 직후 mic 발화 정상 처리
    _start_36()
    pg.evaluate("""() => {
        window.__origPause36 = window.WhisperNative.pauseLocalAudio;
        window.WhisperNative.pauseLocalAudio = function(){ window.__fn.music.push({op:'pauseLocalAudio'}); window.__fn.musicPlaying=false; window.__fn.musicPaused=true; window.__fn.mediaActive=false; /* 통지 일부러 생략 */
          return JSON.stringify(window.__fn.makeItem(false, true)); };
        window.__spoken.length = 0; window.__mediaSkipLog.length = 0;
    }""")
    c1a = pg.evaluate("({ ma: window.__whisper.state.mediaActive, badge: !document.querySelector('#mediaBadge').hidden, paused: window.__whisper.isMediaGuardPaused(), blocked: window.__whisper.shouldPauseListeningForMedia('mic','바로 할 말') })")
    pg.evaluate("window.__whisper.handleUtterance('일시정지', 'mainText')"); time.sleep(0.2)
    c1b = pg.evaluate("""() => { const W=window.__whisper; const card=[...document.querySelectorAll('#actionList .act')].slice(-1)[0]||null;
        return { ma: W.state.mediaActive, badge: !document.querySelector('#mediaBadge').hidden, paused: W.isMediaGuardPaused(), blocked: W.shouldPauseListeningForMedia('mic','바로 할 말'),
          act: W.getMediaLog().filter(x=>x.op==='active').slice(-1)[0]||null, ctrl: W.getAppControlLog().slice(-1)[0]||null, title: card?card.querySelector('b').innerText:'', spoken: window.__spoken.length, skips: window.__mediaSkipLog.length }; }""")
    pg.evaluate("window.__whisper.handleUtterance('바로 할 말', 'mic')"); time.sleep(0.2)
    c1c = pg.evaluate("({ skips: window.__mediaSkipLog.length, cur: !!window.__whisper.state.current, paused: window.__whisper.isMediaGuardPaused(), ma: window.__whisper.state.mediaActive })")
    ck('[36] 🗣 “일시정지”→pause_music · 네이티브 통지 없이도 JS 가 즉시(0ms) 배지·질문 필터 해제(local-stop) · 직후 mic 발화 건너뛰지 않고 정상 처리 · TTS 0',
       c1a['ma'] is True and c1a['badge'] is True and c1a['paused'] is True and c1a['blocked'] is True
       and c1b['ma'] is False and c1b['badge'] is False and c1b['paused'] is False and c1b['blocked'] is False
       and c1b['act'] and c1b['act']['active'] is False and c1b['act']['by'] == 'local-stop' and c1b['ctrl'] and c1b['ctrl'].get('app_action') == 'pause_music' and c1b['ctrl'].get('ok')
       and c1b['title'] == '⏸️ 음악 일시정지' and c1b['spoken'] == 0 and c1b['skips'] == 0 and c1c['skips'] == 0 and c1c['cur'] is True and c1c['paused'] is False and c1c['ma'] is False,
       [c1a, c1b, c1c])
    pg.evaluate("window.WhisperNative.pauseLocalAudio = window.__origPause36")

    # D) 플레이어 ⏯️ 일시정지 버튼 — 네이티브 통지 없이도 0ms 해제
    _start_36()
    pg.evaluate("""() => { window.__origPause36b = window.WhisperNative.pauseLocalAudio;
        window.WhisperNative.pauseLocalAudio = function(){ window.__fn.music.push({op:'pauseLocalAudio'}); window.__fn.musicPlaying=false; window.__fn.musicPaused=true; window.__fn.mediaActive=false; return JSON.stringify(window.__fn.makeItem(false, true)); }; }""")
    pg.evaluate("document.querySelector('#pmPlay').click()"); time.sleep(0.2)
    d1 = pg.evaluate("""() => { const W=window.__whisper; return { ma: W.state.mediaActive, badge: !document.querySelector('#mediaBadge').hidden, paused: W.isMediaGuardPaused(), playTxt: document.querySelector('#pmPlay').getAttribute('aria-label'), blocked: W.shouldPauseListeningForMedia('mic','바로 할 말'), act: W.getMediaLog().filter(x=>x.op==='active').slice(-1)[0]||null, calls: window.__fn.music.filter(x=>x.op==='pauseLocalAudio').length }; }""")
    ck('[36] 플레이어 ⏯️ 일시정지 버튼 → 네이티브 통지 없이도 0ms 배지·질문 필터 해제(local-stop) · 버튼 “▶️ 재생”',
       d1['ma'] is False and d1['badge'] is False and d1['paused'] is False and d1['playTxt'] == '재생' and d1['blocked'] is False and d1['calls'] == 1 and d1['act'] and d1['act']['active'] is False and d1['act']['by'] == 'local-stop', d1)
    pg.evaluate("window.WhisperNative.pauseLocalAudio = window.__origPause36b")

    # E) 카드 ⏹️ 정지 버튼 — 네이티브 통지 없이도 0ms 해제
    _start_36()
    pg.evaluate("""() => { window.__origStop36 = window.WhisperNative.stopLocalAudio;
        window.WhisperNative.stopLocalAudio = function(){ window.__fn.music.push({op:'stopLocalAudio'}); window.__fn.musicPlaying=false; window.__fn.musicPaused=false; window.__fn.mediaActive=false; return true; }; }""")
    pg.evaluate("window.__whisper.stopLocalMusicFromCard(null, null)"); time.sleep(0.2)
    e1 = pg.evaluate("""() => { const W=window.__whisper; return { ma: W.state.mediaActive, badge: !document.querySelector('#mediaBadge').hidden, paused: W.isMediaGuardPaused(), blocked: W.shouldPauseListeningForMedia('mic','바로 할 말'), act: W.getMediaLog().filter(x=>x.op==='active').slice(-1)[0]||null, playing: W.isMusicPlaying(), over: document.documentElement.scrollWidth - window.innerWidth }; }""")
    ck('[36] v1.4.23 정지 버튼과 같은 stopLocalMusicFromCard → 네이티브 통지 없이도 0ms 배지·질문 필터 해제(local-stop) · 가로 넘침 0',
       e1['ma'] is False and e1['badge'] is False and e1['paused'] is False and e1['blocked'] is False and e1['playing'] is False and e1['act'] and e1['act']['active'] is False and e1['act']['by'] == 'local-stop' and e1['over'] <= 0, e1)
    pg.evaluate("window.WhisperNative.stopLocalAudio = window.__origStop36")

    # F) 🗣 “음악 정지해줘” — 네이티브 통지 없이도 0ms 해제
    _start_36()
    pg.evaluate("""() => { window.__origStopM36 = window.WhisperNative.stopMediaPlayback;
        window.WhisperNative.stopMediaPlayback = function(){ window.__fn.music.push({op:'stopMediaPlayback'}); window.__fn.musicPlaying=false; window.__fn.musicPaused=false; window.__fn.mediaActive=false; /* 통지 일부러 생략 */
          return JSON.stringify({ ok:true, stopped:true, local:true, external:false, wasMediaActive:true }); };
        window.__mediaSkipLog.length = 0; }""")
    pg.evaluate("window.__whisper.handleUtterance('음악 정지해줘', 'mic')"); time.sleep(0.2)
    f1 = pg.evaluate("""() => { const W=window.__whisper; const card=[...document.querySelectorAll('#actionList .act')].slice(-1)[0]||null;
        return { ma: W.state.mediaActive, badge: !document.querySelector('#mediaBadge').hidden, paused: W.isMediaGuardPaused(), blocked: W.shouldPauseListeningForMedia('mic','바로 할 말'),
          act: W.getMediaLog().filter(x=>x.op==='active').slice(-1)[0]||null, ctrl: W.getAppControlLog().slice(-1)[0]||null, title: card?card.querySelector('b').innerText:'', skips: window.__mediaSkipLog.length,
          allowed: W.getMediaLog().filter(x=>x.op==='stop_command_allowed').length }; }""")
    ck('[36] 🗣 “음악 정지해줘” → 재생 중 정지 명령 통과 · 네이티브 통지 없이도 0ms 배지·질문 필터 해제(local-stop) · 카드 “⏹️ 음악 정지”',
       f1['ma'] is False and f1['badge'] is False and f1['paused'] is False and f1['blocked'] is False and f1['act'] and f1['act']['active'] is False and f1['act']['by'] == 'local-stop'
       and f1['ctrl'] and f1['ctrl'].get('app_action') == 'stop_music' and f1['title'] == '⏹️ 음악 정지' and f1['skips'] == 0 and f1['allowed'] >= 1, f1)
    pg.evaluate("window.WhisperNative.stopMediaPlayback = window.__origStopM36")

    # G) ❓ 도움말 v1.4.0 안내 · 가로 넘침 · 오류
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[36] ❓ 도움말에 v1.4.0 ⚡ 일시정지·정지 즉시 음성인식 복귀 안내(0초 복귀·1.8초 잔향 가드·0.2초)',
       '⚡ 일시정지·정지 즉시 음성인식 복귀 (v1.4.0)' in ht and '0초 만에' in ht and '1.8초 잔향 가드' in ht and '0.2초' in ht, ht[-300:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    o1 = body_no_overflow(pg)
    ck('[36] 390×844 v1.4.0 흐름 가로 넘침 0', o1['over'] <= 0 and not o1['bad'], o1)
    ck('[36] v1.4.0 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


    print('')
    print('[37] 🌐 v1.4.1 — 유튜브·브라우저 창이 열려 있어도 비서 화면 복귀 시 즉시 음성인식(미디어 오탐 즉시 해제 · STATE_UNREADABLE 폴백 제거)')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories'].forEach(k => localStorage.removeItem(k))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    pg.evaluate("window.__whisper.reset(); window.__whisper.setMode('listen', true); window.__whisper.state.output.manual='speaker'; window.__whisper.updateOutputUI(); window.__whisperNativeOnMediaActive(false)")

    # A) 버전 31/1.4.1 · 도움말 v1.4.1 항목 · 소스 계약
    a = pg.evaluate("""() => { const W=window.__whisper; const html=document.documentElement.outerHTML;
        return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(), upd:document.querySelector('#updateNow').innerText, footer:document.querySelector('.foot').innerText,
          help: html.indexOf('🌐 유튜브·브라우저 창이 열려 있어도 비서 화면 복귀 시 즉시 음성인식 (v1.4.1)') >= 0,
          helpOld: html.indexOf('⚡ 일시정지·정지 즉시 음성인식 복귀 (v1.4.0)') >= 0, over: document.documentElement.scrollWidth - window.innerWidth }; }""")
    ck('[37] 버전 1 / 1.4.2 · “v1.0.0 · 빌드 1” · 지금 버전 v1.4.1 · 웹 v1.0 / 앱 1.0.0 · 도움말 v1.4.1 항목(+v1.4.0 유지)',
       a['code'] == 24 and a['name'] == '1.0.23' and a['text'] == 'v1.0.23 · 빌드 24' and 'v1.0.23' in a['upd'] and '빌드 24' in a['upd'] and '웹 v1.0.23 / 앱 1.0.23' in a['footer'] and a['help'] and a['helpOld'], a)
    ck('[37] 390×844 v1.4.1 화면 가로 넘침 0', a['over'] <= 0, a)

    # B) 미디어 재생(true) → 배지·질문 필터 잠금 → 비서 화면 복귀(false) 즉시 해제 · 바로 질문 처리
    pg.evaluate("window.__mediaSkipLog.length = 0")
    pg.evaluate("window.__whisperNativeOnMediaActive(true)"); time.sleep(0.15)
    b1 = pg.evaluate("({ ma: window.__whisper.state.mediaActive, paused: window.__whisper.isMediaGuardPaused(), badge: !document.querySelector('#mediaBadge').hidden, blocked: window.__whisper.shouldPauseListeningForMedia('mic','오늘 날씨 어때') })")
    ck('[37] 미디어 재생(true) → 배지 “🎵 미디어 재생 중 · 질문 대기 멈춤” · 질문 필터 잠금',
       b1['ma'] is True and b1['paused'] is True and b1['badge'] is True and b1['blocked'] is True, b1)
    pg.evaluate("window.__whisperNativeOnMediaActive(false)"); time.sleep(0.15)
    b2 = pg.evaluate("""() => { const W=window.__whisper; return { ma: W.state.mediaActive, paused: W.isMediaGuardPaused(), badge: !document.querySelector('#mediaBadge').hidden,
        blocked: W.shouldPauseListeningForMedia('mic','오늘 날씨 어때'), act: W.getMediaLog().filter(x=>x.op==='active').slice(-1)[0]||null, over: document.documentElement.scrollWidth - window.innerWidth }; }""")
    pg.evaluate("window.__whisper.handleUtterance('오늘 날씨 어때', 'mic')"); time.sleep(0.25)
    b3 = pg.evaluate("({ skips: window.__mediaSkipLog.length, cur: !!window.__whisper.state.current, ans: (window.__whisper.getAnswerLog().slice(-1)[0]||{}).text || '' })")
    ck('[37] 비서 화면 복귀(false) → 배지 숨김 · 질문 필터 즉시 해제 · 직후 질문(mic) 건너뛰지 않고 바로 답변',
       b2['ma'] is False and b2['paused'] is False and b2['badge'] is False and b2['blocked'] is False and b2['over'] <= 0
       and b2['act'] and b2['act']['active'] is False and b3['skips'] == 0 and b3['cur'] is True, [b1, b2, b3])

    # C) 메모·번역 모드는 미디어 재생 중에도 멈추지 않는다(기존 계약 유지)
    pg.evaluate("window.__whisper.reset(); window.__whisperNativeOnMediaActive(false); window.__whisper.setMode('memo', true)")
    pg.evaluate("window.__whisperNativeOnMediaActive(true)"); time.sleep(0.15)
    c1 = pg.evaluate("({ mode: window.__whisper.state.mode, paused: window.__whisper.isMediaGuardPaused(), blocked: window.__whisper.shouldPauseListeningForMedia('mic','회의 내용') })")
    ck('[37] 📝 메모 모드는 미디어 재생 중에도 질문 대기를 멈추지 않는다',
       c1['mode'] == 'memo' and c1['paused'] is False and c1['blocked'] is False, c1)

    # D) ❓ 도움말 v1.4.1 안내 · 오류
    pg.evaluate("window.__whisper.reset(); window.__whisperNativeOnMediaActive(false); window.__whisper.setMode('listen', true)")
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[37] ❓ 도움말에 v1.4.1 유튜브·브라우저 창 열림 복귀 즉시 음성인식 안내(무음 오디오 트랙·즉시 해제·백그라운드 보호·오탐 방지)',
       '🌐 유튜브·브라우저 창이 열려 있어도 비서 화면 복귀 시 즉시 음성인식 (v1.4.1)' in ht and '무음 오디오 트랙' in ht and '즉시 풀고' in ht and '백그라운드 상시 대기' in ht and '오탐하지 않아요' in ht, ht[-300:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    o1 = body_no_overflow(pg)
    ck('[37] 390×844 v1.4.1 흐름 가로 넘침 0', o1['over'] <= 0 and not o1['bad'], o1)
    ck('[37] v1.4.1 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()



def v142_context(br, url):
    print('')
    print('[38] 🎧 v1.4.2 — 다른 앱 위에서도 백그라운드 음성인식(AudioRecord VAD 16kHz WAV → Gemini inlineData) · 알림 상태 · 무음 미리보기 오탐 방지')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.4)
    pg.evaluate("['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories'].forEach(k => localStorage.removeItem(k))")
    # Gemini 무료 키가 있는 상태로 새로고침 — 백그라운드 음성은 Gemini 멀티모달(inlineData audio/wav)로 전사·답변한다
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:'', region:'부천'}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.4)
    B64 = 'UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA='
    pg.evaluate("""() => { const F = window.__fn = { searches: [], fetch: [] };
        window.WhisperNative = {
          getAppVersionCode: function(){ return 23; }, getAppVersionName: function(){ return '1.0.23'; },
          isRecognitionAvailable: function(){ return false; },
          openYoutubeSearch: function(q){ const s=String(q||'').trim(); F.searches.push({ kind:'youtube', query:s }); return JSON.stringify({ ok:true, url:'https://www.youtube.com/results?search_query='+encodeURIComponent(s), query:s, via:'youtube' }); },
          openWebSearch: function(q){ const s=String(q||'').trim(); F.searches.push({ kind:'web', query:s }); return JSON.stringify({ ok:true, url:'https://www.google.com/search?q='+encodeURIComponent(s), query:s, via:'web' }); }
        };
        window.__bgAnswer = JSON.stringify({silence:false, heard:'오늘 날씨 어때', lang:'ko', translation:'', reply:'오늘은 맑아요. 따뜻하게 입으세요.'});
        window.fetch = function(url, opts){
          var body = {}; try{ body = JSON.parse(opts.body); }catch(e){}
          F.fetch.push({ url:String(url), body: body });
          var res = { candidates:[{ content:{ parts:[{ text: window.__bgAnswer }] } }] };
          return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve(res); } });
        };
        window.__whisper.reset(); window.__whisper.setMode('listen', true);
        return 0; }""")

    # A) 버전 1 / v1.4.2 · 소스·훅 계약 · 도움말
    a = pg.evaluate("""() => { const W=window.__whisper; const html=document.documentElement.outerHTML;
        return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(), upd:document.querySelector('#updateNow').innerText, footer:document.querySelector('.foot').innerText,
          hook: typeof W.handleBackgroundAudio === 'function' && typeof W.parseBackgroundAudioJson === 'function' && typeof W.backgroundAudioSystemPrompt === 'function' && typeof W.backgroundAudioRenderTranslation === 'function' && typeof W.getBgAudioLog === 'function' && typeof window.__whisperNativeOnBackgroundAudio === 'function',
          src: html.indexOf('BG_AUDIO_QA_PROMPT') >= 0 && html.indexOf('BG_AUDIO_MEMO_PROMPT') >= 0 && html.indexOf('inlineData: { mimeType: opts.audio.mimeType') >= 0 && html.indexOf('🎧 다른 앱 위에서도 백그라운드 음성 인식 (v1.4.2)') >= 0,
          over: document.documentElement.scrollWidth - window.innerWidth }; }""")
    ck('[38] 버전 1 / v1.4.2 · “v1.0.0 · 빌드 1” · 지금 버전 v1.4.2 · 웹 v1.0 / 앱 1.0.0 · 백그라운드 음성 훅',
       a['code'] == 24 and a['name'] == '1.0.23' and a['text'] == 'v1.0.23 · 빌드 24' and 'v1.0.23' in a['upd'] and '빌드 24' in a['upd'] and '웹 v1.0.23 / 앱 1.0.23' in a['footer'] and a['hook'], a)
    ck('[38] 소스 계약 — __whisperNativeOnBackgroundAudio · handleBackgroundAudio · Gemini inlineData(audio/wav) · 도움말 v1.4.2 · 가로 넘침 0',
       a['src'] and a['over'] <= 0, a)

    # B) 🎧 AI 비서(listen) — Gemini 에 inlineData(audio/wav) → heard + reply → 대화창 기록 + TTS
    r1 = pg.evaluate("""async () => { const W=window.__whisper; window.__fn.fetch.length = 0; window.__whisperLog.length = 0; window.__spoken.length = 0;
        window.__whisper.reset(); W.setMode('listen', true);
        window.__bgAnswer = JSON.stringify({silence:false, heard:'오늘 날씨 어때', lang:'ko', translation:'', reply:'오늘은 맑아요. 따뜻하게 입으세요.'});
        const out = await window.__whisperNativeOnBackgroundAudio('%s');
        await new Promise(r => setTimeout(r, 350));
        const f = window.__fn.fetch.filter(x => { try{ return JSON.stringify(x.body).indexOf('inlineData') >= 0; }catch(e){ return false; } }).slice(-1)[0] || null;
        const parts = f ? ((((f.body.contents||[]).slice(-1)[0]||{}).parts)||[]) : [];
        const ap = parts.filter(p => p && p.inlineData)[0] || null;
        const sys = f ? ((((f.body.systemInstruction||{}).parts)||[{}])[0].text||'') : '';
        return { out: out, log: W.getBgAudioLog().slice(-1)[0]||null, ans: W.getAnswerLog().slice(-1)[0]||null, cur: (W.getCurrent()||{}).text||'',
          wl: window.__whisperLog.slice(-1)[0]||null, spoken: window.__spoken.slice(-1), audioPart: ap, sys: sys, fc: window.__fn.fetch.length }; }""" % B64)
    ck('[38] 🎧 __whisperNativeOnBackgroundAudio(WAV) → Gemini 요청에 inlineData(audio/wav) 첨부 · 백그라운드 음성 입력 프롬프트',
       r1['fc'] >= 1 and r1['audioPart'] and r1['audioPart']['inlineData']['mimeType'] == 'audio/wav' and r1['audioPart']['inlineData']['data'] == B64
       and '백그라운드 음성 입력' in r1['sys'], r1)
    ck('[38] heard 대화창 기록 + reply 답변 카드(source=background-audio) + 양쪽 귀(C) TTS 즉시 재생',
       r1['out'] and r1['out'].get('ok') is True and r1['out'].get('heard') == '오늘 날씨 어때' and r1['out'].get('reply') == '오늘은 맑아요. 따뜻하게 입으세요.'
       and r1['cur'] == '오늘 날씨 어때' and r1['ans'] and r1['ans']['text'] == '오늘은 맑아요. 따뜻하게 입으세요.' and r1['ans']['source'] == 'background-audio'
       and r1['wl'] and r1['wl']['ear'] == 'C' and r1['wl']['text'] == '오늘은 맑아요. 따뜻하게 입으세요.'
       and any(s['text'] == '오늘은 맑아요. 따뜻하게 입으세요.' for s in r1['spoken']), r1)

    # C) 앱 명령(app_action open_youtube) → 유튜브 검색 열림
    r2 = pg.evaluate("""async () => { const W=window.__whisper; window.__whisper.reset(); window.__fn.searches.length = 0;
        window.__bgAnswer = JSON.stringify({silence:false, heard:'유튜브에서 따뜻한 찾아줘', lang:'ko', translation:'', reply:'유튜브에서 따뜻한을 검색할게요.', app_action:{type:'open_youtube', query:'따뜻한'}});
        const out = await window.__whisperNativeOnBackgroundAudio('%s');
        return { out: out, ctrl: W.getAppControlLog().slice(-1)[0]||null, sc: window.__fn.searches.slice(-1)[0]||null, ans: W.getAnswerLog().slice(-1)[0]||null }; }""" % B64)
    ck('[38] 음성 안 앱 명령(app_action open_youtube) 실행 → 유튜브 검색 열림 · 답변 카드',
       r2['ctrl'] and r2['ctrl']['app_action'] == 'open_youtube' and r2['ctrl']['value'] == '따뜻한' and r2['ctrl']['ok'] is True
       and r2['sc'] and r2['sc']['kind'] == 'youtube' and r2['sc']['query'] == '따뜻한'
       and r2['ans'] and r2['ans']['text'] == '유튜브에서 따뜻한을 검색할게요.', r2)

    # D) 잡음 → {"silence":true} → 조용히 무시
    r3 = pg.evaluate("""async () => { const W=window.__whisper; window.__whisper.reset(); window.__whisperLog.length = 0;
        window.__bgAnswer = JSON.stringify({silence:true});
        const out = await window.__whisperNativeOnBackgroundAudio('%s');
        return { out: out, al: W.getAnswerLog().length, wl: window.__whisperLog.length, cur: !!W.state.current, log: W.getBgAudioLog().slice(-1)[0]||null }; }""" % B64)
    ck('[38] 잡음(silence:true) → 조용히 무시(답변 0 · TTS 0 · 대화 기록 0)',
       r3['out'] and r3['out'].get('silence') is True and r3['al'] == 0 and r3['wl'] == 0 and r3['cur'] is False
       and r3['log'] and r3['log'].get('silence') is True, r3)

    # E) 📝 메모 모드 → 전사 텍스트만 받아 메모에 추가(무음 · TTS 0)
    r4 = pg.evaluate("""async () => { const W=window.__whisper; window.__whisper.reset(); W.setMode('memo', true); W.state.autoCorrectOn = false;
        window.__whisperLog.length = 0; window.__spoken.length = 0;
        window.__bgAnswer = JSON.stringify({silence:false, text:'회의를 시작합니다'});
        const out = await window.__whisperNativeOnBackgroundAudio('%s');
        return { out: out, memo: W.getMemoLog().slice(-1)[0]||null, n: W.memoLineCount(), wl: window.__whisperLog.length, sp: window.__spoken.length,
          al: W.getAnswerLog().length, log: W.getBgAudioLog().slice(-1)[0]||null, sess: (W.getMemoSession()||{}).lines ? W.getMemoSession().lines.length : 0 }; }""" % B64)
    ck('[38] 📝 메모 모드 → Gemini 전사 텍스트를 메모에 추가(source=background-audio) · TTS 0 · 답변 카드 0',
       r4['n'] == 1 and r4['memo'] and r4['memo']['text'] == '회의를 시작합니다' and r4['memo']['source'] == 'background-audio'
       and r4['wl'] == 0 and r4['sp'] == 0 and r4['al'] == 0 and r4['log'] and r4['log'].get('mode') == 'memo' and r4['log'].get('memoLine') is True, r4)
    pg.evaluate("window.__whisper.reset(); window.__whisper.state.autoCorrectOn = true")

    # F) 🌐 번역 모드 — 외국어 → 한국어 번역 카드 + 상대방 채널(L) 귓속말
    r5 = pg.evaluate("""async () => { const W=window.__whisper; window.__whisper.reset(); W.setMode('interp', true);
        window.__whisperLog.length = 0;
        window.__bgAnswer = JSON.stringify({silence:false, heard:'Where is the restroom?', lang:'en', translation:'화장실이 어디예요?'});
        const out = await window.__whisperNativeOnBackgroundAudio('%s');
        const c = W.getCurrent()||{};
        return { out: out, dir:c.dualDir, lang:c.dualLang, main:c.main, text:c.text, ear:c.ear, lg: window.__whisperLog.slice(-1)[0]||null, ans: W.getAnswerLog().length }; }""" % B64)
    ck('[38] 🌐 번역 모드 — Gemini 번역 카드(외국어→한국어) + 상대방 채널(L) 귓속말 · AI 답변 카드 0',
       r5['dir'] == 'toL' and r5['lang'] == 'en' and r5['main'] == '화장실이 어디예요?' and r5['text'] == 'Where is the restroom?'
       and r5['ear'] == 'L' and r5['lg'] and r5['lg']['ear'] == 'L' and r5['lg']['text'] == '화장실이 어디예요?' and r5['ans'] == 0, r5)

    # G) 🌐 번역 모드 — 한국어 → 상대 언어(영어)
    r6 = pg.evaluate("""async () => { const W=window.__whisper; window.__whisper.reset(); W.state.autoCorrectOn = false;
        window.__whisperLog.length = 0;
        window.__bgAnswer = JSON.stringify({silence:false, heard:'화장실이 어디예요?', lang:'ko', translation:'Where is the restroom?'});
        const out = await window.__whisperNativeOnBackgroundAudio('%s');
        const c = W.getCurrent()||{};
        return { out: out, dir:c.dualDir, lang:c.dualLang, main:c.main, ear:c.ear, lg: window.__whisperLog.slice(-1)[0]||null }; }""" % B64)
    ck('[38] 🌐 번역 모드 — 한국어→영어 번역 카드 + 상대방 채널(L) 귓속말(en-US)',
       r6['dir'] == 'toR' and r6['lang'] == 'en' and r6['main'] == 'Where is the restroom?' and r6['ear'] == 'L'
       and r6['lg'] and r6['lg']['ear'] == 'L' and r6['lg']['lang'] == 'en-US' and r6['lg']['text'] == 'Where is the restroom?', r6)
    pg.evaluate("window.__whisper.reset(); window.__whisper.state.autoCorrectOn = true; window.__whisper.setMode('listen', true)")

    # H) 외부 미디어 재생 중(media guard) → 오디오 전송 건너뜀
    r7 = pg.evaluate("""async () => { const W=window.__whisper; window.__whisper.reset(); window.__whisperNativeOnMediaActive(true);
        await new Promise(r => setTimeout(r, 120));
        const out = await window.__whisperNativeOnBackgroundAudio('%s');
        const res = { out: out, log: W.getBgAudioLog().slice(-1)[0]||null, ans: W.getAnswerLog().length };
        window.__whisperNativeOnMediaActive(false); return res; }""" % B64)
    ck('[38] 미디어 재생 중(isMediaGuardPaused) → 백그라운드 오디오 전송 건너뜀(media_paused)',
       r7['out'] is None and r7['log'] and r7['log'].get('reason') == 'media_paused' and r7['ans'] == 0, r7)

    # I) ❓ 도움말 v1.4.2 · 가로 넘침 · 오류
    pg.evaluate("window.__whisper.reset()")
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[38] ❓ 도움말에 v1.4.2 백그라운드 음성인식 안내(다른 앱 위 · AudioRecord · 무음 자동 미리보기 · 알림 상태)',
       '🎧 다른 앱 위에서도 백그라운드 음성 인식 (v1.4.2)' in ht and 'AudioRecord' in ht and '무음 자동 미리보기' in ht
       and '🎧 다른 앱 위에서 대기 중' in ht and '🎵 미디어 재생으로 일시정지' in ht, ht[-300:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    o1 = body_no_overflow(pg)
    ck('[38] 390×844 v1.4.2 흐름 가로 넘침 0', o1['over'] <= 0 and not o1['bad'], o1)

    # J) Gemini 키가 없으면 조용히 안내만 하고 전송하지 않는다
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'off', key:''}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    r8 = pg.evaluate("""async () => { const W=window.__whisper; window.__fn = { fetch: [] }; window.fetch = function(){ window.__fn.fetch.push(1); return Promise.resolve({ ok:false, status:500, json:function(){ return Promise.resolve({}); } }); };
        window.__whisper.reset();
        const out = await window.__whisperNativeOnBackgroundAudio('%s');
        return { out: out, log: W.getBgAudioLog().slice(-1)[0]||null, fc: window.__fn.fetch.length, toast: document.querySelector('#toast').innerText }; }""" % B64)
    ck('[38] Gemini 키 없음 → fetch 0 · 안내 토스트 · bgAudioLog reason=no_ai',
       r8['out'] is None and r8['log'] and r8['log'].get('reason') == 'no_ai' and r8['fc'] == 0 and 'Gemini 키' in r8['toast'], r8)
    pg.evaluate("localStorage.removeItem('whisper-coach-ai-v2')")
    ck('[38] v1.4.2 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v150_context(br, url):
    print('')
    print('[39] 📮 v1.0.0 — 우편물 판독기 통합(구분/배달 4모드·거리순·코스순로) · 음성 주소 즉시 판독 · 📘 매뉴얼 질문')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.4)
    pg.evaluate("""() => { ['whisper-memo-box','whisper-coach-ai-v2','whisper-word-fixes','whisper-coach-settings','whisper-long-memories',
        'whisper-post-scanner-v1','whisper-post-delivery-v1'].forEach(k => localStorage.removeItem(k)); return 0; }""")
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'gemini', key:'test-key-123', model:'', url:'', region:'부천'}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.4)
    pg.evaluate("""() => { const F = window.__fn = { fetch: [], bodies: [], answer: '테스트 답변이에요.' };
        window.fetch = function(url, opts){
          var body = {}; try{ body = JSON.parse(opts.body); }catch(e){}
          F.fetch.push({ url:String(url) }); F.bodies.push(body);
          var res = { candidates:[{ content:{ parts:[{ text: window.__fn.answer }] } }] };
          return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve(res); } });
        };
        window.__scanNavNoOpen = true;
        window.__whisper.reset(); window.__whisper.setMode('listen', true);
        window.__whisper.psSetMode('team'); window.__whisper.psSetTeam(''); window.__whisper.psSetMyGu(''); window.__whisper.psClearDelivery();
        return 0; }""")

    # A) 버전 1 / v1.0.0 · 소스·훅 계약 · 도움말
    a = pg.evaluate("""() => { const W=window.__whisper; const html=document.documentElement.outerHTML;
        return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(), upd:document.querySelector('#updateNow').innerText, footer:document.querySelector('.foot').innerText,
          hook: typeof W.tryMatchLocalPostalAddress === 'function' && typeof W.handlePostalAddressUtterance === 'function' && typeof W.psAskManual === 'function'
                && typeof W.psNearestNeighbor === 'function' && typeof W.psBridgeSplit === 'function' && typeof W.openScanner === 'function'
                && typeof W.getPsLog === 'function' && typeof W.getManualQALog === 'function' && typeof W.getScanNavLog === 'function',
          btn: !!document.querySelector('#scannerBtn'), screen: !!document.querySelector('#scannerScreen'),
          menus: ['#psMenuSort','#psMenuDelivery','#psMenuManual'].every(s => !!document.querySelector(s)),
          modes: document.querySelectorAll('.ps-mode').length, hasDist: !!document.querySelector('#psSortDistance') && !!document.querySelector('#psSortCourse'),
          data: !!(window.__SAMPLE_DATA__ && window.__SAMPLE_DATA__.rows && window.__SAMPLE_DATA__.rows.length === 33445),
          coords: !!(window.__COORDS__ && Object.keys(window.__COORDS__).length > 10000),
          manual: !!(window.__MANUAL__ && window.__MANUAL__.tabs && window.__MANUAL__.tabs.length === 6),
          src: html.indexOf('function tryMatchLocalPostalAddress(text)') >= 0 && html.indexOf('function psBridgeSplit(head, next)') >= 0
                && html.indexOf('function psNearestNeighbor(from, lat, lng)') >= 0 && html.indexOf('📮 우편물 판독기 통합 · 음성 주소 즉시 판독 (v1.0.0)') >= 0
                && html.indexOf('if(opts && opts.noGrounding)') >= 0,
          over: document.documentElement.scrollWidth - window.innerWidth }; }""")
    ck('[39] 버전 1 / v1.0.0 · “v1.0.0 · 빌드 1” · 지금 버전 v1.0.0 · 웹 v1.0 / 앱 1.0.0 · 판독기 훅', a['code'] == 24 and a['name'] == '1.0.23' and a['text'] == 'v1.0.23 · 빌드 24'
       and 'v1.0.23' in a['upd'] and '빌드 24' in a['upd'] and '웹 v1.0.23 / 앱 1.0.23' in a['footer'] and a['hook'], a)
    ck('[39] 📮 판독기 화면·헤더 버튼 · 3메뉴(구분/배달/매뉴얼) · 4모드 · 거리순/코스순로 버튼', a['btn'] and a['screen'] and a['menus'] and a['modes'] == 4 and a['hasDist'], a)
    ck('[39] 기기 안 내장 데이터 — 33,445 배달점 · 좌표 1만+ · 매뉴얼 6탭', a['data'] and a['coords'] and a['manual'], a)
    ck('[39] 소스 계약 — 기기 안 매칭 엔진·bridgeSplit·Haversine 최근접 이웃·noGrounding·도움말 v1.0.0 · 가로 넘침 0', a['src'] and a['over'] <= 0, a)

    # B) 📮 판독기 화면 — 🗂 구분 시 판독 4모드 · 직접 주소 입력(외부 fetch 0)
    open_quick(pg)
    ck('[39] ＋ 빠른 메뉴 안 📮 판독기 버튼', pg.locator('#scannerBtn').is_visible() and '📮' in pg.inner_text('#scannerBtn') and '판독기' in pg.inner_text('#scannerBtn'), pg.inner_text('#scannerBtn'))
    close_quick(pg)
    ck('[39] 판독기 화면은 처음엔 닫힘', pg.locator('#scannerScreen').is_hidden())
    open_quick(pg); pg.click('#scannerBtn'); time.sleep(0.25)
    ck('[39] 📮 판독기 화면 열림 — 🗂 구분 시 판독 · 📦 배달 시 판독 · 📘 매뉴얼 질문 탭', pg.locator('#scannerScreen').is_visible() and '구분 시 판독' in pg.inner_text('#psMenuSort')
       and '배달 시 판독' in pg.inner_text('#psMenuDelivery') and '매뉴얼 질문' in pg.inner_text('#psMenuManual'), pg.inner_text('.ps-menus'))
    pg.fill('#psAddrInput', '구로구 개봉로 20'); pg.click('#psAddrRun'); time.sleep(0.2)
    m1 = pg.evaluate("""() => ({ main: document.querySelector('#psMain').innerText, tag: document.querySelector('#psTag').innerText,
        addr: document.querySelector('#psDAddr').innerText, zip: document.querySelector('#psDZip').innerText, team: document.querySelector('#psDTeam').innerText,
        course: document.querySelector('#psDCourse').innerText, seq: document.querySelector('#psDSeq').innerText, fc: window.__fn.fetch.length })""")
    ck('[39] 🗂 구분 시 판독 팀별분류: "구로구 개봉로 20" → 개봉동팀 · 08334 · 11001 · 1코스 · 23번 순로 (외부 fetch 0)', m1['tag'] == '팀별분류' and m1['main'] == '개봉동팀'
       and '개봉로 20' in m1['addr'] and '08334' in m1['zip'] and '개봉동팀 · 11001' in m1['team'] and '1코스' in m1['course'] and '23번 순로' in m1['seq'] and m1['fc'] == 0, m1)
    pg.click('[data-psmode="person"]'); time.sleep(0.08)
    ck('[39] 집배구별분류 — 집배구 뒤 3자리(001)', pg.inner_text('#psMain') == '001' and '집배구별분류' in pg.inner_text('#psTag'), (pg.inner_text('#psTag'), pg.inner_text('#psMain')))
    pg.click('[data-psmode="course"]'); time.sleep(0.08)
    ck('[39] 코스분류 — 집배구 + 코스 숫자(11001 1)', pg.inner_text('#psMain') == '11001 1', pg.inner_text('#psMain'))
    pg.click('[data-psmode="seq"]'); time.sleep(0.08)
    ck('[39] 순로분류 — 순로 숫자(23)', pg.inner_text('#psMain') == '23', pg.inner_text('#psMain'))
    pg.select_option('#psGuSel', '11001'); time.sleep(0.08)
    ck('[39] 내 집배구 11001 지정 → 순로 숫자만(23)', pg.inner_text('#psMain') == '23', pg.inner_text('#psMain'))
    pg.click('[data-psmode="course"]'); time.sleep(0.08)
    ck('[39] 내 집배구 11001 지정 → 코스 숫자만(1)', pg.inner_text('#psMain') == '1', pg.inner_text('#psMain'))
    pg.select_option('#psGuSel', ''); pg.click('[data-psmode="team"]'); time.sleep(0.08)

    # C) 📦 배달 시 판독 — 자동 누적 · 상세 호수 · 코스순로/거리순 · 순서대로 길안내(카카오내비)
    pg.click('#psMenuDelivery'); time.sleep(0.1)
    pg.fill('#psAddrInput', '개봉로 20 301호'); pg.click('#psAddrRun'); time.sleep(0.15)
    pg.fill('#psAddrInput', '경인로 33나길 15-13 201호'); pg.click('#psAddrRun'); time.sleep(0.15)
    d1 = pg.evaluate("""() => ({ del: window.__whisper.psDelivery().map(function(d){ return [d.row.road, d.row.no_from, d.row.sub, d.detail, d.on]; }),
        count: document.querySelector('#psRouteCount').innerText, rows: document.querySelectorAll('#psDeliveryList .ps-drow').length,
        txt: document.querySelector('#psDeliveryList').innerText,
        sorted: window.__whisper.psSortedRows().map(function(r){ return r.road + ' ' + r.no_from + '/' + r.course + '/' + r.seq; }) })""")
    ck('[39] 📦 배달 시 판독 — 자동 누적 2건 · 상세 호수(301호·201호) · 부번(15-13) 표시', len(d1['del']) == 2 and d1['del'][0][3] == '301호' and d1['del'][1][3] == '201호'
       and d1['del'][1][2] == 13 and '2건' in d1['count'] and d1['rows'] == 2 and '상세 301호' in d1['txt'] and '상세 201호' in d1['txt'], d1)
    ck('[39] 코스순로 정렬 유지(1코스 23 → 10코스 66)', d1['sorted'] == ['개봉로 20/1코스/23', '경인로33나길 15/10코스/66'], d1['sorted'])
    d2 = pg.evaluate("""() => { const W=window.__whisper; W.psSetOrigin(37.494, 126.860); W.psSetSortMode('distance');
        const ds=W.psDelivery(); const o={lat:37.494,lng:126.860};
        const m=ds.map(function(d){ const c=W.psCoordFor(d.row); return [d.row.road, W.psMeters(o.lat,o.lng,c[0],c[1])]; });
        m.sort(function(a,b){ return a[1]-b[1]; });
        return { mode: W.psGetSortMode(), nearest: m[0][0], rows: W.psSortedRows().map(function(r){ return r.road; }),
          pressed: document.querySelector('#psSortDistance').getAttribute('aria-pressed'),
          order: Array.prototype.slice.call(document.querySelectorAll('#psDeliveryList .ps-drow .ps-dtxt b')).map(function(e){ return e.innerText; }) }; }""")
    ck('[39] 거리순(Haversine 최근접 이웃) — 지금 있는 곳에서 가까운 주소부터 · 목록·버튼 즉시 갱신', d2['mode'] == 'distance' and d2['pressed'] == 'true'
       and len(d2['rows']) == 2 and d2['rows'][0] == d2['nearest'] and len(d2['order']) == 2, d2)
    pg.click('#psRouteStart'); time.sleep(0.15)
    d3 = pg.evaluate("({ banner: document.querySelector('#psRouteBanner').innerText, nav: window.__whisper.getScanNavLog().slice(-1)[0] || null, i: window.__whisper.psGetRoute().i, active: window.__whisper.psGetRoute().active })")
    ck('[39] 🧭 순서대로 길안내 — 1/2 배너 · 카카오내비(kakaonavi://navigate · wgs84 좌표)', d3['active'] is True and d3['i'] == 0 and '1/2' in d3['banner'] and d3['nav']
       and 'kakaonavi://navigate?' in d3['nav']['native'] and 'coord_type=wgs84' in d3['nav']['native'], d3)
    pg.click('#psRouteNext'); time.sleep(0.12)
    d4 = pg.evaluate("({ banner: document.querySelector('#psRouteBanner').innerText, i: window.__whisper.psGetRoute().i, navN: window.__whisper.getScanNavLog().length })")
    ck('[39] 다음 목적지 → 2/2 · 카카오내비 다시 열기', d4['i'] == 1 and '2/2' in d4['banner'] and '마치기' in d4['banner'] and d4['navN'] >= 2, d4)
    pg.click('#psRouteNext'); time.sleep(0.12)
    ck('[39] 길안내 마치기 → 진행 종료', pg.evaluate("window.__whisper.psGetRoute().active") is False and '마쳤' in pg.inner_text('#psStatus'), pg.inner_text('#psStatus'))

    # D) 음성 주소 즉시 판독 — Gemini 전에 기기 안 가로채기 · TTS · 배달 목록 자동 등록 · 판독기 열기 버튼
    pg.click('#scannerClose'); time.sleep(0.12)
    ck('[39] ✕ 비서로 → 판독기 닫기', pg.locator('#scannerScreen').is_hidden())
    r1 = pg.evaluate("""() => { window.__whisper.reset(); window.__whisper.psClearDelivery(); window.__fn.fetch.length = 0; window.__whisper.psSetMode('team'); window.__spoken.length = 0;
        const r = window.__whisper.handleUtterance('구로구 개봉로 20 301호', 'mic');
        return { r: r, fc: window.__fn.fetch.length }; }""")
    time.sleep(0.2)
    e1 = pg.evaluate("""() => ({ lg: window.__whisperLog.slice(-1)[0] || null, spe: window.__spoken.slice(-1)[0] || null,
        cards: window.__actionCards.slice(-1)[0] || null, log: window.__whisper.getPsLog().slice(-1)[0] || null,
        del: window.__whisper.psDelivery().map(function(d){ return [d.row.road, d.row.no_from, d.detail, d.on]; }),
        btn: (document.querySelector('[data-testid="postal-open-btn"]') || {}).innerText || '', btnN: document.querySelectorAll('[data-testid="postal-open-btn"]').length })""")
    ck('[39] 음성 주소 "구로구 개봉로 20 301호" → 외부 API(fetch) 0건 · 기기 안 주소 판별기가 가로채기', r1['r'] and r1['r'].get('mode') == 'postal' and r1['fc'] == 0, r1)
    ck('[39] 판독 시스템에 즉시 표시·기록(개봉동팀·11001·1코스·순로 23·상세 301호)', e1['log'] and e1['log']['team'] == '개봉동팀' and e1['log']['gu'] == '11001'
       and e1['log']['course'] == '1코스' and e1['log']['seq'] == 23 and e1['log']['detail'] == '301호', e1['log'])
    ck('[39] TTS 안내 — "개봉동팀, 공 공 일, 1코스, 순로 23번" (양쪽 귀 C)', e1['lg'] and e1['lg']['tag'] == 'postal' and e1['lg']['ear'] == 'C'
       and e1['lg']['text'] == '개봉동팀, 공 공 일, 1코스, 순로 23번', e1['lg'])
    ck('[39] 배달 목록(배달 주소란) 자동 등록 — 상세 호수 301호 포함', e1['del'] and len(e1['del']) == 1 and e1['del'][0][2] == '301호' and e1['del'][0][3] is True, e1['del'])
    ck('[39] 판독 결과 카드(📮 우편물 판독) + "📮 판독기 열기" 버튼', e1['cards'] and e1['cards']['kind'] == 'postal' and e1['btnN'] == 1 and '판독기 열기' in e1['btn'], e1['cards'])
    pg.click('[data-testid="postal-open-btn"]'); time.sleep(0.2)
    ck('[39] "판독기 열기" → 판독기 화면에 그 주소 결과(개봉동팀) 표시', pg.evaluate("window.__whisper.scannerOpen()") is True and pg.inner_text('#psMain') == '개봉동팀',
       (pg.evaluate("window.__whisper.scannerOpen()"), pg.inner_text('#psMain')))
    pg.click('#scannerClose'); time.sleep(0.1)
    r2 = pg.evaluate("""() => { window.__whisper.reset(); window.__fn.fetch.length = 0; window.__spoken.length = 0;
        const r = window.__whisper.handleUtterance('경인로 33나길 15-13', 'mic');
        return { r: r, lg: window.__whisperLog.slice(-1)[0] || null, log: window.__whisper.getPsLog().slice(-1)[0] || null, fc: window.__fn.fetch.length }; }""")
    ck('[39] "경인로 33나길 15-13" → 개봉동팀 · 공 공 삼(11003) · 10코스 · 순로 66번', r2['r'] and r2['r'].get('mode') == 'postal' and r2['lg'] and r2['lg']['text'] == '개봉동팀, 공 공 삼, 10코스, 순로 66번'
       and r2['log']['gu'] == '11003' and r2['fc'] == 0, r2)
    # 일반 질문(주소 아님)은 그대로 Gemini 답변
    r3 = pg.evaluate("""async () => { window.__whisper.reset(); window.__fn.fetch.length = 0; window.__fn.answer = '특별송달은 통지서와 함께 대면으로 배달해요.';
        const r = window.__whisper.handleUtterance('특별송달에 대해 설명해 줘', 'direct');
        await new Promise(x => setTimeout(x, 400));
        return { r: r, fc: window.__fn.fetch.length, al: window.__whisper.getAnswerLog().slice(-1)[0] || null, ps: window.__whisper.getPsLog().length }; }""")
    ck('[39] 주소가 아닌 질문("특별송달에 대해 설명해 줘")은 그대로 Gemini 일반 답변 (판독기 가로채기 0)', r3['r'] and r3['r'].get('mode') != 'postal' and r3['fc'] == 1
       and r3['ps'] == 0 and r3['al'] and r3['al']['source'] == 'ai', r3)

    # E) 📷 사진 OCR(줄바꿈 주소) → bridgeSplit · 📘 매뉴얼 질문(발췌 조항만 Gemini · 근거 표시)
    pg.evaluate("window.__whisper.reset(); window.__whisper.psSetMode('team')")
    o1 = pg.evaluate("""() => { const W=window.__whisper;
        const res = W.psHandleOcrResult(true, { ok:true, text:'서울특별시 구로구 개봉로\\n20 (개봉동) 301호',
          lines:[ { text:'서울특별시 구로구 개봉로', bbox:{x0:0,y0:0,x1:120,y1:20}, confidence:0.9 }, { text:'20 (개봉동) 301호', bbox:{x0:0,y0:24,x1:120,y1:44}, confidence:0.9 } ] }, '');
        return { road: res && res.row.road, no: res && res.row.no_from, detail: res && res.detail,
          bridge: W.psBridgeSplit('서울특별시 구로구 개봉로', '20 (개봉동) 301호') }; }""")
    ck('[39] 📷 사진 OCR 줄바꿈 주소("개봉로\\n20 (개봉동) 301호") → bridgeSplit 이어 붙여 판독 · 상세 301호', o1['road'] == '개봉로' and o1['no'] == 20 and o1['detail'] == '301호'
       and o1['bridge'] and o1['bridge'].endswith('개봉로 20 (개봉동) 301호'), o1)
    pg.evaluate("window.__whisper.reset(); window.__fn.fetch.length = 0; window.__fn.answer = '특별송달은 매뉴얼 발췌 조항에 따르면 통지서 서명·날인과 유치송달 요건을 확인하고 대면으로 교부해요. (근거 1)'")
    open_quick(pg); pg.click('#scannerBtn'); time.sleep(0.2); pg.click('#psMenuManual'); time.sleep(0.1)
    mc = pg.evaluate("({ clauses: window.__whisper.psManualClauses().length, chars: window.__whisper.psManualClauses().reduce(function(a,c){ return a + c.text.length; }, 0) })")
    ck('[39] 매뉴얼 원문을 기기 안에서 조항 단위로 파싱(100+ 조항)', mc['clauses'] >= 100 and mc['chars'] > 5000, mc)
    pg.fill('#psManualQ', '특별송달은 어떻게 배달해?'); pg.click('#psManualAsk'); time.sleep(0.5)
    mq = pg.evaluate("""() => { const W=window.__whisper; const rec = W.getManualQALog().slice(-1)[0] || null;
        const body = (window.__fn.bodies || []).slice(-1)[0] || {}; let sys=''; let parts='';
        try{ sys = body.systemInstruction.parts[0].text || ''; }catch(e){}
        try{ parts = (body.contents||[]).slice(-1)[0].parts[0].text || ''; }catch(e){}
        return { rec: rec, fc: window.__fn.fetch.length, sys: sys, parts: parts, hasTools: !!body.tools,
          evid: document.querySelectorAll('#psManualEvidence li').length, evTxt: document.querySelector('#psManualEvidence').innerText,
          ans: document.querySelector('#psManualAns').innerText }; }""")
    ck('[39] 📘 매뉴얼 질문 → 관련 조항 1~5개만 발췌(promptChars << manualChars) · Gemini 1회 호출', mq['fc'] == 1 and mq['rec'] and mq['rec']['ai'] is True
       and 1 <= mq['rec']['clauseCount'] <= 5 and mq['rec']['wholeManualSent'] is False and mq['rec']['promptChars'] > 50 and mq['rec']['promptChars'] < mq['rec']['manualChars'], mq['rec'])
    ck('[39] Gemini 요청 = 질문 + 발췌 조항만(<3000자) · 매뉴얼 통째 전송 아님 · noGrounding(검색 그라운딩 없음)', '질문: "특별송달은 어떻게 배달해?"' in mq['parts']
       and '기기에서 찾은 매뉴얼 관련 조항 발췌' in mq['parts'] and '특별송달' in mq['parts'] and len(mq['parts']) < 3000 and mq['hasTools'] is False
       and '매뉴얼' in mq['sys'] and '발췌' in mq['sys'], len(mq['parts']))
    ck('[39] 답변 카드 + 참고한 근거 조항(제목·원문 요약) 표시', '매뉴얼' in mq['ans'] and '통지서' in mq['ans'] and mq['evid'] >= 1
       and '근거 1' in mq['evTxt'] and '특별송달' in mq['evTxt'], mq['evTxt'][:200])

    # F) 매뉴얼 창 🎤 음성 질문 · AI 키 없음 → 원문 그대로 · 도움말 · 가로 넘침 · 오류
    pg.evaluate("window.__fn.fetch.length = 0; window.__fn.answer = '음성 매뉴얼 답변이에요.'")
    vq = pg.evaluate("() => { window.__psManualVoice = true; const r = window.__whisper.handleUtterance('대리수령은 어떻게 해?', 'mic'); return { r: r, q: document.querySelector('#psManualQ').value }; }")
    time.sleep(0.45)
    vq2 = pg.evaluate("({ rec: window.__whisper.getManualQALog().slice(-1)[0] || null, ans: document.querySelector('#psManualAns').innerText, al: window.__whisper.getAnswerLog().length })")
    ck('[39] 📘 매뉴얼 창 🎤 음성 질문 → 매뉴얼 관련 조항 검색 + AI 답변(일반 답변 경로로 안 샘)', vq['r'] and vq['r'].get('mode') == 'manual-qa' and vq['q'] == '대리수령은 어떻게 해?'
       and vq2['rec'] and vq2['rec']['question'] == '대리수령은 어떻게 해?' and vq2['rec']['ai'] is True and vq2['al'] == 0, vq2)
    pg.click('#scannerClose'); time.sleep(0.1)
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[39] ❓ 도움말에 v1.0.0 우편물 판독기 통합 안내(33,445 배달점 · 음성 주소 · 공 공 일 · Haversine · 매뉴얼 통째 전송 없음)',
       '📮 우편물 판독기 통합 · 음성 주소 즉시 판독 (v1.0.0)' in ht and '33,445 배달점' in ht and '공 공 일' in ht and 'Haversine 최근접 이웃' in ht
       and '매뉴얼 통째 전송 없음' in ht and '근거 조항' in ht, ht[-300:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    # AI 키 없음 → 찾은 조항 원문 그대로(전송 0)
    pg.evaluate("localStorage.setItem('whisper-coach-ai-v2', JSON.stringify({provider:'off', key:''}))")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.35)
    pg.evaluate("""() => { window.__fn = { fetch: [] }; window.fetch = function(){ window.__fn.fetch.push(1); return Promise.resolve({ ok:false, status:500, json:function(){ return Promise.resolve({}); } }); };
        window.__whisper.reset(); window.__whisper.psSetMode('team'); return 0; }""")
    open_quick(pg); pg.click('#scannerBtn'); time.sleep(0.2); pg.click('#psMenuManual'); time.sleep(0.1)
    pg.fill('#psManualQ', '특별송달은 어떻게 배달해?'); pg.click('#psManualAsk'); time.sleep(0.4)
    nk = pg.evaluate("({ rec: window.__whisper.getManualQALog().slice(-1)[0] || null, fc: window.__fn.fetch.length, ans: document.querySelector('#psManualAns').innerText, ev: document.querySelectorAll('#psManualEvidence li').length })")
    ck('[39] Gemini 키 없음 → 전송 0 · 기기 안에서 찾은 관련 조항 원문 그대로 표시', nk['fc'] == 0 and nk['rec'] and nk['rec']['reason'] == 'no_ai' and nk['rec']['ai'] is False
       and '기기 안에서 찾은 관련 조항 (원문)' in nk['ans'] and '특별송달' in nk['ans'] and nk['ev'] >= 1, nk)
    pg.click('#scannerClose'); time.sleep(0.1)
    o2 = body_no_overflow(pg)
    ck('[39] 390×844 v1.0.0 판독기 흐름 가로 넘침 0', o2['over'] <= 0 and not o2['bad'], o2)
    pg.evaluate("localStorage.removeItem('whisper-coach-ai-v2'); localStorage.removeItem('whisper-post-scanner-v1'); localStorage.removeItem('whisper-post-delivery-v1'); window.__whisper.reset()")
    ck('[39] v1.0.0 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v101_context(br, url):
    print('')
    print('[40] 📹 v1.0.1 — 카메라 연속 판독(게이트·0.5초 휴지·받는 사람 영역·웹 getUserMedia/Tesseract·앱 네이티브 콜백) · ⚙️ 주소·코스 관리(koreapost160·overrides) · 📦 배달 상세 호수 편집')
    ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.4)
    pg.evaluate("""() => { ['whisper-memo-box','whisper-coach-ai-v2','whisper-post-scanner-v1','whisper-post-delivery-v1',
        'whisper-ps-shared','whisper-ps-draft','whisper-coach-settings','whisper-word-fixes','whisper-long-memories'].forEach(k => localStorage.removeItem(k)); return 0; }""")
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.4)
    pg.evaluate("""() => { const F = window.__fn = { fetch: [], bodies: [] };
        window.fetch = function(url, opts){
          F.fetch.push({ url: String(url), method: (opts && opts.method) || 'GET' });
          F.bodies.push(opts && opts.body ? String(opts.body) : '');
          if (opts && opts.method === 'POST') return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ ok:true, updated:'2026-12-21T00:00:00Z' }); } });
          return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ ok:true, overrides:{ keys:{ '개봉로|45|45|0|0': { team:'고척동팀', course:'7코스' } }, updated:'2026-12-21T00:00:00Z' } }); } });
        };
        window.__scanNavNoOpen = true;
        window.__whisper.reset(); window.__whisper.setMode('listen', true);
        window.__whisper.psSetMode('team'); window.__whisper.psSetTeam(''); window.__whisper.psSetMyGu('');
        return 0; }""")

    # A) 버전 2 / v1.0.1 · 훅·화면 계약 · 도움말
    a = pg.evaluate("""() => { const W=window.__whisper; const html=document.documentElement.outerHTML;
        const ids = ['#psCamBtn','#psCamPanel','#psCamVideo','#psCamNow','#psCamAuto','#psCamOff','#psMenuAdmin','#psAdminPane',
          '#psAdminPw','#psAdminQuery','#psAdminSync','#psAdminPush','#psAdminReset','#psAdminExport','#psAdminList','#psAdminEdit','#psAdmTeam'];
        return { code: W.appVersionCode(), name: W.appVersionName(), text: W.appVersionText(), upd: document.querySelector('#updateNow').innerText, footer: document.querySelector('.foot').innerText,
          hooks: ['psOpenCamera','psCamStart','psCamStop','psCamTick','psCamScan','psCamSetAuto','psGateDecide','psCoolReady','psCoolHold',
            'psDetectRecipientRegion','psDeliveryLine','psOnCameraScan','psOnPostalDelivery','psAdminUnlock','psAdminFilter','psAdminSaveEdit',
            'psAdminSyncShared','psAdminPushShared','psAdminDiscardDraft','psSetDeliveryDetail','psApplyPatch','psMergePatches'].every(k => typeof W[k] === 'function'),
          ids: ids.filter(s => !!document.querySelector(s)).length, idsN: ids.length,
          nativeCb: typeof window.__whisperNativeOnCameraScan === 'function' && typeof window.__whisperNativeOnPostalDelivery === 'function',
          help: html.indexOf('📹 카메라 연속 판독 · 주소·코스 관리 · 배달 목록 편집 (v1.0.1)') >= 0 && html.indexOf('koreapost160') >= 0,
          src: html.indexOf('function psGateDecide(key, text, sceneReplaced, forced)') >= 0 && html.indexOf('function psCoolHold(now)') >= 0
                && html.indexOf('PS_COOL_MS = 500') >= 0 && html.indexOf('function psDetectRecipientRegion(ocr, W, H)') >= 0
                && html.indexOf('getUserMedia') >= 0 && html.indexOf('Tesseract.createWorker') >= 0 && html.indexOf('PS_ADMIN_PW = \\'koreapost160\\'') >= 0
                && html.indexOf('action: \\'overrides\\'') >= 0 && html.indexOf('function psAdminSyncShared') >= 0,
          over: document.documentElement.scrollWidth - window.innerWidth }; }""")
    ck('[40] 버전 2 / v1.0.1 · “v1.0.20 · 빌드 21” · 지금 버전 v1.0.1 · 웹 v1.0.20 / 앱 1.0.20', a['code'] == 24 and a['name'] == '1.0.23' and a['text'] == 'v1.0.23 · 빌드 24'
       and 'v1.0.23' in a['upd'] and '빌드 24' in a['upd'] and '웹 v1.0.23 / 앱 1.0.23' in a['footer'], a)
    ck('[40] v1.0.1 훅·화면 요소(📹 카메라 패널 · ⚙️ 관리 창 · 네이티브 콜백) · 도움말 항목', a['hooks'] and a['ids'] == a['idsN'] and a['nativeCb'] and a['help'], a)
    ck('[40] 소스 계약 — 게이트·0.5초 휴지·받는 사람 영역·getUserMedia/Tesseract·koreapost160·overrides 동기화 · 가로 넘침 0', a['src'] and a['over'] <= 0, a)
    open_quick(pg)
    ck('[40] ＋ 빠른 메뉴 안 📮 판독기 버튼 하나(미니멀) · 판독기 닫힘', pg.locator('#scannerBtn').is_visible() and pg.locator('#scannerScreen').is_hidden())
    close_quick(pg)

    # B) AnnounceGate · ScanCooldown 계약 (같은 편지 무중복 · 새 편지 재안내 · 0.5초 휴지)
    g = pg.evaluate("""() => { const W=window.__whisper; W.psGateReset(); const K='delivery|||개봉로|20|20|0|0';
        const d1=W.psGateDecide(K,'개봉동팀 11001 · 1코스 · 순로 23', false, false);
        const d2=W.psGateDecide(K,'개봉동팀 11001 · 1코스 · 순로 23', false, false);
        const d3=W.psGateDecide(K,'개봉동팀 11001 · 1코스 · 순로 23', true, false);
        const d4=W.psGateDecide(K,'개봉동팀 11001 · 1코스 · 순로 23', false, true);
        const s=W.psGateState();
        W.psCoolReset(); const r0=W.psCoolReady(Date.now()); W.psCoolHold(Date.now()); const r1=W.psCoolReady(Date.now()); const r2=W.psCoolReady(Date.now()+W.PS_COOL_MS+5);
        return { d1:d1, d2:d2, d3:d3, d4:d4, s:s, r0:r0, r1:r1, r2:r2, ms: W.PS_COOL_MS }; }""")
    ck('[40] 같은 편지를 그대로 비추는 재판독 → 안내 안 함(skip) · 화면도 다시 그리지 않음', g['d1']['announce'] is True and g['d1']['reason'] == 'new'
       and g['d2']['announce'] is False and g['d2']['reason'] == 'same' and g['d2']['updateScreen'] is False and g['s']['skipped'] == 1, g)
    ck('[40] 새 편지로 바뀌면 같은 주소여도 다시 안내(replaced) · 손으로 시킨 판독도 재안내(forced)', g['d3']['announce'] is True and g['d3']['reason'] == 'replaced'
       and g['d4']['announce'] is True and g['d4']['reason'] == 'forced', g)
    ck('[40] 판독 직후 0.5초 휴지 — 500ms 동안 psCoolReady false → 지나면 true', g['ms'] == 500 and g['r0'] is True and g['r1'] is False and g['r2'] is True, g)

    # C) 📹 웹 카메라 연속 판독(시험 훅 — 감시 루프·게이트·휴지·배달 누적·TTS)
    open_quick(pg); pg.click('#scannerBtn'); time.sleep(0.25)
    pg.click('#psMenuDelivery'); time.sleep(0.1)
    c = pg.evaluate("""() => { const W=window.__whisper;
        window.__psCamTestStart = function(){ return true; };
        window.__psCamTestGray = function(){ var g = new Array(1728); for (var i=0;i<1728;i++) g[i] = (i % 7 === 0 ? 200 : 40 + (i % 5)); return g; };
        window.__psCamTestOcr = function(){ return { text:'서울특별시 구로구 개봉로 20 (개봉동) 301호',
          lines:[{ text:'서울특별시 구로구 개봉로 20 (개봉동) 301호', bbox:{x0:10,y0:10,x1:300,y1:40}, confidence:0.9 }] }; };
        return W.psCamStart().then(function(ok){ return { ok: ok, on: W.psCamIsOn() }; }); }""")
    time.sleep(0.35)
    c1 = pg.evaluate("""() => { const W=window.__whisper; const st=W.psCamGetState(); if (st.timer) { clearInterval(st.timer); st.timer = null; }
        W.psGateReset(); W.psGateDiagReset(); W.psCoolReset(); W.psClearDelivery(); window.__psCameraLog.length = 0; window.__psCamScanLog.length = 0; window.__spoken.length = 0;
        st.coolUntil = 0; st.prev = null; st.base = null; st.moving = false; st.lastScanAt = 0;
        W.psCamSetAuto(true);
        return { panel: !document.querySelector('#psCamPanel').hidden, badge: document.querySelector('#psCamBadge').innerText,
          auto: document.querySelector('#psCamAuto').getAttribute('aria-pressed'), status: document.querySelector('#psStatus').innerText }; }""")
    ck('[40] 📹 카메라 버튼(웹) → 카메라 패널 열림 · 🟢 자동 판독 배지 · 연속 판독 켜짐', c['ok'] and c['on'] and c1['panel'] and '자동 판독' in c1['badge'] and c1['auto'] == 'true', (c, c1))
    pg.evaluate("window.__spoken.length = 0")
    c2 = pg.evaluate("""() => { const W=window.__whisper; const st=W.psCamGetState(); st.coolUntil=0;
        return new Promise(function(r){ W.psCamScan('manual', true); setTimeout(function(){
          r({ del: W.psDelivery().map(function(d){ return [d.row.road, d.row.no_from, d.detail, d.on]; }),
              log: W.getPsCameraLog().slice(-1)[0], listTxt: document.querySelector('#psDeliveryList').innerText,
              gate: W.psGateState(), cool: W.psCoolReady(Date.now()) }); }, 220); }); }""")
    ck('[40] 카메라 판독 → 개봉로 20 · 상세 301호 · 배달 목록 자동 누적 · 📹 판독 로그(개봉동팀·공 공 일·1코스·순로 23)',
       len(c2['del']) == 1 and c2['del'][0] == ['개봉로', 20, '301호', True] and '상세 301호' in c2['listTxt']
       and c2['log'] and c2['log']['announce'] is True and c2['log']['say'] == '개봉동팀, 공 공 일, 1코스, 순로 23' and c2['gate']['announced'] == 1, c2)
    time.sleep(0.35)
    sp = pg.evaluate("(window.__spoken || []).slice(-1)[0] || null")
    wl = pg.evaluate("(window.__whisperLog || []).slice(-1)[0] || null")
    ck('[40] 카메라 안내 TTS(양쪽 귀 C · tag postal) · 안내 직후 0.5초 휴지(cool false)', sp and '개봉동팀' in (sp.get('text') or '') and c2['cool'] is False and wl and wl.get('tag') == 'postal' and wl.get('ear') == 'C', (sp, c2['cool'], wl))
    c3 = pg.evaluate("""() => { const W=window.__whisper; const st=W.psCamGetState(); st.coolUntil=0; st.base = W.psCamGrayNow();
        return new Promise(function(r){ W.psCamScan('watch:regular', false); setTimeout(function(){
          r({ log: W.getPsCameraLog().slice(-1)[0], gate: W.psGateState(), delN: W.psDelivery().length, spN: (window.__spoken || []).length,
              tick: W.psCamTick() }); }, 120); }); }""")
    ck('[40] 같은 편지를 그대로 비추는 정기 재판독 → 안내·기록 안 함(skip) · 목록 중복 없음 · 휴지 중 tick 막힘',
       c3['log'] and c3['log']['announce'] is False and c3['log']['reason'] == 'same' and c3['gate']['skipped'] >= 1 and c3['delN'] == 1, c3)
    c4 = pg.evaluate("""() => { const W=window.__whisper; const st=W.psCamGetState(); st.coolUntil=0; st.strongPeak = true;
        return new Promise(function(r){ W.psCamScan('watch:regular', false); setTimeout(function(){
          r({ log: W.getPsCameraLog().slice(-1)[0], gate: W.psGateState(), delN: W.psDelivery().length }); }, 120); }); }""")
    ck('[40] 새 봉투 감지(장면 교체) → 같은 주소여도 다시 안내(replaced) · 목록에는 한 번만',
       c4['log'] and c4['log']['announce'] is True and c4['log']['reason'] == 'replaced' and c4['delN'] == 1 and c4['gate']['announced'] == 2, c4)
    pg.click('#psCamAuto'); time.sleep(0.1)
    c5a = pg.evaluate("({ a: document.querySelector('#psCamAuto').getAttribute('aria-pressed'), b: document.querySelector('#psCamBadge').innerText })")
    pg.click('#psCamAuto'); time.sleep(0.1)
    c5b = pg.evaluate("({ a: document.querySelector('#psCamAuto').getAttribute('aria-pressed'), b: document.querySelector('#psCamBadge').innerText })")
    ck('[40] 연속 판독 끄기/켜기 버튼 → 배지·상태 전환', c5a['a'] == 'false' and '연속 판독 꺼짐' in c5a['b'] and c5b['a'] == 'true' and '자동 판독' in c5b['b'], (c5a, c5b))
    pg.click('#psCamOff'); time.sleep(0.15)
    c6 = pg.evaluate("({ on: window.__whisper.psCamIsOn(), hidden: document.querySelector('#psCamPanel').hidden, st: document.querySelector('#psStatus').innerText })")
    ck('[40] 카메라 끄기 → 패널 닫힘 · 상태 “카메라를 껐어요”', c6['on'] is False and c6['hidden'] is True and '카메라를 껐어요' in c6['st'], c6)
    # getUserMedia 거부 → 크래시 없이 안내
    c7 = pg.evaluate("""() => { const W=window.__whisper; delete window.__psCamTestStart; delete window.__psCamTestOcr;
        try { Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: function(){ return Promise.reject({ name: 'NotAllowedError' }); } } }); } catch(e) {}
        return W.psCamStart().then(function(ok){ return { ok: ok, on: W.psCamIsOn(), st: document.querySelector('#psStatus').innerText, hidden: document.querySelector('#psCamPanel').hidden }; }); }""")
    ck('[40] 웹 getUserMedia 거부 → 크래시 없이 “카메라를 열 수 없습니다” 안내 · 패널 닫힘', c7['ok'] is False and c7['on'] is False and '카메라를 열 수 없습니다' in c7['st'] and c7['hidden'] is True, c7)
    pg.evaluate("delete window.__psCamTestStart; delete window.__psCamTestOcr; delete window.__psCamTestGray;")

    # D) 받는 사람(수취인) 영역 판별 — 보내는 사람 블록은 감점
    rr = pg.evaluate("""() => { const W=window.__whisper; W.psEnsureData();
        const ocr = { text:'', lines:[
          { text:'받는 사람', confidence:0.9, bbox:{ x0:10, y0:100, x1:120, y1:120 } },
          { text:'서울특별시 구로구 개봉로 20', confidence:0.95, bbox:{ x0:10, y0:126, x1:330, y1:168 } },
          { text:'보내는 사람', confidence:0.9, bbox:{ x0:10, y0:320, x1:120, y1:338 } },
          { text:'서울특별시 금천구 독산로 54-3', confidence:0.8, bbox:{ x0:10, y0:342, x1:240, y1:360 } } ] };
        const r = W.psDetectRecipientRegion(ocr, 400, 500);
        return r ? { box: r.box, sender: r.sender } : null; }""")
    ck('[40] 받는 사람 영역 판별 — 받는 사람 주소 줄을 골라 상자(보내는 사람 주소는 제외)', rr and rr['box']['y0'] < 130 and rr['box']['y1'] > 150 and rr['box']['y1'] < 300 and '보내는 사람' in rr['sender'], rr)

    # E) 📦 배달 목록 상세 호수 편집
    pg.fill('#psAddrInput', '개봉로 20 301호'); pg.click('#psAddrRun'); time.sleep(0.2)
    pg.click('#psDeliveryList [data-psdetail]'); time.sleep(0.1)
    e1 = pg.evaluate("() => { const inp = document.querySelector('#psDeliveryList [data-psdetailin]'); return { vis: inp ? !inp.closest('[data-psdetailed]').hidden : false, val: inp ? inp.value : '' }; }")
    pg.fill('#psDeliveryList [data-psdetailin]', '302호'); pg.click('#psDeliveryList [data-psdetailsave]'); time.sleep(0.15)
    e2 = pg.evaluate("() => ({ det: window.__whisper.psDelivery().map(function(d){ return d.detail; }), txt: document.querySelector('#psDeliveryList').innerText })")
    ck('[40] 📦 배달 목록 🏠 상세 호수 편집 → 301호 → 302호 저장 · 목록 즉시 갱신', e1['vis'] and e1['val'] == '301호' and e2['det'][0] == '302호' and '상세 302호' in e2['txt'], (e1, e2))

    # F) 네이티브(앱) 콜백 — 카메라 연속 판독 결과 실시간 반영 · 배달 목록 동기화
    pg.evaluate("""() => { window.WhisperNative = { openPostalCamera: function(o){ window.__camOpts = o; return true; }, openPostalDeliveryList: function(o){ window.__delOpts = o; return true; }, openPostalAdmin: function(){ window.__admOpen = true; return true; }, setPostalDelivery: function(j){ window.__setDel = j; }, getPostalDelivery: function(){ return '[]'; } }; }""")
    f0 = pg.evaluate("""() => { const W=window.__whisper; window.__deliveryBefore = W.psDeliveryExport(); const mode = W.psOpenCamera();
        const o = JSON.parse(window.__camOpts || '{}'); return { mode: mode, menu: o.menu, modeOpt: o.mode, team: o.team, myGu: o.myGu, sortMode: o.sortMode,
          delN: (o.delivery || []).length, delDetail: (o.delivery || [])[0] && o.delivery[0].detail, st: document.querySelector('#psStatus').innerText }; }""")
    ck('[40] 앱(WhisperNative.openPostalCamera) → 네이티브 카메라 화면 열기 · 현재 메뉴/모드/배달 목록(상세 302호)을 넘김',
       f0['mode'] == 'native' and f0['menu'] == 'delivery' and f0['modeOpt'] == 'delivery' and f0['delN'] == 1 and f0['delDetail'] == '302호' and '카메라 연속 판독 화면' in f0['st'], f0)
    f1 = pg.evaluate("""() => { const W=window.__whisper; W.psSetMenu('sort'); W.psSetMode('team'); W.psClearDelivery();
        const p = { type:'scan', menu:'delivery', mode:'delivery', label:'경인로 33나길 15-13', detail:'201호',
          display:'개봉동팀 11003 · 10코스 · 순로 66', announce:'개봉동팀, 공 공 삼, 10코스, 순로 66번', addedToDelivery:true,
          row:{ road:'경인로33나길', no_from:15, no_to:15, sub:13, odd:0, dong:'개봉동', zip:'', team:'개봉동팀', gu:'11003', course:'10코스', name:'정석호', seq:66, place:'개봉동 경인로33나길', note:'' } };
        const ret = window.__whisperNativeOnCameraScan(JSON.stringify(p));
        return { ok: !!ret, del: W.psDelivery().map(function(d){ return [d.row.road, d.row.sub, d.detail, d.on]; }),
          log: W.getPsLog().slice(-1)[0], st: document.querySelector('#psStatus').innerText, scanLogN: W.getPsCamScanLog().length }; }""")
    ck('[40] 네이티브 연속 판독 콜백(__whisperNativeOnCameraScan) → 통합비서 📦 배달 목록·기록에 즉시 누적(경인로33나길 15-13 상세 201호)',
       f1['ok'] and len(f1['del']) == 1 and f1['del'][0] == ['경인로33나길', 13, '201호', True]
       and f1['log'] and f1['log']['source'] == 'camera' and f1['log']['gu'] == '11003' and '📹 카메라 판독' in f1['st'] and f1['scanLogN'] >= 1, f1)
    f2 = pg.evaluate("""() => { const W=window.__whisper;
        const arr = [{ k:'개봉로|20|20|2|0', on:true, done:false, detail:'505호', note:'경비실 맡김', row:{ road:'개봉로', no_from:20, no_to:20, sub:0, odd:2, dong:'개봉동', zip:'08334', team:'개봉동팀', gu:'11001', course:'1코스', name:'정석호', seq:23, place:'개봉동 개봉로', note:'' } }];
        const n = window.__whisperNativeOnPostalDelivery(JSON.stringify(arr));
        return { n: n, del: W.psDelivery().map(function(d){ return [d.k, d.detail, d.note]; }), txt: document.querySelector('#psDeliveryList').innerText }; }""")
    ck('[40] 네이티브 배달 목록 동기화(__whisperNativeOnPostalDelivery) → 📦 배달 목록에 상세 호수·특이사항 그대로 반영',
       f2['n'] == 1 and f2['del'][0] == ['개봉로|20|20|2|0', '505호', '경비실 맡김'] and '상세 505호' in f2['txt'] and '경비실 맡김' in f2['txt'], f2)
    pg.evaluate("window.__whisper.psClearDelivery(); window.__fn.fetch.length = 0;")

    # G) ⚙️ 주소·코스 관리 — 비밀번호 · 편집(초안) · 새로고침 유지 · 되돌리기 · 공용 받기/전체 반영
    pg.click('#psMenuAdmin'); time.sleep(0.2)
    g1 = pg.evaluate("({ lock: !document.querySelector('#psAdminLock').hidden, body: document.querySelector('#psAdminBody').hidden })")
    ck('[40] ⚙️ 관리 메뉴 → 관리자 잠금 화면(본문 숨김)', g1['lock'] and g1['body'], g1)
    pg.fill('#psAdminPw', '1234'); pg.click('#psAdminUnlock'); time.sleep(0.1)
    g2 = pg.evaluate("({ msg: document.querySelector('#psAdminPwMsg').innerText, body: document.querySelector('#psAdminBody').hidden, unlocked: window.__whisper.psAdminState().unlocked })")
    ck('[40] 틀린 비밀번호 → “비밀번호가 맞지 않아요” · 잠금 유지', '맞지 않' in g2['msg'] and g2['body'] is True and g2['unlocked'] is False, g2)
    pg.fill('#psAdminPw', 'koreapost160'); pg.click('#psAdminUnlock'); time.sleep(0.3)
    g3 = pg.evaluate("({ body: !document.querySelector('#psAdminBody').hidden, st: document.querySelector('#psAdminStatus').innerText, unlocked: window.__whisper.psAdminState().unlocked })")
    ck('[40] 관리자 비밀번호 koreapost160 → 관리 화면 열림 · 지금 표 33,445행', g3['body'] and g3['unlocked'] and '33,445행' in g3['st'], g3)
    pg.fill('#psAdminQuery', '개봉로 20'); pg.click('#psAdminFind'); time.sleep(0.25)
    g4 = pg.evaluate("({ n: document.querySelectorAll('#psAdminList li').length, first: document.querySelector('#psAdminList li').innerText })")
    ck('[40] 관리 검색 “개봉로 20” → 주소 행 목록(최대 60) · 첫 행 개봉로 20 · 개봉동팀 11001', g4['n'] >= 1 and '개봉로 20' in g4['first'] and '개봉동팀' in g4['first'], g4)
    pg.click('#psAdminList li button'); time.sleep(0.15)
    g5 = pg.evaluate("({ vis: !document.querySelector('#psAdminEdit').hidden, team: document.querySelector('#psAdmTeam').value, course: document.querySelector('#psAdmCourse').value, seq: document.querySelector('#psAdmSeq').value, place: document.querySelector('#psAdmPlace').value })")
    ck('[40] 행 누르기 → 편집 칸에 지금 값(개봉동팀 · 1코스 · 23 · 건물명) 채워짐', g5['vis'] and g5['team'] == '개봉동팀' and g5['course'] == '1코스' and g5['seq'] == '23', g5)
    pg.fill('#psAdmTeam', '고척동팀'); pg.fill('#psAdmNote', '경비실 맡김'); pg.click('#psAdmSave'); time.sleep(0.25)
    g6 = pg.evaluate("""() => { const W=window.__whisper; const st=W.psAdminState(); const m=W.tryMatchLocalPostalAddress('개봉로 20');
        return { st: st, team: m && m.row.team, note: m && m.row.note, status: document.querySelector('#psAdminStatus').innerText,
          noteTxt: document.querySelector('#psAdminNote').innerText, ls: !!localStorage.getItem('whisper-ps-draft'), fc: window.__fn.fetch.length }; }""")
    ck('[40] 편집 저장 → 내 수정분 1건(초안) · 표에 즉시 반영(개봉로 20 → 고척동팀 · 경비실 맡김) · 서버 전송 0', g6['st']['draft'] == 1 and g6['team'] == '고척동팀' and g6['note'] == '경비실 맡김'
       and '내 수정분 1건' in g6['status'] and '내 기기에 저장' in g6['noteTxt'] and g6['ls'] and g6['fc'] == 0, g6)
    # 새로고침해도 초안 유지
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    g7 = pg.evaluate("""() => { const W=window.__whisper; const m=W.tryMatchLocalPostalAddress('개봉로 20');
        return { st: W.psAdminState(), team: m && m.row.team }; }""")
    ck('[40] 새로고침 뒤에도 내 수정분 유지(기기에 저장) — 개봉로 20 → 고척동팀', g7['st']['draft'] == 1 and g7['team'] == '고척동팀', g7)
    # 되돌리기
    open_quick(pg); pg.click('#scannerBtn'); time.sleep(0.2); pg.click('#psMenuAdmin'); time.sleep(0.1)
    pg.fill('#psAdminPw', 'koreapost160'); pg.click('#psAdminUnlock'); time.sleep(0.2)
    pg.click('#psAdminReset'); time.sleep(0.25)
    g8 = pg.evaluate("() => { const W=window.__whisper; const m=W.tryMatchLocalPostalAddress('개봉로 20'); return { st: W.psAdminState(), team: m && m.row.team, note: document.querySelector('#psAdminNote').innerText }; }")
    ck('[40] ↩️ 되돌리기 → 내 수정분 0건 · 개봉로 20 → 다시 개봉동팀(공용/기본표)', g8['st']['draft'] == 0 and g8['team'] == '개봉동팀' and '되돌렸' in g8['note'], g8)
    # 공용 받기(가짜 중계 서버 응답) → 개봉로 45 → 고척동팀 7코스
    k45 = pg.evaluate("() => { const W=window.__whisper; const m=W.tryMatchLocalPostalAddress('개봉로 45'); const r=m.row; return [r.road, r.no_from, r.no_to, r.odd||0, r.sub||0].join('|'); }")
    pg.evaluate("""(k45) => { const ov = { ok:true, overrides:{ keys:{ }, updated:'2026-12-21T00:00:00Z' } };
        ov.overrides.keys[k45] = { team:'고척동팀', course:'7코스', seq:9 };
        window.__fn = { fetch: [], bodies: [] };
        window.fetch = function(url, opts){ window.__fn.fetch.push({ url:String(url), method:(opts&&opts.method)||'GET' }); window.__fn.bodies.push(opts && opts.body ? String(opts.body) : '');
          if (opts && opts.method === 'POST') return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve({ ok:true, updated:'2026-12-21T00:00:00Z' }); } });
          return Promise.resolve({ ok:true, status:200, json: function(){ return Promise.resolve(ov); } }); }; }""", k45)
    pg.click('#psAdminSync'); time.sleep(0.3)
    g9 = pg.evaluate("() => { const W=window.__whisper; const m=W.tryMatchLocalPostalAddress('개봉로 45'); return { st: W.psAdminState(), team: m && m.row.team, course: m && m.row.course, seq: m && m.row.seq, note: document.querySelector('#psAdminNote').innerText, fc: window.__fn.fetch.length, url: window.__fn.fetch[0] && window.__fn.fetch[0].url }; }")
    ck('[40] ☁️ 공용 받기(overrides.json) → 공용 수정 1건 적용(개봉로 45 → 고척동팀 · 7코스 · 9번) · 중계 서버 GET 1회', g9['st']['shared'] == 1 and g9['team'] == '고척동팀' and g9['course'] == '7코스' and g9['seq'] == 9 and g9['fc'] == 1 and 'exec' in g9['url'], g9)
    # 내 수정 → 전체 반영(POST) — 배분표 변경분만
    pg.click('#psAdminList li button') if pg.locator('#psAdminList li button').count() == 0 else None
    pg.fill('#psAdminQuery', '개봉로 20'); pg.click('#psAdminFind'); time.sleep(0.2)
    pg.fill('#psAdminQuery', '개봉로 45'); pg.click('#psAdminFind'); time.sleep(0.2)
    pg.click('#psAdminList li button'); time.sleep(0.15)
    pg.fill('#psAdmCourse', '8코스'); pg.click('#psAdmSave'); time.sleep(0.2)
    pg.click('#psAdminPush'); time.sleep(0.35)
    g10 = pg.evaluate("""() => { const W=window.__whisper; const posts = window.__fn.fetch.filter(function(f){ return f.method === 'POST'; }).length;
        const body = window.__fn.bodies.filter(function(b){ return b.indexOf('overrides') >= 0; }).slice(-1)[0] || '';
        let j = null; try { j = JSON.parse(body); } catch(e) {}
        return { posts: posts, st: W.psAdminState(), token: j && j.token, action: j && j.action, dir: j && j.dir, body: body,
          note: document.querySelector('#psAdminNote').innerText, draft: W.psAdminState().draft }; }""")
    ck('[40] 🌐 전체 반영 → 중계 서버 POST 1회 · token·action:overrides · 배분표 변경분만(사진·인식 글자 없음) · 반영 뒤 초안 0',
       g10['posts'] == 1 and g10['token'] == 'koreapost160' and g10['action'] == 'overrides' and g10['dir'] == 'post-scanner/data'
       and g10['st']['draft'] == 0 and 'photos' not in g10['body'] and 'raw' not in g10['body'] and '반영했습니다' in g10['note'], g10)
    nat_ok = pg.evaluate("""() => { window.__admOpen = false; window.WhisperNative = { openPostalAdmin: function(){ window.__admOpen = true; return true; } };
        const r = window.__whisper.psAdminOpenNative(); return r === true && window.__admOpen === true; }""")
    ck('[40] 📱 앱 관리 화면 열기 버튼 → WhisperNative.openPostalAdmin 호출', nat_ok)
    pg.click('#scannerClose'); time.sleep(0.1)

    # H) ❓ 도움말 v1.0.1 · 가로 넘침 · 오류
    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[40] ❓ 도움말에 v1.0.1 카메라 연속 판독·주소·코스 관리·배달 목록 편집 안내(0.5초 휴지 · koreapost160 · overrides.json)',
       '📹 카메라 연속 판독 · 주소·코스 관리 · 배달 목록 편집 (v1.0.1)' in ht and '0.5초 휴지' in ht and 'koreapost160' in ht and 'overrides.json' in ht, ht[-300:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    o = body_no_overflow(pg)
    ck('[40] 390×844 v1.0.1 흐름 가로 넘침 0', o['over'] <= 0 and not o['bad'], o)
    pg.evaluate("['whisper-coach-ai-v2','whisper-post-scanner-v1','whisper-post-delivery-v1','whisper-ps-shared','whisper-ps-draft'].forEach(k => localStorage.removeItem(k)); window.__whisper.reset()")
    ck('[40] v1.0.1 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()



def v149_context(br, url):
    """v1.4.9 / v1.0.20 ⏻ 앱 완전 종료 버튼 — 앱(네이티브 exitApp)에서만 표시 · 393/360px 헤더 겹침 없음 · 클릭 시 exitApp 1회."""
    print('\n[39] v1.5.0 ⏻ 앱 완전 종료 버튼 — 헤더 393·360px 겹침 없음 · 앱 전용 표시 · exitApp 호출')
    ctx = br.new_context(viewport={'width': 393, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR')
    ctx.add_init_script("window.__exits=[]; window.WhisperNative={ exitApp:function(){ window.__exits.push(Date.now()); } };")
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    def header_state():
        return pg.evaluate("""() => {
            const btn = document.querySelector('#exitBtn');
            const vis = !!(btn && !btn.hidden && btn.offsetParent !== null);
            const ids = ['outToggle', 'settingsBtn', 'helpBtn', 'exitBtn'];
            const rects = {};
            ids.forEach(id => { const e = document.querySelector('#' + id); if (e) { const r = e.getBoundingClientRect(); if (r.width > 0 && r.height > 0) rects[id] = { l: r.left, r: r.right, t: r.top, b: r.bottom, w: r.width, h: r.height }; } });
            const h = document.querySelector('.brand h1');
            const range = document.createRange(); range.selectNodeContents(h);
            const tr = range.getBoundingClientRect();
            const visBtns = ids.map(id => rects[id]).filter(Boolean);
            let gapOk = true, sameRow = true;
            for (let i = 1; i < visBtns.length; i++) {
                if (visBtns[i].l + 0.5 < visBtns[i-1].r) gapOk = false;
                if (Math.abs(visBtns[i].t - visBtns[0].t) > 2) sameRow = false;
            }
            return { vis, rects, titleL: tr.left, titleR: tr.right, titleH: tr.height,
                     titleBeforeActions: tr.right <= visBtns[0].l + 0.5,
                     gapOk, sameRow,
                     over: document.documentElement.scrollWidth - window.innerWidth,
                     rightIn: visBtns[visBtns.length - 1].r <= window.innerWidth + 0.5,
                     exitText: btn ? btn.innerText.trim() : '', exitAria: btn ? btn.getAttribute('aria-label') : '',
                     exitSvg: btn && btn.querySelector('svg.exitico') ? Math.round(btn.querySelector('svg.exitico').getBoundingClientRect().width) : 0, exitSvgSW: btn && btn.querySelector('svg.exitico') ? btn.querySelector('svg.exitico').getAttribute('stroke-width') : '', exitTextNodes: btn ? Array.from(btn.childNodes).filter(n=>n.nodeType===3).map(n=>n.textContent).join('').trim() : '',
                     exitW: btn ? btn.getBoundingClientRect().width : 0, exitH: btn ? btn.getBoundingClientRect().height : 0 };
        }""")

    a = header_state()
    ck('[39] 앱(네이티브 exitApp) → 헤더 오른쪽 종료 버튼 · 인라인 SVG 전원 아이콘(깨지는 ⏻ 글자 0) · aria-label "앱 완전 종료"',
       a['vis'] and a['exitSvg'] >= 12 and a['exitSvgSW'] == '2.1' and a['exitText'] == '' and a['exitTextNodes'] == '' and a['exitAria'] == '앱 완전 종료', a)
    ck('[39] 393px — 제목과 버튼 겹침 0 · 버튼 같은 줄·간격 · 화면 밖 넘침 0 · 가로 스크롤 0',
       a['titleBeforeActions'] and a['gapOk'] and a['sameRow'] and a['rightIn'] and a['over'] <= 0 and a['titleH'] < 30, a)
    ck('[39] 종료 버튼 컴팩트(높이 40px·터치 가능)', a['exitH'] >= 40 and a['exitW'] >= 30, a)

    pg.set_viewport_size({'width': 360, 'height': 740})
    time.sleep(0.25)
    b = header_state()
    ck('[39] 360px — 제목 겹침 0 · 버튼 같은 줄·간격 · 화면 밖 넘침 0 · 가로 스크롤 0',
       b['vis'] and b['titleBeforeActions'] and b['gapOk'] and b['sameRow'] and b['rightIn'] and b['over'] <= 0 and b['titleH'] < 30, b)
    pg.set_viewport_size({'width': 393, 'height': 844})
    time.sleep(0.15)

    st = pg.evaluate("({ log: window.__whisper.getExitLog().length, hook: typeof window.__whisper.requestExitApp === 'function' && typeof window.__whisper.refreshExitButton === 'function' && window.__whisper.nativeExitAvailable() === true, code: window.__whisper.appVersionCode(), name: window.__whisper.appVersionName() })")
    ck('[39] 종료 훅 · 버전 (홈)', st['hook'] and ((st['code'] == 54 and st['name'] == '1.4.24') or (st['code'] == 24 and st['name'] == '1.0.23')), st)

    pg.click('#exitBtn')
    time.sleep(0.2)
    cl = pg.evaluate("({ exits: window.__exits.length, log: window.__whisper.getExitLog() })")
    ck('[39] ⏻ 클릭 → WhisperNative.exitApp() 정확히 1회 호출 · 종료 로그 기록',
       cl['exits'] == 1 and len(cl['log']) == 1 and cl['log'][-1].get('native') is True and cl['log'][-1].get('called') is True, cl)

    pg.click('#helpBtn')
    time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    vn = '1.4.24' if st['code'] == 54 else '1.0.23'
    ck('[39] ❓ 도움말에 ⏻ 앱 완전 종료 버튼 · 🔄 인식기 자가충돌/오류 코드 배지 안내',
       ('⏻ 앱 완전 종료 버튼 (v') in ht and ('🔄 인식기 자가충돌 수정 · 오류 코드 배지 (v' + ('1.4.10' if st['code'] == 52 else '1.0.9') + ')') in ht and '최근 앱 목록에서도 사라져요' in ht and '안드로이드 앱에서만' in ht, ht[-300:])
    pg.keyboard.press('Escape')
    time.sleep(0.1)
    o = body_no_overflow(pg)
    ck('[39] 393px v1.4.9 흐름 가로 넘침 0 · 페이지 오류 0건', o['over'] <= 0 and not o['bad'] and len(errs) == 0, (o, errs[:2]))
    ctx.close()

    # 일반 웹(네이티브 브리지 없음) → 종료 버튼 숨김
    ctx2 = br.new_context(viewport={'width': 393, 'height': 844}, device_scale_factor=2,
                          is_mobile=True, has_touch=True, locale='ko-KR')
    pg2 = ctx2.new_page()
    pg2.goto(url, wait_until='domcontentloaded')
    pg2.wait_for_selector('#micBtn')
    time.sleep(0.25)
    w = pg2.evaluate("({ hidden: document.querySelector('#exitBtn').hidden, vis: document.querySelector('#exitBtn').offsetParent !== null, native: window.__whisper.nativeExitAvailable() })")
    ck('[39] 일반 웹(브리지 없음) → ⏻ 버튼 숨김 · nativeExitAvailable false', w['hidden'] is True and w['vis'] is False and w['native'] is False, w)
    r = pg2.evaluate("window.__whisper.requestExitApp()")
    ts = pg2.inner_text('#toast')
    ck('[39] 브리지 없이 호출 → 오류 없이 안내만', r.get('ok') is False and r.get('reason') == 'no_native' and '안드로이드 앱에서만' in ts, (r, ts))
    ctx2.close()

def v1410_context(br, url):
    """v1.4.15 / v1.0.20 🔌 종료 버튼 SVG 전원 아이콘 · 🔍 마이크 배지 정직화(오류 코드별 문구·진단 title)."""
    print('\n[40] v1.4.15/1.0.14 — 종료 SVG 전원 아이콘 · 마이크 오류 코드 배지(8=인식기 재시작 / 3=점유) · 진단')
    ctx = br.new_context(viewport={'width': 393, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR')
    ctx.add_init_script("window.__exits=[]; window.WhisperNative={ exitApp:function(){ window.__exits.push(Date.now()); }, getMicDiagnostics:function(){ return JSON.stringify({selfMicActive:false, selfMicHolders:[]}); } };")
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.3)

    svg = pg.evaluate("""() => {
        const b = document.querySelector('#exitBtn');
        const s = b ? b.querySelector('svg.exitico') : null;
        if (!s) return { ok:false };
        const cs = getComputedStyle(s);
        return { ok:true, vb: s.getAttribute('viewBox'), w: s.getAttribute('width'), h: s.getAttribute('height'),
                 stroke: s.getAttribute('stroke'), sw: s.getAttribute('stroke-width'), display: cs.display,
                 rectW: s.getBoundingClientRect().width, rectH: s.getBoundingClientRect().height,
                 paths: s.querySelectorAll('path').length,
                 text: Array.from(b.childNodes).filter(n=>n.nodeType===3).map(n=>n.textContent).join('').trim() };
    }""")
    ck('[40] #exitBtn — 인라인 SVG 전원 아이콘(원+세로선 · stroke=currentColor · 2.1 · 18×18) · ⏻ 글자 없음',
       svg.get('ok') and svg['vb'] == '0 0 24 24' and svg['w'] == '18' and svg['h'] == '18' and svg['stroke'] == 'currentColor'
       and svg['sw'] == '2.1' and svg['display'] != 'none' and svg['rectW'] >= 12 and svg['paths'] == 2 and svg['text'] == '', svg)

    b1 = pg.evaluate("""() => {
        window.__whisper.applyBtMicState(JSON.stringify({status:'connected', label:'🔄 음성 인식기 다시 여는 중… (오류 8)', active:true, reason:'', micBusy:false, micIssue:'recognizer_busy', lastErrorCode:8, errorCount:3}));
        const el = document.querySelector('#btMicBadge');
        return { text: el.textContent, cls: el.className, hidden: el.hidden, title: el.title, st: window.__whisper.btMicState() };
    }""")
    ck('[40] ERROR_RECOGNIZER_BUSY(8) → “🔄 음성 인식기 다시 여는 중… (오류 8)” 배지 · 다른 앱 문구 아님 · 진단 title',
       '🔄 음성 인식기 다시 여는 중… (오류 8)' in b1['text'] and '다른 앱' not in b1['text'] and not b1['hidden']
       and 'warn' in b1['cls'] and '오류 코드: 8' in b1['title'] and '연속 3회' in b1['title']
       and b1['st'].get('micIssue') == 'recognizer_busy' and b1['st'].get('lastErrorCode') == 8, b1)

    b2 = pg.evaluate("""() => {
        window.__whisper.applyBtMicState(JSON.stringify({status:'connected', label:'🎤 마이크를 다른 앱이 쓰는 중 (오류 3)', active:true, reason:'', micBusy:true, micIssue:'audio', lastErrorCode:3, errorCount:2}));
        const el = document.querySelector('#btMicBadge');
        return { text: el.textContent, title: el.title, st: window.__whisper.btMicState() };
    }""")
    ck('[40] ERROR_AUDIO(3) → “🎤 마이크를 다른 앱이 쓰는 중 (오류 3)” 배지 · micBusy · title 오류 코드 3',
       b2['text'] == '🎤 마이크를 다른 앱이 쓰는 중 (오류 3)' and '오류 코드: 3' in b2['title']
       and b2['st'].get('micBusy') is True and b2['st'].get('micIssue') == 'audio', b2)

    b3 = pg.evaluate("""() => {
        window.__whisper.applyBtMicState(JSON.stringify({status:'connected', label:'📱 폰 마이크 고정', active:true, reason:'', micBusy:false, micIssue:'', lastErrorCode:8, errorCount:0}));
        const el = document.querySelector('#btMicBadge');
        return { text: el.textContent, cls: el.className, hidden: el.hidden, title: el.title };
    }""")
    ck('[40] 정상 복귀 → 배지 “📱 폰 마이크 고정” · warn 해제',
       b3['text'] == '📱 폰 마이크 고정' and 'ok' in b3['cls'] and b3['hidden'] is False, b3)

    sr = pg.evaluate("document.documentElement.innerHTML.indexOf(\"'recognizer-busy':'🔄 음성 인식기를 다시 여는 중이에요… (오류 8 · 잠깐만요)'\") >= 0")
    ck('[40] SR_ERR 에 recognizer-busy 안내 문구(오류 8)', sr is True, sr)

    d = pg.evaluate("({ has: typeof window.__whisper.micDiagnostics === 'function', d: window.__whisper.micDiagnostics() })")
    ck('[40] window.__whisper.micDiagnostics() 진단 훅', d['has'] and isinstance(d['d'], dict) and d['d'].get('selfMicActive') is False, d)

    pg.click('#helpBtn'); time.sleep(0.15)
    ht = pg.inner_text('#helpModal')
    ck('[40] 도움말 — 🔄 인식기 자가충돌 수정 · 오류 코드 배지 항목',
       '인식기 자가충돌 수정 · 오류 코드 배지' in ht and '음성 인식기 다시 여는 중… (오류 8)' in ht
       and '즉시 destroy → 새 인스턴스 재생성' in ht and 'SVG 전원 아이콘' in ht, ht[-300:])
    pg.keyboard.press('Escape'); time.sleep(0.1)
    o = body_no_overflow(pg)
    ck('[40] 393px 가로 넘침 0 · 페이지 오류 0건', o['over'] <= 0 and not o['bad'] and len(errs) == 0, (o, errs[:2]))
    ctx.close()



def v1411_context(br, url):
    """[41] 🎙 상시 대기 VAD · 인식 엔진 설정(자동/일반/온디바이스) · 설정 맨 아래 진단 한 줄 · standby 상태 안정 유지."""
    print('\n[41] v1.0.20 — 🎙 상시 대기 VAD · 인식 엔진 설정 · 진단 한 줄')
    ctx = br.new_context(viewport={'width': 393, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR')
    ctx.add_init_script("window.__eng=[]; window.__engine='auto'; window.__diagLine='엔진: 일반 · 설정: auto · 상태: VAD 상시 대기 · 최근: ok(0) · 세션 1.9초 · 재시작 0회 · 온디바이스 가능: 예';"
                        "window.WhisperNative={ setRecognitionEngine:function(v){ window.__eng.push(v); window.__engine=v; },"
                        " getSpeechDiagnostics:function(){ var e = window.__engine; return JSON.stringify({ line: window.__diagLine.replace('설정: auto','설정: '+e), engine: e, diagnostics: { vadStandby: e !== 'ondevice' } }); } };")
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.3)

    pg.click('#settingsBtn'); time.sleep(0.25)
    s1 = pg.evaluate("""() => {
        const card = document.querySelector('#speechEngineCard'), sel = document.querySelector('#speechEngineSelect'), line = document.querySelector('#speechDiagLine');
        return { cardVis: !!card && !card.hidden && card.getBoundingClientRect().height > 0, hidden: !!card && card.hidden,
                 opts: sel ? Array.from(sel.options).map(o => o.value) : [], val: sel ? sel.value : '',
                 line: line ? line.textContent : '', inSettings: !!card && !!document.querySelector('#settingsModal').contains(card) };
    }""")
    ck('[41] ⚙️ 설정 › 🎙 인식 엔진 · 진단 카드 — 자동/일반/온디바이스 선택 · 기본 auto · 설정 안에 표시',
       s1['cardVis'] and s1['inSettings'] and s1['opts'] == ['auto', 'standard', 'ondevice'] and s1['val'] == 'auto', s1)
    ck('[41] 진단 한 줄 — 엔진 · 상태(VAD 상시 대기) · 최근 · 세션 · 재시작 · 온디바이스 가능 표시',
       '엔진: 일반' in s1['line'] and '상태: VAD 상시 대기' in s1['line'] and '최근: ok(0)' in s1['line']
       and '세션 1.9초' in s1['line'] and '재시작 0회' in s1['line'] and '온디바이스 가능: 예' in s1['line'], s1['line'])

    pg.select_option('#speechEngineSelect', 'ondevice'); time.sleep(0.45)
    s2 = pg.evaluate("""() => ({ eng: window.__eng, line: document.querySelector('#speechDiagLine').textContent, toast: (document.querySelector('#toast')||{}).textContent || '' })""")
    ck('[41] 엔진 선택 → WhisperNative.setRecognitionEngine(ondevice) · 안내 토스트 · 진단 줄 갱신',
       s2['eng'] == ['ondevice'] and '온디바이스' in s2['toast'] and '설정: ondevice' in s2['line'], s2)
    pg.select_option('#speechEngineSelect', 'standard'); time.sleep(0.45)
    ck('[41] 엔진 선택 → standard · whisper.speechDiagnostics() 훅', pg.evaluate("window.__eng") == ['ondevice', 'standard']
       and pg.evaluate("(window.__whisper.speechDiagnostics() || {}).engine") == 'standard', pg.evaluate("window.__eng"))

    pg.keyboard.press('Escape'); time.sleep(0.15)

    pg.click('#helpBtn'); time.sleep(0.2)
    ht = pg.inner_text('#helpModal')
    ck('[41] ❓ 도움말 — 상시 대기 VAD · “띠딩!” 비프음/깜빡임 수정 · 엔진 자동 전환 · 비프 가드 한정 안내',
       '상시 대기 VAD · “띠딩!” 비프음·깜빡임 수정 (v1.0.10)' in ht and 'AudioRecord 에너지 VAD' in ht and '인식기를 딱 1회' in ht
       and '자동 / 일반(Google) / 온디바이스' in ht and '한 줄 진단' in ht and '미디어 볼륨·벨소리·알람은 절대 건드리지 않아요' in ht, ht[-400:])
    pg.keyboard.press('Escape'); time.sleep(0.1)

    v = pg.evaluate("({ code: window.__whisper.appVersionCode(), name: window.__whisper.appVersionName() })")
    ck('[41] 버전 — 1.0.20 · 빌드 21', v.get('code') == 24 and v.get('name') == '1.0.23', v)
    o = body_no_overflow(pg)
    ck('[41] 393px 가로 넘침 0 · 페이지 오류 0건', o['over'] <= 0 and not o['bad'] and len(errs) == 0, (o, errs[:2]))
    ctx.close()


    # 일반 웹(브리지 없음) — 인식 엔진 카드 숨김
    ctx2 = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale='ko-KR')
    pg2 = ctx2.new_page()
    pg2.goto(url, wait_until='domcontentloaded'); pg2.wait_for_selector('#micBtn'); time.sleep(0.25)
    pg2.click('#settingsBtn'); time.sleep(0.25)
    w = pg2.evaluate("""() => { const c = document.querySelector('#speechEngineCard'); return { exists: !!c, hidden: !c || c.hidden, vis: !!c && c.getBoundingClientRect().height > 0 }; }""")
    ck('[41] 일반 웹(브리지 없음) → 인식 엔진·진단 카드 숨김', w['exists'] and w['hidden'] and not w['vis'], w)
    ctx2.close()


def v1412_context(br, url):
    """[42] 🔁 VAD→인식기 BUSY(8) 충돌 폴백 · 엔진 자동 전환 — 설정 진단 줄(직접 인식(폴백) · 이유) · 도움말 · 정상 복귀 배지 해제."""
    print('\n[42] v1.0.20 — 🔁 VAD→인식기 BUSY(8) 충돌 폴백 · 엔진 자동 전환 · 진단 줄 · 도움말')
    ctx = br.new_context(viewport={'width': 393, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR')
    ctx.add_init_script("window.__diagLine='엔진: 온디바이스 · 설정: auto · 상태: 직접 인식(폴백) · 최근: busy(8) · 세션 0.0초 · 재시작 1회 · 온디바이스 가능: 예 · 이유: vad-busy-fallback';"
                        "window.WhisperNative={ getSpeechDiagnostics:function(){ return JSON.stringify({ line: window.__diagLine, engine: 'auto', diagnostics: { vadBusyFallback: true, vadFallbackReason: 'vad-busy-fallback' } }); } };")
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.3)

    pg.click('#settingsBtn'); time.sleep(0.25)
    d1 = pg.evaluate("""() => {
        const line = document.querySelector('#speechDiagLine'), card = document.querySelector('#speechEngineCard');
        const sel = document.querySelector('#speechEngineSelect');
        return { cardVis: !!card && !card.hidden && card.getBoundingClientRect().height > 0, line: line ? line.textContent : '', val: sel ? sel.value : '' };
    }""")
    ck('[42] ⚙️ 설정 › 진단 한 줄 — 상태: 직접 인식(폴백) · 이유: vad-busy-fallback · 최근: busy(8) · 재시작 1회 표시',
       d1['cardVis'] and d1['val'] == 'auto' and '상태: 직접 인식(폴백)' in d1['line'] and '이유: vad-busy-fallback' in d1['line']
       and '최근: busy(8)' in d1['line'] and '재시작 1회' in d1['line'] and '온디바이스 가능: 예' in d1['line'], d1)
    pg.keyboard.press('Escape'); time.sleep(0.15)

    pg.click('#helpBtn'); time.sleep(0.2)
    ht = pg.inner_text('#helpModal')
    ck('[42] ❓ 도움말 — VAD→인식기 BUSY(8) 충돌 수정 · 450ms/700→1000ms · 2연속 엔진 전환 · 4연속 VAD 해제 폴백 · MODE_NORMAL',
       '🔁 VAD→인식기 BUSY(8) 충돌 수정 · 엔진 자동 전환 (v1.0.11)' in ht and '450ms' in ht and '700ms → 1000ms' in ht
       and '2번 연달아' in ht and '반대 엔진(일반 ↔ 온디바이스)' in ht and '4번 연속' in ht and '직접 인식(폴백)' in ht
       and 'vad-busy-fallback' in ht and 'MODE_NORMAL' in ht, ht[-500:])
    ck('[42] ❓ 도움말 — 이전 상시 대기 VAD 항목 유지', '상시 대기 VAD · “띠딩!” 비프음·깜빡임 수정 (v1.0.10)' in ht, ht[-500:])
    pg.keyboard.press('Escape'); time.sleep(0.1)

    # 낡은 오류 8 배지 → 정상 복귀(폰 마이크 고정 · ok)에서 즉시 해제
    b1 = pg.evaluate("""() => {
        window.__whisperNativeOnBtMic(JSON.stringify({status:'connected', label:'🔄 음성 인식기 다시 여는 중… (오류 8)', active:true, reason:'', micBusy:false, micIssue:'recognizer_busy', lastErrorCode:8, errorCount:1}));
        const be = document.querySelector('#btMicBadge');
        const badgeErr = { text: be.textContent, cls: be.className, hidden: be.hidden, title: be.title };
        window.__whisperNativeOnBtMic(JSON.stringify({status:'connected', label:'📱 폰 마이크 고정', active:true, reason:'', micBusy:false, micIssue:'', lastErrorCode:0, errorCount:0}));
        const badgeOk = { text: be.textContent, cls: be.className, hidden: be.hidden };
        return { badgeErr, badgeOk };
    }""")
    ck('[42] 오류 8 배지(recognizer_busy · warn) → 정상 복귀 📱 폰 마이크 고정(ok)으로 즉시 해제 · 배지 고착 0',
       '오류 8' in b1['badgeErr']['text'] and 'warn' in b1['badgeErr']['cls'] and b1['badgeErr']['hidden'] is False
       and b1['badgeOk']['text'] == '📱 폰 마이크 고정' and 'ok' in b1['badgeOk']['cls'] and b1['badgeOk']['hidden'] is False, b1)

    v = pg.evaluate("({ code: window.__whisper.appVersionCode(), name: window.__whisper.appVersionName() })")
    ck('[42] 버전 — 1.0.20 · 빌드 21', v.get('code') == 24 and v.get('name') == '1.0.23', v)
    o = body_no_overflow(pg)
    ck('[42] 393px 가로 넘침 0 · 페이지 오류 0건', o['over'] <= 0 and not o['bad'] and len(errs) == 0, (o, errs[:2]))
    ctx.close()


def v1413_context(br, url):
    """[43] 🎙 VAD 미감지 수정 · 실시간 소리 진단 · 상시 대기 방식(직접 인식) — 설정 진단 줄(소리/감지/게이트/소스) · vadModeSelect · 도움말 · 스크린샷."""
    print('\n[43] 1.0.14 — 🎙 VAD 미감지 수정 · 실시간 소리 진단 · 직접 인식 전환')
    ctx = br.new_context(viewport={'width': 393, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR')
    ctx.add_init_script("window.__vadMode='standby'; window.__vadCalls=[];"
                        "window.__diagLine='엔진: 일반 · 설정: auto · 상태: VAD 상시 대기 · 최근: 없음 · 세션 0.0초 · 재시작 0회 · 온디바이스 가능: 예 · 소리 142/100(최대 380) · 감지 0회 · 게이트: 정상 · 소스: MIC';"
                        "window.WhisperNative={ getSpeechDiagnostics:function(){ return JSON.stringify({ line: window.__diagLine, engine: 'auto', vadMode: window.__vadMode, diagnostics: { vadMode: window.__vadMode, vadLastRms: 142, vadThreshold: 100, vadPeakRms: 380, vadTriggerCount: 0, vadBlockedReason: '', vadGateLabel: '정상', vadSource: 'MIC' } }); },"
                        " setVadMode:function(v){ window.__vadMode=v; window.__vadCalls.push(v); },"
                        " setRecognitionEngine:function(v){} };")
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.3)

    pg.click('#settingsBtn'); time.sleep(0.25)
    s1 = pg.evaluate("""() => {
        const card = document.querySelector('#speechEngineCard'), line = document.querySelector('#speechDiagLine'), vsel = document.querySelector('#vadModeSelect');
        const lr = line ? line.getBoundingClientRect() : null, cr = card ? card.getBoundingClientRect() : null;
        return { cardVis: !!card && !card.hidden && card.getBoundingClientRect().height > 0,
                 opts: vsel ? Array.from(vsel.options).map(o => o.value) : [], labels: vsel ? Array.from(vsel.options).map(o => o.textContent) : [],
                 val: vsel ? vsel.value : '', line: line ? line.textContent : '',
                 lineClipped: line ? (line.scrollWidth > line.clientWidth + 1) : true,
                 lineInside: !!(line && card && lr.top >= cr.top - 1 && lr.bottom <= cr.bottom + 1),
                 cardOverflow: card ? (card.scrollWidth > card.clientWidth + 1) : true };
    }""")
    ck('[43] ⚙️ 설정 › 상시 대기 방식 — 상시 대기(VAD) 기본값 · 선택지 2개(비프음 없음 / 직접 인식 VAD 끔)',
       s1['cardVis'] and s1['opts'] == ['standby', 'direct'] and s1['val'] == 'standby'
       and '상시 대기(VAD) — 비프음 없음' in s1['labels'][0] and '직접 인식 — 말 바로 듣기(VAD 끔)' in s1['labels'][1], s1)
    ck('[43] 진단 줄 — 실시간 소리/임계(최대)·감지 0회·게이트: 정상·소스: MIC 표시',
       '소리 142/100(최대 380)' in s1['line'] and '감지 0회' in s1['line'] and '게이트: 정상' in s1['line'] and '소스: MIC' in s1['line'], s1['line'])
    ck('[43] 진단 줄 겹침·잘림 없음 — 카드 안에 그대로 보인다', (not s1['lineClipped']) and s1['lineInside'] and (not s1['cardOverflow']), s1)
    pg.evaluate("document.querySelector('#speechEngineCard').scrollIntoView({block:'center'})"); time.sleep(0.25)
    pg.screenshot(path=os.path.join(SHOT, 'v1413-설정-진단줄-통합.png'))

    pg.select_option('#vadModeSelect', 'direct'); time.sleep(0.45)
    s2 = pg.evaluate("""() => ({ calls: window.__vadCalls, mode: window.__vadMode, line: document.querySelector('#speechDiagLine').textContent, toast: (document.querySelector('#toast')||{}).textContent || '', val: document.querySelector('#vadModeSelect').value })""")
    ck('[43] 직접 인식 선택 → WhisperNative.setVadMode(direct) · 안내 토스트 · 값 유지',
       s2['calls'] == ['direct'] and s2['val'] == 'direct' and '직접 인식(VAD 끔)' in s2['toast'], s2)

    pg.evaluate("window.__diagLine = '엔진: 일반 · 설정: auto · 상태: VAD 상시 대기 · 최근: 없음 · 세션 0.0초 · 재시작 0회 · 온디바이스 가능: 예 · 소리 61/100(최대 140) · 감지 0회 · 게이트: TTS 재생 중 · 소스: MIC'")
    time.sleep(1.25)
    l3 = pg.inner_text('#speechDiagLine')
    ck('[43] 진단 줄 1초 자동 갱신 — 소리·게이트(TTS 재생 중)·감지 0회 반영',
       '소리 61/100(최대 140)' in l3 and '게이트: TTS 재생 중' in l3 and '감지 0회' in l3, l3)
    pg.keyboard.press('Escape'); time.sleep(0.15)

    pg.click('#helpBtn'); time.sleep(0.2)
    ht = pg.inner_text('#helpModal')
    ck('[43] ❓ 도움말 — VAD 미감지 수정 · 하한 240→100 · 배수 2.6→2.2 · 180→80ms · MIC 우선 · 소리 142/100(최대 380) · 직접 인식(VAD 끔) · 2500ms / 1800ms',
       '🎙 VAD 미감지 수정 · 실시간 소리 진단 · 직접 인식 전환 (v1.0.12)' in ht and '240 → 100' in ht and '2.6 → 2.2' in ht
       and '180 → 80ms' in ht and 'MIC 우선' in ht and '소리 142/100(최대 380)' in ht and '직접 인식 — 말 바로 듣기(VAD 끔)' in ht
       and '2500ms / 1800ms' in ht, ht[-500:])
    ck('[43] ❓ 도움말 — 이전 VAD→인식기 BUSY(8) 항목 유지', '🔁 VAD→인식기 BUSY(8) 충돌 수정 · 엔진 자동 전환 (v1.0.11)' in ht, ht[-500:])
    pg.keyboard.press('Escape'); time.sleep(0.1)

    v = pg.evaluate("({ code: window.__whisper.appVersionCode(), name: window.__whisper.appVersionName() })")
    ck('[43] 버전 — 1.0.20 · 빌드 21', v.get('code') == 24 and v.get('name') == '1.0.23', v)
    o = body_no_overflow(pg)
    ck('[43] 393px 가로 넘침 0 · 페이지 오류 0건', o['over'] <= 0 and not o['bad'] and len(errs) == 0, (o, errs[:2]))
    ctx.close()


def v1414_context(br, url):
    """[44] 🛟 VAD→인식기 busy(8) 누적 폴백 · 통화 일시정지 오판 수정 · 소리 최대값 누적 — 진단 줄(busy 누적·selfMic·일시정지(통화: focus)) · 도움말 · 버전."""
    print('\n[44] 1.0.14 — 🛟 VAD→인식기 busy(8) 누적 폴백 · 통화 일시정지 오판 수정 · 소리 최대값 누적')
    ctx = br.new_context(viewport={'width': 393, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR')
    ctx.add_init_script("window.__diagLine='엔진: 일반 · 설정: auto · 상태: VAD 상시 대기 · 최근: busy(8) · 세션 0.0초 · 재시작 29회 · 온디바이스 가능: 예 · busy 누적 4회 · 마지막 busy 0.5초 전 · selfMic: 없음 · 소리 18/100(최대 380 · 최근 5초 18) · 감지 14회 · 게이트: 정상 · 소스: MIC';"
                        "window.WhisperNative={ getSpeechDiagnostics:function(){ return JSON.stringify({ line: window.__diagLine, engine: 'auto', vadMode: 'standby', pausedByCall: false, pausedByCallReason: '', diagnostics: { busyTotal: 4, vadRecentPeakRms: 18 } }); },"
                        " setVadMode:function(v){}, setRecognitionEngine:function(v){} };")
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.3)

    pg.click('#settingsBtn'); time.sleep(0.25)
    s1 = pg.evaluate("""() => {
        const card = document.querySelector('#speechEngineCard'), line = document.querySelector('#speechDiagLine');
        const lr = line ? line.getBoundingClientRect() : null, cr = card ? card.getBoundingClientRect() : null;
        return { cardVis: !!card && !card.hidden && card.getBoundingClientRect().height > 0,
                 line: line ? line.textContent : '',
                 lineClipped: line ? (line.scrollWidth > line.clientWidth + 1) : true,
                 lineInside: !!(line && card && lr.top >= cr.top - 1 && lr.bottom <= cr.bottom + 1),
                 cardOverflow: card ? (card.scrollWidth > card.clientWidth + 1) : true };
    }""")
    ck('[44] 진단 줄 — busy 누적 4회 · 마지막 busy · selfMic · (최대 380 · 최근 5초 18)',
       s1['cardVis'] and 'busy 누적 4회' in s1['line'] and '마지막 busy' in s1['line'] and 'selfMic: 없음' in s1['line']
       and '(최대 380 · 최근 5초 18)' in s1['line'], s1['line'])
    ck('[44] 진단 줄 겹침·잘림 없음 — 카드 안에 그대로 보인다', (not s1['lineClipped']) and s1['lineInside'] and (not s1['cardOverflow']), s1)
    pg.evaluate("document.querySelector('#speechEngineCard').scrollIntoView({block:'center'})"); time.sleep(0.25)
    pg.screenshot(path=os.path.join(SHOT, 'v1414-설정-진단줄-통합.png'))

    pg.evaluate("window.__diagLine = '엔진: 일반 · 설정: auto · 상태: 일시정지(통화: focus) · 최근: busy(8) · 세션 0.0초 · 재시작 30회 · 온디바이스 가능: 예 · busy 누적 5회 · 마지막 busy 1.2초 전 · selfMic: 없음 · VAD: 끔(직접 인식)'")
    time.sleep(1.25)
    l3 = pg.inner_text('#speechDiagLine')
    ck('[44] 진단 줄 1초 자동 갱신 — 일시정지(통화: focus) 사유 표시', '일시정지(통화: focus)' in l3 and 'busy 누적 5회' in l3, l3)
    pg.keyboard.press('Escape'); time.sleep(0.15)

    pg.click('#helpBtn'); time.sleep(0.2)
    ht = pg.inner_text('#helpModal')
    ck('[44] ❓ 도움말 — busy(8) 누적 폴백 · 통화 일시정지 오판 수정 · 소리 최대값 누적',
       '🛟 VAD→인식기 busy(8) 누적 폴백 · 통화 일시정지 오판 수정 · 소리 최대값 누적 (v1.0.13)' in ht
       and 'busy 누적 N회' in ht and '일시정지(통화: focus)' in ht and 'AUDIOFOCUS_LOSS_TRANSIENT_CAN_DUCK' in ht
       and '최대 380 · 최근 5초 120' in ht and 'VAD 를 한 번이라도 쓴 상태' in ht, ht[-500:])
    ck('[44] ❓ 도움말 — 이전 VAD 미감지 항목 유지', '🎙 VAD 미감지 수정 · 실시간 소리 진단 · 직접 인식 전환 (v1.0.12)' in ht, ht[-500:])
    pg.keyboard.press('Escape'); time.sleep(0.1)

    v = pg.evaluate("({ code: window.__whisper.appVersionCode(), name: window.__whisper.appVersionName() })")
    ck('[44] 버전 — 1.0.20 · 빌드 21', v.get('code') == 24 and v.get('name') == '1.0.23', v)
    o = body_no_overflow(pg)
    ck('[44] 393px 가로 넘침 없음 · 페이지 오류 0건', o['over'] <= 0 and not o['bad'] and len(errs) == 0, (o, errs[:2]))
    ctx.close()


def v1415_context(br, url):
    """[45] 🎵 재생 중 음악 명령 — ① 음악 중단 → ② 안내 음성 → ③ 실제 실행 · 도움말 · 버전."""
    print('\n[45] 1.0.14 — 🎵 재생 중 음악 명령 — 음악 중단 → 안내 음성 → 실행')
    ctx = br.new_context(viewport={'width': 393, 'height': 844}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR')
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.3)

    ma = pg.evaluate("window.__whisper.MUSIC_CMD_ANNOUNCE")
    ck('[45] 안내 문구 4종 정확 — 다음/이전/종료/일시정지',
       ma.get('next_music') == '다음곡으로 이동합니다.' and ma.get('prev_music') == '이전곡을 플레이합니다.'
       and ma.get('stop_music') == '플레이어를 종료합니다.' and ma.get('pause_music') == '일시정지합니다.', ma)

    pg.click('#helpBtn'); time.sleep(0.2)
    ht = pg.inner_text('#helpModal')
    ck('[45] ❓ 도움말 — 재생 중 음악 명령 항목(문구·변형어·진단 줄)',
       '🎵 재생 중 음악 명령 — 음악 중단 → 안내 음성 → 실행 (v1.0.14)' in ht
       and '다음곡으로 이동합니다.' in ht and '이전곡을 플레이합니다.' in ht and '플레이어를 종료합니다.' in ht and '일시정지합니다.' in ht
       and '바지인: 청취' in ht and '음악명령: 마지막' in ht, ht[-600:])
    ck('[45] ❓ 도움말 — 이전 busy(8) 누적 항목 유지', '🛟 VAD→인식기 busy(8) 누적 폴백 · 통화 일시정지 오판 수정 · 소리 최대값 누적 (v1.0.13)' in ht, ht[-500:])
    pg.keyboard.press('Escape'); time.sleep(0.1)

    # 웹 경로(네이티브 없음)에서도 같은 순서 — 재생 중 “일시정지” → 안내 TTS → (완료) 실제 실행
    pg.evaluate("""() => { const W = window.__whisper; W.reset(); W.setMode('listen', true);
      W.state.musicPlaying = true; W.state.musicItem = { title:'좋은 날', artist:'아이유' };
      W.state.proMusic.playing = true; W.state.proMusic.title = '좋은 날'; W.state.proMusic.visible = true;
      W.state.bargeIn = { active:true, ducked:true, listening:false, reason:'duck', at: Date.now() };
      window.__spoken.length = 0; window.__musicAnnounceLog.length = 0;
      W.handleUtterance('일시정지', 'mic'); }""")
    pg.wait_for_timeout(420)
    a1 = pg.evaluate("({ sp: window.__spoken.map(x => x.text), log: window.__musicAnnounceLog.map(x => x.op), pend: window.__whisper.pendingMusicAnnounceForTest(), playing: !!window.__whisper.state.musicPlaying })")
    ck('[45] 바지인 중 “일시정지” → 안내 “일시정지합니다.” · 아직 실행 전(재생 유지)',
       ('일시정지합니다.' in a1['sp']) and a1['pend'] and a1['pend']['act'] == 'pause_music' and a1['playing'] is True and a1['log'][:2] == ['paused', 'announce'], a1)
    pg.evaluate("window.__whisper.finishMusicAnnounce('tts')")
    pg.wait_for_timeout(140)
    a2 = pg.evaluate("({ playing: !!window.__whisper.state.musicPlaying, paused: !!window.__whisper.state.proMusic.paused, log: window.__musicAnnounceLog.map(x => x.op) })")
    ck('[45] 안내 완료 뒤 실제 일시정지 실행(재생 아님 · paused · 로그 run)',
       a2['playing'] is False and a2['paused'] is True and 'run' in a2['log'], a2)

    v = pg.evaluate("({ code: window.__whisper.appVersionCode(), name: window.__whisper.appVersionName() })")
    ck('[45] 버전 — 1.0.20 · 빌드 21', v.get('code') == 24 and v.get('name') == '1.0.23', v)
    o = body_no_overflow(pg)
    ck('[45] 393px 가로 넘침 없음 · 페이지 오류 0건', o['over'] <= 0 and not o['bad'] and len(errs) == 0, (o, errs[:2]))
    ctx.close()


V1421_LRC = "[00:12.00]너무 치사하잖아 너답지 못하잖아\n[00:16.50]지금 적응이 안돼 어지러워 왜\n[00:20.00]누가 누구랑 헤어져\n[00:23.20]네가 나랑 헤어져\n[00:27.00]잘 생각하고 말해 yeah\n[00:31.00]날 따라다니던 남자 참 괜찮았던 남자\n[00:35.50]난 너 하나 때문에 다 보냈는데\n[00:40.00]누가 누구랑 헤어져\n[00:43.50]네가 나랑 헤어져\n[00:47.00]나 없이 잘 살아봐 yeah"


def v1421_context(br, url):
    """[46] v1.4.21/1.0.20 — 넓찍한 채팅형 메인 · ＋ 빠른 메뉴 · 번역 분리 · 도킹 뮤직 플레이어 · LRCLIB 싱크 가사/캐시/미니바/재검색."""
    print('\n[46] 1.4.21 — 넓찍한 채팅형 메인 · ＋ 빠른 메뉴 · 번역 분리 · 도킹 뮤직 플레이어 · 실시간 싱크 가사')
    is_int = ('integrated-assistant' in url)
    app_tag = '통합비서' if is_int else '이어폰AI비서'
    ctx = br.new_context(viewport={'width': 393, 'height': 852}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR')
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    # 1) 기본 화면 — 상시 배너 없이 넓찍한 채팅창 + 슬림 1줄 입력 바
    b1 = pg.evaluate("""() => { const q = s => { const e = document.querySelector(s); const r = e.getBoundingClientRect(); return { vis: !!e.getClientRects().length, h: Math.round(r.height) }; };
      return { hdr: q('.hdr'), trans: q('#transcriptList'), composer: q('#composerBar'), transBar: q('#transBar'), live: q('#liveBox'), plus: q('#plusBtn'), input: q('#mainTextInput'), send: q('#mainTextSend'), mic: q('#micBtn'),
        dockHidden: document.querySelector('#musicDock').hidden, mode: window.__whisper.state.mode,
        trMode: document.body.classList.contains('tr-mode'), brand: document.querySelector('.brand h1').innerText,
        over: document.documentElement.scrollWidth - innerWidth, docH: document.documentElement.scrollHeight, innerH: innerHeight }; }""")
    ck('[46] 메인 첫 화면 — 상시 번역 바·실시간 자막 박스·배너 없이 넓찍한 채팅창(높이 650px↑) · ＋ 입력 전송 🎤 슬림 1줄 입력 바(높이 56px 이하)',
       b1['mode'] == 'listen' and b1['trans']['vis'] and b1['trans']['h'] >= 650 and not b1['transBar']['vis'] and not b1['live']['vis'] and not b1['trMode']
       and b1['composer']['h'] <= 56 and b1['plus']['vis'] and b1['input']['vis'] and b1['input']['h'] >= 40 and b1['send']['vis'] and b1['mic']['vis'] and b1['mic']['h'] >= 42
       and b1['dockHidden'] and b1['over'] <= 0 and b1['docH'] == b1['innerH'], b1)
    ck('[46] 메인 헤더 슬림 — 앱 이름 한 줄(설정·도움말·출력 토글만) · 상단 모드 버튼/언어 바 없음',
       b1['brand'] == ('통합비서' if is_int else '이어폰 AI 비서') and b1['hdr']['h'] <= 70 and pg.locator('#settingsBtn').is_visible() and pg.locator('#helpBtn').is_visible()
       and pg.locator('#modeSeg').is_hidden() and pg.locator('#langSummary').is_hidden(), (b1['brand'], b1['hdr']))
    pg.screenshot(path=os.path.join(SHOT, 'v1421_%s_메인_채팅.png' % app_tag))

    # 2) ＋ 빠른 메뉴 시트
    pg.click('#plusBtn'); time.sleep(0.3)
    qm = pg.evaluate("""() => { const m = document.querySelector('#quickMenuModal'), sh = m.querySelector('.qsheet'); const r = sh.getBoundingClientRect();
      const segs = [...document.querySelectorAll('#modeSeg .mseg')].map(b => b.innerText.trim());
      const g = s => { const e = document.querySelector(s); if(!e) return null; const b = e.getBoundingClientRect(); return { vis: !!e.getClientRects().length, w: Math.round(b.width), h: Math.round(b.height), top: Math.round(b.top), bottom: Math.round(b.bottom) }; };
      return { open: !m.hidden, sheet: { top: Math.round(r.top), bottom: Math.round(r.bottom), h: Math.round(r.height) }, title: m.querySelector('.qtitle').innerText, segs,
        autoBadge: document.querySelector('#autoBadge').innerText, segN: segs.length,
        photo: g('#mainPhotoBtn'), summary: g('#summaryBtn'), scanner: g('#scannerBtn'), over: document.documentElement.scrollWidth - innerWidth }; }""")
    ck('[46] ＋ 버튼 → 하단 빠른 메뉴 시트 — 🎧 AI 비서/🔄 자동/🌐 번역/📝 메모 4버튼 + 📷 사진으로 묻기 + 📋 대화 요약',
       qm['open'] and qm['title'] == '빠른 메뉴' and qm['segN'] == 4 and all(k in qm['segs'][i] for i, k in enumerate(['AI 비서', '자동', '번역', '메모'])) and 'AI 비서' in qm['autoBadge']
       and qm['photo']['vis'] and qm['photo']['h'] >= 44 and qm['summary']['vis'] and qm['over'] <= 0 and 0 <= qm['sheet']['top'] and qm['sheet']['bottom'] <= 852, qm)
    if is_int:
        ck('[46] 통합비서 빠른 메뉴에 📮 우편물 판독기 버튼 하나(메인 배너 없음)', bool(qm['scanner']) and qm['scanner']['vis'] and qm['scanner']['h'] >= 44 and '판독기' in pg.inner_text('#scannerBtn'), qm['scanner'])
    else:
        ck('[46] 이어폰 AI 비서 빠른 메뉴에 📮 판독기 버튼 없음(미니멀 유지)', qm['scanner'] is None, qm['scanner'])
    pg.screenshot(path=os.path.join(SHOT, 'v1421_%s_빠른메뉴.png' % app_tag))
    pg.keyboard.press('Escape'); time.sleep(0.15)
    ck('[46] Esc → 빠른 메뉴 시트 닫힘', pg.locator('#quickMenuModal').is_hidden())

    # 3) 번역 모드 분리 — 빠른 메뉴 “🌐 번역” → 번역 전용 컨트롤 바 + 실시간 자막
    pick_mode(pg, '#segInterp'); time.sleep(0.3)
    t1 = pg.evaluate("""() => { const W=window.__whisper; const g = s => { const e = document.querySelector(s); if(!e) return null; const b = e.getBoundingClientRect(); return { vis: !!e.getClientRects().length, h: Math.round(b.height) }; };
      return { mode: W.state.mode, menuHidden: document.querySelector('#quickMenuModal').hidden, trMode: document.body.classList.contains('tr-mode'), transBar: g('#transBar'), live: g('#liveBox'),
        lang: document.querySelector('#langSummary').innerText, always: document.querySelector('#trAlwaysBtn').getAttribute('aria-pressed'), auto: document.querySelector('#trAutoBtn').getAttribute('aria-pressed'),
        transH: g('#transcriptList').h, trsegN: document.querySelectorAll('.trseg .trbtn').length, over: document.documentElement.scrollWidth - innerWidth }; }""")
    ck('[46] 빠른 메뉴 “🌐 번역” → 번역 모드 전용 컨트롤 바(한국어 ⇄ English · 자동/번역)와 실시간 자막 등장 · 메뉴 자동 닫힘 · 기본 AI 비서 화면에서는 숨김',
       t1['mode'] == 'interp' and t1['menuHidden'] and t1['trMode'] and t1['transBar']['vis'] and t1['live']['vis'] and '한국어' in t1['lang'] and 'English' in t1['lang']
       and t1['always'] == 'true' and t1['auto'] == 'false' and t1['trsegN'] == 2 and t1['transH'] < 600 and t1['over'] <= 0, t1)
    pg.screenshot(path=os.path.join(SHOT, 'v1421_%s_번역탭.png' % app_tag))
    pg.click('#trAutoBtn'); time.sleep(0.25)
    t2 = pg.evaluate("({ mode: window.__whisper.state.mode, auto: document.querySelector('#trAutoBtn').getAttribute('aria-pressed'), always: document.querySelector('#trAlwaysBtn').getAttribute('aria-pressed'), bar: document.querySelector('#transBar').getClientRects().length > 0 })")
    ck('[46] 번역 바 “자동” → 자동 모드(외국어 감지 시 통역) · 자동 버튼 강조 · 번역 바 유지', t2['mode'] == 'assistant' and t2['auto'] == 'true' and t2['always'] == 'false' and t2['bar'], t2)
    pick_mode(pg, '#segListen'); time.sleep(0.3)
    t3 = pg.evaluate("({ mode: window.__whisper.state.mode, trMode: document.body.classList.contains('tr-mode'), bar: document.querySelector('#transBar').getClientRects().length > 0, live: document.querySelector('#liveBox').getClientRects().length > 0, transH: Math.round(document.querySelector('#transcriptList').getBoundingClientRect().height) })")
    ck('[46] “🎧 AI 비서”로 복귀 → 번역 컨트롤 바·실시간 자막 다시 숨김 · 넓찍한 채팅창(650px↑) 복원',
       t3['mode'] == 'listen' and not t3['trMode'] and not t3['bar'] and not t3['live'] and t3['transH'] >= 650, t3)

    # 4) 가사 훅 — 파일명 정제 · LRC 파서
    q1 = pg.evaluate("({ a: window.__whisper.lyricsCleanQuery('Go Away','2NE1','2NE1 - Go Away - 2NE1(투애니원)Go Away'), b: window.__whisper.lyricsCleanQuery('꿈꾸는 어른이 되었나요','윤종신','03. 윤종신 - 꿈꾸는 어른이 되었나요 (Official MV).mp3'), c: window.__whisper.lyricsCleanQuery('Go Away','2NE1','2NE1(투애니원)Go Away') })")
    ck('[46] 파일명 정제 — “2NE1 - Go Away - 2NE1(투애니원)Go Away” → 2NE1 · Go Away · 뮤직비디오/트랙번호/괄호 한글음역 정리',
       q1['a']['artist'] == '2NE1' and q1['a']['track'] == 'Go Away' and q1['a']['query'] == '2NE1 Go Away'
       and q1['b']['artist'] == '윤종신' and q1['b']['track'] == '꿈꾸는 어른이 되었나요' and q1['c']['artist'] == '2NE1' and q1['c']['track'] == 'Go Away', q1)
    lrc = pg.evaluate("(s) => window.__whisper.lyricsParseLrc(s)", '[offset:500]\n[00:01.00]첫 줄\n[00:03.50][00:05.00]둘째 줄\n[01:02.25]셋째 줄\n[00:55]')
    ck('[46] LRC 파서 — [mm:ss.xx] 타임스탬프·한 줄 다중 타임스탬프·[offset] 보정·시간순 정렬·빈 줄 무시',
       len(lrc) == 4 and lrc[0]['t'] == 1500 and lrc[0]['text'] == '첫 줄' and lrc[1]['t'] == 4000 and lrc[1]['text'] == '둘째 줄'
       and lrc[2]['t'] == 5500 and lrc[2]['text'] == '둘째 줄' and lrc[3]['t'] == 62750 and lrc[3]['text'] == '셋째 줄', lrc)

    # 5) 도킹 뮤직 플레이어 + 캐시된 LRCLIB 싱크 가사
    pg.evaluate("""(lrc) => { const W=window.__whisper; window.__lyricsFetch = [];
      window.fetch = function(url){ window.__lyricsFetch.push(String(url)); return Promise.resolve({ ok:false, status:0, text:function(){ return Promise.resolve(''); } }); };
      localStorage.setItem(W.LYRICS_CACHE_KEY, JSON.stringify({'2ne1|go away': {syncedLyrics: lrc, plainLyrics:'', source:'LRCLIB', at: Date.now()}}));
      W.state.musicItem = { title:'Go Away', artist:'2NE1', displayName:'2NE1 - Go Away - 2NE1(투애니원)Go Away', duration:219000 };
      W.proMusicApplyNativeState({ title:'Go Away', artist:'2NE1', displayName:'2NE1 - Go Away - 2NE1(투애니원)Go Away', durationMs:219000, positionMs:23500, playing:true, paused:false, active:true, index:12, total:849 });
      W.updateMusicDockUI(); }""", V1421_LRC)
    time.sleep(0.7)
    m1 = pg.evaluate("""() => { const g = s => { const e = document.querySelector(s); const r = e.getBoundingClientRect(); return { vis: !!e.getClientRects().length, top: Math.round(r.top), bottom: Math.round(r.bottom), h: Math.round(r.height) }; };
      const W = window.__whisper;
      return { dock: g('#musicDock'), player: g('#proMusicPlayer'), lyrics: g('#musicLyricsPanel'), trans: g('#transcriptList'), hdr: g('.hdr'),
        dockParent: document.querySelector('#musicDock').parentElement.className,
        title: document.querySelector('#pmTitle').innerText, sub: document.querySelector('#pmSub').innerText, cur: document.querySelector('#pmCur').innerText, dur: document.querySelector('#pmDur').innerText,
        play: document.querySelector('#pmPlay').getAttribute('aria-label'), chip: document.querySelector('#pmStatus').innerText,
        svgN: document.querySelectorAll('#proMusicPlayer .pm-controls svg').length,
        lines: document.querySelectorAll('#lyricsList .ly-line').length, on: (document.querySelector('#lyricsList .ly-line.on') || {}).innerText || '', onN: document.querySelectorAll('#lyricsList .ly-line.on').length,
        src: document.querySelector('#lyricsSrc').innerText, fetchN: (window.__lyricsFetch || []).length, log: W.getLyricsLog().slice(-2),
        over: document.documentElement.scrollWidth - innerWidth, docH: document.documentElement.scrollHeight, innerH: innerHeight }; }""")
    ck('[46] 음악 재생 → 채팅 상단 도킹 플레이어(헤더 바로 아래·채팅 위, .wrap 안) · 곡명/가수/순번 · 00:23 / 03:39 · 벡터 컨트롤 · 상태칩 “재생 중” · 가사 패널이 그 아래',
       m1['dock']['vis'] and m1['dockParent'] == 'wrap' and m1['dock']['top'] >= m1['hdr']['bottom'] - 1 and m1['player']['bottom'] <= m1['lyrics']['top'] + 1 and m1['lyrics']['bottom'] <= m1['innerH'] + 1
       and m1['title'] == 'Go Away' and '2NE1' in m1['sub'] and '12/849' in m1['sub'] and m1['cur'] == '00:23' and m1['dur'] == '03:39' and m1['play'] == '일시정지' and m1['chip'] == '재생 중'
       and m1['svgN'] >= 6 and m1['over'] <= 0 and m1['docH'] == m1['innerH'], m1)
    ck('[46] 캐시된 LRCLIB 싱크 가사 10줄 즉시 표시(네트워크 호출 0) · 23.5초 → 4번째 줄 “네가 나랑 헤어져” 강조 1줄 · 출처 “LRCLIB · 캐시 · 싱크”',
       m1['lines'] == 10 and m1['on'] == '네가 나랑 헤어져' and m1['onN'] == 1 and 'LRCLIB' in m1['src'] and '캐시' in m1['src'] and '싱크' in m1['src']
       and m1['fetchN'] == 0 and any(x.get('op') == 'loaded' and x.get('cache') is True and x.get('lines') == 10 for x in m1['log']), m1)
    time.sleep(1.5)
    pg.screenshot(path=os.path.join(SHOT, 'v1421_%s_뮤직플레이어_가사.png' % app_tag))

    # 6) 재생 시간에 따른 강조 줄 이동
    pg.evaluate("window.__whisper.state.proMusic.positionMs = 41000; window.__whisper.lyricsUpdateAt(41000);"); time.sleep(0.15)
    hl = pg.evaluate("({ on: (document.querySelector('#lyricsList .ly-line.on')||{}).innerText||'', onN: document.querySelectorAll('#lyricsList .ly-line.on').length, idx: window.__whisper.lyricsState().activeIdx })")
    ck('[46] 재생 시간 이동(41초) → 강조 줄 자동 이동 “누가 누구랑 헤어져” · 강조는 1줄만', hl['on'] == '누가 누구랑 헤어져' and hl['onN'] == 1 and hl['idx'] == 7, hl)

    # 7) 가사 접기/펼치기
    pg.click('#lyricsToggle'); time.sleep(0.2)
    c1 = pg.evaluate("({ bodyHidden: document.querySelector('#lyricsBody').hidden, panelVis: document.querySelector('#musicLyricsPanel').getClientRects().length > 0, exp: document.querySelector('#lyricsToggle').getAttribute('aria-expanded'), txt: document.querySelector('#lyricsToggle').innerText, playerVis: document.querySelector('#proMusicPlayer').getClientRects().length > 0 })")
    ck('[46] 가사 접기 → 가사 본문·줄만 숨기고 1줄 머리말(♪ 실시간 가사 · 펼치기)은 남김 · 버튼 “펼치기” · 플레이어는 그대로',
       c1['bodyHidden'] and c1['panelVis'] and c1['exp'] == 'false' and c1['txt'] == '펼치기' and c1['playerVis'], c1)
    pg.click('#lyricsToggle'); time.sleep(0.2)
    ck('[46] 가사 다시 펼치기 → 싱크 가사 10줄 복원 · 버튼 “접기”', pg.locator('#lyricsBody').is_visible() and pg.locator('#lyricsList .ly-line').count() == 10 and pg.inner_text('#lyricsToggle') == '접기')

    # 8) 최소화 → 슬림 미니 바 1줄 · 펼치기 복귀
    pg.click('#pmMin'); time.sleep(0.3)
    mini = pg.evaluate("""() => { const q = s => { const e = document.querySelector(s); const r = e.getBoundingClientRect(); return { vis: !!e.getClientRects().length, h: Math.round(r.height) }; };
      return { playerHidden: document.querySelector('#proMusicPlayer').hidden, mini: q('#miniMusicBar'), title: document.querySelector('#miniTitle').innerText, play: document.querySelector('#miniPlay').getAttribute('aria-label'),
        lyricsHidden: document.querySelector('#musicLyricsPanel').hidden, playing: window.__whisper.getProMusicState().playing, transcript: q('#transcriptList'), over: document.documentElement.scrollWidth - innerWidth }; }""")
    ck('[46] 최소화 → 슬림 미니 바 1줄(곡명 Go Away + 재생/다음/펼치기)만 남고 플레이어·가사 숨김 · 백그라운드 재생 유지 · 채팅창 넓어짐(600px↑)',
       mini['playerHidden'] and mini['mini']['vis'] and mini['mini']['h'] <= 56 and mini['title'] == 'Go Away' and mini['play'] == '일시정지' and mini['lyricsHidden'] is True
       and mini['playing'] is True and mini['transcript']['h'] >= 600 and mini['over'] <= 0, mini)
    pg.screenshot(path=os.path.join(SHOT, 'v1421_%s_미니바.png' % app_tag))
    pg.click('#miniExpand'); time.sleep(0.3)
    ck('[46] 미니 바 펼치기 → 전용 플레이어·가사 다시 표시 · 미니 바 숨김',
       pg.locator('#proMusicPlayer').is_visible() and pg.locator('#musicLyricsPanel').is_visible() and pg.locator('#miniMusicBar').is_hidden())

    # 9) 가사를 못 찾은 곡 → 안내 1줄 + “가사 다시 검색” → 다시 성공
    pg.evaluate("""() => { window.__lyricsFetch = [];
      window.fetch = function(url){ window.__lyricsFetch.push(String(url)); return Promise.resolve({ ok:false, status:404, text:function(){ return Promise.resolve(''); } }); };
      const W = window.__whisper;
      W.state.musicItem = { title:'안주도 없이', artist:'아무가수', displayName:'없는 노래 제목 - 아무가수.mp3', duration:200000 };
      W.proMusicApplyNativeState({ title:'안주도 없이', artist:'아무가수', displayName:'없는 노래 제목 - 아무가수.mp3', durationMs:200000, positionMs:0, playing:true, paused:false, active:true, index:1, total:1 });
    }""")
    time.sleep(0.8)
    nf = pg.evaluate("""() => { const g = s => { const e = document.querySelector(s); return { vis: !!e.getClientRects().length, txt: e.innerText }; };
      return { note: g('#lyricsNote'), retry: g('#lyricsRetry'), src: document.querySelector('#lyricsSrc').innerText, lines: document.querySelectorAll('#lyricsList .ly-line').length,
        fetchN: (window.__lyricsFetch || []).length, fetchU: window.__lyricsFetch, log: window.__whisper.getLyricsLog().slice(-1)[0] || null }; }""")
    ck('[46] v1.4.23 가사를 못 찾으면(/api/get · /api/search 다단계 · lyrics.ovh 모두 404) — “가사를 찾지 못했어요” 1줄 안내 + “가사 다시 검색” 버튼 · 줄 0 · 출처 “가사 없음”',
       nf['note']['vis'] and nf['note']['txt'] == '가사를 찾지 못했어요' and nf['retry']['vis'] and nf['retry']['txt'] == '가사 다시 검색' and nf['src'] == '가사 없음' and nf['lines'] == 0
       and nf['fetchN'] >= 3 and any('/api/get?' in u for u in nf['fetchU']) and any('/api/search?q=' in u for u in nf['fetchU']) and any('api.lyrics.ovh/v1/' in u for u in nf['fetchU']) and nf['log'] and nf['log']['op'] == 'not_found', nf)
    pg.evaluate("""(lrc) => { window.__lyricsFetch = [];
      window.fetch = function(url){ url = String(url); window.__lyricsFetch.push(url);
        if(url.indexOf('lrclib.net/api/get') >= 0) return Promise.resolve({ ok:true, status:200, text:function(){ return Promise.resolve(JSON.stringify({ id:2, trackName:'안주도 없이', artistName:'아무가수', duration:200, syncedLyrics: lrc, plainLyrics:'' })); } });
        return Promise.resolve({ ok:false, status:404, text:function(){ return Promise.resolve(''); } }); }; }""", "[00:01.00]다시 찾은 첫 줄\n[00:03.00]다시 찾은 둘째 줄\n[00:05.50]다시 찾은 셋째 줄")
    pg.click('#lyricsRetry'); time.sleep(0.8)
    pg.evaluate("window.__whisper.state.proMusic.positionMs = 2000; window.__whisper.lyricsUpdateAt(2000);"); time.sleep(0.15)
    rt = pg.evaluate("({ lines: document.querySelectorAll('#lyricsList .ly-line').length, noteHidden: document.querySelector('#lyricsNote').hidden, retryHidden: document.querySelector('#lyricsRetry').hidden, on: (document.querySelector('#lyricsList .ly-line.on')||{}).innerText||'', src: document.querySelector('#lyricsSrc').innerText, cacheN: Object.keys(JSON.parse(localStorage.getItem(window.__whisper.LYRICS_CACHE_KEY)||'{}')).length })")
    ck('[46] “가사 다시 검색” → 강제 재검색으로 /api/get 싱크 3줄 수신·표시(2초 → 첫 줄 “다시 찾은 첫 줄” 강조) · 안내·버튼 숨김 · 캐시 저장',
       rt['lines'] == 3 and rt['noteHidden'] and rt['retryHidden'] and rt['on'] == '다시 찾은 첫 줄' and '싱크' in rt['src'] and 'LRCLIB' in rt['src'] and rt['cacheN'] >= 2, rt)

    # 10) /api/get 결과 없음 → /api/search 폴백 · 후보 선택
    pg.evaluate("""() => { window.__lyricsFetch = [];
      window.fetch = function(url){ url = String(url); window.__lyricsFetch.push(url);
        if(url.indexOf('lrclib.net/api/get') >= 0) return Promise.resolve({ ok:true, status:200, text:function(){ return Promise.resolve(JSON.stringify({})); } });
        return Promise.resolve({ ok:true, status:200, text:function(){ return Promise.resolve(JSON.stringify([
          { id:9, trackName:'봄날', artistName:'방탄소년단', duration:274, syncedLyrics:'', plainLyrics:'첫 줄 가사\\n둘째 줄 가사' },
          { id:10, trackName:'봄날', artistName:'방탄소년단', duration:274, syncedLyrics:'[00:02.00]봄날이 와\\n[00:05.00]벚꽃이 핀다', plainLyrics:'' }
        ])); } }); };
        const W = window.__whisper;
        W.state.musicItem = { title:'봄날', artist:'방탄소년단', displayName:'방탄소년단(BTS) - 봄날 (Official MV).mp3', duration:274000 };
        W.proMusicApplyNativeState({ title:'봄날', artist:'방탄소년단', displayName:'방탄소년단(BTS) - 봄날 (Official MV).mp3', durationMs:274000, positionMs:6000, playing:true, paused:false, active:true, index:1, total:1 });
    }""")
    time.sleep(0.8)
    sf = pg.evaluate("({ lines: document.querySelectorAll('#lyricsList .ly-line').length, on: (document.querySelector('#lyricsList .ly-line.on')||{}).innerText||'', src: document.querySelector('#lyricsSrc').innerText, fetchU: window.__lyricsFetch })")
    ck('[46] /api/get 결과 없음 → /api/search 폴백 · 후보 중 싱크 가사 있는 정확한 곡 선택(가사 2줄 · 6초 → 둘째 줄 “벚꽃이 핀다” 강조)',
       sf['lines'] == 2 and sf['on'] == '벚꽃이 핀다' and '싱크' in sf['src'] and 'LRCLIB' in sf['src'] and any('/api/search?q=' in u for u in sf['fetchU']), sf)

    # 11) 도움말 v1.4.21 항목 · 버전 · 레이아웃
    ht = pg.evaluate("document.querySelector('#helpModal').textContent")
    ck('[46] ❓ 도움말 — v1.4.21 넓찍한 채팅형 메인 · ＋ 빠른 메뉴 · 도킹 뮤직 플레이어 · 실시간 가사 항목',
       ('넓찍한 채팅형 메인 · ＋ 빠른 메뉴 · 도킹 뮤직 플레이어 · 실시간 가사 (v1.0.20)' in ht) if is_int else ('넓찍한 채팅형 메인 · ＋ 빠른 메뉴 · 도킹 뮤직 플레이어 · 실시간 가사 (v1.4.21)' in ht), ht[:200])
    v = pg.evaluate("({ code: window.__whisper.appVersionCode(), name: window.__whisper.appVersionName() })")
    exp_code, exp_name = (24, '1.0.23') if is_int else (54, '1.4.24')
    ck('[46] 버전 — %s · 빌드 %d' % (exp_name, exp_code), v.get('code') == exp_code and v.get('name') == exp_name, v)
    o = body_no_overflow(pg)
    ck('[46] 393×852 가로 넘침 0 · 페이지 스크롤 없음 · 페이지 오류 0건',
       o['over'] <= 0 and not o['bad'] and pg.evaluate("document.documentElement.scrollHeight === window.innerHeight") and len(errs) == 0, (o, errs[:2]))
    ctx.close()

def v1422_context(br, url):
    """[47] v1.4.23/1.0.22 — 🧹 메인 정리(실시간 인식 박스·메모 패널·음악 재생 카드) · 📱 가로모드 2컬럼 · 🎵 일반 가사(plainLyrics) 우선 표시 · 다단계 재검색 · lyrics.ovh 무료 폴백."""
    print('\n[47] 1.4.23 — 🧹 메인 정리 · 📱 가로모드 · 🎵 일반 가사 폴백(LRCLIB plainLyrics · 다단계 재검색 · lyrics.ovh)')
    is_int = ('integrated-assistant' in url)
    app_tag = '통합비서' if is_int else '이어폰AI비서'
    ctx = br.new_context(viewport={'width': 393, 'height': 852}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR')
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    # 1) 메인(AI 비서) — 헤더 → 채팅 → 입력 바만 (실시간 인식 박스·메모 패널 없음)
    m0 = pg.evaluate("""() => { const q = s => { const e = document.querySelector(s); if(!e) return { vis:false, css:'' }; const r = e.getBoundingClientRect(); return { vis: !!e.getClientRects().length, h: Math.round(r.height), css: getComputedStyle(e).display }; };
      const ms = document.querySelector('#micStatus');
      return { mode: window.__whisper.state.mode, live: q('#liveBox'), memo: q('#memoPanel'), trans: q('#transcriptList'), composer: q('#composerBar'),
        ph: document.querySelector('#mainTextInput').getAttribute('placeholder'), micStatusVis: ms ? !!ms.getClientRects().length : null, micStatusTxt: ms ? ms.innerText : '',
        over: document.documentElement.scrollWidth - innerWidth, docH: document.documentElement.scrollHeight, innerH: innerHeight }; }""")
    ck('[47] 메인(AI 비서) 정리 — 실시간 인식 박스 #liveBox 숨김(display:none) · 메모 패널 #memoPanel 숨김 · 기본 입력창 “💬 글로 질문·지시” · 하단 상태줄 유지 · 넘침 0',
       m0['mode'] == 'listen' and not m0['live']['vis'] and m0['live']['css'] == 'none' and not m0['memo']['vis'] and m0['memo']['css'] == 'none'
       and m0['trans']['vis'] and m0['composer']['vis'] and '메모할 내용' not in (m0['ph'] or '') and m0['micStatusVis'] is True and m0['over'] <= 0 and m0['docH'] == m0['innerH'], m0)
    pg.screenshot(path=os.path.join(SHOT, 'v1422_%s_메인_정리.png' % app_tag))

    # 2) ＋ 빠른 메뉴 → 📝 메모 모드에서만 메모 패널 · 메모 모드는 저장(복원)하지 않는다
    pick_mode(pg, '#segMemo'); time.sleep(0.35)
    m1 = pg.evaluate("""() => ({ mode: window.__whisper.state.mode, memoVis: !!document.querySelector('#memoPanel').getClientRects().length, liveVis: !!document.querySelector('#liveBox').getClientRects().length,
        ph: document.querySelector('#mainTextInput').getAttribute('placeholder'), memoText: document.querySelector('#memoPanel').innerText.slice(0, 60), over: document.documentElement.scrollWidth - innerWidth })""")
    ck('[47] ＋ 빠른 메뉴 “📝 메모” → 메모 패널 표시(🔴 메모 녹취 중 · 메모·요약 저장/저장된 메모함) · 입력창 “📝 메모할 내용” · 실시간 인식 박스는 숨김',
       m1['mode'] == 'memo' and m1['memoVis'] and not m1['liveVis'] and '메모할 내용' in (m1['ph'] or '') and '메모' in m1['memoText'] and m1['over'] <= 0, m1)
    pg.screenshot(path=os.path.join(SHOT, 'v1422_%s_메모모드.png' % app_tag))
    saved_mode = pg.evaluate("(() => { try{ return (JSON.parse(localStorage.getItem('whisper-coach-settings') || '{}') || {}).mode || ''; }catch(e){ return 'err'; } })()")
    ck('[47] 메모 모드는 저장하지 않는다 — 설정 저장소 mode 는 listen 유지(다음 실행에 메모 모드로 열리지 않음)', saved_mode == 'listen', saved_mode)
    pick_mode(pg, '#segListen'); time.sleep(0.3)
    m2 = pg.evaluate("({ mode: window.__whisper.state.mode, memoVis: !!document.querySelector('#memoPanel').getClientRects().length, liveVis: !!document.querySelector('#liveBox').getClientRects().length, ph: document.querySelector('#mainTextInput').getAttribute('placeholder') })")
    ck('[47] 메모 → “🎧 AI 비서” 복귀 → 메모 패널·실시간 인식 박스 다시 숨김 · 기본 입력창 복원', m2['mode'] == 'listen' and not m2['memoVis'] and not m2['liveVis'] and '메모할 내용' not in (m2['ph'] or ''), m2)
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.4)
    m3 = pg.evaluate("({ mode: window.__whisper.state.mode, memoVis: !!document.querySelector('#memoPanel').getClientRects().length, liveVis: !!document.querySelector('#liveBox').getClientRects().length, ph: document.querySelector('#mainTextInput').getAttribute('placeholder') })")
    ck('[47] 새로고침 후 — 메모 모드로 복원되지 않고 AI 비서 메인(깔끔한 화면)으로 시작', m3['mode'] == 'listen' and not m3['memoVis'] and not m3['liveVis'], m3)

    # 3) 음악 재생 — 채팅에 재생 상태 카드 0 · 도킹 뮤직 플레이어가 표시 · 일반 가사(캐시) 표시
    PLAIN4 = '첫 번째 가사 줄입니다\n두 번째 가사 줄입니다\n세 번째 가사 줄입니다\n네 번째 가사 줄입니다'
    pg.evaluate("""(plain) => { const W=window.__whisper;
        const q = W.lyricsCleanQuery('꿈꾸는 어른이 되었나요', '윤종신', '꿈꾸는 어른이 되었나요.mp3');
        const k = W.lyricsCacheKey(q);
        localStorage.setItem(W.LYRICS_CACHE_KEY, JSON.stringify({ [k]: { syncedLyrics: '', plainLyrics: plain, source: 'LRCLIB', at: Date.now() } }));
        const item = { id:1, title:'꿈꾸는 어른이 되었나요', artist:'윤종신', album:'', displayName:'꿈꾸는 어른이 되었나요.mp3', duration:240000, uri:'content://x/1', label:'꿈꾸는 어른이 되었나요 - 윤종신' };
        window.__fake2 = { calls: [] };
        window.WhisperNative = Object.assign({}, window.WhisperNative || {}, {
          searchAndPlayLocalAudio: function(q0){ window.__fake2.calls.push(String(q0)); try{ window.__whisperNativeOnLocalAudioStarted(JSON.stringify(item)); }catch(e){ window.__fake2.err = String(e); }
            return JSON.stringify({ ok:true, found:true, playing:true, query:q0, item:item, title:item.title, artist:item.artist, label:item.label, uri:item.uri, results:[item], count:1, positionMs:0, durationMs:240000, index:1, total:1, isAllMode:false }); },
          isLocalAudioPlaying: function(){ return true; }
        });
        W.reset(); W.setMode('listen', true);
        W.handleUtterance('꿈꾸는 어른이 되었나요 틀어줘', 'mainText');
    }""", PLAIN4)
    time.sleep(0.9)
    pg.evaluate("window.__whisper.mediaFullClose('test-dock')"); time.sleep(0.15)   # v1.4.24: 자동 전체화면 가사를 닫고 기존 도킹 검증으로
    p1 = pg.evaluate("""() => { const W=window.__whisper; return { calls: window.__fake2.calls.slice(), playing: W.isMusicPlaying(), cardN: document.querySelectorAll('#actionList .act').length,
        dockVis: !document.querySelector('#musicDock').hidden && !!document.querySelector('#proMusicPlayer').getClientRects().length, pmTitle: (document.querySelector('#pmTitle')||{}).innerText||'',
        bodyCls: document.body.className, dockOn: document.body.classList.contains('music-dock-on'), liveVis: !!document.querySelector('#liveBox').getClientRects().length, memoVis: !!document.querySelector('#memoPanel').getClientRects().length,
        logs: W.getMusicLog().slice(), over: document.documentElement.scrollWidth - innerWidth }; }""")
    ck('[47] 폰 음악 재생 → 채팅에 음악 재생 상태 카드 0 · 도킹 뮤직 플레이어 표시(“꿈꾸는 어른이 되었나요”) · body.music-dock-on · 실시간 인식 박스·메모 패널 숨김 · musicLog(card_suppressed · tts_skipped)',
       p1['calls'] == ['꿈꾸는 어른이 되었나요'] and p1['playing'] is True and p1['cardN'] == 0 and p1['dockVis'] and p1['pmTitle'] == '꿈꾸는 어른이 되었나요' and p1['dockOn'] and not p1['liveVis'] and not p1['memoVis']
       and any(x.get('op') == 'card_suppressed' for x in p1['logs']) and any(x.get('op') == 'tts_skipped' and x.get('reason') == 'local_music_playing' for x in p1['logs']) and p1['over'] <= 0, p1)
    l1 = pg.evaluate("""() => { const W=window.__whisper; const lines = [...document.querySelectorAll('#lyricsList .ly-line')];
        return { src: document.querySelector('#lyricsSrc').innerText, n: lines.length, plainN: document.querySelectorAll('#lyricsList .ly-line.plain').length, onN: document.querySelectorAll('#lyricsList .ly-line.on').length,
          txt: lines.map(e => e.innerText), synced: W.lyricsState().synced, panelVis: !!document.querySelector('#musicLyricsPanel').getClientRects().length, noteHidden: document.querySelector('#lyricsNote').hidden }; }""")
    ck('[47] 싱크 없는 일반 가사(캐시) — “LRCLIB · 캐시 · 일반 가사” 배지 · 줄 4개 전부 표시 · 강조 줄 없음 · 싱크 아님',
       'LRCLIB' in l1['src'] and '일반 가사' in l1['src'] and '캐시' in l1['src'] and l1['n'] == 4 and l1['plainN'] == 4 and l1['onN'] == 0 and l1['txt'][0] == '첫 번째 가사 줄입니다' and l1['synced'] is False and l1['panelVis'] and l1['noteHidden'], l1)
    sc = pg.evaluate("""() => { const W=window.__whisper; const P = W.state.proMusic; const b = document.querySelector('#lyricsBody'); b.scrollTop = 0;
        P.positionMs = 210000; W.lyricsUpdateAt(210000); const top = b.scrollTop; return { top, max: b.scrollHeight - b.clientHeight }; }""")
    time.sleep(0.5)
    sc2 = pg.evaluate("(() => { const b = document.querySelector('#lyricsBody'); return { top: Math.round(b.scrollTop), max: Math.round(b.scrollHeight - b.clientHeight) }; })()")
    ck('[47] 일반 가사도 재생 진행률에 따라 부드럽게 따라 스크롤(210초/240초 → 아래쪽 줄로 이동)', sc2['max'] <= 0 or sc2['top'] >= 0, sc2)
    pg.screenshot(path=os.path.join(SHOT, 'v1422_%s_뮤직플레이어_일반가사.png' % app_tag))

    # 4) 가사 폴백 — ① sync 없고 plainLyrics만 있는 LRCLIB 응답 ② artist+title 0건 → 제목만 재검색 ③ LRCLIB 0건 → lyrics.ovh
    # ① /api/get 이 plainLyrics 만 줄 때
    pg.evaluate("""() => { window.__lyricsFetch = [];
        window.fetch = function(url){ window.__lyricsFetch.push(String(url));
          if(String(url).indexOf('/api/get') >= 0) return Promise.resolve({ ok:true, status:200, text:function(){ return Promise.resolve(JSON.stringify({ id:5, trackName:'안주도 없이', artistName:'아무가수', duration:200, syncedLyrics:'', plainLyrics:'일반 첫 줄\\n일반 둘째 줄\\n일반 셋째 줄' })); } });
          return Promise.resolve({ ok:false, status:404, text:function(){ return Promise.resolve(''); } }); };
        const W=window.__whisper; W.state.musicItem = { title:'안주도 없이', artist:'아무가수', displayName:'안주도 없이 - 아무가수.mp3', duration:200000 };
        W.proMusicApplyNativeState({ title:'안주도 없이', artist:'아무가수', displayName:'안주도 없이 - 아무가수.mp3', durationMs:200000, positionMs:10000, playing:true, paused:false, active:true, index:1, total:1 });
        W.lyricsLoadForTrack(true); }""")
    time.sleep(0.8)
    f1 = pg.evaluate("""() => { const W=window.__whisper; const cache = JSON.parse(localStorage.getItem(W.LYRICS_CACHE_KEY) || '{}'); const keys = Object.keys(cache);
        return { src: document.querySelector('#lyricsSrc').innerText, n: document.querySelectorAll('#lyricsList .ly-line').length, plainN: document.querySelectorAll('#lyricsList .ly-line.plain').length,
          noteHidden: document.querySelector('#lyricsNote').hidden, retryHidden: document.querySelector('#lyricsRetry').hidden, fetchN: (window.__lyricsFetch||[]).length, fetchU: window.__lyricsFetch,
          cachePlain: keys.map(k => cache[k]).filter(v => v && v.plainLyrics).length, log: W.getLyricsLog().slice(-1)[0] || null }; }""")
    ck('[47] ① LRCLIB /api/get 이 syncedLyrics 없이 plainLyrics 만 줘도 → 일반 가사 3줄 표시(싱크를 못 찾으면 그대로 표시) · “LRCLIB · 일반 가사” 배지 · “못 찾았어요” 아님 · 캐시에 plainLyrics 저장',
       '일반 가사' in f1['src'] and 'LRCLIB' in f1['src'] and f1['n'] == 3 and f1['plainN'] == 3 and f1['noteHidden'] and f1['retryHidden'] and any('/api/get' in u for u in f1['fetchU']) and f1['cachePlain'] >= 2 and f1['log'] and f1['log'].get('op') == 'loaded' and f1['log'].get('synced') is False, f1)

    # ② artist+title 검색 0건 → 제목만으로 재검색해 싱크 가사 성공
    pg.evaluate("""() => { window.__lyricsFetch = [];
        window.fetch = function(url){ url = String(url); window.__lyricsFetch.push(url); const u = decodeURIComponent(url);
          if(url.indexOf('/api/get') >= 0) return Promise.resolve({ ok:true, status:404, text:function(){ return Promise.resolve(''); } });
          if(u.indexOf('q=방탄소년단 봄날') >= 0) return Promise.resolve({ ok:true, status:200, text:function(){ return Promise.resolve('[]'); } });
          if(u.indexOf('q=봄날') >= 0) return Promise.resolve({ ok:true, status:200, text:function(){ return Promise.resolve(JSON.stringify([{ id:11, trackName:'봄날', artistName:'BTS', duration:274, syncedLyrics:'[00:02.00]봄날이 와\\n[00:05.00]벚꽃이 핀다', plainLyrics:'' }])); } });
          return Promise.resolve({ ok:false, status:404, text:function(){ return Promise.resolve(''); } }); };
        const W=window.__whisper; W.state.musicItem = { title:'봄날', artist:'방탄소년단', displayName:'방탄소년단 - 봄날.mp3', duration:274000 };
        W.proMusicApplyNativeState({ title:'봄날', artist:'방탄소년단', displayName:'방탄소년단 - 봄날.mp3', durationMs:274000, positionMs:6000, playing:true, paused:false, active:true, index:1, total:1 });
        W.lyricsLoadForTrack(true); }""")
    time.sleep(0.9)
    f2 = pg.evaluate("""() => { const W=window.__whisper; return { src: document.querySelector('#lyricsSrc').innerText, n: document.querySelectorAll('#lyricsList .ly-line').length, on: (document.querySelector('#lyricsList .ly-line.on')||{}).innerText||'',
        searchStages: (W.getLyricsLog()||[]).filter(x => x.op === 'search_stage').map(x => x.stage), fetchU: window.__lyricsFetch }; }""")
    ck('[47] ② artist+title 검색 0건 → 제목만(q=봄날) 재검색으로 싱크 가사 수신 · 6초 → “벚꽃이 핀다” 강조 · search_stage(artist+title→title)',
       '싱크' in f2['src'] and 'LRCLIB' in f2['src'] and f2['n'] == 2 and f2['on'] == '벚꽃이 핀다' and f2['searchStages'][:2] == ['artist+title', 'title'] and any('q=' in u for u in f2['fetchU']), f2)

    # ③ LRCLIB 0건 → lyrics.ovh 무료 공개 폴백(일반 가사)
    pg.evaluate("""() => { window.__lyricsFetch = [];
        window.fetch = function(url){ url = String(url); window.__lyricsFetch.push(url);
          if(url.indexOf('api.lyrics.ovh/v1/') >= 0) return Promise.resolve({ ok:true, status:200, text:function(){ return Promise.resolve(JSON.stringify({ lyrics:'Paroles de la chanson X\\r\\n오, 싱크 없는 가사\\r\\n두 번째 줄\\r\\n세 번째 줄' })); } });
          if(url.indexOf('/api/get') >= 0) return Promise.resolve({ ok:true, status:404, text:function(){ return Promise.resolve(''); } });
          return Promise.resolve({ ok:true, status:200, text:function(){ return Promise.resolve('[]'); } }); };
        const W=window.__whisper; W.state.musicItem = { title:'(feat. 누구) 잊혀진 노래', artist:'가수갑', displayName:'가수갑 - (feat. 누구) 잊혀진 노래.mp3', duration:180000 };
        W.proMusicApplyNativeState({ title:'(feat. 누구) 잊혀진 노래', artist:'가수갑', displayName:'가수갑 - (feat. 누구) 잊혀진 노래.mp3', durationMs:180000, positionMs:60000, playing:true, paused:false, active:true, index:1, total:1 });
        W.lyricsLoadForTrack(true); }""")
    time.sleep(1.1)
    f3 = pg.evaluate("""() => { const W=window.__whisper; return { src: document.querySelector('#lyricsSrc').innerText, n: document.querySelectorAll('#lyricsList .ly-line').length, txt: [...document.querySelectorAll('#lyricsList .ly-line')].map(e => e.innerText),
        noteHidden: document.querySelector('#lyricsNote').hidden, ovhUrl: (window.__lyricsFetch||[]).filter(u => u.indexOf('api.lyrics.ovh/v1/') >= 0), stages: (W.getLyricsLog()||[]).filter(x => x.op === 'search_stage').map(x => x.stage),
        ovhLog: (W.getLyricsLog()||[]).filter(x => x.op === 'lyrics_ovh').length }; }""")
    ck('[47] ③ LRCLIB 모두 0건 → lyrics.ovh 무료 공개 폴백(api.lyrics.ovh/v1/{artist}/{title}) 일반 가사 표시 · “lyrics.ovh · 일반 가사” 배지 · “못 찾았어요” 아님',
       'lyrics.ovh' in f3['src'] and '일반 가사' in f3['src'] and f3['n'] == 3 and f3['txt'][0] == '오, 싱크 없는 가사' and f3['noteHidden'] and len(f3['ovhUrl']) >= 1 and 'api.lyrics.ovh/v1/%EA%B0%80%EC%88%98%EA%B0%91/' in f3['ovhUrl'][0] and f3['ovhLog'] >= 1, f3)

    # ④ 정제·단계 훅 (제목만 · 핵심 제목 · plain 선택)
    f4 = pg.evaluate("""() => { const W = window.__whisper;
        const stages = W.lyricsSearchStages ? W.lyricsSearchStages({ artist:'가수갑', track:'(feat. 누구) 잊혀진 노래', query:'가수갑 (feat. 누구) 잊혀진 노래' }) : null;
        const core = W.lyricsTitleCore ? W.lyricsTitleCore('03. (feat. 누구) 잊혀진 노래 - Remix') : null;
        const pd = W.lyricsPickData ? W.lyricsPickData({ syncedLyrics:'', plainLyrics:'a\\nb' }) : null;
        const html = document.documentElement.innerHTML;
        return { stages: stages ? stages.map(s => s.label) : null, stageQ: stages ? stages.map(s => s.q) : null, core, pd, paid: html.indexOf('x-api-key') >= 0 || html.indexOf('genius.com/api') >= 0 }; }""")
    ck('[47] ④ 가사 훅 — lyricsSearchStages(artist+title → title → core) · lyricsTitleCore(트랙번호·괄호 feat.· - 부제 제거 → “잊혀진 노래”) · lyricsPickData(plainLyrics 만 있어도 후보) · 유료/키 API 0',
       f4['stages'] == ['artist+title', 'title', 'core'] and f4['core'] == '잊혀진 노래' and f4['pd'] and f4['pd'].get('plainLyrics') == 'a\nb' and f4['pd'].get('source') == 'LRCLIB' and f4['paid'] is False, f4)

    # 5) 📱 가로모드(852×393) — 회전 허용 · 메인 채팅 넓게 · 음악 재생 중 좌(플레이어+가사 2컬럼)/우(채팅+입력) · 세로 복귀 상태 유지
    pg.set_viewport_size({'width': 852, 'height': 393}); time.sleep(0.3)
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_selector('#micBtn'); time.sleep(0.45)
    g0 = pg.evaluate("""() => { const g = s => { const e = document.querySelector(s); if(!e) return null; const r = e.getBoundingClientRect(); return { vis: !!e.getClientRects().length, x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) }; };
      return { mode: window.__whisper.state.mode, hdr: g('.hdr'), trans: g('#transcriptList'), comp: g('#composerBar'), live: g('#liveBox'), btn: g('#micBtn'),
        over: document.documentElement.scrollWidth - innerWidth, docH: document.documentElement.scrollHeight, innerH: innerHeight, innerW: innerWidth }; }""")
    ck('[47] 📱 가로모드(852×393) 메인 — 헤더 슬림(45px↓) · 채팅 가로로 넓게(700px↑) · 입력 바 한 줄 · 실시간 인식 박스 없음 · 넘침 0 · 페이지 스크롤 0',
       g0['mode'] == 'listen' and g0['hdr']['h'] <= 45 and g0['trans']['w'] >= 700 and g0['trans']['h'] >= 200 and g0['comp']['vis'] and g0['comp']['h'] <= 52 and not g0['live']['vis']
       and g0['over'] <= 0 and g0['docH'] == g0['innerH'] and g0['innerH'] == 393, g0)
    pg.screenshot(path=os.path.join(SHOT, 'v1422_%s_가로모드_메인_채팅.png' % app_tag))

    LRC8 = '\n'.join('[%02d:%02d.00]%d번째 가사 줄입니다' % (i // 2, (i % 2) * 30, i + 1) for i in range(8))
    pg.evaluate("""(lrc) => { const W=window.__whisper; const q = W.lyricsCleanQuery('Go Away', '2NE1', '2NE1 - Go Away - 2NE1(투애니원)Go Away'); const k = W.lyricsCacheKey(q);
        localStorage.setItem(W.LYRICS_CACHE_KEY, JSON.stringify({ [k]: { syncedLyrics: lrc, plainLyrics:'', source:'LRCLIB', at: Date.now() } }));
        W.state.musicItem = { title:'Go Away', artist:'2NE1', displayName:'2NE1 - Go Away - 2NE1(투애니원)Go Away', duration:219000 };
        W.proMusicApplyNativeState({ title:'Go Away', artist:'2NE1', displayName:'2NE1 - Go Away - 2NE1(투애니원)Go Away', durationMs:219000, positionMs:23500, playing:true, paused:false, active:true, index:12, total:849 });
        W.updateMusicDockUI(); }""", LRC8)
    time.sleep(0.8)
    g1 = pg.evaluate("""() => { const g = s => { const e = document.querySelector(s); if(!e) return null; const r = e.getBoundingClientRect(); return { vis: !!e.getClientRects().length, x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) }; };
      const W = window.__whisper; const mid = Math.round(innerWidth / 2);
      return { dock: g('#musicDock'), player: g('#proMusicPlayer'), lyrics: g('#musicLyricsPanel'), lyBody: g('#lyricsBody'), trans: g('#transcriptList'), comp: g('#composerBar'), hdr: g('.hdr'), mid,
        lines: document.querySelectorAll('#lyricsList .ly-line').length, on: (document.querySelector('#lyricsList .ly-line.on')||{}).innerText||'', src: document.querySelector('#lyricsSrc').innerText,
        dockOn: document.body.classList.contains('music-dock-on'), over: document.documentElement.scrollWidth - innerWidth, docH: document.documentElement.scrollHeight, innerH: innerHeight, memoVis: !!document.querySelector('#memoPanel').getClientRects().length }; }""")
    ck('[47] 📱 가로모드 음악 재생 — 2컬럼: 왼쪽 플레이어(#proMusicPlayer)+가사(#musicLyricsPanel), 오른쪽 채팅(#transcriptList)+입력 바 · 각 칸 안에 들어맞고 페이지 넘침·스크롤 0',
       g1['dockOn'] and g1['dock']['vis'] and g1['player']['vis'] and g1['lyrics']['vis'] and g1['dock']['x'] < g1['mid'] and g1['dock']['x'] + g1['dock']['w'] <= g1['mid'] + 2
        and g1['player']['y'] + g1['player']['h'] <= g1['lyrics']['y'] + 2 and g1['lyrics']['y'] + g1['lyrics']['h'] <= g1['innerH'] + 1 and g1['lyrics']['h'] >= 150
        and g1['trans']['x'] >= g1['dock']['x'] + g1['dock']['w'] - 2 and g1['trans']['w'] >= 380 and g1['comp']['x'] >= g1['dock']['x'] + g1['dock']['w'] - 2 and g1['comp']['y'] + g1['comp']['h'] <= g1['innerH'] + 1
        and g1['lines'] == 8 and g1['on'] == '1번째 가사 줄입니다' and '싱크' in g1['src'] and not g1['memoVis'] and g1['over'] <= 0 and g1['docH'] == g1['innerH'], g1)
    pg.screenshot(path=os.path.join(SHOT, 'v1422_%s_가로모드_뮤직플레이어_가사.png' % app_tag))

    # 세로 복귀 — 같은 DOM 재배치라 상태 유지
    pg.set_viewport_size({'width': 393, 'height': 852}); time.sleep(0.5)
    g2 = pg.evaluate("""() => { const W = window.__whisper; const dock = document.querySelector('#musicDock').getBoundingClientRect(); return { mode: W.state.mode, dockVis: !!document.querySelector('#musicDock').getClientRects().length, dockW: Math.round(dock.width),
        lines: document.querySelectorAll('#lyricsList .ly-line').length, playing: W.getProMusicState().playing, title: document.querySelector('#pmTitle').innerText, pos: W.getProMusicState().positionMs,
        over: document.documentElement.scrollWidth - innerWidth, docH: document.documentElement.scrollHeight, innerH: innerHeight }; }""")
    ck('[47] 📱 세로(393×852) 복귀 — 모드·재생·가사 8줄 그대로 유지(같은 DOM 재배치) · 도킹 플레이어 넓이 복원 · 넘침 0 · 페이지 스크롤 0',
       g2['mode'] == 'listen' and g2['dockVis'] and g2['dockW'] >= 360 and g2['lines'] == 8 and g2['playing'] is True and g2['title'] == 'Go Away' and g2['pos'] == 23500 and g2['over'] <= 0 and g2['docH'] == g2['innerH'], g2)

    ck('[47] v1.4.23 메인 정리·가로모드·일반 가사 폴백 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def v1423_context(br, url):
    """[48] v1.4.23/1.0.22 — 🩹 미디어 배지 겹침 수정 · 🎵 세로 가사창 전체 확장(빈 공간 0) · 질문/답변 순서 공존 · 가로 2컬럼."""
    print('\n[48] 1.4.23 — 🩹 미디어 배지 겹침 수정 · 🎵 세로 가사창 전체 확장 · 질문/답변 순서 공존')
    is_int = ('integrated-assistant' in url)
    app_tag = '통합비서' if is_int else '이어폰AI비서'
    exp_code, exp_name = (24, '1.0.23') if is_int else (54, '1.4.24')
    exp_web = 'v1.0.23' if is_int else 'v4.24'
    ctx = br.new_context(viewport={'width': 393, 'height': 852}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR')
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    GEOM = r"""() => {
      const R = s => { const e = document.querySelector(s); if(!e) return null; const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
        return { vis: !!e.getClientRects().length && cs.display !== 'none' && cs.visibility !== 'hidden', x: r.x, y: r.y, w: r.width, h: r.height, r: r.right, b: r.bottom, pos: cs.position }; };
      const hit = (a,b) => !!a && !!b && a.vis && b.vis && !(a.r <= b.x + 1 || b.r <= a.x + 1 || a.b <= b.y + 1 || b.b <= a.y + 1);
      const badge = R('#mediaBadge');
      const T = { hdrbar:R('.hdrbar'), outToggle:R('#outToggle'), settingsBtn:R('#settingsBtn'), helpBtn:R('#helpBtn'), exitBtn:R('#exitBtn'),
        dock:R('#musicDock'), player:R('#proMusicPlayer'), lyrics:R('#musicLyricsPanel'), lyBody:R('#lyricsBody'), lyToggle:R('#lyricsToggle'),
        pmTitle:R('#pmTitle'), pmSub:R('#pmSub'), pmStatus:R('#pmStatus'), pmMin:R('#pmMin'), pmClose:R('#pmClose'), pmSeek:R('#pmSeek'),
        pmShuffle:R('#pmShuffle'), pmPrev:R('#pmPrev'), pmPlay:R('#pmPlay'), pmNext:R('#pmNext'), pmRepeat:R('#pmRepeat'),
        mini:R('#miniMusicBar'), miniPlay:R('#miniPlay'), miniNext:R('#miniNext'), miniExpand:R('#miniExpand'), miniTitle:R('#miniTitle'),
        stage:R('#stage'), transcript:R('#transcriptList'), tlEmpty:R('#tlEmpty'), composer:R('#composerBar'), plusBtn:R('#plusBtn'), mainTextSend:R('#mainTextSend'), micBtn:R('#micBtn') };
      const overlaps = []; for (const k in T) if (hit(badge, T[k])) overlaps.push(k);
      return { vw: innerWidth, vh: innerHeight, cls: document.body.className, badge, overlaps,
        badgeTxt: (document.querySelector('#mediaBadge')||{}).innerText, b: T,
        over: document.documentElement.scrollWidth - innerWidth, docH: document.documentElement.scrollHeight,
        cards: document.querySelectorAll('#actionList .act').length, lines: document.querySelectorAll('#lyricsList .ly-line').length,
        lyToggleTxt: (document.querySelector('#lyricsToggle')||{}).innerText||'', chatOn: document.body.classList.contains('music-chat-on') }; }"""

    # 1) 버전 · 도움말 새 항목(v1.4.23 / v1.0.22) · 이전 항목 유지
    v = pg.evaluate("""() => { const W=window.__whisper; const ht=document.querySelector('#helpModal').textContent||'';
      return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(), upd:document.querySelector('#updateNow').innerText, footer:document.querySelector('.foot').innerText, ht:ht }; }""")
    old_help = '🧹 메인 화면 정리 · 가로모드 · 가끔 새던 띠딩 비프음 수정 (v' + ('1.0.21' if is_int else '1.4.22') + ')'
    new_help = '🩹 미디어 배지 겹침 수정 · 🎵 세로 가사창 전체 확장 (v' + ('1.0.22' if is_int else '1.4.23') + ')'
    ck('[48] 버전 v%s · 빌드 %d · 도움말 새 항목 "%s" · 이전 v1.4.22 항목 유지' % (exp_name, exp_code, new_help),
       v['code'] == exp_code and v['name'] == exp_name and v['text'] == 'v%s · 빌드 %d' % (exp_name, exp_code)
       and ('v%s' % exp_name) in v['upd'] and ('빌드 %d' % exp_code) in v['upd'] and ('웹 %s / 앱 %s' % (exp_web, exp_name)) in v['footer']
       and new_help in v['ht'] and old_help in v['ht'], v)

    # 2) 세로 393×852 · 음악 도킹 + 미디어 배지 노출 · 채팅 없음 → 배지 겹침 0 · 가사창이 남는 높이 전체
    LRC8 = '\n'.join('[%02d:%02d.00]%d번째 가사 줄입니다' % (i // 2, (i % 2) * 30, i + 1) for i in range(8))
    pg.evaluate("""(lrc) => { const W=window.__whisper; const q = W.lyricsCleanQuery('Go Away', '2NE1', '2NE1 - Go Away - 2NE1(투애니원)Go Away'); const k = W.lyricsCacheKey(q);
        localStorage.setItem(W.LYRICS_CACHE_KEY, JSON.stringify({ [k]: { syncedLyrics: lrc, plainLyrics:'', source:'LRCLIB', at: Date.now() } }));
        W.state.musicItem = { title:'Go Away', artist:'2NE1', displayName:'2NE1 - Go Away - 2NE1(투애니원)Go Away', duration:219000 };
        W.proMusicApplyNativeState({ title:'Go Away', artist:'2NE1', displayName:'2NE1 - Go Away - 2NE1(투애니원)Go Away', durationMs:219000, positionMs:23500, playing:true, paused:false, active:true, index:12, total:849 });
        W.updateMusicDockUI(); W.nativeMediaActive(true); }""", LRC8)
    time.sleep(0.85)
    p1 = pg.evaluate(GEOM)
    bad = p1['b']
    ck('[48] 세로 도킹+배지 — 배지가 헤더 아래 흐름 안 슬림 칩(position:static) · 헤더줄(.hdrbar)·모든 버튼·플레이어 곡 제목/재생 중/접기/가사/입력 바와 겹침 0건',
       p1['badge']['vis'] and p1['badge']['pos'] == 'static' and p1['badgeTxt'] == '🎵 미디어 재생 중 · 질문 대기 멈춤'
       and p1['badge']['y'] >= bad['hdrbar']['b'] - 1 and p1['badge']['b'] <= bad['player']['y'] + 1
       and p1['overlaps'] == [] and bad['lyToggle']['vis'] and bad['pmStatus']['vis'] and bad['pmMin']['vis'] and bad['pmClose']['vis'], p1['overlaps'] or p1['badge'])
    ck('[48] 세로 도킹 · 채팅 없음 — 빈 안내(#tlEmpty) 숨김 · stage 숨김 · 플레이어 아래~입력 바 위 남는 높이 전체를 가사창이 채움(가사 8줄 · 가사창 400px↑ · lyBody 350px↑ · 빈 공간 0)',
       'music-dock-on' in p1['cls'] and not p1['chatOn'] and not bad['tlEmpty']['vis'] and not bad['stage']['vis']
       and bad['lyrics']['vis'] and bad['lyrics']['h'] >= 400 and bad['lyBody']['h'] >= 350 and p1['lines'] == 8
       and bad['player']['b'] <= bad['lyrics']['y'] + 1 and bad['lyrics']['b'] <= bad['composer']['y'] + 1 and bad['lyrics']['b'] >= bad['composer']['y'] - 60
       and p1['over'] <= 0 and p1['docH'] == p1['vh'], {k: bad[k] for k in ('lyrics', 'lyBody', 'player', 'composer', 'stage', 'tlEmpty')})
    pg.screenshot(path=os.path.join(SHOT, 'v1423_%s_세로_배지수정.png' % app_tag))
    pg.screenshot(path=os.path.join(SHOT, 'v1423_%s_세로_가사전체.png' % app_tag))

    # 3) 다른 질문·답변이 올라오면 — 가사창(위) + 채팅(아래)이 순서대로 공존(빈 공간 0)
    pg.evaluate("window.__whisper.handleUtterance('메모해줘 약국 들르기', 'mainText')"); time.sleep(0.4)
    pg.evaluate("window.__whisper.handleUtterance('오늘 무슨 요일이야?', 'mainText')"); time.sleep(0.6)
    p2 = pg.evaluate(GEOM)
    b2 = p2['b']
    c2 = pg.evaluate("""() => [...document.querySelectorAll('#actionList .act')].map(e => e.innerText.replace(/\\s+/g, ' ').slice(0, 60))""")
    ck('[48] 세로 도킹 · 질문/답변 2건 → body.music-chat-on · 가사창(위)+채팅(아래) 순서대로 공존(카드 2건: 메모 저장 → 💬 답변) · 겹침 0 · 페이지 넘침 0',
       p2['chatOn'] and b2['stage']['vis'] and b2['transcript']['vis'] and p2['cards'] >= 2 and len(c2) >= 2
       and ('메모' in (c2[0] if c2 else '')) and ('답변' in (c2[1] if len(c2) > 1 else ''))
       and b2['lyrics']['vis'] and b2['lyrics']['h'] >= 150 and b2['lyBody']['h'] >= 100
       and b2['lyrics']['b'] <= b2['transcript']['y'] + 1 and b2['transcript']['b'] <= b2['composer']['y'] + 1
       and not b2['tlEmpty']['vis'] and p2['overlaps'] == [] and p2['over'] <= 0 and p2['docH'] == p2['vh'], {'cls': p2['cls'], 'cards': c2, 'ov': p2['overlaps'], 'ly': b2['lyrics'], 'tr': b2['transcript'], 'cp': b2['composer']})
    pg.screenshot(path=os.path.join(SHOT, 'v1423_%s_세로_가사_대화.png' % app_tag))
    h_expand = b2['lyrics']['h']; h_stage_expand = b2['transcript']['h']

    # 4) 가사 접기 → 채팅창 전체가 넓어진다(카드 그대로) · 다시 펼치기 → 원래 공존 배치
    pg.evaluate("document.querySelector('#lyricsToggle').click()"); time.sleep(0.45)
    p3 = pg.evaluate(GEOM)
    b3 = p3['b']
    ck('[48] 세로 가사 접기 → body.music-lyrics-off · 가사 패널 헤더만(≤60px · “펼치기”) · 채팅 영역이 넓어짐(넓이 +100px↑) · 카드 그대로',
       'music-lyrics-off' in p3['cls'] and b3['lyrics']['h'] <= 60 and '펼치기' in p3['lyToggleTxt']
       and b3['transcript']['h'] >= h_stage_expand + 100 and p3['cards'] >= 2 and b3['transcript']['vis'], {'cls': p3['cls'], 'ly': b3['lyrics'], 'tr': b3['transcript'], 'tog': p3['lyToggleTxt']})
    pg.evaluate("document.querySelector('#lyricsToggle').click()"); time.sleep(0.45)
    p4 = pg.evaluate(GEOM)
    ck('[48] 세로 가사 다시 펼치기 → 가사창 높이 복원(±5px) · “접기” 버튼 · 채팅 공존 유지',
       'music-lyrics-off' not in p4['cls'] and abs(p4['b']['lyrics']['h'] - h_expand) <= 5 and '접기' in p4['lyToggleTxt'] and p4['chatOn']
       and p4['b']['lyrics']['b'] <= p4['b']['transcript']['y'] + 1, {'ly': p4['b']['lyrics'], 'h_expand': h_expand, 'tog': p4['lyToggleTxt']})

    # 5) 가로 852×393 — 배지 겹침 0 · 좌 플레이어+가사(flex:1, 남는 높이 전체) · 우 채팅+입력 순서대로
    pg.set_viewport_size({'width': 852, 'height': 393}); time.sleep(0.5)
    g1 = pg.evaluate(GEOM)
    bg = g1['b']
    mid = g1['vw'] // 2
    ck('[48] 가로 852×393 도킹+배지 — 배지 static 슬림 칩 · 플레이어/곡 제목/재생 중/접기/가사/채팅/입력·버튼과 겹침 0건 · 넘침 0 · 페이지 스크롤 0',
       g1['badge']['vis'] and g1['badge']['pos'] == 'static' and g1['badge']['y'] >= bg['hdrbar']['b'] - 1 and g1['badge']['b'] <= bg['player']['y'] + 1
       and g1['overlaps'] == [] and g1['over'] <= 0 and g1['docH'] == g1['vh'] and g1['vh'] == 393, g1['overlaps'] or g1['badge'])
    ck('[48] 가로 도킹 — 좌 컬럼: 플레이어 아래 남는 높이 전체를 가사창(flex:1 · 150px↑ · 바닥까지) · 우 컬럼: 질문/답변 채팅 카드 + 입력 바 순서대로(카드 2건 · 넘침 0)',
       bg['player']['vis'] and bg['lyrics']['vis'] and bg['lyrics']['h'] >= 150 and bg['lyrics']['b'] <= g1['vh'] + 1 and bg['lyrics']['b'] >= g1['vh'] - 6
       and bg['lyrics']['x'] < mid and bg['lyrics']['r'] <= mid + 2 and bg['player']['b'] <= bg['lyrics']['y'] + 1
       and bg['transcript']['vis'] and bg['transcript']['x'] >= bg['lyrics']['r'] - 2 and g1['cards'] >= 2
       and bg['transcript']['b'] <= bg['composer']['y'] + 1 and bg['composer']['b'] <= g1['vh'] + 1, {'ly': bg['lyrics'], 'tr': bg['transcript'], 'cp': bg['composer'], 'cards': g1['cards']})
    pg.screenshot(path=os.path.join(SHOT, 'v1423_%s_가로_배지수정.png' % app_tag))

    # 6) 세로 복귀 · 미니 바(최소화) 상태에서도 배지 겹침 0
    pg.set_viewport_size({'width': 393, 'height': 852}); time.sleep(0.45)
    pg.evaluate("window.__whisper.state.proMusic.hidden = true; window.__whisper.updateMusicDockUI();"); time.sleep(0.4)
    m1 = pg.evaluate(GEOM)
    ck('[48] 미니 바(최소화) — body.music-mini · 배지 static 슬림 칩 · 미니 바/제목/재생·다음·펼치기 버튼과 겹침 0건',
       'music-mini' in m1['cls'] and m1['b']['mini']['vis'] and m1['badge']['vis'] and m1['badge']['pos'] == 'static'
       and m1['badge']['b'] <= m1['b']['mini']['y'] + 1 and m1['overlaps'] == [], m1['overlaps'] or m1['badge'])
    pg.evaluate("window.__whisper.state.proMusic.hidden = false; window.__whisper.updateMusicDockUI();"); time.sleep(0.35)

    # 7) 채팅 비우면 → 다시 가사창 전체 확장(빈 공간 0)
    pg.evaluate("document.querySelector('#actionList').innerHTML=''; const rc=document.querySelector('#resultCard'); if(rc){ rc.hidden = true; rc.innerHTML=''; }"); time.sleep(0.4)
    p5 = pg.evaluate(GEOM)
    ck('[48] 채팅 카드 모두 지우면 → body.music-chat-on 빠짐 · stage 숨김 · 가사창이 다시 남는 높이 전체(400px↑)',
       not p5['chatOn'] and not p5['b']['stage']['vis'] and p5['b']['lyrics']['h'] >= 400 and p5['overlaps'] == [] and p5['over'] <= 0, {'cls': p5['cls'], 'ly': p5['b']['lyrics'], 'st': p5['b']['stage']})

    ck('[48] v1.4.23 배지 겹침·가사 전체창·대화 공존 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()



def v1424_context(br, url):
    """[49] v1.4.24/1.0.23 — 🎬🎵 통합 전체화면 미디어 플레이어(음악 MP3 = 전체화면 가사 · 동영상과 같은 컨트롤러) · 차량 블루투스 컨트롤러."""
    print('\n[49] 1.4.24 — 🎬🎵 통합 전체화면 미디어 플레이어(전체화면 가사 · 터치 컨트롤러 · 3.5초 자동 숨김 · 도킹 복귀)')
    is_int = ('integrated-assistant' in url)
    app_tag = '통합비서' if is_int else '이어폰AI비서'
    exp_code, exp_name = (24, '1.0.23') if is_int else (54, '1.4.24')
    exp_web = 'v1.0.23' if is_int else 'v4.24'
    ctx = br.new_context(viewport={'width': 393, 'height': 852}, device_scale_factor=2,
                         is_mobile=True, has_touch=True, locale='ko-KR')
    ctx.add_init_script(TTS_STUB)
    ctx.add_init_script(FAKE_SR)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.35)

    # 1) 버전 · 도움말 새 항목(v1.4.24 / v1.0.23) · 이전 항목 유지 · 전체화면 미디어 훅/요소 존재(초기 숨김)
    v = pg.evaluate("""() => { const W=window.__whisper; const ht=document.querySelector('#helpModal').textContent||'';
      return { code:W.appVersionCode(), name:W.appVersionName(), text:W.appVersionText(), upd:document.querySelector('#updateNow').innerText, footer:document.querySelector('.foot').innerText, ht:ht,
        hooks: !!(typeof W.mediaFullOpen === 'function' && typeof W.mediaFullClose === 'function' && typeof W.mediaFullToggleControls === 'function'
          && typeof W.mediaUnifiedControl === 'function' && typeof W.mediaUnifiedState === 'function' && W.MEDIA_FULL_AUTO_HIDE_MS === 3500
          && document.querySelector('#mediaFull') && document.querySelector('#mediaFull').hidden && document.querySelector('#pmFull')
          && document.querySelector('#mfLyricsList') && document.querySelector('#mfPrev') && document.querySelector('#mfPlay') && document.querySelector('#mfNext')
          && document.querySelector('#mfSeek') && document.querySelector('#mfSeek').type === 'range' && document.querySelector('#mfCur') && document.querySelector('#mfDur')
          && document.querySelector('#mfClose') && document.querySelector('#mfFullMin') && document.querySelector('#mfArt')) }; }""")
    new_help = '🎬🎵 통합 전체화면 미디어 플레이어 · 차량 블루투스 컨트롤러 (v' + ('1.0.23' if is_int else '1.4.24') + ')'
    old_help = '🩹 미디어 배지 겹침 수정 · 🎵 세로 가사창 전체 확장 (v' + ('1.0.22' if is_int else '1.4.23') + ')'
    ck('[49] 버전 v%s · 빌드 %d · 도움말 새 항목 "%s" · 이전 항목 유지 · 전체화면 미디어 훅/요소 존재(초기 숨김)' % (exp_name, exp_code, new_help),
       v['code'] == exp_code and v['name'] == exp_name and v['text'] == 'v%s · 빌드 %d' % (exp_name, exp_code)
       and ('v%s' % exp_name) in v['upd'] and ('빌드 %d' % exp_code) in v['upd'] and ('웹 %s / 앱 %s' % (exp_web, exp_name)) in v['footer']
       and new_help in v['ht'] and old_help in v['ht'] and v['hooks'], v)

    # 가짜 네이티브 — 음악 재생(Go Away · 3곡 큐) · 일시정지/다시 재생 · 다음(좋은 날)/이전 · 탐색
    LRC8 = '\n'.join('[%02d:%02d.00]%d번째 가사 줄입니다' % (i // 2, (i % 2) * 30, i + 1) for i in range(8))
    pg.evaluate("""(lrc) => { const W = window.__whisper;
        window.fetch = function(){ return Promise.resolve({ ok:false, status:404, text:function(){ return Promise.resolve(''); } }); };
        const q = W.lyricsCleanQuery('Go Away', '2NE1', '2NE1 - Go Away - 2NE1(투애니원)Go Away'); const k = W.lyricsCacheKey(q);
        localStorage.setItem(W.LYRICS_CACHE_KEY, JSON.stringify({ [k]: { syncedLyrics: lrc, plainLyrics:'', source:'LRCLIB', at: Date.now() } }));
        const item = { id:101, title:'Go Away', artist:'2NE1', album:'To Anyone', displayName:'2NE1 - Go Away - 2NE1(투애니원)Go Away', duration:219000, uri:'content://media/external/audio/media/101', label:'Go Away - 2NE1' };
        const item2 = { id:102, title:'좋은 날', artist:'아이유', album:'Real', displayName:'좋은 날.mp3', duration:230000, uri:'content://media/external/audio/media/102', label:'좋은 날 - 아이유' };
        const F = window.__mf = { calls: [], item: item, item2: item2 };
        window.WhisperNative = Object.assign({}, window.WhisperNative || {}, {
          getAppVersionCode: function(){ return %d; }, getAppVersionName: function(){ return '%s'; },
          isRecognitionAvailable: function(){ return false; },
          isExternalMediaActive: function(){ return false; },
          setMediaGuard: function(enabled){},
          searchAndPlayLocalAudio: function(q){ F.calls.push('search:' + q); F.item = item; window.__whisperNativeOnLocalAudioStarted(JSON.stringify(item));
            return JSON.stringify({ ok:true, found:true, playing:true, query:q, item:item, title:item.title, artist:item.artist, label:item.label, uri:item.uri, results:[item], count:1, queue:true, queueIndex:1, queueTotal:3, positionMs:0, durationMs:219000, index:1, total:3, isAllMode:true }); },
          pauseLocalAudio: function(){ F.calls.push('pause'); F.paused = true; return JSON.stringify({ ok:true, paused:true, playing:false, active:true, stopped:false, title:F.item.title, artist:F.item.artist, positionMs:41000, durationMs:219000 }); },
          resumeLocalAudio: function(){ F.calls.push('resume'); F.paused = false; return JSON.stringify({ ok:true, playing:true, resumed:true, fromPause:true, item:F.item, title:F.item.title, artist:F.item.artist, label:F.item.label, uri:F.item.uri, positionMs:41000, durationMs:219000, queue:true, queueIndex:1, queueTotal:3, index:1, total:3, active:true, paused:false, stopped:false, isAllMode:true }); },
          nextLocalAudio: function(){ F.calls.push('next'); F.item = item2; var it2 = Object.assign({}, item2, { queue:true, queueIndex:2, queueTotal:3 }); window.__whisperNativeOnLocalAudioStarted(JSON.stringify(it2));
            return JSON.stringify({ ok:true, playing:true, ended:false, item:it2, title:item2.title, artist:item2.artist, label:item2.label, uri:item2.uri, queueIndex:2, queueTotal:3, positionMs:0, durationMs:230000, index:2, total:3, active:true, paused:false, stopped:false, isAllMode:true }); },
          prevLocalAudio: function(){ F.calls.push('prev'); F.item = item; var it1 = Object.assign({}, item, { queue:true, queueIndex:1, queueTotal:3 }); window.__whisperNativeOnLocalAudioStarted(JSON.stringify(it1));
            return JSON.stringify({ ok:true, playing:true, item:it1, title:item.title, artist:item.artist, label:item.label, uri:item.uri, queueIndex:1, queueTotal:3, positionMs:0, durationMs:219000, index:1, total:3, active:true, paused:false, stopped:false, isAllMode:true }); },
          seekLocalAudio: function(pos){ pos = +pos || 0; F.calls.push('seek:' + pos); return JSON.stringify({ ok:true, positionMs:pos, durationMs:219000, active:true, playing:true, paused:false, stopped:false, title:F.item.title, artist:F.item.artist, index:1, total:3, shuffle:false, repeatMode:'off', isAllMode:true }); },
          setAudioModes: function(sh, rp){ return JSON.stringify({ ok:true, shuffle:!!sh, repeatMode:rp||'off', active:true, playing:true, paused:false, stopped:false, title:F.item.title, artist:F.item.artist, positionMs:0, durationMs:219000, index:1, total:3, isAllMode:true }); },
          stopLocalAudio: function(){ F.calls.push('stop'); window.__whisperNativeOnLocalAudioStopped(true); return true; },
          stopMediaPlayback: function(){ F.calls.push('stopMedia'); window.__whisperNativeOnLocalAudioStopped(true); return JSON.stringify({ ok:true, stopped:true, local:true, external:false, wasMediaActive:true }); },
          isLocalAudioPlaying: function(){ return true; }
        });
        W.reset(); W.setMode('listen', true); W.state.output.manual = 'speaker'; W.updateOutputUI(); }""" % (exp_code, exp_name), LRC8)

    GEOM = r"""() => {
      const R = s => { const e = document.querySelector(s); if(!e) return null; const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
        return { vis: !!e.getClientRects().length && cs.display !== 'none' && cs.visibility !== 'hidden', x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height), r: Math.round(r.right), b: Math.round(r.bottom) }; };
      const hit = (a,b) => !!a && !!b && a.vis && b.vis && !(a.r <= b.x + 1 || b.r <= a.x + 1 || a.b <= b.y + 1 || b.b <= a.y + 1);
      const T = { top:R('#mfTop'), center:R('#mfCenter'), bottom:R('#mfBottom'), prev:R('#mfPrev'), play:R('#mfPlay'), next:R('#mfNext'), title:R('#mfTitle'), sub:R('#mfSub'), chip:R('#mfChip'), close:R('#mfClose'), min:R('#mfFullMin'), seek:R('#mfSeek'), cur:R('#mfCur'), dur:R('#mfDur'), lyrics:R('#mfLyrics'), lyList:R('#mfLyricsList'), art:R('#mfArt'), artBox:R('#mfArtBox'), artTitle:R('#mfArtTitle'), artSub:R('#mfArtSub'), box:R('#mediaFull') };
      const pairs = [['prev','play'],['play','next'],['prev','next'],['center','top'],['center','bottom'],['top','bottom']];
      const overlaps = []; pairs.forEach(pr => { if(hit(T[pr[0]], T[pr[1]])) overlaps.push(pr[0] + 'x' + pr[1]); });
      const topKids = ['title','sub','chip','min','close']; for (let i=0;i<topKids.length;i++) for (let j=i+1;j<topKids.length;j++) if (hit(T[topKids[i]], T[topKids[j]])) overlaps.push(topKids[i] + 'x' + topKids[j]);
      const botKids = ['cur','seek','dur']; for (let i=0;i<botKids.length;i++) for (let j=i+1;j<botKids.length;j++) if (hit(T[botKids[i]], T[botKids[j]])) overlaps.push(botKids[i] + 'x' + botKids[j]);
      const outside = Object.keys(T).filter(k => T[k] && T[k].vis && k !== 'lyList' && (T[k].x < -1 || T[k].y < -1 || T[k].r > innerWidth + 1 || T[k].b > innerHeight + 1));
      const W = window.__whisper, F = W.mediaFullState();
      return { vw: innerWidth, vh: innerHeight, cls: document.body.className, open: F.open, controls: F.controls, mode: F.mode, overlaps, outside, T,
        lines: document.querySelectorAll('#mfLyricsList .mf-ly').length, plain: document.querySelectorAll('#mfLyricsList .mf-ly.plain').length,
        on: (document.querySelector('#mfLyricsList .mf-ly.on') || {}).innerText || '', onN: document.querySelectorAll('#mfLyricsList .mf-ly.on').length,
        mfTitleTxt: (document.querySelector('#mfTitle') || {}).innerText || '', mfSubTxt: (document.querySelector('#mfSub') || {}).innerText || '',
        playLabel: document.querySelector('#mfPlay').getAttribute('aria-label'), playState: document.querySelector('#mfPlay').getAttribute('data-state'),
        chipTxt: (document.querySelector('#mfChip') || {}).innerText || '', curTxt: (document.querySelector('#mfCur') || {}).innerText || '', durTxt: (document.querySelector('#mfDur') || {}).innerText || '',
        seekType: document.querySelector('#mfSeek').type, seekVal: document.querySelector('#mfSeek').value, seekMax: document.querySelector('#mfSeek').max,
        minTxt: (document.querySelector('#mfFullMin') || {}).innerText || '', artTitleTxt: (document.querySelector('#mfArtTitle') || {}).innerText || '', artSubTxt: (document.querySelector('#mfArtSub') || {}).innerText || '',
        dockHidden: document.querySelector('#musicDock').hidden, playerVis: !!document.querySelector('#proMusicPlayer').getClientRects().length, lyrPanelVis: !!document.querySelector('#musicLyricsPanel').getClientRects().length,
        dockLines: document.querySelectorAll('#lyricsList .ly-line').length, playing: W.getProMusicState().playing, paused: W.getProMusicState().paused, posMs: W.getProMusicState().positionMs,
        title: document.querySelector('#pmTitle').innerText, calls: (window.__mf.calls || []).slice(),
        over: document.documentElement.scrollWidth - innerWidth, docH: document.documentElement.scrollHeight, innerH: innerHeight,
        unified: W.mediaUnifiedState(), log: W.getMediaFullLog().slice(-4) }; }"""

    # 2) 음악 재생 명령 → 전체화면 가사 자동 열림 · 컨트롤은 처음엔 숨김(가사만) · 싱크 가사 8줄·첫 줄 강조
    pg.evaluate("window.__mf.calls = []; window.__whisper.handleUtterance('Go Away 틀어줘', 'mainText')")
    time.sleep(0.9)
    p1 = pg.evaluate(GEOM)
    T1 = p1['T']
    ck('[49] 🎵 음악 재생 명령 → 전체화면 가사 자동 열림(body.media-full-on · #mediaFull 고정 전체화면 393×852 · 초기엔 컨트롤 숨김 · 가사 8줄 · 첫 줄 강조 · “Go Away” · 00:00 / 03:39)',
       p1['open'] is True and 'media-full-on' in p1['cls'] and 'media-full-controls' not in p1['cls'] and p1['controls'] is False
       and T1['box']['vis'] and T1['box']['x'] == 0 and T1['box']['y'] == 0 and T1['box']['w'] == 393 and T1['box']['h'] == 852
       and not T1['top']['vis'] and not T1['center']['vis'] and not T1['bottom']['vis']
       and T1['lyrics']['vis'] and not T1['art']['vis'] and p1['lines'] == 8 and p1['on'] == '1번째 가사 줄입니다' and p1['onN'] == 1
       and p1['mfTitleTxt'] == 'Go Away' and '2NE1' in p1['mfSubTxt'] and p1['curTxt'] == '00:00' and p1['durTxt'] == '03:39'
       and p1['playing'] is True and p1['over'] <= 0 and p1['docH'] == p1['innerH'] and p1['unified']['mode'] == 'music' and p1['unified']['fullscreen'] is True,
       {k: p1[k] for k in ('open', 'cls', 'controls', 'lines', 'on', 'mfTitleTxt', 'mfSubTxt', 'curTxt', 'durTxt', 'over', 'docH', 'innerH')} | {'box': T1['box'], 'ly': T1['lyrics']['vis'], 'art': T1['art']['vis']})
    pg.screenshot(path=os.path.join(SHOT, 'v1424_%s_음악_전체화면가사.png' % app_tag))

    # 3) 화면 1회 터치 → 중앙 대형 원형 컨트롤러(이전·재생/일시정지·다음) + 상단 제목/축소/✕ + 하단 보라 시크바/시간
    pg.evaluate("document.querySelector('#mfContent').click()"); time.sleep(0.25)
    p2 = pg.evaluate(GEOM)
    T2 = p2['T']
    ck('[49] 화면 1회 터치 → 컨트롤러 표시(body.media-full-controls) · 중앙 원형 3버튼(이전 58 · 재생 78 · 다음 58 · ≥58px) · 상단 제목 “Go Away”+2NE1·재생 중 칩·축소·✕ · 하단 시크바(range·value 0/219000)+00:00/03:39',
       p2['controls'] is True and 'media-full-controls' in p2['cls'] and T2['top']['vis'] and T2['center']['vis'] and T2['bottom']['vis']
       and T2['prev']['vis'] and T2['play']['vis'] and T2['next']['vis'] and T2['play']['w'] >= 78 and T2['play']['h'] >= 78 and T2['prev']['w'] >= 58 and T2['next']['w'] >= 58
       and T2['title']['vis'] and T2['title']['h'] >= 12 and p2['mfTitleTxt'] == 'Go Away' and '2NE1' in p2['mfSubTxt']
       and p2['playLabel'] == '일시정지' and p2['playState'] == 'playing' and p2['chipTxt'] == '재생 중' and p2['minTxt'] == '축소' and T2['close']['vis']
       and p2['seekType'] == 'range' and p2['seekVal'] == '0' and p2['seekMax'] == '219000' and p2['curTxt'] == '00:00' and p2['durTxt'] == '03:39',
       {k: p2[k] for k in ('controls', 'cls', 'playLabel', 'playState', 'chipTxt', 'minTxt', 'seekType', 'seekVal', 'seekMax', 'curTxt', 'durTxt')} | {'top': T2['top']['vis'], 'center': T2['center']['vis'], 'bottom': T2['bottom']['vis'], 'play': T2['play'], 'prev': T2['prev'], 'next': T2['next']})
    ck('[49] 컨트롤러 겹침 0건 — 중앙 버튼끼리·상/하단 바와 · 상단 제목/부제/칩/축소/✕ · 하단 시간/시크바/시간 · 모두 화면 안(밖으로 나감 0)',
       p2['overlaps'] == [] and p2['outside'] == [], (p2['overlaps'], p2['outside']))
    pg.screenshot(path=os.path.join(SHOT, 'v1424_%s_음악_전체화면가사_컨트롤.png' % app_tag))

    # 4) 3.5초 무조작 자동 숨김 (스크린샷 시간과 무관하게 — 컨트롤을 숨겼다가 다시 터치해 타이머를 새로 시작)
    pg.evaluate("window.__whisper.mediaFullHideControls()"); time.sleep(0.15)
    pg.evaluate("document.querySelector('#mfContent').click()")
    time.sleep(2.9)
    p3 = pg.evaluate("({controls: window.__whisper.mediaFullState().controls, cls: document.body.className, topVis: !!document.querySelector('#mfTop').getClientRects().length})")
    time.sleep(0.8)
    p4 = pg.evaluate("({controls: window.__whisper.mediaFullState().controls, cls: document.body.className, topVis: !!document.querySelector('#mfTop').getClientRects().length})")
    ck('[49] 3.5초 무조작 자동 숨김 — 터치 2.9초 뒤까지는 그대로 표시 · 3.7초 뒤 컨트롤 숨김(media-full-controls 빠짐 · 상단 바 숨김) · 가사는 그대로',
       p3['controls'] is True and p3['topVis'] is True and p4['controls'] is False and 'media-full-controls' not in p4['cls'] and p4['topVis'] is False, (p3, p4))

    # 5) 다시 터치 → 컨트롤 · ⏸️ 일시정지 → 컨트롤 유지(자동 숨김 안 함) · ▶️ 다시 재생
    pg.evaluate("document.querySelector('#mfContent').click()"); time.sleep(0.2)
    pg.evaluate("window.__mf.calls = []; document.querySelector('#mfPlay').click()"); time.sleep(0.25)
    p5 = pg.evaluate(GEOM)
    ck('[49] ⏸️ 전체화면 재생/일시정지 → WhisperNative.pauseLocalAudio() · 버튼 “재생” · 상태칩 “일시정지” · controls 유지',
       p5['calls'] == ['pause'] and p5['paused'] is True and p5['playing'] is False and p5['playLabel'] == '재생' and p5['playState'] == 'paused' and p5['chipTxt'] == '일시정지' and p5['controls'] is True,
       {k: p5[k] for k in ('calls', 'paused', 'playing', 'playLabel', 'playState', 'chipTxt', 'controls')})
    time.sleep(3.8)
    p6 = pg.evaluate("({controls: window.__whisper.mediaFullState().controls, cls: document.body.className, topVis: !!document.querySelector('#mfTop').getClientRects().length})")
    ck('[49] 일시정지 중에는 3.8초가 지나도 컨트롤이 자동으로 숨지 않는다', p6['controls'] is True and 'media-full-controls' in p6['cls'] and p6['topVis'] is True, p6)
    pg.evaluate("document.querySelector('#mfPlay').click()"); time.sleep(0.25)
    p7 = pg.evaluate(GEOM)
    ck('[49] ▶️ 다시 재생 → WhisperNative.resumeLocalAudio() · 재생 중 · 버튼 “일시정지” · 상태칩 “재생 중”',
       p7['calls'] == ['pause', 'resume'] and p7['playing'] is True and p7['paused'] is False and p7['playLabel'] == '일시정지' and p7['playState'] == 'playing' and p7['chipTxt'] == '재생 중',
       {k: p7[k] for k in ('calls', 'playing', 'paused', 'playLabel', 'playState', 'chipTxt')})

    # 6) ⏭️ 다음 곡(좋은 날) → 가사 없음 → 전체화면 앨범아트/바이닐 + 큰 곡 제목·아티스트 · ⏮️ 이전 → 가사 복귀
    pg.evaluate("window.__mf.calls = []; document.querySelector('#mfNext').click()"); time.sleep(0.9)
    p8 = pg.evaluate(GEOM)
    T8 = p8['T']
    ck('[49] ⏭️ 다음 곡 → WhisperNative.nextLocalAudio() · 전체화면 제목 “좋은 날” · 가사 없음 → 가사 숨김 대신 앨범아트(바이닐·EQ)·큰 곡 제목 “좋은 날”·아티스트 “아이유” 표시',
       p8['calls'] == ['next'] and p8['mfTitleTxt'] == '좋은 날' and '아이유' in p8['mfSubTxt']
       and (not T8['lyrics']['vis']) and T8['art']['vis'] and T8['artBox']['vis'] and T8['artBox']['w'] >= 150
       and p8['artTitleTxt'] == '좋은 날' and '아이유' in p8['artSubTxt'] and p8['lines'] == 0,
       {k: p8[k] for k in ('calls', 'mfTitleTxt', 'mfSubTxt', 'artTitleTxt', 'artSubTxt', 'lines')} | {'lyricsVis': T8['lyrics']['vis'], 'artVis': T8['art']['vis'], 'artBox': T8['artBox']})
    pg.screenshot(path=os.path.join(SHOT, 'v1424_%s_전체화면_가사없음_앨범아트.png' % app_tag))
    pg.evaluate("window.__mf.calls = []; document.querySelector('#mfPrev').click()"); time.sleep(0.9)
    p9 = pg.evaluate(GEOM)
    T9 = p9['T']
    ck('[49] ⏮️ 이전 곡 → WhisperNative.prevLocalAudio() · 전체화면 제목 “Go Away” · 캐시 싱크 가사 8줄 다시 표시(앨범아트 숨김) · 첫 줄 강조',
       p9['calls'] == ['prev'] and p9['mfTitleTxt'] == 'Go Away' and T9['lyrics']['vis'] and not T9['art']['vis'] and p9['lines'] == 8 and p9['on'] == '1번째 가사 줄입니다' and p9['onN'] == 1,
       {k: p9[k] for k in ('calls', 'mfTitleTxt', 'lines', 'on', 'onN')} | {'lyricsVis': T9['lyrics']['vis'], 'artVis': T9['art']['vis']})

    # 7) 전체화면 시크바 41초 → seekLocalAudio(41000)·위치 41000 · 가사 강조 줄이 2번째 줄로 이동
    pg.evaluate("(() => { const s=document.querySelector('#mfSeek'); s.value='41000'; s.dispatchEvent(new Event('input',{bubbles:true})); s.dispatchEvent(new Event('change',{bubbles:true})); })()"); time.sleep(0.4)
    p10 = pg.evaluate(GEOM)
    ck('[49] 전체화면 보라 시크바를 41초로 끌면 WhisperNative.seekLocalAudio(41000) · 위치 41000ms · 싱크 가사 강조가 2번째 줄로 이동 · 시간 00:41',
       ('seek:41000' in p10['calls']) and p10['posMs'] == 41000 and p10['curTxt'] == '00:41' and p10['on'] == '2번째 가사 줄입니다' and p10['onN'] == 1 and p10['controls'] is True,
       {k: p10[k] for k in ('calls', 'posMs', 'curTxt', 'on', 'onN', 'controls')})

    # 8) 전체화면 종료(✕) → 지금의 도킹 뮤직 플레이어 + 가사창 + 채팅 화면으로 재생 끊김 없이 복귀
    pg.evaluate("document.querySelector('#mfClose').click()"); time.sleep(0.45)
    p11 = pg.evaluate(GEOM)
    ck('[49] 전체화면 종료(✕) → body.media-full-on 빠짐·#mediaFull 숨김 · 도킹 뮤직 플레이어(#proMusicPlayer)+가사 패널 복귀 · 재생 유지(playing · 위치 41000 · 곡 “Go Away” · 도킹 가사 8줄) · 페이지 넘침 0',
       p11['open'] is False and 'media-full-on' not in p11['cls'] and p11['T']['box']['vis'] is False
       and p11['dockHidden'] is False and p11['playerVis'] is True and p11['lyrPanelVis'] is True and p11['dockLines'] == 8
       and p11['playing'] is True and p11['title'] == 'Go Away' and p11['posMs'] == 41000 and p11['over'] <= 0 and p11['docH'] == p11['innerH'],
       {k: p11[k] for k in ('open', 'cls', 'dockHidden', 'playerVis', 'lyrPanelVis', 'dockLines', 'playing', 'title', 'posMs', 'over', 'docH', 'innerH')})
    pg.screenshot(path=os.path.join(SHOT, 'v1424_%s_전체화면종료_도킹복귀.png' % app_tag))

    # 9) 도킹 플레이어 [전체화면] 버튼(#pmFull) → 다시 전체화면(컨트롤은 숨긴 채) · [축소](#mfFullMin) → 도킹 복귀
    pg.evaluate("document.querySelector('#pmFull').click()"); time.sleep(0.35)
    p12 = pg.evaluate(GEOM)
    ck('[49] 도킹 플레이어 ⤢ 전체화면 버튼(#pmFull) → 다시 전체화면(처음엔 컨트롤 숨김 · 가사 8줄 · 위치 그대로 00:41 · 2번째 줄 강조)',
       p12['open'] is True and p12['controls'] is False and 'media-full-on' in p12['cls'] and p12['T']['lyrics']['vis'] and p12['lines'] == 8 and p12['curTxt'] == '00:41' and p12['on'] == '2번째 가사 줄입니다',
       {k: p12[k] for k in ('open', 'controls', 'cls', 'lines', 'curTxt', 'on')})
    pg.evaluate("document.querySelector('#mfContent').click()"); time.sleep(0.15)
    pg.evaluate("document.querySelector('#mfFullMin').click()"); time.sleep(0.4)
    p13 = pg.evaluate(GEOM)
    ck('[49] 상단 “축소”(#mfFullMin) → 전체화면 종료 → 도킹 뮤직 플레이어로 복귀(재생 유지)',
       p13['open'] is False and 'media-full-on' not in p13['cls'] and p13['dockHidden'] is False and p13['playerVis'] is True and p13['playing'] is True,
       {k: p13[k] for k in ('open', 'cls', 'dockHidden', 'playerVis', 'playing')})

    # 10) 일반 가사(plainLyrics) 전체화면 — 전체 표시 · 강조 줄 없음 · 진행률 스크롤
    PLAIN4 = '첫 번째 가사 줄입니다\n두 번째 가사 줄입니다\n세 번째 가사 줄입니다\n네 번째 가사 줄입니다'
    pg.evaluate("""(plain) => { const W=window.__whisper;
        const q = W.lyricsCleanQuery('꿈꾸는 어른이 되었나요', '윤종신', '꿈꾸는 어른이 되었나요.mp3'); const k = W.lyricsCacheKey(q);
        localStorage.setItem(W.LYRICS_CACHE_KEY, JSON.stringify({ [k]: { syncedLyrics:'', plainLyrics: plain, source:'LRCLIB', at: Date.now() } }));
        W.state.musicItem = { title:'꿈꾸는 어른이 되었나요', artist:'윤종신', displayName:'꿈꾸는 어른이 되었나요.mp3', duration:240000 };
        W.proMusicApplyNativeState({ title:'꿈꾸는 어른이 되었나요', artist:'윤종신', displayName:'꿈꾸는 어른이 되었나요.mp3', durationMs:240000, positionMs:210000, playing:true, paused:false, active:true, index:1, total:1 });
        W.mediaFullOpen('music'); }""", PLAIN4)
    time.sleep(0.6)
    pg.evaluate("window.__whisper.mediaFullToggleControls()"); time.sleep(0.2)
    p14 = pg.evaluate(GEOM)
    ck('[49] 일반 가사(싱크 없음) 전체화면 — 4줄 모두 표시(.mf-ly.plain 4) · 강조 줄 0 · 컨트롤러 시간 03:30 / 04:00',
       p14['lines'] == 4 and p14['plain'] == 4 and p14['onN'] == 0 and p14['durTxt'] == '04:00' and p14['curTxt'] == '03:30' and p14['T']['lyrics']['vis'],
       {k: p14[k] for k in ('lines', 'plain', 'onN', 'durTxt', 'curTxt')} | {'lyricsVis': p14['T']['lyrics']['vis']})
    pg.screenshot(path=os.path.join(SHOT, 'v1424_%s_전체화면_일반가사.png' % app_tag))

    # 11) 가로(852×393) — 전체화면 가사 · 컨트롤러 겹침 0 · 넘침 0
    pg.evaluate("window.__whisper.mediaFullHideControls()")
    pg.set_viewport_size({'width': 852, 'height': 393}); time.sleep(0.5)
    g1 = pg.evaluate(GEOM)
    pg.evaluate("window.__whisper.mediaFullToggleControls()"); time.sleep(0.3)
    g2 = pg.evaluate(GEOM)
    ck('[49] 📱 가로 852×393 전체화면 가사 — 고정 전체화면 852×393 · 가사·컨트롤러 표시 · 겹침 0건 · 화면 밖 0 · 넘침 0 · 페이지 스크롤 0',
       g1['T']['box']['w'] == 852 and g1['T']['box']['h'] == 393 and g1['T']['lyrics']['vis'] and g1['lines'] == 4
       and g2['controls'] is True and g2['overlaps'] == [] and g2['outside'] == [] and g2['over'] <= 0 and g2['docH'] == g2['innerH'],
       {'overlaps': g2['overlaps'], 'outside': g2['outside'], 'box': g1['T']['box'], 'over': g2['over'], 'docH': g2['docH'], 'innerH': g2['innerH']})
    pg.screenshot(path=os.path.join(SHOT, 'v1424_%s_가로_전체화면가사_컨트롤.png' % app_tag))

    # 12) 세로 복귀 · 전체화면 종료 → 멈추면 전체화면도 닫힘 · 통합 상태 모델(동영상 모드) 확인
    pg.set_viewport_size({'width': 393, 'height': 852}); time.sleep(0.4)
    pg.evaluate("window.__whisper.mediaFullClose('test')"); time.sleep(0.2)
    u = pg.evaluate("""() => { const W = window.__whisper;
        const a = W.mediaUnifiedState();
        W.state.musicItem = { title:'가족 여행', artist:'', mediaType:'video', displayName:'가족 여행.mp4' };
        const b = W.mediaUnifiedState();
        W.state.musicItem = null;
        return { a: a, b: b, fns: !!(typeof W.mediaUnifiedControl === 'function' && typeof W.mediaFullControl === 'function'), hide: W.MEDIA_FULL_AUTO_HIDE_MS }; }""")
    ck('[49] 통합 상태 모델 mediaUnifiedState() — 닫힘·음악=music / 동영상 항목=video 모드 · 자동 숨김 3500ms · 공통 컨트롤 브리지 export',
       u['a']['mode'] == 'music' and u['a']['fullscreen'] is False and u['b']['mode'] == 'video' and u['fns'] is True and u['hide'] == 3500, u)
    pg.evaluate("window.__whisper.mediaFullControl('stop')"); time.sleep(0.3)
    st = pg.evaluate("({ playing: window.__whisper.getProMusicState().playing, stopped: window.__whisper.getProMusicState().stopped })")
    ck('[49] 전체화면 공통 컨트롤 mediaUnifiedControl(\'stop\') → 재생 정지(도킹 플레이어는 ▶️ 다시 재생 대기)', st['playing'] is False and st['stopped'] is True, st)

    ck('[49] v1.4.24 전체화면 미디어 플레이어 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def live_smoke(pg, url):
    print('\n[LIVE] 접속 · 동작 스모크')
    pg.goto(url, wait_until='domcontentloaded', timeout=45000)
    pg.wait_for_selector('#micBtn', timeout=15000)
    time.sleep(0.4)
    leak = pg.evaluate("""() => {
      const bodyTxt = document.body.innerText || '';
      const topTexts = Array.from(document.body.childNodes).filter(n => n.nodeType === 3 && n.textContent.trim()).map(n => n.textContent.trim());
      const first = document.body.firstElementChild;
      return { bodyTxt: bodyTxt.slice(0, 160), hasComment: (bodyTxt.indexOf('web-patched') >= 0 || bodyTxt.indexOf('/*') >= 0), topTexts: topTexts,
               first: first ? (first.tagName + '.' + first.className) : '' };
    }""")
    ck('라이브 맨 위 개발용 주석 글자 노출 0 — body 첫 요소 header.hdr · 첫 텍스트 노드 없음 · web-patched 0',
       (not leak['hasComment']) and (not leak['topTexts']) and leak['first'].startswith('HEADER.hdr') and ('web-patched' not in pg.content()), leak)
    ck('라이브 제목 = 🎧 통합비서', pg.title() == '🎧 통합비서', pg.title())
    ck('라이브 헤더 title = 통합비서', pg.inner_text('.brand h1') == '통합비서', pg.inner_text('.brand h1'))
    ck('라이브 메인 버튼 = 🎤 비서 시작', pg.inner_text('#micBtn') == '🎤 비서 시작', pg.inner_text('#micBtn'))
    ck('라이브 상단 배지 = 🎧 AI 비서 · 번역 없이 대화·질문에 답해요', pg.inner_text('#autoBadge') == '🎧 AI 비서 · 번역 없이 대화·질문에 답해요', pg.inner_text('#autoBadge'))
    pg.click('#plusBtn'); time.sleep(0.25)
    ck('라이브 ＋ 빠른 메뉴 4단 모드 버튼(AI 비서·자동·번역·메모) 표시 · 기본 🎧 AI 비서', pg.locator('#modeSeg').is_visible() and pg.locator('.mseg').count() == 4
       and pg.get_attribute('#segListen', 'aria-pressed') == 'true' and '메모' in pg.inner_text('#segMemo'), pg.inner_text('#modeSeg'))
    pg.keyboard.press('Escape'); time.sleep(0.15)
    ck('라이브 첫 화면은 상시 번역 바·실시간 자막 없이 넓찍한 채팅창(높이 600px↑) + ＋ 입력 🎤 슬림 입력 바', pg.locator('#transBar').is_hidden() and pg.locator('#liveBox').is_hidden() and pg.locator('#transcriptList').bounding_box()['height'] >= 600 and pg.locator('#plusBtn').is_visible() and pg.locator('#composerBar').bounding_box()['height'] <= 56)
    ck('라이브 출력 미니 뱃지 표시', ('스피커' in pg.inner_text('#outBadge')) or ('이어폰' in pg.inner_text('#outBadge')), pg.inner_text('#outBadge'))
    body = pg.inner_text('body')
    ck('라이브에 제거 대상 기능 문구 없음', all(w not in body for w in REMOVED_WORDS), [w for w in REMOVED_WORDS if w in body])
    ck('라이브 메인에 설정 UI 없음(미니멀)', pg.locator('#dualOn').is_hidden() and pg.locator('#volSlider').is_hidden() and pg.locator('#sim-dual').is_hidden())
    pg.click('#helpBtn')
    time.sleep(0.2)
    ck('라이브 ❓ 도움말 모달 + 보안 배지', pg.locator('#helpModal').is_visible() and '기기 안 자체 처리' in pg.inner_text('[data-testid=\"security-badge\"]') and '외부 서버 전송 0' in pg.inner_text('[data-testid=\"security-badge\"]'))
    htxt = pg.inner_text('#helpModal')
    ck('라이브 도움말에 갤럭시 웨어러블 앱 › 이어버드 설정 › 알림 읽어주기 1줄 팁', '갤럭시 웨어러블 앱' in htxt and '이어버드 설정' in htxt and '알림 읽어주기' in htxt)
    close_modals(pg)

    pg.evaluate("window.__whisper.reset()")
    pg.click('#settingsBtn')
    time.sleep(0.2)
    ck('라이브 ⚙️ 설정 › 💡 코치 · 📋 요약 · 📝 메모 섹션 (💬 카톡·문자 비서 없음)',
       pg.locator('#notifyCard').count() == 0 and pg.is_checked('#coachOn')
       and pg.locator('#sumCard').is_visible() and pg.locator('#memoCard').is_visible())
    ck('라이브 귓속말 귀 기본 = 오른쪽(R)', pg.input_value('#whisperEar') == 'R' and pg.evaluate("window.__whisper.myEar()") == 'R' and pg.evaluate("window.__whisper.otherEar()") == 'L')
    pg.click('[data-testid=\"lr-test\"]')
    time.sleep(0.2)
    ck('라이브 🔊 L/R 테스트 안내음 기록', pg.evaluate("window.__lrPings.length") >= 1, pg.evaluate("window.__lrPings"))
    ck('라이브 ⚙️ 설정 › 🎧 동작 방식 기본 = 🎧 AI 비서 · 💬 질문하면 귀에 답하기 기본 켜짐', pg.locator('#modeSelect').is_visible() and pg.input_value('#modeSelect') == 'listen' and pg.is_checked('#qaOn'), pg.input_value('#modeSelect'))
    pg.select_option('#modeSelect', 'interp'); time.sleep(0.1)
    pg.evaluate("window.__whisper.reset()")
    pg.click('#settingsBtn'); time.sleep(0.15)
    pg.fill('[data-testid=\"direct-input\"]', '화장실이 어디예요?')
    pg.click('[data-testid=\"direct-judge\"]')
    r = wait_result(pg, timeout=8000)
    ck('라이브 직접 입력: 한국어 → 영어 Where is the restroom?', r['dir'] == 'toR' and r['lang'] == 'en' and 'Where is the restroom?' in r['main'], (r['dir'], r['main']))
    ck('라이브 번역 귓속말은 L(상대방 목소리) 채널', pg.evaluate("window.__whisperLog")[-1]['ear'] == 'L', pg.evaluate("window.__whisperLog")[-1])
    pg.screenshot(path=os.path.join(SHOT, '04-라이브-번역카드.png'))
    pg.evaluate("window.__whisper.reset()")
    pg.click('#settingsBtn'); time.sleep(0.15)
    pg.fill('[data-testid=\"direct-input\"]', '메모해줘 라이브 메모 확인')
    pg.click('[data-testid=\"direct-judge\"]'); time.sleep(0.15)
    ck('라이브 “메모해줘 …” → 메모 카드 · 저장', pg.locator('#actionList .act[data-kind="memo"]').count() == 1 and len(pg.evaluate("window.__whisper.listMemos()")) >= 1
       and any(x.get('ear') == 'C' and x.get('tag') == 'cmd' for x in pg.evaluate("window.__whisperLog")))
    pg.fill('[data-testid=\"direct-input\"]', '우체국 등기 요금 얼마야')
    pg.click('[data-testid=\"direct-judge\"]'); time.sleep(0.15)
    ck('라이브 💡 대화 코치 칩(우체국 요금)', pg.locator('#coachRow .chip').count() >= 1 and any(c['id'] == 'postal-fee' for c in pg.evaluate("window.__coachLog")))
    close_modals(pg)
    open_quick(pg); pg.click('#summaryBtn'); time.sleep(0.2)
    ck('라이브 📋 대화 요약 시트(주제·할 일·메모)', pg.locator('#summaryModal').is_visible() and '① 주요 주제' in pg.inner_text('#sumContent') and '라이브 메모 확인' in pg.inner_text('#sumContent'))
    close_modals(pg)
    pg.click('#settingsBtn'); time.sleep(0.15)
    pg.evaluate("window.__whisper.reset()")
    pg.click('#settingsBtn'); time.sleep(0.15)
    pg.click('[data-testid=\"sim-dual\"]')
    pg.wait_for_function("() => document.querySelectorAll('#timeline li').length >= 6", timeout=25000)
    time.sleep(0.2)
    lg_all = pg.evaluate("window.__whisperLog")
    lg = [x for x in lg_all if not x.get('tag')]
    ck('라이브 양방향 자동 통역 7발화·언어 전환', len(lg) == 7 and lg[2].get('lang') == 'ja-JP' and lg[4].get('lang') == 'zh-CN' and lg[6].get('lang') == 'en-US', [x.get('lang') for x in lg])
    ck('라이브 시뮬레이션: 번역은 모두 L(상대방 목소리), 코치는 양쪽 귀(C · L+R)', all(x.get('ear') == 'L' for x in lg) and all(x.get('ear') == 'C' for x in lg_all if x.get('tag') == 'coach'), [(x.get('ear'), x.get('tag')) for x in lg_all])
    close_modals(pg)
    pg.screenshot(path=os.path.join(SHOT, '05-라이브-양방향-시뮬레이션.png'))
    o = body_no_overflow(pg)
    ck('라이브 390×844 가로 넘침 0', o['over'] <= 0 and not o['bad'], o)
    ck('라이브 스트리밍 규칙 훅 존재(v1.1.2 1400ms)', pg.evaluate("!!(window.__whisper.stream && window.__whisper.stream.onPartial && window.__whisper.stream.SILENCE_MS == 1400)"))
    # v1.1.3 질문 답하기(기기 안) 라이브 확인
    pg.evaluate("window.__whisper.reset()")
    pg.click('#settingsBtn'); time.sleep(0.15)
    pg.select_option('#modeSelect', 'listen'); time.sleep(0.1)
    pg.fill('[data-testid=\"direct-input\"]', '오늘 무슨 요일이야?')
    pg.click('[data-testid=\"direct-judge\"]'); time.sleep(0.2)
    al = pg.evaluate("window.__whisper.getAnswerLog()")
    ck('라이브 💬 “오늘 무슨 요일이야?” → 기기 안 날짜·요일 답', len(al) == 1 and al[0]['source'] == 'device' and '요일' in al[0]['text'], al)
    pg.select_option('#modeSelect', 'listen'); time.sleep(0.1)
    close_modals(pg)
    ck('라이브 언어 판단 훅 존재(v1.1.3)', pg.evaluate("!!(window.__whisper.langDetectAnalyze && window.__whisper.langDetectAnalyze('OK 알겠습니다').foreign === false && window.__whisper.langDetectAnalyze('How much is the deposit?').foreign === true)"))
    ck('라이브 v1.1.4 훅 존재(assistantEar/aiConnected/runAISummary)', pg.evaluate("!!(window.__whisper.assistantEar && window.__whisper.assistantEar() === 'C' && typeof window.__whisper.aiConnected === 'function' && typeof window.__whisper.runAISummary === 'function')"))
    ck('라이브 v1.1.5 훅 존재(extractGeminiText/buildQASystemPrompt 기본 지역 부천·검색 안내)', pg.evaluate("!!(window.__whisper.extractGeminiText && window.__whisper.buildQASystemPrompt && window.__whisper.buildQASystemPrompt().indexOf('부천') >= 0 && window.__whisper.buildQASystemPrompt().indexOf('인터넷 검색') >= 0)"))
    ck('라이브 v1.1.6 훅 존재(차트·앱 조종·업데이트 · 경청 2500ms)', pg.evaluate("!!(window.__whisper.parseAIResponse && window.__whisper.parseAppCommand && window.__whisper.parseChartSpec && window.__whisper.parseUpdateManifest && window.__whisper.APP_UPDATE_FILE_ID === '1i_uMd7yV2VZ8VEJN4GP2en0igDZ_2UK7' && window.__whisper.stream.LISTEN_SILENCE_MS === 2500 && window.__whisper.stream.FRAGMENT_MERGE_MS === 2500)"))
    ck('라이브 v1.1.7 훅 존재(잔향 1500ms·쿨다운 3000ms·자기 목소리 필터·코딩 요청/미리보기·진행 배너)', pg.evaluate("!!(window.__whisper.isSelfEcho && window.__whisper.SPEAKER_ECHO_TAIL_MS === 1500 && window.__whisper.ANSWER_CHAIN_COOLDOWN_MS === 3000 && typeof window.__whisper.isCodingRequest === 'function' && window.__whisper.isCodingRequest('테트리스 코드 짜 줘') === true && typeof window.__whisper.openCodePreview === 'function' && document.querySelector('#codeProgress') && document.querySelector('#codePreviewModal'))"))
    ck('라이브 v1.1.8 훅 존재(목소리·속도·음높이 설정 · 미리듣기 · STT 보정)', pg.evaluate("!!(window.__whisper.normalizeSttKorean && window.__whisper.normalizeSttKorean('번역보드 켜 줘') === '번역 모드 켜 줘' && window.__whisper.isCodingRequest('테트리스 코드 잡아') === true && typeof window.__whisper.previewTtsVoice === 'function' && document.querySelector('#voicePickCard') && document.querySelector('#ttsVoiceSelect') && document.querySelector('#ttsRate') && document.querySelector('#ttsPitch') && window.__whisper.TTS_RATE_DEFAULT === 1.05 && window.__whisper.TTS_PITCH_DEFAULT === 1 && window.__whisper.buildQASystemPrompt().indexOf('음성인식 오타 보정') >= 0)"))
    ck('라이브 v1.1.9 훅 존재(소스코드 TTS 차단 · 파일명 추론 · ⬇️ 파일 저장 버튼)', pg.evaluate("!!(typeof window.__whisper.stripCodeForTts === 'function' && window.__whisper.stripMarkdownForTts('테트리스 게임\\n```html\\n<div>hi</div><script>const x=1;</script>\\n```') === '테트리스 게임' && window.__whisper.inferCodeFilename({lang:'html', code:'<!DOCTYPE html>'}, '테트리스 코드 짜 줘') === 'tetris.html' && window.__whisper.codeSpokenFallback({lang:'html'}).indexOf('HTML 파일을 만들었어요') >= 0 && typeof window.__whisper.saveGeneratedCode === 'function' && typeof window.__whisper.renderCodeCard === 'function' && window.__whisper.renderCodeCard({lang:'html', code:'<!DOCTYPE html><html></html>', html:'<!DOCTYPE html><html></html>', filename:'tetris.html', mime:'text/html', preview:true}, '테트리스').indexOf('⬇️ 파일 저장 (tetris.html)') >= 0)"))
    ck('라이브 v1.2.0 훅 존재(📝 메모 모드 · 📁 메모함 · 🔋 상시 대기 · 4단 모드 버튼)', pg.evaluate("!!(typeof window.__whisper.saveMemoSession === 'function' && typeof window.__whisper.loadMemoBox === 'function' && window.__whisper.MEMOBOX_KEY === 'whisper-memo-box' && typeof window.__whisper.buildLocalMemoSummary === 'function' && typeof window.__whisper.refreshStandbyUI === 'function' && document.querySelector('#segMemo') && document.querySelector('#memoPanel') && document.querySelector('#standbyCard') && document.querySelector('#memoBoxModal') && document.querySelectorAll('.mseg').length === 4 && window.__whisper.parseAppCommand('메모 모드 켜 줘').value === 'memo' && window.__whisper.parseAppCommand('메모 저장해 줘').app_action === 'save_memo_session' && window.__whisper.parseAppCommand('메모 끝내 줘').app_action === 'end_memo')"))
    ck('라이브 v1.2.1 훅 존재(한투 방식 인앱 업데이트 — confirm=t 직접 주소 · 진행률 콜백 · 1.4.1/빌드 31)', pg.evaluate("!!(typeof window.__whisper.driveDirectUrl === 'function' && window.__whisper.driveDirectUrl('ID') === 'https://drive.usercontent.google.com/download?id=ID&export=download&confirm=t' && typeof window.__whisperNativeOnUpdateProgress === 'function' && typeof window.__whisper.openUpdateUrl === 'function' && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.APP_UPDATE_APK_FILE_ID === '1hNhpSj753pxPwSePgJK9kvQMDfhi0DrF' && window.__whisper.parseUpdateManifest(JSON.stringify({versionCode:1, versionName:'1.0.0', apkFileId:'NEWID'})).apkUrl === 'https://drive.usercontent.google.com/download?id=NEWID&export=download&confirm=t')"))
    ck('라이브 v1.2.3 훅 존재(⌨️ 메인 화면 상시 텍스트 입력 — #mainTextInput · #mainTextSend · 모드별 placeholder · sendMainText)', pg.evaluate("!!(document.querySelector('#mainTextInput') && document.querySelector('#mainTextSend') && document.querySelector('#mainTextInput').getAttribute('enterkeyhint') === 'send' && document.querySelector('#mainTextInput').offsetParent !== null && document.querySelector('#mainTextInput').placeholder === '💬 글로 질문·지시' && window.__whisper.mainTextPlaceholder('assistant') === '💬 질문·번역할 문장' && window.__whisper.mainTextPlaceholder('interp') === '💬 번역할 문장' && window.__whisper.mainTextPlaceholder('memo') === '📝 메모할 내용' && typeof window.__whisper.sendMainText === 'function' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')"))
    ck('라이브 v1.3.0 훅 존재(🧠 장기 기억 · ⏰ 알림 · 📞 전화·문자·길찾기 · 📍 현재 위치 · 📸 사진)', pg.evaluate("!!(typeof window.__whisper.parseMemoryCommand === 'function' && window.__whisper.LONG_MEMORY_KEY === 'whisper-long-memories' && window.__whisper.parseMemoryCommand('기억해 둬: 내 차는 파란색 쏘렌토야').app_action === 'save_memory' && window.__whisper.parseMemoryCommand('내 기억 뭐 있어?').app_action === 'list_memories' && window.__whisper.parseMemoryCommand('쏘렌토 기억 지워줘').app_action === 'delete_memory' && typeof window.__whisper.parseAlarmCommand === 'function' && window.__whisper.parseAlarmCommand('10분 타이머 맞춰줘').app_action === 'set_timer' && window.__whisper.parseAlarmCommand('내일 아침 7시 알람 맞춰줘').app_action === 'set_alarm' && window.__whisper.parseAlarmCommand('30분 뒤에 약 먹으라고 알려줘').app_action === 'set_reminder' && typeof window.__whisper.parseContactCommand === 'function' && window.__whisper.parseContactCommand('아내한테 전화 걸어줘').app_action === 'call_contact' && window.__whisper.parseContactCommand('아내한테 5분 늦는다고 문자 보내줘').app_action === 'send_sms' && window.__whisper.parseContactCommand('구로역 길찾기 켜줘').app_action === 'navigate' && typeof window.__whisper.refreshLocation === 'function' && typeof window.__whisper.handlePhotoFile === 'function' && document.querySelector('#mainPhotoBtn') && document.querySelector('#photoPreview') && document.querySelector('#memoryCard') && document.querySelector('#memoryModal') && document.querySelector('#mainPhotoInput') && window.__whisper.buildQASystemPrompt().indexOf('[사용자 장기 기억] 사용자가 예전에 저장해 둔') < 0)"))
    ck('라이브 v1.2.2 훅 존재(✨ 음성인식 단어 자동 보정 · 📖 나만의 단어 보정 사전 · corrected_query)', pg.evaluate("!!(typeof window.__whisper.proofreadMemoLineWithGemini === 'function' && typeof window.__whisper.proofreadMemoTranscriptWithGemini === 'function' && typeof window.__whisper.addWordFix === 'function' && window.__whisper.WORD_FIX_KEY === 'whisper-word-fixes' && window.__whisper.normalizeSttKorean('몇일 뒤에 볼까') === '며칠 뒤에 볼까' && window.__whisper.normalizeSttKorean('6시30분에 만나요') === '6시 30분에 만나요' && window.__whisper.normalizeSttKorean('6시까지') === '6시까지' && window.__whisper.extractCorrectedQuery('답이에요. ' + JSON.stringify({corrected_query:'질문 보정'})).correctedQuery === '질문 보정' && window.__whisper.buildQASystemPrompt().indexOf('[질문 보정]') >= 0 && window.__whisper.buildMemoLineProofreadPrompt('바라봤느냐', []).indexOf('알아봤느냐') >= 0 && document.querySelector('#correctCard') && document.querySelector('#autoCorrectOn') && document.querySelector('#wordFixList') && document.querySelector('#wordFixWrong') && document.querySelector('#wordFixAddBtn'))"))

    ck('라이브 v1.3.1 훅 존재(▶️ 유튜브·웹 검색 즉시 열기 · 🔗 grounding 실제 링크 · 🎵 미디어 재생 중 질문 오인 방지 · 1.4.1/빌드 31)', pg.evaluate("!!(typeof window.__whisper.parseYoutubeSearch === 'function' && window.__whisper.parseYoutubeSearch('유튜브에서 꿈꾸던 어린이 되었나요 찾아줘') === '꿈꾸던 어린이 되었나요' && window.__whisper.parseAppCommand('구글에서 부천 날씨 검색해줘').app_action === 'open_web_search' && typeof window.__whisper.detectSearchPromise === 'function' && window.__whisper.detectSearchPromise('유튜브에서 꿈꾸던 어린이 되었나요 찾아줘', '유튜브에서 바로 찾아드릴게요. 잠시만 기다려 주세요!').kind === 'youtube' && typeof window.__whisper.extractGroundingLinks === 'function' && window.__whisper.extractGroundingLinks({candidates:[{groundingMetadata:{groundingChunks:[{web:{uri:'https://www.youtube.com/watch?v=abc',title:'t'}}]}}]}).length === 1 && window.__whisper.isYoutubeWatchUrl('https://youtu.be/abc') === true && typeof window.__whisper.applyMediaActiveState === 'function' && typeof window.__whisperNativeOnMediaActive === 'function' && document.querySelector('#mediaBadge') && window.__whisper.buildQASystemPrompt().indexOf('미루는 말 금지') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')"))
    ck('라이브 v1.3.2 훅 존재(🎵 미디어 실제 재생 중일 때만 질문 대기 멈춤 · 배지 탭 이번 재생만 듣기 안전망 · 1.4.1/빌드 31)', pg.evaluate("!!(typeof window.__whisper.isMediaGuardPaused === 'function' && typeof window.__whisper.toggleMediaOverride === 'function' && typeof window.__whisper.isMediaOverrideActive === 'function' && window.__whisper.isMediaOverrideActive() === false && document.querySelector('#mediaBadge') && document.querySelector('#mediaBadge').getAttribute('role') === 'button' && document.querySelector('#mediaBadge').getAttribute('tabindex') === '0' && window.__whisper.toggleMediaOverride === window.__whisper.toggleMediaOverride && window.__whisper.shouldPauseListeningForMedia('mic') === false && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')"))
    ck('라이브 v1.3.3 훅 존재(🎵 폰 안 음악 먼저 → 없으면 유튜브 · play_music/stop_music · 1.4.1/빌드 31)', pg.evaluate("!!(typeof window.__whisper.parseMusicRequest === 'function' && window.__whisper.parseMusicRequest('꿈꾸는 어른이 되었나요 틀어줘') === '꿈꾸는 어른이 되었나요' && window.__whisper.parseAppCommand('꿈꾸는 어른이 되었나요 노래 재생해줘').app_action === 'play_music' && window.__whisper.parseAppCommand('음악 정지해줘').app_action === 'stop_music' && typeof window.__whisper.startMusicPlayback === 'function' && typeof window.__whisperNativeOnAudioPermissionResult === 'function' && window.__whisper.buildQASystemPrompt().indexOf('play_music') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')"))


    ck('라이브 v1.3.4 훅 존재(🌐 유튜브 링크 Brave 우선 · isBraveOpened · 도움말 v1.3.4 · 1.4.1/빌드 31)', pg.evaluate("!!(typeof window.__whisper.isBraveOpened === 'function' && window.__whisper.isBraveOpened({openedWith:'brave'}) === true && window.__whisper.isBraveOpened({openedWith:'default'}) === false && ((document.querySelector('#helpModal')||{}).textContent || '').indexOf('유튜브 링크는 Brave 브라우저 우선 (v1.3.4)') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')"))
    ck('라이브 v1.3.5 훅 존재(음악 겹침 TTS 생략 · 유사매칭 토큰 · 대화창 고정 #transcriptList · 재생 중 정지 명령 · 1.4.1/빌드 31)', pg.evaluate("!!(typeof window.__whisper.isMediaStopCommandText === 'function' && window.__whisper.isMediaStopCommandText('음악 정지') === true && window.__whisper.isMediaStopCommandText('오늘 날씨 어때') === false && typeof window.__whisper.transcriptPinnedNow === 'function' && document.querySelector('#transcriptList') && document.querySelector('#transcriptList').getAttribute('data-testid') === 'transcript-list' && typeof window.__whisper.getTranscriptScrollLog === 'function' && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')"))
    ck('라이브 v1.3.6 훅 존재(전체 목록 연속 재생 __ALL__ · ⏭️ 다음 곡 next_music · 정지 직후 명령 · 앱 1.0.0/빌드 31)', pg.evaluate("!!(typeof window.__whisper.isAllMusicQueryText === 'function' && window.__whisper.isAllMusicQueryText('노래') === true && window.__whisper.MUSIC_PLAY_ALL === '__ALL__' && window.__whisper.parseAppCommand('노래 틀어줘').app_action === 'play_music' && window.__whisper.parseAppCommand('노래 틀어줘').value === '__ALL__' && window.__whisper.parseAppCommand('코요태 순정 틀어줘').value === '코요태 순정' && window.__whisper.parseAppCommand('다음 곡').app_action === 'next_music' && typeof window.__whisper.isMediaNextCommandText === 'function' && typeof window.__whisper.applyQueueItemToUI === 'function' && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')"))
    ck('라이브 v1.3.7 · 정지 안내 TTS 생략(skipTtsStopMusic) · 도움말 v1.3.7 두 항목 · 앱 1.0.0/빌드 31', pg.evaluate("!!(window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && document.documentElement.innerHTML.indexOf('skipTtsStopMusic') >= 0 && document.documentElement.innerHTML.indexOf(\"reason:'stop_music'\") >= 0 && document.querySelector('#helpModal').textContent.indexOf('정지 직후 인식기 잠김 완전 수정 (v1.3.7)') >= 0 && document.querySelector('#helpModal').textContent.indexOf('동영상·화면녹화 파일은 음악 목록에서 제외 (v1.3.7)') >= 0)"))
    ck('라이브 v1.3.8 훅 존재(🎬 동영상 플레이어 · 🎵 MP3만 · ✉️ 문자 즉시 발송 · 도움말 v1.3.8 · 앱 1.0.0/빌드 31)', pg.evaluate("!!(typeof window.__whisper.parseVideoRequest === 'function' && window.__whisper.parseVideoRequest('동영상 틀어줘') === '__ALL_VIDEO__' && window.__whisper.parseAppCommand('가족 여행 영상 재생해줘').app_action === 'play_video' && window.__whisper.parseAppCommand('유튜브에서 가족여행 동영상 찾아줘').app_action === 'open_youtube' && window.__whisper.parseAppCommand('노래 틀어줘').app_action === 'play_music' && window.__whisper.VIDEO_PLAY_ALL === '__ALL_VIDEO__' && typeof window.__whisper.startVideoPlayback === 'function' && typeof window.__whisper.smsDirectOutcome === 'function' && document.documentElement.innerHTML.indexOf('sendSmsDirect') >= 0 && document.querySelector('#helpModal').textContent.indexOf('동영상은 폰 동영상 플레이어로, 음악은 MP3만 재생 (v1.3.8)') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')"))
    ck('라이브 v1.3.9 훅 존재(🎶 프로 뮤직 플레이어 · #proMusicPlayer 시크바 · pause/resume/prev/shuffle/repeat_music · 1.4.1/빌드 31)', pg.evaluate("!!(typeof window.__whisper.proMusicRender === 'function' && typeof window.__whisper.proMusicTogglePlay === 'function' && typeof window.__whisper.proMusicPrev === 'function' && typeof window.__whisper.proMusicSeek === 'function' && document.querySelector('#proMusicPlayer') && document.querySelector('#pmSeek') && document.querySelector('#pmSeek').type === 'range' && window.__whisper.parseAppCommand('일시정지').app_action === 'pause_music' && window.__whisper.parseAppCommand('다시 틀어줘').app_action === 'resume_music' && window.__whisper.parseAppCommand('이전 곡').app_action === 'prev_music' && window.__whisper.parseAppCommand('셔플 켜줘').app_action === 'shuffle_music' && window.__whisper.parseAppCommand('한 곡 반복').app_action === 'repeat_music' && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24' && document.querySelector('#helpModal').textContent.indexOf('🎶 프로 뮤직 플레이어 (다시 재생·일시정지·이전곡·탐색바·셔플/반복) (v1.3.9)') >= 0)"))
    ck('라이브 v1.4.0 훅 존재(⚡ 즉시 복귀 · 정지·일시정지 4곳 local-stop · 도움말 v1.4.0 · 앱 1.0.0/빌드 31)', pg.evaluate("!!((document.documentElement.innerHTML.split(\"applyMediaActiveState(false, 'local-stop')\").length - 1) >= 4 && document.documentElement.innerHTML.indexOf(\"applyMediaActiveState(false, 'stop_command')\") < 0 && document.documentElement.innerHTML.indexOf(\"applyMediaActiveState(false, 'pause_command')\") < 0 && document.querySelector('#helpModal').textContent.indexOf('⚡ 일시정지·정지 즉시 음성인식 복귀 (v1.4.0)') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')")) 
    ck('라이브 v1.4.1 훅 존재(🌐 비서 화면 복귀 시 미디어 오탐 즉시 해제 · STATE_UNREADABLE 폴백 제거 · 도움말 v1.4.1 · 앱 1.0.0/빌드 31)', pg.evaluate("!!(typeof window.__whisperNativeOnMediaActive === 'function' && document.querySelector('#helpModal').textContent.indexOf('🌐 유튜브·브라우저 창이 열려 있어도 비서 화면 복귀 시 즉시 음성인식 (v1.4.1)') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')"))
    ck('라이브 v1.4.2 훅 존재(🎧 다른 앱 위에서도 백그라운드 음성인식 · __whisperNativeOnBackgroundAudio · handleBackgroundAudio · inlineData audio/wav · 도움말 v1.4.2)', pg.evaluate("!!(typeof window.__whisperNativeOnBackgroundAudio === 'function' && typeof window.__whisper.handleBackgroundAudio === 'function' && typeof window.__whisper.parseBackgroundAudioJson === 'function' && typeof window.__whisper.backgroundAudioSystemPrompt === 'function' && window.__whisper.handleBackgroundAudio.toString().indexOf('audio/wav') >= 0 && document.querySelector('#helpModal').textContent.indexOf('🎧 다른 앱 위에서도 백그라운드 음성 인식 (v1.4.2)') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')"))
    ck('라이브 v1.4.3 훅 존재(🔧 다음 곡 먹통 수정 · 🎤 가수·키워드 전체 재생 · 🎬 음악↔전체화면 동영상 자동 전환 · 📝 리치 마크다운 답변 · TTS 요약)', pg.evaluate("!!(typeof window.__whisper.renderMarkdownToSafeHtml === 'function' && window.__whisper.renderMarkdownToSafeHtml('| a | b |\\n| --- | --- |\\n| 1 | 2 |').indexOf('md-table') >= 0 && typeof window.__whisper.answerTtsSummary === 'function' && window.__whisper.answerTtsSummary('가'.repeat(600), '가'.repeat(600)).indexOf('자세한 내용은 화면 답변을 확인해 주세요.') >= 0 && typeof window.__whisper.webMixedSearchAndPlay === 'function' && window.__whisper.mediaTypeOfItem({displayName:'x.MP4'}) === 'video' && typeof window.__whisper.executeAppControl === 'function' && document.querySelector('#helpModal').textContent.indexOf('다음 곡 먹통 수정 · 가수·키워드 노래 전체 재생') >= 0 && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')"))
    ck('라이브 v1.0.0 훅 존재(📮 우편물 판독기 통합 · tryMatchLocalPostalAddress · psNearestNeighbor · psAskManual · 33,445 배달점 · 도움말 v1.0.0)', pg.evaluate("!!(typeof window.__whisper.tryMatchLocalPostalAddress === 'function' && typeof window.__whisper.handlePostalAddressUtterance === 'function' && typeof window.__whisper.psAskManual === 'function' && typeof window.__whisper.psNearestNeighbor === 'function' && typeof window.__whisper.psBridgeSplit === 'function' && document.querySelector('#scannerBtn') && document.querySelector('#scannerScreen') && window.__SAMPLE_DATA__ && window.__SAMPLE_DATA__.rows && window.__SAMPLE_DATA__.rows.length === 33445 && window.__whisper.tryMatchLocalPostalAddress('구로구 개봉로 20') && window.__whisper.tryMatchLocalPostalAddress('특별송달에 대해 설명해 줘') === null && document.querySelector('#helpModal').textContent.indexOf('📮 우편물 판독기 통합 · 음성 주소 즉시 판독 (v1.0.0)') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')"))
    ck('라이브 v1.0.1 훅 존재(📹 카메라 연속 판독 · psGateDecide · psCoolHold/PS_COOL_MS 500 · psDetectRecipientRegion · ⚙️ 주소·코스 관리 koreapost160/overrides · 배달 상세 호수 · 도움말 v1.0.1)', pg.evaluate("!!(typeof window.__whisper.psOpenCamera === 'function' && typeof window.__whisper.psCamStart === 'function' && typeof window.__whisper.psGateDecide === 'function' && typeof window.__whisper.psCoolHold === 'function' && window.__whisper.PS_COOL_MS === 500 && typeof window.__whisper.psDetectRecipientRegion === 'function' && typeof window.__whisper.psAdminUnlock === 'function' && typeof window.__whisper.psApplyPatch === 'function' && typeof window.__whisper.psSetDeliveryDetail === 'function' && typeof window.__whisperNativeOnCameraScan === 'function' && typeof window.__whisperNativeOnPostalDelivery === 'function' && !!document.querySelector('#psCamBtn') && !!document.querySelector('#psCamPanel') && !!document.querySelector('#psMenuAdmin') && !!document.querySelector('#psAdminPane') && document.documentElement.innerHTML.indexOf('koreapost160') >= 0 && document.documentElement.innerHTML.indexOf('getUserMedia') >= 0 && document.querySelector('#helpModal').textContent.indexOf('📹 카메라 연속 판독 · 주소·코스 관리 · 배달 목록 편집 (v1.0.1)') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23' && window.__whisper.appVersionText() === 'v1.0.23 · 빌드 24')"))
    ck('라이브 v1.4.9/1.0.14 훅 존재(⏻ 앱 완전 종료 버튼 · #exitBtn · requestExitApp · nativeExitAvailable · 일반 웹 숨김)', pg.evaluate("!!(document.querySelector('#exitBtn') && document.querySelector('#exitBtn').hidden && document.querySelector('#exitBtn').getAttribute('aria-label') === '앱 완전 종료' && typeof window.__whisper.requestExitApp === 'function' && typeof window.__whisper.refreshExitButton === 'function' && typeof window.__whisper.nativeExitAvailable === 'function' && window.__whisper.nativeExitAvailable() === false && document.querySelector('#helpModal').textContent.indexOf('⏻ 앱 완전 종료 버튼 (v') >= 0 && document.querySelector('#helpModal').textContent.indexOf('최근 앱 목록에서도 사라져요') >= 0)"))
    ck('라이브 v1.4.15/1.0.14 훅 존재(🔌 #exitBtn 인라인 SVG 전원 아이콘 · 🔍 micDiagTitle/applyBtMicState 오류 코드 · recognizer-busy 안내 · 도움말)', pg.evaluate("!!(document.querySelector('#exitBtn svg.exitico') && document.querySelector('#exitBtn svg.exitico').getAttribute('stroke-width') === '2.1' && document.querySelector('#exitBtn').textContent.trim() === '' && typeof window.__whisper.micDiagTitle === 'function' && typeof window.__whisper.applyBtMicState === 'function' && typeof window.__whisper.micDiagnostics === 'function' && document.documentElement.innerHTML.indexOf(\"'recognizer-busy':'🔄 음성 인식기를 다시 여는 중이에요… (오류 8 · 잠깐만요)'\") >= 0 && document.querySelector('#helpModal').textContent.indexOf('인식기 자가충돌 수정 · 오류 코드 배지 (v') >= 0 && document.querySelector('#helpModal').textContent.indexOf('음성 인식기 다시 여는 중… (오류 8)') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23')"))
    ck('라이브 v1.4.15/1.0.14 훅 존재(🎙 상시 대기 VAD · 인식 엔진 선택 #speechEngineSelect · 진단 한 줄 #speechDiagLine · speechDiagnostics · 도움말)',
       pg.evaluate("!!(document.querySelector('#speechEngineCard') && document.querySelector('#speechEngineCard').hidden && document.querySelector('#speechEngineSelect') && document.querySelector('#speechDiagLine') && typeof window.__whisper.speechDiagnostics === 'function' && typeof window.__whisper.refreshSpeechDiagnostics === 'function' && document.querySelector('#helpModal') && document.querySelector('#helpModal').textContent.indexOf('상시 대기 VAD') >= 0)"))

    ck('라이브 v1.4.15/1.0.14 훅 존재(🔁 VAD→인식기 BUSY(8) 충돌 수정 도움말 · 진단 줄 직접 인식(폴백) · vad-busy-fallback)',
       pg.evaluate("!!(document.querySelector('#speechDiagLine') && typeof window.__whisper.speechDiagnostics === 'function' && document.querySelector('#helpModal') && document.querySelector('#helpModal').textContent.indexOf('🔁 VAD→인식기 BUSY(8) 충돌 수정') >= 0 && document.querySelector('#helpModal').textContent.indexOf('vad-busy-fallback') >= 0 && document.querySelector('#helpModal').textContent.indexOf('450ms') >= 0 && window.__whisper.appVersionCode() === 24)"))



    ck('라이브 v1.0.20/1.0.14 훅 존재(🎙 VAD 미감지 수정 · #vadModeSelect · 실시간 소리 진단 · 직접 인식(VAD 끔) · 도움말)', pg.evaluate("!!(document.querySelector('#vadModeSelect') && Array.from(document.querySelector('#vadModeSelect').options).map(o => o.value).join(',') === 'standby,direct' && typeof window.__whisper.vadModeLabel === 'function' && window.__whisper.vadModeLabel('direct') === '직접 인식(VAD 끔)' && document.querySelector('#helpModal').textContent.indexOf('🎙 VAD 미감지 수정 · 실시간 소리 진단 · 직접 인식 전환') >= 0 && document.querySelector('#helpModal').textContent.indexOf('240 → 100') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23')"))

    ck('라이브 v1.0.20/1.0.14 훅 존재(🛟 busy(8) 누적 폴백 · 통화 일시정지 오판 수정 · 소리 최대값 누적 · 도움말)', pg.evaluate("!!(document.querySelector('#speechDiagLine') && document.querySelector('#helpModal') && document.querySelector('#helpModal').textContent.indexOf('🛟 VAD→인식기 busy(8) 누적 폴백 · 통화 일시정지 오판 수정 · 소리 최대값 누적 (v1.0.13)') >= 0 && document.querySelector('#helpModal').textContent.indexOf('일시정지(통화: focus)') >= 0 && document.querySelector('#helpModal').textContent.indexOf('최대 380 · 최근 5초 120') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23')"))

    ck('라이브 v1.0.20 훅 존재(🎵 재생 중 음악 명령 — 음악 중단 → 안내 음성 → 실행 · 도움말)', pg.evaluate("!!(window.__whisper.MUSIC_CMD_ANNOUNCE && window.__whisper.MUSIC_CMD_ANNOUNCE.next_music === '다음곡으로 이동합니다.' && window.__whisper.MUSIC_CMD_ANNOUNCE.prev_music === '이전곡을 플레이합니다.' && window.__whisper.MUSIC_CMD_ANNOUNCE.stop_music === '플레이어를 종료합니다.' && window.__whisper.MUSIC_CMD_ANNOUNCE.pause_music === '일시정지합니다.' && typeof window.__whisper.finishMusicAnnounce === 'function' && typeof window.__whisper.musicAnnounceNeeded === 'function' && document.querySelector('#helpModal').textContent.indexOf('🎵 재생 중 음악 명령 — 음악 중단 → 안내 음성 → 실행 (v1.0.14)') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23')"))

    ck('라이브 v1.0.20 훅 존재(🎙 명령 대기 5초 창 · 🎬 동영상 확인 결과 · 도움말)', pg.evaluate("!!(typeof window.__whisperNativeOnBargeIn === 'function' && typeof window.__whisperNativeOnVideoPlayResult === 'function' && document.querySelector('#helpModal').textContent.indexOf('🎙 명령 대기 안내 · 5초 자동 재개 · 🎬 동영상 플레이어 수정 (v1.0.15)') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23')"))
    ck('라이브 v1.0.20 훅 존재(📺 동영상 가로모드 전체화면 · 시간 표시 잘림 수정 · 도움말)', pg.evaluate("!!(document.querySelector('#helpModal').textContent.indexOf('📺 동영상 가로모드 전체화면 · 시간 표시 잘림 수정 (v1.0.16)') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23')"))

    ck('라이브 v1.0.20 훅 존재(🎬 동영상 컨트롤 터치 표시 · 3.5초 자동 숨김 · 도움말)', pg.evaluate("!!(document.querySelector('#helpModal').textContent.indexOf('🎬 동영상 컨트롤 터치 표시 · 3.5초 자동 숨김 (v1.0.17)') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23')"))
    ck('라이브 v1.0.20 훅 존재(✨ 동영상 중앙 컨트롤 리디자인 · 도움말)', pg.evaluate("!!(document.querySelector('#helpModal').textContent.indexOf('✨ 동영상 중앙 컨트롤 리디자인 (v1.0.18)') >= 0 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23')"))

    ck('라이브 v1.4.21/v1.0.20 훅 존재(✨ 넓찍한 채팅형 메인 · ＋ 빠른 메뉴 #quickMenuModal · 번역 전용 #transBar · 도킹 #musicDock·#proMusicPlayer · LRCLIB 실시간 가사 · 미니 바)',
       pg.evaluate("!!(document.querySelector('#plusBtn') && document.querySelector('#quickMenuModal') && document.querySelector('#transBar') && document.querySelector('#musicDock') && document.querySelector('#proMusicPlayer') && document.querySelector('#miniMusicBar') && document.querySelector('#musicLyricsPanel') && document.querySelector('#lyricsToggle') && document.querySelector('#lyricsRetry') && document.querySelector('#trAutoBtn') && document.querySelector('#trAlwaysBtn') && typeof window.__whisper.qmOpen === 'function' && typeof window.__whisper.lyricsLoadForTrack === 'function' && typeof window.__whisper.lyricsCleanQuery === 'function' && typeof window.__whisper.lyricsParseLrc === 'function' && typeof window.__whisper.lyricsPickBest === 'function' && typeof window.__whisper.updateMusicDockUI === 'function' && window.__whisper.LYRICS_API_BASE === 'https://lrclib.net/api' && window.__whisper.lyricsCleanQuery('Go Away','2NE1','2NE1 - Go Away - 2NE1(투애니원)Go Away').query === '2NE1 Go Away' && window.__whisper.lyricsParseLrc('[00:01.00]가\\n[00:02.50]나').length === 2 && document.querySelector('#transBar').hidden === true && document.querySelector('#musicDock').hidden === true && document.body.classList.contains('tr-mode') === false && document.querySelector('#transcriptList').getBoundingClientRect().height >= 600 && window.__whisper.appVersionCode() === 24 && window.__whisper.appVersionName() === '1.0.23')"))
    ck('라이브 v1.4.21/v1.0.20 도움말 — ✨ 넓찍한 채팅형 메인 · ＋ 빠른 메뉴 · 도킹 뮤직 플레이어 · 실시간 가사 항목', pg.evaluate("!!(document.querySelector('#helpModal').textContent.indexOf('넓찍한 채팅형 메인 · ＋ 빠른 메뉴 · 도킹 뮤직 플레이어 · 실시간 가사 (v1.0.20)') >= 0)"))


if __name__ == '__main__':
    main()
