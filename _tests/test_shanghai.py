#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 상하이 — 엔진 불변식 + 실브라우저 E2E + 관리자 성인용 게이트 + 단독본 검증.

  python3 work/gh_games/_tests/test_shanghai.py

[1] 정적: 파일 구성 · requestFullscreen 미사용 · 외부 호출 없음 · 포털 카드/등록
[2] 엔진: 144패 표준 세트 · 12스테이지 배열(겹침 0 · 받침 · 144패) ·
         역생성 보드(전 스테이지 × 여러 씨앗, 정통 144 / 가볍게 72) —
         패 구성 정확 · 구성적 해답 재생 100% · 독립 해법 교차 검증 ·
         자유패 판정 6종 · 화패 그룹 매칭 · 되돌리기/섞기 후 불변식 · 힌트 유효
[3] E2E 데스크톱(1280×720): 포털 카드 → 스테이지 선택(12) → 실제 패 클릭 짝맞추기 ·
         힌트 · 되돌리기 · 섞기 · 자유패 강조 · 배경 변경(벚꽃) · 도움말/설정 ·
         전체화면 토글(requestFullscreen 0회) · 끝까지 풀어 클리어 모달 · 최고 기록 저장 ·
         다음 스테이지 · 돌아가기 · 콘솔/페이지 오류 0
[4] E2E 모바일: 393×852 세로 · 852×393 가로 — 넘침 0 · 터치로 패 누르기 · 스크린샷
[5] 포털 관리자 · 성인용 배경 세트 게이트:
         로그인 전 비노출(일반 사용자) → 관리자 로그인 후 노출·적용(bg:1~12) →
         로그아웃 시 즉시·재접속 시 재비노출 → 기본으로 되돌리기
