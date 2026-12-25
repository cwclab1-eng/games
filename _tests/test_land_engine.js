/* 한판 땅따먹기 — engine.js 단위 테스트 (Node)
   실행: node work/gh_games/_tests/test_land_engine.js
   검증: ① 경계 닫기 → 보스 없는 쪽만 정확히 점령(BFS 불변식)
        ② 보스가 있는 쪽 미점령 유지
        ③ 트레일 피격 시 라이프 감소 & 트레일 깨끗이 제거 (+ 보호막)
        ④ 80% 클리어 / 90% S / 100% PERFECT 판정 (+보스 포획 100%)
        ⑤ 10스테이지 초기화·아이템·타이머·리셋·분열·퍼즈 무오류
*/
'use strict';
/* 브라우저(Playwright)에서 add_script_tag 로도 돌릴 수 있다 — Node 가 없어도 검증 가능 */
const E = (typeof window !== 'undefined' && window.LandEngine)
  ? window.LandEngine
  : require(require('path').join(__dirname, '..', 'land', 'engine.js'));
const { W, H, STATES: S } = E;

let pass = 0, fail = 0;
const fails = [];
function ck(name, ok, extra) {
  if (ok) { pass++; }
  else { fail++; fails.push(name); console.log('  ✗ ' + name + (extra !== undefined ? '  << ' + JSON.stringify(extra).slice(0, 300) : '')); }
}
function section(t) { console.log('\n[' + t + ']'); }
function idx(x, y) { return y * W + x; }

/* 플레이어를 경계 따라 이동시킨다 (한 칸씩) */
function walk(g, dir, n) {
  let moved = 0;
  for (let i = 0; i < n; i++) { if (!g.stepDir(dir)) break; moved++; }
  return moved;
}
/* 아래쪽에 빈 사각형(보스 없음)을 그려 닫는다: 내부 x0+1..x1-1 · y topY+1..H-2,
   트레일: (x1+1,119)에서 위로 → 윗줄 topY → 왼쪽 x0 → 아래 y=118 → 오른쪽 x1 → (x1,119) 닫힘 */
function drawBottomRect(g, x0, x1, topY) {
  const p = g.player;
  if (p.x > x1 + 1) walk(g, 'left', p.x - (x1 + 1));
  else if (p.x < x1 + 1) walk(g, 'right', (x1 + 1) - p.x);
  walk(g, 'up', (H - 1) - topY);
  walk(g, 'left', (x1 + 1) - x0);
  walk(g, 'down', (H - 2) - topY);
  walk(g, 'right', x1 - x0);
  walk(g, 'down', 1);
}

function countStates(g) {
  const c = [0, 0, 0, 0];
  for (let i = 0; i < g.grid.length; i++) c[g.grid[i]]++;
  return c;
}

/* ───── ① 초기화 ───── */
section('① 10스테이지 초기화');
ck('스테이지 10개', E.STAGES.length === 10, E.STAGES.length);
ck('이름 10개 모두 다름', new Set(E.STAGES.map(s => s.name)).size === 10);
ck('격자 160×120', W === 160 && H === 120);
for (let si = 0; si < E.STAGES.length; si++) {
  const g = E.createGame(si, { seed: 1000 + si });
  const st = E.STAGES[si];
  let ok = true;
  // 테두리 = 2, 안쪽 = 0
  for (let x = 0; x < W; x++) { if (g.grid[idx(x, 0)] !== S.BORDER || g.grid[idx(x, H - 1)] !== S.BORDER) ok = false; }
  for (let y = 0; y < H; y++) { if (g.grid[idx(0, y)] !== S.BORDER || g.grid[idx(W - 1, y)] !== S.BORDER) ok = false; }
  let innerEmpty = true;
  for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) if (g.grid[idx(x, y)] !== S.EMPTY) innerEmpty = false;
  ck('S' + st.id + ' 초기 격자 (테두리 2 · 내부 0)', ok && innerEmpty);
  ck('S' + st.id + ' 시작 위치(하단 테두리)·라이프 3·점령률 0', g.player.x === 80 && g.player.y === 119 && g.lives === 3 && g.percent === 0 && g.claimed === 0 && g.status === 'playing');
  const b = g.bosses[0];
  ck('S' + st.id + ' 주 보스 1마리 · 미점령 영역 안', g.bosses.length === 1 && g.grid[idx(Math.floor(b.x), Math.floor(b.y))] === S.EMPTY && b.r === st.bossR);
  ck('S' + st.id + ' 부하 몹 수', g.minions.length === st.minions.border + st.minions.wander, g.minions.length);
  ck('S' + st.id + ' 타이머 = ' + st.time + 'ms', g.timeLeft === st.time && g.timeTotal === st.time);
}

