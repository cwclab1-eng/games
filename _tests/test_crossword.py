#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 한국사 낱말퍼즐 — 데이터 불변식 + 엔진 퍼즈 + 실브라우저 E2E 검증.

  python3 work/gh_games/_tests/test_crossword.py

[데이터] 15판 · 5시대(각 3판) · 판마다 6~10낱말 · 격자 범위 · 교차 글자 100% 일치 ·
         군더더기 글줄 0 · 낱말 연결 성분 1(빈 섬 없음) · 모든 낱말 교차 ·
         열쇠 비어 있지 않음 · 정답 중복 0 · 열쇠가 정답을 그대로 포함하지 않음
[엔진]   validateStage 15/15 · candidateSet 2,500회 랜덤 시드 퍼즈 —
         정확히 20개 · 중복 0 · 정답 포함 · 같은 판의 다른 정답 제외 ·
         같은 글자 수 우선(충분할 때) · 씨앗 고정 시 결정적
[E2E]    포털 카드 클릭 → 진입 · 시대별 스테이지 선택 15개 ·
         칸 탭 → 하이라이트·열쇠 전환(가로↔세로) · 오답 탭 반응(흔들림·오답 수) ·
         힌트(글자 공개) · 20개 보기 중 정답 탭 → 교차 칸 글자 반영 · 자동 다음 문제 ·
         스테이지 전체 클리어 팝업(별·해설) → 다음 스테이지 · 기록 저장 ·
         전체화면 토글(requestFullscreen 0회) · 15판 모두 시작 가능 ·
         360×740 / 390×844 / 412×892 레이아웃(넘침·잘림 0) · 페이지 오류 0
