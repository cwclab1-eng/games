#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🎧 실시간 양방향 통역 — 모바일(390×844) E2E 검증 (v2.1 미니멀 UI + 실시간 문장 확정 v1.0.4).

  python3 work/gh_games/_tests/test_whisper.py            # 로컬(http.server)
  python3 work/gh_games/_tests/test_whisper.py --live     # 라이브(GitHub Pages) 스모크

[검증]
 · 로드 · 제목 · 헤더(🎧 실시간 통역 · 출력 미니 뱃지 · ⚙️ 설정 · ❓ 도움말) · 제거 대상 기능 문구 0
 · 미니멀 메인: ① 언어 요약 한 줄 ② 실시간 대화/번역 자막 영역 ③ 🎤 통역 시작 버튼 — 설정 UI 는 메인에 없음
 · ❓ 도움말 모달: 사용법 · L/R 이어폰 원리 · 블루투스/스피커 · 오프라인 언어팩 · 보안 배지
 · ⚙️ 설정 모달: 언어/듀얼 L/R 설정 · 음량/속도 · L/R 테스트 · 화면 켜짐 유지 · 빠른 테스트(직접 입력·시나리오)
 · 한국어 → 상대 언어(R) · 외국어 → 한국어(L) · 자동 언어 기억(ja/zh/en) · 큰 글씨 번역 카드 · 이전 통역 기록
 · 출력 자동/수동 전환 · 블루투스 자동 감지(모의 장치) · 에코 방지 가드(스피커만) · 이어폰은 TTS 중에도 인식 유지
 · 실시간 문장 확정(구두점·종결 패턴 즉시 확정 · 600ms 숨 고르기 · 접두어 중복 0 · final 꼬리 · 에러/정지 flush)
 · 390×844 · 360×740 가로 넘침 0 · 터치 타깃 · 콘솔/페이지/HTTP 오류 0