/* ───── ② 경계 닫기 → 보스 없는 쪽만 점령 ───── */
section('② 트레일 닫기 — BFS 플러드 필 불변식');
{
  const g = E.createGame(0, { seed: 42 });
  const before = countStates(g);
  drawBottomRect(g, 30, 79, 104);
  const p = g.player;
  ck('닫힘 후 그리기 종료 · 플레이어는 아래 테두리(79,119) 위(안전한 1/2)', !p.drawing && p.x === 79 && p.y === 119 && (g.gridAt(p.x, p.y) === S.BORDER || g.gridAt(p.x, p.y) === S.CLAIMED), { x: p.x, y: p.y, s: g.gridAt(p.x, p.y) });
  ck('트레일(3) 모두 제거', countStates(g)[S.TRAIL] === 0);
  ck('닫힌 사각형 안(50,110) = 점령(1)', g.gridAt(50, 110) === S.CLAIMED);
  ck('사각형 모서리 안(31,117) = 점령(1)', g.gridAt(31, 117) === S.CLAIMED);
  ck('사각형 바로 위(50,103)·먼 위쪽(50,80) = 미점령(0)', g.gridAt(50, 103) === S.EMPTY && g.gridAt(50, 80) === S.EMPTY);
  ck('보스 자리(80,48) = 미점령 유지', g.gridAt(Math.floor(g.bosses[0].x), Math.floor(g.bosses[0].y)) === S.EMPTY);
  ck('점령된 사각형 변 = 경계(2)', g.gridAt(80, 110) === S.BORDER && g.gridAt(50, 104) === S.BORDER && g.gridAt(30, 110) === S.BORDER);
  ck('바깥 테두리 중 점령에 맞닿은 아래 줄은 점령(1)으로 다듬어짐', g.gridAt(50, 119) === S.CLAIMED && g.gridAt(20, 119) === S.BORDER);
  const after = countStates(g);
  ck('점령 칸 수 = 실제 1 상태 칸 수', g.claimed === after[S.CLAIMED], { claimed: g.claimed, c1: after[S.CLAIMED] });
  ck('점령률 = 점령 칸/전체(19200)', Math.abs(g.percent - g.claimed / 192) < 1e-6, g.percent);
  ck('사각형 내부(49×13=637) 이상 점령', g.claimed >= 637, g.claimed);
  ck('점령 전(테두리 556칸) 대비 줄어든 미점령', after[S.EMPTY] < before[S.EMPTY]);
  ck('상태는 아직 playing · 클리어 아님', g.status === 'playing');

  // 뾰족한 왕복(아무것도 감싸지 않음) → 미점령 복귀: (80,119)→위로 경계 기둥(x=80) 따라 (80,104) → 위 (80,103) 진출 → 아래로 되돌아 닫힘
  g.stepDir('right');                       // (80,119) 경계
  walk(g, 'up', 15);                        // (80,104) 경계 기둥
  ck('경계 기둥 위 이동(그리기 아님)', g.player.x === 80 && g.player.y === 104 && !g.player.drawing && g.gridAt(80, 110) === S.BORDER, { x: g.player.x, y: g.player.y, d: g.player.drawing });
  const c0 = g.claimed, e0 = countStates(g)[S.EMPTY];
  g.stepDir('up');                          // (80,103) 0 → 트레일 시작
  ck('진출 시작', g.player.drawing === true && g.gridAt(80, 103) === S.TRAIL);
  g.stepDir('down');                        // (80,104) 경계 → 닫힘
  ck('감싸지 않은 왕복 트레일 → 점령 증가 없음', g.claimed === c0, { c0, c: g.claimed });
  ck('왕복 트레일 칸은 미점령(0)으로 복귀', g.gridAt(80, 103) === S.EMPTY && countStates(g)[S.TRAIL] === 0 && countStates(g)[S.EMPTY] === e0, { s: g.gridAt(80, 103), e: countStates(g)[S.EMPTY], e0 });
}

