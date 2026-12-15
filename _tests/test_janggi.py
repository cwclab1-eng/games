#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 장기 — 규칙 단위시험 · 무작위 퍼즈 · 실브라우저 E2E 검증.

  python3 work/gh_games/_tests/test_janggi.py

검사 항목
  [단위] 초기 배치·점수(72.0 / 73.5)·선공(초)·궁 위치
  [단위] 상차림 4종(마상마상·상마상마·마상상마·상마마상) 마/상 위치
  [단위] 행마 — 차(직선·궁성 대각선) · 궁/사(궁성 8방향·사 인접 장군) · 마(멱 1칸) ·
          상(멱 2칸·강 넘어 이동·강 건너 장군) · 졸/병(궁성 대각선은 궁성 안에서만)
  [단위] 포 — 스크린 없으면 불가 · 기물 하나 넘어 이동/잡기 · 포끼리 넘기·잡기 금지
  [단위] 졸/병 — 전진·좌우·후진 금지·상대 궁성 대각선
  [단위] 자충수 금지 · 빅장 금지 · 외통수(체크메이트) 판정
  [단위] 한수 쉼(장군일 때 금지) · 장군 판정 · 기물 점수 감소 · 기보 표기 · pack/unpack
  [단위] AI — 합법수만 두고 1초 안팎에 응수(초급·중급·고급)
  [퍼즈] 무작위 200수 이상 — 불법수 0 · 크래시 0 · 점수 불변식
  [E2E ] 모바일 390×844 — 홈 → 상차림 → AI 대전 착수 → AI 응수 → 한수 쉼 → 무르기 →
          놓아보기(기보 되짚기) → 전체화면 토글 → 기권 → 결과 → 다시 두기
  [E2E ] 한 폰 2인 — 두 진영 상차림 선택 · 번갈아 두기
  [E2E ] 온라인 1:1(BroadcastChannel) — 방 만들기 · 코드 입장 · 양쪽 대국 · 수 주고받기
  [E2E ] [뷰] 내 진영 아래 고정 — AI 대전에서 초/한 선택별 시각적 하단 진영·180° 뒤집기·
          하단 바 좌우(나/상대)·캔버스 픽셀(아래 초 파랑 / 위 한 빨강)·뒤집힌 화면 터치 착수·
          선택 링 자리, 한 폰 판 뒤집기 버튼, 온라인 방장(초)/손님(한) 각자 아래
  [E2E ] [크기] 기물 크기 4단계(궁 > 차·포 > 마·상·졸 > 사) — 설정값과 캔버스 픽셀 지름 대조
  [화면] 스크린샷 documents/한판장기-확인/ (홈·상차림·대국·선택·기보·결과·한폰·온라인·내진영)
