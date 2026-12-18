#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🎧 실시간 AI 귓속말 코치 — 모바일(390×844) E2E 검증.

  python3 work/gh_games/_tests/test_whisper.py            # 로컬(http.server)
  python3 work/gh_games/_tests/test_whisper.py --live     # 라이브(GitHub Pages) 스모크

[검증]
 · 로드 · 보안 배지 · 모드 3종 전환(ko-KR/en-US) · 이어폰 안내 & 귓속말 테스트 TTS 훅
 · 귓속말 설정(음량·속도·쿨다운) 반영 · 쿨다운으로 중복 경고 건너뛰기 · 다시 듣기 강제 발화
 · 시나리오 4종: 위험도·레벨·라벨·대처 멘트·귓속말 발화 · 타임라인 누적
 · 직접 입력 판정(사기/정상/흥정/영어) · 마이크 버튼 무오류 · WakeLock 버튼 무오류
 · 390×844 · 360×740 가로 넘침 0 · 터치 타깃 높이 · 콘솔/페이지/HTTP 오류 0
"""
import os, sys, json, time, threading, http.server, functools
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
IGNORE = {'on': False}   # 목(mock) 실패 응답 시험 중에는 그 오류를 세지 않는다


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
      document.querySelectorAll('button, input, .rc, .guide, .live, .settings').forEach(el => {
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
    time.sleep(0.2)
    pg.screenshot(path=os.path.join(SHOT, name))


def wait_result(pg, timeout=6000):
    pg.wait_for_function("() => { const c=document.querySelector('#resultCard'); return c && !c.hidden && c.getAttribute('data-level'); }", timeout=timeout)
    return pg.evaluate("() => ({level:document.querySelector('#resultCard').getAttribute('data-level'), risk:+document.querySelector('#resultCard').getAttribute('data-risk'), mode:document.querySelector('#resultCard').getAttribute('data-mode'), text:document.querySelector('#resultCard').innerText})")


def local_full(pg, url):
    print('\n[1] 로드 · 헤더 · 보안 배지')
    pg.goto(url, wait_until='domcontentloaded')
    pg.wait_for_selector('#testWhisperBtn')
    ck('제목에 실시간 AI 귓속말 코치', '실시간 AI 귓속말 코치' in pg.title(), pg.title())
    badge = pg.inner_text('.badge')
    ck('보안 배지: 외부 서버 전송 0 · 기기 안 자체 판독', '외부 서버 전송 0' in badge and '기기 안 자체 판독' in badge, badge)
    ck('초기 모드 = shield', pg.evaluate("document.body.getAttribute('data-mode')") == 'shield')
    ck('초기 결과 카드 숨김', pg.evaluate("document.querySelector('#resultCard').hidden") is True)
    ck('타임라인 비어 있음', pg.evaluate("document.querySelectorAll('#timeline li').length") == 0)
    ck('테스트 훅 존재', pg.evaluate("!!(window.__whisper && window.__whisper.analyze)"))

    print('\n[2] 모드 3종 전환')
    pg.click('[data-testid="mode-bargain"]')
    ck('흥정 코치 탭 → body mode=bargain', pg.evaluate("document.body.getAttribute('data-mode')") == 'bargain')
    ck('흥정 탭 aria-pressed=true', pg.get_attribute('[data-testid="mode-bargain"]', 'aria-pressed') == 'true')
    ck('흥정 모드 힌트 표시', '호구 방지 흥정 코치' in pg.inner_text('#modeHint'))
    ck('인식 언어 ko-KR', pg.inner_text('#langBadge') == 'ko-KR')
    ck('4번째 탭 💬 자유 AI 비서 존재', pg.locator('[data-testid="mode-assistant"]').count() == 1)
    ck('통역 탭 전엔 듀얼 패널 숨김', pg.evaluate("document.querySelector('#dualPanel').hidden") is True)
    pg.click('[data-testid="mode-interp"]')
    ck('통역 탭 → body mode=interp', pg.evaluate("document.body.getAttribute('data-mode')") == 'interp')
    ck('통역 모드 힌트에 듀얼 이어폰 안내', '듀얼 이어폰' in pg.inner_text('#modeHint'))
    ck('통역 탭에서 듀얼 L/R 패널 표시', pg.evaluate("document.querySelector('#dualPanel').hidden") is False)
    pg.evaluate("window.scrollTo(0,0)")
    pg.screenshot(path=os.path.join(SHOT, '00-상단-4모드-탭.png'))
    ck('듀얼 기본: 자동 언어(수동 설정 없음)', pg.input_value('#dualLang') == 'auto')
    ck('듀얼 자동 모드 인식 언어 ko-KR', pg.inner_text('#langBadge') == 'ko-KR', pg.inner_text('#langBadge'))
    pg.click('[data-testid="spk-them"]')
    ck('상대 쪽(R) 화자 전환 → 인식 언어 en-US', pg.inner_text('#langBadge') == 'en-US', pg.inner_text('#langBadge'))
    ck('상대 쪽 버튼 aria-pressed', pg.get_attribute('[data-testid="spk-them"]', 'aria-pressed') == 'true')
    pg.click('[data-testid="spk-me"]')
    ck('내 쪽(L) 화자 전환 → 인식 언어 ko-KR', pg.inner_text('#langBadge') == 'ko-KR', pg.inner_text('#langBadge'))
    pg.click('[data-testid="spk-auto"]')
    ck('자동 화자 복귀', pg.get_attribute('[data-testid="spk-auto"]', 'aria-pressed') == 'true')
    pg.select_option('#dualLang', 'ja')
    ck('수동 언어 고정 시 상대 귀 언어 日本語', '日本語' in pg.inner_text('#earRLang'), pg.inner_text('#earRLang'))
    pg.select_option('#dualLang', 'auto')
    ck('자동으로 되돌리면 기본 영어 기억', 'English' in pg.inner_text('#earRLang'), pg.inner_text('#earRLang'))
    pg.click('[data-testid="mode-assistant"]')
    ck('자유 AI 비서 탭 → body mode=assistant', pg.evaluate("document.body.getAttribute('data-mode')") == 'assistant')
    ck('AI 비서 모드 힌트 표시', '자유 AI 비서' in pg.inner_text('#modeHint'))
    ck('AI 비서 모드 인식 언어 ko-KR', pg.inner_text('#langBadge') == 'ko-KR')
    ck('AI 비서 탭에선 듀얼 패널 숨김', pg.evaluate("document.querySelector('#dualPanel').hidden") is True)
    pg.click('[data-testid="mode-shield"]')
    ck('방패 탭 복귀 → shield', pg.evaluate("document.body.getAttribute('data-mode')") == 'shield')
    ck('방패 모드 언어 ko-KR', pg.inner_text('#langBadge') == 'ko-KR')

    print('\n[3] 이어폰 안내 & 귓속말 테스트 (TTS 훅)')
    ck('안내 패널 처음엔 숨김', pg.evaluate("document.querySelector('#guide').hidden") is True)
    pg.click('[data-testid="test-whisper"]')
    ck('안내 패널 열림', pg.evaluate("document.querySelector('#guide').hidden") is False)
    ck('안내에 블루투스·한쪽 귀 문구', '블루투스' in pg.inner_text('#guide') and '한쪽' in pg.inner_text('#guide'))
    log = pg.evaluate("window.__whisperLog")
    ck('TTS 기록 1건', len(log) == 1, len(log))
    ck('테스트 문구가 한국어 귓속말', log and '귓속말 테스트' in log[-1]['text'] and log[-1]['lang'] == 'ko-KR', log[-1] if log else None)
    ck('기본 음량 0.6 · 속도 1.05', log and abs(log[-1]['volume'] - 0.6) < 1e-6 and abs(log[-1]['rate'] - 1.05) < 1e-6, log[-1] if log else None)
    spoken = pg.evaluate("window.__spoken || []")
    ck('speechSynthesis.speak 실제 호출', len(spoken) >= 1 and '귓속말 테스트' in spoken[-1]['text'], spoken[:1])

    print('\n[4] 설정 슬라이더 (음량·속도·쿨다운)')
    pg.evaluate("""() => { const set=(id,v)=>{ const el=document.querySelector(id); el.value=v; el.dispatchEvent(new Event('input',{bubbles:true})); };
        set('#volSlider','0.35'); set('#rateSlider','1.3'); set('#coolSlider','2'); }""")
    ck('음량 출력 0.35', pg.inner_text('#volOut') == '0.35', pg.inner_text('#volOut'))
    ck('속도 출력 1.30배', pg.inner_text('#rateOut') == '1.30배', pg.inner_text('#rateOut'))
    ck('쿨다운 출력 2초', pg.inner_text('#coolOut') == '2초', pg.inner_text('#coolOut'))
    pg.click('[data-testid="test-whisper"]')
    log = pg.evaluate("window.__whisperLog")
    ck('바뀐 설정으로 TTS 기록', len(log) == 2 and abs(log[-1]['volume'] - 0.35) < 1e-6 and abs(log[-1]['rate'] - 1.3) < 1e-6, log[-1])
    ck('음량 범위 0.2~1.0', pg.evaluate("+document.querySelector('#volSlider').min") == 0.2 and pg.evaluate("+document.querySelector('#volSlider').max") == 1)
    ck('속도 범위 0.9~1.4', pg.evaluate("+document.querySelector('#rateSlider').min") == 0.9 and pg.evaluate("+document.querySelector('#rateSlider').max") == 1.4)

    print('\n[5] 시나리오 1 — 🚨 보이스피싱 전화')
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-fraud"]')
    r = wait_result(pg)
    ck('위험(danger) 판정', r['level'] == 'danger', r['level'])
    ck('위험도 90% 이상', r['risk'] >= 90, r['risk'])
    ck('모드 shield', r['mode'] == 'shield', r['mode'])
    ck('라벨: 안전계좌·원격제어·사칭', all(k in r['text'] for k in ['안전계좌', '원격제어', '사칭']), r['text'][:200])
    ck('대처 멘트에 112/1332 안내', ('112' in r['text'] or '1332' in r['text']))
    log = pg.evaluate("window.__whisperLog")
    ck('귓속말 발화 1건', len(log) == 1, len(log))
    ck('귓속말 문구가 위험 경고', log and ('위험' in log[-1]['text'] or '안전계좌' in log[-1]['text']), log[-1] if log else None)
    ck('타임라인 1건 누적', pg.evaluate("document.querySelectorAll('#timeline li').length") == 1)
    ck('타임라인 첫 항목 danger', pg.get_attribute('#timeline li', 'data-level') == 'danger')
    pg.fill('[data-testid="direct-input"]', '')
    shot(pg, '01-보이스피싱-경고.png')

    print('\n[6] 시나리오 2 — 🔧 정비소 바가지 견적')
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-auto"]')
    r = wait_result(pg)
    ck('위험(danger) 판정', r['level'] == 'danger', r['level'])
    ck('모드 bargain 자동 전환', r['mode'] == 'bargain' and pg.evaluate("document.body.getAttribute('data-mode')") == 'bargain', r['mode'])
    ck('라벨: 과잉정비·겁주기·오늘만', all(k in r['text'] for k in ['과잉정비', '겁주기', '오늘만']), r['text'][:200])
    ck('흥정 멘트에 공임비·부품비', '공임비' in r['text'] and '부품비' in r['text'])
    log = pg.evaluate("window.__whisperLog")
    ck('귓속말 발화 1건', len(log) == 1, len(log))
    ck('귓속말에 과잉정비/공임비', log and ('과잉정비' in log[-1]['text'] or '공임비' in log[-1]['text']), log[-1] if log else None)
    ck('리셋 뒤 타임라인 1건', pg.evaluate("document.querySelectorAll('#timeline li').length") == 1)

    print('\n[7] 시나리오 3 — 🏠 부동산 계약 독소조항')
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-realty"]')
    r = wait_result(pg)
    ck('위험(danger) 판정', r['level'] == 'danger', r['level'])
    ck('모드 bargain', r['mode'] == 'bargain', r['mode'])
    ck('라벨: 원상복구·계약금', '원상복구' in r['text'] and '계약금' in r['text'], r['text'][:200])
    ck('흥정 멘트에 등기부·신분증', '등기부' in r['text'] and '신분증' in r['text'])
    log = pg.evaluate("window.__whisperLog")
    ck('귓속말 발화 1건', len(log) == 1, len(log))
    ck('귓속말에 부동산/독소조항', log and ('부동산' in log[-1]['text'] or '독소조항' in log[-1]['text']), log[-1] if log else None)
    shot(pg, '02-부동산-독소조항.png')

    print('\n[8] 시나리오 4 — 🌐 영어 대화')
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-english"]')
    r = wait_result(pg)
    ck('통역(info) 판정', r['level'] == 'info', r['level'])
    ck('모드 interp 자동 전환', r['mode'] == 'interp' and pg.evaluate("document.body.getAttribute('data-mode')") == 'interp', r['mode'])
    ck('뜻에 보증금 · 조식 포함', '보증금' in r['text'] and '조식' in r['text'], r['text'][:220])
    ck('질문 표시', '질문' in r['text'])
    log = pg.evaluate("window.__whisperLog")
    ck('귓속말 발화 1건', len(log) == 1, len(log))
    ck('귓속말이 한국어 뜻', log and ('보증금' in log[-1]['text'] and '조식' in log[-1]['text']), log[-1] if log else None)
    shot(pg, '03-영어-통역.png')

    print('\n[9] 직접 입력 판정')
    pg.click('[data-testid="mode-shield"]')
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '금감원인데요, 계좌가 도용돼서 안전계좌로 이체하고 원격 앱 까셔야 합니다')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    ck('직접 입력 → 사기 danger', r['level'] == 'danger' and r['risk'] >= 90, (r['level'], r['risk']))
    ck('직접 입력 → 귓속말 발화', len(pg.evaluate("window.__whisperLog")) == 1)
    pg.fill('[data-testid="direct-input"]', '오늘 날씨 정말 좋네요')
    pg.press('[data-testid="direct-input"]', 'Enter')
    r = wait_result(pg)
    ck('정상 문장 → safe', r['level'] == 'safe', r['level'])
    ck('safe 는 귓속말하지 않음', len(pg.evaluate("window.__whisperLog")) == 1)
    pg.click('[data-testid="mode-bargain"]')
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '인테리어 공사비 부가세 별도고 오늘 계약하면 할인해 드릴게요')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    ck('인테리어·부가세 별도 → warn 이상', r['level'] in ('warn', 'danger'), r['level'])
    ck('라벨에 현금가 유도·긴급 압박·공사', all(k in r['text'] for k in ['현금가 유도', '긴급 압박', '공사']), r['text'][:200])
    pg.click('[data-testid="mode-interp"]')
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', 'Where is the pharmacy')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    ck('영어 단어 단위 통역 → 약국', r['level'] == 'info' and '약국' in r['text'], r['text'][:200])
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '안녕하세요')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    ck('통역(듀얼) 모드에 한국어 → 상대(영어) 출력', r['level'] == 'info' and '상대(영어)' in r['text'] and 'Hello' in r['text'], r['text'][:160])
    lg = pg.evaluate("window.__whisperLog")
    ck('한국어→영어 발화: ear=R · lang=en-US · out=speaker', lg and lg[-1].get('ear') == 'R' and lg[-1].get('lang') == 'en-US' and lg[-1].get('out') == 'speaker' and 'Hello' in lg[-1]['text'], lg[-1] if lg else None)
    pg.fill('[data-testid="direct-input"]', 'The weather is nice today')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    ck('영어 일반 문장 → 단어 뜻 요약(info)', r['level'] == 'info' and ('날씨' in r['text'] or '오늘' in r['text'] or '좋' in r['text'] or '사전' in r['text']), r['text'][:200])

    print('\n[10] 쿨다운 · 다시 듣기 · 복사')
    pg.click('[data-testid="mode-shield"]')
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-fraud"]')
    wait_result(pg)
    n1 = len(pg.evaluate("window.__whisperLog"))
    pg.click('[data-testid="sim-fraud"]')
    time.sleep(0.1)
    pg.wait_for_function("() => window.__whisperSkips.length >= 1", timeout=4000)
    n2 = len(pg.evaluate("window.__whisperLog"))
    ck('쿨다운 2초 안 같은 경고 재발화 차단', n1 == 1 and n2 == 1, (n1, n2))
    ck('건너뜀 기록 남음', len(pg.evaluate("window.__whisperSkips")) == 1)
    ck('타임라인 2건 누적(리셋 없이)', pg.evaluate("document.querySelectorAll('#timeline li').length") == 2, pg.evaluate("document.querySelectorAll('#timeline li').length"))
    pg.click('[data-testid="replay"]')
    n3 = len(pg.evaluate("window.__whisperLog"))
    ck('다시 듣기 버튼은 강제 재발화', n3 == 2, n3)
    ck('복사 버튼 존재', pg.is_visible('[data-testid="copy"]'))
    pg.evaluate("""() => { Object.defineProperty(navigator, 'clipboard', {value:{writeText:function(t){ window.__copied = t; return Promise.resolve(); }}, configurable:true}); }""")
    pg.click('[data-testid="copy"]')
    time.sleep(0.15)
    ck('복사 시 대처 멘트가 클립보드로', '112' in (pg.evaluate("window.__copied || ''") or ''))

    print('\n[11] 마이크 · WakeLock 버튼 (무오류)')
    pg.click('[data-testid="mic"]')
    time.sleep(1.2)
    st = pg.inner_text('[data-testid="mic-status"]')
    ck('마이크 버튼 클릭 후 상태 문구 표시', len(st) > 4, st)
    if pg.evaluate("!!(window.SpeechRecognition || window.webkitSpeechRecognition)"):
        ck('음성 인식 미지원 환경 아님(지원 브라우저)', True)
    else:
        ck('미지원 브라우저 안내 문구', '지원하지 않' in st, st)
    pg.evaluate("""() => { window.__whisper.state.listening = false; if(window.__whisper.state.rec){ try{ window.__whisper.state.rec.stop(); }catch(e){} } }""")
    pg.click('[data-testid="wake"]')
    time.sleep(0.5)
    wst = pg.get_attribute('[data-testid="wake"]', 'aria-pressed')
    ck('WakeLock 버튼 토글 상태 정상', wst in ('true', 'false'), wst)

    print('\n[12] 모바일 레이아웃 (390×844 · 360×740)')
    o = body_no_overflow(pg)
    ck('390×844 가로 넘침 0', o['over'] <= 0 and not o['bad'], o)
    hs = pg.evaluate("""() => {
      const ids = ['#testWhisperBtn', '#wakeBtn', '[data-testid=mode-shield]', '[data-testid=sim-fraud]', '#micBtn', '#directJudge'];
      return ids.map(id => { const r = document.querySelector(id).getBoundingClientRect(); return [id, Math.round(r.height), Math.round(r.width)]; });
    }""")
    ck('주요 버튼 터치 높이 44px 이상', all(h >= 44 for _, h, _w in hs), hs)
    pg.set_viewport_size({'width': 360, 'height': 740})
    time.sleep(0.2)
    o = body_no_overflow(pg)
    ck('360×740 가로 넘침 0', o['over'] <= 0 and not o['bad'], o)
    pg.set_viewport_size({'width': 390, 'height': 844})
    time.sleep(0.2)

    print('\n[13] 엔진 단위 확인 (규칙 다양성)')
    res = pg.evaluate("""() => {
      const a = window.__whisper.analyze;
      return {
        gift: a('아들 구속됐다고 상품권 핀번호 불러 주세요', 'shield').level,
        loan: a('저금리 대환 대출 해드릴게요 수수료 먼저 입금하세요', 'shield').level,
        family: a('엄마 납치됐어 금액 불러 줘', 'shield').level,
        secret: a('본인 확인 위해 인증번호와 비밀번호 불러 주세요', 'shield').level,
        safe: a('안녕하세요 날씨 좋네요', 'shield').level,
        cash: a('현금으로 하면 10만 원 빼 드릴게요 카드 안 되고요', 'bargain').level,
        deposit: a('상가 보증금 1000만 원인데 계약금 먼저 입금하시죠', 'bargain').level,
        autoWarn: a('타이어가 좀 닳았는데 바꿀까요?', 'bargain').level,
        eng2: a('Can I have the menu?', 'interp').main,
        eng3: a("I'm heading home.", 'interp').main,
        engKo: a('안전계좌로 이체하세요', 'shield').level
      };
    }""")
    ck('상품권+가족 사칭 → danger', res['gift'] == 'danger', res['gift'])
    ck('대출 선입금 → danger', res['loan'] == 'danger', res['loan'])
    ck('가족 납치 → danger', res['family'] == 'danger', res['family'])
    ck('인증번호 요구 → danger', res['secret'] == 'danger', res['secret'])
    ck('정상 인사 → safe', res['safe'] == 'safe', res['safe'])
    ck('현금가 유도 → warn 이상', res['cash'] in ('warn', 'danger'), res['cash'])
    ck('보증금+계약금 선입금 → warn 이상', res['deposit'] in ('warn', 'danger'), res['deposit'])
    ck('타이어 교체 권유 → warn', res['autoWarn'] == 'warn', res['autoWarn'])
    ck('Can I have the menu? → 메뉴 주세요', '메뉴 주세요' in res['eng2'], res['eng2'])
    ck("I'm heading home. → 집에 가는 길", '집에 가는 길' in res['eng3'], res['eng3'])
    ck('기본 모드 shield 에서도 영어 → 통역 자동', '보증금' in pg.evaluate("window.__whisper.analyze('how much is the deposit', 'shield').main"))

    print('\n[14] 💬 자유 AI 비서 — 오프라인 스마트 답변')
    pg.click('[data-testid="mode-assistant"]')
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-free"]')
    r = wait_result(pg)
    ck('자유 AI 질문 → info · assistant', r['level'] == 'info' and r['mode'] == 'assistant', (r['level'], r['mode']))
    ck('질문 요지: 약속 준비 + 주차 주의 요약', all(k in r['text'] for k in ['약속', '결제 수단', '주차', '요금', '사진']), r['text'][:260])
    ck('제목에 자유 AI 비서', '자유 AI 비서' in r['text'])
    log = pg.evaluate("window.__whisperLog")
    ck('오프라인 답변 귓속말 1건 발화', len(log) == 1 and ('주차' in log[-1]['text'] or '약속' in log[-1]['text']), log)
    ck('오프라인에선 외부 AI 호출 0건', len(pg.evaluate("window.__aiLog")) == 0)
    ck('타임라인 항목 assistant', pg.get_attribute('#timeline li', 'data-mode') == 'assistant')
    shot(pg, '04-자유AI비서-오프라인.png')

    def ask_assist(q):
        pg.evaluate("window.__whisper.reset()")
        pg.fill('[data-testid="direct-input"]', q)
        pg.click('[data-testid="direct-judge"]')
        return wait_result(pg)['text']

    import re as _re
    t1 = ask_assist('지금 몇 시야?')
    ck('시간 질문 → 현재 시각 오프라인 답변', bool(_re.search(r'지금은 (오전|오후) \d+시', t1)), t1[:180])
    t2 = ask_assist('1250 곱하기 8은?')
    ck('계산: 1250 × 8 = 10,000', '10,000' in t2, t2[:180])
    t3 = ask_assist('3만 원의 15%는?')
    ck('계산: 3만 원의 15% = 4,500', '4,500' in t3, t3[:180])
    t4 = ask_assist('1시간은 몇 분이야?')
    ck('단위 변환: 1시간 = 60 분', '60' in t4 and '분' in t4, t4[:180])
    t5 = ask_assist('브레이크 패드 언제 갈아?')
    ck('생활 상식: 브레이크 패드 3만~5만 km', '3만~5만' in t5, t5[:180])
    t6 = ask_assist('오늘 날씨 어때?')
    ck('날씨 질문 → 오프라인 한계 안내 + 우산 팁', '날씨' in t6 and '우산' in t6, t6[:180])
    t7 = ask_assist('화성 기지의 산소 농도는?')
    ck('오프라인 범위 밖 → AI 연결 안내', 'AI 지식 연결' in t7, t7[:200])
    t8 = ask_assist('안녕')
    ck('인사 대화 응답', '안녕하세요' in t8, t8[:160])

    print('\n[15] 🔌 AI 지식 연결(선택) — localStorage 저장 · 목 API 호출')
    pg.evaluate("document.querySelector('#aiPanel').open = true")
    pg.select_option('#aiProvider', 'openrouter')
    pg.fill('#aiKey', 'sk-test-key-123')
    pg.fill('#aiModel', 'test/free-model')
    pg.click('[data-testid="ai-save"]')
    cfg = pg.evaluate("JSON.parse(localStorage.getItem('whisper-coach-ai-v1')||'null')")
    ck('AI 설정 localStorage에만 저장', cfg and cfg['provider'] == 'openrouter' and cfg['key'] == 'sk-test-key-123' and cfg['model'] == 'test/free-model', cfg)
    ck('연결 상태 배지 OpenRouter', 'OpenRouter' in pg.inner_text('#aiState'), pg.inner_text('#aiState'))
    seen_or = []

    def or_ok(route):
        req = route.request
        body = json.loads(req.post_data or '{}')
        seen_or.append({'url': req.url, 'auth': req.headers.get('authorization', ''), 'body': body})
        route.fulfill(status=200, content_type='application/json',
                      body=json.dumps({'choices': [{'message': {'content': '약속 장소까지 20분, 주차장은 지하 2시간 무료예요.'}}]}))

    pg.route('**/chat/completions', or_ok)
    pg.evaluate("window.__whisper.reset()")
    q_or = '근처 주차장 요금이 얼마야? 먼저 요약해 줘'
    pg.fill('[data-testid="direct-input"]', q_or)
    pg.click('[data-testid="direct-judge"]')
    wait_result(pg)
    pg.wait_for_function("() => document.querySelector('#resultCard').innerText.includes('지하 2시간 무료')", timeout=5000)
    r = wait_result(pg)
    ck('OpenRouter 목 응답이 카드에 표시', '지하 2시간 무료' in r['text'], r['text'][:200])
    ck('AI 답변 제목에 OpenRouter · 모델', 'OpenRouter' in r['text'] and 'test/free-model' in r['text'], r['text'][:160])
    ck('AI 요청 1건 · Authorization Bearer 키', len(seen_or) == 1 and seen_or[0]['auth'] == 'Bearer sk-test-key-123', seen_or[:1])
    bo = seen_or[0]['body'] if seen_or else {}
    ck('AI 요청 본문: 모델 · 시스템 · 질문 포함', bo.get('model') == 'test/free-model' and any(m.get('role') == 'system' for m in bo.get('messages', [])) and bo.get('messages', [{}, {}])[-1].get('content') == q_or, bo)
    ck('AI 호출 기록 ok', pg.evaluate("window.__aiLog") and pg.evaluate("window.__aiLog")[-1]['ok'] is True)
    lg = pg.evaluate("window.__whisperLog")
    ck('AI 답변도 귓속말 발화 (L · ko-KR)', any(e.get('ear') == 'L' and '지하 2시간 무료' in e['text'] for e in lg), lg)
    ck('타임라인에도 AI 답변 반영', '지하 2시간 무료' in pg.inner_text('#timeline li'), pg.inner_text('#timeline li')[:160])
    shot(pg, '05-AI지식연결-답변.png')

    pg.unroute('**/chat/completions')
    fail_cnt = [0]

    def or_fail(route):
        fail_cnt[0] += 1
        route.fulfill(status=500, content_type='application/json', body='{"error":"server"}')

    pg.route('**/chat/completions', or_fail)
    IGNORE['on'] = True
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '주차 요금 다시 알려 줘')
    pg.click('[data-testid="direct-judge"]')
    pg.wait_for_function("() => document.querySelector('#resultCard').innerText.includes('AI 연결 실패')", timeout=5000)
    r = wait_result(pg)
    ck('AI 실패 시 오프라인 답변 유지 + 실패 안내', 'AI 연결 실패' in r['text'] and '주차' in r['text'], r['text'][:200])
    ck('실패 기록 ok=false', pg.evaluate("window.__aiLog")[-1]['ok'] is False)
    pg.unroute('**/chat/completions')
    IGNORE['on'] = False

    seen_gm = []

    def gm_ok(route):
        req = route.request
        seen_gm.append({'url': req.url, 'key': req.headers.get('x-goog-api-key', ''), 'body': json.loads(req.post_data or '{}')})
        route.fulfill(status=200, content_type='application/json',
                      body=json.dumps({'candidates': [{'content': {'parts': [{'text': '제미니 답변입니다. 따뜻한 국물 추천해요.'}]}}]}))

    pg.route('**/*generateContent*', gm_ok)
    pg.select_option('#aiProvider', 'gemini')
    pg.fill('#aiKey', 'gem-test-key')
    pg.fill('#aiModel', '')
    pg.fill('#aiUrl', '')
    pg.click('[data-testid="ai-save"]')
    pg.evaluate("window.__whisper.reset()")
    q_gm = '오늘 저녁 뭐 먹지?'
    pg.fill('[data-testid="direct-input"]', q_gm)
    pg.click('[data-testid="direct-judge"]')
    pg.wait_for_function("() => document.querySelector('#resultCard').innerText.includes('제미니 답변입니다')", timeout=5000)
    ck('Gemini 요청 URL에 기본 모델 gemini-2.0-flash', len(seen_gm) == 1 and 'gemini-2.0-flash' in seen_gm[0]['url'] and 'generateContent' in seen_gm[0]['url'], seen_gm[:1])
    ck('Gemini 키는 x-goog-api-key 헤더로', seen_gm and seen_gm[0]['key'] == 'gem-test-key')
    ck('Gemini 질문 전달', seen_gm and seen_gm[0]['body']['contents'][0]['parts'][0]['text'] == q_gm)
    r = wait_result(pg)
    ck('Gemini 응답 표시 · Gemini 라벨', '제미니 답변입니다' in r['text'] and 'Gemini' in r['text'], r['text'][:200])
    pg.unroute('**/*generateContent*')

    pg.click('[data-testid="ai-clear"]')
    cfg2 = pg.evaluate("JSON.parse(localStorage.getItem('whisper-coach-ai-v1')||'null')")
    ck('키 지우기 → provider off 저장', cfg2 and cfg2['provider'] == 'off' and cfg2['key'] == '', cfg2)
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '주차 요금 알려 줘')
    pg.click('[data-testid="direct-judge"]')
    wait_result(pg)
    time.sleep(0.4)
    ck('연결 끄면 AI 호출 0건', len(pg.evaluate("window.__aiLog")) == 0, pg.evaluate("window.__aiLog"))

    print('\n[16] 🎧 듀얼 이어폰 L/R — 채널 분리 테스트 · 자동 언어 양방향 통역')
    pg.evaluate("document.querySelector('#aiPanel').open = false")
    pg.click('[data-testid="mode-interp"]')
    ck('듀얼 패널 표시', pg.evaluate("document.querySelector('#dualPanel').hidden") is False)
    pg.evaluate("window.__lrPings.length = 0")
    pg.click('[data-testid="lr-test"]')
    time.sleep(0.15)
    pings = pg.evaluate("window.__lrPings")
    ck('L/R 채널 분리 테스트 실행: L(-1, 660Hz) → R(+1, 880Hz)', len(pings) >= 1 and pings[-1]['pans'] == [-1, 1] and pings[-1]['freqs'] == [660, 880], pings)
    ck('StereoPanner 사용 가능(AudioContext 생성)', pings and pings[-1].get('panner') is True and pg.evaluate("!!window.__whisper.state.audioCtx"))
    ck('좌우 채널 시각 표시(L/R 박스)', pg.locator('#earL').count() == 1 and pg.locator('#earR').count() == 1)
    note = pg.inner_text('.dualnote')
    ck('비프음 구분·네이티브 L/R 분리 솔직 안내', '비프음' in note and '네이티브 앱' in note and 'L/R' in note, note[:140])
    ck('듀얼 꺼짐(단방향) 상태 확인용 체크박스', pg.is_checked('#dualOn'))
    pg.fill('[data-testid="direct-input"]', '')
    shot(pg, '06-듀얼이어폰-LR-패널.png', '#dualPanel')
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-dual"]')
    pg.wait_for_function("() => document.querySelectorAll('#timeline li').length >= 7", timeout=20000)
    time.sleep(0.2)
    lg = pg.evaluate("window.__whisperLog")
    ck('양방향 시뮬레이션 7발화 모두 귓속말 발화', len(lg) == 7, len(lg))
    def has(i, ear, lang, *keys):
        return i < len(lg) and lg[i].get('ear') == ear and lg[i].get('lang') == lang and all(k in lg[i]['text'] for k in keys)
    ck('① 한국어 → R 상대 귀 영어 (restroom·check)', has(0, 'R', 'en-US', 'restroom', 'check'), lg[0] if lg else None)
    ck('② 일본어 자동 감지 → L 내 귀 한국어 (얼마예요)', has(1, 'L', 'ko-KR', '얼마'), lg[1] if lg else None)
    ck('③ 자동 기억된 일본어로 → R 상대 귀 (水をください)', has(2, 'R', 'ja-JP', '水'), lg[2] if lg else None)
    ck('④ 중국어 자동 감지 → L 내 귀 한국어 (얼마예요)', has(3, 'L', 'ko-KR', '얼마'), lg[3] if lg else None)
    ck('⑤ 자동 기억된 중국어로 → R 상대 귀 (谢谢)', has(4, 'R', 'zh-CN', '谢谢'), lg[4] if lg else None)
    ck('⑥ 영어 자동 감지 → L 내 귀 한국어 (보증금)', has(5, 'L', 'ko-KR', '보증금'), lg[5] if lg else None)
    ck('⑦ 자동 기억이 영어로 돌아와 → R 상대 귀 (restroom)', has(6, 'R', 'en-US', 'restroom'), lg[6] if lg else None)
    ck('마지막 자동 기억 상대 언어 = 영어', pg.evaluate("window.__whisper.state.dual.autoTargetLang") == 'en')
    ck('언어 선택은 자동 그대로(수동 변경 없음)', pg.input_value('#dualLang') == 'auto')
    ck('화면 R 상자에 마지막 영어 문장', 'restroom' in pg.inner_text('#outR'), pg.inner_text('#outR'))
    ck('화면 L 상자에 마지막 한국어 뜻', ('보증금' in pg.inner_text('#outL') or '실례합니다' in pg.inner_text('#outL')), pg.inner_text('#outL'))
    ck('타임라인 7건 누적', pg.evaluate("document.querySelectorAll('#timeline li').length") == 7)
    pg.fill('[data-testid="direct-input"]', '')
    shot(pg, '07-듀얼이어폰-LR-양방향.png')

    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '朝食は含まれていますか？')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    ck('일본어 직접 입력 → 자동 감지 나(한국어) 조식', '나(한국어)' in r['text'] and '조식' in r['text'], r['text'][:200])
    ck('일본어 자동 기억 → auto-mem 日本語', pg.evaluate("window.__whisper.state.dual.autoTargetLang") == 'ja' and '日本語' in pg.inner_text('#earRLang'), pg.inner_text('#autoMem'))
    pg.fill('[data-testid="direct-input"]', '물 주세요')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    ck('한국어 직접 입력 → 자동 기억 일본어로 상대(水をください)', '상대(일본어)' in r['text'] and '水をください' in r['text'], r['text'][:200])
    pg.fill('[data-testid="direct-input"]', '车站在哪里')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    ck('중국어 직접 입력 → 자동 감지 나(한국어) 역', '나(한국어)' in r['text'] and '역' in r['text'], r['text'][:200])
    ck('중국어 자동 기억', pg.evaluate("window.__whisper.state.dual.autoTargetLang") == 'zh')
    pg.fill('[data-testid="direct-input"]', '물 주세요')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    ck('한국어 → 자동 기억 중국어로 상대(请给我水)', '상대(중국어)' in r['text'] and '请给我水' in r['text'], r['text'][:200])
    sc = pg.evaluate("""() => ({ ja: window.__whisper.detectLangScript('すみません'), zh: window.__whisper.detectLangScript('多少钱'), en: window.__whisper.detectLangScript('Hello there'), ko: window.__whisper.detectLangScript('안녕하세요') })""")
    ck('스크립트 자동 감지 ko/en/ja/zh', sc == {'ja': 'ja', 'zh': 'zh', 'en': 'en', 'ko': 'ko'}, sc)
    pg.click('[data-testid="dual-on"]')
    ck('듀얼 끄면 단방향(en-US 인식)으로 복귀', pg.evaluate("window.__whisper.state.dual.on") is False and pg.inner_text('#langBadge') == 'en-US', pg.inner_text('#langBadge'))
    pg.click('[data-testid="dual-on"]')
    ck('듀얼 다시 켜면 자동(ko-KR)으로 복귀', pg.evaluate("window.__whisper.state.dual.on") is True and pg.inner_text('#langBadge') == 'ko-KR', pg.inner_text('#langBadge'))
    o = body_no_overflow(pg)
    ck('듀얼 패널 포함 390×844 가로 넘침 0', o['over'] <= 0 and not o['bad'], o)

    print('\n[17] 📢/🎧 출력 자동 전환 — 블루투스 미연결(폰 스피커) · 수동 전환 · 에코 방지')
    ck('헤드리스(이어폰 없음) → 배지 📢 폰 스피커 출력 중', '폰 스피커 출력 중' in pg.inner_text('#outBadge'), pg.inner_text('#outBadge'))
    ck('스피커 모드 body 클래스', pg.evaluate("document.body.classList.contains('speaker-mode')") is True)
    pg.click('[data-testid="mode-interp"]')
    pg.evaluate("window.__whisper.state.dual.autoTargetLang = 'en'; window.__whisper.updateOutputUI();")   # 앞 시험의 자동 기억(중국어) 초기화
    ck('스피커 모드: 듀얼 패널에 나 ↔ 상대 표시', pg.is_visible('#dualSwap') and '나 ↔ 상대' in pg.inner_text('#dualSwap'), pg.inner_text('#dualSwap'))
    ck('스피커 모드: L/R 대신 나·상대 표시', pg.inner_text('#ebL') == '나' and pg.inner_text('#ebR') == '상대' and pg.inner_text('#earLName') == '나' and pg.inner_text('#earRName') == '상대')
    ck('스피커 모드 힌트 안내', '폰 스피커 출력 중' in pg.inner_text('#dualHint'))
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '물 주세요')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    ck('스피커 모드 양방향: 한국어 → 상대(영어) 폰 스피커 출력', '상대(영어)' in r['text'] and 'Water, please' in r['text'] and '→ 상대 · English' in r['text'], r['text'][:200])
    lg = pg.evaluate("window.__whisperLog")
    ck('스피커 TTS 로그: out=speaker · ear=R · lang=en-US', lg and lg[-1].get('out') == 'speaker' and lg[-1].get('ear') == 'R' and lg[-1].get('lang') == 'en-US', lg[-1] if lg else None)
    ck('결과 카드 귀 표시 👤 상대에게', '상대에게' in r['text'], r['text'][:120])
    pg.fill('[data-testid="direct-input"]', 'Excuse me, how much is the deposit?')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    ck('스피커 모드 양방향: 영어 → 나(한국어) 폰 스피커 출력', '나(한국어)' in r['text'] and '보증금' in r['text'] and '→ 나 · 한국어' in r['text'], r['text'][:200])
    lg = pg.evaluate("window.__whisperLog")
    ck('스피커 TTS 로그: out=speaker · ear=L · ko-KR', lg and lg[-1].get('out') == 'speaker' and lg[-1].get('ear') == 'L' and lg[-1].get('lang') == 'ko-KR', lg[-1] if lg else None)
    pg.evaluate("window.__lrPings.length = 0")
    pg.click('[data-testid="lr-test"]')
    lg = pg.evaluate("window.__whisperLog")
    ck('스피커 모드 L/R 테스트 버튼 → 비프음 + 폰 스피커 TTS 안내', len(pg.evaluate("window.__lrPings")) >= 1 and lg and lg[-1].get('out') == 'speaker' and '폰 스피커 테스트' in lg[-1]['text'], lg[-1] if lg else None)
    pg.click('[data-testid="mode-shield"]')
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '안전계좌로 이체하세요')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    lg = pg.evaluate("window.__whisperLog")
    ck('사기 방패 모드도 폰 스피커 출력 (막히지 않음)', r['level'] == 'danger' and lg and lg[-1].get('out') == 'speaker', lg[-1] if lg else None)
    ck('사기 방패 카드 정상 + 출력 배지는 폰 스피커 유지', r['level'] == 'danger' and '폰 스피커 출력 중' in pg.inner_text('#outBadge'))
    pg.click('[data-testid="mode-bargain"]')
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '미션오일 다 나가서 오늘만 65만 원')
    pg.click('[data-testid="direct-judge"]')
    wait_result(pg)
    lg = pg.evaluate("window.__whisperLog")
    ck('흥정 코치 모드도 폰 스피커 출력', lg and lg[-1].get('out') == 'speaker')
    pg.click('[data-testid="mode-assistant"]')
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '지금 몇 시야?')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    lg = pg.evaluate("window.__whisperLog")
    ck('자유 AI 비서 모드도 폰 스피커 출력', lg and lg[-1].get('out') == 'speaker' and ('오전' in r['text'] or '오후' in r['text']), lg[-1] if lg else None)

    pg.evaluate("window.__whisper.reset(); window.__whisper.state.ttsUntil = 0; window.__echoSkips.length = 0;")
    pg.evaluate("window.__whisper.speakWhisper('지금 귓속말로 읽는 중입니다. 잠시만 기다려 주세요.', 'guard-test', {force:true, ear:'speaker'})")
    ck('TTS 재생 직후 에코 가드 활성', pg.evaluate("window.__whisper.guardActive()") is True)
    acc = pg.evaluate("window.__whisper.acceptRecText('지금 귓속말로 읽는 중입니다')")
    ck('가드 중 마이크 인식 결과 무시', acc is False and len(pg.evaluate("window.__echoSkips")) >= 1, pg.evaluate("window.__echoSkips"))
    ck('가드 중 상태 안내 문구', '인식을 쉬어요' in pg.inner_text('[data-testid="mic-status"]'), pg.inner_text('[data-testid="mic-status"]'))
    pg.evaluate("window.__whisper.state.ttsUntil = 0")
    ck('TTS 끝나고 +500ms 지나면 다시 인식', pg.evaluate("window.__whisper.guardActive()") is False and pg.evaluate("window.__whisper.acceptRecText('오늘 날씨 좋네요')") is True)

    pg.click('[data-testid="mode-interp"]')
    pg.evaluate("window.__whisper.reset()")
    pg.click('#outToggle')
    ck('수동 전환 1: 🎧 이어폰 연결됨 배지', '이어폰 연결됨' in pg.inner_text('#outBadge') and '이어폰 강제' in pg.inner_text('#outMode'), pg.inner_text('#outBadge'))
    ck('이어폰 모드: L/R 표시 복귀 · 나↔상대 숨김', pg.inner_text('#ebL') == 'L' and pg.inner_text('#ebR') == 'R' and pg.evaluate("document.querySelector('#dualSwap').hidden") is True)
    pg.fill('[data-testid="direct-input"]', '물 주세요')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    lg = pg.evaluate("window.__whisperLog")
    ck('이어폰 모드: R 상대 귀(영어) 출력 · out=earbud', 'R 상대 귀(영어)' in r['text'] and '→ R 상대 귀 · English' in r['text'] and lg and lg[-1].get('out') == 'earbud', (r['text'][:140], lg[-1] if lg else None))
    pg.click('#outToggle')
    ck('수동 전환 2: 📢 폰 스피커 출력 중 배지', '폰 스피커 출력 중' in pg.inner_text('#outBadge') and '스피커 강제' in pg.inner_text('#outMode'))
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '물 주세요')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    lg = pg.evaluate("window.__whisperLog")
    ck('스피커 강제: 상대(영어) · out=speaker · 나↔상대 표시', '상대(영어)' in r['text'] and lg and lg[-1].get('out') == 'speaker' and pg.is_visible('#dualSwap'))
    pg.click('#outToggle')
    ck('수동 전환 3: 자동 복귀', pg.inner_text('#outMode') == '자동' and '폰 스피커 출력 중' in pg.inner_text('#outBadge'))

    print('\n[19] 📝 회의 경청 — 받아쓰기 · 구조화 요약 · 추천 답변 · 무음/귓속말')
    ck('5번째 탭 📝 회의 경청 존재', pg.locator('[data-testid="mode-meeting"]').count() == 1)
    ck('📮 우체국 탭 존재', pg.locator('[data-testid="mode-postal"]').count() == 1)
    pg.click('[data-testid="mode-meeting"]')
    ck('회의 경청 탭 → body mode=meeting', pg.evaluate("document.body.getAttribute('data-mode')") == 'meeting')
    ck('회의 패널 표시 · 힌트', pg.evaluate("document.querySelector('#meetPanel').hidden") is False and '회의 경청' in pg.inner_text('#modeHint'))
    ck('경청 모드 기본값 = 무음(토글 OFF · “켜기”)', pg.get_attribute('[data-testid="meet-whisper"]', 'aria-pressed') == 'false' and '켜기' in pg.inner_text('[data-testid="meet-whisper"]'), pg.inner_text('[data-testid="meet-whisper"]'))
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-meeting"]')
    pg.wait_for_function("() => document.querySelector('#meetAnswer').hidden === false && document.querySelector('#meetSummary').innerText.includes('초안 정리')", timeout=9000)
    time.sleep(0.2)
    sumtxt = pg.inner_text('#meetSummary')
    ck('요약: 핵심 안건 — 1회배달·시범 구역·민원 대응', all(k in sumtxt for k in ['핵심 안건', '1회배달', '시범 구역', '민원 대응']), sumtxt[:200])
    ck('요약: 할 일 — 초안 정리 · 담당 미정 · 기한 금요일', '초안 정리' in sumtxt and '담당 미정' in sumtxt and '기한 금요일' in sumtxt, sumtxt[:500])
    ck('요약: 질문·쟁점 — 민원 대응 질문', '질문·쟁점' in sumtxt and '어떻게 대응할까요' in sumtxt, sumtxt[:500])
    ck('요약: 결정·합의 그룹 존재', '결정·합의' in sumtxt)
    ans = pg.inner_text('[data-testid="meet-answer"]')
    ck('추천 답변 카드: 민원 대응 체크 포인트', '민원 대응' in ans and '안내문' in ans and '담당' in ans, ans[:240])
    ck('무음 모드: 회의 중 귓속말 0건', len(pg.evaluate("window.__whisperLog")) == 0, pg.evaluate("window.__whisperLog"))
    ck('답변 카드에 무음 표시', '무음' in ans, ans[-120:])
    ck('회의 타임라인 1건 시간순 기록', pg.evaluate("document.querySelectorAll('#meetLog li').length") == 1 and '1회배달' in pg.inner_text('#meetLog'))
    ck('회의 모드에선 일반 결과 카드 숨김', pg.evaluate("document.querySelector('#resultCard').hidden") is True)
    pg.fill('[data-testid="direct-input"]', '')
    shot(pg, '08-회의경청-요약.png', '#meetPanel')

    # 응답 모드는 발화 즉시 TTS 송출 — 경청 모드(무음)와 분리 확인
    pg.click('[data-testid="mode-shield"]')
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '안전계좌로 이체하세요')
    pg.click('[data-testid="direct-judge"]')
    wait_result(pg)
    lg = pg.evaluate("window.__whisperLog")
    ck('응답 모드(사기 방패): 발화 즉시 TTS 송출', len(lg) == 1 and '안전계좌' in lg[-1]['text'], lg)
    pg.click('[data-testid="mode-meeting"]')
    ck('경청 모드 돌아와도 여전히 무음 기본', pg.get_attribute('[data-testid="meet-whisper"]', 'aria-pressed') == 'false')

    pg.click('[data-testid="meet-whisper"]')
    ck('귓속말 토글 ON 표시(“끄기”)', pg.get_attribute('[data-testid="meet-whisper"]', 'aria-pressed') == 'true' and '끄기' in pg.inner_text('[data-testid="meet-whisper"]'), pg.inner_text('[data-testid="meet-whisper"]'))
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '예산은 얼마나 필요할까요?')
    pg.click('[data-testid="direct-judge"]')
    pg.wait_for_function("() => document.querySelector('#meetAnswer').innerText.includes('예산')", timeout=5000)
    ans = pg.inner_text('[data-testid="meet-answer"]')
    ck('예산 질문 → 추천 답변(항목별·추경)', '예산' in ans and '추경' in ans, ans[:240])
    lg = pg.evaluate("window.__whisperLog")
    ck('귓속말 ON: 폰 스피커로 추천 답변 발화(out=speaker)', len(lg) == 1 and '예산' in lg[-1]['text'] and lg[-1].get('out') == 'speaker', lg)
    ck('귓속말 보냄 표시', '귓속말 보냄' in ans, ans[-160:])
    pg.click('#outToggle')   # 자동 → 이어폰 강제
    lg0 = len(pg.evaluate("window.__whisperLog"))
    pg.fill('[data-testid="direct-input"]', '4일 보관 규정이 맞나요?')
    pg.click('[data-testid="direct-judge"]')
    pg.wait_for_function("() => { const t=document.querySelector('#meetAnswer').innerText; return t.includes('규정') && t.includes('보관'); }", timeout=5000)
    lg = pg.evaluate("window.__whisperLog")
    ck('이어폰 모드 회의 귓속말: out=earbud · ear=L', len(lg) == lg0 + 1 and lg[-1].get('out') == 'earbud' and lg[-1].get('ear') == 'L', lg[-1] if lg else None)
    ck('보관·규정 질문 → 규정 확인·보관 체크 포인트', '규정' in pg.inner_text('[data-testid="meet-answer"]') and '보관' in pg.inner_text('[data-testid="meet-answer"]'))
    pg.click('#outToggle')   # 이어폰 → 스피커
    pg.click('#outToggle')   # 스피커 → 자동
    pg.fill('[data-testid="direct-input"]', '김 주무관이 화요일까지 안내문 준비해 주세요')
    pg.click('[data-testid="direct-judge"]')
    pg.wait_for_function("() => document.querySelector('#meetSummary').innerText.includes('안내문 준비')", timeout=5000)
    sumtxt = pg.inner_text('#meetSummary')
    ck('할 일 분류: 안내문 준비 · 담당 주무관 · 기한 화요일', '안내문 준비' in sumtxt and '화요일' in sumtxt and '주무관' in sumtxt, sumtxt[:600])
    pg.fill('[data-testid="direct-input"]', '그럼 시범 구역은 두 곳으로 확정합시다')
    pg.click('[data-testid="direct-judge"]')
    pg.wait_for_function("() => document.querySelector('#meetSummary').innerText.includes('확정합시다')", timeout=5000)
    dec = pg.inner_text('[data-group="decision"]')
    ck('결정·합의 분류: 확정합시다', '확정합시다' in dec, dec[:160])
    pg.fill('[data-testid="direct-input"]', '네 알겠습니다')
    pg.click('[data-testid="direct-judge"]')
    pg.wait_for_function("() => document.querySelector('#meetLog').innerText.includes('알겠습니다')", timeout=5000)
    ck('발화 타임라인 시간순 누적 (6건)', pg.evaluate("document.querySelectorAll('#meetLog li').length") == 6, pg.evaluate("document.querySelectorAll('#meetLog li').length"))
    ck('최신 발화가 맨 위(역시간 표시)', '알겠습니다' in pg.inner_text('#meetLog li:first-child'))
    pg.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:function(t){ window.__copied=t; return Promise.resolve(); }},configurable:true});")
    pg.click('#meetCopy')
    time.sleep(0.15)
    copied = pg.evaluate("window.__copied || ''")
    ck('회의 요약 복사: 핵심 안건·결정·할 일·질문·추천답변·타임라인', all(k in copied for k in ['회의록', '핵심 안건', '결정·합의', '할 일', '초안 정리', '금요일', '질문·쟁점', '추천 답변', '발화 타임라인']), copied[:240])
    with pg.expect_download() as dl:
        pg.click('#meetSave')
    d = dl.value
    ck('회의록 저장 파일명 회의록_*.txt', d.suggested_filename.startswith('회의록_') and d.suggested_filename.endswith('.txt'), d.suggested_filename)
    mpath = os.path.join(SHOT, '회의록_저장본.txt')
    d.save_as(mpath)
    mtxt = open(mpath, encoding='utf-8').read()
    ck('회의록 파일 내용: 요약·할 일·질문·타임라인', all(k in mtxt for k in ['회의록', '초안 정리', '기한: 금요일', '추천 답변', '발화 타임라인']), mtxt[:160])
    ck('회의록에 직원 실명 없음', ('정석호' not in mtxt) and ('홍인기' not in mtxt) and ('하승운' not in mtxt))

    print('\n[20] 📮 우체국 집배 현장 요금 안내')
    pg.click('[data-testid="mode-postal"]')
    ck('우체국 탭 → body mode=postal · 힌트', pg.evaluate("document.body.getAttribute('data-mode')") == 'postal' and '우체국' in pg.inner_text('#modeHint'))
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-postal"]')
    r = wait_result(pg)
    ck('고객 요금 질문 → postal info', r['level'] == 'info' and r['mode'] == 'postal', (r['level'], r['mode']))
    ck('등기 vs 준등기: 1,800원 · 2,900원 · 2,400원 · 우편수취함', all(k in r['text'] for k in ['1,800원', '2,900원', '2,400원', '우편수취함']), r['text'][:300])
    ck('방문접수 소포 5kg 5,000원', '방문접수' in r['text'] and '5kg' in r['text'] and '5,000원' in r['text'], r['text'][:300])
    lg = pg.evaluate("window.__whisperLog")
    ck('요금 안내 스피커 발화 1건', len(lg) == 1 and '원' in lg[-1]['text'] and lg[-1].get('out') == 'speaker', lg)
    shot(pg, '10-우체국-요금안내.png')
    pg.fill('[data-testid="direct-input"]', '')

    def ask_postal(q):
        pg.fill('[data-testid="direct-input"]', q)
        pg.click('[data-testid="direct-judge"]')
        return wait_result(pg)['text']

    pt = ask_postal('일반우편 25g 얼마예요?')
    ck('일반우편 규격: 470원·500원·520원 · 규격외 590원(+120원/50g)', all(k in pt for k in ['470원', '500원', '520원', '590원', '120원']), pt[:240])
    pt = ask_postal('등기 25g 얼마예요?')
    ck('일반등기: 통상 + 2,400원 → 2,900원', '2,400원' in pt and '2,900원' in pt, pt[:200])
    pt = ask_postal('준등기 얼마예요?')
    ck('준등기 1,800원 · 우편수취함', '1,800원' in pt and '우편수취함' in pt, pt[:200])
    pt = ask_postal('익일특급 얼마예요?')
    ck('익일특급 등기 +1,000원 → 3,900원 · 당일특급 +5,000원', all(k in pt for k in ['1,000원', '3,900원', '5,000원']), pt[:200])
    pt = ask_postal('내용증명 얼마예요?')
    ck('내용증명 1,300원 · 추가 650원 · 25g 4,200원', all(k in pt for k in ['1,300원', '650원', '4,200원']), pt[:200])
    pt = ask_postal('등기소포 10키로 얼마예요?')
    ck('창구 등기소포 10kg 6,000원', '10kg' in pt and '6,000원' in pt, pt[:220])
    pt = ask_postal('등기소포 30키로 제주로 보내면 얼마예요?')
    ck('등기소포 30kg 13,000원 · 제주 익일 +2,500원', '13,000원' in pt and '2,500원' in pt, pt[:240])
    pt = ask_postal('일반소포 3키로 얼마예요?')
    ck('창구 일반소포(D+3) 3kg 2,700원 · 분실 배상 불가', '2,700원' in pt and '분실 배상' in pt, pt[:240])
    pt = ask_postal('방문접수 소포 10키로 얼마예요?')
    ck('방문접수 소포 10kg 8,000원 · 감액 500원 · 착불 +500원', all(k in pt for k in ['8,000원', '500원', '착불']), pt[:240])
    pt = ask_postal('방문접수 소포 20키로 얼마예요?')
    ck('방문접수 소포 20kg 10,000원', '10,000원' in pt, pt[:200])
    pt = ask_postal('부재중 등기 어떻게 되나요?')
    ck('부재중 등기: 보관 → 수령·재배달 → 기한 경과 반송', all(k in pt for k in ['보관', '재배달', '반송']), pt[:240])
    pg.click('[data-testid="mode-assistant"]')
    pg.evaluate("window.__whisper.reset()")
    r = wait_result(pg) if False else None
    pg.fill('[data-testid="direct-input"]', '등기 얼마예요?')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    ck('자유 AI 비서 모드에서도 우체국 요금 자동 응답', r['mode'] == 'postal' and '2,900원' in r['text'], r['text'][:200])

    print('\n[21] 📮 주요 민원 현장 응대')
    pg.click('[data-testid="mode-postal"]')
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-complaint"]')
    r = wait_result(pg)
    ck('민원 시나리오 → 민원 응대 카드', '민원 응대' in r['text'] and '부재중 투함 요청' in r['text'], r['text'][:200])
    ck('일반등기 대면 배달 원칙 · 임의 투함 규정 위반', '대면 배달' in r['text'] and '규정 위반' in r['text'], r['text'][:300])
    ck('선택등기(2회 시도 후 투함) · 명시적 요청 증빙 안내', '선택등기' in r['text'] and ('문자' in r['text'] and '녹음' in r['text']), r['text'][:300])
    ck('도착안내서 · 4일 보관 · 재배달 안내', all(k in r['text'] for k in ['도착안내서', '4일 보관', '재배달']), r['text'][:300])
    lg = pg.evaluate("window.__whisperLog")
    ck('민원 응대도 귓속말/스피커 발화', len(lg) == 1 and '대면 배달' in lg[-1]['text'], lg)
    ct1 = ask_postal('수취인이 거주자로 되어 있는데 등기 어떻게 배달해요?')
    ck('거주자 수취인: 실거주자 대면 확인 · PDA 실명·서명', '실거주자' in ct1 and 'PDA' in ct1 and '실명' in ct1 and '서명' in ct1, ct1[:260])
    ck('거절 → 수취거부 · 빈집 → 수취인 불명 반송', '수취거부' in ct1 and '수취인 불명' in ct1 and '반송' in ct1, ct1[:300])
    ct2 = ask_postal('고객이 내 번호 어떻게 알고 전화했냐고 항의해요')
    ck('전화번호 항의: 겉면 번호 수령 확인만 · 내용 누설 금지', '수령 확인' in ct2 and ('누설' in ct2 or '절대 말하지') and '발송인' in ct2, ct2[:260])
    ck('정식 민원 접수 · 고객센터 안내', '민원 접수' in ct2 and '1588-1300' in ct2, ct2[:300])
    ct3 = ask_postal('등기 분실됐는데 손해배상 받을 수 있나요?')
    ck('손해배상: 일반우편·일반소포 불가 · 등기·등기소포 한도 내 배상', '일반우편' in ct3 and '일반소포' in ct3 and '배상' in ct3 and '한도' in ct3, ct3[:300])
    ck('영수증·파손 사진 지참 · 창구 또는 1588-1300', '영수증' in ct3 and '사진' in ct3 and '1588-1300' in ct3, ct3[:320])
    ct4 = ask_postal('보관 기간 지나서 반송됐어요')
    ck('보관 기간 경과 → 발송인 반송 · 주거이전 전송(3개월)', '반송' in ct4 and '주거이전' in ct4 and '3개월' in ct4, ct4[:260])
    ct5 = ask_postal('이사 갔는데 우편물이 계속 옛 집으로 와요')
    ck('주소 이전 미전달 → 주거이전 우편물 전송 서비스 안내', '주거이전' in ct5 and '인터넷우체국' in ct5, ct5[:260])
    shot(pg, '11-우체국-민원응대.png')
    ck('응대 안내에 직원 실명 없음', all(nm not in pg.inner_text('#resultCard') for nm in ['정석호', '홍인기', '하승운']))

    print('\n[22] 📊 일일보고서 — 미리보기 · 복사 · 저장(.txt)')
    pg.click('[data-testid="daily-btn"]')
    ck('일일보고서 패널 열림', pg.evaluate("document.querySelector('#dailyPanel').hidden") is False)
    today = pg.evaluate("window.__whisper.todayStr()")
    txt = pg.inner_text('[data-testid="daily-text"]')
    ck('제목·오늘 날짜(YYYY-MM-DD)', ('일일보고서 — ' + today) in txt and today in txt, txt[:120])
    ck('오늘의 활동 집계', ('오늘의 활동' in txt) and ('회의 경청' in txt) and ('사기 방패' in txt) and ('우체국 요금' in txt) and ('통역' in txt), txt[:300])
    ck('회의 요약 포함: 핵심 안건·할 일·질문·추천 답변', all(k in txt for k in ['회의 요약', '핵심 안건', '초안 정리', '금요일', '질문·쟁점', '추천 답변']), txt[:500])
    ck('주요 코칭·통역 내역: 사기 경고·통역·우체국', ('주요 코칭·통역 내역' in txt) and ('위험' in txt) and ('우체국 요금' in txt) and (('상대(영어)' in txt) or ('R 상대 귀' in txt)), txt[:600])
    ck('오늘의 할 일 체크리스트', '오늘의 할 일 체크리스트' in txt and '- [ ] 초안 정리' in txt, txt[-260:])
    hcnt = pg.evaluate("(() => { const a=JSON.parse(localStorage.getItem('whisper-coach-history-'+window.__whisper.todayStr())||'[]'); return a.length; })()")
    ck('localStorage에 오늘 날짜 키로 자동 보관', hcnt > 8, hcnt)
    pg.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:function(t){ window.__copied=t; return Promise.resolve(); }},configurable:true});")
    pg.click('#dailyCopy')
    time.sleep(0.15)
    rep_now = pg.evaluate("window.__whisper.buildDailyReport()")
    ck('일일보고서 복사 = 미리보기 내용', pg.evaluate("window.__copied || ''") == rep_now and '일일보고서 — ' + today in rep_now, len(pg.evaluate("window.__copied || ''")))
    with pg.expect_download() as dl2:
        pg.click('#dailySave')
    d2 = dl2.value
    ck('파일명 일일보고서_YYYY-MM-DD.txt', d2.suggested_filename == '일일보고서_' + today + '.txt', d2.suggested_filename)
    dpath = os.path.join(SHOT, '일일보고서_저장본.txt')
    d2.save_as(dpath)
    dtxt = open(dpath, encoding='utf-8').read()
    ck('일일보고서 파일 내용: 활동·회의·코칭·할 일', all(k in dtxt for k in ['일일보고서 — ' + today, '회의 요약', '초안 정리', '주요 코칭·통역 내역', '오늘의 할 일 체크리스트']), dtxt[:200])
    shot(pg, '09-일일보고서.png', '#dailyPanel')

    print('\n[23] 새로고침 후 오늘 기록 유지 (localStorage)')
    pg.reload(wait_until='domcontentloaded')
    pg.wait_for_selector('#dailyBtn')
    time.sleep(0.5)
    ck('새로고침 후 오늘 기록(state.history) 유지', pg.evaluate("window.__whisper.state.history.length") == hcnt, pg.evaluate("window.__whisper.state.history.length"))
    ck('새로고침 후 귓속말 타임라인 복원', pg.evaluate("document.querySelectorAll('#timeline li').length") > 0, pg.evaluate("document.querySelectorAll('#timeline li').length"))
    pg.click('[data-testid="daily-btn"]')
    txt2 = pg.inner_text('[data-testid="daily-text"]')
    ck('새로고침 후 일일보고서 동일 유지', ('일일보고서 — ' + today) in txt2 and '초안 정리' in txt2 and '주요 코칭·통역 내역' in txt2 and '위험' in txt2, txt2[:260])
    pg.click('[data-testid="mode-meeting"]')
    s2 = pg.inner_text('#meetSummary')
    ck('새로고침 후 회의 요약(안건·할 일) 복원', '초안 정리' in s2 and '1회배달' in s2 and '안내문 준비' in s2, s2[:300])
    ck('새로고침 후 회의 타임라인 복원', pg.evaluate("document.querySelectorAll('#meetLog li').length") >= 5, pg.evaluate("document.querySelectorAll('#meetLog li').length"))
    pg.evaluate("window.__whisper.reset()")
    pg.click('#meetClear')
    ck('회의 기록 비우기 → 요약·타임라인·답변 비움', '아직 없어요' in pg.inner_text('#meetSummary') and pg.inner_text('#meetCount') == '(0건)' and pg.evaluate("document.querySelector('#meetAnswer').hidden") is True)
    ck('비운 뒤 localStorage 회의 기록도 비움', pg.evaluate("JSON.parse(localStorage.getItem('whisper-coach-meeting-'+window.__whisper.todayStr())||'{}').transcript.length") == 0)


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
    print('\n[18] 🎧 블루투스 자동 감지 (enumerateDevices · devicechange 모의 장치)')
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
    pg.evaluate("window.__mockDevs.push({kind:'audiooutput', deviceId:'bt1', label:'Galaxy Buds3 Pro (Bluetooth)', groupId:''}); window.__fireDeviceChange();")
    pg.wait_for_function("() => document.querySelector('#outBadge').textContent.includes('이어폰 연결됨')", timeout=3000)
    ck('devicechange → 블루투스 감지: 🎧 이어폰 연결됨 자동 전환', '이어폰 연결됨' in pg.inner_text('#outBadge') and pg.evaluate("window.__whisper.isEarbud()") is True)
    ck('이어폰 모드 body speaker-mode 해제', pg.evaluate("document.body.classList.contains('speaker-mode')") is False)
    pg.click('[data-testid="mode-interp"]')
    ck('자동 감지 이어폰 모드: L/R 표시 · 나↔상대 숨김', pg.inner_text('#ebL') == 'L' and pg.inner_text('#ebR') == 'R' and pg.evaluate("document.querySelector('#dualSwap').hidden") is True)
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '계산서 주세요')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    lg = pg.evaluate("window.__whisperLog")
    ck('이어폰 모드 양방향: R 상대 귀(영어) · Can I get the check', 'R 상대 귀(영어)' in r['text'] and 'check' in r['text'] and lg and lg[-1].get('out') == 'earbud' and lg[-1].get('ear') == 'R', (r['text'][:140], lg[-1] if lg else None))
    pg.evaluate("window.__mockDevs = [{kind:'audiooutput', deviceId:'default', label:'Default - Phone Speaker', groupId:''}]; window.__fireDeviceChange();")
    pg.wait_for_function("() => document.querySelector('#outBadge').textContent.includes('폰 스피커 출력 중')", timeout=3000)
    ck('devicechange(이어폰 해제) → 📢 폰 스피커 출력 중 자동 전환', '폰 스피커 출력 중' in pg.inner_text('#outBadge') and pg.evaluate("window.__whisper.isEarbud()") is False)
    ck('이어폰 해제 후 나 ↔ 상대 표시 복귀', pg.is_visible('#dualSwap') and pg.inner_text('#ebR') == '상대')
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '계산서 주세요')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    lg = pg.evaluate("window.__whisperLog")
    ck('이어폰 해제 후에도 양방향 통역 폰 스피커로 계속 동작', '상대(영어)' in r['text'] and 'check' in r['text'] and lg and lg[-1].get('out') == 'speaker', (r['text'][:140], lg[-1] if lg else None))

    # 이어폰 연결 상태에서도: 응답 모드는 즉시 이어폰 TTS / 경청 모드는 기본 무음
    pg.evaluate("window.__mockDevs.push({kind:'audiooutput', deviceId:'bt1', label:'Galaxy Buds3 Pro (Bluetooth)', groupId:''}); window.__fireDeviceChange();")
    pg.wait_for_function("() => document.querySelector('#outBadge').textContent.includes('이어폰 연결됨')", timeout=3000)
    pg.click('[data-testid="mode-shield"]')
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '안전계좌로 이체하세요')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg)
    lg = pg.evaluate("window.__whisperLog")
    ck('이어폰 연결 시 응답 모드(사기 방패) 즉시 L 이어폰 TTS', len(lg) == 1 and lg[-1].get('out') == 'earbud' and lg[-1].get('ear') == 'L' and '안전계좌' in lg[-1]['text'], lg)
    pg.click('[data-testid="mode-postal"]')
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '등기 얼마예요?')
    pg.click('[data-testid="direct-judge"]')
    wait_result(pg)
    lg = pg.evaluate("window.__whisperLog")
    ck('이어폰 연결 시 응답 모드(우체국) 즉시 이어폰 TTS', len(lg) == 1 and lg[-1].get('out') == 'earbud' and '2,900원' in lg[-1]['text'], lg)
    pg.click('[data-testid="mode-meeting"]')
    ck('이어폰이 연결돼 있어도 경청 모드 기본은 무음(토글 OFF)', pg.get_attribute('[data-testid="meet-whisper"]', 'aria-pressed') == 'false' and '켜기' in pg.inner_text('[data-testid="meet-whisper"]'))
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '예산은 얼마나 필요할까요?')
    pg.click('[data-testid="direct-judge"]')
    pg.wait_for_function("() => document.querySelector('[data-testid=\"meet-answer\"]').innerText.includes('예산')", timeout=5000)
    time.sleep(0.2)
    ck('경청 모드 기본: 이어폰 연결 상태에서도 TTS 0건 · 화면 정리만', len(pg.evaluate("window.__whisperLog")) == 0 and '무음' in pg.inner_text('[data-testid="meet-answer"]'), pg.evaluate("window.__whisperLog"))
    pg.click('[data-testid="meet-whisper"]')
    ck('사용자가 켜면 경청 모드 귓속말 토글 ON', pg.get_attribute('[data-testid="meet-whisper"]', 'aria-pressed') == 'true' and '끄기' in pg.inner_text('[data-testid="meet-whisper"]'))
    pg.evaluate("window.__whisper.reset()")
    pg.fill('[data-testid="direct-input"]', '일정은 어떻게 잡을까요?')
    pg.click('[data-testid="direct-judge"]')
    pg.wait_for_function("() => document.querySelector('[data-testid=\"meet-answer\"]').innerText.includes('일정')", timeout=5000)
    lg = pg.evaluate("window.__whisperLog")
    ck('켠 뒤에는 경청 모드도 이어폰으로 조용히 귓속말(L · earbud)', len(lg) == 1 and lg[-1].get('out') == 'earbud' and lg[-1].get('ear') == 'L', lg)
    ck('BT 자동 감지 페이지 오류 0건', len(errs) == 0, errs[:2])
    ctx.close()


def live_smoke(pg, url):
    print('\n[LIVE] 접속 · 동작 스모크')
    pg.goto(url, wait_until='domcontentloaded', timeout=45000)
    pg.wait_for_selector('#testWhisperBtn', timeout=15000)
    ck('라이브 제목', '실시간 AI 귓속말 코치' in pg.title(), pg.title())
    ck('라이브 보안 배지', '외부 서버 전송 0' in pg.inner_text('.badge'))
    pg.click('[data-testid="test-whisper"]')
    ck('라이브 귓속말 테스트 TTS 훅', len(pg.evaluate("window.__whisperLog")) == 1)
    pg.click('[data-testid="sim-fraud"]')
    r = wait_result(pg, timeout=8000)
    ck('라이브 보이스피싱 시나리오 danger', r['level'] == 'danger' and r['risk'] >= 90, r['level'])
    pg.screenshot(path=os.path.join(SHOT, '04-라이브-보이스피싱-경고.png'))
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-english"]')
    r = wait_result(pg, timeout=8000)
    ck('라이브 영어 시나리오 info·보증금·조식', r['level'] == 'info' and '보증금' in r['text'] and '조식' in r['text'], r['level'])
    pg.screenshot(path=os.path.join(SHOT, '05-라이브-영어-통역.png'))
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="sim-dual"]')
    pg.wait_for_function("() => document.querySelectorAll('#timeline li').length >= 7", timeout=25000)
    lg = pg.evaluate("window.__whisperLog")
    ck('라이브 듀얼 L/R 양방향 7발화·자동 언어 전환', len(lg) == 7 and lg[2].get('lang') == 'ja-JP' and lg[4].get('lang') == 'zh-CN' and lg[6].get('lang') == 'en-US', [x.get('lang') for x in lg])
    pg.evaluate("window.__whisper.reset()")
    pg.click('[data-testid="mode-assistant"]')
    pg.click('[data-testid="sim-free"]')
    r = wait_result(pg, timeout=8000)
    ck('라이브 자유 AI 비서 오프라인 요약', r['mode'] == 'assistant' and '주차' in r['text'] and '약속' in r['text'], r['level'])
    ck('라이브 출력 배지 표시', ('폰 스피커 출력 중' in pg.inner_text('#outBadge')) or ('이어폰 연결됨' in pg.inner_text('#outBadge')), pg.inner_text('#outBadge'))
    pg.click('[data-testid="mode-meeting"]')
    pg.click('[data-testid="sim-meeting"]')
    pg.wait_for_function("() => document.querySelector('#meetSummary') && document.querySelector('#meetSummary').innerText.includes('초안 정리')", timeout=10000)
    ck('라이브 회의 경청 요약·추천답변', all(k in pg.inner_text('#meetSummary') for k in ['핵심 안건', '1회배달', '할 일', '기한 금요일', '질문·쟁점']) and '민원 대응' in pg.inner_text('[data-testid="meet-answer"]'))
    pg.click('[data-testid="mode-postal"]')
    pg.fill('[data-testid="direct-input"]', '부재중 등기 그냥 우편함에 넣어 달라고 하는데 어떡하죠?')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg, timeout=8000)
    ck('라이브 우체국 민원 응대(부재중 투함)', '민원 응대' in r['text'] and '대면 배달' in r['text'] and '선택등기' in r['text'], r['text'][:160])
    pg.fill('[data-testid="direct-input"]', '등기랑 준등기랑 얼마 차이 나요?')
    pg.click('[data-testid="direct-judge"]')
    r = wait_result(pg, timeout=8000)
    ck('라이브 우체국 요금(등기 2,900원·준등기 1,800원)', '2,900원' in r['text'] and '1,800원' in r['text'], r['text'][:160])
    pg.click('[data-testid="daily-btn"]')
    ck('라이브 일일보고서 미리보기', ('일일보고서 —' in pg.inner_text('[data-testid="daily-text"]')) and ('회의 요약' in pg.inner_text('[data-testid="daily-text"]')))
    pg.screenshot(path=os.path.join(SHOT, '12-라이브-일일보고서.png'))
    o = body_no_overflow(pg)
    ck('라이브 390×844 가로 넘침 0', o['over'] <= 0 and not o['bad'], o)


if __name__ == '__main__':
    main()