/* ───── ③ 보스가 있는 영역은 남고, 없는 영역만 ───── */
section('③ 보스가 있는 쪽 미점령 유지');
{
  const g = E.createGame(1, { seed: 7 });
  // 왼쪽 테두리에서 2칸 안쪽(x=2)을 따라 위로 그어 왼쪽 띠(x=1..2, 보스 없음)를 자른다.
  // 보스(80,48)는 오른쪽 → 오른쪽은 미점령 유지
  walk(g, 'left', 77);                 // (80,119) → (3,119) 아래 테두리
  ck('아래 테두리 따라 왼쪽 이동', g.player.x === 3 && g.player.y === 119 && !g.player.drawing);
  walk(g, 'up', 118);                  // (3,118)~(3,1) 트레일 118칸
  ck('세로 트레일 118칸 그리는 중', g.player.drawing && g.player.x === 3 && g.player.y === 1 && g.player.trail.length === 118, { x: g.player.x, y: g.player.y, n: g.player.trail.length });
  g.stepDir('up');                     // (3,0) 위 테두리 → 닫힘
  ck('닫힘 후 왼쪽 띠(x=1..2) 점령', g.gridAt(1, 60) === S.CLAIMED && g.gridAt(2, 60) === S.CLAIMED, { a: g.gridAt(1, 60), b: g.gridAt(2, 60) });
  ck('보스가 있는 오른쪽(80,48)은 미점령 유지', g.gridAt(80, 48) === S.EMPTY && g.gridAt(100, 80) === S.EMPTY && g.gridAt(4, 60) === S.EMPTY);
  ck('점령률 소폭(1~2.5%)', g.percent > 1.0 && g.percent < 2.5, g.percent);
}