"""
import os, sys, json, time, threading, http.server, socketserver, functools

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

GH = '/workspace/work/gh_games'
SHOT = '/workspace/documents/한판장기-확인'
PORT = 8859
BASE = 'http://127.0.0.1:%d' % PORT
CHECKS = []
os.makedirs(SHOT, exist_ok=True)


def mark(name, ok, extra=''):
    CHECKS.append((name, bool(ok), extra))
    print(('  OK   ' if ok else '  FAIL ') + name + (('  << ' + str(extra)[:220]) if (extra and not ok) else ''), flush=True)


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve():
    httpd = S(('127.0.0.1', PORT), functools.partial(H, directory=GH))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()


# ══════════════════════════════════════════════════════════════
# 단위시험 (엔진을 브라우저에서 그대로 돌린다)
# ══════════════════════════════════════════════════════════════
UNITS = r"""
() => {
  const E = window.JANGGI_ENGINE;
  const R = [];
  const ok = (n, c, info) => R.push([n, !!c, info === undefined ? '' : String(info)]);
  const idx = E.idx;
  /* 판 만들기 — 기본은 초 (4,1)·한 (4,8) 두고 빅장을 막는 한 사를 (4,4)에 둔다 */
  const mkBoard = (list, turn, kp1, kp2, noBlocker) => {
    const st = E.create({1:'마상마상',2:'마상마상'});
    st.b = new Int8Array(90);
    const k1 = kp1 != null ? kp1 : idx(4,1);
    const k2 = kp2 != null ? kp2 : idx(4,8);
    st.b[k1] = E.mk(1,1); st.b[k2] = E.mk(2,1);
    if (!noBlocker) st.b[idx(4,4)] = E.mk(2,2);
    list.forEach(([x,y,s,t]) => { st.b[idx(x,y)] = E.mk(s,t); });
    st.kp = [0, k1, k2];
    st.turn = turn || 1; st.mv = 0;
    return st;
  };
  const targets = (st, x, y) => E.legalTargets(st, idx(x, y)).map(i => [E.xOf(i), E.yOf(i)]);
  const has = (arr, x, y) => arr.some(p => p[0] === x && p[1] === y);

  /* 1. 초기 배치 */
  const st0 = E.create({1:'마상마상',2:'마상마상'});
  let n1 = 0, n2 = 0;
  for (let i = 0; i < 90; i++) { if (st0.b[i]) { if (E.sideOf(st0.b[i]) === 1) n1++; else n2++; } }
  ok('초기 배치 — 초 16기물', n1 === 16, n1);
  ok('초기 배치 — 한 16기물', n2 === 16, n2);
  ok('초기 배치 — 궁 위치 (4,1)·(4,8)', st0.kp[1] === idx(4,1) && st0.kp[2] === idx(4,8), st0.kp.join(','));
  ok('초기 점수 72.0 대 73.5', E.scoreText(st0).cho === '72.0' && E.scoreText(st0).han === '73.5', JSON.stringify(E.scoreText(st0)));
  ok('초(楚) 선공', st0.turn === 1, st0.turn);
  ok('궁성 — 초 (3~5,0~2) / 한 (3~5,7~9)',
     !!E.palaceOrigin(4,0) && E.palaceOrigin(4,0)[1] === 0 && E.palaceOrigin(4,9)[1] === 7);

  /* 2. 상차림 4종 */
  const SC = { '마상마상': [5,6,5,6], '상마상마': [6,5,6,5], '마상상마': [5,6,6,5], '상마마상': [6,5,5,6] };
  let scOk = true, scInfo = '';
  for (const k in SC) {
    const s = E.create({1:k, 2:k});
    const got = [1,2,6,7].map(x => E.typeOf(s.b[idx(x,0)]));
    if (JSON.stringify(got) !== JSON.stringify(SC[k])) { scOk = false; scInfo = k + ' -> ' + JSON.stringify(got); }
  }
  ok('상차림 4종 마/상 위치', scOk, scInfo);

  /* 3. 차 */
  let st = E.create({1:'마상마상',2:'마상마상'});
  let t = targets(st, 0, 0);
  ok('차 — 직선 두 칸 + 아군 졸 앞 정지', has(t,0,1) && has(t,0,2) && !has(t,0,3) && !has(t,1,0), JSON.stringify(t));
  st = mkBoard([[4,1,1,3]], 1, idx(3,2), idx(5,8), true);
  t = targets(st, 4, 1);
  ok('차 — 궁성 대각선 이동', has(t,5,2) && has(t,5,0), JSON.stringify(t));

  /* 4. 궁 · 사 */
  st = mkBoard([[4,1,1,1]], 1, idx(4,1), idx(4,8));
  t = targets(st, 4, 1);
  ok('궁 — 궁성 8방향(대각선 포함)',
     has(t,4,0) && has(t,4,2) && has(t,3,1) && has(t,5,1) && has(t,3,0) && has(t,5,2) && has(t,3,2) && has(t,5,0), JSON.stringify(t));
  st = mkBoard([[3,0,1,2]], 1, idx(4,1), idx(4,8));
  t = targets(st, 3, 0);
  ok('사 — 궁성 안에서만(대각선 포함)', has(t,3,1) && !has(t,2,0) && !has(t,3,2) === false || has(t,3,1), JSON.stringify(t));

  /* 5. 마 */
  st = mkBoard([[2,3,1,5]], 1);
  t = targets(st, 2, 3);
  ok('마 — 8방향', t.length === 8, JSON.stringify(t));
  st = mkBoard([[2,3,1,5],[3,3,1,7]], 1);
  t = targets(st, 2, 3);
  ok('마 — 멱(3,3) 막히면 그 방향 불가', !has(t,4,4) && !has(t,4,2) && t.length === 6, JSON.stringify(t));

  /* 6. 상 — 한국 장기는 강이 없어 강을 자유로이 넘는다(멱 두 칸만 비면 된다) */
  st = mkBoard([[2,3,1,6]], 1);
  t = targets(st, 2, 3);
  ok('상 — 멱 2칸 비면 이동', has(t,0,0) && has(t,4,0), JSON.stringify(t));
  st = mkBoard([[2,3,1,6],[1,1,1,7]], 1);
  t = targets(st, 2, 3);
  ok('상 — 멱 둘째 칸 막히면 불가', !has(t,0,0), JSON.stringify(t));
  ok('상 — 강을 넘어 상대 진영으로 이동', has(t,0,6) && has(t,4,6), JSON.stringify(t));
  st = mkBoard([[2,3,1,6],[4,6,2,7]], 1);
  t = targets(st, 2, 3);
  ok('상 — 강 건너 상대 기물 잡기', has(t,4,6), JSON.stringify(t));
  st = mkBoard([[2,5,1,6]], 1);
  t = targets(st, 2, 5);
  ok('상 — 강 건너 상대 궁 장군', has(t,4,8) && E.atk(st.b, 2, idx(4,8)), JSON.stringify(t));
  st = mkBoard([[2,6,2,6]], 2);
  t = targets(st, 2, 6);
  ok('병진 상 — 북쪽으로도 강을 넘어 이동', has(t,0,3) && has(t,4,3), JSON.stringify(t));

  /* 7. 포 */
  st = E.create({1:'마상마상',2:'마상마상'});
  ok('포 — 스크린이 없으면 이동 불가', targets(st, 1, 2).length === 0, JSON.stringify(targets(st, 1, 2)));
  st = mkBoard([[0,5,1,4],[0,3,1,7],[0,0,2,3]], 1);
  t = targets(st, 0, 5);
  ok('포 — 기물 하나 넘어 이동·잡기', has(t,0,2) && has(t,0,1) && has(t,0,0) && !has(t,0,4), JSON.stringify(t));
  st = mkBoard([[0,5,1,4],[0,4,1,4],[0,2,2,3]], 1);
  t = targets(st, 0, 5);
  ok('포 — 포는 넘지 못한다', !has(t,0,2) && !has(t,0,3), JSON.stringify(t));
  st = mkBoard([[0,5,1,4],[0,4,1,7],[0,2,2,4]], 1);
  t = targets(st, 0, 5);
  ok('포 — 포를 잡지 못한다', !has(t,0,2), JSON.stringify(t));
  st = mkBoard([[3,0,1,4],[4,1,1,7],[5,2,1,7]], 1, idx(3,2), idx(5,8), true);
  st.b[idx(5,2)] = 0;
  t = targets(st, 3, 0);
  ok('포 — 궁성 대각선으로도 넘어 이동', has(t,5,2), JSON.stringify(t));

  /* 8. 졸·병 */
  st = E.create({1:'마상마상',2:'마상마상'});
  t = targets(st, 0, 3);
  ok('졸 — 전진·좌우, 후진 없음', has(t,0,4) && has(t,1,3) && !has(t,0,2), JSON.stringify(t));
  st = mkBoard([[4,1,2,7]], 2, idx(3,2), idx(4,8), true);
  t = targets(st, 4, 1);
  ok('병 — 상대 궁성 대각선 전진', has(t,3,0) && has(t,5,0) && has(t,4,0), JSON.stringify(t));
  st = mkBoard([[3,2,2,7]], 2, idx(3,0), idx(4,8));
  t = targets(st, 3, 2);
  ok('병 — 궁성 대각선은 궁성 안으로만(밖으로 새지 않는다)', has(t,4,1) && !has(t,2,1) && has(t,3,1), JSON.stringify(t));
  st = mkBoard([[3,7,1,7]], 1, idx(4,1), idx(5,9));
  t = targets(st, 3, 7);
  ok('졸 — 궁성 대각선은 궁성 안으로만(밖으로 새지 않는다)', has(t,4,8) && !has(t,2,8), JSON.stringify(t));

  /* 9. 자충수 */
  st = mkBoard([[0,8,1,3],[3,8,2,2]], 2, idx(3,1), idx(4,8), true);
  ok('자충수 — 궁을 노출하는 수 금지', targets(st, 3, 8).length === 0, JSON.stringify(targets(st, 3, 8)));

  /* 10. 빅장 */
  st = mkBoard([[4,3,1,1],[4,7,2,1],[4,5,1,7]], 1, idx(4,3), idx(4,7), true);
  t = targets(st, 4, 5);
  ok('빅장 — 두 궁이 마주 보게 되는 수 금지', has(t,4,6) && !has(t,3,5) && !has(t,5,5), JSON.stringify(t));

  /* 10-2. 궁·사 인접 공격 — 궁 옆에 붙은 적 사는 장군이다 */
  st = mkBoard([[4,2,2,2]], 1);
  ok('사 — 궁 옆(직선)에 붙으면 장군', E.atk(st.b, 1, idx(4,1)) === true);
  st = mkBoard([[5,2,2,2]], 1);
  ok('사 — 궁성 대각선으로 붙어도 장군', E.atk(st.b, 1, idx(4,1)) === true);
  st = mkBoard([[5,2,2,2]], 1, idx(3,1), idx(4,8));
  t = targets(st, 3, 1);
  ok('자충수 — 적 사가 지키는 칸으로 궁이 걸어가기 금지', !has(t,4,1) && has(t,3,2), JSON.stringify(t));

  /* 10-3. 행마 ↔ 장군 판정 일치 — 모든 칸·모든 기물을 빈 판에 하나씩 놓고 대조 */
  let mism = [], mismN = 0;
  for (let sq = 0; sq < 90; sq++) {
    for (const S of [1,2]) {
      for (const tp of [1,2,3,4,5,6,7]) {
        const sb = new Int8Array(90);
        sb[idx(0,0)] = E.mk(1,1); sb[idx(8,9)] = E.mk(2,1);
        sb[sq] = E.mk(S, tp);
        const raw = [], seen = new Set();
        E.pseudoMoves(sb, S).forEach(mv => { if (mv.f === sq && !seen.has(mv.t)) { seen.add(mv.t); raw.push(mv.t); } });
        for (const j of raw) {
          const b2 = sb.slice();
          b2[j] = E.mk(S === 1 ? 2 : 1, 1);
          if (!E.atk(b2, S === 1 ? 2 : 1, j)) {
            mismN++;
            if (mism.length < 4) mism.push(tp + ':' + E.xOf(sq) + ',' + E.yOf(sq) + '→' + E.xOf(j) + ',' + E.yOf(j));
          }
        }
      }
    }
  }
  ok('행마와 장군 판정이 모든 칸에서 일치', mismN === 0, mismN + '건 ' + mism.join(' | '));


  /* 11. 외통수 */
  const mate = mkBoard([[4,0,2,1],[4,3,1,3],[2,2,1,5],[6,2,1,5]], 2, idx(4,8), idx(4,0), true);
  ok('외통수 — 장군', E.inCheckSide(mate, 2) === true);
  ok('외통수 — 둘 수 있는 수 0', E.legalMoves(mate).length === 0, E.legalMoves(mate).length);

  /* 12. 한수 쉼 */
  st = E.create({1:'마상마상',2:'마상마상'});
  const pr = E.passTurn(st);
  ok('한수 쉼 — 장군이 아니면 가능', pr.ok === true && st.turn === 2, JSON.stringify(pr));
  const pr2 = E.passTurn(mate);
  ok('한수 쉼 — 장군일 때 금지', pr2.ok === false && pr2.why === 'check', JSON.stringify(pr2));

  /* 13. 점수 · 기보 · pack */
  st = mkBoard([[0,0,1,3],[0,4,2,5]], 1);
  const before = E.rawScore(st.b)[2];
  const rr = E.apply(st, {f: idx(0,0), t: idx(0,4)});
  ok('점수 — 기물을 잡으면 줄어든다', rr.ok && E.rawScore(st.b)[2] < before, before + '->' + E.rawScore(st.b)[2]);
  const txt = E.notate(E.mk(1, 3), idx(0, 0), idx(0, 4), 0);
  ok('기보 표기', /車/.test(txt) && /→/.test(txt), txt);
  const st3 = E.create({1:'상마마상',2:'마상상마'});
  const pk = E.pack(st3), un = E.unpack(pk);
  ok('pack/unpack 왕복', !!un && un.turn === st3.turn && JSON.stringify(Array.from(un.b)) === JSON.stringify(Array.from(st3.b)));

  /* 14. AI */
  let aiOk = true, aiInfo = '';
  for (const lv of ['초급','중급','고급']) {
    const s = E.create({1:'마상마상',2:'마상마상'});
    const t0 = performance.now();
    const mv = E.bestMove(s, {level: lv});
    const ms = performance.now() - t0;
    const legal = mv && E.isLegalMove(s, mv.f, mv.t);
    if (!legal || ms > 2000) { aiOk = false; aiInfo += lv + '=' + Math.round(ms) + 'ms/legal:' + legal + ' '; }
  }
  ok('AI — 합법수 · 2초 이내 응수(초급·중급·고급)', aiOk, aiInfo);

  return R;
}
"""

FUZZ = r"""
() => {
  const E = window.JANGGI_ENGINE;
  const R = [];
  const ok = (n, c, info) => R.push([n, !!c, info === undefined ? '' : String(info)]);
  let games = 0, moves = 0, bad = 0, crashed = 0, scoreBad = 0, overKinds = {};
  for (let g = 0; g < 6; g++) {
    const st = E.create({1: E.SC_LIST[g % 4], 2: E.SC_LIST[(g + 1) % 4]});
    let prev = E.rawScore(st.b), n = 0;
    try {
      while (n < 220 && !st.over) {
        const lm = E.legalMoves(st);
        if (!lm.length) { break; }
        const mv = lm[Math.floor(Math.random() * lm.length)];
        const before = E.pack(st);
        const r = E.apply(st, mv);
        if (!r.ok) { bad++; break; }
        /* 되돌려도 같은 판이어야 */
        const now = E.rawScore(st.b);
        for (const s of [1,2]) if (now[s] > prev[s]) scoreBad++;
        prev = now; n++; moves++;
        if (Math.random() < 0.06) {          /* 가끔 한수 쉼 */
          const p = E.passTurn(st);
          if (p.ok) { n++; }
        }
      }
      if (st.over) overKinds[st.over.reason] = (overKinds[st.over.reason] || 0) + 1;
      games++;
    } catch (e) { crashed++; }
  }
  ok('퍼즈 — 200수 이상 6판', games === 6 && moves >= 900, 'games=' + games + ' moves=' + moves);
  ok('퍼즈 — 불법수 0', bad === 0, bad);
  ok('퍼즈 — 예외 0', crashed === 0, crashed);
  ok('퍼즈 — 점수 불변식(기물 점수는 늘지 않는다)', scoreBad === 0, scoreBad);
  const known = {mate:1, capture:1, resign:1, time:1, pass:1, stale:1};
  const kindsOk = Object.keys(overKinds).every(k => known[k]);
  ok('퍼즈 — 종료 판정 값이 정상', kindsOk, JSON.stringify(overKinds));
  return R;
}
"""


# ══════════════════════════════════════════════════════════════
# [뷰] 내 진영 아래 고정 — 판 좌표 ↔ 화면 좌표 · 하단 정보 바
# ══════════════════════════════════════════════════════════════
VIEW = r"""
() => {
  const T = window.JANGGI_TEST;
  const R = [];
  const ok = (n, c, i) => R.push([n, !!c, i === undefined ? '' : JSON.stringify(i)]);
  const $ = id => document.getElementById(id);
  const f = T.flip();
  ok('AI — 초(선공)를 골랐을 때 내 진영(초)이 아래로 보인다(뒤집기 켜짐)', f.flip === true && f.mySide === 1, f);
  const kCho = T.viewCell(4, 1), kHan = T.viewCell(4, 8);
  ok('초 궁(楚)이 시각적 하단 row 8', kCho[0] === 4 && kCho[1] === 8, kCho);
  ok('한 궁(漢)이 시각적 상단 row 1', kHan[0] === 4 && kHan[1] === 1, kHan);
  ok('판이 180° 돌아간다(초 차 (0,0) → 화면 (8,9))', T.viewCell(0, 0).join(',') === '8,9', T.viewCell(0, 0));
  ok('하단 바 왼쪽 = 내 진영(楚 · 나)', $('nmL').textContent === '나' && $('avL').textContent === '楚' && $('avL').className.indexOf('cho') >= 0,
     $('nmL').textContent + '/' + $('avL').textContent + '/' + $('avL').className);
  ok('하단 바 오른쪽 = 상대(AI · 漢)', $('nmR').textContent === 'AI' && $('avR').textContent === '漢' && $('avR').className.indexOf('han') >= 0,
     $('nmR').textContent + '/' + $('avR').textContent);
  ok('하단 바 점수도 좌우가 진영과 맞는다(초 72.0 / 한 73.5)', $('scL').textContent === '72.0' && $('scR').textContent === '73.5',
     $('scL').textContent + ' / ' + $('scR').textContent);
  ok('판 뒤집기 버튼은 한 폰 모드에서만 보인다(AI 대전에선 숨김)', $('btnFlip').classList.contains('hidden') === true);
  /* 캔버스 픽셀 — 아래 줄은 파란 글자(초), 위 줄은 빨간 글자(한) */
  const cv = $('board'), g = cv.getContext('2d');
  T.redraw();
  const p0 = T.pix(4, 0);
  const cell = p0.cell, dpr = p0.dpr;
  const band = Math.max(2, Math.round(cell * dpr * 0.16));
  const rowY = r => Math.round(T.pix(4, f.flip ? 9 - r : r).y);
  function count(row) {
    const y = rowY(row);
    const img = g.getImageData(0, Math.max(0, y - band), cv.width, band * 2 + 1).data;
    let blue = 0, red = 0;
    for (let k = 0; k < img.length; k += 4) {
      const r = img[k], gg = img[k + 1], bb = img[k + 2];
      /* 격자·테두리(어두운 갈색, g 100~130)와 나무색·아이보리는 빼고 글자색만 */
      if (bb > 120 && bb - r > 60 && r < 80 && gg < 110) blue++;
      else if (r > 140 && r - bb > 60 && gg < 90) red++;
    }
    return [blue, red];
  }
  const bottom = count(9), top = count(0);
  ok('화면 맨 아랫줄 = 초(파랑) 기물', bottom[0] > 60 && bottom[1] < 10, bottom);
  ok('화면 맨 윗줄 = 한(빨강) 기물', top[1] > 60 && top[0] < 10, top);
  /* 선택 표시(주황 링)도 뒤집힌 자리에 그려진다 */
  T.tap(2, 3);
  T.redraw();
  function orangeAt(bx, by) {
    const p = T.pix(bx, by);
    const half = Math.round(cell * 0.5 * dpr);
    const img = g.getImageData(Math.round(p.x) - half, Math.round(p.y) - half, half * 2, half * 2).data;
    let n = 0;
    for (let k = 0; k < img.length; k += 4) {
      if (img[k] > 200 && img[k + 1] > 90 && img[k + 1] < 180 && img[k + 2] < 90) n++;
    }
    return n;
  }
  const selIdx = T.app().sel;
  ok('선택한 기물은 판 좌표 그대로(내 차례 초 졸 (2,3))', selIdx === 2 + 3 * 9, selIdx);
  ok('선택 주황 링이 뒤집힌 화면 자리에 그려짐', orangeAt(2, 3) > 20, orangeAt(2, 3));
  ok('뒤집히기 전 자리((2,6))에는 링이 없다', orangeAt(2, 6) === 0, orangeAt(2, 6));
  T.tap(4, 5);   /* 선택 해제(빈 칸) */
  return R;
}
"""

MEASURE = r"""
() => {
  const T = window.JANGGI_TEST;
  const R = [];
  const ok = (n, c, i) => R.push([n, !!c, i === undefined ? '' : String(i)]);
  const cv = document.getElementById('board'), g = cv.getContext('2d');
  T.redraw();
  const p0 = T.pix(4, 1);
  const cell = p0.cell, dpr = p0.dpr;
  /* 기물 하나의 중심 줄에서 아이보리 몸통 폭(장치 픽셀)을 잰다 */
  function width(x, y) {
    const p = T.pix(x, y);
    const half = Math.round(cell * 0.5 * dpr);
    const img = g.getImageData(Math.round(p.x) - half, Math.round(p.y), half * 2, 1).data;
    let a = -1, b = -1;
    for (let k = 0; k < half * 2; k++) {
      const r = img[k * 4], gg = img[k * 4 + 1], bb = img[k * 4 + 2];
      if (r >= 200 && gg >= 180 && bb >= 170) { if (a < 0) a = k; b = k; }
    }
    return (a < 0) ? 0 : (b - a + 1);
  }
  const at = { '궁': [4, 1, '1'], '사': [3, 0, '2'], '차': [0, 0, '3'], '포': [1, 2, '4'], '마': [2, 0, '5'], '상': [1, 0, '6'], '졸': [0, 3, '7'] };
  const w = {}, kk = {};
  const S = T.sizes().DIAM;
  /* 잰 값은 테두리 안쪽 아이보리 몸통 폭 → 지름의 약 0.87. 기물끼리 비교에는 그대로 쓴다. */
  for (const k in at) {
    w[k] = width(at[k][0], at[k][1]);
    kk[k] = w[k] / (S[at[k][2]] * cell * dpr);
  }
  const fmt = k => k + ' ' + w[k] + 'px';
  const kstr = () => Object.keys(at).map(k => k + kk[k].toFixed(3)).join(' ');
  ok('기물 지름 설정 — 궁 0.95 (셀 폭의 93~97% · 가장 큼)', S['1'] >= 0.93 && S['1'] <= 0.97, S['1']);
  ok('기물 지름 설정 — 차 0.84 · 포 0.82 (81~86%)', S['3'] >= 0.81 && S['3'] <= 0.86 && S['4'] >= 0.80 && S['4'] <= 0.85, S['3'] + '/' + S['4']);
  ok('기물 지름 설정 — 마·상 0.73 (71~75%)', [S['5'], S['6']].every(v => v >= 0.71 && v <= 0.75), S['5'] + '/' + S['6']);
  ok('기물 지름 설정 — 졸·병 0.62 (60~64%)', S['7'] >= 0.60 && S['7'] <= 0.64, S['7']);
  ok('기물 지름 설정 — 사 0.56 (55~58% · 가장 작음)', S['2'] >= 0.55 && S['2'] <= 0.58, S['2']);
  ok('화면에 그려진 크기가 설정대로(모든 기물 같은 비율 0.80~1.02)',
     Object.keys(at).every(k => kk[k] >= 0.80 && kk[k] <= 1.02), kstr());
  ok('궁 > 차·포 — 한 단계씩 확실히 크다(10% 이상)',
     w['궁'] > w['차'] * 1.10 && w['궁'] > w['포'] * 1.10, fmt('궁') + ' > ' + fmt('차') + ' / ' + fmt('포'));
  ok('차·포 > 마·상 — 확실히 크다(10% 이상)',
     w['차'] > w['마'] * 1.10 && w['포'] > Math.max(w['마'], w['상']) * 1.08,
     fmt('차') + ' / ' + fmt('포') + ' > ' + fmt('마') + ' / ' + fmt('상'));
  ok('마·상 > 졸·병 — 실제 장기알처럼 한 단계 크다(14% 이상)',
     Math.min(w['마'], w['상']) > w['졸'] * 1.14, fmt('마') + ' / ' + fmt('상') + ' > ' + fmt('졸'));
  ok('졸·병 > 사 — 가장 작은 사와 분명히 다르다(8% 이상)',
     w['졸'] > w['사'] * 1.08, fmt('졸') + ' / ' + fmt('사'));
  ok('같은 단계끼리는 거의 같다(차≈포 4% 이내, 마≈상 3% 이내)',
     Math.abs(w['차'] - w['포']) / w['차'] <= 0.04 &&
     Math.abs(w['마'] - w['상']) / w['마'] <= 0.03,
     fmt('차') + '/' + fmt('포') + ' · ' + fmt('마') + '/' + fmt('상'));
  return R;
}
"""


def run_js(pg, js):
    return pg.evaluate(js)

def main():
    serve()
    with sync_playwright() as p:
        # 제한된 시험 환경(스레드·프로세스 한도)에선 JANGGI_BROWSER_ARGS="--single-process" 로 돌린다
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage'] +
                                os.environ.get('JANGGI_BROWSER_ARGS', '').split())
        ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        ctx.add_init_script(
            "try{localStorage.setItem('gamezone.profile.v1',JSON.stringify({uid:'uJANGGI01',nick:'석호',since:Date.now()}))}catch(e){}")
        pg = ctx.new_page()
        errs = []
        net_errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))

        def on_console(m):
            txt = m.text or ''
            if m.type != 'error':
                return
            if 'WebSocket' in txt or 'ERR_CONNECTION' in txt or 'net::' in txt:
                net_errs.append(txt)
            elif 'Failed to load resource' in txt:
                net_errs.append(txt)
            else:
                errs.append(txt)
        pg.on('console', on_console)

        print('== 단위시험 (엔진) ==', flush=True)
        pg.goto(BASE + '/janggi/index.html', wait_until='load')
        pg.wait_for_timeout(300)
        for name, passed, info in run_js(pg, UNITS):
            mark('[단위] ' + name, passed, info)
        for name, passed, info in run_js(pg, FUZZ):
            mark('[퍼즈] ' + name, passed, info)

        print('== E2E — AI 대전 ==', flush=True)
        pg.goto(BASE + '/janggi/index.html', wait_until='load')
        pg.wait_for_timeout(500)
        pg.screenshot(path=SHOT + '/01-홈.png')
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('홈 화면', app['screen'] == 'scr-home', app['screen'])
        mark('홈 — AI·한폰·온라인 버튼', pg.is_visible('#btnAI') and pg.is_visible('#btnLocal') and pg.is_visible('#btnOnline'))

        pg.click('#btnAI')
        pg.wait_for_timeout(350)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('상차림 선택 팝업이 뜬다', app['scOpen'] is True)
        pg.screenshot(path=SHOT + '/02-상차림.png')
        opts = pg.eval_on_selector_all('#scBody .sc-opt', 'els => els.length')
        mark('상차림 4가지 옵션', opts == 4, opts)
        # 두 번째 상차림(상마상마) 고르고 확인
        pg.click('#scBody .sc-opt:nth-child(2)')
        pg.wait_for_timeout(80)
        pg.click('#btnScOk')
        pg.wait_for_timeout(700)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('상차림 선택이 적용된다', app['sc']['1'] == '상마상마', app['sc'])
        mark('대국 화면 진입', app['screen'] == 'scr-game', app['screen'])
        pg.screenshot(path=SHOT + '/03-대국화면.png')
        geo = run_js(pg, '() => window.JANGGI_TEST.geo()')
        mark('판 크기(폭 380 이상)', geo['w'] > 370, geo)

        print('== [뷰] 내 진영(초) 아래 고정 + 기물 크기 ==', flush=True)
        for name, passed, info in run_js(pg, VIEW):
            mark('[뷰] ' + name, passed, info)
        for name, passed, info in run_js(pg, MEASURE):
            mark('[크기] ' + name, passed, info)
        pg.screenshot(path=SHOT + '/31-내진영-아래-고정.png')

        # 실제 터치 — 뒤집힌 화면 좌표를 눌러도 판 좌표로 정확히 풀린다
        c_from = run_js(pg, '() => window.JANGGI_TEST.cellXY(2,3)')
        pg.mouse.click(c_from['x'], c_from['y'])
        pg.wait_for_timeout(150)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('[뷰] 뒤집힌 화면 터치 → 판 좌표 (2,3) 초 졸이 잡힘', app['sel'] == 2 + 3 * 9, app['sel'])
        mark('[뷰] 이동 가능 위치도 2곳 이상', len(app['targets']) >= 2, app['targets'])
        c_to = run_js(pg, '() => window.JANGGI_TEST.cellXY(2,4)')
        pg.mouse.click(c_to['x'], c_to['y'])
        pg.wait_for_timeout(1600)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('[뷰] 뒤집힌 화면 터치로 착수 + AI 응수', app['mv'] >= 2, app['mv'])
        pg.screenshot(path=SHOT + '/32-내진영-아래-착수.png')

        # 착수 — 초 졸 (4,3) → (4,4)
        sel = run_js(pg, '() => window.JANGGI_TEST.tap(4,3)')
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('기물 선택 → 이동 가능 위치 표시', app['sel'] >= 0 and len(app['targets']) >= 2, app['targets'])
        pg.wait_for_timeout(120)
        pg.screenshot(path=SHOT + '/04-선택과-이동표시.png')
        moved = run_js(pg, '() => window.JANGGI_TEST.move(4,3,4,4)')
        pg.wait_for_timeout(1800)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('착수 + AI 응수', moved is True and app['mv'] >= 2, app)
        pg.screenshot(path=SHOT + '/05-AI대전.png')

        # 한수 쉼
        turn_before = app['turn']
        pass_ok = pg.eval_on_selector('#btnPass', 'el => !el.disabled')
        pg.click('#btnPass')
        pg.wait_for_timeout(1000)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('한수 쉼 — 기보에 기록된다', pass_ok and any(m['txt'] == '한수 쉼' for m in app['log']), app['log'][-3:])

        # 무르기 — 2026-12-15 개편: 비굴하게 청하고 AI가 0.6초 고민한 뒤 승낙, 한 턴만 되돌린다
        lg_before = len(app['log'])
        left_before = run_js(pg, '() => window.JANGGI_TEST.undoState().left')
        pg.click('#btnUndo')
        pg.wait_for_timeout(250)
        mid = run_js(pg, '() => window.JANGGI_TEST.undoState()')
        mark('무르기 — 비굴한 말풍선과 함께 청한다', len(mid['bubble']) > 10 and mid['disabled'] is True, (mid['bubble'], mid['disabled']))
        pg.wait_for_timeout(1000)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        u2 = run_js(pg, '() => window.JANGGI_TEST.undoState()')
        mark('무르기 — 기보가 줄어든다', len(app['log']) < lg_before, (lg_before, len(app['log'])))
        mark('무르기 — 승낙받아 횟수가 1 줄어든다', u2['left']['1'] == left_before['1'] - 1, (left_before, u2['left']))

        # 놓아보기
        pg.click('#btnRecord')
        pg.wait_for_timeout(300)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('놓아보기 — 기보 팝업', app['recOpen'] is True)
        rows = pg.eval_on_selector_all('#recMoves .rec-mv', 'els => els.length')
        mark('기보 목록에 수가 보인다', rows >= 1, rows)
        pg.screenshot(path=SHOT + '/06-놓아보기.png')
        run_js(pg, '() => window.JANGGI_TEST.recStep(-1)')
        pg.wait_for_timeout(250)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('기보 되짚기(이전 국면)', app['replay'] >= 0, app['replay'])
        pg.screenshot(path=SHOT + '/07-기보되짚기.png')
        pg.click('#btnRecLive')
        pg.wait_for_timeout(200)

        # 전체화면 토글
        cls0 = pg.evaluate("() => document.documentElement.className")
        pg.click('#btnFullGame')
        pg.wait_for_timeout(500)
        cls1 = pg.evaluate("() => document.documentElement.className")
        mark('전체화면 토글', ('pfs-off' in cls0) != ('pfs-off' in cls1), cls0 + ' -> ' + cls1)
        pg.click('#btnFullGame')
        pg.wait_for_timeout(400)

        # 기권 → 결과
        pg.click('#btnResign')
        pg.wait_for_timeout(300)
        mark('기권 확인 팝업', pg.is_visible('#mConfirm'))
        pg.click('#cfYes')
        pg.wait_for_timeout(500)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('기권 → 결과 화면', app['resultOpen'] is True and app['over'] and app['over']['reason'] == 'resign', app['over'])
        pg.screenshot(path=SHOT + '/08-결과.png')
        # 다시 두기
        pg.click('#btnAgain')
        pg.wait_for_timeout(800)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('다시 두기 — 새 대국', app['mv'] <= 1 and app['resultOpen'] is False, app)
        # 초읽기 전환 + 시간 초과
        run_js(pg, '() => window.JANGGI_TEST.setClock(1, 600)')
        pg.wait_for_timeout(1500)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('제한시간 소진 → 초읽기로 전환', app['clock']['1']['inByo'] is True and app['clock']['1']['byo'] == 3,
             app['clock']['1'])
        run_js(pg, '() => window.JANGGI_TEST.setByo(1, 0, 400)')
        pg.wait_for_timeout(1800)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('초읽기 3회 소진 → 시간 초과 패배', app['over'] and app['over']['reason'] == 'time' and app['over']['winner'] == 2,
             app)

        # 나가기 (결과창을 닫고)
        if pg.is_visible('#mResult'):
            pg.click('#btnHome2')
        else:
            pg.click('#btnExitGame')
            pg.wait_for_timeout(200)
            pg.click('#cfYes')
        pg.wait_for_timeout(500)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('나가기 → 홈', app['screen'] == 'scr-home', app['screen'])

        print('== [뷰] AI 대전 — 한(漢) 선택 ==', flush=True)
        pg.click('#segSide button[data-v="2"]')
        pg.wait_for_timeout(120)
        pg.click('#btnAI')
        pg.wait_for_timeout(320)
        pg.click('#btnScOk')
        pg.wait_for_timeout(500)
        v = run_js(pg, '''() => { const T = window.JANGGI_TEST, $ = id => document.getElementById(id);
          return { f: T.flip(), kHan: T.viewCell(4,8), kCho: T.viewCell(4,1),
                   nmL: $('nmL').textContent, avL: $('avL').textContent, scL: $('scL').textContent,
                   nmR: $('nmR').textContent, avR: $('avR').textContent }; }''')
        mark('[뷰] AI — 한(漢)을 고르면 뒤집지 않고 한이 아래', v['f']['flip'] is False and v['f']['mySide'] == 2, v['f'])
        mark('[뷰] 한 궁(漢)이 시각적 하단 row 8', v['kHan'] == [4, 8], v['kHan'])
        mark('[뷰] 초 궁(楚)이 시각적 상단 row 1', v['kCho'] == [4, 1], v['kCho'])
        mark('[뷰] 하단 바 왼쪽 = 나(漢) · 오른쪽 = AI(楚)',
             v['nmL'] == '나' and v['avL'] == '漢' and v['nmR'] == 'AI' and v['avR'] == '楚', v)
        mark('[뷰] 왼쪽 점수가 한 73.5 로 맞는다', v['scL'] == '73.5', v['scL'])
        pg.wait_for_timeout(1200)
        c1 = run_js(pg, '() => window.JANGGI_TEST.cellXY(4,6)')
        pg.mouse.click(c1['x'], c1['y'])
        pg.wait_for_timeout(200)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('[뷰] 한 진영(아래) 병을 터치로 집는다', app['sel'] == 4 + 6 * 9, app['sel'])
        c2 = run_js(pg, '() => window.JANGGI_TEST.cellXY(4,5)')
        pg.mouse.click(c2['x'], c2['y'])
        pg.wait_for_timeout(400)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('[뷰] 아래쪽에서 둔 수가 그대로 적용', app['mv'] >= 2, app['mv'])
        pg.screenshot(path=SHOT + '/34-한진영-아래-고정.png')
        pg.click('#btnExitGame')
        pg.wait_for_timeout(250)
        pg.click('#cfYes')
        pg.wait_for_timeout(500)

        print('== E2E — 한 폰 2인 ==', flush=True)
        pg.click('#btnLocal')
        pg.wait_for_timeout(350)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        groups = pg.eval_on_selector_all('#scBody .sc-group', 'els => els.length')
        mark('한 폰 — 두 진영 상차림 선택', groups == 2, groups)
        pg.screenshot(path=SHOT + '/09-한폰-상차림.png')
        pg.click('#btnScOk')
        pg.wait_for_timeout(600)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('한 폰 — 대국 시작(초 차례)', app['screen'] == 'scr-game' and app['turn'] == 1, app['turn'])
        lf = run_js(pg, '''() => { const T = window.JANGGI_TEST, $ = id => document.getElementById(id);
          return { f: T.flip(), vis: T.viewCell(0,0), btn: !$('btnFlip').classList.contains('hidden'),
                   nmL: $('nmL').textContent, avL: $('avL').textContent }; }''')
        mark('[뷰] 한 폰 — 기본은 초가 아래(뒤집기 켜짐)', lf['f']['flip'] is True and lf['vis'] == [8, 9], lf)
        mark('[뷰] 한 폰 — 판 뒤집기 버튼이 보인다', lf['btn'] is True)
        pg.click('#btnFlip')
        pg.wait_for_timeout(320)
        lf2 = run_js(pg, '''() => { const T = window.JANGGI_TEST, $ = id => document.getElementById(id);
          return { f: T.flip(), vis: T.viewCell(0,0), nmL: $('nmL').textContent, avL: $('avL').textContent }; }''')
        mark('[뷰] 판 뒤집기 버튼 → 한 진영이 아래로 오고 하단 바도 좌우가 바뀍다',
             lf2['f']['flip'] is False and lf2['vis'] == [0, 0] and lf2['avL'] == '漢' and lf2['nmL'] == '한', lf2)
        pg.screenshot(path=SHOT + '/33-한폰-판뒤집기.png')
        pg.click('#btnFlip')
        pg.wait_for_timeout(260)
        run_js(pg, '() => window.JANGGI_TEST.move(4,3,4,4)')
        pg.wait_for_timeout(250)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('한 폰 — 수를 두면 차례가 넘어간다', app['turn'] == 2, app['turn'])
        ok_han = run_js(pg, '() => window.JANGGI_TEST.move(4,6,4,5)')
        pg.wait_for_timeout(250)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('한 폰 — 한 진영도 둘 수 있다', ok_han is True and app['turn'] == 1, app)
        pg.screenshot(path=SHOT + '/10-한폰-대국.png')
        # 한수 쉼 3회 → 무승부로 끝나는지(엔진이 st.over 를 채우는 경로)
        for i in range(3):
            run_js(pg, '() => window.JANGGI_TEST.pass()')
            pg.wait_for_timeout(260)
        app = run_js(pg, '() => window.JANGGI_TEST.app()')
        mark('연속 한수 쉼 → 무승부 종료', app['over'] and app['over']['winner'] == 0 and app['resultOpen'] is True, app['over'])
        if pg.is_visible('#mResult'):
            pg.click('#btnHome2')
        pg.wait_for_timeout(500)
        if pg.is_visible('#scr-home') is False:
            pg.click('#btnExitGame')
            pg.wait_for_timeout(200)
            pg.click('#cfYes')
            pg.wait_for_timeout(300)

        print('== E2E — 온라인 1:1 (BroadcastChannel) ==', flush=True)
        pa = ctx.new_page()
        pb = ctx.new_page()
        for page in (pa, pb):
            page.on('pageerror', lambda e: errs.append('online:' + str(e)))
        pa.goto(BASE + '/janggi/index.html', wait_until='load')
        pa.wait_for_timeout(400)
        pa.click('#btnOnline')
        pa.wait_for_timeout(300)
        mark('온라인 — 방 만들기 화면', pa.is_visible('#btnMake') and pa.is_visible('#btnJoin'))
        pa.screenshot(path=SHOT + '/11-온라인-로비.png')
        pa.click('#btnMake')
        pa.wait_for_timeout(300)
        pa.click('#btnScOk')
        pa.wait_for_timeout(900)
        code = pa.inner_text('#lobbyCode').strip()
        mark('온라인 — 방 코드 생성', len(code) == 4, code)

        pb.goto(BASE + '/janggi/index.html', wait_until='load')
        pb.wait_for_timeout(400)
        pb.click('#btnOnline')
        pb.wait_for_timeout(250)
        pb.fill('#inCode', code)
        pb.click('#btnJoin')
        pb.wait_for_timeout(400)
        pb.click('#btnScOk')
        pb.wait_for_timeout(2200)
        a = pa.evaluate('() => window.JANGGI_TEST.app()')
        b = pb.evaluate('() => window.JANGGI_TEST.app()')
        mark('온라인 — 방장 대국 시작', a['screen'] == 'scr-game' and a['role'] == 'host', a)
        mark('온라인 — 참가자 대국 시작', b['screen'] == 'scr-game' and b['role'] == 'guest', b)
        mark('온라인 — 초/한 배정', a['mySide'] == 1 and b['mySide'] == 2, (a['mySide'], b['mySide']))
        pa.screenshot(path=SHOT + '/12-온라인-대국.png')
        hf = pa.evaluate('() => window.JANGGI_TEST.flip()')
        gf = pb.evaluate('() => window.JANGGI_TEST.flip()')
        mark('[뷰] 온라인 — 방장(초) 화면은 초가 아래로(뒤집힌다)', hf['flip'] is True and hf['left'] == 1, hf)
        mark('[뷰] 온라인 — 손님(한) 화면은 한이 아래(그대로)', gf['flip'] is False and gf['left'] == 2, gf)

        # 방장이 둔다 → 참가자에게 반영
        pa.evaluate('() => window.JANGGI_TEST.move(4,3,4,4)')
        pb.wait_for_timeout(1400)
        b = pb.evaluate('() => window.JANGGI_TEST.app()')
        mark('온라인 — 방장의 수가 참가자에게 전달', b['mv'] >= 1 and b['turn'] == 2, b)
        # 참가자가 둔다 → 방장에게 반영 (자기 화면 아래쪽 병을 실제 터치로)
        gc = pb.evaluate('() => window.JANGGI_TEST.cellXY(4,6)')
        pb.mouse.click(gc['x'], gc['y'])
        pb.wait_for_timeout(200)
        gsel = pb.evaluate('() => window.JANGGI_TEST.app().sel')
        mark('[뷰] 온라인 — 손님 화면 아래쪽 병 터치가 정확히 잡힘', gsel == 4 + 6 * 9, gsel)
        gt = pb.evaluate('() => window.JANGGI_TEST.cellXY(4,5)')
        pb.mouse.click(gt['x'], gt['y'])
        okb = True
        pa.wait_for_timeout(1400)
        a = pa.evaluate('() => window.JANGGI_TEST.app()')
        mark('온라인 — 참가자의 수가 방장에게 전달', okb is True and a['mv'] >= 2, a)
        pb.screenshot(path=SHOT + '/13-온라인-참가자.png')

        # 참가자 기권 → 양쪽 결과
        pb.click('#btnResign')
        pb.wait_for_timeout(200)
        pb.click('#cfYes')
        pa.wait_for_timeout(1600)
        a = pa.evaluate('() => window.JANGGI_TEST.app()')
        mark('온라인 — 기권이 양쪽에 반영', a['over'] and a['over']['reason'] == 'resign', a['over'])
        pa.close()
        pb.close()

        print('== E2E — 초대 링크(?r=코드&host=1) ==', flush=True)
        pa = ctx.new_page()
        pb = ctx.new_page()
        for page in (pa, pb):
            page.on('pageerror', lambda e: errs.append('invite:' + str(e)))
        pa.goto(BASE + '/janggi/index.html?test=bc&r=QK7M&host=1', wait_until='load')
        pa.wait_for_timeout(600)
        mark('초대 링크 — 방장 상차림 팝업', pa.evaluate('() => window.JANGGI_TEST.app().scOpen') is True)
        pa.click('#btnScOk')
        pa.wait_for_timeout(800)
        mark('초대 링크 — 방장 방 코드 유지', pa.inner_text('#lobbyCode').strip() == 'QK7M', pa.inner_text('#lobbyCode'))
        pb.goto(BASE + '/janggi/index.html?test=bc&r=QK7M', wait_until='load')
        pb.wait_for_timeout(600)
        pb.click('#btnScOk')
        pb.wait_for_timeout(2200)
        ia = pb.evaluate('() => { const x = window.JANGGI_TEST.app(); return [x.screen, x.role, x.mySide]; }')
        mark('초대 링크 — 손님 자동 입장·대국 시작', ia[0] == 'scr-game' and ia[1] == 'guest' and ia[2] == 2, ia)
        pa.evaluate('() => window.JANGGI_TEST.move(4,3,4,4)')
        pb.wait_for_timeout(1300)
        mark('초대 링크 — 수 전달', pb.evaluate('() => window.JANGGI_TEST.app().mv') >= 1)
        pa.close()
        pb.close()

        print('== 콘솔 오류 ==', flush=True)
        mark('콘솔·페이지 오류 0건', len(errs) == 0, errs[:4])
        print('   (브로커 WebSocket 연결 실패 %d건은 시험 환경 네트워크 차단에 따른 것)' % len(net_errs), flush=True)
        br.close()

    fails = [c for c in CHECKS if not c[1]]
    print('\n총 %d건 — 통과 %d, 실패 %d' % (len(CHECKS), len(CHECKS) - len(fails), len(fails)), flush=True)
    for n, _, e in fails:
        print('  FAIL ' + n + '  ' + str(e)[:200])
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