"""
import os, sys, time, threading, http.server, functools
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

ROOT = '/workspace'
GH = os.path.join(ROOT, 'work', 'gh_games')
SHOT = os.path.join(ROOT, 'documents', '실시간-AI-귓속말-코치-확인')
os.makedirs(SHOT, exist_ok=True)
PORT = 8891
BASE = 'http://127.0.0.1:%d/whisper/' % PORT
LIVE = 'https://cwclab1-eng.github.io/games/whisper/'
LIVE_MODE = '--live' in sys.argv

FAIL = []
COUNT = [0]
IGNORE = {'on': False}

REMOVED_WORDS = ['사기', '피싱', '흥정', '바가지', '회의', '회의록', '일일보고서', '우체국', '집배', '자유 AI', 'AI 지식', '방패', '경청']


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
            local_full(pg, url)
            bt_context(br, url)
            stream_context(br, url)
            assistant_context(br, url)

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


def local_full(pg, url):
    print('\n[1] 로드 · 미니멀 메인 · 헤더')
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.3)
    ck('제목에 실시간 양방향 통역', '실시간 양방향 통역' in pg.title(), pg.title())
    ck('헤더 타이틀 = 🎧 실시간 통역', pg.inner_text('.brand h1') == '실시간 통역', pg.inner_text('.brand h1'))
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
    ck('메인 ② 실시간 대화/번역 영역(#liveBox) 표시', pg.locator('#liveBox').is_visible())
    ck('메인 ③ 큰 통역 버튼 = 🎤 통역 시작', pg.inner_text('#micBtn') == '🎤 통역 시작', pg.inner_text('#micBtn'))
    mh = pg.evaluate("document.querySelector('#micBtn').getBoundingClientRect().height")
    ck('메인 버튼 큰 터치 타깃(높이 60px 이상)', mh >= 60, mh)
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
    pg.click('#langSummary')
    time.sleep(0.2)
    ck('언어 요약 한 줄 탭 → ⚙️ 설정 모달 열림', pg.locator('#settingsModal').is_visible())
    ck('⚙️ 설정 타이틀', pg.inner_text('#settingsTitle') == '⚙️ 설정', pg.inner_text('#settingsTitle'))
    ck('설정 섹션: 언어·듣는 방향 / 귓속말 음성 / 화면 / 빠른 테스트', all(k in pg.inner_text('#settingsModal') for k in ['언어 · 듣는 방향', '귓속말 음성', '화면', '빠른 테스트']))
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

    ck('설정 슬라이더는 음량·속도 2개뿐', pg.evaluate("document.querySelectorAll('.settings input[type=range], #settingsModal input[type=range]').length") == 2)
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
    ck('통역 직후 실시간 자막은 초기 상태로 돌아옴(카드와 중복 없음)', '통역을 시작하면' in pg.inner_text('#liveText'), pg.inner_text('#liveText'))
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
    ck('💡 대화 코치 귓속말은 내 귀(R) 채널', len(coachs) >= 1 and all(x.get('ear') == 'R' and x.get('lang') == 'ko-KR' for x in coachs), coachs[:2])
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
        ck('듣는 중 버튼 문구 = ⏹️ 통역 중지', st['txt'] == '⏹️ 통역 중지', st['txt'])
        pg.click('#micBtn')
        time.sleep(0.3)
        ck('다시 누르면 중지 · 버튼 문구 복귀', pg.evaluate("window.__whisper.state.listening") is False and pg.inner_text('#micBtn') == '🎤 통역 시작', pg.inner_text('#micBtn'))
    else:
        ck('버튼 문구 그대로 🎤 통역 시작', st['txt'] == '🎤 통역 시작', st['txt'])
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
    ck('터치 타깃: 메인·입력·통역·복사 버튼 32px 이상', hs['mic'] >= 60 and hs['input'] >= 44 and hs['judge'] >= 44 and hs['replay'] >= 32 and hs['copy'] >= 32, hs)
    ck('터치 타깃: L/R 테스트·화면 켜짐 유지 44px 이상 · 헤더 버튼 40px 이상', hs['lr'] >= 44 and hs['wake'] >= 44 and hs['settings'] >= 40 and hs['help'] >= 40 and hs['out'] >= 36, hs)
    close_modals(pg)

    print('\n[11] 새로고침 후 설정 유지 (localStorage)')
    pg.reload(wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.4)
    ck('새로고침 후 음량 0.35 유지', pg.input_value('#volSlider') == '0.35' and pg.inner_text('#volOut') == '0.35', pg.input_value('#volSlider'))
    ck('새로고침 후 속도 1.3 유지', pg.input_value('#rateSlider') == '1.3' and pg.inner_text('#rateOut') == '1.30배', pg.input_value('#rateSlider'))
    ck('새로고침 후 듀얼 ON · 자동 유지', pg.is_checked('#dualOn') and pg.input_value('#dualLang') == 'auto')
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

    # 이어폰 모드로 두어 TTS 재생 중에도 인식이 계속 들어오게 한다(에코 가드 미적용 확인 겸)
    pg.evaluate("window.__whisper.state.output.manual='bt'; window.__whisper.updateOutputUI();")
    pg.evaluate("window.__whisper.reset()")
    pg.click('#micBtn')
    time.sleep(0.15)
    ck('메인 버튼 → 가짜 SpeechRecognition 시작 · 듣는 중', pg.evaluate("window.__whisper.state.listening") is True and pg.evaluate("window.__recStarts") >= 1, pg.evaluate("window.__recStarts"))

    # 1) partial 이 600ms 멈춰 있으면 숨 고르기로 보고 확정
    pg.evaluate("window.__fireResults([{text:'화장실이', final:false}])")
    time.sleep(0.05)
    ck('partial 자막 표시(듣는 중)', '화장실이' in pg.inner_text('#liveText') and pg.evaluate("document.querySelector('#liveText').classList.contains('interim')"), pg.inner_text('#liveText'))
    ck('경계·숨고르기 전에는 통역 안 함', pg.evaluate("window.__whisper.getCurrent()") is None)
    time.sleep(0.45)
    ck('600ms 전(약 0.5초)에는 아직 확정 안 함', pg.evaluate("window.__whisper.getCurrent()") is None, pg.evaluate("window.__whisper.getCurrent()"))
    time.sleep(0.35)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('600ms 숨 고르기 → final 없이 즉시 확정·번역', cur and cur.get('text') == '화장실이' and cur.get('main') == 'Where is the restroom?', cur and (cur.get('text'), cur.get('main')))
    log = pg.evaluate("window.__whisperLog")
    ck('확정과 동시에 귓속말 TTS 재생(L 상대방 목소리)', len(log) >= 1 and log[-1]['ear'] == 'L' and log[-1]['lang'] == 'en-US', log[-1] if log else None)

    # 2) partial 이 길어지고 종결 패턴(~예요?)이 보이면 그 즉시 확정 — 이미 확정한 앞부분은 건너뛴다
    n1 = len(pg.evaluate("window.__whisperLog"))
    pg.evaluate("window.__fireResults([{text:'화장실이 어디예요?', final:false}])")
    time.sleep(0.08)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('커진 partial 에서 새 뒷부분만 확정(어디예요?) · 중복 없음', cur and cur.get('text') == '어디예요?' and cur.get('main') == 'Where is it?', cur and (cur.get('text'), cur.get('main')))
    ck('앞부분 재번역 없음 — TTS 1건만 추가', len(pg.evaluate("window.__whisperLog")) == n1 + 1, len(pg.evaluate("window.__whisperLog")))
    ck('이전 확정 문장은 기록으로 이동(1건)', pg.evaluate("document.querySelectorAll('#timeline li').length") == 1)

    # 3) 구두점 경계 + 종결 패턴(주세요) 즉시 확정
    pg.evaluate("window.__fireResults([{text:'화장실이 어디예요? 계산서 주세요', final:false}])")
    time.sleep(0.08)
    cur = pg.evaluate("window.__whisper.getCurrent()")
    ck('구두점 뒤 새 문장(계산서 주세요) 종결 패턴 → 즉시 확정', cur and cur.get('text') == '계산서 주세요' and 'Can I get the check?' in cur.get('main', ''), cur and (cur.get('text'), cur.get('main')))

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
    ck('중지 후 listening=false · 버튼 🎤 통역 시작', pg.evaluate("window.__whisper.state.listening") is False and pg.inner_text('#micBtn') == '🎤 통역 시작')
    ck('⏹️ 통역 중지 → 📋 대화 요약 시트 자동 열림', pg.locator('#summaryModal').is_visible() and ('주요 주제' in pg.inner_text('#sumContent') or '주제' in pg.inner_text('#sumContent')))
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

    # 9) 순수 규칙 확인 — 종결 패턴/구두점/소수점/한 글자 '다'
    rules = pg.evaluate("""() => {
      const S = window.__whisper.stream;
      const fresh = () => { S.state.committed=''; S.state.pending=''; S.state.lastRaw=''; S.state.lastChangeAt=0; };
      const out = {};
      fresh(); out.ko1 = S.onPartial('화장실이 어디예요', 0);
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
      fresh(); out.dec = S.onPartial('It is 3.5', 0); out.decPending = S.state.pending;
      fresh(); out.da = S.onPartial('이거 다', 0);
      fresh(); out.multi = S.onPartial('화장실이 어디예요 계산서 주세요', 0);
      return out;
    }""")
    ck('한국어 종결 패턴 즉시 확정(~요·~다·~까·~죠·~니다·~세요·~네요·~군요)',
       rules['ko1'] == ['화장실이 어디예요'] and rules['ko2'] == ['그럴게요'] and rules['ko3'] == ['갈까'] and rules['ko4'] == ['그렇죠']
       and rules['ko5'] == ['감사합니다'] and rules['ko6'] == ['도와주세요'] and rules['ko7'] == ['맛있네요'] and rules['ko8'] == ['그렇군요'] and rules['ko9'] == ['좋다'], rules)
    ck('일본어(ですか·ください)·영어(의문문·please) 종결 패턴 즉시 확정',
       rules['ja1'] == ['すみません、いくらですか'] and rules['ja2'] == ['水をください']
       and rules['en1'] == ['How much is the deposit'] and rules['en2'] == ['Water, please'], rules)
    ck('소수점(3.5)은 경계 아님 · 한 글자 어절 "다" 도 경계 아님', rules['dec'] == [] and rules['decPending'] == 'It is 3.5' and rules['da'] == [], rules)
    ck('한 partial 안의 여러 문장을 순서대로 확정', rules['multi'] == ['화장실이 어디예요', '계산서 주세요'], rules['multi'])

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
       and pg.locator('#notifyCard').is_hidden() and pg.locator('#coachCard').is_hidden() and pg.locator('#summaryModal').is_hidden(),
       (pg.locator('#coachRow').is_hidden(), pg.locator('#memoCard').is_hidden()))
    ck('헤더에 📋 요약 버튼 추가(미니멀 유지)', pg.locator('#summaryBtn').is_visible() and pg.locator('#settingsBtn').is_visible() and pg.locator('#helpBtn').is_visible())
    ck('메인 버튼·언어 요약 한 줄 유지', pg.inner_text('#micBtn') == '🎤 통역 시작' and '한국어' in pg.inner_text('#langSummary'))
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

    # ── 설정 섹션: 카톡·문자 음성 비서 · 대화 코치 · 대화 요약 · 음성 메모 ──
    ck('⚙️ 설정 › 💬 카톡·문자 음성 비서 섹션', pg.locator('#notifyCard').is_visible() and '카톡·문자 음성 비서' in pg.inner_text('#notifyCard'))
    ck('브라우저에서는 알림 접근 앱 전용 안내 · 자동 읽어주기 비활성', '안드로이드 앱에서만' in pg.inner_text('#notifyPerm') and pg.is_disabled('#autoReadOn'))
    ck('💡 대화 코치 설정 기본 ON', pg.is_checked('#coachOn') and '대화 코치' in pg.inner_text('#coachCard'))
    ck('선택형 AI 연결은 기본 꺼짐(0원 오프라인)', pg.input_value('#aiProvider') == 'off')
    ck('📋 대화 요약 · 📝 음성 메모 목록 섹션', pg.locator('#sumCard').is_visible() and pg.locator('#memoCard').is_visible())
    close_modals(pg)

    # ── 음성 명령 파서(웹 JS 공용 규칙) ──
    pc = pg.evaluate("""() => ['답장해줘 내일 보자','카톡 답장 안녕','문자 답장 곧 갈게','김철수한테 답장 도착했어','방금 카톡 읽어줘','메모해줘 우유 두 개','메모 저장 회의실 예약','노트 내일 9시 치과','기억해줘 열쇠는 왼쪽 주머니','화장실이 어디예요?','노트북 얼마예요?'].map(t => [t, window.__whisper.parseCommand(t)])""")
    P = dict((t, c) for t, c in pc)
    ck('파서 “답장해줘 [내용]” → reply', P['답장해줘 내일 보자']['type'] == 'reply' and P['답장해줘 내일 보자']['body'] == '내일 보자')
    ck('파서 “카톡 답장” → reply(kakao) · “문자 답장” → reply(sms)', P['카톡 답장 안녕']['channel'] == 'kakao' and P['문자 답장 곧 갈게']['channel'] == 'sms')
    ck('파서 “[이름]한테 답장 [내용]” → target+body', P['김철수한테 답장 도착했어']['type'] == 'reply' and P['김철수한테 답장 도착했어']['target'] == '김철수' and P['김철수한테 답장 도착했어']['body'] == '도착했어')
    ck('파서 “방금 카톡 읽어줘” → read(kakao)', P['방금 카톡 읽어줘']['type'] == 'read' and P['방금 카톡 읽어줘']['channel'] == 'kakao')
    ck('파서 “메모해줘”·“메모 저장”·“노트”·“기억해줘” → memo', P['메모해줘 우유 두 개']['type'] == 'memo' and P['메모해줘 우유 두 개']['body'] == '우유 두 개'
       and P['메모 저장 회의실 예약']['type'] == 'memo' and P['노트 내일 9시 치과']['type'] == 'memo' and P['기억해줘 열쇠는 왼쪽 주머니']['body'] == '열쇠는 왼쪽 주머니', pc)
    ck('일반 문장은 명령이 아님(번역 그대로)', P['화장실이 어디예요?']['type'] == 'none' and P['노트북 얼마예요?']['type'] == 'none')

    # ── 음성 메모: “메모해줘” → 저장 · 카드 · 귓속말(R 내 귀) ──
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.__whisper.handleUtterance('메모해줘 내일 오전 9시 약국 들르기', 'direct')"); time.sleep(0.1)
    ck('“메모해줘 [내용]” → 대화창 메모 결과 카드', pg.locator('#actionList .act[data-kind="memo"]').count() == 1 and '내일 오전 9시 약국 들르기' in pg.inner_text('#actionList'))
    ck('메모 명령은 외국어 번역을 건너뜀(결과 카드 없음)', pg.evaluate("window.__whisper.getCurrent()") is None and pg.locator('#resultCard').is_hidden())
    lg = pg.evaluate("window.__whisperLog")
    ck('“메모 저장했어요” 귓속말 · 내 귀(R) 채널', len(lg) == 1 and lg[0]['text'] == '메모 저장했어요' and lg[0]['ear'] == 'R' and lg[0]['lang'] == 'ko-KR', lg)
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

    # ── 웹에서 답장·읽어주기 명령 → 앱 전용 안내 (번역 건너뜀) ──
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.__whisper.handleUtterance('김철수한테 답장 도착했어', 'direct')"); time.sleep(0.08)
    ck('웹에서 “○○한테 답장” → 안드로이드 앱 알림 접근 안내 카드', pg.locator('#actionList .act[data-kind="reply"]').count() == 1 and '안드로이드 앱' in pg.inner_text('#actionList'))
    ck('답장 명령은 번역 카드를 만들지 않음', pg.evaluate("window.__whisper.getCurrent()") is None)
    ck('안내 귓속말도 내 귀(R) 채널', pg.evaluate("window.__whisperLog").__len__() >= 1 and pg.evaluate("window.__whisperLog")[-1]['ear'] == 'R')

    # ── 💡 대화 코치 ──
    pg.evaluate("window.__whisper.reset()")
    pg.evaluate("window.__whisper.handleUtterance('3만원에서 10% 할인하면 얼마야', 'direct')"); time.sleep(0.1)
    cl = pg.evaluate("window.__coachLog")
    ck('💡 코치: 3만원 10% 할인 → 2만 7천원 계산', any(c['id'] == 'calc-discount' and '2만 7천원' in c['tip'] for c in cl), cl)
    ck('대화창에 💡 코치 칩 표시', pg.locator('#coachRow .chip').count() >= 1 and '할인 계산' in pg.inner_text('#coachRow'), pg.inner_text('#coachRow'))
    lg = pg.evaluate("window.__whisperLog")
    ck('코치 귓속말은 내 귀(R) 채널 · 태그 coach', any(x.get('tag') == 'coach' and x['ear'] == 'R' and '할인' in x['text'] for x in lg), lg)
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
    pg.click('#summaryBtn'); time.sleep(0.2)
    ck('헤더 📋 버튼 → 📋 대화 요약 시트', pg.locator('#summaryModal').is_visible())
    stxt = pg.inner_text('#sumContent')
    ck('요약 ① 주요 주제 · 핵심 내용', '① 주요 주제' in stxt and '내일 3시에 김철수랑 약속' in stxt and '보증금' in stxt, stxt[:160])
    ck('요약 ② 약속 · 금액 · 날짜 자동 추출', '② 약속 · 금액 · 날짜' in stxt and '30만원' in pg.inner_text('[data-testid="sum-facts"]') and '약속' in pg.inner_text('[data-testid="sum-facts"]'), pg.inner_text('[data-testid="sum-facts"]'))
    ck('요약 ③ 할 일(액션 아이템)', '준비해야 해' in pg.inner_text('[data-testid="sum-todos"]'), pg.inner_text('[data-testid="sum-todos"]'))
    ck('요약 ④ 저장된 메모·카톡 답장 내역', '주차권 챙기기' in pg.inner_text('[data-testid="sum-actions"]'), pg.inner_text('[data-testid="sum-actions"]'))
    pg.screenshot(path=os.path.join(SHOT, '10-v110-대화-요약.png'))
    pg.locator('#sumContent input[data-todo]').first.check(); time.sleep(0.08)
    ck('할 일 체크 → 완료 표시 · 요약 텍스트 [x]', pg.evaluate("window.__whisper.getSummary().todos[0].done") is True and '[x]' in pg.evaluate("window.__whisper.summaryText()"))
    pg.click('#sumCopy'); time.sleep(0.1)
    copied = pg.evaluate("window.__copied || ''")
    ck('📋 요약 복사 → 클립보드(4개 섹션)', all(k in copied for k in ['① 주요 주제', '② 약속 · 금액 · 날짜', '③ 할 일', '④ 저장된 메모 · 카톡 답장']), copied[:120])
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
    ck('새로고침 후 귓속말 귀 오른쪽(R) 유지 · 메인 미니멀 유지', pg.evaluate("window.__whisper.myEar()") == 'R' and pg.locator('#memoCard').is_hidden() and pg.inner_text('#micBtn') == '🎤 통역 시작')

    ck('v1.1.0 비서 흐름 페이지 오류 0건', len(errs) == 0, errs[:3])
    ctx.close()


def live_smoke(pg, url):
    print('\n[LIVE] 접속 · 동작 스모크')
    pg.goto(url, wait_until='domcontentloaded', timeout=45000)
    pg.wait_for_selector('#micBtn', timeout=15000)
    time.sleep(0.4)
    ck('라이브 제목 = 실시간 양방향 통역', '실시간 양방향 통역' in pg.title(), pg.title())
    ck('라이브 헤더 title = 실시간 통역', pg.inner_text('.brand h1') == '실시간 통역', pg.inner_text('.brand h1'))
    ck('라이브 메인 버튼 = 🎤 통역 시작', pg.inner_text('#micBtn') == '🎤 통역 시작', pg.inner_text('#micBtn'))
    ck('라이브 출력 미니 뱃지 표시', ('스피커' in pg.inner_text('#outBadge')) or ('이어폰' in pg.inner_text('#outBadge')), pg.inner_text('#outBadge'))
    body = pg.inner_text('body')
    ck('라이브에 제거 대상 기능 문구 없음', all(w not in body for w in REMOVED_WORDS), [w for w in REMOVED_WORDS if w in body])
    ck('라이브 메인에 설정 UI 없음(미니멀)', pg.locator('#dualOn').is_hidden() and pg.locator('#volSlider').is_hidden() and pg.locator('#sim-dual').is_hidden())
    pg.click('#helpBtn')
    time.sleep(0.2)
    ck('라이브 ❓ 도움말 모달 + 보안 배지', pg.locator('#helpModal').is_visible() and '기기 안 자체 처리' in pg.inner_text('[data-testid=\"security-badge\"]') and '외부 서버 전송 0' in pg.inner_text('[data-testid=\"security-badge\"]'))
    close_modals(pg)

    pg.evaluate("window.__whisper.reset()")
    pg.click('#settingsBtn')
    time.sleep(0.2)
    ck('라이브 ⚙️ 설정 › 💬 카톡·문자 비서(앱 전용 안내) · 💡 코치 · 📋 요약 · 📝 메모 섹션',
       pg.locator('#notifyCard').is_visible() and '안드로이드 앱에서만' in pg.inner_text('#notifyPerm') and pg.is_checked('#coachOn')
       and pg.locator('#sumCard').is_visible() and pg.locator('#memoCard').is_visible())
    ck('라이브 귓속말 귀 기본 = 오른쪽(R)', pg.input_value('#whisperEar') == 'R' and pg.evaluate("window.__whisper.myEar()") == 'R' and pg.evaluate("window.__whisper.otherEar()") == 'L')
    pg.click('[data-testid=\"lr-test\"]')
    time.sleep(0.2)
    ck('라이브 🔊 L/R 테스트 안내음 기록', pg.evaluate("window.__lrPings.length") >= 1, pg.evaluate("window.__lrPings"))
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
       and any(x.get('ear') == 'R' and x.get('tag') == 'cmd' for x in pg.evaluate("window.__whisperLog")))
    pg.fill('[data-testid=\"direct-input\"]', '우체국 등기 요금 얼마야')
    pg.click('[data-testid=\"direct-judge\"]'); time.sleep(0.15)
    ck('라이브 💡 대화 코치 칩(우체국 요금)', pg.locator('#coachRow .chip').count() >= 1 and any(c['id'] == 'postal-fee' for c in pg.evaluate("window.__coachLog")))
    close_modals(pg)
    pg.click('#summaryBtn'); time.sleep(0.2)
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
    ck('라이브 시뮬레이션: 번역은 모두 L(상대방 목소리), 코치는 R(내 귀)', all(x.get('ear') == 'L' for x in lg) and all(x.get('ear') == 'R' for x in lg_all if x.get('tag') == 'coach'), [(x.get('ear'), x.get('tag')) for x in lg_all])
    close_modals(pg)
    pg.screenshot(path=os.path.join(SHOT, '05-라이브-양방향-시뮬레이션.png'))
    o = body_no_overflow(pg)
    ck('라이브 390×844 가로 넘침 0', o['over'] <= 0 and not o['bad'], o)
    ck('라이브 스트리밍 규칙 훅 존재', pg.evaluate("!!(window.__whisper.stream && window.__whisper.stream.onPartial && window.__whisper.stream.SILENCE_MS >= 550 && window.__whisper.stream.SILENCE_MS <= 650)"))


if __name__ == '__main__':
    main()