/* ───── ④ 피격 ───── */
section('④ 트레일 피격 — 라이프 감소 · 트레일 제거 · 무적 1.5초');
{
  const g = E.createGame(0, { seed: 99 });
  g.stepDir('up'); g.stepDir('up'); g.stepDir('up'); g.stepDir('up');  // (80,118..115) 트레일 4칸
  ck('트레일 4칸', g.player.drawing && g.player.trail.length === 4 && countStates(g)[S.TRAIL] === 4);
  const start = { x: g.player.trailStart.x, y: g.player.trailStart.y };
  // 보스를 트레일 위로 옮겨 실제 collisions() 를 타게 한다
  g.bosses[0].x = 80.5; g.bosses[0].y = 116.5;
  g.update(16, { dir: 'up' });
  ck('보스가 트레일과 닿음 → 라이프 3→2', g.lives === 2, g.lives);
  ck('트레일(3) 전부 제거 → 미점령(0)', countStates(g)[S.TRAIL] === 0 && g.gridAt(80, 116) === S.EMPTY && g.gridAt(80, 118) === S.EMPTY);
  ck('그리기 중단 · 시작점(80,119)으로 복귀', !g.player.drawing && g.player.x === start.x && g.player.y === start.y && g.player.trail.length === 0, { x: g.player.x, y: g.player.y });
  ck('무적 1.5초', g.invincible === 1500, g.invincible);
  ck('점령률 변화 없음', g.claimed === 0 && g.percent === 0);
  // 무적 중에는 피격 무시
  g.stepDir('up'); g.stepDir('up');
  g.bosses[0].x = 80.5; g.bosses[0].y = 117.5;
  g.update(16, { dir: 'up' });
  ck('무적 중 피격 무시(라이프 그대로)', g.lives === 2 && g.player.drawing === true, { l: g.lives, d: g.player.drawing });
  // 무적 시간 경과 후 다시 피격 가능 (보스를 멀리 치운 뒤 시간 경과)
  g.bosses[0].x = 20; g.bosses[0].y = 30; g.bosses[0].vx = 0; g.bosses[0].vy = 0;
  for (let i = 0; i < 40; i++) g.update(50, { dir: null });     // 2000ms 경과
  ck('무적 해제', g.invincible === 0 && g.player.drawing === true, { inv: g.invincible, d: g.player.drawing });
  // 보호막
  g.applyItem('SHIELD');
  ck('SHIELD 적용', g.shield === true);
  g.bosses[0].x = g.player.x + 0.5; g.bosses[0].y = g.player.y + 0.5;
  g.update(16, { dir: null });
  ck('보호막: 라이프 유지 · 보호막 소모 · 무적 2.2초 · 트레일 정리', g.lives === 2 && g.shield === false && g.invincible === 2200 && g.player.drawing === false, { l: g.lives, s: g.shield, inv: g.invincible, d: g.player.drawing });
}
{
  // 총알 피격
  const g = E.createGame(2, { seed: 5 });
  g.stepDir('up'); g.stepDir('up'); g.stepDir('up');
  g.bullets.push({ x: g.player.x + 0.5, y: g.player.y + 0.5, vx: 0, vy: 0, r: 0.7, life: 5000 });
  g.update(16, { dir: null });
  ck('총알이 트레일/플레이어에 닿음 → 라이프 감소 · 총알 제거', g.lives === 2 && g.bullets.length === 0 && countStates(g)[S.TRAIL] === 0, { l: g.lives, b: g.bullets.length });
}
{
  // 부하 몹(테두리) 피격 + 캐주얼 안전모드
  const g = E.createGame(0, { seed: 11 });
  const m = g.minions.find(x => x.type === 'border');
  m.x = 80; m.y = 119;              // 플레이어 자리
  m.acc = 0; m.stepMs = 1e9;        // 이번 프레임에 다른 칸으로 걸어 가지 않게
  g.update(16, { dir: null });
  ck('테두리 부하 몹이 플레이어와 같은 칸 → 피격', g.lives === 2, g.lives);
  const g2 = E.createGame(0, { seed: 11, casual: true });
  const m2 = g2.minions.find(x => x.type === 'border');
  m2.x = 80; m2.y = 119; m2.acc = 0; m2.stepMs = 1e9;
  g2.update(16, { dir: null });
  ck('캐주얼 안전모드: 안전선 위에서는 부하 몹 피격 없음', g2.lives === 3, g2.lives);
}
{
  // 게임오버
  const g = E.createGame(0, { seed: 3, lives: 1 });
  g.stepDir('up');
  g.hit('boss');
  ck('마지막 라이프 피격 → gameover', g.status === 'gameover' && g.lives === 0, { s: g.status, l: g.lives });
  const ev = g.drainEvents().map(e => e.type);
  ck('gameover 이벤트', ev.indexOf('gameover') >= 0 && ev.indexOf('hit') >= 0, ev);
  const before = g.timeLeft;
  g.update(100, { dir: 'up' });
  ck('gameover 뒤 update 무시', g.timeLeft === before);
}

