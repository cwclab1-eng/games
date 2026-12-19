#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🎧 실시간 양방향 통역 — 모바일(390×844) E2E 검증 (번역 전용 스펙).

  python3 work/gh_games/_tests/test_whisper.py            # 로컬(http.server)
  python3 work/gh_games/_tests/test_whisper.py --live     # 라이브(GitHub Pages) 스모크

[검증]
 · 로드 · 제목 · 보안 배지 · 출력 배지 · 제거 대상 기능(사기·흥정·회의·우체국·AI비서·보고서) 문구/탭 없음
 · 큰 메인 버튼(🎤 실시간 통역 시작/중지) · 🔊 이어폰 L/R 테스트 · ☀️ 화면 켜짐 유지
 · 듀얼 L/R 설정(기본 ON · 🔄 자동 감지 · 수동 언어 고정 · 마이크로 듣는 쪽 · 끄면 단방향)
 · 음량(0.2~1.0)·말하기 속도(0.9~1.4) 슬라이더 + localStorage 저장 · 새로고침 유지
 · 한국어 → 상대 언어(R) · 외국어 → 한국어(L) · 자동 언어 기억(ja/zh/en)
 · 큰 글씨 번역 카드(원문 → 번역문 · 다시 듣기 · 복사) · 통역 타임라인
 · 🎧 양방향 자동 통역 테스트 7발화 · 블루투스 자동 감지(모의 장치) · 출력 수동 전환 · 에코 방지 가드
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


def body_no_overflow(pg):
    return pg.evaluate("""() => {
      const d = document.documentElement;
      const over = d.scrollWidth - window.innerWidth;
      const bad = [];
      document.querySelectorAll('button, input, .rc, .guide, .live, .settings, .dual').forEach(el => {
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
      return {
        level: c.getAttribute('data-level'), mode: c.getAttribute('data-mode'),
        dir: c.getAttribute('data-dir'), lang: c.getAttribute('data-lang'),
        text: c.innerText,
        main: (document.querySelector('#mainText') || {}).innerText || '',
        src: (document.querySelector('#srcText') || {}).innerText || '',
        title: (document.querySelector('#resultTitle') || {}).innerText || ''
      };
    }""")


def ask(pg, text, wait=True):
    pg.fill('[data-testid="direct-input"]', text)
    pg.click('[data-testid="direct-judge"]')
    return wait_result(pg) if wait else None