[6] 단독본 file:// 실행: 외부 요청 0 · 시작/클릭/클리어 · 크기·MD5
"""
import os, sys, json, re, time, hashlib, threading, http.server, functools

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

ROOT = '/workspace'
GH = os.path.join(ROOT, 'work', 'gh_games')
SH = os.path.join(GH, 'shanghai')
SHOT = os.path.join(ROOT, 'documents', '한판-상하이-확인')
STANDALONE = os.path.join(ROOT, 'documents', '한판_상하이.html')
ADMIN_PW = '@@lovediary0405'
PORT = 8876
BASE = 'http://127.0.0.1:%d' % PORT
SITE = BASE + '/gh_games'
SH_URL = SITE + '/shanghai/index.html'

FAIL = []
COUNT = [0]


def ck(name, ok, extra=''):
    COUNT[0] += 1
    if not ok:
        FAIL.append(name)
    print(('  ✓ ' if ok else '  ✗ ') + name + (('  << ' + str(extra)[:320]) if (extra and not ok) else ''), flush=True)
    return bool(ok)


def section(t):
    print('\n' + t, flush=True)


# ───────────────────────── [1] 정적 검사 ─────────────────────────
def static_tests():
    section('[1] 정적 검사 — 파일 · 규칙 · 포털 등록')
    files = ['index.html', 'layouts.js', 'engine.js', 'scenes.js', 'renderer.js', 'audio.js', 'app.js']
    for f in files:
        ck('파일 존재: shanghai/' + f, os.path.isfile(os.path.join(SH, f)))
    alljs = ''
    for f in files:
        alljs += open(os.path.join(SH, f), encoding='utf-8').read()
    ck('requestFullscreen 미사용 (전체화면 안내 금지 규칙)', 'requestFullscreen' not in alljs)
    ck('webkitRequestFullscreen 미사용', 'webkitRequestFullscreen' not in alljs)
    ext = re.findall(r'https?://[^\s"\')]+', alljs)
    ext = [u for u in ext if 'w3.org' not in u]
    ck('외부 URL·유료 API 호출 없음 (피클 크레딧 0원)', len(ext) == 0, ext[:4])
    ck('layout: 12 스테이지 테마 이름 포함', all(s in alljs for s in ['거북이', '쌍둥이 탑', '황금 피라미드', '벚꽃 정원', '용의 등뼈', '연꽃 연못', '단풍 고궁', '나비 날개', '등불 야시장', '얼음 성채', '봉황의 전당', '만월의 성']))
    idx = open(os.path.join(GH, 'index.html'), encoding='utf-8').read()
    ck('포털 index.html — 한판 상하이 카드', 'data-gz-card="shanghai"' in idx and 'href="./shanghai/index.html"' in idx)
    ck('포털 index.html — 카드 제목', '<div class="name">한판 상하이</div>' in idx)
    pa = open(os.path.join(GH, 'portal_admin.js'), encoding='utf-8').read()
    ck('portal_admin.js — GAMES 에 shanghai', "{ id: 'shanghai', name: '한판 상하이', icon: '🀄', bg: 'cbg' }" in pa)
    ck('portal_admin.js — IMG_SLOTS shanghai bg:1~12', "out.shanghai = {" in pa and "'bg:' + (i + 1)" in pa)
    ck('portal_admin.js — SETS.shanghai 성인용 12장', "shanghai: {" in pa and "portal_sets/adult/shanghai/12.webp" in pa)
    pp = open(os.path.join(GH, 'portal_presence.js'), encoding='utf-8').read()
    ck('portal_presence.js — GAMES 에 shanghai(solo)', "shanghai: { name: '한판 상하이', icon: '🀄', solo: true }" in pp)
    for i in range(1, 13):
        p = os.path.join(GH, 'portal_sets', 'adult', 'shanghai', '%d.webp' % i)
        if not os.path.isfile(p) or os.path.getsize(p) < 5000:
            ck('성인용 세트 자산 %d.webp' % i, False, p); break
    else:
        ck('성인용 세트 자산 12장 존재(기존 포털 성인 자산 재활용)', True)


# ───────────────────────── [2] 엔진 (브라우저 안에서 실행) ─────────────────────────
ENGINE_JS = r"""
() => {
  const E = SH_ENGINE, L = SHANGHAI_LAYOUTS;
  const out = { checks: [] };
  const ck = (name, ok, extra) => out.checks.push([name, !!ok, extra == null ? '' : String(extra)]);

  /* 표준 144패 세트 */
  const deck = E.fullDeck();
  const cnt = {}; deck.forEach(k => cnt[k] = (cnt[k] || 0) + 1);
  ck('덱 144패', deck.length === 144, deck.length);
  let suitOk = true;
  for (const s of ['m', 'p', 's']) for (let n = 1; n <= 9; n++) if (cnt[s + n] !== 4) suitOk = false;
  ck('만·통·삭 27종 × 4 = 108패', suitOk && ['m','p','s'].every(s => { let t = 0; for (let n=1;n<=9;n++) t += cnt[s+n]||0; return t === 36; }));
  ck('풍패 東南西北 × 4 = 16', ['wE','wS','wW','wN'].every(k => cnt[k] === 4));
  ck('삼원패 中發白 × 4 = 12', ['dR','dG','dB'].every(k => cnt[k] === 4));
  ck('화패 계절 4장(각 1) · 화초 4장(각 1)', ['fsp','fsu','fau','fwi'].every(k => cnt[k] === 1) && ['hpl','hor','hch','hba'].every(k => cnt[k] === 1));
  ck('패 종류 42가지', Object.keys(cnt).length === 42, Object.keys(cnt).length);
  ck('짝 정체성 72개', E.pairIdentities().length === 72, E.pairIdentities().length);

  /* 화패 그룹 매칭 */
  ck('같은 패 매칭', E.canMatch('m5', 'm5') && E.canMatch('wE', 'wE') && E.canMatch('dB', 'dB'));
  ck('계절 화패 — 서로 아무거나', E.canMatch('fsp', 'fwi') && E.canMatch('fsu', 'fau'));
  ck('화초 화패 — 서로 아무거나', E.canMatch('hpl', 'hba') && E.canMatch('hor', 'hch'));
  ck('계절 ↔ 화초 교차 매칭 불가', !E.canMatch('fsp', 'hpl'));
  ck('다른 패 매칭 불가', !E.canMatch('m5', 'm6') && !E.canMatch('m1', 'p1') && !E.canMatch('wE', 'wW'));

  /* 자유패 판정 6종 (규칙 그대로) */
  function flags(tiles) { return Array.from(E.freeFlags({ tiles: tiles.map((t, i) => ({ i, x: t[0], y: t[1], z: t[2], kind: t[3] || 'm1', alive: true })) })); }
  // a) 혼자
  ck('자유패 판정 — 혼자 있으면 자유', flags([[0,0,0]])[0] === 1);
  // b) 위층에 겹치는 패(|dx|=1) → 못 누름
  ck('자유패 판정 — 위층에 반칸 겹친 패', flags([[0,0,0],[1,1,1]])[0] === 0);
  // c) 위층에 dx=2 로 비껴 있으면 안 막음
  ck('자유패 판정 — 위층 dx=2 비껴 있으면 자유', flags([[0,0,0],[2,0,1]])[0] === 1);
  // d) 왼쪽 막힘 + 오른쪽 열림 → 자유
  ck('자유패 판정 — 왼쪽 막힘·오른쪽 열림 → 자유', flags([[0,0,0],[-2,1,0]])[0] === 1);
  // e) 왼쪽·오른쪽 둘 다 막힘 → 못 누름
  ck('자유패 판정 — 좌우 둘 다 막힘 → 못 누름', flags([[0,0,0],[-2,0,0],[2,-1,0]])[0] === 0);
  // f) 왼쪽 막힘 + 오른쪽 dy=2 비껴 → 자유
  ck('자유패 판정 — 오른쪽 dy=2 비껴 → 자유', flags([[0,0,0],[-2,0,0],[2,2,0]])[0] === 1);

  /* 12 스테이지 배열 */
  ck('스테이지 12개', L.length === 12, L.length);
  let layOk = true, layMsg = '';
  L.forEach((st, si) => {
    const pos = E.positionsOf(st);
    if (pos.length !== 144) { layOk = false; layMsg += (si + 1) + ':' + pos.length + ' '; }
    const seen = {}; let dup = 0;
    pos.forEach(p => { const k = p.x + ',' + p.y + ',' + p.z; if (seen[k]) dup++; seen[k] = 1; });
    let overlap = 0;
    for (let i = 0; i < pos.length; i++) for (let j = i + 1; j < pos.length; j++)
      if (pos[i].z === pos[j].z && Math.abs(pos[i].x - pos[j].x) < 2 && Math.abs(pos[i].y - pos[j].y) < 2) overlap++;
    let unsup = 0;
    pos.forEach(p => {
      if (p.z === 0) return;
      if (!pos.some(q => q.z === p.z - 1 && Math.abs(q.x - p.x) < 2 && Math.abs(q.y - p.y) < 2)) unsup++;
    });
    if (dup || overlap || unsup) { layOk = false; layMsg += (si + 1) + ':dup' + dup + ',ov' + overlap + ',un' + unsup + ' '; }
  });
  ck('12 스테이지 전부 144패 · 겹침 0 · 받침 OK', layOk, layMsg);

  /* 역생성 보드 — 정통 144패 × 전 스테이지 × 씨앗 3개 */
  let genOk = true, genMsg = '', maxGen = 0, maxSolve = 0;
  const fullCount = {}; deck.forEach(k => fullCount[k] = (fullCount[k] || 0) + 1);
  for (let si = 0; si < L.length; si++) {
    for (const seed of [1001 + si, 2002 + si, 3003 + si]) {
      const t0 = performance.now();
      const b = E.generateBoard(L[si], { tiles: 144, seed });
      const tg = performance.now() - t0; if (tg > maxGen) maxGen = tg;
      if (!b) { genOk = false; genMsg += 'S' + (si + 1) + ' gen null '; continue; }
      const kc = {}; b.tiles.forEach(t => kc[t.kind] = (kc[t.kind] || 0) + 1);
      const same = Object.keys(fullCount).every(k => kc[k] === fullCount[k]) && Object.keys(kc).length === Object.keys(fullCount).length;
      const vc = E.verifyConstructive(b);
      const t1 = performance.now();
      let sv = E.solveBoard(b);
      for (let rt = 1; rt <= 6 && !sv.ok; rt++) sv = E.solveBoard(b, { seed: 1234 + rt * 7919, restarts: 300, rounds: 4 });
      const ts = performance.now() - t1; if (ts > maxSolve) maxSolve = ts;
      const frees = Array.from(E.freeFlags(b)).reduce((a, c) => a + c, 0);
      const pairs = E.countPairs(b);
      if (!same) { genOk = false; genMsg += 'S' + (si + 1) + '(' + seed + ') kinds '; }
      if (!vc) { genOk = false; genMsg += 'S' + (si + 1) + '(' + seed + ') constructive '; }
      if (!sv.ok) { genOk = false; genMsg += 'S' + (si + 1) + '(' + seed + ') solve '; }
      if (pairs < 1 || frees < 2) { genOk = false; genMsg += 'S' + (si + 1) + ' nofree '; }
    }
  }
  ck('정통 144패 보드 36판 — 패 구성 · 구성적 해답 100% · 독립 해법 100% (풀이 가능)', genOk, genMsg);
  out.genMs = [Math.round(maxGen), Math.round(maxSolve)];

  /* 가볍게 72패 — 전 스테이지 */
  let lightOk = true, lightMsg = '';
  for (let si = 0; si < L.length; si++) {
    const b = E.generateBoard(L[si], { tiles: 72, seed: 5000 + si });
    if (!b || b.tiles.length !== 72) { lightOk = false; lightMsg += 'S' + (si + 1) + ' null '; continue; }
    const kc = {}; b.tiles.forEach(t => kc[t.kind] = (kc[t.kind] || 0) + 1);
    let good = true;
    for (const k in kc) {
      if (E.isSeason(k) || E.isFlower(k)) { if (kc[k] !== 1) good = false; }
      else if (kc[k] % 2 !== 0) good = false;
    }
    const vc = E.verifyConstructive(b);
    const sv = E.solveBoard(b);
    if (!good || !vc || !sv.ok) { lightOk = false; lightMsg += 'S' + (si + 1) + ' k' + good + ' vc' + vc + ' sv' + sv.ok + ' '; }
  }
  ck('가볍게 72패 보드 12판 — 짝수 구성 · 풀이 가능', lightOk, lightMsg);

  /* 무작위 씨앗 24개 추가 (전 스테이지 무작위) */
  let randOk = true, randMsg = '';
  for (let r = 0; r < 24; r++) {
    const si = r % L.length;
    const seed = (Math.floor(Math.random() * 0x7fffffff) >>> 0);
    const b = E.generateBoard(L[si], { tiles: 144, seed });
    if (!b || !E.verifyConstructive(b)) { randOk = false; randMsg += 'S' + (si + 1) + ' '; }
  }
  ck('무작위 씨앗 24판 — 역생성 100% 성공 · 구성적 해답 재생 100%', randOk, randMsg);

  /* 섞기 · 되돌리기 후 불변식 */
  let shOk = true, shMsg = '';
  for (const si of [0, 4, 8, 11]) {
    const b = E.generateBoard(L[si], { tiles: 144, seed: 777 + si });
    // 해답 순서대로 3쌍 지우기 (같은 방식으로 alive 만 바꿈)
    for (let k = 0; k < 3; k++) { b.tiles[b.solution[k][0]].alive = false; b.tiles[b.solution[k][1]].alive = false; }
    const before = b.tiles.filter(t => t.alive).map(t => t.kind).sort().join(',');
    const beforeAlive = E.aliveCount(b);
    const ok = E.shuffleBoard(b, 999 + si);
    const after = b.tiles.filter(t => t.alive).map(t => t.kind).sort().join(',');
    const vc = E.verifyConstructive(b);
    const sv = E.solveBoard(b);
    if (!ok || before !== after || E.aliveCount(b) !== beforeAlive || !vc || !sv.ok) { shOk = false; shMsg += 'S' + (si + 1) + ' ok' + ok + ' mult' + (before === after) + ' vc' + vc + ' sv' + sv.ok + ' '; }
    // 남은 패가 홀수류가 아닌지: 그룹별 짝수
  }
  ck('섞기 — 남은 패 구성 유지 · 살아있는 수 유지 · 새로 풀리는 순서 100%', shOk, shMsg);

  /* 힌트 유효성 */
  let hOk = true, hMsg = '';
  for (const si of [0, 3, 7, 11]) {
    const b = E.generateBoard(L[si], { tiles: 144, seed: 4242 + si });
    const f = E.freeFlags(b);
    const h = E.findHint(b);
    if (!h || !b.tiles[h[0]].alive || !b.tiles[h[1]].alive || !f[h[0]] || !f[h[1]] || !E.canMatch(b.tiles[h[0]].kind, b.tiles[h[1]].kind)) { hOk = false; hMsg += 'S' + (si + 1) + ' '; }
  }
  ck('힌트 — 살아있고 자유롭고 서로 맞는 두 패', hOk, hMsg);

  /* 역생성 순서를 그대로 재생하면 중간에 막히지 않음(힌트가 쓴 해답 순서) */
  let repOk = true;
  {
    const b = E.generateBoard(L[4], { tiles: 144, seed: 31337 });
    for (let k = 0; k < b.solution.length; k++) {
      const h = E.findHint(b);
      if (!h) { repOk = false; break; }
      b.tiles[h[0]].alive = false; b.tiles[h[1]].alive = false;
    }
    if (E.aliveCount(b) !== 0) repOk = false;
  }
  ck('힌트만 따라가도 끝까지 72수 클리어 (해답 순서 유효)', repOk);

  return out;
}
"""


def engine_tests(pg):
    section('[2] 엔진 — 144패 세트 · 12 배열 · 역생성 풀이 보장 · 자유패 규칙 · 화패')
    pg.goto(SH_URL, wait_until='domcontentloaded')
    pg.wait_for_function("window.SH_ENGINE && window.SH_APP", timeout=15000)
    r = pg.evaluate(ENGINE_JS)
    for name, ok, extra in r['checks']:
        ck('엔진: ' + name, ok, extra)
    ms = r.get('genMs') or [0, 0]
    ck('역생성 최대 %.0fms · 독립해법 최대 %.0fms (쾌적)' % (ms[0], ms[1]), ms[0] < 400 and ms[1] < 1200, ms)


# ───────────────────────── [3] E2E 데스크톱 ─────────────────────────
def init_profile(ctx, nick, uid):
    ctx.add_init_script("""try{
      if (!localStorage.getItem('gamezone.profile.v1')) localStorage.setItem('gamezone.profile.v1', JSON.stringify({uid:'%s', nick:'%s', since: Date.now()}));
    }catch(e){}""" % (uid, nick))


def collect_errors(page):
    errs = {'console': [], 'page': []}

    def on_console(m):
        if m.type not in ('error', 'warning'):
            return
        t = m.text
        if 'WebSocket' in t or 'ERR_CONNECTION' in t or 'ERR_NAME' in t or 'ERR_INTERNET' in t:
            return     # 시험 환경 외부 네트워크 차단 — 공용 MQTT 브로커 연결 실패(모든 게임 공통)
        errs['console'].append(t[:300])
    page.on('console', on_console)
    page.on('pageerror', lambda e: errs['page'].append(str(e)[:300]))
    return errs


def e2e_desktop(browser):
    section('[3] E2E 데스크톱 1280×720 — 포털 → 스테이지 → 실제 클릭 → 클리어')
    ctx = browser.new_context(viewport={'width': 1280, 'height': 720})
    init_profile(ctx, '상하이테스터', 'uTESTSH1')
    ctx.add_init_script("""
      window.__rfCount = 0;
      (function(){ var s = 0; try { if (Element.prototype.requestFullscreen) { var o = Element.prototype.requestFullscreen; Element.prototype.requestFullscreen = function(){ window.__rfCount++; return o.apply(this, arguments); }; } } catch(e){} })();
    """)
    pg = ctx.new_page()
    errs = collect_errors(pg)

    pg.goto(SITE + '/index.html', wait_until='domcontentloaded')
    pg.wait_for_timeout(1500)
    ck('포털에 한판 상하이 카드가 보인다', pg.evaluate("!!document.querySelector('[data-gz-card=shanghai]')") is True)
    ck('포털 카드 제목/배지', pg.evaluate("document.querySelector('[data-gz-card=shanghai] .name').textContent") == '한판 상하이')
    pg.screenshot(path=os.path.join(SHOT, '00-포털-한판상하이-카드.png'))
    # 카드 클릭 → 이동
    pg.click('[data-gz-card=shanghai] a.stretch')
    pg.wait_for_function("location.pathname.indexOf('/shanghai/') >= 0 && window.SH_APP", timeout=15000)
    pg.wait_for_timeout(900)
    ck('포털 카드 클릭 → /games/shanghai/ 진입', '/shanghai/' in pg.url)
    ck('스테이지 카드 12개', pg.evaluate("document.querySelectorAll('.stage-card').length") == 12)
    thumbs = pg.evaluate("""Array.from(document.querySelectorAll('.stage-card canvas')).map(cv => {
        const c = cv.getContext('2d'); const d = c.getImageData(0, 0, cv.width, cv.height).data;
        let s = 0, n = 0; for (let i = 0; i < d.length; i += 4 * 97) { s += d[i] + d[i+1] + d[i+2]; n++; }
        return Math.round(s / n);
    })""")
    ck('12개 썸네일 모두 그려짐(빈 캔버스 0)', all(v > 30 for v in thumbs) and len(thumbs) == 12, thumbs)
    ck('썸네일이 테마마다 다르게 그려짐(서로 다른 평균색)', len(set(thumbs)) >= 8, thumbs)
    pg.screenshot(path=os.path.join(SHOT, '06-스테이지-선택.png'))

    # 1번 스테이지 카드 클릭 → 시작
    pg.click('.stage-card[data-stage="1"]')
    pg.wait_for_function("SH_APP.state().screen === 'play'", timeout=8000)
    pg.wait_for_timeout(700)
    st = pg.evaluate("SH_APP.state()")
    ck('스테이지 1 시작 — 144패 · 정통 모드', st['stageId'] == 1 and st['alive'] == 144 and st['total'] == 144 and st['mode'] == 'full', st)
    ck('시작 직후 짝 가능 수 1 이상', st['pairs'] >= 1, st['pairs'])
    v = pg.evaluate("SH_APP.validate()")
    ck('현재 보드 불변식 — 겹침 0 · 받침 · 구성적 해답 · 독립해법', v['overlap'] == 0 and v['float'] == 0 and v['dup'] == 0 and v['constructive'] is True and v['solve']['ok'] is True, v.get('solve'))
    ck('장면 배경 = 거북이(클래식) 테마', st['bg']['type'] == 'scene' and st['bg']['theme'] == 'turtle', st['bg'])
    pg.screenshot(path=os.path.join(SHOT, '01-스테이지1-거북이-클래식.png'))

    # 실제 마우스로 자유패 누르기 → 선택
    fl = pg.evaluate("SH_APP.freeList()")
    r0 = pg.evaluate("SH_APP.tileRect(%d)" % fl[0])
    pg.mouse.click(r0['x'] + r0['w'] / 2, r0['y'] + r0['h'] / 2)
    pg.wait_for_timeout(200)
    ck('자유패 클릭 → 선택 됨', pg.evaluate("SH_APP.state().selected") == fl[0], pg.evaluate("SH_APP.state().selected"))
    # 못 누르는 패 클릭 → 선택 안 바뀜 (흔들림만)
    nonfree = pg.evaluate("""(function(){ var s = SH_APP.state(), b = SH_APP.engine; var n = s.total; var f = SH_APP.freeList(); var fs = {}; f.forEach(i=>fs[i]=1); for (var i=0;i<n;i++){ if(!fs[i]) { return i; } } return -1; })()""")
    if nonfree >= 0:
        rn = pg.evaluate("SH_APP.tileRect(%d)" % nonfree)
        pg.mouse.click(rn['x'] + rn['w'] / 2, rn['y'] + rn['h'] / 2)
        pg.wait_for_timeout(150)
        ck('못 누르는 패 클릭 → 선택 유지(무시)', pg.evaluate("SH_APP.state().selected") == fl[0])
    # 선택 해제 후, 해답 순서의 첫 쌍(자유·매칭 가능)을 실제 클릭으로 맞춘다
    pg.evaluate("SH_APP.clickTile(%d)" % fl[0])
    pg.wait_for_timeout(120)
    ck('같은 패 다시 클릭 → 선택 해제', pg.evaluate("SH_APP.state().selected") == -1)
    hp = pg.evaluate("SH_APP.findPair()")
    ck('힌트 쌍(자유·매칭 가능) 조회', hp is not None and len(hp) == 2)
    ra = pg.evaluate("SH_APP.tileRect(%d)" % hp[0]); rb = pg.evaluate("SH_APP.tileRect(%d)" % hp[1])
    pg.mouse.click(ra['x'] + ra['w'] / 2, ra['y'] + ra['h'] / 2); pg.wait_for_timeout(180)
    ck('첫째 패 클릭 → 선택', pg.evaluate("SH_APP.state().selected") == hp[0])
    pg.mouse.click(rb['x'] + rb['w'] / 2, rb['y'] + rb['h'] / 2); pg.wait_for_timeout(350)
    st = pg.evaluate("SH_APP.state()")
    ck('둘째 패 클릭 → 매칭 성공 (144→142, 점수 +)', st['alive'] == 142 and st['score'] >= 100 and st['combo'] == 1, st)
    ck('되돌리기 스택 1', st['undoDepth'] == 1)
    pg.screenshot(path=os.path.join(SHOT, '01b-매칭-직후.png'))

    # 힌트 버튼
    pg.click('#btnHint'); pg.wait_for_timeout(250)
    st = pg.evaluate("SH_APP.state()")
    ck('힌트 버튼 — 힌트 표시 · 사용 횟수 1 · 점수 -50', st['hint'] is not None and st['hintsUsed'] == 1 and st['score'] == 50, st)
    pg.screenshot(path=os.path.join(SHOT, '01c-힌트-표시.png'))

    # 되돌리기 버튼 → 144패 복원
    pg.click('#btnUndo'); pg.wait_for_timeout(300)
    st = pg.evaluate("SH_APP.state()")
    ck('되돌리기 — 매칭 직전으로 복원(144패) · undo 1회 · 점수 복원 후 -30(하한 0)', st['alive'] == 144 and st['undos'] == 1 and st['score'] == 0 and st['hint'] is None and st['hintsUsed'] == 0, st)

    # 섞기 버튼
    pg.click('#btnShuffle'); pg.wait_for_timeout(450)
    st = pg.evaluate("SH_APP.state()")
    v = pg.evaluate("SH_APP.validate()")
    ck('섞기 — 횟수 1 · 남은 패 그대로 · 새로 풀리는 순서', st['shuffles'] == 1 and st['alive'] == 144 and v['constructive'] is True and v['solve']['ok'] is True, v.get('solve'))
    ck('섞기 점수 -100(하한 0)', st['score'] == 0, st['score'])

    # 새 판 버튼
    pg.click('#btnRestart'); pg.wait_for_timeout(500)
    st = pg.evaluate("SH_APP.state()")
    ck('새 판 — 같은 스테이지 144패 · 점수/횟수 초기화', st['stageId'] == 1 and st['alive'] == 144 and st['score'] == 0 and st['shuffles'] == 0 and st['undos'] == 0, st)

    # 자유패 강조 토글
    pg.click('#btnHilite'); pg.wait_for_timeout(200)
    ck('자유패 강조 OFF', pg.evaluate("SH_APP.state().settings.hilite") is False)
    pg.click('#btnHilite'); pg.wait_for_timeout(150)
    ck('자유패 강조 다시 ON', pg.evaluate("SH_APP.state().settings.hilite") is True)

    # 도움말 모달
    pg.click('#btnHelp'); pg.wait_for_timeout(250)
    ck('도움말 모달 — 자유패·화패 규칙 안내', pg.evaluate("SH_APP.state().modal") == 'help' and pg.evaluate("document.getElementById('sheet').textContent.indexOf('자유패') >= 0 && document.getElementById('sheet').textContent.indexOf('화패') >= 0 && document.getElementById('sheet').textContent.indexOf('春') >= 0") is True)
    pg.screenshot(path=os.path.join(SHOT, '07-도움말.png'))
    pg.click('#shClose2'); pg.wait_for_timeout(200)
    ck('도움말 닫기', pg.evaluate("SH_APP.state().modal") is None)
    # 설정 모달
    pg.click('#btnSettings'); pg.wait_for_timeout(250)
    ck('설정 모달 — 효과음/자유패 강조 스위치', pg.evaluate("!!document.getElementById('swSound') && !!document.getElementById('swHilite')"))
    pg.click('#swSound'); pg.wait_for_timeout(120)
    ck('효과음 스위치 OFF', pg.evaluate("SH_APP.state().settings.sound") is False)
    pg.click('#swSound'); pg.wait_for_timeout(120)
    ck('효과음 스위치 ON', pg.evaluate("SH_APP.state().settings.sound") is True)
    pg.click('#shClose2'); pg.wait_for_timeout(200)

    # 배경 변경 — 벚꽃 정원 테마 고르기
    pg.click('#btnBg'); pg.wait_for_timeout(500)
    ck('배경 모달 — 테마 13개(기본+12)', pg.evaluate("document.querySelectorAll('#sheet .bg-item').length") == 13, pg.evaluate("document.querySelectorAll('#sheet .bg-item').length"))
    pg.click('#sheet .bg-item[data-bg-theme="sakura"]'); pg.wait_for_timeout(400)
    st = pg.evaluate("SH_APP.state()")
    ck('배경 변경 → 벚꽃 정원 장면', st['bg']['type'] == 'scene' and st['bg']['theme'] == 'sakura' and st['bgChoice'] == 'theme:sakura', st['bg'])
    pg.click('#shClose2'); pg.wait_for_timeout(200)
    ck('배경 모달 닫힘', pg.evaluate("SH_APP.state().modal") is None)
    # 기본으로 되돌리기
    pg.evaluate("SH_APP.applyTheme('__default')"); pg.wait_for_timeout(150)
    ck('배경 기본(거북이)으로 되돌림', pg.evaluate("SH_APP.state().bg.theme") == 'turtle')

    # 전체화면 토글 (PFS) — requestFullscreen 0회
    pfs0 = pg.evaluate("document.documentElement.classList.contains('pfs-on')")
    ck('시작 시 인앱 전체화면 켜짐', pfs0 is True)
    pg.click('#btnPfs'); pg.wait_for_timeout(250)
    pfs1 = pg.evaluate("document.documentElement.classList.contains('pfs-off')")
    pg.click('#btnPfs'); pg.wait_for_timeout(250)
    pfs2 = pg.evaluate("document.documentElement.classList.contains('pfs-on')")
    ck('전체화면 버튼 토글 — 해제 → 복귀', pfs1 is True and pfs2 is True)
    ck('requestFullscreen 호출 0회', pg.evaluate("window.__rfCount") == 0, pg.evaluate("window.__rfCount"))
    ck('PFS 기본 버튼이 우리 버튼을 가리지 않음(숨김)', pg.evaluate("(function(){var b=document.getElementById('pfsBtn'); return !b || getComputedStyle(b).display==='none';})()") is True)

    # 끝까지 풀기 → 클리어 모달 → 최고 기록
    n = pg.evaluate("SH_APP.solveBySequence()")
    pg.wait_for_timeout(700)
    st = pg.evaluate("SH_APP.state()")
    ck('해답 순서대로 끝까지 풀면 클리어', st['cleared'] is True and st['alive'] == 0 and st['modal'] == 'clear', st.get('alive'))
    sheet = pg.evaluate("document.getElementById('sheet').textContent")
    ck('클리어 모달 — 클리어 문구·시간·점수·보너스', '스테이지 클리어' in sheet and '클리어 시간' in sheet and '보너스' in sheet, sheet[:120])
    best = pg.evaluate("SH_APP.state().best")
    ck('최고 기록 저장(1:full)', '1:full' in best and best['1:full']['score'] > 0, best)
    saved = pg.evaluate("JSON.parse(localStorage.getItem('hanshanghai.save.v1') || '{}')")
    ck('localStorage 에 기록 저장됨', '1:full' in (saved.get('best') or {}))
    pg.screenshot(path=os.path.join(SHOT, '08-클리어-모달.png'))

    # 다음 스테이지
    pg.click('#clNext'); pg.wait_for_timeout(800)
    st = pg.evaluate("SH_APP.state()")
    ck('다음 스테이지 버튼 → 스테이지 2 시작', st['stageId'] == 2 and st['alive'] == 144 and st['screen'] == 'play' and st['cleared'] is False, st.get('stageId'))
    ck('스테이지 2 배경 = 안개 대나무숲', st['bg']['theme'] == 'bamboo', st['bg'])

    # 스테이지 4 (벚꽃)·9 (등불 야시장) 스크린샷
    pg.evaluate("SH_APP.startStage(3, {seed: 4242})"); pg.wait_for_timeout(800)
    ck('스테이지 4 벚꽃 정원 장면', pg.evaluate("SH_APP.state().bg.theme") == 'sakura')
    pg.screenshot(path=os.path.join(SHOT, '02-스테이지4-벚꽃정원.png'))
    pg.evaluate("SH_APP.startStage(8, {seed: 4242})"); pg.wait_for_timeout(800)
    ck('스테이지 9 등불 야시장 장면', pg.evaluate("SH_APP.state().bg.theme") == 'lantern')
    pg.screenshot(path=os.path.join(SHOT, '03-스테이지9-등불야시장.png'))

    # 뒤로 → 스테이지 선택 (클리어 표시 · 최고 기록 표시)
    pg.click('#btnBack'); pg.wait_for_timeout(500)
    ck('뒤로 → 스테이지 선택 화면', pg.evaluate("SH_APP.state().screen") == 'select')
    ck('스테이지 1 카드 클리어 표시', pg.evaluate("!!document.querySelector('.stage-card[data-stage=\"1\"] .done')") is True)
    ck('스테이지 1 카드 최고 기록 표시', '최고' in (pg.evaluate("document.querySelector('.stage-card[data-stage=\"1\"] .best').textContent") or ''))
    pg.screenshot(path=os.path.join(SHOT, '06b-스테이지-선택-클리어후.png'))

    # 가볍게 72패 모드
    pg.click('#modeSeg button[data-mode="light"]'); pg.wait_for_timeout(300)
    ck('모드 전환 — 가볍게 72패', pg.evaluate("SH_APP.state().mode") == 'light')
    pg.click('.stage-card[data-stage="1"]'); pg.wait_for_timeout(800)
    st = pg.evaluate("SH_APP.state()")
    ck('가볍게 72패 스테이지 시작 (72패)', st['alive'] == 72 and st['total'] == 72, st)
    v = pg.evaluate("SH_APP.validate()")
    ck('72패 보드도 풀이 가능(구성적·독립해법)', v['constructive'] is True and v['solve']['ok'] is True)
    pg.click('#btnBack'); pg.wait_for_timeout(300)
    pg.click('#modeSeg button[data-mode="full"]'); pg.wait_for_timeout(200)

    ck('데스크톱 페이지 오류 0건', len(errs['page']) == 0, errs['page'][:3])
    ck('데스크톱 콘솔 오류 0건 (외부 MQTT 연결 실패 제외)', len(errs['console']) == 0, errs['console'][:3])
    ctx.close()


# ───────────────────────── [4] E2E 모바일 ─────────────────────────
def e2e_mobile(browser):
    section('[4] E2E 모바일 — 세로 393×852 · 가로 852×393')
    for label, vw, vh, outname in [('세로', 393, 852, '04-모바일-세로-스테이지1.png'), ('가로', 852, 393, '05-모바일-가로-스테이지1.png')]:
        ctx = browser.new_context(viewport={'width': vw, 'height': vh}, device_scale_factor=2, has_touch=True, is_mobile=True)
        pg = ctx.new_page()
        errs = collect_errors(pg)
        pg.goto(SH_URL, wait_until='domcontentloaded')
        pg.wait_for_function("window.SH_APP", timeout=15000)
        pg.wait_for_timeout(900)
        ovf = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        ck('[%s] 선택 화면 가로 넘침 없음' % label, ovf <= 1, ovf)
        ck('[%s] 스테이지 카드 12개' % label, pg.evaluate("document.querySelectorAll('.stage-card').length") == 12)
        pg.screenshot(path=os.path.join(SHOT, outname.replace('스테이지1', '선택')))
        # 첫 카드 탭
        pg.tap('.stage-card[data-stage="1"]')
        pg.wait_for_function("SH_APP.state().screen === 'play'", timeout=8000)
        pg.wait_for_timeout(800)
        st = pg.evaluate("SH_APP.state()")
        ck('[%s] 스테이지 1 시작' % label, st['alive'] == 144 and st['stageId'] == 1)
        # 레이아웃 — HUD · 툴바 · 캔버스가 화면 안에
        lay = pg.evaluate("""(function(){
          const r = s => { const e = document.querySelector(s); const b = e.getBoundingClientRect(); return {l:b.left, t:b.top, r:b.right, b:b.bottom, w:b.width, h:b.height}; };
          return { hud: r('.hud'), bar: r('.toolbar'), wrap: r('#stageWrap'), board: r('#board'), pfs: (function(){const b=document.getElementById('pfsBtn'); return b?getComputedStyle(b).display:'none';})() };
        })()""")
        ck('[%s] HUD·툴바가 화면 안에 (넘침 0)' % label, lay['hud']['l'] >= -1 and lay['hud']['r'] <= vw + 1 and lay['bar']['r'] <= vw + 1 and lay['bar']['b'] <= vh + 1, lay)
        ck('[%s] 보드 캔버스가 툴바 위 공간을 채움' % label, lay['wrap']['h'] > 120 and lay['board']['w'] > 200, lay['wrap'])
        ck('[%s] 툴바 6개 버튼 모두 보임' % label, pg.evaluate("Array.from(document.querySelectorAll('.toolbar .tool')).every(b => { const r = b.getBoundingClientRect(); return r.width > 20 && r.height > 20 && r.right <= window.innerWidth + 1; })") is True)
        ck('[%s] PFS 기본 버튼 숨김(우리 버튼 사용)' % label, lay['pfs'] == 'none', lay['pfs'])
        # 터치로 패 누르기
        hp = pg.evaluate("SH_APP.findPair()")
        rect = pg.evaluate("SH_APP.tileRect(%d)" % hp[0])
        pg.touchscreen.tap(rect['x'] + rect['w'] / 2, rect['y'] + rect['h'] / 2)
        pg.wait_for_timeout(250)
        ck('[%s] 터치 탭 → 패 선택' % label, pg.evaluate("SH_APP.state().selected") == hp[0], pg.evaluate("SH_APP.state().selected"))
        rect2 = pg.evaluate("SH_APP.tileRect(%d)" % hp[1])
        pg.touchscreen.tap(rect2['x'] + rect2['w'] / 2, rect2['y'] + rect2['h'] / 2)
        pg.wait_for_timeout(300)
        ck('[%s] 터치 두 번째 패 → 매칭 (144→142)' % label, pg.evaluate("SH_APP.state().alive") == 142)
        if label == '가로':
            pg.evaluate("SH_APP.startStage(3, {seed: 4242})"); pg.wait_for_timeout(700)
            pg.screenshot(path=os.path.join(SHOT, '05b-모바일-가로-벚꽃정원.png'))
        else:
            pg.screenshot(path=os.path.join(SHOT, outname))
        ck('[%s] 페이지 오류 0' % label, len(errs['page']) == 0, errs['page'][:2])
        ck('[%s] 콘솔 오류 0' % label, len(errs['console']) == 0, errs['console'][:2])
        ctx.close()


# ───────────────────────── [5] 관리자 · 성인용 세트 게이트 ─────────────────────────
def admin_adult_tests(browser):
    section('[5] 포털 관리자 · 성인용 배경 세트 게이트 (로그인 전 비노출 → 로그인 후 적용 → 로그아웃 시 재비노출)')
    # ── 일반 사용자(관리자 로그인 전) ──
    ctx = browser.new_context(viewport={'width': 1280, 'height': 720})
    init_profile(ctx, '석호', 'uTESTSH2')
    pg = ctx.new_page()
    errs = collect_errors(pg)
    pg.goto(SH_URL, wait_until='domcontentloaded')
    pg.wait_for_function("window.SH_APP && window.PortalAdmin", timeout=15000)
    pg.wait_for_timeout(900)
    ck('일반: 관리자 아님 · seeAdult false', pg.evaluate("PortalAdmin.isAdmin()") is False and pg.evaluate("PortalAdmin.seeAdult()") is False)
    ck('일반: 성인용 세트가 화면에 비노출 (adultVisible false)', pg.evaluate("SH_APP.state().adultVisible") is False)
    ck('일반: 관리자 배경 주입 0건', pg.evaluate("SH_APP.state().adminBg.length") == 0)
    ck('일반: imgMap(shanghai) 에 bg 슬롯 없음', pg.evaluate("Object.keys(PortalAdmin.imgMap('shanghai')).length") == 0, pg.evaluate("Object.keys(PortalAdmin.imgMap('shanghai'))"))
    ck('일반: setForViewer(shanghai) != adult', pg.evaluate("PortalAdmin.setForViewer('shanghai')") != 'adult')
    ck('일반: 기본 배경 = 절차적 동양화(거북이)', pg.evaluate("(function(){var s=SH_APP.state(); return s.bg.type==='scene' && s.bg.theme==='turtle';})()") is True)
    pg.evaluate("SH_APP.startStage(0, {seed: 777})"); pg.wait_for_timeout(600)
    pg.click('#btnBg'); pg.wait_for_timeout(500)
    ck('일반: 배경 모달에 성인용 세트 영역 없음', pg.evaluate("!document.querySelector('.adult-box')") is True)
    pg.click('#shClose2'); pg.wait_for_timeout(200)
    pg.screenshot(path=os.path.join(SHOT, '09-일반사용자-성인세트-비노출.png'))
    # 포털 관리자 세트 정의 확인 + 자산 200
    sets = pg.evaluate("(function(){var s=PortalAdmin.sets.shanghai; return s ? {adult: !!s.adult, n: Object.keys((s.adult||{}).slots||{}).length, sample: PortalAdmin.setSampleUrls('shanghai','adult',3)} : null;})()")
    ck('PortalAdmin.sets.shanghai — 성인용 슬롯 12개', sets is not None and sets['adult'] is True and sets['n'] == 12, sets)
    if sets and sets.get('sample'):
        ok = True
        for u in sets['sample']:
            resp = pg.request.get(u)
            if resp.status != 200: ok = False
        ck('성인용 샘플 그림 URL 실제 로드(HTTP 200)', ok, sets['sample'][:1])
    ck('일반: imgSlots.shanghai bg:1~12 등록', pg.evaluate("PortalAdmin.imgSlots.shanghai.cats[0].slots.length") == 12)

    # ── 관리자 로그인 ──
    pg.goto(SITE + '/index.html', wait_until='domcontentloaded')
    pg.wait_for_function("window.PortalAdmin", timeout=15000)
    pg.wait_for_timeout(1200)
    pg.evaluate("PortalAdmin.login('%s')" % ADMIN_PW)
    pg.wait_for_timeout(800)
    ck('관리자 로그인 성공', pg.evaluate("PortalAdmin.isAdmin()") is True)
    pg.goto(SH_URL, wait_until='domcontentloaded')
    pg.wait_for_function("window.SH_APP && window.PortalAdmin", timeout=15000)
    pg.wait_for_timeout(1200)
    ck('관리자: seeAdult true · adultVisible true', pg.evaluate("PortalAdmin.seeAdult()") is True and pg.evaluate("SH_APP.state().adultVisible") is True)
    # 배경 모달에 성인용 세트 영역 노출
    pg.evaluate("SH_APP.startStage(0, {seed: 777})"); pg.wait_for_timeout(700)
    pg.click('#btnBg'); pg.wait_for_timeout(600)
    ck('관리자: 배경 모달에 성인용 세트 토글 노출', pg.evaluate("!!document.querySelector('.adult-box') && !!document.getElementById('bgAdultOn')") is True)
    ck('관리자: 성인용 썸네일 3장 표시', pg.evaluate("document.querySelectorAll('.adult-thumbs img').length") == 3)
    pg.evaluate("(function(){var s=document.querySelector('#sheet'); if(s) s.scrollTop = s.scrollHeight;})()")
    pg.wait_for_timeout(200)
    pg.screenshot(path=os.path.join(SHOT, '10-관리자-성인세트-모달.png'))
    pg.evaluate("(function(){var s=document.querySelector('#sheet'); if(s) s.scrollTop = 0;})()")
    # 성인용 세트 적용
    pg.click('#bgAdultOn'); pg.wait_for_timeout(1000)
    st = pg.evaluate("SH_APP.state()")
    ck('관리자: 성인용 세트 적용 → 12 스테이지 배경 주입', len(st['adminBg']) == 12, st['adminBg'])
    ck('관리자: 현재 배경 = 성인용 그림(image/admin)', st['bg']['type'] == 'image' and st['bg']['src'] == 'admin' and 'portal_sets/adult/shanghai/' in st['bg']['url'], st['bg'])
    ck('관리자: setForViewer(shanghai) === adult', pg.evaluate("PortalAdmin.setForViewer('shanghai')") == 'adult')
    img_ok = pg.evaluate("""(function(){ var u = SH_APP.state().bg.url; return fetch(u).then(r => r.status).catch(e => -1); })()""")
    ck('관리자: 적용된 성인용 그림 HTTP 200', img_ok == 200, img_ok)
    pg.click('#shClose2'); pg.wait_for_timeout(500)
    pg.screenshot(path=os.path.join(SHOT, '11-관리자-성인배경-적용화면.png'))
    # 스테이지 4 도 같은 성인용 세트로
    pg.evaluate("SH_APP.startStage(3, {seed: 777})"); pg.wait_for_timeout(700)
    st = pg.evaluate("SH_APP.state()")
    ck('관리자: 스테이지 4 도 성인용 그림(bg:4)', st['bg']['src'] == 'admin' and '/shanghai/4.webp' in st['bg']['url'], st['bg'])
    pg.screenshot(path=os.path.join(SHOT, '12-관리자-성인배경-스테이지4.png'))

    # ── 로그아웃 → 같은 페이지에서 즉시 재비노출 ──
    pg.evaluate("PortalAdmin.logout()")
    pg.wait_for_timeout(1800)   # 주기 동기화(0.9s) 기다림
    st = pg.evaluate("SH_APP.state()")
    ck('로그아웃: seeAdult false', pg.evaluate("PortalAdmin.seeAdult()") is False)
    ck('로그아웃: adultVisible false · 관리자 배경 즉시 해제(0건)', st['adultVisible'] is False and len(st['adminBg']) == 0, st['adminBg'])
    ck('로그아웃: 현재 배경 = 기본 절차적 배경(성인 그림 아님)', st['bg']['type'] == 'scene' and st['bg']['src'] == 'stage', st['bg'])
    ck('로그아웃: imgMap(shanghai) 성인 그림 없음', pg.evaluate("Object.keys(PortalAdmin.imgMap('shanghai')).length") == 0)
    pg.click('#btnBg'); pg.wait_for_timeout(500)
    ck('로그아웃: 배경 모달에 성인용 세트 영역 사라짐', pg.evaluate("!document.querySelector('.adult-box')") is True)
    pg.click('#shClose2'); pg.wait_for_timeout(200)
    pg.screenshot(path=os.path.join(SHOT, '13-로그아웃-성인배경-재비노출.png'))
    # 재접속(새로고침) 후에도 비노출
    pg.reload(wait_until='domcontentloaded')
    pg.wait_for_function("window.SH_APP && window.PortalAdmin", timeout=15000)
    pg.wait_for_timeout(1200)
    st = pg.evaluate("SH_APP.state()")
    ck('로그아웃 후 새로고침: 여전히 비노출 · 기본 배경', st['adultVisible'] is False and len(st['adminBg']) == 0 and st['bg']['type'] == 'scene')
    # 다른 일반 사용자(새 컨텍스트) — 성인 그림 비노출
    ctx2 = browser.new_context(viewport={'width': 1280, 'height': 720})
    init_profile(ctx2, '상하이일반', 'uTESTSH3')
    pg2 = ctx2.new_page()
    pg2.goto(SH_URL, wait_until='domcontentloaded')
    pg2.wait_for_function("window.SH_APP && window.PortalAdmin", timeout=15000)
    pg2.wait_for_timeout(900)
    st2 = pg2.evaluate("SH_APP.state()")
    ck('다른 일반 사용자: 성인용 배경 비노출', st2['adultVisible'] is False and len(st2['adminBg']) == 0 and st2['bg']['type'] == 'scene')
    ctx2.close()

    # ── 관리자 재로그인 → 세트 되살아남 → 기본으로 되돌리기 ──
    pg.goto(SITE + '/index.html', wait_until='domcontentloaded')
    pg.wait_for_function("window.PortalAdmin", timeout=15000)
    pg.wait_for_timeout(1000)
    pg.evaluate("PortalAdmin.login('%s')" % ADMIN_PW)
    pg.wait_for_timeout(600)
    pg.goto(SH_URL, wait_until='domcontentloaded')
    pg.wait_for_function("window.SH_APP && window.PortalAdmin", timeout=15000)
    pg.wait_for_timeout(1300)
    st = pg.evaluate("SH_APP.state()")
    ck('관리자 재로그인 → 성인용 세트 다시 적용됨', st['adultVisible'] is True and len(st['adminBg']) == 12 and st['bg']['src'] == 'admin', st['bg'])
    pg.evaluate("SH_APP.admin.revertAdult()"); pg.wait_for_timeout(700)
    st = pg.evaluate("SH_APP.state()")
    ck('기본 배경으로 되돌리기 → 관리자 배경 0건 · 절차적 배경', len(st['adminBg']) == 0 and st['bg']['type'] == 'scene', st['bg'])
    pg.screenshot(path=os.path.join(SHOT, '14-관리자-기본배경-복귀.png'))
    # 로그아웃 정리
    pg.evaluate("PortalAdmin.logout()")
    ck('관리자 시험 페이지 오류 0', len(errs['page']) == 0, errs['page'][:2])
    ck('관리자 시험 콘솔 오류 0', len(errs['console']) == 0, errs['console'][:2])
    ctx.close()


# ───────────────────────── [6] 단독본 ─────────────────────────
def standalone_tests(browser):
    section('[6] 단독 실행본 (documents/한판_상하이.html) — file:// 실행')
    ck('단독본 존재', os.path.isfile(STANDALONE))
    if not os.path.isfile(STANDALONE):
        return
    size = os.path.getsize(STANDALONE)
    md5 = hashlib.md5(open(STANDALONE, 'rb').read()).hexdigest()
    print('    크기: %.1f KB (%d bytes) · MD5: %s' % (size / 1024.0, size, md5))
    ck('단독본 크기 합리적 (< 1.5MB)', 50000 < size < 1500000, size)
    src = open(STANDALONE, encoding='utf-8').read()
    ck('단독본에 바깥 <script src> 없음', len(re.findall(r'<script src="', src)) == 0)
    ck('단독본에 포털 스크립트 없음', 'portal_presence.js' not in src and 'portal_admin.js' not in src)
    ctx = browser.new_context(viewport={'width': 1280, 'height': 720})
    pg = ctx.new_page()
    reqs = []
    pg.on('request', lambda r: reqs.append(r.url))
    errs = collect_errors(pg)
    pg.goto('file://' + STANDALONE, wait_until='domcontentloaded')
    pg.wait_for_function("window.SH_APP && window.SH_ENGINE", timeout=15000)
    pg.wait_for_timeout(900)
    ck('단독본: 스테이지 카드 12개', pg.evaluate("document.querySelectorAll('.stage-card').length") == 12)
    pg.click('.stage-card[data-stage="1"]')
    pg.wait_for_function("SH_APP.state().screen === 'play'", timeout=8000)
    pg.wait_for_timeout(700)
    st = pg.evaluate("SH_APP.state()")
    ck('단독본: 스테이지 1 시작 · 144패 · 거북이 배경', st['alive'] == 144 and st['bg']['theme'] == 'turtle')
    hp = pg.evaluate("SH_APP.findPair()")
    ra = pg.evaluate("SH_APP.tileRect(%d)" % hp[0]); rb = pg.evaluate("SH_APP.tileRect(%d)" % hp[1])
    pg.mouse.click(ra['x'] + ra['w'] / 2, ra['y'] + ra['h'] / 2); pg.wait_for_timeout(160)
    pg.mouse.click(rb['x'] + rb['w'] / 2, rb['y'] + rb['h'] / 2); pg.wait_for_timeout(300)
    ck('단독본: 실제 클릭으로 매칭 (144→142)', pg.evaluate("SH_APP.state().alive") == 142)
    pg.evaluate("SH_APP.solveBySequence()"); pg.wait_for_timeout(600)
    ck('단독본: 끝까지 풀어 클리어 모달', pg.evaluate("SH_APP.state().cleared") is True and pg.evaluate("SH_APP.state().modal") == 'clear')
    pg.click('#clSelect'); pg.wait_for_timeout(400)
    ext = [u for u in reqs if not u.startswith('file://') and not u.startswith('data:') and not u.startswith('blob:')]
    ck('단독본: 외부 네트워크 요청 0건', len(ext) == 0, ext[:3])
    ck('단독본: 페이지 오류 0', len(errs['page']) == 0, errs['page'][:2])
    ck('단독본: 콘솔 오류 0', len(errs['console']) == 0, errs['console'][:2])
    ctx.close()
    return size, md5


def main():
    os.makedirs(SHOT, exist_ok=True)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), functools.partial(http.server.SimpleHTTPRequestHandler, directory=os.path.join(ROOT, 'work')))

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    srv.RequestHandlerClass = functools.partial(Quiet, directory=os.path.join(ROOT, 'work'))
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    static_tests()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--autoplay-policy=no-user-gesture-required'])
        try:
            ctx = browser.new_context(viewport={'width': 1280, 'height': 720})
            pg = ctx.new_page()
            engine_tests(pg)
            ctx.close()
            e2e_desktop(browser)
            e2e_mobile(browser)
            admin_adult_tests(browser)
            standalone_tests(browser)
        finally:
            browser.close()
    srv.shutdown()
    print('\n=== 결과: %d/%d 통과, 실패 %d ===' % (COUNT[0] - len(FAIL), COUNT[0], len(FAIL)))
    if FAIL:
        for f in FAIL:
            print('  ✗', f)
        sys.exit(1)


if __name__ == '__main__':
    main()