/* ───── ⑤ 클리어/랭크/PERFECT ───── */
section('⑤ 클리어 80% · S 90% · PERFECT 100%');
function tinyClaim(g) {
  // 아래쪽에 작은 닫힌 사각형 하나 (보스 없음)
  g.player.x = 78; g.player.y = 119;
  walk(g, 'up', 3); walk(g, 'left', 3); walk(g, 'down', 2); walk(g, 'right', 2); walk(g, 'down', 1);
}
for (const [target, rank] of [[80, 'A'], [89.9, 'A'], [90, 'S'], [99.9, 'S'], [99.99, 'PERFECT']]) {
  const g = E.createGame(2, { seed: 21 });
  g.claimed = Math.round(target / 100 * g.total) - 6;     // 곧 80% 를 넘도록
  g.percent = g.claimed / g.total * 100;
  tinyClaim(g);
  ck(target + '% → ' + rank + ' (실제 ' + g.percent.toFixed(3) + '%)', g.status === 'clear' && g.rank === rank, { status: g.status, rank: g.rank, pct: g.percent });
  ck(target + '% 클리어 보너스(시간·랭크) 점수 반영', g.stats.timeBonus > 0 && g.stats.rankBonus > 0 && g.score > 0, g.stats);
}
{
  const g = E.createGame(3, { seed: 31 });
  g.claimed = Math.round(79 / 100 * g.total);
  g.percent = g.claimed / g.total * 100;
  tinyClaim(g);
  ck('79%대 → 아직 클리어 아님', g.status === 'playing' && g.rank === '', { s: g.status, p: g.percent });
}
{
  // 100% 퍼펙트: 보스가 갇힌 작은 주머니를 잘라 포획 → 전체 점령
  const g = E.createGame(0, { seed: 77 });
  const px0 = 70, px1 = 84, py0 = 42, py1 = 54;         // 15 × 13 = 195칸 주머니
  // 전체를 점령(1)으로 채우고 주머니만 0, 주머니 둘레는 경계(2)
  let claimed = 0;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const inPocket = x >= px0 && x <= px1 && y >= py0 && y <= py1;
    const ring = (x >= px0 - 1 && x <= px1 + 1 && y >= py0 - 1 && y <= py1 + 1) && !inPocket;
    if (ring) g.grid[idx(x, y)] = S.BORDER;
    else if (inPocket) g.grid[idx(x, y)] = S.EMPTY;
    else { g.grid[idx(x, y)] = S.CLAIMED; claimed++; }
  }
  g.claimed = claimed; g.percent = claimed / g.total * 100;
  g.bosses[0].x = 77.5; g.bosses[0].y = 48.5; g.bosses[0].vx = 30; g.bosses[0].vy = 12; g.bosses[0].r = 4.6;
  ck('100% 준비: 아직 미점령 주머니 195칸 · 보스 1마리', countStates(g)[S.EMPTY] === 195 && g.status === 'playing', countStates(g));
  // 주머니 한가운데를 가로질러 자른다: (69,48) → 오른쪽으로 15칸 트레일 → (85,48) 경계에 닫힘
  g.player.x = 69; g.player.y = 48;
  walk(g, 'right', 15);
  ck('주머니 반갈라 트레일 15칸', g.player.drawing && g.player.trail.length === 15, g.player.trail.length);
  g.stepDir('right');
  ck('두 조각 모두 보스 한도(≈93칸) 이하 → 포획 · 전체 점령', g.claimed === g.total && g.bosses.length === 0, { claimed: g.claimed, bosses: g.bosses.length });
  ck('다듬기까지 끝나 100% PERFECT 클리어', g.status === 'clear' && g.rank === 'PERFECT' && Math.abs(g.percent - 100) < 1e-9, { s: g.status, r: g.rank, p: g.percent });
  ck('PERFECT 보너스 = 8000 × (스테이지)', g.stats.rankBonus === 8000 * (g.stageIndex + 1), g.stats.rankBonus);
  ck('100% → 상태 1(점령)·2(경계)·3(트레일) 0칸', countStates(g)[S.EMPTY] === 0 && countStates(g)[S.BORDER] === 0 && countStates(g)[S.TRAIL] === 0, countStates(g));
}