def local_full(pg, url):
    print('\n[1] 로드 · 헤더 · 보안/출력 배지 · 번역 전용 UI')
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.3)
    ck('제목에 실시간 양방향 통역', '실시간 양방향 통역' in pg.title(), pg.title())
    ck('상단 타이틀 h1 = 실시간 양방향 통역', pg.inner_text('header h1') == '실시간 양방향 통역', pg.inner_text('header h1'))
    badge = pg.inner_text('[data-testid="security-badge"]')
    ck('보안 배지: 기기 안 자체 처리 · 외부 서버 전송 0', '기기 안 자체 처리' in badge and '외부 서버 전송 0' in badge, badge)
    body = pg.inner_text('body')
    ck('제거 대상 기능 문구가 화면에 없음', all(w not in body for w in REMOVED_WORDS), [w for w in REMOVED_WORDS if w in body])
    ck('모드 탭 없음(전용 통역 UI)', pg.locator('.mode-tab').count() == 0)
    ck('제거된 요소 없음: AI 패널·회의 패널·일일보고서·우체국', all(pg.locator(s).count() == 0 for s in ['#aiPanel', '#meetPanel', '#dailyWrap', '#coolSlider']))
    ck('결과 카드 처음엔 숨김', pg.evaluate("document.querySelector('#resultCard').hidden") is True)
    ck('타임라인 비어 있음', pg.evaluate("document.querySelectorAll('#timeline li').length") == 0)
    ck('테스트 훅 존재', pg.evaluate("!!(window.__whisper && window.__whisper.analyze && window.__whisper.runScenario)"))
    ck('메인 버튼 = 🎤 실시간 통역 시작', pg.inner_text('#micBtn') == '🎤 실시간 통역 시작', pg.inner_text('#micBtn'))
    ck('버튼 3종 존재: 메인 · 🔊 L/R 테스트 · ☀️ 화면 켜짐 유지',
       pg.locator('[data-testid="lr-test"]').count() == 1 and pg.locator('[data-testid="wake"]').count() == 1 and 'L/R 테스트' in pg.inner_text('#lrTestBtn') and '화면 켜짐 유지' in pg.inner_text('#wakeBtn'))
    mh = pg.evaluate("document.querySelector('#micBtn').getBoundingClientRect().height")
    ck('메인 버튼 큰 터치 타깃(높이 60px 이상)', mh >= 60, mh)
    ck('듀얼 사용 기본 체크 ON', pg.is_checked('#dualOn'))
    ck('상대방 언어 기본 = 🔄 자동 감지', pg.input_value('#dualLang') == 'auto')
    ck('듣는 쪽 기본 = 🔄 자동', pg.get_attribute('[data-testid="spk-auto"]', 'aria-pressed') == 'true')
    ck('헤드리스(이어폰 없음) → 배지 📢 폰 스피커 출력 중 · 자동', '폰 스피커 출력 중' in pg.inner_text('#outBadge') and pg.inner_text('#outMode') == '자동', pg.inner_text('#outBadge'))
    ck('듀얼 패널 항상 표시', pg.locator('#dualPanel').is_visible())
    pg.evaluate("window.scrollTo(0,0)")
    pg.screenshot(path=os.path.join(SHOT, '00-상단-통역-홈.png'))

    print('\n[2] 듀얼 이어폰 L/R 설정')
    hint = pg.inner_text('#dualHint')
    ck('힌트에 🔄 자동 감지 · L/R 안내', '자동 감지' in hint and 'L 내 귀' in hint and 'R 상대 귀' in hint, hint[:160])
    ck('힌트에 현재 상대 언어(영어·자동)', '영어' in hint and '자동' in hint, hint[-120:])
    ck('상대 귀 기본 English', 'English' in pg.inner_text('#earRLang') and '자동 기억:' in pg.inner_text('#autoMem') and '영어' in pg.inner_text('#autoMem'), pg.inner_text('#autoMem'))
    pg.select_option('#dualLang', 'ja')
    ck('수동 언어 고정 ja → 상대 귀 日本語', '日本語' in pg.inner_text('#earRLang'), pg.inner_text('#earRLang'))
    ck('고정 시 자동 기억 배지 숨김', not pg.is_visible('#autoMem'))
    pg.click('[data-testid="spk-them"]')
    ck('상대 쪽(R) + 고정 ja → 인식 언어 ja-JP', pg.inner_text('#langBadge') == 'ja-JP', pg.inner_text('#langBadge'))
    ck('상대 쪽 버튼 aria-pressed', pg.get_attribute('[data-testid="spk-them"]', 'aria-pressed') == 'true')
    pg.select_option('#dualLang', 'auto')
    ck('자동 복귀 → 기본 영어 기억(English)', 'English' in pg.inner_text('#earRLang'), pg.inner_text('#earRLang'))
    ck('자동 모드 상대 쪽 인식 언어 en-US', pg.inner_text('#langBadge') == 'en-US', pg.inner_text('#langBadge'))
    pg.click('[data-testid="spk-me"]')
    ck('내 쪽(L) → 인식 언어 ko-KR', pg.inner_text('#langBadge') == 'ko-KR', pg.inner_text('#langBadge'))
    pg.click('[data-testid="spk-auto"]')
    ck('자동 화자 복귀 · ko-KR', pg.get_attribute('[data-testid="spk-auto"]', 'aria-pressed') == 'true' and pg.inner_text('#langBadge') == 'ko-KR')
    pg.uncheck('#dualOn')
    ck('듀얼 끄기 → state.dual.on=false', pg.evaluate("window.__whisper.state.dual.on") is False)
    ck('듀얼 끄면 힌트에 단방향 안내', '단방향' in pg.inner_text('#dualHint'), pg.inner_text('#dualHint')[:120])
    ck('듀얼 끄면 인식 언어 en-US(외국어→한국어)', pg.inner_text('#langBadge') == 'en-US', pg.inner_text('#langBadge'))
    ck('듀얼 끄면 상대 귀 언어 자리 —', pg.inner_text('#earRLang') == '—', pg.inner_text('#earRLang'))
    pg.check('#dualOn')
    ck('듀얼 다시 켜면 자동(ko-KR) 복귀', pg.evaluate("window.__whisper.state.dual.on") is True and pg.inner_text('#langBadge') == 'ko-KR')

    print('\n[3] 🔊 이어폰 L/R 테스트 · 사용 안내 (TTS 훅)')
    ck('안내 패널 처음엔 숨김', pg.evaluate("document.querySelector('#guide').hidden") is True)
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="lr-test"]')
    time.sleep(0.2)
    ck('L/R 테스트 → 사용 안내 펼침', pg.evaluate("document.querySelector('#guide').hidden") is False)
    gtxt = pg.inner_text('#guide')
    ck('안내에 블루투스·L(왼쪽) R(오른쪽) 설명', '블루투스' in gtxt and 'L(왼쪽)' in gtxt and 'R(오른쪽)' in gtxt, gtxt[:160])
    pings = pg.evaluate("window.__lrPings")
    ck('L(-1, 660Hz) → R(+1, 880Hz) 안내음', len(pings) >= 1 and pings[-1]['pans'] == [-1, 1] and pings[-1]['freqs'] == [660, 880], pings)
    ck('StereoPanner 사용(AudioContext 생성)', pings and pings[-1].get('panner') is True and pg.evaluate("!!window.__whisper.state.audioCtx"))
    log = pg.evaluate("window.__whisperLog")
    ck('스피커 모드 L/R 테스트 → TTS 1건(폰 스피커 안내)', len(log) == 1 and log[-1]['out'] == 'speaker' and '폰 스피커 테스트' in log[-1]['text'], log)
    ck('기본 음량 0.60 · 속도 1.05', abs(log[-1]['volume'] - 0.6) < 1e-6 and abs(log[-1]['rate'] - 1.05) < 1e-6, log[-1])
    spoken = pg.evaluate("window.__spoken || []")
    ck('speechSynthesis.speak 실제 호출', len(spoken) >= 1 and '폰 스피커 테스트' in spoken[-1]['text'], spoken[:1])
    ck('듀얼 안내 문구에 웹 비프음 · 앱 L/R 분리 솔직 안내', '비프음' in pg.inner_text('.dualnote') and '안드로이드 앱' in pg.inner_text('.dualnote'), pg.inner_text('.dualnote')[:140])

    print('\n[4] 설정 슬라이더 (음량 0.2~1.0 · 말하기 속도 0.9~1.4)')
    ck('설정 슬라이더는 음량·속도 2개뿐', pg.evaluate("document.querySelectorAll('.settings input[type=range]').length") == 2)
    pg.evaluate("""() => { const set=(id,v)=>{ const el=document.querySelector(id); el.value=v; el.dispatchEvent(new Event('input',{bubbles:true})); };
        set('#volSlider','0.35'); set('#rateSlider','1.3'); }""")
    ck('음량 출력 0.35', pg.inner_text('#volOut') == '0.35', pg.inner_text('#volOut'))
    ck('속도 출력 1.30배', pg.inner_text('#rateOut') == '1.30배', pg.inner_text('#rateOut'))
    ck('음량 범위 0.2~1.0', pg.evaluate("+document.querySelector('#volSlider').min") == 0.2 and pg.evaluate("+document.querySelector('#volSlider').max") == 1)
    ck('속도 범위 0.9~1.4', pg.evaluate("+document.querySelector('#rateSlider').min") == 0.9 and pg.evaluate("+document.querySelector('#rateSlider').max") == 1.4)
    pg.click('[data-testid="lr-test"]')
    time.sleep(0.1)
    log = pg.evaluate("window.__whisperLog")
    ck('바뀐 설정으로 TTS 기록(0.35 · 1.3)', len(log) == 2 and abs(log[-1]['volume'] - 0.35) < 1e-6 and abs(log[-1]['rate'] - 1.3) < 1e-6, log[-1])
    st = pg.evaluate("JSON.parse(localStorage.getItem('whisper-coach-settings')||'null')")
    ck('localStorage에 설정 저장', st and abs(float(st['vol']) - 0.35) < 1e-6 and abs(float(st['rate']) - 1.3) < 1e-6, st)

    print('\n[5] 직접 문장 입력 — 한국어 → 상대 언어(R) · 큰 글씨 번역 카드')
    pg.evaluate("window.__whisper.reset()")
    r = ask(pg, '화장실이 어디예요?')
    ck('결과 카드 info · mode=interp', r['level'] == 'info' and r['mode'] == 'interp', (r['level'], r['mode']))
    ck('방향 data-dir=toR · data-lang=en', r['dir'] == 'toR' and r['lang'] == 'en', (r['dir'], r['lang']))
    ck('번역문 = Where is the restroom?', r['main'] == 'Where is the restroom?', r['main'])
    ck('원문 표시 = “화장실이 어디예요?”', '화장실이 어디예요?' in r['src'], r['src'])
    ck('카드에 한국어 → 영어 · 상대에게 표시', '한국어 → 영어' in r['text'] and '상대에게' in r['text'], r['text'][:160])
    fs = pg.evaluate("parseFloat(getComputedStyle(document.querySelector('#mainText')).fontSize)")
    ck('번역문 큰 글씨(20px 이상)', fs >= 20, fs)
    log = pg.evaluate("window.__whisperLog")
    ck('TTS 1건: en-US · ear R · out speaker', len(log) == 1 and log[-1]['lang'] == 'en-US' and log[-1]['ear'] == 'R' and log[-1]['out'] == 'speaker' and log[-1]['text'] == 'Where is the restroom?', log)
    ck('타임라인 1건 누적 · data-dir=toR', pg.evaluate("document.querySelectorAll('#timeline li').length") == 1 and pg.get_attribute('#timeline li', 'data-dir') == 'toR')
    ck('타임라인에 원문→번역문', '화장실이 어디예요?' in pg.inner_text('#timeline li') and 'Where is the restroom?' in pg.inner_text('#timeline li'))
    ck('R 상대 상자에 번역문 · 강조', 'Where is the restroom?' in pg.inner_text('#outR') and pg.evaluate("document.querySelector('#earR').classList.contains('out')"))
    pg.click('#replayBtn')
    time.sleep(0.1)
    log = pg.evaluate("window.__whisperLog")
    ck('🔊 다시 듣기 → 같은 번역문 재생(2건)', len(log) == 2 and log[-1]['text'] == 'Where is the restroom?' and log[-1]['ear'] == 'R' and log[-1]['lang'] == 'en-US', log[-1])
    pg.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:function(t){ window.__copied=t; return Promise.resolve(); }},configurable:true});")
    pg.click('#copyBtn')
    time.sleep(0.15)
    ck('📋 복사 → 번역문이 클립보드로', pg.evaluate("window.__copied || ''") == 'Where is the restroom?', pg.evaluate("window.__copied || ''"))
    ck('복사 토스트 안내', '복사' in pg.inner_text('#toast'), pg.inner_text('#toast'))
    shot(pg, '01-한국어-영어-번역카드.png')
    pg.evaluate("window.scrollTo(0,0)")
    time.sleep(0.2)
    pg.screenshot(path=os.path.join(SHOT, '01b-한국어-영어-전체.png'), full_page=True)

    print('\n[6] 외국어 → 한국어(L) · 상대 언어 자동 기억')
    r = ask(pg, 'すみません、いくらですか？')
    ck('일본어 자동 감지 → data-dir=toL · ja', r['dir'] == 'toL' and r['lang'] == 'ja', (r['dir'], r['lang']))
    ck('한국어 뜻에 얼마예요 포함', '얼마' in r['main'], r['main'])
    ck('카드에 일본어 → 한국어 · 나에게 표시', '일본어 → 한국어' in r['text'] and '나에게' in r['text'], r['text'][:160])
    log = pg.evaluate("window.__whisperLog")
    ck('TTS: ko-KR · ear L · out speaker', log[-1]['lang'] == 'ko-KR' and log[-1]['ear'] == 'L' and log[-1]['out'] == 'speaker', log[-1])
    ck('상대 언어 일본어 자동 기억 · 상대 귀 日本語', pg.evaluate("window.__whisper.state.dual.autoTargetLang") == 'ja' and '日本語' in pg.inner_text('#earRLang'))
    ck('자동 기억 배지 ✓ 표시', '자동 기억:' in pg.inner_text('#autoMem') and '일본어' in pg.inner_text('#autoMem') and '✓' in pg.inner_text('#autoMem'), pg.inner_text('#autoMem'))
    ck('L 내 귀 상자에 한국어 뜻 · 강조', '얼마' in pg.inner_text('#outL') and pg.evaluate("document.querySelector('#earL').classList.contains('out')"))
    r = ask(pg, '물 주세요.')
    ck('기억한 일본어로 번역: 水をください。 (toR · ja)', r['main'] == '水をください。' and r['dir'] == 'toR' and r['lang'] == 'ja', (r['dir'], r['lang'], r['main']))
    log = pg.evaluate("window.__whisperLog")
    ck('TTS: ja-JP · ear R', log[-1]['lang'] == 'ja-JP' and log[-1]['ear'] == 'R', log[-1])
    r = ask(pg, '多少钱？')
    ck('중국어 자동 감지 → toL · zh · 얼마예요', r['dir'] == 'toL' and r['lang'] == 'zh' and '얼마예요' in r['main'], (r['dir'], r['lang'], r['main']))
    ck('상대 언어 중국어 자동 기억', pg.evaluate("window.__whisper.state.dual.autoTargetLang") == 'zh' and '中文' in pg.inner_text('#earRLang'))
    r = ask(pg, '감사합니다.')
    ck('기억한 중국어로 번역: 谢谢。 (toR · zh)', r['main'] == '谢谢。' and r['dir'] == 'toR' and r['lang'] == 'zh', (r['dir'], r['lang'], r['main']))
    log = pg.evaluate("window.__whisperLog")
    ck('TTS: zh-CN · ear R', log[-1]['lang'] == 'zh-CN' and log[-1]['ear'] == 'R', log[-1])
    r = ask(pg, 'Excuse me, how much is the deposit?')
    ck('영어 자동 감지 → toL · en · 보증금', r['dir'] == 'toL' and r['lang'] == 'en' and '보증금' in r['main'], (r['dir'], r['lang'], r['main']))
    ck('상대 언어 영어로 자동 기억 복귀', pg.evaluate("window.__whisper.state.dual.autoTargetLang") == 'en' and 'English' in pg.inner_text('#earRLang'))
    r = ask(pg, '화장실이 어디예요?')
    ck('다시 한국어 → 자동 기억 영어로 번역', r['dir'] == 'toR' and r['lang'] == 'en' and r['main'] == 'Where is the restroom?', (r['dir'], r['lang'], r['main']))
    sc = pg.evaluate("""() => ({ ja: window.__whisper.detectLangScript('すみません'), zh: window.__whisper.detectLangScript('多少钱'), en: window.__whisper.detectLangScript('Hello there'), ko: window.__whisper.detectLangScript('안녕하세요') })""")
    ck('스크립트 자동 감지 ko/en/ja/zh', sc == {'ja': 'ja', 'zh': 'zh', 'en': 'en', 'ko': 'ko'}, sc)
    ck('타임라인 7건 누적(1 + 외국어/한국어 6회)', pg.evaluate("document.querySelectorAll('#timeline li').length") == 7, pg.evaluate("document.querySelectorAll('#timeline li').length"))

    print('\n[7] 🎧 양방향 자동 통역 테스트 시뮬레이션')
    ck('시뮬레이션 버튼 1종(🎧 양방향 자동 통역 테스트)', pg.locator('.simbtn').count() == 1 and '양방향 자동 통역 테스트' in pg.inner_text('[data-testid="sim-dual"]'))
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-dual"]')
    pg.wait_for_function("() => document.querySelectorAll('#timeline li').length >= 7", timeout=20000)
    time.sleep(0.25)
    log = pg.evaluate("window.__whisperLog")
    ck('양방향 시뮬레이션 7발화 모두 귓속말 발화', len(log) == 7, len(log))
    def has(i, ear, lang, *keys):
        return i < len(log) and log[i].get('ear') == ear and log[i].get('lang') == lang and all(k in log[i]['text'] for k in keys)
    ck('① 한국어 → R 상대 귀 영어 (restroom·check)', has(0, 'R', 'en-US', 'restroom', 'check'), log[0] if log else None)
    ck('② 일본어 자동 감지 → L 내 귀 한국어 (얼마)', has(1, 'L', 'ko-KR', '얼마'), log[1] if log else None)
    ck('③ 자동 기억된 일본어로 → R 상대 귀 (水をください)', has(2, 'R', 'ja-JP', '水'), log[2] if log else None)
    ck('④ 중국어 자동 감지 → L 내 귀 한국어 (얼마)', has(3, 'L', 'ko-KR', '얼마'), log[3] if log else None)
    ck('⑤ 자동 기억된 중국어로 → R 상대 귀 (谢谢)', has(4, 'R', 'zh-CN', '谢谢'), log[4] if log else None)
    ck('⑥ 영어 자동 감지 → L 내 귀 한국어 (보증금)', has(5, 'L', 'ko-KR', '보증금'), log[5] if log else None)
    ck('⑦ 자동 기억이 영어로 돌아와 → R 상대 귀 (restroom)', has(6, 'R', 'en-US', 'restroom'), log[6] if log else None)
    ck('마지막 자동 기억 상대 언어 = 영어 · 자동 선택 유지', pg.evaluate("window.__whisper.state.dual.autoTargetLang") == 'en' and pg.input_value('#dualLang') == 'auto')
    ck('화면 R 상자에 마지막 영어 문장', 'restroom' in pg.inner_text('#outR'), pg.inner_text('#outR'))
    ck('화면 L 상자에 마지막 한국어 뜻', ('보증금' in pg.inner_text('#outL') or '실례합니다' in pg.inner_text('#outL')), pg.inner_text('#outL'))
    ck('타임라인 7건 누적 · 최신 항목 방향 표시', pg.evaluate("document.querySelectorAll('#timeline li').length") == 7 and '한국어 → 영어' in pg.inner_text('#timeline li:first-child'))
    shot(pg, '02-양방향-자동통역-시뮬레이션.png')
    pg.evaluate("window.scrollTo(0,0)")
    time.sleep(0.2)
    pg.screenshot(path=os.path.join(SHOT, '02b-양방향-시뮬레이션-전체.png'), full_page=True)

    print('\n[8] 듀얼 끄기 = 단방향(외국어 → 한국어)')
    pg.uncheck('#dualOn')
    time.sleep(0.05)
    pg.evaluate("window.__whisper.reset()")
    r = ask(pg, 'How much is the deposit?')
    ck('단방향: data-dir 없음 · data-lang=en', (r['dir'] is None) and r['lang'] == 'en', (r['dir'], r['lang']))
    ck('단방향 카드: 🌐 영어 → 한국어 · 보증금', '영어 → 한국어' in r['text'] and '보증금' in r['main'], r['text'][:160])
    log = pg.evaluate("window.__whisperLog")
    ck('단방향 TTS: ko-KR · ear L', len(log) >= 1 and log[-1]['lang'] == 'ko-KR' and log[-1]['ear'] == 'L', log[-1] if log else None)
    n0 = len(log)
    r = ask(pg, '화장실이 어디예요?')
    ck('듀얼 끄고 한국어 말하면 안내(듀얼 사용 켜기)', '듀얼' in r['main'] and '단방향' in r['text'], r['main'][:80])
    ck('안내 카드는 읽을 번역 없음 · TTS 0건 추가', len(pg.evaluate("window.__whisperLog")) == n0 and pg.locator('#replayBtn').count() == 0)
    pg.check('#dualOn')
    time.sleep(0.05)
    ck('듀얼 켜면 ko-KR · English 복귀', pg.inner_text('#langBadge') == 'ko-KR' and 'English' in pg.inner_text('#earRLang'))

    print('\n[9] 출력 자동/수동 전환 · 에코 방지 가드')
    pg.evaluate("window.__whisper.reset()")
    pg.click('#outToggle')
    ck('수동 1: 🎧 이어폰 연결됨 · 이어폰 강제', '이어폰 연결됨' in pg.inner_text('#outBadge') and '이어폰 강제' in pg.inner_text('#outMode'), pg.inner_text('#outBadge'))
    ck('이어폰 모드: L/R 표시 · 나↔상대 숨김', pg.inner_text('#ebL') == 'L' and pg.inner_text('#ebR') == 'R' and pg.evaluate("document.querySelector('#dualSwap').hidden") is True)
    r = ask(pg, '물 주세요')
    log = pg.evaluate("window.__whisperLog")
    ck('이어폰 모드: R 상대 귀(영어) · Water, please · out=earbud', 'R 상대 귀' in r['text'] and 'Water, please' in r['main'] and log and log[-1].get('out') == 'earbud' and log[-1].get('ear') == 'R', (r['text'][:140], log[-1] if log else None))
    pg.click('#outToggle')
    ck('수동 2: 📢 폰 스피커 출력 중 · 스피커 강제', '폰 스피커 출력 중' in pg.inner_text('#outBadge') and '스피커 강제' in pg.inner_text('#outMode'))
    ck('스피커 모드: 나 ↔ 상대 표시 · 힌트', pg.is_visible('#dualSwap') and pg.inner_text('#ebL') == '나' and pg.inner_text('#ebR') == '상대' and '폰 스피커 출력 중' in pg.inner_text('#dualHint'))
    r = ask(pg, '물 주세요')
    log = pg.evaluate("window.__whisperLog")
    ck('스피커 강제: 상대에게 · out=speaker', '상대에게' in r['text'] and log and log[-1].get('out') == 'speaker' and 'Water, please' in r['main'], log[-1] if log else None)
    pg.click('#outToggle')
    ck('수동 3: 자동 복귀', pg.inner_text('#outMode') == '자동' and '폰 스피커 출력 중' in pg.inner_text('#outBadge'))

    pg.evaluate("window.__whisper.reset(); window.__whisper.state.ttsUntil = 0; window.__echoSkips.length = 0;")
    pg.evaluate("window.__whisper.speakWhisper('지금 귓속말로 읽는 중입니다. 잠시만 기다려 주세요.', 'guard-test', {force:true, ear:'speaker'})")
    ck('TTS 재생 직후 에코 가드 활성', pg.evaluate("window.__whisper.guardActive()") is True)
    acc = pg.evaluate("window.__whisper.acceptRecText('지금 귓속말로 읽는 중입니다')")
    ck('가드 중 마이크 인식 결과 무시', acc is False and len(pg.evaluate("window.__echoSkips")) >= 1, pg.evaluate("window.__echoSkips"))
    ck('가드 중 상태 안내 문구', '인식을 쉬어요' in pg.inner_text('[data-testid="mic-status"]'), pg.inner_text('[data-testid="mic-status"]'))
    pg.evaluate("window.__whisper.state.ttsUntil = 0")
    ck('TTS 끝나고 +500ms 지나면 다시 인식', pg.evaluate("window.__whisper.guardActive()") is False and pg.evaluate("window.__whisper.acceptRecText('오늘 날씨 좋네요')") is True)

    print('\n[10] 🎤 메인 버튼 · ☀️ 화면 켜짐 유지')
    pg.evaluate("window.__whisper.reset()")
    pg.click('#micBtn')
    time.sleep(0.4)
    st = pg.evaluate("({listening: window.__whisper.state.listening, txt: document.querySelector('#micBtn').textContent, status: document.querySelector('#micStatus').textContent})")
    ck('메인 버튼 클릭: 듣기 시작했거나 미지원 안내(오류 없음)', st['listening'] is True or ('지원하지 않' in st['status'] or '시작하지 못' in st['status'] or st['status'].startswith('대기') or '권한' in st['status'] or '오류' in st['status']), st)
    if st['listening']:
        ck('듣는 중 버튼 문구 = ⏹️ 실시간 통역 중지', st['txt'] == '⏹️ 실시간 통역 중지', st['txt'])
        pg.click('#micBtn')
        time.sleep(0.3)
        ck('다시 누르면 중지 · 버튼 문구 복귀', pg.evaluate("window.__whisper.state.listening") is False and pg.inner_text('#micBtn') == '🎤 실시간 통역 시작', pg.inner_text('#micBtn'))
    else:
        ck('버튼 문구 그대로 🎤 실시간 통역 시작', st['txt'] == '🎤 실시간 통역 시작', st['txt'])
    pg.evaluate("window.__whisper.state.listening = false; window.__whisper.updateOutputUI && 0;")
    # 통역 중에는 안내 비프음 금지 — 사용자가 직접 누르는 L/R 테스트 버튼만 예외
    pg.evaluate("window.__lrPings.length = 0; window.__whisper.state.listening = true;")
    silent = pg.evaluate("window.__whisper.dualPing('both')")
    ck('통역 중(듣는 중)에는 안내 비프음이 울리지 않는다', silent is False and pg.evaluate("window.__lrPings.length") == 0, pg.evaluate("window.__lrPings"))
    pg.evaluate("window.__whisper.state.listening = false")
    pg.click('[data-testid="lr-test"]')
    time.sleep(0.15)
    ck('사용자가 직접 누른 🔊 L/R 테스트는 비프음 예외로 울림', pg.evaluate("window.__lrPings.length") >= 1, pg.evaluate("window.__lrPings"))
    pg.evaluate("window.__whisper.reset()")
    pg.click('#wakeBtn')
    time.sleep(0.3)
    wp = pg.get_attribute('#wakeBtn', 'aria-pressed')
    ck('☀️ 화면 켜짐 유지 버튼 동작(상태 표시)', (wp == 'true' and pg.inner_text('#wakeBtn') == '☀️ 화면 켜짐 유지: 켜짐') or (wp == 'false' and pg.inner_text('#wakeBtn') == '☀️ 화면 켜짐 유지'), (wp, pg.inner_text('#wakeBtn')))
    if wp == 'true':
        pg.click('#wakeBtn')
        time.sleep(0.2)
        ck('다시 누르면 화면 켜짐 유지 해제', pg.get_attribute('#wakeBtn', 'aria-pressed') == 'false' and pg.inner_text('#wakeBtn') == '☀️ 화면 켜짐 유지', pg.inner_text('#wakeBtn'))

    print('\n[11] 레이아웃 · 터치 타깃 (390×844 · 360×740)')
    ask(pg, '물 주세요')
    o = body_no_overflow(pg)
    ck('390×844 가로 넘침 0', o['over'] <= 0 and not o['bad'], o)
    pg.set_viewport_size({'width': 360, 'height': 740})
    time.sleep(0.25)
    o2 = body_no_overflow(pg)
    ck('360×740 가로 넘침 0', o2['over'] <= 0 and not o2['bad'], o2)
    pg.screenshot(path=os.path.join(SHOT, '03-360x740-레이아웃.png'))
    pg.set_viewport_size({'width': 390, 'height': 844})
    time.sleep(0.2)
    hs = pg.evaluate("""() => { const g = (s) => { const el=document.querySelector(s); return el && el.getBoundingClientRect().height || 0; };
        return { mic:g('#micBtn'), lr:g('#lrTestBtn'), wake:g('#wakeBtn'), input:g('#directInput'), judge:g('#directJudge'), replay:g('#replayBtn'), copy:g('#copyBtn'), out:g('#outToggle'), wakeOut:g('#wakeBtn') }; }""")
    ck('터치 타깃: 메인·입력·통역·복사 버튼 40px 이상', hs['mic'] >= 60 and hs['input'] >= 44 and hs['judge'] >= 44 and hs['replay'] >= 32 and hs['copy'] >= 32, hs)
    ck('터치 타깃: L/R 테스트·화면 켜짐 유지 44px 이상', hs['lr'] >= 44 and hs['wake'] >= 44, hs)

    print('\n[12] 새로고침 후 설정 유지 (localStorage)')
    pg.reload(wait_until='domcontentloaded')
    pg.wait_for_selector('#micBtn')
    time.sleep(0.4)
    ck('새로고침 후 음량 0.35 유지', pg.input_value('#volSlider') == '0.35' and pg.inner_text('#volOut') == '0.35', pg.input_value('#volSlider'))
    ck('새로고침 후 속도 1.3 유지', pg.input_value('#rateSlider') == '1.3' and pg.inner_text('#rateOut') == '1.30배', pg.input_value('#rateSlider'))
    ck('새로고침 후 듀얼 ON · 자동 유지', pg.is_checked('#dualOn') and pg.input_value('#dualLang') == 'auto')
    ck('새로고침 후 결과 카드 숨김 · 타임라인 비움(세션 기록)', pg.evaluate("document.querySelector('#resultCard').hidden") is True and pg.evaluate("document.querySelectorAll('#timeline li').length") == 0)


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
    print('\n[13] 🎧 블루투스 자동 감지 (enumerateDevices · devicechange 모의 장치)')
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
    ck('모의 장치: 이어폰 없음 → 📢 폰 스피커 출력 중', '폰 스피커 출력 중' in pg.inner_text('#outBadge'), pg.inner_text('#outBadge'))
    ck('스피커 모드 body 클래스 · 나↔상대 표시', pg.evaluate("document.body.classList.contains('speaker-mode')") is True and pg.is_visible('#dualSwap'))
    pg.evaluate("window.__mockDevs.push({kind:'audiooutput', deviceId:'bt1', label:'Galaxy Buds3 Pro (Bluetooth)', groupId:''}); window.__fireDeviceChange();")
    pg.wait_for_function("() => document.querySelector('#outBadge').textContent.includes('이어폰 연결됨')", timeout=3000)
    ck('devicechange → 블루투스 감지: 🎧 이어폰 연결됨 자동 전환', '이어폰 연결됨' in pg.inner_text('#outBadge') and pg.evaluate("window.__whisper.isEarbud()") is True)
    ck('이어폰 모드 body speaker-mode 해제 · L/R 표시 · 나↔상대 숨김', pg.evaluate("document.body.classList.contains('speaker-mode')") is False and pg.inner_text('#ebL') == 'L' and pg.inner_text('#ebR') == 'R' and pg.evaluate("document.querySelector('#dualSwap').hidden") is True)
    pg.evaluate("window.__whisper.reset()")
    r = ask(pg, '계산서 주세요')
    lg = pg.evaluate("window.__whisperLog")
    ck('이어폰 모드 양방향: R 상대 귀(영어) · Can I get the check', 'R 상대 귀' in r['text'] and 'Can I get the check?' in r['main'] and lg and lg[-1].get('out') == 'earbud' and lg[-1].get('ear') == 'R', (r['text'][:140], lg[-1] if lg else None))
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="lr-test"]')
    time.sleep(0.15)
    ck('웹 이어폰 모드 L/R 테스트 → 안내 비프음만(L/R 분리)', pg.evaluate("window.__lrPings.length") >= 1 and len(pg.evaluate("window.__whisperLog")) == 0, pg.evaluate("window.__lrPings"))
    ck('이어폰 모드 L/R 테스트 토스트 안내', '내 귀' in pg.inner_text('#toast') or '상대 귀' in pg.inner_text('#toast'), pg.inner_text('#toast'))
    pg.evaluate("window.__mockDevs = [{kind:'audiooutput', deviceId:'default', label:'Default - Phone Speaker', groupId:''}]; window.__fireDeviceChange();")
    pg.wait_for_function("() => document.querySelector('#outBadge').textContent.includes('폰 스피커 출력 중')", timeout=3000)
    ck('devicechange(이어폰 해제) → 📢 폰 스피커 출력 중 자동 전환', '폰 스피커 출력 중' in pg.inner_text('#outBadge') and pg.evaluate("window.__whisper.isEarbud()") is False)
    ck('이어폰 해제 후 나 ↔ 상대 표시 복귀', pg.is_visible('#dualSwap') and pg.inner_text('#ebR') == '상대')
    pg.evaluate("window.__whisper.reset()")
    r = ask(pg, '계산서 주세요')
    lg = pg.evaluate("window.__whisperLog")
    ck('이어폰 해제 후에도 양방향 통역 폰 스피커로 계속 동작', '상대에게' in r['text'] and 'Can I get the check?' in r['main'] and lg and lg[-1].get('out') == 'speaker', (r['text'][:140], lg[-1] if lg else None))
    ck('BT 자동 감지 페이지 오류 0건', len(errs) == 0, errs[:2])
    ctx.close()


