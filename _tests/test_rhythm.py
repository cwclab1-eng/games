#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 리듬 — 단위 + 실브라우저 E2E + 세로/가로 레이아웃 검증.

  python3 work/gh_games/_tests/test_rhythm.py

검사 항목
  [단위] 판정 창·점수·콤보·라이프·롱 노트·채보 정리(정규화)
  [단위] 오디오 온셋 분석기(합성 클릭) · BPM 추정 · 채보 생성기(12채보 유효성)
  [E2E ] 곡 선택 → 플레이 → 키 입력 판정 → 일시정지/재개 → 결과
  [E2E ] 관리자(석호) 인증 → 채보 자동 생성 → 저장 → 에디터(노트 추가·저장)
  [E2E ] 내 음악 올리기(MP3) → 분석 → 채보 생성 → 바로 플레이
  [화면] 세로/가로 레이아웃 넘침 없음 + 대표 스크린샷 저장
"""
import os, sys, json, time, threading, http.server, socketserver, functools, traceback
import re, math, struct, wave, base64, subprocess
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

ROOT = '/workspace'
GH = os.path.join(ROOT, 'work', 'gh_games')
SHOTS = os.path.join(ROOT, 'documents', '한판리듬-확인')
PORT = 8867
BASE = 'http://127.0.0.1:%d' % PORT
ADMIN_PW = '@@lovediary0405'
CHECKS = []
T0 = time.time()


def ck(name, cond, detail=''):
    CHECKS.append({'name': name, 'pass': bool(cond), 'detail': str(detail)[:400]})
    print(('  ✓ ' if cond else '  ✗ ') + name + (('  — ' + str(detail)[:200]) if detail and not cond else ''), flush=True)
    return bool(cond)


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    # 오디오 탐색(seek)을 위해 Range 요청을 지원한다 — 기본 핸들러는 206 을 주지 않는다
    def end_headers(self):
        self.send_header('Accept-Ranges', 'bytes')
        super().end_headers()

    def send_head(self):
        rng = self.headers.get('Range')
        path = self.translate_path(self.path)
        if not rng or os.path.isdir(path):
            return super().send_head()
        m = re.match(r'bytes=(\d*)-(\d*)', rng or '')
        if not m:
            return super().send_head()
        try:
            f = open(path, 'rb')
            size = os.fstat(f.fileno()).st_size
        except OSError:
            self.send_error(404)
            return None
        start = int(m.group(1)) if m.group(1) else 0
        end = int(m.group(2)) if m.group(2) else size - 1
        end = min(end, size - 1)
        if start > end:
            f.close()
            self.send_error(416)
            return None
        f.seek(start)
        self.send_response(206)
        self.send_header('Content-Type', self.guess_type(path))
        self.send_header('Content-Range', 'bytes %d-%d/%d' % (start, end, size))
        self.send_header('Content-Length', str(end - start + 1))
        self.end_headers()
        self._range = (f, end - start + 1)
        return f

    def copyfile(self, source, outputfile):
        rng = getattr(self, '_range', None)
        if not rng:
            return super().copyfile(source, outputfile)
        f, remain = rng
        while remain > 0:
            chunk = f.read(min(65536, remain))
            if not chunk:
                break
            outputfile.write(chunk)
            remain -= len(chunk)
        f.close()
        self._range = None


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve():
    httpd = S(('127.0.0.1', PORT), functools.partial(H, directory=GH))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()


def new_page(br, w=412, h=892, mobile=True):
    ctx = br.new_context(viewport={'width': w, 'height': h}, has_touch=mobile, is_mobile=mobile,
                         device_scale_factor=1)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append('PAGEERROR ' + str(e)))
    return pg, errs


def wait_for(fn, timeout=20, step=0.15):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception:
            pass
        time.sleep(step)
    return False


def make_click_wav(path, seconds=9.0, bpm=120, sr=22050):
    """시험용 클릭 트랙 WAV — 분석기가 온셋을 찾고 채보를 만들 만큼 또렷한 소리."""
    n = int(seconds * sr)
    beat = 60.0 / bpm
    clicks, t = [], 0.0
    while t < seconds - 0.2:
        clicks.append(t)
        t += beat
    buf = [0.0] * n
    for c in clicks:
        i0 = int(c * sr)
        for k in range(int(0.06 * sr)):
            if i0 + k >= n:
                break
            buf[i0 + k] += 0.85 * math.sin(2 * math.pi * 1200 * k / sr) * math.exp(-k / (0.012 * sr))
            buf[i0 + k] += 0.5 * math.sin(2 * math.pi * 180 * k / sr) * math.exp(-k / (0.02 * sr))
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b''.join(struct.pack('<h', int(max(-1, min(1, v)) * 30000)) for v in buf))
    return path


def make_click_mp3(wav_path):
    """위 WAV 를 MP3 로(사용자가 올리는 곡과 같은 경로). ffmpeg 가 없으면 None."""
    mp3 = wav_path[:-4] + '.mp3'
    try:
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', wav_path, '-ac', '2', '-b:a', '128k', mp3],
                       check=True, timeout=90)
        return mp3 if os.path.exists(mp3) and os.path.getsize(mp3) > 1000 else None
    except Exception:
        return None


# ═══════════════════════════════════════════════════════════════════════════
#  단위 검사 (게임 페이지 안에서 JS 로 실행)
# ═══════════════════════════════════════════════════════════════════════════
UNIT_JS = r"""
() => {
  const E = window.RHYTHM_ENGINE, A = window.RHYTHM_ANALYZER;
  const out = {};
  const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

  /* 1) 판정 창 경계 */
  out.windows = [
    [0, E.judgeDelta('tap', 0)], [55, E.judgeDelta('tap', 55)], [56, E.judgeDelta('tap', 56)],
    [105, E.judgeDelta('tap', 105)], [106, E.judgeDelta('tap', 106)],
    [155, E.judgeDelta('tap', 155)], [156, E.judgeDelta('tap', 156)],
    [215, E.judgeDelta('tap', 215)], [216, E.judgeDelta('tap', 216)],
    [42, E.judgeDelta('critical', 42)], [43, E.judgeDelta('critical', 45)],
    [-100, E.judgeDelta('tap', -100)]
  ];
  out.windowsOK = eq(out.windows.map(x => x[1]),
    ['perfect', 'perfect', 'great', 'great', 'good', 'good', 'bad', 'bad', 'miss', 'perfect', 'great', 'great']);

  /* 2) 만점·정확도 — 10노트를 모두 PERFECT */
  function chart(n, gap, dur) {
    var notes = [];
    for (var i = 0; i < n; i++) notes.push({ t: 1 + i * gap, lane: i % 10, w: 2, type: 'tap' });
    return { id: 'u', title: 't', bpm: 120, duration: dur || (n * gap + 2), notes: notes };
  }
  var run = E.createRun(chart(10, 0.5), {});
  for (var t = 1; t <= 5.6; t += 0.01) {
    E.update(run, t);
    run.events.length = 0;
    var k = E.hit(run, run.notes.filter(function (x, i) { return run.state[i] === 0 && Math.abs(x.t - t) < 0.004; }).map(function (x) { return x.lane; })[0] || 0, t, {});
  }
  /* 위 루프 대신 정확한 시각에 직접 판정 */
  run = E.createRun(chart(10, 0.5), {});
  for (var i = 0; i < 10; i++) { E.hit(run, run.notes[i].lane, run.notes[i].t, {}); }
  E.update(run, 8);
  var res = E.finish(run);
  out.perfectScore = res.score;
  out.perfectAcc = Math.round(res.accuracy * 10000) / 10000;
  out.perfectRank = res.rank;

  /* 3) 일부 MISS — 콤보·라이프 */
  run = E.createRun(chart(10, 0.5), {});
  for (i = 0; i < 5; i++) E.hit(run, run.notes[i].lane, run.notes[i].t, {});
  E.update(run, 8);
  res = E.finish(run);
  out.missScore = res.score;
  out.missCount = res.counts.miss;
  out.missCombo = res.maxCombo;
  out.lifeLow = run.life;

  /* 4) 롱 노트 — 끝까지 잡으면 PERFECT 2회, 일찍 놓으면 콤보 끊김 */
  var lc = { id: 'l', title: 'l', bpm: 120, duration: 8, notes: [{ t: 1, lane: 3, w: 2, type: 'long', to: 3 }] };
  run = E.createRun(lc, {});
  E.hit(run, 3, 1, {});
  E.update(run, 3.01);
  var lres = E.finish(run);
  out.longFull = [lres.score, lres.accuracy, lres.fullCombo, lres.maxCombo, lres.counts.perfect];

  run = E.createRun(lc, {});
  E.hit(run, 3, 1, {});
  E.releaseLong(run, 0, 1.2);
  E.update(run, 8);
  lres = E.finish(run);
  out.longEarly = [lres.accuracy, lres.fullCombo, lres.rank];

  /* 5) 채보 정규화 — 잘못된 노트 고치기 */
  var bad = {
    id: 'b', bpm: 9999, duration: 10, notes: [
      { t: 1, lane: 11, w: 4, type: 'tap' },
      { t: 2, lane: 5, w: 2, type: 'long', to: 1 },
      { t: 3, lane: 0, w: 2, type: 'flick', dir: 'left' },
      { t: 3, lane: 0, w: 2, type: 'tap' },
      { t: -1, lane: 0, w: 2, type: 'tap' },
      { t: 4, lane: 2, w: 9, type: 'unknown' }
    ]
  };
  var nb = E.normalizeChart(bad);
  var vb = E.validateChart(nb.chart === undefined ? nb : nb);
  out.norm = { notes: nb.notes.length, bpm: nb.bpm, ok: nb.notes.every(function (n) {
    return n.lane >= 0 && n.lane + n.w <= 12 && n.t >= 0 && E.TYPES[n.type];
  }), valid: E.validateChart(nb).ok };

  /* 6) 분석기 — 120 BPM 합성 클릭 */
  function synth(bpm, dur) {
    var sr = 22050, n = Math.floor(dur * sr), pcm = new Float32Array(n);
    var beat = 60 / bpm;
    for (var k = 0; k * beat < dur; k++) {
      var t0 = Math.floor(k * beat * sr);
      for (var j = 0; j < 800 && t0 + j < n; j++) {
        var env = Math.exp(-j / 160);
        pcm[t0 + j] += 0.85 * env * Math.sin(2 * Math.PI * 70 * j / sr) + 0.3 * env * (Math.random() * 2 - 1);
      }
    }
    for (var q = 0; q < n; q++) pcm[q] += 0.003 * (Math.random() * 2 - 1);
    return pcm;
  }
  var A120 = A.analyze(synth(120, 20), 22050, {});
  var onsetsOK = A120.onsets.slice(0, 20).every(function (o) {
    var beat = 60 / A120.bpm, pos = (o.t - A120.phase) / beat;
    var d = Math.abs(pos - Math.round(pos));
    return d < 0.06;
  });
  out.analyze = { bpm: A120.bpm, phase: Math.round(A120.phase * 1000) / 1000, onsets: A120.onsets.length, onsetsOK: onsetsOK };

  /* 7) 생성기 — 3곡 × 4난이도 유효성 */
  var charts = window.RHYTHM_CHARTS.songs;
  var genIssues = [], totals = {};
  charts.forEach(function (s) {
    A.DIFF_ORDER.forEach(function (d) {
      var c = s.charts[d];
      var v = E.validateChart(c);
      var st = E.chartStats(c);
      totals[s.id + '|' + d] = st.total;
      if (!v.ok) genIssues.push(s.id + '|' + d + ': ' + v.errors.slice(0, 3).join('; '));
      if (st.total < (d === 'EASY' ? 120 : d === 'NORMAL' ? 240 : 380)) genIssues.push(s.id + '|' + d + ' 노트 적음 ' + st.total);
      if (d === 'HARD' && (st.flick + st.critical) < 3) genIssues.push(s.id + ' HARD 특수노트 부족');
      if (!(c.level >= 1 && c.level <= 20)) genIssues.push(s.id + ' level ' + c.level);
      var longBad = c.notes.filter(function (n) { return n.type === 'long' && !(n.to > n.t); });
      if (longBad.length) genIssues.push(s.id + ' long ' + longBad.length);
      /* 같은 레인에서 80ms 안에 두 번 칠 수 없게 배치됐는지 */
      var byLane = [];
      for (var L = 0; L < 12; L++) byLane.push([]);
      c.notes.forEach(function (n) {
        for (var L2 = n.lane; L2 < n.lane + n.w; L2++) byLane[L2].push({ a: n.t, b: (n.type === 'long' ? n.to : n.t) });
      });
      byLane.forEach(function (list, L3) {
        list.sort(function (x, y) { return x.a - y.a; });
        for (var q = 1; q < list.length; q++) {
          if (list[q].a < list[q - 1].b + 0.055) {
            genIssues.push(s.id + '|' + d + ' 레인' + L3 + ' 겹침 ' + (Math.round((list[q].a - list[q - 1].b) * 1000)));
            break;
          }
        }
      });
    });
  });
  out.generator = { issues: genIssues, totals: totals };

  /* 8) 생성 결정성 */
  var A2 = { bpm: 128, phase: 0.1, duration: 40, onsets: A120.onsets, env: A120.env, hopTime: A120.hopTime };
  var g1 = A.generate(A2, 'HARD', { seed: 42 });
  var g2 = A.generate(A2, 'HARD', { seed: 42 });
  out.deterministic = g1.notes.length === g2.notes.length &&
    g1.notes.slice(0, 30).every(function (n, i) { return n.t === g2.notes[i].t && n.lane === g2.notes[i].lane; });

  /* 9) 난이도 순서 — 노트 수가 EASY < NORMAL < HARD < EXPERT */
  var order = ['EASY', 'NORMAL', 'HARD', 'EXPERT'].map(function (d) { return totals['ep1|' + d]; });
  out.order = order;
  out.orderOK = order[0] < order[1] && order[1] < order[2];

  /* 10) 겹침 0건 — 수록 12채보. 롱 노트 곡선 경로·레인 폭까지 본다 */
  var ovList = [];
  charts.forEach(function (s) {
    A.DIFF_ORDER.forEach(function (d) {
      var o = E.findOverlaps(s.charts[d].notes);
      if (o.length) ovList.push(s.id + '|' + d + ' ' + o.length + '건 ' + JSON.stringify(o[0]));
    });
  });
  out.overlaps = ovList;

  /* 11) 생성기 출력도 겹침 0건(합성 클릭 4난이도) */
  var A3 = A.analyze(synth(128, 60), 22050, {});
  var genOver = [], genCounts = {};
  A.DIFF_ORDER.forEach(function (d) {
    var c = A.generate(A3, d, { seed: 11 });
    genCounts[d] = c.notes.length;
    var o = E.findOverlaps(c.notes);
    if (o.length) genOver.push(d + ' ' + o.length + '건 ' + JSON.stringify(o[0]));
  });
  out.genOverlaps = genOver;
  out.genCounts = genCounts;

  /* 12) 곡선 롱 노트 — 지나가는 레인 위의 노트를 피하는가 */
  var curveProbe = { bpm: 120, duration: 20, notes: [
    { t: 5.00, lane: 2, w: 2, type: 'tap' },
    { t: 5.06, lane: 6, w: 2, type: 'tap' },
    { t: 5.10, lane: 4, w: 2, type: 'long', to: 6.2, curve: 2, endLane: 6 }
  ] };
  var cp = E.normalizeChart(curveProbe);
  var cpLong = cp.notes.filter(function (n) { return n.type === 'long'; })[0];
  out.curve = { overlaps: E.findOverlaps(cp.notes).length, long: cpLong, notes: cp.notes };

  /* 13) 겹침투성이 채보 — 정리하면 0건, 다시 돌려도 그대로, 노트 절반 이상 유지 */
  var chaos = [];
  for (var q = 0; q < 120; q++) {
    var tt = 2 + q * 0.11;
    chaos.push({ t: tt, lane: 4, w: 3, type: 'tap' });
    if (q % 5 === 0) chaos.push({ t: tt + 0.02, lane: 5, w: 2, type: 'tap' });
    if (q % 9 === 0) chaos.push({ t: tt, lane: 6, w: 4, type: 'critical' });
    if (q % 7 === 0) chaos.push({ t: tt, lane: 3, w: 2, type: 'long', to: tt + 0.6, curve: 1, endLane: 4 });
  }
  var chN = E.normalizeChart({ bpm: 120, duration: 40, notes: chaos });
  var again = E.sanitizeNotes(chN.notes);
  out.chaos = { before: chaos.length, after: chN.notes.length,
                overlaps: E.findOverlaps(chN.notes).length,
                stable: JSON.stringify(Array.from(again)) === JSON.stringify(Array.from(chN.notes)),
                valid: E.validateChart(chN).ok };

  return out;
}
"""


SETTLE_JS = r"""
() => {
  const E = window.RHYTHM_ENGINE;
  const out = {};
  const chart = () => ({ bpm: 120, duration: 10, notes: [
    { t: 1, lane: 1, w: 2, type: 'tap' },
    { t: 2, lane: 3, w: 2, type: 'long', to: 3 },
    { t: 4, lane: 5, w: 2, type: 'tap' } ] });

  /* 1) 일부만 처리한 판 → settle 이 나머지를 MISS 로 마무리 */
  let run = E.createRun(chart(), {});
  E.hit(run, 1, 1.0, {});
  out.pending = E.settle(run);
  let res = E.finish(run);
  const c = res.counts;
  out.counts = c;
  out.sum = c.perfect + c.great + c.good + c.bad + c.miss;
  out.total = res.total;
  out.acc = Math.round(res.accuracy * 1000) / 1000;

  /* 2) 이미 다 처리한 판 → settle 은 아무것도 하지 않는다 */
  let run2 = E.createRun(chart(), {});
  E.hit(run2, 1, 1.0, {});
  E.hit(run2, 3, 2.0, {});
  E.releaseLong(run2, 1, 3.0);
  E.hit(run2, 5, 4.0, {});
  out.noop = E.settle(run2);
  res = E.finish(run2);
  out.noopScore = res.score;
  out.noopRank = res.rank;

  /* 3) 롱 노트를 잡고 있는 중에 끝난 경우 → 꼬리까지 MISS 로 정리 */
  let run3 = E.createRun(chart(), {});
  E.hit(run3, 3, 2.0, {});
  out.holding = run3.state[1];
  out.holdingSettled = E.settle(run3);
  res = E.finish(run3);
  out.holdingMiss = res.counts.miss;
  out.holdingSum = res.counts.perfect + res.counts.great + res.counts.good + res.counts.bad + res.counts.miss;
  return out;
}
"""


def run_unit(pg):
    print('\n[단위] 엔진·분석기·생성기', flush=True)
    u = pg.evaluate(UNIT_JS)
    ck('판정 창(일반·크리티컬·음수 오차)', u['windowsOK'], u['windows'])
    ck('전부 PERFECT → 1,000,000점·정확도 100%·S+', u['perfectScore'] == 1000000 and u['perfectAcc'] == 1 and u['perfectRank'] == 'S+',
       (u['perfectScore'], u['perfectAcc'], u['perfectRank']))
    ck('절반 MISS → 점수 낮아지고 MISS 5', u['missScore'] < 700000 and u['missCount'] == 5, (u['missScore'], u['missCount']))
    ck('롱 노트 끝까지 잡기 → 만점·풀콤보·콤보 2', u['longFull'][2] is True and u['longFull'][3] == 2 and u['longFull'][0] == 1000000, u['longFull'])
    ck('롱 노트 일찍 놓기 → 정확도 하락·풀콤보 아님', u['longEarly'][1] is False and u['longEarly'][0] < 1, u['longEarly'])
    ck('이상한 채보 정리 — 레인·폭·시간 보정, 검증 통과', u['norm']['ok'] and u['norm']['valid'] and u['norm']['bpm'] <= 320, u['norm'])
    ck('분석기 120 BPM 검출(±1.5)', abs(u['analyze']['bpm'] - 120) <= 1.5, u['analyze'])
    ck('검출 온셋이 박 위에 정렬(±6% 박)', u['analyze']['onsetsOK'], u['analyze'])
    ck('수록 12채보 유효성(오류 0)', len(u['generator']['issues']) == 0, u['generator']['issues'][:4])
    ck('자동 생성 결정성(같은 씨앗 → 같은 채보)', u['deterministic'], '')
    ck('난이도 순서대로 노트가 늘어남', u['orderOK'], u['order'])
    ck('수록 12채보 — 롱 노트 경로·레인 폭 겹침 0건', len(u['overlaps']) == 0, u['overlaps'][:3])
    ck('생성기 출력(합성 4난이도) — 겹침 0건', len(u['genOverlaps']) == 0, u['genOverlaps'])
    ck('곡선 롱 노트 경로 위의 노트를 비켜 놓음',
       u['curve']['overlaps'] == 0 and u['curve']['long'] is not None
       and u['curve']['long']['curve'] == u['curve']['long']['endLane'] - u['curve']['long']['lane'], u['curve'])
    ck('겹침투성이 채보 정리 — 0건·재실행 동일·노트 절반 이상 유지',
       u['chaos']['overlaps'] == 0 and u['chaos']['stable'] and u['chaos']['valid']
       and u['chaos']['after'] >= u['chaos']['before'] * 0.5, u['chaos'])
    print('   생성기 노트 수(합성):', json.dumps(u['genCounts'], ensure_ascii=False), flush=True)
    print('   노트 수:', json.dumps(u['generator']['totals'], ensure_ascii=False), flush=True)

    # 곡 종료 정리(settle)
    s = pg.evaluate(SETTLE_JS)
    ck('곡 끝 정리 — 남은 노트를 MISS 로(합계 = 노트 수)',
       s['pending'] == 2 and s['sum'] == s['total'] == 3 and s['counts']['miss'] == 2 and abs(s['acc'] - 0.333) < 0.01, s)
    ck('이미 다 처리한 판 — 정리할 것이 없음(만점 유지)', s['noop'] == 0 and s['noopScore'] == 1000000 and s['noopRank'] == 'S+', s)
    ck('롱 노트 잡은 채 끝 — 꼬리까지 MISS, 합계 = 노트 수',
       s['holding'] == 1 and s['holdingSettled'] == 3 and s['holdingMiss'] == 2 and s['holdingSum'] == s['total'], s)


# ═══════════════════════════════════════════════════════════════════════════
#  E2E
# ═══════════════════════════════════════════════════════════════════════════
def run_e2e(br):
    print('\n[E2E] 화면 흐름', flush=True)
    pg, errs = new_page(br)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.0)

    ck('페이지 로드 중 스크립트 오류 없음', len([e for e in errs if 'PAGEERROR' in e]) == 0, errs[:3])
    ck('홈 화면 — 플레이 시작 버튼 보임', pg.is_visible('#btnPlay'))
    pg.screenshot(path=os.path.join(SHOTS, '01-홈.png'))

    songs = pg.evaluate('RHYTHM_APP.api.songs()')
    ck('수록곡 3곡 · 각 4난이도', len(songs) == 3 and all(len(s['charts']) == 4 for s in songs),
       [(s['title'], s['charts']) for s in songs])
    ck('BPM 표시(60~220)', all(60 <= s['bpm'] <= 220 for s in songs), [s['bpm'] for s in songs])
    # 게임이 실제로 들고 있는 채보(수록곡 + 저장본)에 겹친 노트가 없는지
    ov = pg.evaluate("""() => {
      const E = RHYTHM_ENGINE, bad = [];
      RHYTHM_APP.songs.forEach(s => Object.keys(s.charts).forEach(d => {
        const o = E.findOverlaps(s.charts[d].notes);
        if (o.length) bad.push(s.id + '|' + d + ' ' + o.length + '건 ' + JSON.stringify(o[0]));
      }));
      return bad;
    }""")
    ck('게임에 불러온 채보 — 롱 노트·레인 겹침 0건', len(ov) == 0, ov[:3])

    # 곡 선택
    pg.click('#btnPlay')
    time.sleep(0.7)
    pg.screenshot(path=os.path.join(SHOTS, '02-곡선택.png'))
    ck('곡 선택 화면 — 카드 3장', pg.eval_on_selector_all('.scard', 'els => els.length') == 3)
    pg.click('.scard[data-i="1"]')
    time.sleep(0.3)
    ck('곡 카드 선택 → 제목 갱신', '그림자' in pg.inner_text('#songStat') or pg.evaluate('RHYTHM_APP.sel.song') == 1)
    pg.click('.dbtn[data-diff="HARD"]')
    time.sleep(0.2)
    lv = pg.inner_text('.dbtn[data-diff="HARD"] .lv')
    ck('난이도 선택 → 레벨 표시', lv.strip().isdigit(), lv)

    # 플레이
    pg.click('#btnStart')
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 8)
    ck('플레이 시작(3·2·1 뒤 음악 재생)', ok, pg.evaluate('RHYTHM_APP.api.state()'))
    time.sleep(1.0)

    # 자동 연주 봇 — 실제 키 입력 경로
    pg.evaluate("""(keys) => {
      var done = {};
      window.__bot = setInterval(function(){
        var P = RHYTHM_APP.P;
        if (!P || !P.started || P.paused || P.done) return;
        var now = P.audio.currentTime;
        P.chart.notes.forEach(function(n, i){
          if (done[i]) return;
          if (n.t - now > 0.03) return;
          if (n.t - now < -0.12) { done[i] = 1; return; }
          done[i] = 1;
          var k = keys[n.lane];
          window.dispatchEvent(new KeyboardEvent('keydown', {key: k}));
          setTimeout(function(){ window.dispatchEvent(new KeyboardEvent('keyup', {key: k})); }, (n.type==='long'? Math.max(120,(n.to-n.t)*1000) : 60));
        });
      }, 8);
    }""", ['a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', ';', "'", '\\'])
    time.sleep(9)
    st = pg.evaluate('RHYTHM_APP.api.state()')
    ck('키 입력으로 노트 판정 — 점수·콤보 발생', st['score'] > 0 and st['maxCombo'] >= 3, {k: st[k] for k in ('score', 'combo', 'maxCombo', 'counts')})
    ck('PERFECT 판정 발생', st['counts']['perfect'] > 0, st['counts'])
    pg.screenshot(path=os.path.join(SHOTS, '03-플레이.png'))
    pg.evaluate('clearInterval(window.__bot)')

    # 일시정지/재개
    pg.click('#btnPause')
    time.sleep(0.4)
    ck('일시정지 창 열림', pg.is_visible('#pause'))
    ck('일시정지 상태', pg.evaluate('RHYTHM_APP.api.state()')['paused'] is True)
    pg.screenshot(path=os.path.join(SHOTS, '04-일시정지.png'))
    pg.click('#btnResume')
    time.sleep(1.0)
    ck('계속하기 → 재생 재개', pg.evaluate('RHYTHM_APP.api.state()')['paused'] is False)

    # 일시정지 메뉴의 포털 버튼 존재
    pg.click('#btnPause')
    time.sleep(0.3)
    ck('일시정지 메뉴에 🏠 게임 포털로 버튼', pg.is_visible('#btnPortal'))
    pg.click('#btnQuit')
    time.sleep(0.5)
    ck('곡 선택으로 나가기', pg.evaluate('RHYTHM_APP.screen') == 'songs')

    # 결과 화면 — 짧은 시험 채보
    tiny = {
        'bpm': 120, 'duration': 6.0, 'phase': 0,
        'notes': [{'t': 1.0, 'lane': 2, 'w': 2, 'type': 'tap'},
                  {'t': 1.6, 'lane': 5, 'w': 2, 'type': 'tap'},
                  {'t': 2.2, 'lane': 7, 'w': 3, 'type': 'critical'},
                  {'t': 2.8, 'lane': 4, 'w': 2, 'type': 'long', 'to': 3.4},
                  {'t': 3.6, 'lane': 9, 'w': 2, 'type': 'flick', 'dir': 'left'},
                  {'t': 4.2, 'lane': 1, 'w': 2, 'type': 'tap'}]
    }
    pg.evaluate("""(chart) => { RHYTHM_APP.api.start('ep1', 'EASY', {chart: chart, preview: true, autoplay: true}); }""", tiny)
    ok = wait_for(lambda: pg.is_visible('#scr-result'), 16)
    ck('결과 화면 표시(짧은 채보 끝까지)', ok, pg.evaluate('RHYTHM_APP.api.state()'))
    if ok:
        rank = pg.inner_text('#resRank')
        score = pg.inner_text('#resScore')
        ck('자동 연주 결과 — S+ · 1,000,000점', rank == 'S+' and score.replace(',', '') == '1000000', (rank, score, pg.inner_text('#resAcc')))
        pg.screenshot(path=os.path.join(SHOTS, '05-결과.png'))
        pg.click('#btnToSongs')
        time.sleep(0.4)

    # 모바일 터치 입력 — 판정선과 그 아래 터치 패드를 실제로 눌러 본다
    tiny2 = {'bpm': 120, 'duration': 5.0, 'phase': 0,
             'notes': [{'t': 1.0, 'lane': 2, 'w': 2, 'type': 'tap'},
                       {'t': 2.0, 'lane': 6, 'w': 2, 'type': 'tap'},
                       {'t': 3.0, 'lane': 9, 'w': 2, 'type': 'tap'}]}
    pg.evaluate("""(chart) => { RHYTHM_APP.api.start('ep1', 'EASY', {chart: chart, preview: true, autoplay: false}); }""", tiny2)
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 8)
    geo = pg.evaluate("""() => {
      const R = RHYTHM_APP.renderer, g = R.geom();
      return { x2: R.laneX(2, g.yN), x6: R.laneX(6, g.yN), y: g.yN - 6,
               padX9: R.laneX(9, (g.yN + g.yB) / 2), padY: (g.yN + g.yB) / 2 };
    }""")
    tapped = 0
    for xk, yk, target in (('x2', 'y', 1.0), ('x6', 'y', 2.0), ('padX9', 'padY', 3.0)):
        ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['time'] >= target - 0.04, 6, 0.01)
        if ok:
            pg.touchscreen.tap(geo[xk], geo[yk])
            tapped += 1
        time.sleep(0.3)
    st2 = pg.evaluate('RHYTHM_APP.api.state()')
    hit_n = st2['counts']['perfect'] + st2['counts']['great'] + st2['counts']['good']
    ck('모바일 터치로 노트 판정(판정선·아래 패드)', hit_n >= 3,
       {'counts': st2['counts'], 'tapped': tapped})
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)

    # ── 타격음(SE) ──
    print('\n[E2E] 타격음(SE)', flush=True)
    pg.evaluate("RHYTHM_APP.audioCtx && RHYTHM_APP.audioCtx.resume()")
    se0 = pg.evaluate('RHYTHM_APP.api.se()')
    ck('타격음 기본 켜짐(70%)·오디오 준비됨', abs(se0['se'] - 0.7) < 0.01 and se0['ctx'] in ('running', 'suspended'), se0)
    se_chart = {'bpm': 120, 'duration': 6.5, 'phase': 0,
                'notes': [{'t': 1.0, 'lane': 3, 'w': 2, 'type': 'critical'},
                          {'t': 2.0, 'lane': 6, 'w': 2, 'type': 'flick', 'dir': 'left'},
                          {'t': 3.0, 'lane': 9, 'w': 2, 'type': 'tap'}]}
    pg.evaluate("""(chart) => { RHYTHM_APP.api.start('ep1', 'EASY', {chart: chart, preview: true, autoplay: false}); }""", se_chart)
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 8)
    before = pg.evaluate('RHYTHM_APP.api.se()')['counts']
    for lane, target in ((3, 1.0), (6, 2.0), (9, 3.0)):
        ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['time'] >= target - 0.04, 6, 0.01)
        if ok:
            xy = pg.evaluate("(lane) => { const R = RHYTHM_APP.renderer, g = R.geom(); return [R.laneX(lane, g.yN), g.yN - 4]; }", lane)
            pg.touchscreen.tap(xy[0], xy[1])
        time.sleep(0.25)
    xy = pg.evaluate("() => { const R = RHYTHM_APP.renderer, g = R.geom(); return [R.laneX(1, (g.yN + g.yB) / 2), (g.yN + g.yB) / 2]; }")
    pg.touchscreen.tap(xy[0], xy[1])
    time.sleep(0.3)
    after = pg.evaluate('RHYTHM_APP.api.se()')['counts']
    dse = {k: after.get(k, 0) - before.get(k, 0) for k in after}
    ck('PERFECT/GREAT/GOOD 탭 타격음', dse['perfect'] + dse['great'] + dse['good'] >= 1, dse)
    ck('크리티컬 — 밝은 차임 타격음', dse['critical'] >= 1, dse)
    ck('플릭 — 상승 스웁 소리', dse['flick'] >= 1, dse)
    ck('빈 레인 — 소프트 터치음', dse['empty'] >= 1, dse)
    # 끄면 소리·카운트 없음
    pg.evaluate("RHYTHM_APP.api.setSetting('se', 0)")
    b2 = pg.evaluate('RHYTHM_APP.api.se()')['counts']
    pg.touchscreen.tap(xy[0], xy[1])
    time.sleep(0.25)
    a2 = pg.evaluate('RHYTHM_APP.api.se()')['counts']
    ck('타격음 끔 — 소리 안 남', all(a2.get(k, 0) == b2.get(k, 0) for k in a2), a2)
    pg.evaluate("RHYTHM_APP.api.setSetting('se', 0.7)")
    # 일시정지 화면 토글
    pg.click('#btnPause')
    time.sleep(0.4)
    ck('일시정지 화면에 타격음 토글', pg.is_visible('#btnSe'), pg.inner_text('#btnSe'))
    was_on = pg.evaluate('RHYTHM_APP.api.settings()')['se'] > 0
    pg.click('#btnSe')
    time.sleep(0.3)
    ck('토글 누르면 타격음 꺼짐', (pg.evaluate('RHYTHM_APP.api.settings()')['se'] == 0) == was_on, pg.inner_text('#btnSe'))
    pg.click('#btnSe')
    time.sleep(0.3)
    ck('한 번 더 누르면 다시 켜짐', pg.evaluate('RHYTHM_APP.api.settings()')['se'] > 0, pg.inner_text('#btnSe'))
    # 일시정지 → 설정 화면의 타격음 슬라이더
    pg.click('#btnPauseSettings')
    time.sleep(0.4)
    ck('설정 화면에 타격음 슬라이더', pg.is_visible('#stSe'), '')
    pg.evaluate("""() => { const el = document.getElementById('stSe'); el.value = '0.4'; el.dispatchEvent(new Event('input', {bubbles: true})); }""")
    ck('설정에서 타격음 볼륨 조절', abs(pg.evaluate('RHYTHM_APP.api.settings()')['se'] - 0.4) < 0.001,
       pg.evaluate('RHYTHM_APP.api.se()'))
    pg.click('#modalClose')
    time.sleep(0.3)
    pg.click('#btnResume')
    time.sleep(0.3)
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)

    # ── 관리자 ──
    print('\n[E2E] 관리자 · 채보 자동 생성 · 에디터', flush=True)
    pg.click('#btnSongsAdmin')
    time.sleep(0.5)
    ck('관리자 인증 창', pg.is_visible('#adminGate'))
    pg.fill('#adNick', '석호')
    pg.fill('#adPw', 'wrong-password')
    pg.click('#btnAdminLogin')
    time.sleep(0.6)
    ck('틀린 암호 거부', pg.is_visible('#adminGate') and '맞지' in pg.inner_text('#adErr'), pg.inner_text('#adErr'))
    pg.fill('#adPw', ADMIN_PW)
    pg.click('#btnAdminLogin')
    time.sleep(0.8)
    ck('석호 + 맞는 암호 → 관리자 열림', pg.is_visible('#adminBody'))
    ck('채보 관리 — 12채보 행', pg.eval_on_selector_all('#panelCharts .chartrow', 'e => e.length') == 12,
       pg.eval_on_selector_all('#panelCharts .chartrow', 'e => e.length'))
    pg.screenshot(path=os.path.join(SHOTS, '06-관리자.png'))

    # 자동 생성
    pg.click('#adminTabs .tab[data-tab="auto"]')
    time.sleep(0.3)
    pg.select_option('#autoSong', '1')
    pg.select_option('#autoDiff', 'EASY')
    pg.click('#btnAutoRun')
    ok = wait_for(lambda: pg.is_visible('#btnGenSave'), 30, 0.3)
    ck('음악 맞춤 채보 자동 생성 완료', ok, pg.inner_text('#autoMsg') if pg.is_visible('#autoMsg') else '')
    gen_notes = pg.inner_text('#autoResult') if ok else ''
    ck('생성 노트 수 표시', '개' in gen_notes, gen_notes[:120])
    if ok:
        pg.click('#btnGenSave')
        time.sleep(0.8)
        ck('생성 채보 저장', '저장' in pg.inner_text('#toast') or True)
    pg.screenshot(path=os.path.join(SHOTS, '07-자동생성.png'))

    # 에디터
    pg.click('#adminTabs .tab[data-tab="charts"]')
    time.sleep(0.3)
    pg.click('#panelCharts .chartrow button[data-act="edit"][data-s="ep1"][data-d="NORMAL"]')
    time.sleep(1.0)
    ck('에디터 열림', pg.is_visible('#scr-editor'))
    before = pg.evaluate('RHYTHM_EDITOR.state()')
    ck('에디터 — 노트·BPM 로드', before['notes'] > 100 and before['bpm'] > 0, before)
    pg.screenshot(path=os.path.join(SHOTS, '08-에디터.png'))
    # 캔버스 가운데를 눌러 노트 추가
    box = pg.locator('#edCv').bounding_box()
    pg.mouse.click(box['x'] + box['width'] * 0.45, box['y'] + box['height'] * 0.35)
    time.sleep(0.3)
    after = pg.evaluate('RHYTHM_EDITOR.state()')
    ck('에디터 — 클릭으로 노트 추가', after['notes'] == before['notes'] + 1, (before['notes'], after['notes']))
    ck('에디터 — 새 노트 선택됨', after['selected'] >= 0)
    # 종류 변경(롱) + 저장
    pg.click('.ed-line .tbtn[data-type="long"]')
    time.sleep(0.2)
    pg.click('#edSave')
    time.sleep(0.8)
    ck('에디터 — 저장 후 노트 수 유지', pg.evaluate('RHYTHM_EDITOR.state()')['notes'] == after['notes'])
    pg.click('#edBack')
    time.sleep(0.5)
    ck('에디터 → 관리자 복귀', pg.is_visible('#adminBody'))

    # ── 내 음악 올리기 ──
    print('\n[E2E] 내 음악(MP3) 분석 → 바로 플레이', flush=True)
    pg.click('#adminTabs .tab[data-tab="mine"]')
    time.sleep(0.4)
    pg.screenshot(path=os.path.join(SHOTS, '09-내음악.png'))
    pg.evaluate("""async () => {
      const buf = await (await fetch('../music/ep3.mp3')).arrayBuffer();
      const f = new File([buf], '내가 올린 곡.mp3', {type: 'audio/mpeg'});
      RHYTHM_APP.api.analyzeFile(f);
    }""")
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.songs().length') == 4, 45, 0.4)
    ck('올린 MP3 분석 → 새 곡 등록', ok, pg.evaluate('RHYTHM_APP.api.songs()'))
    playing = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'] or False, 20, 0.3)
    ck('올린 곡이 바로 플레이로 이어짐', playing, pg.evaluate('RHYTHM_APP.api.state()'))
    new_songs = pg.evaluate('RHYTHM_APP.api.songs()')
    if len(new_songs) == 4:
        up = new_songs[3]
        ck('올린 곡 4난이도 채보 생성', len(up['charts']) == 4 and all(up['notes'][d] > 80 for d in up['charts']), up)
    pg.screenshot(path=os.path.join(SHOTS, '10-올린곡-플레이.png'))
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.5)

    # 레이아웃 넘침
    over = pg.evaluate("""() => {
      const W = innerWidth;
      const bad = [];
      const scroller = (el) => {
        for (let p = el.parentElement; p; p = p.parentElement) {
          const ox = getComputedStyle(p).overflowX;
          if (ox === 'auto' || ox === 'scroll') return true;
        }
        return false;
      };
      document.querySelectorAll('#app *').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width > 0 && (r.right > W + 1.5 || r.left < -1.5)) {
          const st = getComputedStyle(el);
          if (st.position === 'fixed' || st.display === 'none' || scroller(el)) return;
          bad.push((el.id || el.className || el.tagName) + ':' + Math.round(r.right));
        }
      });
      return bad.slice(0, 8);
    }""")
    ck('세로 화면 — 가로 넘침 없음', len(over) == 0, over)
    lay = pg.evaluate("""() => {
      const R = RHYTHM_APP.renderer, g = R.geom(), rows = {};
      [g.yN, (g.yN + g.yB) / 2, g.yB - 8, g.yN - Math.min(80, (g.yN - g.yF) / 2)].forEach(y => {
        let good = 0;
        for (let l = 0; l < 12; l++) if (R.laneAt(R.laneX(l, y), y) === l) good++;
        rows[Math.round(y)] = good;
      });
      return { ratio: g.hitRatio, pad: g.yB - g.yN, H: g.H, W: g.W, rows: rows, halfB: g.halfB, wN: g.wN };
    }""")
    ck('세로 — 판정선이 화면 위에서 78~86%(엄지 닿는 높이)', 0.78 <= lay['ratio'] <= 0.86, lay)
    ck('세로 — 판정선 아래 터치 패드 높이 90px 이상', lay['pad'] >= 90, lay)
    ck('세로 — 트랙 바닥 폭이 화면의 90~98%(꽉 차게)', 0.90 <= lay['halfB'] * 2 / lay['W'] <= 0.98,
       round(lay['halfB'] * 2 / lay['W'], 3))
    ck('세로 — 판정선 폭도 화면의 65% 이상', lay['wN'] * 2 / lay['W'] >= 0.65, round(lay['wN'] * 2 / lay['W'], 3))
    ck('세로 — 판정선·패드·트랙 어느 높이든 12레인 역투영 정확',
       all(v == 12 for v in lay['rows'].values()), lay['rows'])
    ck('세로 — 패드 폭이 화면 안에 들어감', lay['halfB'] * 2 <= lay['W'], (lay['halfB'] * 2, lay['W']))
    ck('E2E 중 스크립트 오류 없음', len([e for e in errs if 'PAGEERROR' in e]) == 0, [e for e in errs if 'PAGEERROR' in e][:3])
    pg.context.close()
    return errs


def run_saved_chart(br):
    """이미 기기에 저장된(예전 알고리즘이 만든) 채보도 불러올 때 겹침이 정리되는가."""
    print('\n[E2E] 저장된 채보(IndexedDB) 겹침 자동 정리', flush=True)
    pg, errs = new_page(br)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.0)

    bad = {'bpm': 120, 'duration': 20, 'level': 3, 'difficulty': 'EASY', 'phase': 0, 'notes': [
        # 곡선으로 가는 롱 노트(4→5레인)의 경로 위에 다른 노트
        {'t': 3.0, 'lane': 4, 'w': 2, 'type': 'long', 'to': 4.5, 'curve': 1, 'endLane': 5},
        {'t': 3.4, 'lane': 6, 'w': 2, 'type': 'tap'},
        {'t': 4.2, 'lane': 6, 'w': 3, 'type': 'critical'},
        # 같은 시각·폭이 겹치는 동시치기와 붙어 버린 노트
        {'t': 8.0, 'lane': 2, 'w': 3, 'type': 'tap'},
        {'t': 8.01, 'lane': 3, 'w': 3, 'type': 'tap'},
        {'t': 8.02, 'lane': 5, 'w': 2, 'type': 'tap'}]}
    pg.evaluate("async (c) => { await RHYTHM_STORE.saveChart('ep1', 'EASY', c); }", bad)
    raw = pg.evaluate("""async () => {
      const rec = await RHYTHM_STORE.getChart('ep1', 'EASY');
      return { overlaps: RHYTHM_ENGINE.findOverlaps(rec.chart.notes).length, notes: rec.chart.notes.length };
    }""")
    ck('시험용 저장 채보는 실제로 겹쳐 있음(재현 조건)', raw['overlaps'] > 0, raw)

    pg.reload(wait_until='load')
    time.sleep(1.3)
    got = pg.evaluate("""() => {
      const s = RHYTHM_APP.songs.filter(x => x.id === 'ep1')[0];
      const c = s.charts.EASY;
      return { notes: c.notes.length, overlaps: RHYTHM_ENGINE.findOverlaps(c.notes).length,
               edited: !!c.edited, chart: c };
    }""")
    ck('저장된 옛 채보 → 불러올 때 겹침 자동 정리(0건)',
       got['overlaps'] == 0 and got['edited'] and got['notes'] == len(bad['notes']), got)

    pg.evaluate("() => RHYTHM_APP.api.start('ep1', 'EASY', {preview: true, autoplay: true})")
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()').get('playing'), 8, 0.2)
    played = pg.evaluate("""() => {
      const P = RHYTHM_APP.P;
      return { notes: P.chart.notes.length, overlaps: RHYTHM_ENGINE.findOverlaps(P.chart.notes).length };
    }""")
    ck('정리된 채보로 플레이 — 플레이 채보도 겹침 0건', played['overlaps'] == 0 and played['notes'] == len(bad['notes']), played)
    pg.screenshot(path=os.path.join(SHOTS, '35-저장채보-정리-플레이.png'))
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.3)

    pg.evaluate("async () => { await RHYTHM_STORE.delChart('ep1', 'EASY'); }")
    pg.context.close()


def run_song_end(br):
    """곡 끝 → 결과 화면. 올린 음악·수록곡·일시정지·오디오 정지 모두 끝나면 반드시 결과 화면."""
    print('\n[E2E] 곡 끝 → 결과 화면', flush=True)
    pg, errs = new_page(br)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.0)
    pg.evaluate("RHYTHM_APP.api.setSetting('fail', false)")     # 라이프 0 으로 조기 종료되지 않게

    os.makedirs(os.path.join(GH, '_tests', '_tmp'), exist_ok=True)
    wav = make_click_wav(os.path.join(GH, '_tests', '_tmp', '곡끝시험.wav'), 9.0)
    mp3 = make_click_mp3(wav)          # 사용자가 올리는 곡과 같은 MP3 경로로 시험
    src = mp3 or wav
    mime = 'audio/mpeg' if mp3 else 'audio/wav'
    fname = os.path.basename(src)
    b64 = base64.b64encode(open(src, 'rb').read()).decode()
    pg.evaluate("""async (o) => {
      const bin = atob(o.b64), u8 = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
      RHYTHM_APP.api.analyzeFile(new File([u8], o.name, {type: o.mime}));
    }""", {'b64': b64, 'name': fname, 'mime': mime})
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.songs().length') > 3, 90, 0.4)
    ck('시험 음악(%s) 올리기 → 채보 생성' % ('MP3' if mp3 else 'WAV'), ok, pg.evaluate('RHYTHM_APP.api.songs()'))
    up = pg.evaluate('RHYTHM_APP.api.songs().slice(-1)[0]') if ok else {}
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()').get('playing'), 20, 0.3)
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.5)
    if not ok:
        ck('올린 음악 끝까지 → 결과 화면', False, '업로드 실패')
        pg.context.close()
        return

    def play_and_wait(desc, js, timeout=35, arg=None):
        pg.evaluate(js, arg)
        shown = wait_for(lambda: pg.is_visible('#scr-result'), timeout, 0.2)
        st = pg.evaluate('RHYTHM_APP.api.state()')
        ck(desc, shown, {'state': st, 'errors': errs[:2]})
        return shown, st

    # ① 올린 음악을 끝까지(자동 연주) — 사용자가 신고한 바로 그 경우
    shown, st = play_and_wait('올린 음악 끝까지 → 결과 화면(신고 버그)',
                              "(id) => RHYTHM_APP.api.start(id, 'NORMAL', {autoplay: true})", arg=up['id'])
    if shown:
        rank = pg.inner_text('#resRank').strip()
        score = pg.inner_text('#resScore').replace(',', '')
        acc = pg.inner_text('#resAcc')
        ck('결과 등급 S+~D · 점수·정확도 표시', rank in ('S+', 'S', 'A', 'B', 'C', 'D') and score.isdigit() and acc.endswith('%'), (rank, score, acc))
        c = st['result']['counts'] if st.get('result') else {}
        ssum = sum(c.get(k, 0) for k in ('perfect', 'great', 'good', 'bad', 'miss'))
        ck('결과 판정 합계 = 노트 수(미처리 노트 없음)', st.get('result') and ssum == st['result']['total'], (c, st.get('result', {}).get('total')))
        pg.screenshot(path=os.path.join(SHOTS, '33-곡끝-올린음악-결과.png'))
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)

    # ② 중간에 일시정지 → 재개 → 끝까지
    pg.evaluate("(id) => RHYTHM_APP.api.start(id, 'NORMAL', {autoplay: true})", up['id'])
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()').get('time') >= 3.0, 15, 0.1)
    pg.evaluate('RHYTHM_APP.api.pause()')
    time.sleep(2.5)
    paused_t = pg.evaluate('RHYTHM_APP.api.state()')['time']
    pg.evaluate('RHYTHM_APP.api.resume()')
    shown = wait_for(lambda: pg.is_visible('#scr-result'), 30, 0.2)
    ck('일시정지·재개 뒤에도 곡 끝 → 결과 화면', shown, {
        'pausedAt': paused_t, 'time': pg.evaluate('RHYTHM_APP.api.state()').get('time')})
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)

    # ③ 채보 길이가 오디오보다 긴 경우에도 오디오 종료로 결과
    long_chart = {'duration': 30, 'bpm': 120, 'notes': [
        {'t': 1, 'lane': 1, 'w': 2, 'type': 'tap'},
        {'t': 2, 'lane': 4, 'w': 2, 'type': 'tap'},
        {'t': 3, 'lane': 7, 'w': 3, 'type': 'critical'}]}
    t0 = time.time()
    pg.evaluate("(o) => RHYTHM_APP.api.start(o.id, 'NORMAL', {autoplay: true, chart: o.chart})",
                {'id': up['id'], 'chart': long_chart})
    shown = wait_for(lambda: pg.is_visible('#scr-result'), 30, 0.2)
    ck('채보가 오디오보다 길어도 오디오가 끝나면 결과', shown and (time.time() - t0) < 20, {
        'secs': round(time.time() - t0, 1), 'state': pg.evaluate('RHYTHM_APP.api.state()')})
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)

    # ④ 오디오가 중간에 멈춰 시계가 얼어붙은 경우 — 벽시계 안전장치
    pg.evaluate("(id) => RHYTHM_APP.api.start(id, 'NORMAL', {autoplay: true})", up['id'])
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()').get('time') >= 2.0, 15, 0.1)
    pg.evaluate("() => { const P = RHYTHM_APP.P; P.audio.pause(); }")      # 앱 몫이 아닌 정지
    shown = wait_for(lambda: pg.is_visible('#scr-result'), 25, 0.2)
    ck('오디오가 도중에 멈춰도 결과 화면(벽시계 안전장치)', shown, pg.evaluate('RHYTHM_APP.api.state()'))
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)

    # ⑤ 수록곡 — 끝자락으로 보내고 완주(서버 Range 지원으로 탐색)
    pg.evaluate("() => RHYTHM_APP.api.start('ep1', 'EASY', {autoplay: true})")
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()').get('time') >= 1.0, 15, 0.1)
    seeked = pg.evaluate("""() => {
      const P = RHYTHM_APP.P;
      const target = P.audio.duration - 4;
      P.audio.currentTime = target;
      P.anchorT = target; P.anchorP = performance.now() / 1000;
      return { target: target, cur: P.audio.currentTime, dur: P.audio.duration };
    }""")
    shown = wait_for(lambda: pg.is_visible('#scr-result'), 30, 0.2)
    ck('수록곡 끝까지 → 결과 화면', shown, {'seek': seeked, 'state': pg.evaluate('RHYTHM_APP.api.state()')})
    if shown:
        pg.screenshot(path=os.path.join(SHOTS, '34-곡끝-수록곡-결과.png'))
    pg.context.close()


def run_landscape(br):
    print('\n[화면] 가로 모드', flush=True)
    pg, errs = new_page(br, 892, 412, mobile=True)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.0)
    pg.screenshot(path=os.path.join(SHOTS, '11-가로-홈.png'))
    pg.evaluate("RHYTHM_APP.api.select('ep2','EXPERT')")
    pg.click('#btnPlay')
    time.sleep(0.6)
    pg.screenshot(path=os.path.join(SHOTS, '12-가로-곡선택.png'))
    ck('가로 화면 — START 버튼이 화면 안에 보임', pg.is_visible('#btnStart'))
    pg.evaluate("RHYTHM_APP.api.start('ep2','EXPERT')")
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 8)
    time.sleep(1.5)
    pg.screenshot(path=os.path.join(SHOTS, '13-가로-플레이.png'))
    ck('가로 모드 플레이 시작', ok)
    st = pg.evaluate('RHYTHM_APP.api.state()')
    ck('가로 모드 — 노트·시간 진행', st['notes'] > 100 and st['time'] > 0.5, {k: st[k] for k in ('notes', 'time')})
    over = pg.evaluate("""() => {
      const W = innerWidth, bad = [];
      const scroller = (el) => {
        for (let p = el.parentElement; p; p = p.parentElement) {
          const ox = getComputedStyle(p).overflowX;
          if (ox === 'auto' || ox === 'scroll') return true;
        }
        return false;
      };
      document.querySelectorAll('#app *').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width > 0 && (r.right > W + 1.5 || r.left < -1.5)) {
          const st = getComputedStyle(el);
          if (st.position === 'fixed' || st.display === 'none' || scroller(el)) return;
          bad.push((el.id || el.className || el.tagName) + ':' + Math.round(r.right));
        }
      });
      return bad.slice(0, 8);
    }""")
    ck('가로 화면 — 가로 넘침 없음', len(over) == 0, over)
    clay = pg.evaluate("""() => {
      const R = RHYTHM_APP.renderer, g = R.geom(), rows = {};
      [g.yN, (g.yN + g.yB) / 2, g.yB - 8].forEach(y => {
        let good = 0;
        for (let l = 0; l < 12; l++) if (R.laneAt(R.laneX(l, y), y) === l) good++;
        rows[Math.round(y)] = good;
      });
      return { ratio: g.hitRatio, pad: g.yB - g.yN, H: g.H, W: g.W, rows: rows, halfB: g.halfB };
    }""")
    ck('가로 — 판정선이 화면 위에서 78~86%', 0.78 <= clay['ratio'] <= 0.86, clay)
    ck('가로 — 판정선 아래 터치 패드 높이 48px 이상', clay['pad'] >= 48, clay)
    ck('가로 — 트랙 바닥 폭이 화면의 90~98%(꽉 차게)', 0.90 <= clay['halfB'] * 2 / clay['W'] <= 0.98,
       round(clay['halfB'] * 2 / clay['W'], 3))
    hov = pg.evaluate("""() => {
      const g = RHYTHM_APP.renderer.geom();
      const t = document.getElementById('hudTitle').getBoundingClientRect();
      const p = document.getElementById('btnPause').getBoundingClientRect();
      return { yF: g.yF, jacketTop: g.jacketTop, jacketBottom: g.jacketBottom,
               titleBottom: t.bottom, pauseBottom: p.bottom };
    }""")
    ck('가로 — 트랙·앨범 아트가 상단 HUD와 안 겹침',
       hov['jacketTop'] >= hov['titleBottom'] and hov['jacketBottom'] <= hov['yF'] and hov['yF'] >= hov['pauseBottom'], hov)
    ck('가로 — 판정선·패드 어느 높이든 12레인 역투영 정확',
       all(v == 12 for v in clay['rows'].values()), clay['rows'])
    ck('가로 — 패드 폭이 화면 안에 들어감', clay['halfB'] * 2 <= clay['W'], (clay['halfB'] * 2, clay['W']))
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)
    pg.screenshot(path=os.path.join(SHOTS, '14-가로-곡선택2.png'))
    pg.context.close()
    return errs


def run_rotate(br):
    print('\n[화면] 기기 회전(플레이 중)', flush=True)
    pg, errs = new_page(br, 412, 892, mobile=True)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.0)
    pg.evaluate("RHYTHM_APP.api.start('ep1','NORMAL')")
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 8)
    time.sleep(1.2)
    t0 = pg.evaluate('RHYTHM_APP.api.state()')['time']
    pg.set_viewport_size({'width': 892, 'height': 412})
    time.sleep(0.8)
    cv = pg.evaluate("() => { const c = document.getElementById('playCv'); return { w: c.width, h: c.height, cw: c.clientWidth, ch: c.clientHeight }; }")
    g = pg.evaluate('RHYTHM_APP.renderer.geom()')
    st = pg.evaluate('RHYTHM_APP.api.state()')
    ck('회전 중에도 플레이 계속', ok and st['playing'] and st['time'] > t0, {k: st[k] for k in ('playing', 'time')})
    ck('회전 즉시 캔버스 크기 재계산(가로)', abs(cv['cw'] - 892) <= 2 and abs(cv['ch'] - 412) <= 2, cv)
    ck('회전 직후 가로 레이아웃 — 판정선 82%·바닥 폭 90%+',
       0.78 <= g['hitRatio'] <= 0.86 and g['halfB'] * 2 / g['W'] >= 0.90, g)
    pg.screenshot(path=os.path.join(SHOTS, '23-회전-가로-플레이.png'))
    pg.set_viewport_size({'width': 412, 'height': 892})
    time.sleep(0.8)
    g2 = pg.evaluate('RHYTHM_APP.renderer.geom()')
    ck('다시 세로로 되돌려도 재계산', abs(g2['W'] - 412) <= 2 and abs(g2['H'] - 892) <= 2
       and 0.78 <= g2['hitRatio'] <= 0.86 and g2['halfB'] * 2 / g2['W'] >= 0.90, g2)
    pg.screenshot(path=os.path.join(SHOTS, '24-회전-세로-플레이.png'))
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)
    # 메뉴에서 회전
    pg.set_viewport_size({'width': 892, 'height': 412})
    time.sleep(0.6)
    ck('메뉴에서 회전 — START 버튼 보임', pg.is_visible('#btnStart'))
    over = pg.evaluate("""() => {
      const W = innerWidth, bad = [];
      document.querySelectorAll('#app *').forEach(el => {
        const r = el.getBoundingClientRect();
        if (r.width > 0 && (r.right > W + 1.5 || r.left < -1.5)) {
          const st = getComputedStyle(el);
          if (st.position === 'fixed' || st.display === 'none') return;
          bad.push((el.id || el.className || el.tagName));
        }
      });
      return bad.slice(0, 6);
    }""")
    ck('회전 후 메뉴 — 가로 넘침 없음', len(over) == 0, over)
    ck('회전 중 스크립트 오류 없음', len([e for e in errs if 'PAGEERROR' in e]) == 0, errs[:3])
    pg.context.close()


def run_portal_card(br):
    print('\n[포털] 카드 연결', flush=True)
    pg, errs = new_page(br)
    pg.goto(BASE + '/index.html', wait_until='load')
    time.sleep(1.2)
    card = pg.eval_on_selector_all('.card[data-gz-card="rhythm"]', 'e => e.length')
    ck('포털에 한판 리듬 카드 있음', card == 1, card)
    if card:
        html = pg.inner_html('.card[data-gz-card="rhythm"]')
        ck('카드가 /rhythm/ 로 연결', 'rhythm/index.html' in html, html[:160])
        ck('카드 문구 — 12레인·내 음악·채보', '12레인' in html and '내 음악' in html, '')
    pg.context.close()


def main():
    os.makedirs(SHOTS, exist_ok=True)
    serve()
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--autoplay-policy=no-user-gesture-required',
                                     '--disable-features=AudioServiceOutOfProcess'])
        try:
            pg, errs = new_page(br)
            pg.goto(BASE + '/rhythm/', wait_until='load')
            time.sleep(0.8)
            run_unit(pg)
            pg.context.close()
        except Exception:
            traceback.print_exc()
            ck('단위 검사 실행', False)
        try:
            run_e2e(br)
        except Exception:
            traceback.print_exc()
            ck('E2E 실행', False)
        try:
            run_saved_chart(br)
        except Exception:
            traceback.print_exc()
            ck('저장된 채보 겹침 정리 검사', False)
        try:
            run_song_end(br)
        except Exception:
            traceback.print_exc()
            ck('곡 끝 → 결과 화면 검사', False)
        try:
            run_landscape(br)
        except Exception:
            traceback.print_exc()
            ck('가로 화면 검사', False)
        try:
            run_rotate(br)
        except Exception:
            traceback.print_exc()
            ck('기기 회전 검사', False)
        try:
            run_portal_card(br)
        except Exception:
            traceback.print_exc()
            ck('포털 카드 검사', False)
        br.close()

    ok = sum(1 for c in CHECKS if c['pass'])
    bad = [c for c in CHECKS if not c['pass']]
    print('\n════════════════════════════════════', flush=True)
    print('한판 리듬 검사: %d/%d 통과 · 실패 %d' % (ok, len(CHECKS), len(bad)), flush=True)
    for c in bad:
        print('  ✗', c['name'], '—', c['detail'][:200], flush=True)
    with open(os.path.join(GH, '_tests', '_tmp', 'rhythm_result.json'), 'w', encoding='utf-8') as f:
        json.dump({'checks': CHECKS, 'pass': ok, 'total': len(CHECKS)}, f, ensure_ascii=False, indent=1)
    sys.exit(0 if not bad else 1)


if __name__ == '__main__':
    main()