/* ───── ⑥ 아이템 ───── */
section('⑥ 아이템 — 자동 획득·효과·스폰');
{
  const kinds = ['SPD', 'FREEZE', 'SHIELD', 'TIME', 'BONUS'];
  for (const k of kinds) {
    const g = E.createGame(0, { seed: 13 });
    g.items.push({ x: 50, y: 110, kind: k, id: 1, born: 0 });
    const s0 = g.score, t0 = g.timeLeft;
    drawBottomRect(g, 30, 79, 104);
    ck(k + ': 점령 영역 안 아이템 자동 획득(목록에서 제거)', g.items.length === 0 && g.stats.items === 1, g.items.length);
    ck(k + ': 점수 증가', g.score > s0, { s0, s: g.score });
    if (k === 'SPD') ck('SPD → 가속 시간 12초', g.speedT === E.ITEM_SPD_MS);
    if (k === 'FREEZE') ck('FREEZE → 적 정지 5초', g.freeze === E.ITEM_FREEZE_MS);
    if (k === 'SHIELD') ck('SHIELD → 보호막', g.shield === true);
    if (k === 'TIME') ck('TIME → 시간 +20초', g.timeLeft === t0 + E.ITEM_TIME_MS, g.timeLeft - t0);
    if (k === 'BONUS') ck('BONUS → 점수만', g.score - s0 >= 1500, g.score - s0);
  }
  // 미점령 쪽에 있는 아이템은 아직 안 받아진다
  const g = E.createGame(0, { seed: 17 });
  g.items.push({ x: 50, y: 80, kind: 'BONUS', id: 2, born: 0 });
  drawBottomRect(g, 30, 79, 104);
  ck('점령 안 한 곳의 아이템은 그대로', g.items.length === 1 && g.stats.items === 0);
  // 스폰: update 로 시간이 지나면 아이템이 생긴다 (보스와 겹치지 않는 0 칸)
  const g3 = E.createGame(0, { seed: 19 });
  g3.bosses[0].vx = 0; g3.bosses[0].vy = 0;
  g3.itemT = 1;
  g3.update(16, { dir: null });
  const it = g3.items[0];
  ck('아이템 스폰 · 미점령 칸 위', g3.items.length === 1 && g3.gridAt(it.x, it.y) === S.EMPTY, g3.items);
  ck('아이템 종류 5종 중 하나', E.ITEM_KINDS.indexOf(it.kind) >= 0, it && it.kind);
}
{
  // FREEZE 동안 적이 움직이지 않는다
  const g = E.createGame(2, { seed: 23 });
  g.applyItem('FREEZE');
  const bx = g.bosses[0].x, by = g.bosses[0].y;
  for (let i = 0; i < 20; i++) g.update(100, { dir: null });   // 2초
  ck('FREEZE 2초 경과: 보스 정지 · 남은 3초', g.bosses[0].x === bx && g.bosses[0].y === by && g.freeze === 3000, { f: g.freeze, dx: g.bosses[0].x - bx });
  for (let i = 0; i < 32; i++) g.update(100, { dir: null });
  ck('FREEZE 해제(0) 뒤 보스 다시 이동', g.freeze === 0 && (g.bosses[0].x !== bx || g.bosses[0].y !== by), { f: g.freeze, x: g.bosses[0].x });
}

/* ───── ⑦ 타이머 / 시간 초과 ───── */
section('⑦ 타이머 · 시간 초과');
{
  const g = E.createGame(0, { seed: 29 });
  g.player.drawing = false;
  for (let i = 0; i < 10; i++) g.update(100, { dir: null });
  ck('1초 지나면 timeLeft 1000 감소', g.timeLeft === g.timeTotal - 1000, g.timeLeft);
  // 시간 초과 → 라이프 -1 · 타이머 리셋 · 트레일 정리 (update dt 상한 100ms → 여러 번)
  g.stepDir('up'); g.stepDir('up');
  g.timeLeft = 300;
  g.bosses[0].x = 20; g.bosses[0].y = 20; g.bosses[0].vx = 0; g.bosses[0].vy = 0;      // 보스 충돌 배제
  g.update(100, { dir: null }); g.update(100, { dir: null }); g.update(100, { dir: null });
  g.update(100, { dir: null });
  ck('시간 초과 → 라이프 2 · 타이머 리셋 · 트레일 정리', g.lives === 2 && g.timeLeft === g.timeTotal - 100 && g.player.drawing === false && countStates(g)[S.TRAIL] === 0, { l: g.lives, t: g.timeLeft, d: g.player.drawing });
  const g2 = E.createGame(0, { seed: 29, lives: 2 });
  g2.bosses[0].x = 20; g2.bosses[0].y = 20; g2.bosses[0].vx = 0; g2.bosses[0].vy = 0;
  g2.timeLeft = 200;
  g2.update(100, { dir: null }); g2.update(100, { dir: null });        // 1차 시간 초과 → 라이프 1 · 리셋
  ck('첫 시간 초과 → 라이프 1 · 타이머 리셋', g2.lives === 1 && g2.timeLeft === g2.timeTotal && g2.status === 'playing', { l: g2.lives, t: g2.timeLeft });
  g2.timeLeft = 200;
  g2.update(100, { dir: null }); g2.update(100, { dir: null });        // 2차 → gameover
  ck('시간 초과 두 번 → gameover', g2.lives === 0 && g2.status === 'gameover', { l: g2.lives, s: g2.status });
}