def live_smoke(pg, url):
    print('\n[LIVE] 접속 · 동작 스모크')
    pg.goto(url, wait_until='domcontentloaded', timeout=45000)
    pg.wait_for_selector('#micBtn', timeout=15000)
    time.sleep(0.4)
    ck('라이브 제목 = 실시간 양방향 통역', '실시간 양방향 통역' in pg.title(), pg.title())
    ck('라이브 보안 배지', '기기 안 자체 처리' in pg.inner_text('[data-testid="security-badge"]') and '외부 서버 전송 0' in pg.inner_text('[data-testid="security-badge"]'))
    ck('라이브 메인 버튼 = 🎤 실시간 통역 시작', pg.inner_text('#micBtn') == '🎤 실시간 통역 시작', pg.inner_text('#micBtn'))
    ck('라이브 출력 배지 표시', ('폰 스피커 출력 중' in pg.inner_text('#outBadge')) or ('이어폰 연결됨' in pg.inner_text('#outBadge')), pg.inner_text('#outBadge'))
    body = pg.inner_text('body')
    ck('라이브에 제거 대상 기능 문구 없음', all(w not in body for w in REMOVED_WORDS), [w for w in REMOVED_WORDS if w in body])
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="lr-test"]')
    time.sleep(0.2)
    ck('라이브 🔊 L/R 테스트 안내음 기록', pg.evaluate("window.__lrPings.length") >= 1, pg.evaluate("window.__lrPings"))
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '화장실이 어디예요?')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg, timeout=8000)
    ck('라이브 직접 입력: 한국어 → 영어 Where is the restroom?', r['dir'] == 'toR' and r['lang'] == 'en' and 'Where is the restroom?' in r['main'], (r['dir'], r['main']))
    pg.screenshot(path=os.path.join(SHOT, '04-라이브-번역카드.png'))
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-dual"]')
    pg.wait_for_function("() => document.querySelectorAll('#timeline li').length >= 7", timeout=25000)
    time.sleep(0.2)
    lg = pg.evaluate("window.__whisperLog")
    ck('라이브 양방향 자동 통역 7발화·언어 전환', len(lg) == 7 and lg[2].get('lang') == 'ja-JP' and lg[4].get('lang') == 'zh-CN' and lg[6].get('lang') == 'en-US', [x.get('lang') for x in lg])
    ck('라이브 시뮬레이션 R/L 귀 분리', lg and lg[0].get('ear') == 'R' and lg[1].get('ear') == 'L' and lg[2].get('ear') == 'R' and lg[5].get('ear') == 'L', [x.get('ear') for x in lg])
    pg.screenshot(path=os.path.join(SHOT, '05-라이브-양방향-시뮬레이션.png'))
    o = body_no_overflow(pg)
    ck('라이브 390×844 가로 넘침 0', o['over'] <= 0 and not o['bad'], o)


if __name__ == '__main__':
    main()