"""
import os, sys, json, re, time, threading, http.server, functools
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

ROOT = '/workspace'
GH = os.path.join(ROOT, 'work', 'gh_games')
SHOT = os.path.join(ROOT, 'documents', '한판-한국사-낱말퍼즐-확인')
os.makedirs(SHOT, exist_ok=True)
PORT = 8875
BASE = 'http://127.0.0.1:%d' % PORT

FAIL = []
COUNT = [0]


def ck(name, ok, extra=''):
    COUNT[0] += 1
    if not ok:
        FAIL.append(name)
    print(('  ✓ ' if ok else '  ✗ ') + name + (('  << ' + str(extra)[:300]) if (extra and not ok) else ''), flush=True)
    return bool(ok)


# ───────────────────────── 1. 데이터 불변식 ─────────────────────────
def data_tests():
    print('\n[1] 데이터 불변식')
    src = open(os.path.join(GH, 'crossword', 'data.js'), encoding='utf-8').read()
    j = json.loads(src[src.index('window.CROSSWORD_DATA = ') + len('window.CROSSWORD_DATA = '):].rstrip().rstrip(';'))
    ck('스테이지 15판', len(j['stages']) == 15, len(j['stages']))
    ck('시대 5개', [e['name'] for e in j['eras']] == ['고조선 · 삼국시대', '고려시대', '조선시대 전기', '조선시대 후기', '근현대사'])
    from collections import Counter
    per = Counter(s['era'] for s in j['stages'])
    ck('시대마다 3판씩', all(per[e['id']] == 3 for e in j['eras']), per)
    all_answers = []
    all_clues = {}
    total_errors = []
    for st in j['stages']:
        sid = st['id']; rows, cols = st['rows'], st['cols']; pls = st['placements']
        errs = []
        if not (6 <= len(pls) <= 10): errs.append('낱말 수 %d' % len(pls))
        if not (3 <= rows <= 14 and 3 <= cols <= 14): errs.append('격자 크기 %dx%d' % (rows, cols))
        grid = {}; ownA = {}; ownD = {}
        seen = set()
        for p in pls:
            w = p['word']; d = p['dir']; r = p['row']; c = p['col']
            if w in seen: errs.append('중복 ' + w)
            seen.add(w); all_answers.append(w)
            if not re.fullmatch(r'[\uac00-\ud7a3]+', w): errs.append('한글 아님 ' + w)
            if not p.get('clue', '').strip(): errs.append('열쇠 없음 ' + w)
            if w in p.get('clue', ''): errs.append('열쇠가 정답 포함 ' + w)
            if p['clue'] in all_clues: errs.append('열쇠 중복 %s / %s' % (all_clues[p['clue']], w))
            all_clues[p['clue']] = w
            for k, ch in enumerate(w):
                rr = r + (k if d == 'down' else 0); cc = c + (k if d == 'across' else 0)
                if not (0 <= rr < rows and 0 <= cc < cols): errs.append('범위 초과 %s' % w); continue
                key = (rr, cc)
                if key in grid and grid[key] != ch: errs.append('교차 불일치 %s @%s' % (w, key))
                grid[key] = ch
                om = ownA if d == 'across' else ownD
                if key in om and om[key] != w: errs.append('같은 방향 겹침 %s/%s' % (w, om[key]))
                om[key] = w
        # 군더더기 없는지
        wa = set(p['word'] for p in pls if p['dir'] == 'across')
        wd = set(p['word'] for p in pls if p['dir'] == 'down')
        strays = []
        for r in range(rows):
            cur = ''
            for c in range(cols + 1):
                ch = grid.get((r, c), '')
                if ch: cur += ch
                else:
                    if len(cur) >= 2 and cur not in wa: strays.append('행%d:%s' % (r, cur))
                    cur = ''
        for c in range(cols):
            cur = ''
            for r in range(rows + 1):
                ch = grid.get((r, c), '')
                if ch: cur += ch
                else:
                    if len(cur) >= 2 and cur not in wd: strays.append('열%d:%s' % (c, cur))
                    cur = ''
        if strays: errs.append('군더더기 ' + ','.join(strays))
        # 연결 성분 · 교차 수
        parent = {p['word']: p['word'] for p in pls}
        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]; x = parent[x]
            return x
        cross = 0; wcross = Counter()
        for k in grid:
            if k in ownA and k in ownD:
                cross += 1
                wcross[ownA[k]] += 1; wcross[ownD[k]] += 1
                ra, rb = find(ownA[k]), find(ownD[k])
                if ra != rb: parent[ra] = rb
        comps = len(set(find(p['word']) for p in pls))
        if comps != 1: errs.append('연결 성분 %d' % comps)
        for p in pls:
            if not wcross[p['word']]: errs.append('교차 없음 ' + p['word'])
        if cross < len(pls) - 1: errs.append('교차 수 부족 %d' % cross)
        if errs:
            total_errors.append(sid + ': ' + '; '.join(errs))
        print('    %-15s %2d×%-2d 낱말 %d · 교차 %d · 군더더기 %d · %s' % (
            sid, rows, cols, len(pls), cross, len(strays), ', '.join(p['word'] for p in pls)))
    ck('모든 판 데이터 불변식 통과 (교차 100% 일치·빈 섬 없음·군더더기 0)', not total_errors, total_errors[:3])
    ck('전체 정답 120개 중복 없음', len(all_answers) == len(set(all_answers)), len(all_answers) - len(set(all_answers)))
    pool = set(j['distractors'])
    ck('오답 보기 풀 400개 이상', len(pool) >= 400, len(pool))
    ck('모든 정답이 보기 풀에 있음', all(w in pool for w in all_answers))
    # 같은 글자 수 보기 충분성
    short = []
    for st in j['stages']:
        sw = set(p['word'] for p in st['placements'])
        for p in st['placements']:
            a = p['word']
            avail = len([w for w in pool if w not in sw and w != a])
            if avail < 19: short.append((st['id'], a, avail))
    ck('모든 정답에 오답 19개 이상 확보', not short, short)
    return j


# ───────────────────────── 2. 실브라우저 ─────────────────────────
class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def boxes_js():
    return """() => {
      const iw=innerWidth, ih=innerHeight;
      const R = el => { const r=el.getBoundingClientRect(); return {l:r.left,t:r.top,r:r.right,b:r.bottom,w:r.width,h:r.height}; };
      const cells=[...document.querySelectorAll('.cell.word')].map(R);
      const cands=[...document.querySelectorAll('.cand')].map(R);
      const board=R(document.getElementById('board')), area=R(document.getElementById('boardArea'));
      const clue=R(document.getElementById('clueCard')), cwrap=R(document.querySelector('.cand-wrap'));
      return {iw, ih, sw:document.documentElement.scrollWidth, sh:document.documentElement.scrollHeight,
        cells, cands, board, area, clue, cwrap, nCells:cells.length, nCands:cands.length,
        playVisible: !document.getElementById('scr-play').classList.contains('hidden')};
    }"""


def check_layout(pg, tag, vw, vh):
    b = pg.evaluate(boxes_js())
    bad = []
    for i, r in enumerate(b['cells']):
        if r['l'] < -0.5 or r['t'] < -0.5 or r['r'] > vw + 0.5 or r['b'] > vh + 0.5: bad.append('cell%d' % i)
        if r['w'] < 18 or r['h'] < 18: bad.append('cellsmall%d' % i)
    if b['board']['t'] < b['area']['t'] - 1 or b['board']['b'] > b['area']['b'] + 1: bad.append('board-out-of-area')
    if b['board']['b'] > b['clue']['t'] + 1: bad.append('board-overlaps-clue')
    if b['clue']['b'] > b['cwrap']['t'] + 1: bad.append('clue-overlaps-cands')
    for i, r in enumerate(b['cands']):
        if r['l'] < -0.5 or r['r'] > vw + 0.5 or r['t'] < -0.5 or r['b'] > vh + 0.5: bad.append('cand%d' % i)
    if b['sw'] > vw + 1: bad.append('hscroll %d>%d' % (b['sw'], vw))
    if b['sh'] > vh + 1: bad.append('vscroll %d>%d' % (b['sh'], vh))
    if b['nCands'] != 20: bad.append('cands=%d' % b['nCands'])
    ck('%s %d×%d 레이아웃 — 칸·열쇠·보기 20개 모두 화면 안, 스크롤 없음' % (tag, vw, vh), not bad, bad[:5])
    return b


def solve_current(pg):
    """현재 선택된 낱말의 정답 보기를 눌러 맞힌다. 맞힌 낱말 id 반환."""
    info = pg.evaluate("() => { const s=CROSSWORD_APP.state(), i=CROSSWORD_APP.info(); return {sel:s.selected, word:i.words[s.selected].word, solved:s.solved, finished:s.finished}; }")
    w = info['word']
    pg.locator('.cand[data-word="%s"]' % w).click()
    pg.wait_for_timeout(700)
    return w


def main():
    j = data_tests()
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), functools.partial(Handler, directory=GH))
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage'])
        ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        ctx.add_init_script("""try{
          localStorage.setItem('gamezone.profile.v1', JSON.stringify({uid:'uTESTCW', nick:'석호', since: Date.now()}));
          window.__reqFs = 0;
          const of = Element.prototype.requestFullscreen;
          Element.prototype.requestFullscreen = function(){ window.__reqFs++; return of ? of.apply(this, arguments) : Promise.reject(); };
        }catch(e){}""")
        pg = ctx.new_page()
        page_errs = []
        console_errs = []
        http_errs = []
        pg.on('pageerror', lambda e: page_errs.append(str(e)))
        pg.on('response', lambda r: http_errs.append((r.status, r.url)) if r.status >= 400 else None)
        def on_console(m):
            if m.type != 'error':
                return
            t = m.text or ''
            # 시험 환경의 외부 네트워크 차단으로 공용 MQTT 브로커 WebSocket 연결만 실패한다(모든 게임 공통)
            if 'WebSocket' in t or 'ERR_CONNECTION' in t or 'ERR_NAME' in t or 'ERR_INTERNET' in t:
                return
            console_errs.append(t)
        pg.on('console', on_console)

        # ── 포털 카드 → 클릭 진입 ──
        print('\n[2] 포털 카드 진입')
        pg.goto(BASE + '/index.html', wait_until='load')
        pg.wait_for_timeout(900)
        card = pg.locator('.card.crossword')
        ck('포털에 한판 한국사 낱말퍼즐 카드 표시', card.count() == 1 and card.is_visible())
        ck('카드 제목·링크 확인', '한판 한국사 낱말퍼즐' in card.inner_text() and card.locator('a.stretch').get_attribute('href') == './crossword/index.html')
        card.scroll_into_view_if_needed()
        pg.wait_for_timeout(200)
        pg.screenshot(path=SHOT + '/06-포털-카드.png')
        card.locator('a.stretch').click()
        pg.wait_for_url('**/crossword/index.html*', timeout=8000)
        pg.wait_for_timeout(900)
        ck('카드 클릭 → /crossword/ 진입', '/crossword/index.html' in pg.url, pg.url)
        ck('시작 시 인앱 전체화면(pfs-on)', 'pfs-on' in pg.evaluate('document.documentElement.className'), pg.evaluate('document.documentElement.className'))
        ck('스테이지 버튼 15개 · 시대 카드 5개', pg.locator('.stage-btn').count() == 15 and pg.locator('.era-card').count() == 5,
           (pg.locator('.stage-btn').count(), pg.locator('.era-card').count()))
        ck('닉네임 연동(portal_presence/localStorage)', '석호' in pg.locator('#nickBadge').inner_text(), pg.locator('#nickBadge').inner_text())
        sel_b = pg.evaluate("() => ({sw:document.documentElement.scrollWidth, iw:innerWidth, sh:document.documentElement.scrollHeight, ih:innerHeight})")
        ck('스테이지 선택 화면 가로 넘침 없음', sel_b['sw'] <= sel_b['iw'] + 1, sel_b)
        pg.screenshot(path=SHOT + '/01-스테이지-선택.png')

        # ── 스테이지 애니 배경 15장 ──
        print('\n[2b] 스테이지 애니 배경 15장 — 파일·로드·카드 썸네일')
        bg_ids = [st['id'] for st in j['stages']]
        bg_bad = []
        bg_sizes = {}
        for sid in bg_ids:
            pth = os.path.join(GH, 'crossword', 'bg', sid + '.webp')
            if not os.path.exists(pth):
                bg_bad.append(sid + ':missing'); continue
            sz = os.path.getsize(pth)
            bg_sizes[sid] = sz
            with open(pth, 'rb') as f:
                head = f.read(12)
            if head[:4] != b'RIFF' or head[8:12] != b'WEBP':
                bg_bad.append(sid + ':not-webp')
            if not (40 * 1024 <= sz <= 80 * 1024):
                bg_bad.append('%s:%dKB' % (sid, sz // 1024))
        ck('배경 WebP 15장 존재 · 장당 40~80KB · 합계 1MB 안팎',
           not bg_bad and len(bg_sizes) == 15 and sum(bg_sizes.values()) <= 1120 * 1024,
           (bg_bad[:4], round(sum(bg_sizes.values()) / 1024)))
        bg_load = pg.evaluate("""() => Promise.all(CROSSWORD_DATA.stages.map(s => new Promise(res => {
            const u = CROSSWORD_APP.bgOf(s.id); const im = new Image();
            if (!u) return res({id:s.id, ok:false, w:0, h:0});
            im.onload = () => res({id:s.id, ok:true, w:im.naturalWidth, h:im.naturalHeight});
            im.onerror = () => res({id:s.id, ok:false, w:0, h:0});
            im.src = u;
        })))""")
        ck('배경 15장 브라우저 로드 성공 — 깨진 이미지 0 · 720×1280',
           len(bg_load) == 15 and all(b['ok'] and b['w'] == 720 and b['h'] == 1280 for b in bg_load),
           [b for b in bg_load if not (b['ok'] and b['w'] == 720)])
        cards_bg = pg.evaluate("""() => [...document.querySelectorAll('.stage-btn')].map(b => ({
            id: b.getAttribute('data-stage'),
            v: b.style.getPropertyValue('--stbg'),
            pseudo: getComputedStyle(b, '::before').backgroundImage
        }))""")
        ck('스테이지 선택 카드 15개 — 각자 일러스트 썸네일(--stbg · ::before)',
           len(cards_bg) == 15 and all(('bg/%s.webp' % c['id']) in c['v'] and ('bg/%s.webp' % c['id']) in c['pseudo'] for c in cards_bg),
           [c for c in cards_bg if ('bg/%s.webp' % c['id']) not in c['v']][:3])
        pg.evaluate("document.getElementById('selScroll').scrollTop = 560")
        pg.wait_for_timeout(300)
        pg.screenshot(path=SHOT + '/16-배경-스테이지-선택-썸네일.png')
        pg.evaluate("document.getElementById('selScroll').scrollTop = 0")
        pg.wait_for_timeout(200)

        # ── 엔진 퍼즈(브라우저의 실제 engine.js) ──
        print('\n[3] 엔진 — validateStage · candidateSet 2,500회 퍼즈')
        fz = pg.evaluate("""() => {
          const E = CROSSWORD_ENGINE, D = CROSSWORD_DATA;
          const errs = []; let tests = 0; const vErrs = [];
          D.stages.forEach(st => { const e = E.validateStage(st); if (e.length) vErrs.push(st.id + ': ' + e.join('; ')); });
          function rng(seed){ let s = seed >>> 0; return function(){ s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 4294967296; }; }
          for (let iter = 0; iter < 2500; iter++) {
            const st = D.stages[iter % D.stages.length];
            const p = st.placements[(iter * 7) % st.placements.length];
            const stageSet = {}; st.placements.forEach(q => stageSet[q.word] = 1);
            const eraPool = []; D.stages.forEach(x => { if (x.era === st.era) x.placements.forEach(q => { if (!eraPool.includes(q.word)) eraPool.push(q.word); }); });
            const a = E.candidateSet(p.word, stageSet, D.distractors, eraPool, rng(1000 + iter));
            const b = E.candidateSet(p.word, stageSet, D.distractors, eraPool, rng(1000 + iter));
            tests++;
            if (a.length !== 20) errs.push('len ' + a.length + ' ' + p.word);
            if (new Set(a).size !== 20) errs.push('dupe ' + p.word);
            if (!a.includes(p.word)) errs.push('no-answer ' + p.word);
            for (const w of a) if (w !== p.word && stageSet[w]) errs.push('stage-answer-leak ' + w);
            for (const w of a) if (w !== p.word && !D.distractors.includes(w)) errs.push('not-in-pool ' + w);
            if (a.slice().sort().join('|') !== b.slice().sort().join('|')) errs.push('not-deterministic ' + p.word);
            // 같은 글자 수가 19개 이상 있으면 모두 같은 글자 수로 채워야 한다
            const sameAvail = D.distractors.filter(w => w.length === p.word.length && !stageSet[w] && w !== p.word).length;
            if (sameAvail >= 19) {
              const samePicked = a.filter(w => w !== p.word && w.length === p.word.length).length;
              if (samePicked !== 19) errs.push('same-len-priority ' + p.word + ' got ' + samePicked);
            }
          }
          return {tests, errs: errs.slice(0, 12), errTotal: errs.length, vErrs};
        }""")
        ck('validateStage 15/15 통과', not fz['vErrs'], fz['vErrs'][:3])
        ck('candidateSet 2,500회 퍼즈 — 20개·중복 0·정답 포함·같은 판 정답 제외·같은 글자 수 우선·결정적', fz['errTotal'] == 0 and fz['tests'] == 2500, fz['errs'][:6])
        print('    퍼즈 %d회, 오류 %d건' % (fz['tests'], fz['errTotal']))

        # ── 스테이지 선택 → 플레이 ──
        print('\n[4] 플레이 — 칸 탭 · 열쇠 전환 · 오답 · 힌트 · 정답 · 클리어')
        pg.locator('.stage-btn[data-stage="ancient-1"]').click()
        pg.wait_for_timeout(500)
        ck('1판 시작 — 플레이 화면 표시', pg.locator('#scr-play').is_visible())
        lay = pg.evaluate("""() => {
          const bg = document.getElementById('playBg'), cs = getComputedStyle(bg);
          const cell = document.querySelector('.cell.word'), cand = document.querySelector('.cand');
          const rc = cell.getBoundingClientRect(), rb = cand.getBoundingClientRect();
          const hc = document.elementFromPoint(rc.left + rc.width/2, rc.top + rc.height/2);
          const hb = document.elementFromPoint(rb.left + rb.width/2, rb.top + rb.height/2);
          return { img: cs.backgroundImage, z: cs.zIndex, pe: cs.pointerEvents,
            veil: getComputedStyle(bg, '::after').backgroundImage,
            cellBg: getComputedStyle(cell).backgroundColor, candBg: getComputedStyle(cand).backgroundColor,
            hitCell: hc === cell || cell.contains(hc), hitCand: hb === cand || cand.contains(hb) };
        }""")
        ck('플레이 배경 — 현재 스테이지(ancient-1) 일러스트가 배경 레이어에 표시',
           'bg/ancient-1.webp' in lay['img'] and lay['z'] == '0', lay['img'][:120])
        ck('가독성 — 한지 톤 오버레이 있고 배경은 칸·보기 아래(pointer-events:none · 클릭 통과 · 칸/보기 불투명)',
           lay['pe'] == 'none' and 'gradient' in lay['veil'] and lay['hitCell'] and lay['hitCand']
           and lay['cellBg'].startswith('rgb(') and lay['candBg'].startswith('rgb('), lay)
        pg.screenshot(path=SHOT + '/17-배경-플레이-ancient-1.png')
        ck('20개 보기 버튼 표시', pg.locator('.cand').count() == 20, pg.locator('.cand').count())
        ck('첫 문제 — 가로/세로 열쇠·번호·글자 수 표시', pg.locator('#clueText').inner_text().strip() != '' and pg.locator('#dirBadge').inner_text() in ('가로 열쇠', '세로 열쇠'))
        pg.screenshot(path=SHOT + '/02-플레이-중.png')

        # 칸 탭 → 다른 낱말 선택 + 하이라이트
        st0 = pg.evaluate("() => { const s=CROSSWORD_APP.state(), i=CROSSWORD_APP.info(); return {sel:s.selected, words:i.words.map(w=>({id:w.id,word:w.word,dir:w.dir,len:w.len,clue:w.clue,num:w.num,cells:w.cells}))}; }")
        cur = st0['words'][st0['sel']]
        # 교차 칸이 아닌 '그 낱말만의 칸'을 가진 다른 낱말을 골라 탭한다
        pick = pg.evaluate("""() => { const s=CROSSWORD_APP.state(), i=CROSSWORD_APP.info();
          for (const w of i.words) { if (w.id === s.selected) continue;
            for (const p of w.cells) { const cl=i.cells[p.r][p.c]; const o=(w.dir==='across')?cl.down:cl.across;
              if (o == null) return {w, r:p.r, c:p.c}; } }
          return null; }""")
        other = pick['w']; tgt = {'r': pick['r'], 'c': pick['c']}
        pg.locator('.cell[data-r="%d"][data-c="%d"]' % (tgt['r'], tgt['c'])).click()
        pg.wait_for_timeout(180)
        st1 = pg.evaluate("() => { const s=CROSSWORD_APP.state(); return {sel:s.selected}; }")
        on_cnt = pg.locator('.cell.on').count()
        ck('칸 탭 → 해당 낱말 선택·칸 하이라이트', st1['sel'] == other['id'] and on_cnt == other['len'], (st1['sel'], other['id'], on_cnt, other['len']))
        ck('열쇠 문구가 그 낱말 설명으로 바뀜', pg.locator('#clueText').inner_text() == other['clue'])
        ck('방향 배지 표시', pg.locator('#dirBadge').inner_text() == ('가로 열쇠' if other['dir'] == 'across' else '세로 열쇠'))

        # 교차 칸 탭 → 가로↔세로 전환
        inter = pg.evaluate("""() => { const i = CROSSWORD_APP.info();
          for (let r=0;r<i.rows;r++) for (let c=0;c<i.cols;c++){ const cl=i.cells[r][c];
            if (cl && cl.across!=null && cl.down!=null) { const a=i.words[cl.across], d=i.words[cl.down]; if (a.num===d.num) return {r,c,aid:cl.across,did:cl.down}; } }
          return null; }""")
        if inter:
            # 가로 낱말을 먼저 고른 뒤 교차 칸을 다시 탭 → 세로로 전환
            wA = st0['words'][inter['aid']]; p0 = wA['cells'][0]
            pg.locator('.cell[data-r="%d"][data-c="%d"]' % (p0['r'], p0['c'])).click()
            pg.wait_for_timeout(120)
            sA = pg.evaluate("CROSSWORD_APP.state().selected")
            pg.locator('.cell[data-r="%d"][data-c="%d"]' % (inter['r'], inter['c'])).click()
            pg.wait_for_timeout(120)
            sB = pg.evaluate("CROSSWORD_APP.state().selected")
            ck('교차 칸을 다시 탭하면 가로↔세로 열쇠 전환', sA == inter['aid'] and sB == inter['did'], (inter, sA, sB))
        else:
            ck('교차 칸 가로↔세로 전환(이 판에는 같은 번호 교차 칸 없음 — 생략)', True)

        # 오답 탭 반응
        before = pg.evaluate("CROSSWORD_APP.state()")
        curw = pg.evaluate("() => { const s=CROSSWORD_APP.state(), i=CROSSWORD_APP.info(); return i.words[s.selected].word; }")
        wrong = next(c for c in before['candidates'] if c != curw)
        pg.locator('.cand[data-word="%s"]' % wrong).click()
        pg.wait_for_timeout(60)
        has_wrong = pg.locator('.cand[data-word="%s"].wrong' % wrong).count() == 1
        pg.wait_for_timeout(420)
        used = pg.locator('.cand[data-word="%s"].used' % wrong).count() == 1
        st2 = pg.evaluate("CROSSWORD_APP.state()")
        ck('오답 탭 → 흔들림(wrong)→사용됨(used) 표시·오답 수 +1', has_wrong and used and st2['mistakes'] == before['mistakes'] + 1 and len(st2['solved']) == 0,
           (has_wrong, used, st2['mistakes']))
        pg.screenshot(path=SHOT + '/04-오답-직후.png')

        # 힌트 — 글자 1개 공개
        pg.locator('#btnHint').click()
        pg.wait_for_timeout(200)
        st3 = pg.evaluate("CROSSWORD_APP.state()")
        hinted = pg.locator('.cell.hinted').count()
        ck('힌트 → 글자 하나 공개·힌트 수 +1', st3['hints'] == 1 and len(st3['revealed']) >= 1 and hinted >= 1, (st3['hints'], st3['revealed'], hinted))
        pg.screenshot(path=SHOT + '/05-힌트.png')

        # 정답 탭 → 교차 칸 반영 + 자동 다음 문제
        sel_before = pg.evaluate("() => { const s=CROSSWORD_APP.state(), i=CROSSWORD_APP.info(); const w=i.words[s.selected]; return {id:s.selected, word:w.word, cells:w.cells}; }")
        # 교차하는 다른 낱말의 칸 하나를 기억
        cross_cell = pg.evaluate("""() => { const s=CROSSWORD_APP.state(), i=CROSSWORD_APP.info(); const w=i.words[s.selected];
          for (const p of w.cells){ const cl=i.cells[p.r][p.c]; const o = (w.dir==='across')?cl.down:cl.across; if (o!=null && o!==w.id) return {r:p.r,c:p.c, ch:cl.ch, other:i.words[o].word}; } return null; }""")
        pg.locator('.cand[data-word="%s"]' % sel_before['word']).click()
        pg.wait_for_timeout(120)
        txt = pg.locator('.cell[data-r="%d"][data-c="%d"] .ch' % (sel_before['cells'][0]['r'], sel_before['cells'][0]['c'])).inner_text()
        st4 = pg.evaluate("CROSSWORD_APP.state()")
        ck('정답 탭 → 칸이 채워지고 맞힌 낱말로 기록', sel_before['id'] in st4['solved'] and txt == sel_before['word'][0], (txt, sel_before, st4['solved']))
        if cross_cell:
            ctxt = pg.locator('.cell[data-r="%d"][data-c="%d"] .ch' % (cross_cell['r'], cross_cell['c'])).inner_text()
            ck('교차 칸 글자 반영 (%s ↔ %s)' % (sel_before['word'], cross_cell['other']), ctxt == cross_cell['ch'] and len(ctxt) == 1, (ctxt, cross_cell))
        pg.wait_for_timeout(600)
        st5 = pg.evaluate("CROSSWORD_APP.state()")
        ck('정답 뒤 아직 안 푼 다음 문제로 자동 이동', st5['selected'] != sel_before['id'] and st5['selected'] not in st5['solved'], (st5['selected'], st5['solved']))
        ck('진행 표시 1/8 갱신', pg.locator('#playProg').inner_text() == '1/8', pg.locator('#playProg').inner_text())
        pg.screenshot(path=SHOT + '/02b-플레이-한낱말-맞힘.png')

        # 전체 클리어까지
        guard = 0
        while guard < 20:
            guard += 1
            s = pg.evaluate("CROSSWORD_APP.state()")
            if s['finished']:
                break
            solve_current(pg)
        pg.wait_for_timeout(500)
        ck('스테이지 전체 클리어 → 클리어 팝업 표시', pg.locator('#mClear').is_visible() and pg.evaluate("CROSSWORD_APP.state().finished"))
        ck('클리어 팝업 — 제목·별점·통계·역사 해설', pg.locator('#clearTitle').inner_text().startswith('1판') and '★' in pg.locator('#clearStars').inner_text() and pg.locator('#clearSummary').inner_text().strip() != '' and pg.locator('#clearStats').inner_text().count('낱말') >= 1)
        ck('진행 표시 8/8', pg.locator('#playProg').inner_text() == '8/8', pg.locator('#playProg').inner_text())
        pg.screenshot(path=SHOT + '/03-클리어-화면.png')

        # 다음 스테이지
        next_txt = pg.locator('#btnNextStage').inner_text()
        pg.locator('#btnNextStage').click()
        pg.wait_for_timeout(500)
        ck('다음 스테이지 버튼 → 2판 시작', '삼국의 성장' in pg.locator('#playTitle').inner_text() and not pg.locator('#mClear').is_visible(), (next_txt, pg.locator('#playTitle').inner_text()))
        ck('2판 진행 0/8 · 보기 20개', pg.locator('#playProg').inner_text() == '0/8' and pg.locator('.cand').count() == 20)

        # 기록 저장 확인 + 선택 화면 복귀
        pg.locator('#btnBack').click()
        pg.wait_for_timeout(400)
        ck('뒤로 → 스테이지 선택 화면', pg.locator('#scr-select').is_visible())
        cleared = pg.locator('.stage-btn[data-stage="ancient-1"]').get_attribute('class') or ''
        ck('1판 카드가 클리어 표시', 'cleared' in cleared, cleared)
        prog = pg.evaluate("() => JSON.parse(localStorage.getItem('gamezone.crossword.v1') || '{}')")
        ck('localStorage 진행·별점 저장', 'ancient-1' in prog.get('stages', {}) and prog['stages']['ancient-1'].get('stars', 0) >= 1, prog)
        ck('전체 진행 표시 갱신', '1 / 15판 완료' in pg.locator('#totalText').inner_text(), pg.locator('#totalText').inner_text())

        # ── 전체화면 토글 ──
        print('\n[5] 전체화면 토글')
        pg.locator('.stage-btn[data-stage="ancient-1"]').click()
        pg.wait_for_timeout(400)
        ck('플레이 화면 진입 시 전체화면 유지', 'pfs-on' in pg.evaluate('document.documentElement.className'))
        pg.locator('#btnFullPlay').click()
        pg.wait_for_timeout(180)
        off = 'pfs-off' in pg.evaluate('document.documentElement.className')
        pg.locator('#btnFullPlay').click()
        pg.wait_for_timeout(180)
        on = 'pfs-on' in pg.evaluate('document.documentElement.className')
        ck('상단 전체화면 버튼 → 해제(pfs-off) → 복귀(pfs-on)', off and on, (off, on, pg.evaluate('document.documentElement.className')))
        reqfs = pg.evaluate('window.__reqFs || 0')
        ck('requestFullscreen() 호출 0회', reqfs == 0, reqfs)
        pg.locator('#btnBack').click()
        pg.wait_for_timeout(300)

        # ── 15판 모두 시작 가능 + 보드/보기 정상 ──
        print('\n[6] 15판 시작·렌더 확인')
        bad_stages = []
        bad_bg = []
        for st in j['stages']:
            pg.evaluate("id => CROSSWORD_APP.start(id)", st['id'])
            pg.wait_for_timeout(140)
            r = pg.evaluate("""() => { const i=CROSSWORD_APP.info(), s=CROSSWORD_APP.state();
              const bg = document.getElementById('playBg');
              return {cells:document.querySelectorAll('.cell.word').length, filled:i.words.reduce((a,w)=>a+w.len,0), cands:document.querySelectorAll('.cand').length,
                selected:s.selected, solved:s.solved.length, title:document.getElementById('playTitle').textContent,
                bgImg: getComputedStyle(bg).backgroundImage, bgOn: bg.classList.contains('has-bg')}; }""")
            if r['cands'] != 20 or r['selected'] < 0 or r['solved'] != 0 or r['cells'] < 8:
                bad_stages.append((st['id'], r))
            if ('bg/%s.webp' % st['id']) not in r['bgImg'] or not r['bgOn']:
                bad_bg.append((st['id'], r['bgImg'][:100]))
        ck('15판 모두 정상 시작 — 보기 20개·첫 문제 선택·진행 0', not bad_stages, bad_stages[:3])
        ck('15판 모두 — 플레이 배경 레이어가 그 판 일러스트(bg/{id}.webp)로 바뀜', not bad_bg, bad_bg[:3])
        for sid_shot in ('goryeo-2', 'joseon-early-2', 'modern-3'):
            pg.evaluate("id => CROSSWORD_APP.start(id)", sid_shot)
            pg.wait_for_timeout(320)
            pg.screenshot(path=SHOT + '/17-배경-플레이-%s.png' % sid_shot)
        pg.evaluate("() => { document.getElementById('btnBack').click(); }")
        pg.wait_for_timeout(250)

        # ── 레이아웃 (작은 폰·기본·큰 폰) ──
        print('\n[7] 레이아웃 — 작은 폰·기본·큰 화면')
        for (vw, vh) in ((360, 740), (390, 844), (412, 892)):
            pg.set_viewport_size({'width': vw, 'height': vh})
            pg.wait_for_timeout(200)
            for sid in ('ancient-1', 'joseon-early-2', 'joseon-late-2', 'modern-2'):
                pg.evaluate("id => CROSSWORD_APP.start(id)", sid)
                pg.wait_for_timeout(180)
                b = check_layout(pg, sid, vw, vh)
                if (vw, vh) == (390, 844) and sid == 'modern-2':
                    pg.screenshot(path=SHOT + '/07-가장-큰-판(11×10)-390x844.png')
                if (vw, vh) == (360, 740) and sid == 'modern-2':
                    pg.screenshot(path=SHOT + '/08-작은폰-360x740.png')
            pg.evaluate("() => { document.getElementById('btnBack').click(); }")
            pg.wait_for_timeout(150)
        pg.set_viewport_size({'width': 390, 'height': 844})
        pg.wait_for_timeout(200)

        # ── 콘솔/페이지 오류 ──
        print('\n[8] 오류 확인')
        bg_http_errs = [u for s, u in http_errs if '/crossword/bg/' in u]
        ck('배경 이미지 요청 404/오류 0건', len(bg_http_errs) == 0, bg_http_errs[:5])
        ck('로컬 자원 HTTP 오류 0건', len(http_errs) == 0, http_errs[:5])
        ck('페이지 오류(pageerror) 0건', len(page_errs) == 0, page_errs[:4])
        ck('콘솔 오류 0건 (외부 MQTT 연결 실패 제외)', len(console_errs) == 0, console_errs[:4])
        br.close()
    srv.shutdown()
    print('\n%s — %d/%d 통과' % ('전체 통과' if not FAIL else '실패: ' + ', '.join(FAIL), COUNT[0] - len(FAIL), COUNT[0]))
    sys.exit(1 if FAIL else 0)


if __name__ == '__main__':
    main()