/* ───── ⑧ 자동 그리기 옵션 · 분열 · 일시정지 ───── */
section('⑧ 옵션 · 분열 · 일시정지 · 퍼즈');
{
  const g = E.createGame(0, { seed: 33, autoDraw: false });
  const ok = g.stepDir('up');
  ck('자동 그리기 OFF: 밀어도 진출 안 함', ok === false && !g.player.drawing && g.player.y === 119);
  g._drawHeld = true;
  const ok2 = g.stepDir('up');
  ck('그리기 버튼 누른 채면 진출', ok2 === true && g.player.drawing === true);
  const g2 = E.createGame(0, { seed: 33 });
  ck('자동 그리기 기본 ON', g2.autoDraw === true && g2.stepDir('up') === true && g2.player.drawing === true);
}
{
  for (const si of [5, 6, 7, 8, 9]) {
    const g = E.createGame(si, { seed: 41 });
    ck('S' + (si + 1) + ' splitAt=' + E.STAGES[si].splitAt, E.STAGES[si].splitAt > 0);
    g.claimed = Math.round(E.STAGES[si].splitAt / 100 * g.total) + 1;
    g.percent = g.claimed / g.total * 100;
    g.bosses[0].vx = 30; g.bosses[0].vy = 10;
    g.update(16, { dir: null });
    ck('S' + (si + 1) + ' 분열 → 보스 3마리(본체 + 복제 2)', g.bosses.length === 3 && g.splitDone === true && g.bosses[1].kind === 'clone', g.bosses.map(b => b.kind));
    g.update(16, { dir: null });
    ck('S' + (si + 1) + ' 분열은 한 번만', g.bosses.length === 3);
  }
}
{
  const g = E.createGame(0, { seed: 51 });
  g.setPaused(true);
  const t = g.timeLeft;
  g.update(1000, { dir: 'up' });
  ck('일시정지 중에는 시간·위치 그대로', g.timeLeft === t && g.player.y === 119);
  g.setPaused(false);
  g.update(100, { dir: 'up' });
  ck('재개하면 진행', g.timeLeft === t - 100);
}
{
  // 10스테이지 퍼즈 — 16ms × 2400프레임(약 38초) 무작위 방향, 예외·NaN 없음
  for (let si = 0; si < 10; si++) {
    const g = E.createGame(si, { seed: 500 + si });
    const rnd = E.mulberry32(900 + si);
    let err = null, sawBullet = false, sawItem = false, sawFreeze = false;
    const dirs = [null, 'up', 'down', 'left', 'right'];
    let cur = 'up';
    try {
      for (let f = 0; f < 2400; f++) {
        if (f % 9 === 0) cur = dirs[Math.floor(rnd() * dirs.length)];
        g.update(16, { dir: cur });
        if (g.bullets.length) sawBullet = true;
        if (g.items.length) sawItem = true;
        for (const b of g.bosses) if (!isFinite(b.x) || !isFinite(b.y)) throw new Error('boss NaN');
        if (!isFinite(g.percent) || g.percent < 0 || g.percent > 100) throw new Error('percent ' + g.percent);
        if (!isFinite(g.score) || !isFinite(g.timeLeft)) throw new Error('num NaN');
        if (g.status !== 'playing') break;
      }
      g.drainEvents();
    } catch (e) { err = e; }
    ck('S' + (si + 1) + ' 퍼즈 2400프레임 무오류', !err, err && err.message);
    ck('S' + (si + 1) + ' 퍼즈 중 아이템 스폰', sawItem);
    if (E.STAGES[si].bullets) ck('S' + (si + 1) + ' 총알 발사', sawBullet);
    // 퍼즈 후에도 격자 상태는 0..3 만
    let bad = 0;
    for (let i = 0; i < g.grid.length; i++) if (g.grid[i] > 3) bad++;
    ck('S' + (si + 1) + ' 격자 상태 0..3 유효', bad === 0);
    ck('S' + (si + 1) + ' 점령 칸 = 실제 1 상태 칸', g.claimed === countStates(g)[S.CLAIMED], { claimed: g.claimed, c: countStates(g)[S.CLAIMED] });
  }
}

/* ───── ⑨ 세로형 격자 (모바일 세로 화면 — opts.w/opts.h) ───── */
section('⑨ 세로형 격자 (모바일 세로 — opts.w/opts.h)');
{
  const PW = 120, PH = 176;
  const g = E.createGame(0, { seed: 77, w: PW, h: PH });
  ck('세로 격자 120×176 — game.w/h · grid 길이 · total', g.w === PW && g.h === PH && g.grid.length === PW * PH && g.total === PW * PH, { w: g.w, h: g.h, n: g.grid.length });
  ck('세로 격자 시작 위치(하단 가운데) · 라이프 3 · 점령률 0', g.player.x === 60 && g.player.y === PH - 1 && g.lives === 3 && g.percent === 0);
  let border = true, inner = true;
  for (let x = 0; x < PW; x++) if (g.grid[x] !== S.BORDER || g.grid[(PH - 1) * PW + x] !== S.BORDER) border = false;
  for (let y = 0; y < PH; y++) if (g.grid[y * PW] !== S.BORDER || g.grid[y * PW + PW - 1] !== S.BORDER) border = false;
  for (let y = 1; y < PH - 1; y++) for (let x = 1; x < PW - 1; x++) if (g.grid[y * PW + x] !== S.EMPTY) inner = false;
  ck('세로 격자 테두리 2 · 내부 0', border && inner);
  const pb = g.bosses[0];
  ck('세로 격자 주 보스 1마리 · 미점령 영역 안', g.bosses.length === 1 && g.grid[Math.floor(pb.y) * PW + Math.floor(pb.x)] === S.EMPTY, { x: pb.x, y: pb.y });
  ck('세로 격자 부하 몹 수', g.minions.length === E.STAGES[0].minions.border + E.STAGES[0].minions.wander);
  // 아래쪽 빈 사각형(보스 없음)을 그려 닫는다 — 보스는 위쪽(y≈70)에 있다
  const pw = (dir, n) => { let m = 0; for (let i = 0; i < n; i++) { if (!g.stepDir(dir)) break; m++; } return m; };
  pw('right', 81 - g.player.x);
  pw('up', (PH - 1) - 126);
  pw('left', 81 - 42);
  pw('down', (PH - 2) - 126);
  pw('right', 80 - 42);
  pw('down', 1);
  const c9 = countStates(g);
  ck('세로 격자: 아래 사각형 닫힘 → 점령 · 트레일 제거 · 그리기 종료', !g.player.drawing && c9[S.TRAIL] === 0 && g.claimed > 1000 && g.percent > 5 && g.percent < 40, { claimed: g.claimed, pct: g.percent, p: g.player });
  ck('세로 격자: 보스 쪽 영역은 미점령 유지', g.grid[Math.floor(pb.y) * PW + Math.floor(pb.x)] === S.EMPTY && g.bosses.length === 1);
  ck('세로 격자: 점령 칸 = 실제 1 상태 칸', g.claimed === c9[S.CLAIMED]);
  // 세로 격자에서 아이템·보스 총알·분열·타이머가 무난하게 돈다 (10스테이지 200프레임)
  let okAll = true;
  for (let si = 0; si < 10; si++) {
    const gg = E.createGame(si, { seed: 300 + si, w: 120, h: 180 });
    for (let f = 0; f < 200; f++) gg.update(16, { dir: f % 3 ? 'up' : 'left' });
    if (gg.grid.length !== 120 * 180 || !isFinite(gg.percent) || gg.percent < 0 || gg.percent > 100 || !isFinite(gg.score)) okAll = false;
  }
  ck('세로 격자 10스테이지 200프레임 무오류', okAll);
  const gd = E.createGame(0, { seed: 78 });
  ck('기본(옵션 없음)은 160×120 4:3 유지', gd.w === 160 && gd.h === 120 && gd.grid.length === 160 * 120);
}

/* ───── 결과 ───── */
var __landEngineResult = { pass: pass, fail: fail, fails: fails.slice(), total: pass + fail };
if (typeof window !== 'undefined') window.__landEngineResult = __landEngineResult;
if (typeof console !== 'undefined') console.log('한판 땅따먹기 engine 테스트: ' + pass + '/' + (pass + fail) + ' 통과' + (fail ? '  (실패 ' + fail + ': ' + fails.slice(0, 8).join(' / ') + ')' : ''));
if (typeof process !== 'undefined' && process.exit) process.exit(fail ? 1 : 0);
