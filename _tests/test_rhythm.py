#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 리듬 — 단위 + 실브라우저 E2E + 무조건 가로모드 + 곡당 1채보(v5) 검증.

  python3 work/gh_games/_tests/test_rhythm.py

검사 항목
  [단위] 판정 창·점수·콤보·라이프·롱 노트·채보 정리(정규화)
  [단위] 보컬 대역 분석 · BPM/위상 정밀 · 곡당 1채보 생성기 · 동시치기 0건
  [단위] v4 — 스테레오 Mid/Side 중앙 보컬 분리 · 어택 시작 시각 · 보컬 구간 게이트
  [단위] 손가락 위치 보정(hitAt 좌우 ±1레인) · 겹침 0건
  [E2E ] 곡 선택(곡당 LV) → 플레이 → 키 입력 판정 → 일시정지/재개 → 결과
  [E2E ] 모바일 터치 — 빗나간 손가락 보정·터치 패드·회전 좌표
  [E2E ] 관리자(석호) 인증 → 채보 자동 생성(곡당 1개) → 저장 → 에디터
  [E2E ] 내 음악 올리기(MP3) → 보컬 분석 → 채보 1개 → 바로 플레이
  [E2E ] 예전 4단계로 저장된 내 음악 → 곡당 1채보(v5) 자동 업그레이드
  [단위] 앨범 표지 — ID3v2.2/2.3/2.4 APIC·제목·가수 추출 · 파일명 정리 · 검색 점수
  [E2E ] 내 음악 표지 — MP3 태그 그림 · iTunes 검색 · 일괄 🖼️ 표지 찾기 · 내 사진 고정
  [화면] 세로 뷰포트 강제 가로 회전(#app 90°) + 좌표 역변환 + 가로 레이아웃
  [화면] 작은 폰(360×740·393×851·851×393·640×320) — 큰 START ▶ 비잘림 + 오른쪽 도움말
  [화면] 결과 화면 풀사이즈 2단(표지·등급 링·점수·정확도 / 판정 5종·비율 바·MAX COMBO·큰 버튼) — 4종 화면 비잘림
  [화면] 홈 2×2 버튼(화면 방향 바꾸기 제거) · 곡 선택 오른쪽 도움말 카드
  [화면] 화면 모드 — 🖥️ 가로모드 / 👍 엄지 세로모드(홈 선택·저장·기기 회전과 무관하게 고정)
  [화면] 엄지 세로모드 — 실제 세로 화면(393×851)·홈/곡 선택 1단·세로 판정선 80%·엄지 터치 패드·
         12레인 역투영·판정선 아래 터치 판정·결과 세로 1단(위아래)·에디터/관리자 비잘림·가로 화면의 430×900 세로 프레임
  [E2E ] 공개곡 — public-songs.json 읽기·🌐 공개 배지·원격 채보 캐시·음원 스트리밍·폴백
  [E2E ] 공개 등록 파일(MP3·표지·채보 base64 묶음·20MB 경고) · 공개 취소 파일 · 읽기 전용
  [단위] 클라이맥스 두 손 동시치기(정확히 2노트·반대 손·3개 금지) · 단일 타격음 · 멀티터치 판정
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
DIFFS = ['EASY', 'BASIC', 'NORMAL', 'HARD', 'EXPERT', 'MASTER', 'INSANE', 'OVERDRIVE']  # 옛 채보(마이그레이션 시험용)
CHECKS = []
T0 = time.time()


def ck(name, cond, detail=''):
    CHECKS.append({'name': name, 'pass': bool(cond), 'detail': str(detail)[:400]})
    print(('  ✓ ' if cond else '  ✗ ') + name + (('  — ' + str(detail)[:220]) if detail and not cond else ''), flush=True)
    return bool(cond)


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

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


def pub_list_json(songs, **kw):
    d = {'format': 'hanpan-rhythm-public-songs', 'version': 1, 'updated': '2026-12-14', 'songs': songs}
    d.update(kw)
    return json.dumps(d, ensure_ascii=False)


def new_page(br, w=412, h=892, mobile=True, public='empty'):
    """public='empty' — 공개곡 목록을 빈 목록으로 고정한다(수록곡 13곡 기준 검사가 흔들리지 않게).
    public='real' — 저장소의 진짜 public-songs.json 을 받는다.
    public=[...] 또는 JSON 문자열 — 그 내용을 목록으로 쓴다."""
    ctx = br.new_context(viewport={'width': w, 'height': h}, has_touch=mobile, is_mobile=mobile,
                         device_scale_factor=1)
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append('PAGEERROR ' + str(e)))
    if public != 'real':
        body = pub_list_json(public) if isinstance(public, list) else (pub_list_json([]) if public == 'empty' else str(public))
        pg.route('**/public-songs.json*', lambda route: route.fulfill(
            status=200, content_type='application/json; charset=utf-8', body=body))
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

  /* 2) 만점·정확도 */
  function chart(n, gap, dur) {
    var notes = [];
    for (var i = 0; i < n; i++) notes.push({ t: 1 + i * gap, lane: i % 10, w: 2, type: 'tap' });
    return { id: 'u', title: 't', bpm: 120, duration: dur || (n * gap + 2), notes: notes };
  }
  var run = E.createRun(chart(10, 0.5), {});
  for (var i = 0; i < 10; i++) { E.hit(run, run.notes[i].lane, run.notes[i].t, {}); }
  E.update(run, 8);
  var res = E.finish(run);
  out.perfectScore = res.score;
  out.perfectAcc = Math.round(res.accuracy * 10000) / 10000;
  out.perfectRank = res.rank;

  /* 3) 일부 MISS */
  run = E.createRun(chart(10, 0.5), {});
  for (i = 0; i < 5; i++) E.hit(run, run.notes[i].lane, run.notes[i].t, {});
  E.update(run, 8);
  res = E.finish(run);
  out.missScore = res.score;
  out.missCount = res.counts.miss;
  out.lifeLow = run.life;

  /* 4) 롱 노트 */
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

  /* 5) 채보 정규화 */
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
  out.norm = { notes: nb.notes.length, bpm: nb.bpm, ok: nb.notes.every(function (n) {
    return n.lane >= 0 && n.lane + n.w <= 12 && n.t >= 0 && E.TYPES[n.type];
  }), valid: E.validateChart(nb).ok };

  /* 5b) 2칸 고정 너비 (2026-12-22) — 모든 노트 w = 2, 다른 폭 노트는 중심 유지하며 옮긴다 */
  function norm1(notes) { return E.normalizeChart({ bpm: 120, duration: 20, notes: notes }).notes; }
  var wFixed = {
    min: E.MIN_W, max: E.MAX_W, rawMax: E.RAW_W_MAX,
    w2: norm1([{ t: 1, lane: 4, w: 2, type: 'tap' }])[0],
    w3: norm1([{ t: 1, lane: 4, w: 3, type: 'critical' }])[0],
    w4: norm1([{ t: 1, lane: 4, w: 4, type: 'critical' }])[0],
    edge: norm1([{ t: 1, lane: 11, w: 4, type: 'tap' }])[0],
    longw: norm1([{ t: 1, lane: 4, w: 2, type: 'long', to: 2, curve: 2, endLane: 6 }])[0],
    san: Array.prototype.slice.call(E.sanitizeNotes([
      { t: 1, lane: 4, w: 2, type: 'tap' }, { t: 2, lane: 4, w: 3, type: 'tap' }
    ])),
    fixedLane: [E.fixedLane(4, 2), E.fixedLane(4, 3), E.fixedLane(4, 4), E.fixedLane(8, 4)],
    chartW: window.RHYTHM_CHARTS.songs.every(function (s) {
      return s.charts.SONG.notes.every(function (n) {
        return n.w === 2 && Number.isInteger(n.lane) && n.lane >= 0 && n.lane <= 10 &&
          (n.type !== 'long' || (n.endLane === n.lane + Math.round(n.curve || 0) && n.endLane >= 0 && n.endLane <= 10));
      });
    }),
    chartPairs: window.RHYTHM_CHARTS.songs.reduce(function (a, s) {
      return a + E.pairList(s.charts.SONG.notes).length;
    }, 0),
    norm64: (function () {
      var c = E.normalizeChart({ bpm: 120, duration: 20, notes: [
        { t: 1, lane: 4, w: 2, type: 'tap' }, { t: 2, lane: 4, w: 2, type: 'tap' }] });
      var again = E.sanitizeNotes(c.notes);
      return c.notes.every(function (n) { return n.w === 2 && n.lane === 4; }) &&
        JSON.stringify(Array.prototype.slice.call(again)) === JSON.stringify(Array.prototype.slice.call(c.notes));
    })()
  };
  out.wFixed = wFixed;

  /* 6) 손가락 위치 보정 — hitAt(좌우 ±1레인) */
  function fuzzyChart() {
    return { bpm: 120, duration: 10, notes: [
      { t: 2.0, lane: 5, w: 2, type: 'tap', _n: 'a' } ] };
  }
  run = E.createRun(fuzzyChart(), {});
  /* 정확히 노트 안(2칸 고정 폭 5~7) → 맞음 */
  var r0 = E.hitAt(run, 5.2, 2.0, { fuzzy: 1.0 });
  out.fzExact = [r0.hit, r0.judge];
  /* 반 칸 빗나간 6.5 → 노트 폭(5~6)에서 0.5레인 → 보정해서 맞음 */
  var run2 = E.createRun(fuzzyChart(), {});
  var r1 = E.hitAt(run2, 6.5, 2.0, { fuzzy: 1.0 });
  out.fzNear = [r1.hit, r1.judge];
  /* 2.5레인 빗나감 → 안 맞음 */
  var run3 = E.createRun(fuzzyChart(), {});
  var r2 = E.hitAt(run3, 8.5, 2.0, { fuzzy: 1.0 });
  out.fzFar = [r2.hit];
  /* 시간이 판정창 밖(300ms) → 보정해도 안 맞음 */
  var run4 = E.createRun(fuzzyChart(), {});
  var r3 = E.hitAt(run4, 6.0, 2.30, { fuzzy: 1.0 });
  out.fzLate = [r3.hit];
  /* 보통 hit() 는 정확한 레인만 — 키보드 경로가 그대로인지 */
  var run5 = E.createRun(fuzzyChart(), {});
  out.fzKeyboard = [E.hit(run5, 7, 2.0, {}).hit, E.hit(run5, 5, 2.0, {}).hit];
  /* 가까운 시간의 이웃 레인 노트를 먼 레인 노트보다 우선 */
  var two = { bpm: 120, duration: 10, notes: [
    { t: 2.00, lane: 1, w: 2, type: 'tap' }, { t: 2.06, lane: 4, w: 2, type: 'tap' }] };
  run = E.createRun(two, {});
  var r4 = E.hitAt(run, 3.5, 2.04, { fuzzy: 1.0 });   /* 두 노트 사이(거리 같음) — 시간이 가까운 2.06 노트 */
  out.fzNearest = [r4.hit, r4.idx, r4.judge];

  /* 7) 분석기 — 120 BPM 합성 클릭(드럼) */
  function synthDrum(bpm, dur) {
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
  var A120 = A.analyze(synthDrum(120, 20), 22050, {});
  var onsetsOK = A120.onsets.slice(0, 20).every(function (o) {
    var beat = 60 / A120.bpm, pos = (o.t - A120.phase) / beat;
    var d = Math.abs(pos - Math.round(pos));
    return d < 0.06;
  });
  out.analyze = { bpm: A120.bpm, phase: Math.round(A120.phase * 1000) / 1000, onsets: A120.onsets.length, onsetsOK: onsetsOK,
                  vocal: A120.vocal, hasVocEnv: !!A120.vocEnv, hasSus: A120.onsets.every(function (o) { return typeof o.sus === 'number'; }) };

  /* 8) 보컬 대역 분석 — 드럼(60Hz)+모음(220Hz 포먼트) 트랙 */
  function synthVocal(dur) {
    var sr = 22050, n = Math.floor(dur * sr), pcm = new Float32Array(n);
    for (var k = 0; k * 0.5 < dur; k++) {              /* 박마다 킥 */
      var t0 = Math.floor(k * 0.5 * sr);
      for (var j = 0; j < 1200 && t0 + j < n; j++) {
        var env = Math.exp(-j / 220);
        pcm[t0 + j] += 0.95 * env * Math.sin(2 * Math.PI * 55 * j / sr);
        pcm[t0 + j] += 0.30 * env * (Math.random() * 2 - 1);
      }
    }
    for (var v = 0; v * 1.0 + 0.25 < dur; v++) {        /* 1초마다 모음(지속) */
      var s0 = Math.floor((v * 1.0 + 0.25) * sr), len = Math.floor(0.6 * sr);
      for (var q = 0; q < len && s0 + q < n; q++) {
        var e2 = Math.min(1, q / (0.02 * sr)) * Math.exp(-q / (0.95 * sr));
        var ph = 2 * Math.PI * 220 * q / sr;
        pcm[s0 + q] += e2 * (0.45 * Math.sin(ph) + 0.3 * Math.sin(2 * ph) + 0.2 * Math.sin(3 * ph) + 0.12 * Math.sin(5 * ph));
      }
    }
    return pcm;
  }
  var V = A.analyze(synthVocal(20), 22050, {});
  out.vocal = { vocal: V.vocal, ratio: V.vocalRatio, onsets: V.onsets.length,
                susMax: Math.max.apply(null, V.onsets.map(function (o) { return o.sus || 0; })) };
  /* 생성 노트가 보컬 에너지가 살아 있는 곳에 붙는가 */
  var vc = E.normalizeChart(A.generate(V, 'SONG', { seed: 7 }));
  var onVocal = 0, tot = 0;
  vc.notes.forEach(function (n) {
    var idx = Math.round(n.t / V.hopTime);
    var val = V.vocEnv[Math.max(0, Math.min(V.vocEnv.length - 1, idx))] || 0;
    tot++;
    if (val >= 0.35) onVocal++;
  });
  out.vocalAlign = { onVocal: onVocal, tot: tot, ratio: Math.round(onVocal / Math.max(1, tot) * 100) / 100 };
  var drumChart = E.normalizeChart(A.generate(A120, 'SONG', { seed: 7 }));
  var dOnVocal = 0;
  drumChart.notes.forEach(function (n) {
    var idx = Math.round(n.t / A120.hopTime);
    var val = A120.vocEnv[Math.max(0, Math.min(A120.vocEnv.length - 1, idx))] || 0;
    if (val >= 0.35) dOnVocal++;
  });
  out.drumVocal = { vocal: A120.vocal, notes: drumChart.notes.length,
                    longNotes: drumChart.notes.filter(function (n) { return n.type === 'long'; }).length,
                    ratio: Math.round(dOnVocal / Math.max(1, drumChart.notes.length) * 100) / 100 };

  /* 8b) v4 — 스테레오 Mid/Side 중앙 보컬 분리 + 어택 시작 시각 */
  function synthMS(dur) {
    var sr = 22050, n = Math.floor(dur * sr);
    var L = new Float32Array(n), R = new Float32Array(n), c, q;
    for (c = 0; c * 0.8 < dur; c++) {                    /* 좌우로 퍼진 반주 */
      var t0 = Math.floor(c * 0.8 * sr), pa = (c % 2 ? 1 : -1) * 0.8;
      for (q = 0; q < 0.7 * sr && t0 + q < n; q++) {
        var e = Math.min(1, q / (0.008 * sr)) * Math.exp(-q / (0.5 * sr));
        var v = 0.22 * Math.sin(2 * Math.PI * (330 + (c % 4) * 40) * q / sr)
              + 0.14 * Math.sin(2 * Math.PI * 660 * q / sr);
        L[t0 + q] += v * e * (1 + pa); R[t0 + q] += v * e * (1 - pa);
      }
    }
    var vocals = [];
    for (var s2 = 0; s2 * 0.5 + 0.2 < dur; s2++) {       /* 6~11.5초만 정중앙 보컬 */
      var tt = s2 * 0.5 + 0.2;
      if (tt < 6 || tt > 11.5) continue;
      var s0 = Math.floor(tt * sr), len = Math.floor(0.4 * sr), f0 = 220 * Math.pow(2, ((s2 % 5) - 2) / 12);
      vocals.push(Math.round(tt * 1000) / 1000);
      for (q = 0; q < len && s0 + q < n; q++) {
        var en = Math.min(1, q / (0.02 * sr)) * Math.min(1, (len - q) / (0.05 * sr));
        var ph = 2 * Math.PI * f0 * q / sr;
        var vv = en * (0.30 * Math.sin(ph) + 0.20 * Math.sin(2 * ph) + 0.10 * Math.sin(3 * ph) + 0.06 * Math.sin(4 * ph));
        L[s0 + q] += vv; R[s0 + q] += vv;
      }
    }
    return { L: L, R: R, sr: sr, vocals: vocals, dur: dur };
  }
  /* 중앙 전용(보컬만) / 완전 한쪽(반주만) — Mid/Side 분리 정도를 직접 잰다 */
  function synthOnly(dur, mode) {
    var sr = 22050, n = Math.floor(dur * sr);
    var L = new Float32Array(n), R = new Float32Array(n), q, k;
    for (k = 0; k * 0.5 < dur; k++) {
      var t0 = Math.floor(k * 0.5 * sr), len = Math.floor(0.38 * sr), ph0 = 220 * Math.pow(2, ((k % 5) - 2) / 12);
      for (q = 0; q < len && t0 + q < n; q++) {
        var en = Math.min(1, q / (0.02 * sr)) * Math.min(1, (len - q) / (0.05 * sr));
        var ph = 2 * Math.PI * ph0 * q / sr;
        var v = en * (0.32 * Math.sin(ph) + 0.20 * Math.sin(2 * ph) + 0.12 * Math.sin(3 * ph) + 0.06 * Math.sin(4 * ph));
        if (mode === 'center') { L[t0 + q] += v; R[t0 + q] += v; }
        else { L[t0 + q] += v; }                      /* 완전 왼쪽 = |M|=|S| */
      }
    }
    return { L: L, R: R, sr: sr };
  }
  var CEN = synthOnly(6, 'center'), SID = synthOnly(6, 'side');
  var ACen = A.analyze(CEN.L, CEN.sr, { left: CEN.L, right: CEN.R });
  var ASid = A.analyze(SID.L, SID.sr, { left: SID.L, right: SID.R });

  var MS = synthMS(14);
  var monoMS = new Float32Array(MS.L.length);
  for (var im = 0; im < MS.L.length; im++) monoMS[im] = (MS.L[im] + MS.R[im]) * 0.5;
  var AMono = A.analyze(monoMS, MS.sr, {});
  var ASter = A.analyze(MS.L, MS.sr, { left: MS.L, right: MS.R });
  function cntIn(Ax, t0, t1) {
    return Ax.onsets.filter(function (o) { return o.t >= t0 && o.t < t1; }).length;
  }
  var aErrs = [];
  MS.vocals.forEach(function (tv) {
    var best = 9, bt = 0;
    ASter.onsets.forEach(function (o) { var d = Math.abs(o.t - tv); if (d < best) { best = d; bt = o.t; } });
    if (best < 0.12) aErrs.push((bt - tv) * 1000);
  });
  var aMean = aErrs.reduce(function (a2, b2) { return a2 + b2; }, 0) / Math.max(1, aErrs.length);
  var aMax = aErrs.reduce(function (a2, b2) { return Math.max(a2, Math.abs(b2)); }, 0);
  function inVocal(Ax, d) {
    var c2 = E.normalizeChart(A.generate(Ax, d, { seed: 5 }));
    var k = 0;
    c2.notes.forEach(function (n2) {
      var idx = Math.round(n2.t / Ax.hopTime);
      var val = Ax.vocEnv[Math.max(0, Math.min(Ax.vocEnv.length - 1, idx))] || 0;
      if (val >= 0.35) k++;
    });
    return { inV: k, tot: c2.notes.length, ratio: Math.round(k / Math.max(1, c2.notes.length) * 100) };
  }
  out.midside = {
    stereo: ASter.stereo, monoSt: AMono.stereo, vocal: ASter.vocal,
    cenCenter: ACen.centerShare, cenSide: ASid.centerShare, cenMix: ASter.centerShare, sideMix: ASter.sideRatio,
    spans: (ASter.spans || []).length,
    instrMono: cntIn(AMono, 1.0, 5.5), instrStereo: cntIn(ASter, 1.0, 5.5),
    vocalOn: cntIn(ASter, 6.3, 11.5), vocalTruth: MS.vocals.length,
    errN: aErrs.length, errMean: Math.round(aMean * 10) / 10, errMax: Math.round(aMax)
  };
  out.voiceGate = { SONG: inVocal(ASter, 'SONG') };
  out.genVersion = window.RHYTHM_CHARTS.songs.every(function (s3) {
    return !!(s3.charts.SONG && s3.charts.SONG.gen && s3.charts.SONG.gen.version === 5);
  }) && A.generate(ASter, 'SONG', { seed: 1 }).gen.version === 5;

  /* 9) 수록 13곡 × 곡당 1채보 유효성 + 동시 시작 규칙(클라이맥스 2노트만 허용) */
  var songs = window.RHYTHM_CHARTS.songs;
  var issues = [], totals = {}, kinds = {};
  /* 두 노트가 45ms 안에 함께 시작하거나, 롱 노트가 진행 중에 다른 노트가 시작하면 위반.
     2026-12-16 — 클라이맥스에서 짝지어진 두 노트(pair) 한 쌍만 같은 시각에 허용한다. */
  function seqBad(notes) {
    var bad = [];
    for (var i = 1; i < notes.length; i++) {
      if (notes[i].t - notes[i - 1].t < 0.045 - 1e-9) {
        var a = notes[i - 1], b = notes[i];
        var twin = a.pair != null && a.pair === b.pair && Math.abs(a.t - b.t) <= 1e-6 &&
          a.type !== 'long' && b.type !== 'long' &&
          (a.lane + a.w <= 6) !== (b.lane + b.w <= 6);
        /* 2026-12-22 — 클라이맥스 X자 쌍 롱노트(0↔10 대각선 · 같은 시각·끝)는 허용 */
        var xpair = a.pair != null && a.pair === b.pair && Math.abs(a.t - b.t) <= 1e-6 &&
          a.type === 'long' && b.type === 'long' && Math.abs((a.to || 0) - (b.to || 0)) <= 1e-6 &&
          ((a.lane <= 1 && b.lane >= 9 && (a.endLane || 0) >= 9 && (b.endLane || 0) <= 1) ||
           (b.lane <= 1 && a.lane >= 9 && (b.endLane || 0) >= 9 && (a.endLane || 0) <= 1));
        if (!twin && !xpair) bad.push('동시시작 ' + i + ' ' + Math.round((b.t - a.t) * 1000) + 'ms');
      }
    }
    /* 세 개 이상이 한 시각에 시작하면 무조건 위반 */
    var g = {}, k;
    for (i = 0; i < notes.length; i++) { k = Math.round(notes[i].t * 1000); g[k] = (g[k] || 0) + 1; }
    for (k in g) if (g[k] > 2) bad.push('동시 ' + g[k] + '개');
    for (i = 0; i < notes.length; i++) {
      var n = notes[i];
      if (n.type !== 'long') continue;
      for (var j = i + 1; j < notes.length; j++) {
        if (notes[j].t >= n.to - 1e-9) break;
        var m = notes[j];
        if (m.pair != null && m.pair === n.pair && m.type === 'long' && Math.abs(m.t - n.t) <= 1e-6
            && ((n.lane <= 1 && m.lane >= 9 && (n.endLane || 0) >= 9 && (m.endLane || 0) <= 1)
                || (m.lane <= 1 && n.lane >= 9 && (m.endLane || 0) >= 9 && (n.endLane || 0) <= 1))) continue;
        bad.push('롱중 시작 ' + j + ' ' + Math.round((notes[j].t - n.t) * 1000) + 'ms');
      }
    }
    return bad;
  }
  songs.forEach(function (s) {
    var c = s.charts.SONG;
    if (!c) { issues.push(s.id + ' 채보 없음'); return; }
    var v = E.validateChart(c);
    var st = E.chartStats(c);
    totals[s.id] = st.total;
    kinds[s.id] = { long: st.long, flick: st.flick, critical: st.critical };
    if (!v.ok) issues.push(s.id + ': ' + v.errors.slice(0, 3).join('; '));
    var minN = Math.min(400, Math.round((c.duration || 0) * 2.4));   /* 초당 2.4개 이상 */
    if (st.total < minN) issues.push(s.id + ' 노트 적음 ' + st.total + ' < ' + minN);
    if (!(c.level >= 1 && c.level <= 40)) issues.push(s.id + ' level ' + c.level);
    if (st.long < 2) issues.push(s.id + ' 롱 노트 부족 ' + st.long);
    if (st.critical < 1) issues.push(s.id + ' 크리티컬 없음');
    if (st.flick < 5) issues.push(s.id + ' 플릭 부족 ' + st.flick);
    var longBad = c.notes.filter(function (n) { return n.type === 'long' && !(n.to > n.t); });
    if (longBad.length) issues.push(s.id + ' long ' + longBad.length);
    var seq = seqBad(c.notes);
    if (seq.length) issues.push(s.id + ' 순차위반 ' + seq.slice(0, 2).join(' / '));
    /* 같은 레인에서 60ms 안에 두 번 칠 수 없게 배치됐는지 */
    var byLane = [];
    for (var L = 0; L < 12; L++) byLane.push([]);
    c.notes.forEach(function (n) {
      for (var L2 = n.lane; L2 < n.lane + n.w; L2++) byLane[L2].push({ a: n.t, b: (n.type === 'long' ? n.to : n.t) });
    });
    byLane.forEach(function (list, L3) {
      list.sort(function (x, y) { return x.a - y.a; });
      for (var q = 1; q < list.length; q++) {
        if (list[q].a < list[q - 1].b + 0.05) {
          issues.push(s.id + ' 레인' + L3 + ' 겹침 ' + (Math.round((list[q].a - list[q - 1].b) * 1000)));
          break;
        }
      }
    });
  });
  out.generator = { issues: issues, totals: totals, kinds: kinds };

  /* 10) 곡 자체 난이도(LV) — 빠른 곡은 높게, 느린 곡은 낮게 */
  var lvOf = {};
  songs.forEach(function (s) { lvOf[s.id] = s.charts.SONG ? s.charts.SONG.level : 0; });
  var bpmOf = {};
  songs.forEach(function (s) { bpmOf[s.id] = s.bpm; });
  out.levels = { lv: lvOf, bpm: bpmOf };

  /* 11) 생성 결정성 */
  var A2 = { bpm: 128, phase: 0.1, duration: 40, onsets: A120.onsets, env: A120.env, hopTime: A120.hopTime, vocal: false };
  var g1 = A.generate(A2, 'SONG', { seed: 42 });
  var g2 = A.generate(A2, 'SONG', { seed: 42 });
  out.deterministic = g1.notes.length === g2.notes.length &&
    g1.notes.slice(0, 30).every(function (n, i) { return n.t === g2.notes[i].t && n.lane === g2.notes[i].lane; });

  /* 12) 겹침 0건 — 수록 13채보 */
  var ovList = [];
  songs.forEach(function (s) {
    var o = E.findOverlaps(s.charts.SONG.notes);
    if (o.length) ovList.push(s.id + ' ' + o.length + '건 ' + JSON.stringify(o[0]));
  });
  out.overlaps = ovList;

  /* 13) 생성기 출력 — 여러 빠르기의 곡에서 동시치기 0건 */
  function synthBeat(bpm, dur, every) {
    var sr = 22050, n = Math.floor(dur * sr), pcm = new Float32Array(n);
    var beat = 60 / bpm;
    for (var k = 0; k * beat < dur; k++) {
      if (every && k % every !== 0) continue;
      var t0 = Math.floor(k * beat * sr);
      for (var j = 0; j < 1400 && t0 + j < n; j++) {
        var env = Math.exp(-j / 260);
        pcm[t0 + j] += 0.9 * env * Math.sin(2 * Math.PI * 62 * j / sr);
        pcm[t0 + j] += 0.35 * env * (Math.random() * 2 - 1);
      }
    }
    return pcm;
  }
  var genOver = [], genCounts = {}, genSeq = [], genW1 = true;
  [96, 128, 160].forEach(function (bpm) {
    var Ax = A.analyze(synthBeat(bpm, 40), 22050, {});
    var c = A.generate(Ax, 'SONG', { seed: 11 });
    genCounts[bpm] = { bpm: Ax.bpm, notes: c.notes.length };
    if (!c.notes.every(function (n) { return n.w === 2 && n.lane >= 0 && n.lane <= 10; })) genW1 = false;
    var o = E.findOverlaps(c.notes);
    if (o.length) genOver.push(bpm + ' ' + o.length + '건');
    var sq = seqBad(c.notes);
    if (sq.length) genSeq.push(bpm + ' ' + sq.slice(0, 2).join(' / '));
  });
  out.genW1 = genW1;
  out.genOverlaps = genOver;
  out.genSeq = genSeq;
  out.genCounts = genCounts;

  /* 14) 곡선 롱 노트 경로 */
  var curveProbe = { bpm: 120, duration: 20, notes: [
    { t: 4.80, lane: 2, w: 2, type: 'tap' },
    { t: 5.00, lane: 6, w: 2, type: 'tap' },
    { t: 5.20, lane: 4, w: 2, type: 'long', to: 6.2, curve: 2, endLane: 6 }
  ] };
  var cp = E.normalizeChart(curveProbe);
  var cpLong = cp.notes.filter(function (n) { return n.type === 'long'; })[0];
  out.curve = { overlaps: E.findOverlaps(cp.notes).length, long: cpLong, notes: cp.notes.length };

  /* 15) 겹침투성이 채보 정리 — 45ms 규칙까지 적용 */
  var chaos = [];
  for (var q2 = 0; q2 < 120; q2++) {
    var tt = 2 + q2 * 0.11;
    chaos.push({ t: tt, lane: 4, w: 3, type: 'tap' });
    if (q2 % 5 === 0) chaos.push({ t: tt + 0.02, lane: 5, w: 2, type: 'tap' });
    if (q2 % 9 === 0) chaos.push({ t: tt, lane: 6, w: 4, type: 'critical' });
    if (q2 % 7 === 0) chaos.push({ t: tt, lane: 3, w: 2, type: 'long', to: tt + 0.6, curve: 1, endLane: 4 });
  }
  var chN = E.normalizeChart({ bpm: 120, duration: 40, notes: chaos });
  var again = E.sanitizeNotes(chN.notes);
  out.chaos = { before: chaos.length, after: chN.notes.length,
                overlaps: E.findOverlaps(chN.notes).length,
                stable: JSON.stringify(Array.from(again)) === JSON.stringify(Array.from(chN.notes)),
                valid: E.validateChart(chN).ok,
                seq: seqBad(chN.notes).length };

  /* 16) BPM·박자 위상 정확도 — 160(빠른 곡)·80(느린 곡)·128 */
  function synthSong(bpm, dur, every) {
    var sr = 22050, n = Math.floor(dur * sr), pcm = new Float32Array(n);
    var beat = 60 / bpm;
    for (var k = 0; k * beat < dur; k++) {
      var kick = every ? (k % every === 0) : true;
      var t0 = Math.floor(k * beat * sr);
      if (kick) {
        for (var j = 0; j < 1600 && t0 + j < n; j++) {
          var e1 = Math.exp(-j / 300);
          pcm[t0 + j] += 0.95 * e1 * Math.sin(2 * Math.PI * 58 * j / sr);
          pcm[t0 + j] += 0.22 * e1 * (Math.random() * 2 - 1);
        }
      }
      /* 백비트 스네어(2·4박) */
      if (k % 4 === 1 || k % 4 === 3) {
        for (var q3 = 0; q3 < 900 && t0 + q3 < n; q3++) {
          pcm[t0 + q3] += 0.30 * Math.exp(-q3 / 130) * (Math.random() * 2 - 1);
        }
      }
      /* 베이스·보컬 비슷한 중역 */
      for (var q4 = 0; q4 < 2000 && t0 + q4 < n; q4++) {
        var ph = 2 * Math.PI * 440 * q4 / sr;
        pcm[t0 + q4] += 0.10 * Math.exp(-q4 / 700) * Math.sin(ph);
      }
    }
    return pcm;
  }
  var bpmTests = [];
  [[160, 0], [80, 2], [128, 0]].forEach(function (pair) {
    var Ax = A.analyze(synthSong(pair[0], 30, pair[1]), 22050, {});
    var beat = 60 / Ax.bpm;
    var phErr = Math.abs(((Ax.phase % beat) + beat) % beat);
    phErr = Math.min(phErr, beat - phErr) * 1000;
    bpmTests.push({ want: pair[0], got: Ax.bpm, phaseMs: Math.round(phErr) });
  });
  out.bpm = bpmTests;

  /* 17) 보컬 어택 정합 — 노트 시각이 실제 음절 시작 ±25ms */
  function synthVox(dur) {
    var sr = 22050, n = Math.floor(dur * sr);
    var L = new Float32Array(n), R = new Float32Array(n), truth = [];
    for (var k = 0; k * 0.45 + 0.15 < dur; k++) {
      var tt = k * 0.45 + 0.15;
      truth.push(Math.round(tt * 1000) / 1000);
      var t0 = Math.floor(tt * sr), len = Math.floor(0.32 * sr), f0 = 210 * Math.pow(2, ((k % 5) - 2) / 12);
      for (var q = 0; q < len && t0 + q < n; q++) {
        var en = Math.min(1, q / (0.015 * sr)) * Math.min(1, (len - q) / (0.06 * sr));
        var ph = 2 * Math.PI * f0 * q / sr;
        var v = en * (0.30 * Math.sin(ph) + 0.18 * Math.sin(2 * ph) + 0.09 * Math.sin(3 * ph));
        L[t0 + q] += v; R[t0 + q] += v;
      }
      /* 좌우로 퍼진 반주 */
      var t1 = Math.floor((tt + 0.22) * sr);
      for (var w3 = 0; w3 < 1200 && t1 + w3 < n; w3++) {
        var sv = 0.16 * Math.exp(-w3 / 380) * Math.sin(2 * Math.PI * 392 * w3 / sr);
        L[t1 + w3] += sv * 1.6; R[t1 + w3] -= sv * 0.6;
      }
    }
    return { L: L, R: R, truth: truth, sr: sr };
  }
  var SV = synthVox(14);
  var AV = A.analyze(SV.L, SV.sr, { left: SV.L, right: SV.R });
  var chartV = E.normalizeChart(A.generate(AV, 'SONG', { seed: 3 }));
  var errsV = [];
  chartV.notes.forEach(function (n2) {
    var best = 9;
    for (var t3 = 0; t3 < SV.truth.length; t3++) {
      var d2 = Math.abs(n2.t - SV.truth[t3]);
      if (d2 < best) best = d2;
    }
    if (best <= 0.12) errsV.push(best * 1000);
  });
  var sumV = 0, maxV = 0;
  errsV.forEach(function (e3) { sumV += e3; if (e3 > maxV) maxV = e3; });
  out.vocalOnset = {
    notes: chartV.notes.length, matched: errsV.length, truth: SV.truth.length,
    mean: errsV.length ? Math.round(sumV / errsV.length * 10) / 10 : 999,
    max: Math.round(maxV)
  };

  /* 18) 판정선 좌표 — 노트 중심이 판정선과 정확히 같다 */
  var R = window.RHYTHM_APP.renderer;
  document.getElementById('scr-songs').classList.add('hidden');
  document.getElementById('scr-play').classList.remove('hidden');
  R.resize();
  var g = R.geom();
  var p0 = R.project(0);
  var probe = { lane: 5, w: 2, type: 'tap', t: 0 };
  var box = R.noteBox(probe, 0);
  out.judge = {
    yN: Math.round(g.yN * 100) / 100,
    projY: Math.round(p0.y * 100) / 100,
    noteY: Math.round(box.y * 100) / 100,
    noteCy: Math.round(box.cy * 100) / 100,
    diff: Math.round(Math.abs(p0.y - g.yN) * 1000) / 1000,
    noteDiff: Math.round(Math.abs(box.cy - g.yN) * 1000) / 1000,
    ratio: Math.round(g.hitRatio * 1000) / 1000,
    boxW: Math.round(box.w * 1000) / 1000,
    laneW: Math.round(g.laneW * 1000) / 1000,
    boxCx: Math.round((box.x + box.w / 2) * 100) / 100,
    laneX: Math.round(R.laneX(5, g.yN) * 100) / 100,
    boxLeft: Math.round(box.x * 100) / 100,
    laneLeft: Math.round((R.laneX(5, g.yN) - g.laneW / 2) * 100) / 100,
    laneCx2: Math.round((R.laneX(5, g.yN) + g.laneW / 2) * 100) / 100
  };
  document.getElementById('scr-play').classList.add('hidden');

  /* 19) 오디오 시계 보간 — 40ms 계단 currentTime 을 부드럽게 따라간다 */
  var ck = window.RHYTHM_APP.api.clockEstimate;
  var st = { init: false }, vals = [], errs2 = [], wall;
  for (var f2 = 0; f2 < 150; f2++) {
    wall = f2 / 60;
    var audio = Math.floor(wall / 0.04) * 0.04;
    var est = ck(st, audio, wall);
    vals.push(est);
    if (f2 > 20) errs2.push(Math.abs(est - audio));
  }
  var mono2 = true, jump = 0;
  for (f2 = 1; f2 < vals.length; f2++) {
    if (vals[f2] < vals[f2 - 1] - 1e-9) mono2 = false;
    jump = Math.max(jump, Math.abs(vals[f2] - vals[f2 - 1]));
  }
  var near = errs2.filter(function (e4) { return e4 <= 0.025; }).length / Math.max(1, errs2.length);
  /* 큰 점프(1초 seek)는 즉시 다시 고정 */
  var before = ck(st, 2.4, wall + 1 / 60);
  var afterJump = ck(st, 3.4, wall + 2 / 60);
  out.clock = {
    mono: mono2, maxJumpMs: Math.round(jump * 1000 * 10) / 10,
    near25: Math.round(near * 1000) / 1000,
    seek: Math.round(Math.abs(afterJump - 3.4) * 1000) / 10,
    before: Math.round(before * 100) / 100
  };
  return out;
}
"""


COVER_JS = r"""
async (args) => {
  const CO = window.RHYTHM_COVER;
  const out = {};
  const enc = new TextEncoder();
  const ss = n => [(n >>> 21) & 0x7f, (n >>> 14) & 0x7f, (n >>> 7) & 0x7f, n & 0x7f];
  const jpg = Uint8Array.from(atob(args.jpg), c => c.charCodeAt(0));

  function frame(id, payload, ver) {
    const h = []; for (const ch of id) h.push(ch.charCodeAt(0));
    const sz = ver === 4 ? ss(payload.length)
      : [(payload.length >>> 24) & 255, (payload.length >>> 16) & 255, (payload.length >>> 8) & 255, payload.length & 255];
    return new Uint8Array([...h, ...sz, 0, 0, ...payload]);
  }
  const t = s => new Uint8Array([3, ...enc.encode(s)]);
  const u16 = s => {
    const b = new Uint8Array(3 + s.length * 2);
    b[0] = 1; b[1] = 0xFF; b[2] = 0xFE;
    for (let i = 0; i < s.length; i++) {
      const c = s.charCodeAt(i);
      b[3 + i * 2] = c & 255; b[4 + i * 2] = (c >> 8) & 255;
    }
    return b;
  };
  const apic = new Uint8Array([0, ...enc.encode('image/jpeg'), 0, 3, 0, ...jpg]);
  function tag(ver, frames) {
    const body = new Uint8Array(frames.reduce((a, f) => [...a, ...f], []));
    return new Uint8Array([0x49, 0x44, 0x33, ver, 0, 0, ...ss(body.length), ...body]);
  }
  // ── ID3v2.3 (APIC + TIT2/TPE1/TALB) ──
  const b3 = tag(3, [frame('TIT2', t("I Don't Care"), 3), frame('TPE1', t('2NE1'), 3),
                     frame('TALB', u16('To Anyone'), 3), frame('APIC', apic, 3)]);
  const p3 = CO.parseId3(b3);
  out.v23 = {
    ok: p3.ok, ver: p3.version, title: p3.title, artist: p3.artist, album: p3.album,
    mime: p3.picture && p3.picture.mime, len: p3.picture && p3.picture.bytes.length,
    same: p3.picture ? p3.picture.bytes.length === jpg.length &&
      p3.picture.bytes[0] === jpg[0] && p3.picture.bytes[jpg.length - 1] === jpg[jpg.length - 1] : false
  };
  // ── ID3v2.4 (synchsafe 프레임 크기) ──
  const p4 = CO.parseId3(tag(4, [frame('TIT2', t("Can't Nobody"), 4), frame('TPE1', t('2NE1'), 4), frame('APIC', apic, 4)]));
  out.v24 = { ok: p4.ok, ver: p4.version, title: p4.title, artist: p4.artist, len: p4.picture && p4.picture.bytes.length };
  // ── ID3v2.2 (TT2/TP1/PIC 3자리) ──
  const f22 = (id, payload) => new Uint8Array([...[...id].map(c => c.charCodeAt(0)),
    (payload.length >> 16) & 255, (payload.length >> 8) & 255, payload.length & 255, ...payload]);
  const body22 = new Uint8Array([...f22('TT2', t('Lemon Tree')), ...f22('TP1', t('2NE1')),
    ...f22('PIC', new Uint8Array([0, 0x4A, 0x50, 0x47, 3, 0, ...jpg]))]);
  const p22 = CO.parseId3(new Uint8Array([0x49, 0x44, 0x33, 2, 0, 0, ...ss(body22.length), ...body22]));
  out.v22 = { ok: p22.ok, ver: p22.version, title: p22.title, artist: p22.artist, len: p22.picture && p22.picture.bytes.length };
  // ── 태그 없는 MP3 · 깨진 태그 ──
  out.none = CO.parseId3(new Uint8Array([0xFF, 0xFB, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]));
  out.broken = CO.parseId3(new Uint8Array([0x49, 0x44, 0x33, 3, 0, 0, 0, 0, 0, 5, 1, 2]));
  // ── 파일명 정리 ──
  const names = ['091 이승기 - 연.mp3', '2ne1-i dont care.mp3', 'All For You - 서인국.mp3',
    "2NE1-CAN'T NOBODY.mp3", '02너무늦었잖아.mp3', '02. 이승기 - 연애시대.mp3', '4 Walls.mp3'];
  out.clean = names.map(n => {
    const c = CO.cleanName(n);
    return { n: n, text: c.text, title: c.title, artist: c.artist };
  });
  out.cands = CO.candidates({ name: '2ne1-i dont care.mp3' }).map(c => ({ term: c.term, alts: c.alts.length }));
  // ── 검색 점수 ──
  const it = { trackName: "I Don't Care", artistName: '2NE1', collectionName: '2NE1 1st Mini Album' };
  out.score = {
    right: CO.score(it, { title: 'i dont care', artist: '2ne1' }),
    wrongArtist: CO.score(it, { title: 'i dont care', artist: '누구' }),
    wrongTitle: CO.score({ trackName: 'Fire', artistName: '2NE1' }, { title: 'i dont care', artist: '2ne1' }),
    inst: CO.score({ trackName: 'All for You (Instrumental)', artistName: 'Seo In Guk' }, { title: 'All for You', artist: '서인국' }),
    normal: CO.score({ trackName: 'All for You', artistName: 'Seo In Guk' }, { title: 'All for You', artist: '서인국' })
  };
  // ── 앨범 아트 → 400px 이하 Data URL ──
  const du = await CO.toDataUrl(new Blob([jpg], { type: 'image/jpeg' }), 400);
  const im = await new Promise(r => { const i = new Image(); i.onload = () => r(i); i.onerror = () => r(null); i.src = du; setTimeout(() => r(null), 4000); });
  out.dataUrl = { head: du ? du.slice(0, 23) : '', w: im ? im.naturalWidth : 0, h: im ? im.naturalHeight : 0, bytes: du ? du.length : 0 };
  out.bigArt = CO.bigArt('https://is1-ssl.mzstatic.com/image/thumb/x/100x100bb.jpg');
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

  let run = E.createRun(chart(), {});
  E.hit(run, 1, 1.0, {});
  out.pending = E.settle(run);
  let res = E.finish(run);
  const c = res.counts;
  out.counts = c;
  out.sum = c.perfect + c.great + c.good + c.bad + c.miss;
  out.total = res.total;
  out.acc = Math.round(res.accuracy * 1000) / 1000;

  let run2 = E.createRun(chart(), {});
  E.hit(run2, 1, 1.0, {});
  E.hit(run2, 3, 2.0, {});
  E.releaseLong(run2, 1, 3.0);
  E.hit(run2, 5, 4.0, {});
  out.noop = E.settle(run2);
  res = E.finish(run2);
  out.noopScore = res.score;
  out.noopRank = res.rank;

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


def run_cover_unit(pg, jpg_path):
    """앨범 표지 — ID3v2 태그 파서·파일명 정리·검색 점수·Data URL(단위)."""
    import base64
    print('\n[단위] 앨범 표지 — ID3 태그 · 파일명 정리 · 검색 점수', flush=True)
    jpg_b64 = base64.b64encode(open(jpg_path, 'rb').read()).decode('ascii')
    u = pg.evaluate(COVER_JS, {'jpg': jpg_b64})
    v = u['v23']
    ck('ID3v2.3 — APIC 앨범 아트 추출(바이트 그대로)', v['ok'] and v['len'] > 1000 and v['same'] and v['mime'] == 'image/jpeg', v)
    ck('ID3v2.3 — TIT2 제목·TPE1 가수·TALB 앨범(UTF-16 포함)', v['title'] == "I Don't Care" and v['artist'] == '2NE1' and v['album'] == 'To Anyone', v)
    v4 = u['v24']
    ck('ID3v2.4 — synchsafe 프레임 크기로도 앨범 아트·제목 추출',
       v4['ok'] and v4['ver'] == '2.4' and v4['title'] == "Can't Nobody" and v4['len'] > 1000, v4)
    v2 = u['v22']
    ck('ID3v2.2 — TT2/TP1/PIC(3자리) 태그도 추출', v2['ok'] and v2['title'] == 'Lemon Tree' and v2['len'] > 1000, v2)
    ck('태그 없는 MP3·깨진 태그 — 오류 없이 "없음"', u['none']['ok'] is False and u['broken']['ok'] is False, (u['none'], u['broken']))
    cl = {c['n']: c for c in u['clean']}
    a = cl['091 이승기 - 연.mp3']
    ck('파일명 정리 — "091 이승기 - 연" → 이승기 / 연', a['artist'] == '이승기' and a['title'] == '연', a)
    b = cl['2ne1-i dont care.mp3']
    ck('파일명 정리 — "2ne1-i dont care" → 2ne1 / i dont care',
       b['artist'].lower() == '2ne1' and b['title'].lower().replace("'", '') == 'i dont care', b)
    c = cl['All For You - 서인국.mp3']
    ck('파일명 정리 — "All For You - 서인국" → 제목 All For You / 가수 서인국',
       c['title'] == 'All For You' and c['artist'] == '서인국', c)
    d = cl["2NE1-CAN'T NOBODY.mp3"]
    ck("파일명 정리 — \"2NE1-CAN'T NOBODY\" → 2NE1 / CAN'T NOBODY",
       d['artist'] == '2NE1' and d['title'] == "CAN'T NOBODY", d)
    e = cl['02너무늦었잖아.mp3']
    ck('파일명 정리 — 트랙 번호 붙은 "02너무늦었잖아" → 너무늦었잖아', e['text'] == '너무늦었잖아', e)
    f = cl['4 Walls.mp3']
    ck('파일명 정리 — 곡 이름이 숫자로 시작해도 그대로("4 Walls")', f['text'] == '4 Walls', f)
    g = cl['02. 이승기 - 연애시대.mp3']
    ck('파일명 정리 — "02. 이승기 - 연애시대" → 이승기 / 연애시대', g['artist'] == '이승기' and g['title'] == '연애시대', g)
    ck('검색어 후보 — 가수+곡명 순서로 만든다', len(u['cands']) >= 2 and u['cands'][0]['term'] == '2ne1 i dont care', u['cands'])
    sc = u['score']
    ck('검색 점수 — 제목·가수가 맞는 결과가 가장 높다', sc['right'] >= 0.9 and sc['right'] > sc['wrongArtist'], sc)
    ck('검색 점수 — 제목이 다른 곡은 탈락(0.3 미만)', sc['wrongTitle'] < 0.3, sc)
    ck('검색 점수 — 반주(Instrumental) 판은 같은 제목이라도 뒤로', sc['inst'] < sc['normal'] and sc['normal'] >= 0.6, sc)
    du = u['dataUrl']
    ck('앨범 아트 → 400×400 이하 JPEG Data URL', du['head'].startswith('data:image/jpeg;base64') and du['w'] == 400 and du['h'] == 400 and du['bytes'] > 3000, du)
    ck('iTunes 표지 URL — 100×100 → 600×600', u['bigArt'].endswith('/600x600bb.jpg'), u['bigArt'])


def run_unit(pg):
    print('\n[단위] 엔진·분석기·생성기·손가락 보정', flush=True)
    u = pg.evaluate(UNIT_JS)
    ck('판정 창(일반·크리티컬·음수 오차)', u['windowsOK'], u['windows'])
    ck('전부 PERFECT → 1,000,000점·정확도 100%·S+', u['perfectScore'] == 1000000 and u['perfectAcc'] == 1 and u['perfectRank'] == 'S+',
       (u['perfectScore'], u['perfectAcc'], u['perfectRank']))
    ck('절반 MISS → 점수 낮아지고 MISS 5', u['missScore'] < 700000 and u['missCount'] == 5, (u['missScore'], u['missCount']))
    ck('롱 노트 끝까지 잡기 → 만점·풀콤보·콤보 2', u['longFull'][2] is True and u['longFull'][3] == 2 and u['longFull'][0] == 1000000, u['longFull'])
    ck('롱 노트 일찍 놓기 → 정확도 하락·풀콤보 아님', u['longEarly'][1] is False and u['longEarly'][0] < 1, u['longEarly'])
    ck('이상한 채보 정리 — 레인·폭·시간 보정, 검증 통과', u['norm']['ok'] and u['norm']['valid'] and u['norm']['bpm'] <= 320, u['norm'])

    wf = u['wFixed']
    ck('2칸 고정 너비 — MIN_W = MAX_W = 2', wf['min'] == 2 and wf['max'] == 2, (wf['min'], wf['max']))
    ck('2칸 노트는 그대로 · 레인 4 유지', wf['w2']['w'] == 2 and wf['w2']['lane'] == 4, wf['w2'])
    ck('3칸 노트 → 2칸 · 중심 레인 유지(lane 4 → 5)', wf['w3']['w'] == 2 and wf['w3']['lane'] == 5, wf['w3'])
    ck('4칸 노트 → 2칸 · 중심 레인 유지(lane 4 → 5)', wf['w4']['w'] == 2 and wf['w4']['lane'] == 5, wf['w4'])
    ck('끝자리 4칸 노트(lane 11) → 안쪽으로 맞춘 뒤 2칸 lane 9', wf['edge']['w'] == 2 and wf['edge']['lane'] == 9, wf['edge'])
    ck('롱 노트+곡선 → 2칸 · 시작 4 끝 6 curve 2', wf['longw']['w'] == 2 and wf['longw']['lane'] == 4
       and wf['longw']['endLane'] == 6 and wf['longw']['curve'] == 2, wf['longw'])
    ck('fixedLane 규칙 — 2칸 4 · 3칸 5 · 4칸 5 · 끝자리 9', wf['fixedLane'] == [4, 5, 5, 9], wf['fixedLane'])
    ck('sanitizeNotes — 다른 폭 노트도 w=2 로 중심 유지', len(wf['san']) == 2 and wf['san'][0]['w'] == 2
       and wf['san'][0]['lane'] == 4 and wf['san'][1]['lane'] == 5, wf['san'])
    ck('채보 정리 후 다시 정리해도 똑같다(w=2 고정)', wf['norm64'] is True, wf['norm64'])
    ck('자동 생성기 출력(합성 96·128·160 BPM) — 모든 노트 w = 2 · 레인 0~10', u['genW1'] is True, u['genW1'])
    ck('수록 13곡 charts.js — 모든 노트 w = 2 · 레인 0~10 · 롱 끝 레인 정합', wf['chartW'] is True, wf['chartW'])
    ck('수록 13곡 클라이맥스 동시치기 63쌍 유지', wf['chartPairs'] == 63, wf['chartPairs'])

    ck('손가락 보정 — 정확한 레인 판정', u['fzExact'][0] is True, u['fzExact'])
    ck('손가락 보정 — 반 칸 빗나가도(±1레인) 판정', u['fzNear'][0] is True, u['fzNear'])
    ck('손가락 보정 — 2.5레인 빗나가면 안 맞음', u['fzFar'][0] is False, u['fzFar'])
    ck('손가락 보정 — 판정 창 밖(300ms)이면 안 맞음', u['fzLate'][0] is False, u['fzLate'])
    ck('키보드(hit) 는 정확한 레인만 — 보정 안 함', u['fzKeyboard'][0] is False and u['fzKeyboard'][1] is True, u['fzKeyboard'])
    ck('손가락 보정 — 시간이 가까운 노트를 우선', u['fzNearest'][0] is True and u['fzNearest'][1] == 1, u['fzNearest'])

    ck('분석기 120 BPM 검출(±1.5)', abs(u['analyze']['bpm'] - 120) <= 1.5, u['analyze'])
    ck('검출 온셋이 박 위에 정렬(±6% 박)', u['analyze']['onsetsOK'], u['analyze'])
    ck('분석 결과에 보컬 포락선·지속 길이가 있음', u['analyze']['hasVocEnv'] and u['analyze']['hasSus'], u['analyze'])
    ck('보컬 대역 비중으로 보컬곡 판별', u['vocal']['vocal'] is True and u['vocal']['ratio'] > 0.3, u['vocal'])
    ck('보컬 지속 에너지 → 긴 sus 검출', u['vocal']['susMax'] >= 0.4, u['vocal'])
    ck('노트가 보컬 에너지가 살아 있는 곳에 붙음(80%+)', u['vocalAlign']['ratio'] >= 0.8, u['vocalAlign'])
    ck('드럼만 있는 트랙 — 보컬곡 아님·보컬 지속 없음(롱 노트 0)',
       u['drumVocal']['vocal'] is False and u['drumVocal']['longNotes'] == 0, u['drumVocal'])

    ms = u['midside']
    ck('v4 — 스테레오 음원 감지 · Mid/Side 중앙 분리', ms['stereo'] is True and ms['monoSt'] is False, ms)
    ck('v4 — Mid/Side 분리 — 정중앙 보컬은 살고(0.85+) 한쪽 반주는 지워짐(0.35-)',
       ms['cenCenter'] >= 0.85 and ms['cenSide'] <= 0.35 and ms['cenSide'] < ms['cenCenter'] * 0.5,
       (ms['cenCenter'], ms['cenSide'], ms['cenMix']))
    ck('v4 — 섞인 음원에서도 중앙 보컬 성분이 남음(center 0.4+ · side 0.4+)',
       ms['cenMix'] >= 0.4 and ms['sideMix'] >= 0.4, (ms['cenMix'], ms['sideMix']))
    ck('v4 — 보컬 구간 온셋 검출 · 보컬 구간(spans) 있음',
       ms['vocalOn'] >= ms['vocalTruth'] * 0.8 and ms['spans'] >= 1, ms)
    ck('v4 — 어택 시작 시각 평균 오차 ±15ms · 최대 40ms',
       abs(ms['errMean']) <= 15 and ms['errMax'] <= 40, ms)
    ck('v5 — 곡당 1채보 노트가 보컬 위(60%+)', u['voiceGate']['SONG']['ratio'] >= 60, u['voiceGate'])
    ck('v5 — 수록 13채보·생성 채보 gen.version = 5', u['genVersion'], '')
    ck('수록 13채보 유효성(오류 0)', len(u['generator']['issues']) == 0, u['generator']['issues'][:4])
    lv = u['levels']['lv']
    ck('곡 자체 LV — 느린 발라드 12~18 · 빠른 곡 28~38',
       (12 <= lv.get('ep3', 0) <= 18) and (28 <= lv.get('ep1', 0) <= 38)
       and (18 <= lv.get('ep2', 0) <= 36), lv)
    ck('곡 자체 LV — 빠른 곡(ep1 160) > 느린 곡(ep3 120)', lv.get('ep1', 0) > lv.get('ep3', 0), lv)
    bpm_all = u['levels']['bpm']
    dance_bpm = {k: v for k, v in bpm_all.items() if k.startswith('dance')}
    dance_lv = {k: v for k, v in lv.items() if k.startswith('dance')}
    ck('신규 댄스 10곡 — BPM 132~158(90년대 댄스 템포)', len(dance_bpm) == 10 and all(130 <= v <= 160 for v in dance_bpm.values()), dance_bpm)
    ck('신규 댄스 10곡 — 곡 자체 LV 20~30(빠른 댄스)', len(dance_lv) == 10 and all(18 <= v <= 32 for v in dance_lv.values()), dance_lv)
    ck('신규 댄스 10곡 — 노트 250개 이상', all(u['generator']['totals'].get(k, 0) >= 250 for k in dance_lv), u['generator']['totals'])
    ck('자동 생성 결정성(같은 씨앗 → 같은 채보)', u['deterministic'], '')
    ck('동시 시작 규칙 — 수록 13채보: 클라이맥스 2노트만 허용, 3개 이상·롱 노트 중 시작 0',
       len(u['generator']['issues']) == 0, u['generator']['issues'][:3])
    ck('수록 13채보 — 롱 노트 경로·레인 폭 겹침 0건', len(u['overlaps']) == 0, u['overlaps'][:3])
    ck('생성기 출력(합성 96·128·160 BPM) — 겹침 0건', len(u['genOverlaps']) == 0, u['genOverlaps'])
    ck('생성기 출력(합성 96·128·160 BPM) — 동시 시작 규칙 위반 0', len(u['genSeq']) == 0, u['genSeq'])
    ck('BPM 정밀 검출 — 160(빠른 곡)·80(느린 곡)·128 (±1)',
       all(abs(b['got'] - b['want']) <= 1 for b in u['bpm']), u['bpm'])
    ck('박자 위상 — 첫 박 오차 25ms 이내', all(b['phaseMs'] <= 25 for b in u['bpm']), u['bpm'])
    va = u['vocalOnset']
    ck('보컬 어택 정합 — 노트가 실제 음절 시작 ±25ms (평균·최대)',
       va['matched'] >= va['notes'] * 0.5 and va['mean'] <= 25 and va['max'] <= 60, va)
    jg = u['judge']
    ck('판정선 좌표 — t=now 일 때 노트 중심이 판정선과 정확히 일치',
       jg['diff'] <= 0.01 and jg['noteDiff'] <= 0.01 and jg['noteY'] == jg['noteCy'], jg)
    ck('2칸 고정 너비 — 노트 상자 폭 = 2 × 레인 폭 · 레인 5~6칸 안에 정확히 놓임',
       abs(jg['boxW'] - jg['laneW'] * 2) < 0.01 and abs(jg['boxLeft'] - jg['laneLeft']) < 0.01
       and abs(jg['boxCx'] - jg['laneCx2']) < 0.01, jg)
    cl = u['clock']
    ck('오디오 시계 — 40ms 계단을 부드럽게 보간(단조·25ms 이내·점프 없음)',
       cl['mono'] is True and cl['near25'] >= 0.9 and cl['maxJumpMs'] <= 25, cl)
    ck('오디오 시계 — 1초 seek 는 즉시 재고정', cl['seek'] <= 5, cl)
    ck('곡선 롱 노트 경로 위의 노트를 비켜 놓음',
       u['curve']['overlaps'] == 0 and u['curve']['long'] is not None
       and u['curve']['long']['curve'] == u['curve']['long']['endLane'] - u['curve']['long']['lane'], u['curve'])
    ck('겹침투성이 채보 정리 — 0건·재실행 동일·동시치기 0·노트 40% 이상 유지',
       u['chaos']['overlaps'] == 0 and u['chaos']['stable'] and u['chaos']['valid']
       and u['chaos']['seq'] == 0 and u['chaos']['after'] >= u['chaos']['before'] * 0.4, u['chaos'])
    print('   생성기 노트 수(합성 3빠르기):', json.dumps(u['genCounts'], ensure_ascii=False), flush=True)
    print('   BPM/위상:', json.dumps(u['bpm'], ensure_ascii=False), flush=True)
    print('   보컬 정합:', json.dumps(u['vocalOnset'], ensure_ascii=False), flush=True)
    print('   판정선:', json.dumps(u['judge'], ensure_ascii=False), flush=True)
    print('   시계:', json.dumps(u['clock'], ensure_ascii=False), flush=True)
    print('   수록곡 노트 수/LV:', json.dumps(u['generator']['totals'], ensure_ascii=False),
          json.dumps(u['levels']['lv'], ensure_ascii=False), flush=True)
    print('   롱/플릭/크리티컬:', json.dumps(u['generator']['kinds'], ensure_ascii=False), flush=True)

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
    print('\n[E2E] 화면 흐름 · 곡당 보컬 채보 1개', flush=True)
    pg, errs = new_page(br)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.2)

    ck('페이지 로드 중 스크립트 오류 없음', len([e for e in errs if 'PAGEERROR' in e]) == 0, errs[:3])
    ck('홈 화면 — 플레이 시작 버튼 보임', pg.is_visible('#btnPlay'))
    home = pg.evaluate("""() => {
      const ba = document.querySelector('.home-actions');
      const btns = Array.from(ba.querySelectorAll('.btn')).map(b => {
        const r = b.getBoundingClientRect();
        return { id: b.id, t: Math.round(r.top), l: Math.round(r.left), w: Math.round(r.width) };
      });
      return { rotate: document.querySelectorAll('#btnRotate').length, btns: btns,
               cols: getComputedStyle(ba).gridTemplateColumns };
    }""")
    ck('홈 — 화면 방향 바꾸기 버튼 없음(#btnRotate 제거)', home['rotate'] == 0, home['rotate'])
    two = [b for b in home['btns'] if b['id'] != 'btnPlay']
    rows = sorted(set(b['t'] for b in two))
    cols = sorted(set(b['l'] for b in two))
    ck('홈 — 플레이 시작 빼고 4버튼이 2×2 그리드',
       len(two) == 4 and len(rows) == 2 and len(cols) == 2
       and sorted(sum(1 for b in two if b['t'] == r) for r in rows) == [2, 2], two)
    ck('홈 — 한 줄로 삐져나온 빈칸 버튼 없음(마지막 줄도 2칸)',
       all(sum(1 for b in two if b['t'] == r) == 2 for r in rows), rows)
    pg.screenshot(path=os.path.join(SHOTS, '01-홈-가로.png'))

    songs = pg.evaluate('RHYTHM_APP.api.songs()')
    ck('수록곡 13곡 · 채보 모드 3종(SONG·PIANO·DRUM) 내장', len(songs) == 13 and all(s['charts'] == ['SONG', 'PIANO', 'DRUM'] for s in songs),
       [(s['title'], s['charts']) for s in songs])
    ck('BPM 표시(60~220)', all(60 <= s['bpm'] <= 220 for s in songs), [s['bpm'] for s in songs])
    ck('난이도 1~8단계 없음 — 곡당 LV 하나', pg.evaluate('RHYTHM_APP.api.chartDiff()') == 'SONG'
       and all(isinstance(s['level'], int) and 1 <= s['level'] <= 40 for s in songs), [(s['id'], s['level']) for s in songs])
    ov = pg.evaluate("""() => {
      const E = RHYTHM_ENGINE, bad = [];
      RHYTHM_APP.songs.forEach(s => Object.keys(s.charts).forEach(d => {
        const o = E.findOverlaps(s.charts[d].notes);
        if (o.length) bad.push(s.id + '|' + d + ' ' + o.length + '건');
      }));
      return bad;
    }""")
    ck('게임에 불러온 13채보 — 롱 노트·레인 겹침 0건', len(ov) == 0, ov[:3])

    # 곡 선택
    pg.click('#btnPlay')
    time.sleep(0.7)
    pg.screenshot(path=os.path.join(SHOTS, '02-곡선택.png'))
    ck('곡 선택 화면 — 카드 13장', pg.eval_on_selector_all('.scard', 'els => els.length') == 13)
    ck('난이도 버튼 없음(#diffRow 제거)', pg.eval_on_selector_all('#diffRow', 'els => els.length') == 0)
    pg.click('.scard[data-i="1"]')
    time.sleep(0.3)
    ck('곡 카드 선택 → 제목 갱신', '그림자' in pg.inner_text('#songStat') or pg.evaluate('RHYTHM_APP.sel.song') == 1)
    stat = pg.inner_text('#songStat')
    ck('곡 자체 LV·노트 수 표시', ('LV' in stat) and ('노트' in stat) and ('BPM' in stat), stat)
    pg.screenshot(path=os.path.join(SHOTS, '02b-곡선택-LV.png'))

    # ── 13곡 가로 넘김 — 좌우 화살표·곡 번호·표지·MP3 ──
    pg.evaluate("RHYTHM_APP.api.select('ep1')")
    time.sleep(0.5)
    nav0 = pg.evaluate("""() => {
      const s = document.getElementById('songStrip');
      return { left: s.scrollLeft, max: s.scrollWidth - s.clientWidth,
               n: document.querySelectorAll('.scard').length,
               danceCovers: Array.from(document.querySelectorAll('.scard .cover'))
                 .filter(e => (e.style.backgroundImage || '').includes('assets/dance')).length,
               label: (document.getElementById('songCount') || {}).textContent || '' };
    }""")
    ck('13곡 카드 — 가로 스크롤 영역 있음(카드 13장)', nav0['n'] == 13 and nav0['max'] > 40, nav0)
    ck('신규 댄스곡 표지 10장이 카드에 연결', nav0['danceCovers'] == 10, nav0)
    ck('곡 번호 표시(1 / 13곡)', nav0['label'].startswith('1 / 13'), nav0['label'])
    pg.click('#stripNext')
    time.sleep(0.9)
    nav1 = pg.evaluate("() => document.getElementById('songStrip').scrollLeft")
    ck('› 화살표 → 뒤 곡 카드로 넘어감', nav1 > nav0['left'] + 40, (nav0['left'], nav1))
    pg.screenshot(path=os.path.join(SHOTS, '02c-곡선택-13곡-가로넘김.png'))
    for _ in range(8):
        if pg.evaluate("() => { const s = document.getElementById('songStrip'); return s.scrollLeft >= s.scrollWidth - s.clientWidth - 4; }"):
            break
        pg.click('#stripNext')
        time.sleep(0.5)
    nav_end = pg.evaluate("() => { const s = document.getElementById('songStrip'); return { left: s.scrollLeft, max: s.scrollWidth - s.clientWidth }; }")
    ck('› 반복 → 마지막 곡까지 끝까지 넘어감', nav_end['left'] >= nav_end['max'] - 4, nav_end)
    pg.screenshot(path=os.path.join(SHOTS, '02d-곡선택-13곡-끝.png'))
    pg.click('#stripPrev')
    time.sleep(0.8)
    nav2 = pg.evaluate("() => document.getElementById('songStrip').scrollLeft")
    ck('‹ 화살표 → 앞으로 되돌아감', nav2 < nav_end['left'] - 20, (nav_end['left'], nav2))

    art = pg.evaluate("""async () => {
      const res = [];
      for (let i = 1; i <= 10; i++) {
        const ok = await new Promise(r => {
          const im = new Image();
          im.onload = () => r(im.naturalWidth > 0);
          im.onerror = () => r(false);
          im.src = 'assets/dance' + String(i).padStart(2, '0') + '.jpg';
        });
        res.push(ok);
      }
      return res.filter(Boolean).length;
    }""")
    ck('dance01~10 표지 JPEG 10장 실제 로드', art == 10, art)

    audio = pg.evaluate("""async () => {
      const out = [];
      for (let i = 1; i <= 10; i++) {
        const a = new Audio();
        a.preload = 'metadata';
        a.src = 'audio/dance' + String(i).padStart(2, '0') + '.mp3';
        const d = await new Promise(r => {
          const done = () => r(a.duration);
          a.onloadedmetadata = done; a.onerror = done;
          setTimeout(done, 4000);
        });
        out.push(Math.round((isFinite(d) ? d : 0) * 10) / 10);
      }
      return out;
    }""")
    ck('dance01~10 MP3 10곡 메타데이터 로드(90초 이상)', len(audio) == 10 and all(90 <= d <= 200 for d in audio), audio)

    # 플레이
    pg.click('#btnStart')
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 8)
    ck('플레이 시작(3·2·1 뒤 음악 재생)', ok, pg.evaluate('RHYTHM_APP.api.state()'))
    time.sleep(1.2)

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
    ck('일시정지 메뉴에 화면 방향 버튼', pg.is_visible('#btnPauseFlip'))
    pg.screenshot(path=os.path.join(SHOTS, '04-일시정지-가로.png'))
    pg.click('#btnResume')
    time.sleep(1.0)
    ck('계속하기 → 재생 재개', pg.evaluate('RHYTHM_APP.api.state()')['paused'] is False)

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
        pg.screenshot(path=os.path.join(SHOTS, '05-결과-가로.png'))
        pg.click('#btnToSongs')
        time.sleep(0.4)

    # ── 신규 댄스곡 실제 플레이 → 결과 ──
    pg.evaluate('RHYTHM_APP.api.select(0)')
    time.sleep(0.2)
    pg.evaluate("() => RHYTHM_APP.api.start('dance03', 'EASY', {autoplay: true})")
    okd = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 10)
    ck('신규 댄스곡(한강 드라이브) 플레이 시작', okd, pg.evaluate('RHYTHM_APP.api.state()'))
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['time'] >= 7, 12, 0.2)
    std = pg.evaluate('RHYTHM_APP.api.state()')
    ck('신규 댄스곡 — 자동 연주로 노트 판정 발생(7초 뒤)', std['score'] > 0 and (std['counts']['perfect'] + std['counts']['great']) >= 2, {k: std[k] for k in ('time', 'score', 'counts')})
    pg.screenshot(path=os.path.join(SHOTS, '03b-신규댄스-플레이.png'))
    pg.evaluate("""() => {
      const a = RHYTHM_APP.P && RHYTHM_APP.P.audio;
      if (a && a.duration) a.currentTime = Math.max(0, a.duration - 2.5);
    }""")
    okr = wait_for(lambda: pg.is_visible('#scr-result'), 25)
    ck('신규 댄스곡 끝 → 결과 화면', okr, pg.evaluate('RHYTHM_APP.api.state()'))
    if okr:
        ck('결과 화면에 신규 곡 이름', '한강' in pg.inner_text('#resSong'), pg.inner_text('#resSong'))
        pg.screenshot(path=os.path.join(SHOTS, '03c-신규댄스-결과.png'))
        pg.click('#btnToSongs')
        time.sleep(0.4)

    # ── 모바일 터치 — 손가락 위치 보정 ──
    print('\n[E2E] 모바일 터치 — 손가락 보정·터치 패드', flush=True)
    tiny2 = {'bpm': 120, 'duration': 6.0, 'phase': 0,
             'notes': [{'t': 1.2, 'lane': 2, 'w': 2, 'type': 'tap'},
                       {'t': 2.2, 'lane': 6, 'w': 2, 'type': 'tap'},
                       {'t': 3.2, 'lane': 9, 'w': 2, 'type': 'tap'},
                       {'t': 4.2, 'lane': 4, 'w': 2, 'type': 'tap'}]}
    pg.evaluate("""(chart) => { RHYTHM_APP.api.start('ep1', 'EASY', {chart: chart, preview: true, autoplay: false}); }""", tiny2)
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 8)
    # 세로 뷰포트에서는 #app 이 90도 돌아 있으므로 게임 좌표 → 화면 좌표로 바꿔 누른다
    geo = pg.evaluate("""() => {
      const R = RHYTHM_APP.renderer, g = R.geom();
      const toS = (lx, ly) => RHYTHM_APP.api.toScreen(lx, ly);
      const a = toS(R.laneX(3, g.yN), g.yN - 6);          /* 2번 노트(레인 2~3)를 3레인 쪽(반 칸 빗나감) */
      const b = toS(R.laneX(9, (g.yN + g.yB) / 2), (g.yN + g.yB) / 2);   /* 아래 터치 패드 */
      return { ax: a.x, ay: a.y, bx: b.x, by: b.y };
    }""")
    tapped = 0
    for xk, yk, target in (('ax', 'ay', 1.2), ('bx', 'by', 3.2)):
        ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['time'] >= target - 0.04, 6, 0.01)
        if ok:
            pg.touchscreen.tap(geo[xk], geo[yk])
            tapped += 1
        time.sleep(0.3)
    st2 = pg.evaluate('RHYTHM_APP.api.state()')
    hit_n = st2['counts']['perfect'] + st2['counts']['great'] + st2['counts']['good']
    ck('모바일 터치 — 빗나간 손가락·아래 패드로 노트 판정', hit_n >= 2,
       {'counts': st2['counts'], 'tapped': tapped})
    pg.screenshot(path=os.path.join(SHOTS, '10-터치-패드-가로.png'))
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)

    # ── 관리자 ──
    print('\n[E2E] 관리자 · 채보 자동 생성(곡당 1개) · 에디터', flush=True)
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
    time.sleep(0.9)
    ck('석호 + 맞는 암호 → 관리자 열림', pg.is_visible('#adminBody'))
    ck('채보 관리 — 곡당 1행(13곡)', pg.eval_on_selector_all('#panelCharts .chartrow', 'e => e.length') == 13,
       pg.eval_on_selector_all('#panelCharts .chartrow', 'e => e.length'))
    pg.screenshot(path=os.path.join(SHOTS, '06-관리자-가로.png'))

    pg.click('#adminTabs .tab[data-tab="auto"]')
    time.sleep(0.3)
    ck('자동 생성 — 난이도 선택 없음(곡 · 밀도만)', pg.eval_on_selector_all('#autoDiff', 'e => e.length') == 0
       and pg.eval_on_selector_all('#autoDensity', 'e => e.length') == 1)
    pg.select_option('#autoSong', '1')
    pg.click('#btnAutoRun')
    ok = wait_for(lambda: pg.is_visible('#btnGenSave'), 60, 0.3)
    ck('음악 맞춤 채보 자동 생성 완료', ok, pg.inner_text('#autoMsg') if pg.is_visible('#autoMsg') else '')
    gen_notes = pg.inner_text('#autoResult') if ok else ''
    ck('생성 노트 수 표시', '개' in gen_notes, gen_notes[:120])
    if ok:
        pg.click('#btnGenSave')
        time.sleep(0.9)
        saved = pg.evaluate("""() => {
          const s = RHYTHM_APP.songs.filter(x => x.id === 'ep2')[0];
          const c = s.charts.SONG;
          return { n: c.notes.length, ov: RHYTHM_ENGINE.findOverlaps(c.notes).length, lv: c.level, gen: c.gen.version };
        }""")
        ck('생성 채보 저장 — 겹침 0건 · gen 5', saved['n'] > 300 and saved['ov'] == 0 and saved['gen'] == 5, saved)
    pg.screenshot(path=os.path.join(SHOTS, '07-자동생성-가로.png'))

    # 에디터
    pg.click('#adminTabs .tab[data-tab="charts"]')
    time.sleep(0.3)
    pg.click('#panelCharts .chartrow button[data-act="edit"][data-s="ep1"]')
    time.sleep(1.2)
    ck('에디터 열림', pg.is_visible('#scr-editor'))
    before = pg.evaluate('RHYTHM_EDITOR.state()')
    ck('에디터 — 노트·BPM 로드', before['notes'] > 100 and before['bpm'] > 0, before)
    pg.screenshot(path=os.path.join(SHOTS, '08-에디터-가로.png'))
    box = pg.locator('#edCv').bounding_box()
    pg.mouse.click(box['x'] + box['width'] * 0.45, box['y'] + box['height'] * 0.35)
    time.sleep(0.3)
    after = pg.evaluate('RHYTHM_EDITOR.state()')
    ck('에디터 — 클릭으로 노트 추가', after['notes'] == before['notes'] + 1, (before['notes'], after['notes']))
    ck('에디터 — 새 노트 선택됨', after['selected'] >= 0)
    pg.click('.ed-line .tbtn[data-type="long"]')
    time.sleep(0.2)
    pg.click('#edSave')
    time.sleep(0.9)
    saved_n = pg.evaluate('RHYTHM_EDITOR.state()')['notes']
    ck('에디터 — 저장 후 노트 수 유지(동시치기 정리로 0~3개 줄 수 있음)',
       after['notes'] - 3 <= saved_n <= after['notes'], (after['notes'], saved_n))
    pg.click('#edBack')
    time.sleep(0.6)
    ck('에디터 → 관리자 복귀', pg.is_visible('#adminBody'))

    # ── 내 음악 올리기 ──
    print('\n[E2E] 내 음악(MP3) 분석 → 보컬 채보 1개 → 바로 플레이', flush=True)
    pg.click('#adminTabs .tab[data-tab="mine"]')
    time.sleep(0.4)
    pg.screenshot(path=os.path.join(SHOTS, '09-내음악-가로.png'))
    pg.evaluate("""async () => {
      const buf = await (await fetch('../music/ep3.mp3')).arrayBuffer();
      const f = new File([buf], '내가 올린 곡.mp3', {type: 'audio/mpeg'});
      RHYTHM_APP.api.analyzeFile(f);
    }""")
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.songs().length') == 14, 90, 0.4)
    ck('올린 MP3 분석 → 새 곡 등록', ok, pg.evaluate('RHYTHM_APP.api.songs()'))
    playing = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'] or False, 20, 0.3)
    ck('올린 곡이 바로 플레이로 이어짐', playing, pg.evaluate('RHYTHM_APP.api.state()'))
    new_songs = pg.evaluate('RHYTHM_APP.api.songs()')
    if len(new_songs) == 14:
        up = new_songs[-1]
        ck('올린 곡 — 보컬 채보 1개 생성', up['charts'] == ['SONG'] and up['notes'] > 200, up)
        ck('올린 곡 — 곡 자체 LV 있음', isinstance(up['level'], int) and 1 <= up['level'] <= 40, up['level'])
        gv = pg.evaluate("""() => {
          const s = RHYTHM_APP.songs[RHYTHM_APP.songs.length - 1];
          const c = s.charts.SONG;
          return { ver: c.gen && c.gen.version, n: c.notes.length, lv: c.level };
        }""")
        ck('올린 곡 — 스테레오 분석 v5 채보(gen.version 5)', gv['ver'] == 5 and gv['n'] > 200, gv)
    pg.screenshot(path=os.path.join(SHOTS, '11-올린곡-플레이-가로.png'))
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.5)

    # 레이아웃 넘침(가로)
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
    ck('세로 뷰포트(강제 가로) — 화면 밖으로 넘침 없음', len(over) == 0, over)
    lay = pg.evaluate("""() => {
      const R = RHYTHM_APP.renderer, g = R.geom(), rows = {};
      [g.yN, (g.yN + g.yB) / 2, g.yB - 8, g.yN - Math.min(80, (g.yN - g.yF) / 2)].forEach(y => {
        let good = 0;
        for (let l = 0; l < 12; l++) if (R.laneAt(R.laneX(l, y), y) === l) good++;
        rows[Math.round(y)] = good;
      });
      return { ratio: g.hitRatio, pad: g.yB - g.yN, H: g.H, W: g.W, rows: rows, halfB: g.halfB, wN: g.wN };
    }""")
    ck('강제 가로 — 판정선이 화면 위에서 82%', abs(lay['ratio'] - 0.82) < 0.02, lay)
    ck('강제 가로 — 판정선 아래 터치 패드 50px 이상', lay['pad'] >= 50, lay)
    ck('강제 가로 — 트랙 바닥 폭이 화면의 90~98%(꽉 차게)', 0.90 <= lay['halfB'] * 2 / lay['W'] <= 0.98,
       round(lay['halfB'] * 2 / lay['W'], 3))
    ck('강제 가로 — 판정선·패드·트랙 어느 높이든 12레인 역투영 정확',
       all(v == 12 for v in lay['rows'].values()), lay['rows'])
    ck('E2E 중 스크립트 오류 없음', len([e for e in errs if 'PAGEERROR' in e]) == 0, [e for e in errs if 'PAGEERROR' in e][:3])
    pg.context.close()
    return errs


def run_saved_chart(br):
    """이미 기기에 저장된(예전 알고리즘이 만든) 채보도 불러올 때 겹침이 정리되는가."""
    print('\n[E2E] 저장된 채보(IndexedDB) 겹침 자동 정리', flush=True)
    pg, errs = new_page(br)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.2)

    bad = {'bpm': 120, 'duration': 20, 'level': 3, 'difficulty': 'SONG', 'phase': 0, 'notes': [
        {'t': 3.0, 'lane': 4, 'w': 2, 'type': 'long', 'to': 4.5, 'curve': 1, 'endLane': 5},
        {'t': 3.4, 'lane': 6, 'w': 2, 'type': 'tap'},
        {'t': 4.2, 'lane': 6, 'w': 3, 'type': 'critical'},
        {'t': 8.0, 'lane': 2, 'w': 3, 'type': 'tap'},
        {'t': 8.01, 'lane': 3, 'w': 3, 'type': 'tap'},
        {'t': 8.02, 'lane': 5, 'w': 2, 'type': 'tap'}]}
    pg.evaluate("async (c) => { await RHYTHM_STORE.saveChart('ep1', 'SONG', c); }", bad)
    raw = pg.evaluate("""async () => {
      const rec = await RHYTHM_STORE.getChart('ep1', 'SONG');
      return { overlaps: RHYTHM_ENGINE.findOverlaps(rec.chart.notes).length, notes: rec.chart.notes.length };
    }""")
    ck('시험용 저장 채보는 실제로 겹쳐 있음(재현 조건)', raw['overlaps'] > 0, raw)

    pg.reload(wait_until='load')
    time.sleep(1.6)
    got = pg.evaluate("""() => {
      const s = RHYTHM_APP.songs.filter(x => x.id === 'ep1')[0];
      const c = s.charts.SONG;
      const ns = c.notes.slice().sort((a, b) => a.t - b.t);
      let sim = 0, inLong = 0;
      for (let i = 1; i < ns.length; i++) if (ns[i].t - ns[i-1].t < 0.045 - 1e-9) sim++;
      for (let i = 0; i < ns.length; i++) {
        if (ns[i].type !== 'long') continue;
        for (let j = i + 1; j < ns.length && ns[j].t < ns[i].to - 1e-9; j++) inLong++;
      }
      return { notes: c.notes.length, overlaps: RHYTHM_ENGINE.findOverlaps(c.notes).length,
               edited: !!c.edited, sim: sim, inLong: inLong };
    }""")
    ck('저장된 채보 → 불러올 때 겹침·동시치기 자동 정리(0건)',
       got['overlaps'] == 0 and got['edited'] and got['sim'] == 0 and got['inLong'] == 0
       and got['notes'] < len(bad['notes']), got)

    pg.evaluate("() => RHYTHM_APP.api.start('ep1', 'EASY', {preview: true, autoplay: true})")
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()').get('playing'), 8, 0.2)
    played = pg.evaluate("""() => {
      const P = RHYTHM_APP.P;
      return { notes: P.chart.notes.length, overlaps: RHYTHM_ENGINE.findOverlaps(P.chart.notes).length };
    }""")
    ck('정리된 채보로 플레이 — 플레이 채보도 겹침 0건', played['overlaps'] == 0 and played['notes'] == got['notes'], played)
    pg.screenshot(path=os.path.join(SHOTS, '35-저장채보-정리-플레이.png'))
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.3)

    pg.evaluate("async () => { await RHYTHM_STORE.delChart('ep1', 'SONG'); }")
    pg.context.close()


def run_song_end(br):
    """곡 끝 → 결과 화면."""
    print('\n[E2E] 곡 끝 → 결과 화면', flush=True)
    pg, errs = new_page(br)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.2)
    pg.evaluate("RHYTHM_APP.api.setSetting('fail', false)")

    os.makedirs(os.path.join(GH, '_tests', '_tmp'), exist_ok=True)
    wav = make_click_wav(os.path.join(GH, '_tests', '_tmp', '곡끝시험.wav'), 9.0)
    mp3 = make_click_mp3(wav)
    src = mp3 or wav
    mime = 'audio/mpeg' if mp3 else 'audio/wav'
    fname = os.path.basename(src)
    b64 = base64.b64encode(open(src, 'rb').read()).decode()
    pg.evaluate("""async (o) => {
      const bin = atob(o.b64), u8 = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
      RHYTHM_APP.api.analyzeFile(new File([u8], o.name, {type: o.mime}));
    }""", {'b64': b64, 'name': fname, 'mime': mime})
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.songs().length') > 13, 120, 0.4)
    ck('시험 음악(%s) 올리기 → 보컬 채보 1개 생성' % ('MP3' if mp3 else 'WAV'), ok, pg.evaluate('RHYTHM_APP.api.songs()'))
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

    shown, st = play_and_wait('올린 음악 끝까지 → 결과 화면',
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

    pg.evaluate("() => RHYTHM_APP.api.start('ep1', 'EASY', {autoplay: true})")
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()').get('time') >= 1.0, 15, 0.1)
    seeked = pg.evaluate("""() => {
      const P = RHYTHM_APP.P;
      const target = P.audio.duration - 4;
      P.audio.currentTime = target;
      P.clockSt = { init: false };
      return { target: target, cur: P.audio.currentTime, dur: P.audio.duration };
    }""")
    shown = wait_for(lambda: pg.is_visible('#scr-result'), 30, 0.2)
    ck('수록곡 끝까지 → 결과 화면', shown, {'seek': seeked, 'state': pg.evaluate('RHYTHM_APP.api.state()')})
    if shown:
        pg.screenshot(path=os.path.join(SHOTS, '34-곡끝-수록곡-결과.png'))
    pg.context.close()


def run_legacy_upgrade(br):
    """예전 4단계(8단계)로 저장된 '내 음악' → 곡당 1채보(v5) 자동 업그레이드."""
    print('\n[E2E] 예전 4단계 내 음악 → 곡당 1채보(v5) 자동 업그레이드', flush=True)
    pg, errs = new_page(br)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.2)

    os.makedirs(os.path.join(GH, '_tests', '_tmp'), exist_ok=True)
    wav = make_click_wav(os.path.join(GH, '_tests', '_tmp', '옛날곡.wav'), 10.0)
    b64 = base64.b64encode(open(wav, 'rb').read()).decode()
    # 4단계만 있는 옛 채보 + 오디오를 IndexedDB 에 직접 심는다
    old = pg.evaluate("""async (o) => {
      const bin = atob(o.b64), u8 = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
      const blob = new Blob([u8], {type: 'audio/wav'});
      const rec = { id: 'u_legacy1', name: '옛날곡.wav', mime: 'audio/wav', blob: blob,
                    duration: 10, bpm: 120, phase: 0, addedAt: Date.now() - 86400000 };
      await RHYTHM_STORE.saveAudio(rec);
      const mk = (d, n) => ({ bpm: 120, phase: 0, duration: 10, difficulty: d, level: 4,
        gen: { version: 2, seed: 1 },     /* 옛 분석기(4단계)로 만든 채보 */
        notes: Array.from({length: n}, (_, i) => ({ t: 0.8 + i * 0.5, lane: (i % 8), w: 2, type: 'tap' })) });
      await RHYTHM_STORE.saveChart('u_legacy1', 'EASY', mk('EASY', 10));
      await RHYTHM_STORE.saveChart('u_legacy1', 'NORMAL', mk('NORMAL', 14));
      await RHYTHM_STORE.saveChart('u_legacy1', 'HARD', mk('HARD', 18));
      await RHYTHM_STORE.saveChart('u_legacy1', 'EXPERT', mk('EXPERT', 22));
      return { ok: true };
    }""", {'b64': b64})
    pg.reload(wait_until='load')
    time.sleep(1.6)
    before = pg.evaluate("""() => {
      const s = RHYTHM_APP.songs.filter(x => x.id === 'u_legacy1')[0];
      return s ? Object.keys(s.charts) : [];
    }""")
    ck('옛 내 음악을 불러옴(옛 채보는 버림)', isinstance(before, list), before)
    ok = wait_for(lambda: len(pg.evaluate("""() => {
        const s = RHYTHM_APP.songs.filter(x => x.id === 'u_legacy1')[0];
        return s ? Object.keys(s.charts) : [];
      }""")) == 1, 60, 0.5)
    after = pg.evaluate("""() => {
      const s = RHYTHM_APP.songs.filter(x => x.id === 'u_legacy1')[0];
      const out = { keys: s ? Object.keys(s.charts) : [], notes: 0, gen: null, lv: null };
      if (s && s.charts.SONG) { out.notes = s.charts.SONG.notes.length; out.gen = s.charts.SONG.gen && s.charts.SONG.gen.version; out.lv = s.charts.SONG.level; }
      return out;
    }""")
    ck('곡당 1채보(SONG)로 자동 업그레이드', ok and after['keys'] == ['SONG'], after)
    ck('업그레이드된 채보 — 노트 8+ · gen.version 5 · LV 있음',
       after['notes'] >= 8 and after['gen'] == 5 and isinstance(after['lv'], int), after)
    pg.evaluate("() => RHYTHM_APP.api.select('u_legacy1')")
    time.sleep(0.3)
    ck('업그레이드된 곡 — 곡 자체 LV 표시', 'LV' in pg.inner_text('#songStat'), pg.inner_text('#songStat'))
    pg.screenshot(path=os.path.join(SHOTS, '36-옛내음악-v5-업그레이드.png'))
    pg.context.close()


def run_forced_landscape(br):
    """세로 뷰포트에서 무조건 가로 — 회전·좌표 역변환·가로 레이아웃."""
    print('\n[화면] 무조건 가로모드(세로 뷰포트 강제 회전)', flush=True)
    pg, errs = new_page(br, 412, 892, mobile=True)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.4)

    st = pg.evaluate('RHYTHM_APP.api.landscape()')
    ck('세로 뷰포트 → #app 90도 강제 회전',
       st['rotated'] is True and st['W'] == 892 and st['H'] == 412 and st['W'] > st['H'], st)
    box = pg.evaluate("""() => {
      const a = document.getElementById('app');
      const r = a.getBoundingClientRect();
      return { w: Math.round(r.width), h: Math.round(r.height), tf: getComputedStyle(a).transform };
    }""")
    ck('회전된 #app 이 화면을 꽉 채움(892×412)', abs(box['w'] - 412) <= 2 and abs(box['h'] - 892) <= 2 and box['tf'] != 'none', box)
    ck('세로모드 UI 가 아니라 가로 레이아웃(가로>세로)', st['W'] > st['H'], st)
    pg.screenshot(path=os.path.join(SHOTS, '11-세로회전-홈.png'))

    pg.click('#btnPlay')
    time.sleep(0.8)
    pg.screenshot(path=os.path.join(SHOTS, '12-세로회전-곡선택.png'))
    ck('세로로 들고 있어도 곡 선택이 가로 한 화면', pg.is_visible('#btnStart') and pg.eval_on_selector_all('.scard', 'e => e.length') == 13)

    pg.evaluate("RHYTHM_APP.api.select('ep2')")
    pg.evaluate("RHYTHM_APP.api.start('ep2')")
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 10)
    time.sleep(2.0)
    cv = pg.evaluate("() => { const c = document.getElementById('playCv'); return { w: c.clientWidth, h: c.clientHeight }; }")
    g = pg.evaluate('RHYTHM_APP.renderer.geom()')
    ck('세로 뷰포트 — 캔버스가 가로(892×412)로 재어짐', abs(cv['w'] - 892) <= 2 and abs(cv['h'] - 412) <= 2, cv)
    ck('세로 뷰포트 — 가로 트랙 레이아웃(판정선 82%·바닥 90%+)',
       0.80 <= g['hitRatio'] <= 0.84 and g['halfB'] * 2 / g['W'] >= 0.90, g)
    pg.screenshot(path=os.path.join(SHOTS, '13-세로회전-플레이.png'))

    # 회전 좌표 역변환 — 게임 좌표의 노트 위치를 화면 좌표로 바꿔 실제 터치
    tiny = {'bpm': 120, 'duration': 6.0, 'phase': 0,
            'notes': [{'t': 1.2, 'lane': 3, 'w': 2, 'type': 'tap'},
                      {'t': 2.2, 'lane': 8, 'w': 2, 'type': 'tap'}]}
    pg.evaluate("""(c) => RHYTHM_APP.api.start('ep1','EASY',{chart:c, preview:true, autoplay:false})""", tiny)
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 10)
    scr = pg.evaluate("""() => {
      const R = RHYTHM_APP.renderer, g = R.geom();
      const lx = R.laneX(4, g.yN), ly = g.yN - 6;       /* 노트(3~5레인) 안쪽 */
      const p = RHYTHM_APP.api.toScreen(lx, ly);
      return { lx: lx, ly: ly, sx: p.x, sy: p.y };
    }""")
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['time'] >= 1.16, 6, 0.01)
    if ok:
        pg.touchscreen.tap(scr['sx'], scr['sy'])
    time.sleep(0.4)
    stt = pg.evaluate('RHYTHM_APP.api.state()')
    hits = stt['counts']['perfect'] + stt['counts']['great'] + stt['counts']['good']
    ck('회전 상태에서 터치 좌표 역변환 — 노트 판정', hits >= 1, {'counts': stt['counts'], 'touch': scr})
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)

    # 화면 방향 뒤집기 — 홈 버튼은 없어졌고, 일시정지 메뉴에서 그대로 된다
    pg.click('#btnSongBack')
    time.sleep(0.3)
    ck('홈에 화면 방향 바꾸기 버튼이 없다', pg.eval_on_selector_all('#btnRotate', 'e => e.length') == 0)
    prev = pg.evaluate('RHYTHM_APP.api.landscape()')
    pg.evaluate("RHYTHM_APP.api.start('ep1','NORMAL')")
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 10)
    time.sleep(0.5)
    pg.click('#btnPause')
    time.sleep(0.4)
    pg.click('#btnPauseFlip')
    time.sleep(0.5)
    now = pg.evaluate('RHYTHM_APP.api.landscape()')
    tf = pg.evaluate("() => getComputedStyle(document.getElementById('app')).transform")
    ck('일시정지 메뉴 화면 방향 — 180도 뒤집힘(transform 변경)', now['flip'] != prev['flip'] and now['rotated'] is True, (prev, now, tf))
    pg.screenshot(path=os.path.join(SHOTS, '14-세로회전-방향뒤집기.png'))
    pg.click('#btnPauseFlip')
    time.sleep(0.4)
    ck('한 번 더 누르면 원래 방향', pg.evaluate('RHYTHM_APP.api.landscape()')['flip'] == prev['flip'])
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.3)
    ck('강제 가로 중 스크립트 오류 없음', len([e for e in errs if 'PAGEERROR' in e]) == 0, errs[:3])
    pg.context.close()


def run_landscape(br):
    """가로 뷰포트(폰을 눕힌 상태) — 회전 없이 그대로 가로."""
    print('\n[화면] 가로 뷰포트', flush=True)
    pg, errs = new_page(br, 892, 412, mobile=True)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.2)
    st = pg.evaluate('RHYTHM_APP.api.landscape()')
    ck('가로 뷰포트 — 회전 없이 그대로 가로', st['rotated'] is False and st['W'] == 892 and st['H'] == 412, st)
    pg.evaluate("RHYTHM_APP.api.select('ep2')")
    pg.click('#btnPlay')
    time.sleep(0.7)
    pg.screenshot(path=os.path.join(SHOTS, '15-가로-곡선택.png'))
    ck('가로 화면 — START 버튼이 화면 안에 보임', pg.is_visible('#btnStart'))
    pg.evaluate("RHYTHM_APP.api.start('ep2')")
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 8)
    time.sleep(1.8)
    pg.screenshot(path=os.path.join(SHOTS, '16-가로-플레이.png'))
    ck('가로 모드 플레이 시작', ok)
    s2 = pg.evaluate('RHYTHM_APP.api.state()')
    ck('가로 모드 — 노트·시간 진행', s2['notes'] > 500 and s2['time'] > 0.5, {k: s2[k] for k in ('notes', 'time')})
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
          const st2 = getComputedStyle(el);
          if (st2.position === 'fixed' || st2.display === 'none' || scroller(el)) return;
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
    ck('가로 — 판정선이 화면 위에서 82%', abs(clay['ratio'] - 0.82) < 0.02, clay)
    ck('가로 — 판정선 아래 터치 패드 50px 이상', clay['pad'] >= 50, clay)
    ck('가로 — 트랙 바닥 폭이 화면의 90~98%(꽉 차게)', 0.90 <= clay['halfB'] * 2 / clay['W'] <= 0.98,
       round(clay['halfB'] * 2 / clay['W'], 3))
    ck('가로 — 판정선·패드 어느 높이든 12레인 역투영 정확',
       all(v == 12 for v in clay['rows'].values()), clay['rows'])
    hov = pg.evaluate("""() => {
      const g = RHYTHM_APP.renderer.geom();
      const t = document.getElementById('hudTitle').getBoundingClientRect();
      const p = document.getElementById('btnPause').getBoundingClientRect();
      return { yF: g.yF, jacketTop: g.jacketTop, jacketBottom: g.jacketBottom,
               titleBottom: t.bottom, pauseBottom: p.bottom };
    }""")
    ck('가로 — 트랙·앨범 아트가 상단 HUD와 안 겹침',
       hov['jacketTop'] >= hov['titleBottom'] - 1 and hov['jacketBottom'] <= hov['yF'] and hov['yF'] >= hov['pauseBottom'], hov)
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)
    pg.screenshot(path=os.path.join(SHOTS, '17-가로-곡선택2.png'))
    ck('가로 플레이 중 스크립트 오류 없음', len([e for e in errs if 'PAGEERROR' in e]) == 0, errs[:3])
    pg.context.close()


def run_rotate(br):
    """플레이 중 기기 회전 — 플레이가 이어지고 캔버스가 다시 재어진다."""
    print('\n[화면] 플레이 중 기기 회전', flush=True)
    pg, errs = new_page(br, 892, 412, mobile=True)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.2)
    pg.evaluate("RHYTHM_APP.api.start('ep1','NORMAL')")
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 8)
    time.sleep(1.4)
    t0 = pg.evaluate('RHYTHM_APP.api.state()')['time']
    pg.set_viewport_size({'width': 412, 'height': 892})     # 세로로 들기
    time.sleep(1.0)
    cv = pg.evaluate("() => { const c = document.getElementById('playCv'); return { cw: c.clientWidth, ch: c.clientHeight }; }")
    g = pg.evaluate('RHYTHM_APP.renderer.geom()')
    st = pg.evaluate('RHYTHM_APP.api.state()')
    land = pg.evaluate('RHYTHM_APP.api.landscape()')
    ck('회전 중에도 플레이 계속', ok and st['playing'] and st['time'] > t0, {k: st[k] for k in ('playing', 'time')})
    ck('세로로 돌리면 회전 모드로 바뀜', land['rotated'] is True and land['W'] == 892, land)
    ck('회전 즉시 캔버스 크기 재계산(가로 892×412)', abs(cv['cw'] - 892) <= 2 and abs(cv['ch'] - 412) <= 2, cv)
    ck('회전 직후 가로 레이아웃 — 판정선 82%·바닥 폭 90%+',
       abs(g['hitRatio'] - 0.82) < 0.02 and g['halfB'] * 2 / g['W'] >= 0.90, g)
    pg.screenshot(path=os.path.join(SHOTS, '23-회전-세로로-들기-플레이.png'))
    pg.set_viewport_size({'width': 892, 'height': 412})     # 다시 눕히기
    time.sleep(1.0)
    g2 = pg.evaluate('RHYTHM_APP.renderer.geom()')
    land2 = pg.evaluate('RHYTHM_APP.api.landscape()')
    ck('다시 눕히면 회전 없이 가로로', land2['rotated'] is False and abs(g2['W'] - 892) <= 2 and abs(g2['H'] - 412) <= 2, g2)
    pg.screenshot(path=os.path.join(SHOTS, '24-회전-눕히기-플레이.png'))
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)
    ck('회전 중 스크립트 오류 없음', len([e for e in errs if 'PAGEERROR' in e]) == 0, errs[:3])
    pg.context.close()


def run_portal_card(br):
    print('\n[포털] 카드 연결', flush=True)
    pg, errs = new_page(br)
    pg.goto(BASE + '/index.html', wait_until='load')
    time.sleep(1.4)
    card = pg.eval_on_selector_all('.card[data-gz-card="rhythm"]', 'e => e.length')
    ck('포털에 한판 리듬 카드 있음', card == 1, card)
    if card:
        html = pg.inner_html('.card[data-gz-card="rhythm"]')
        ck('카드가 /rhythm/ 로 연결', 'rhythm/index.html' in html, html[:160])
        ck('카드 문구 — 12레인·내 음악·채보', '12레인' in html and '내 음악' in html, '')
    pg.context.close()


def run_start_fit(br):
    """작은 폰(360×740 세로회전·393×851 세로회전·851×393 가로·640×320)에서
    곡 선택 화면의 큰 START ▶ 가 화면 밖으로 잘리지 않고, 오른쪽 도움말이
    곡 기록 아래 남는 공간을 채우는지 실제 좌표로 확인한다."""
    print('\n[화면] 큰 START ▶ + 오른쪽 도움말 — 작은 폰 3종 + 최소 높이', flush=True)
    MEAS = r"""() => {
      var L = RHYTHM_LAND.state();
      function loc(el){ var r = el.getBoundingClientRect();
        if(!L.rotated) return {t:r.top,b:r.bottom,l:r.left,r:r.right,h:r.height,w:r.width};
        return {t:L.vw-r.right,b:L.vw-r.left,l:r.top,r:r.bottom,h:r.width,w:r.height}; }
      var start = document.getElementById('btnStart');
      var btn = loc(start);
      var up  = loc(document.getElementById('btnSongsUpload'));
      var hb = document.getElementById('songHelp');
      var grid = hb ? hb.querySelector('.helpgrid') : null;
      var cards = hb ? Array.from(hb.querySelectorAll('.hcard')).filter(c => getComputedStyle(c).display !== 'none') : [];
      var last = cards.length ? loc(cards[cards.length - 1]) : null;
      var recs = loc(document.getElementById('songRecs'));
      var colL = loc(document.querySelector('#scr-songs .colL'));
      var diffs = [];
      var ls = document.querySelector('#scr-songs .lscroll');
      var scr = document.getElementById('scr-songs');
      return {W:L.W,H:L.H,rot:L.rotated,btn:btn,up:up,diffs:diffs,
              font: parseFloat(getComputedStyle(start).fontSize),
              colL: colL, recs: recs,
              help: hb ? loc(hb) : null, helpCards: cards.length,
              helpText: hb ? hb.innerText.replace(/\s+/g, ' ').trim() : '',
              helpScroll: grid ? [grid.scrollHeight, grid.clientHeight] : [0, 0],
              lastCard: last,
              lscroll:{h:ls.clientHeight,scroll:ls.scrollHeight},
              shown: !scr.classList.contains('hidden')};
    }"""
    for (w, h, tag) in [(360, 740, '360x740-세로회전'), (393, 851, '393x851-세로회전'),
                        (851, 393, '851x393-가로'), (640, 320, '640x320-최소높이')]:
        pg, errs = new_page(br, w, h, mobile=True)
        pg.goto(BASE + '/rhythm/', wait_until='load')
        time.sleep(1.1)
        pg.click('#btnPlay')
        time.sleep(0.7)
        d = pg.evaluate(MEAS)
        b = d['btn']
        inner = (b['t'] >= -0.5 and b['b'] <= d['H'] - 6 and b['l'] >= -0.5 and b['r'] <= d['W'] + 0.5)
        ck('START ▶ 화면 안 100%% — %s (top %.0f / bottom %.0f / H %d)' % (tag, b['t'], b['b'], d['H']),
           d['shown'] and inner, d)
        ck('START ▶ 가 큰 버튼(높이 %.0f·글자 %.0fpx) — %s' % (b['h'], d['font'], tag),
           b['h'] >= 56 and d['font'] >= 17, {'h': b['h'], 'font': d['font']})
        ck('START ▶ 가 왼쪽 컬럼 폭을 다 씀 — %s' % tag,
           b['w'] >= d['colL']['w'] - 1, {'start': round(b['w'], 1), 'colL': round(d['colL']['w'], 1)})
        ck('🎧 올리기 버튼도 화면 안(상단) — %s' % tag, d['up']['b'] <= d['H'] - 6 and d['up']['t'] >= -0.5, d['up'])
        ck('난이도 버튼 없이 START ▶ 만 — %s' % tag, len(d['diffs']) == 0, len(d['diffs']))
        ck('스크롤 없이 한 화면 — %s' % tag, d['lscroll']['scroll'] <= d['lscroll']['h'] + 1, d['lscroll'])
        # 오른쪽 도움말 — 곡 기록(recs) 아래 공간을 채우고, 잘리지 않고, 화면 안
        hp = d['help']
        ck('오른쪽 도움말 패널 있음 — %s (카드 %d장)' % (tag, d['helpCards']),
           hp is not None and d['helpCards'] >= 3 and hp['h'] > 60, {'help': hp, 'cards': d['helpCards']})
        ck('도움말이 곡 기록 아래 공백을 채움 — %s' % tag,
           hp is not None and hp['t'] >= d['recs']['b'] - 1 and hp['b'] <= d['H'] - 4,
           {'help': hp, 'recs': d['recs'], 'H': d['H']})
        ck('도움말 내용이 가수 조작법·노트 종류 안내 — %s' % tag,
           ('터치' in d['helpText'] or '판정선' in d['helpText']) and '노트' in d['helpText'],
           d['helpText'][:80])
        ck('도움말 카드가 잘리지 않음(스크롤 없이) — %s' % tag,
           d['helpScroll'][0] <= d['helpScroll'][1] + 1
           and (d['lastCard'] is None or d['lastCard']['b'] <= d['H'] - 3), d['helpScroll'])
        pg.screenshot(path=os.path.join(SHOTS, '30-곡선택-START-%s.png' % tag))
        ck('스크립트 오류 없음 — %s' % tag, len([e for e in errs if 'PAGEERROR' in e]) == 0, errs[:2])
        pg.context.close()


def run_result_fit(br):
    """결과 화면 — 좌(표지·등급·점수·정확도) 우(판정 5종·MAX COMBO·다시하기/곡 선택) 2단이
    화면을 꽉 채우고, 640×320(최소 높이)·851×393(가로)·360×740·320×640(세로 회전)에서
    등급·점수·5종 판정·버튼이 겹치거나 잘리지 않는지 실제 좌표로 확인한다. """
    print('\n[화면] 결과 화면 풀사이즈 2단 — 4종 화면 비잘림·겹침 없음', flush=True)
    MEAS = r"""() => {
      var L = RHYTHM_LAND.state();
      function loc(el){ if(!el) return null; var r = el.getBoundingClientRect();
        if(!L.rotated) return {t:+r.top.toFixed(1),b:+r.bottom.toFixed(1),l:+r.left.toFixed(1),r:+r.right.toFixed(1),w:+r.width.toFixed(1),h:+r.height.toFixed(1)};
        return {t:+(L.vw-r.right).toFixed(1),b:+(L.vw-r.left).toFixed(1),l:+r.top.toFixed(1),r:+r.bottom.toFixed(1),w:+r.height.toFixed(1),h:+r.width.toFixed(1)}; }
      var q = function(s){ return document.querySelector(s); };
      var txt = function(id){ var e = document.getElementById(id); return e ? e.innerText.trim() : ''; };
      var fs = function(s){ var e = q(s); return e ? parseFloat(getComputedStyle(e).fontSize) : 0; };
      var btn = document.getElementById('btnToSongs');
      var br = btn.getBoundingClientRect();
      var hit = document.elementFromPoint(br.left + br.width/2, br.top + br.height/2);
      var jk = document.getElementById('resJacket');
      return {
        W: L.W, H: L.H, rot: L.rotated, screen: RHYTHM_APP.screen,
        shown: !document.getElementById('scr-result').classList.contains('hidden'),
        grade: document.getElementById('scr-result').getAttribute('data-grade'),
        panels: [loc(q('.res-left')), loc(q('.res-right'))],
        jacket: loc(jk), jacketBg: (jk.style.backgroundImage||'').indexOf('url') === 0,
        song: loc(document.getElementById('resSong')), artist: loc(document.getElementById('resArtist')),
        pills: loc(q('.res-pills')),
        rankBox: loc(q('.res-rankbox')), rank: loc(document.getElementById('resRank')), rankFont: fs('#resRank'),
        score: loc(document.getElementById('resScore')), scoreFont: fs('#resScore'),
        acc: loc(q('.res-accwrap')), accBar: loc(document.querySelector('.res-acctrack i')),
        badges: loc(document.getElementById('resBadges')), badgeN: document.querySelectorAll('#resBadges .res-badge').length,
        top: loc(q('.res-top')), cards: Array.prototype.map.call(document.querySelectorAll('#resCounts .rcard'), loc),
        ratio: loc(document.getElementById('resRatio')), ratioSeg: document.querySelectorAll('#resRatio i').length,
        combo: loc(q('.res-combo')), comboFont: fs('.cm-main b'), next: loc(q('.cm-next')),
        btns: [loc(document.getElementById('btnRetry')), loc(btn)], btnFont: fs('#btnToSongs'),
        btnHit: hit ? (hit.id || hit.className || hit.tagName) : '',
        fx: loc(document.getElementById('resFx')),
        fxPointer: q('.res-stage') ? getComputedStyle(q('.res-stage')).pointerEvents : '',
        texts: {rank: txt('resRank'), score: txt('resScore'), acc: txt('resAcc'), song: txt('resSong'),
                artist: txt('resArtist'), combo: txt('resCombo'), counts: txt('resCounts'), next: txt('resNextLabel') + ' ' + txt('resNextGap')}
      };
    }"""
    DEMO_S = {'rank': 'S+', 'score': 998420, 'maxCombo': 540, 'isNew': True, 'fullCombo': True,
              'counts': {'perfect': 512, 'great': 22, 'good': 4, 'bad': 1, 'miss': 1}}
    DEMO_F = {'rank': 'F', 'score': 0, 'acc': 0, 'maxCombo': 0, 'failed': True,
              'counts': {'perfect': 0, 'great': 0, 'good': 0, 'bad': 0, 'miss': 19}}
    for (w, h, tag) in [(640, 320, '640x320-최소높이'), (851, 393, '851x393-가로'),
                        (360, 740, '360x740-세로회전'), (320, 640, '320x640-세로회전')]:
        pg, errs = new_page(br, w, h, mobile=True)
        pg.goto(BASE + '/rhythm/', wait_until='load')
        time.sleep(1.1)
        for grade, demo in (('S+', DEMO_S), ('F', DEMO_F)):
            pg.evaluate("(o) => RHYTHM_APP.api.resultDemo(o)", demo)
            time.sleep(0.7)
            d = pg.evaluate(MEAS)
            W, H = d['W'], d['H']

            def inside(e):
                return e is not None and e['t'] >= -0.6 and e['b'] <= H + 0.6 and e['l'] >= -0.6 and e['r'] <= W + 0.6

            L, R = d['panels'][0], d['panels'][1]
            ck('결과 화면 표시·등급 표시 — %s %s' % (tag, grade),
               d['shown'] and d['screen'] == 'result' and d['grade'] == grade and d['texts']['rank'] == grade, d['texts'])
            # 1) 화면을 꽉 채우는 2단
            ck('결과가 화면을 꽉 채움(좌우 %.0f%% · 높이 %.0f%%) — %s %s' % (
                (R['r'] - L['l']) / W * 100, min(L['h'], R['h']) / H * 100, tag, grade),
               (R['r'] - L['l']) >= W * 0.92 and min(L['h'], R['h']) >= H * 0.90 and L['l'] <= 12 and R['r'] >= W - 12 and L['t'] <= 12 and L['b'] >= H - 12,
               {'L': L, 'R': R})
            # 2) 두 패널이 서로 겹치지 않고 화면 안
            ck('좌우 패널 겹침 없음·화면 안 — %s %s' % (tag, grade),
               L['r'] <= R['l'] - 1 and inside(L) and inside(R), {'L': L, 'R': R})
            # 3) 곡 정보 + 등급 + 점수 + 정확도 (왼편) — 잘리지 않고 겹치지 않음
            ok_left = all(inside(d[k]) for k in ('jacket', 'song', 'rankBox', 'score', 'acc'))
            ck('곡 표지·제목·등급·점수·정확도가 화면 안 — %s %s' % (tag, grade), ok_left,
               {k: d[k] for k in ('jacket', 'song', 'rankBox', 'score', 'acc')})
            ck('표지 썸네일이 배경 그림으로 크게 — %s %s (%.0fpx)' % (tag, grade, d['jacket']['h']),
               d['jacketBg'] and d['jacket']['h'] >= H * 0.14 and d['jacket']['h'] <= L['h'] * 0.45, d['jacket'])
            ck('등급 글자가 초대형(글자 %.0fpx · 링 %.0fpx) — %s %s' % (d['rankFont'], d['rankBox']['h'], tag, grade),
               d['rankFont'] >= 30 and d['rankBox']['h'] >= H * 0.19 and d['rank']['h'] >= H * 0.09, {'f': d['rankFont'], 'box': d['rankBox'], 'rank': d['rank']})
            ck('점수가 큰 숫자(글자 %.0fpx) — %s %s' % (d['scoreFont'], tag, grade),
               d['scoreFont'] >= 20 and (d['texts']['score'].replace(',', '').isdigit()), d['texts']['score'])
            ck('정확도 %%·게이지 바 — %s %s' % (tag, grade),
               d['texts']['acc'].endswith('%') and d['accBar']['w'] > 0 and inside(d['acc']), (d['texts']['acc'], d['accBar']))
            ck('왼편 세로 순서 겹침 없음 — %s %s' % (tag, grade),
               d['song']['b'] <= d['rankBox']['t'] + 1 and d['rankBox']['b'] <= d['score']['t'] + 1
               and d['score']['b'] <= d['acc']['t'] + 1 and d['acc']['b'] <= d['badges']['t'] + 2,
               {k: d[k] for k in ('song', 'rankBox', 'score', 'acc', 'badges')})
            # 4) 판정 5종 + 비율 바 + MAX COMBO + 버튼 (오른편)
            ck('판정 카드 5장·전부 화면 안 — %s %s' % (tag, grade),
               len(d['cards']) == 5 and all(inside(c) for c in d['cards'])
               and all(t in d['texts']['counts'] for t in ('PERFECT', 'GREAT', 'GOOD', 'BAD', 'MISS')), d['cards'])
            ck('판정 카드가 서로 겹치지 않음 — %s %s' % (tag, grade),
               all(d['cards'][i]['r'] <= d['cards'][i + 1]['l'] + 0.6 for i in range(4)), d['cards'])
            ck('판정 5종 컬러 비율 바 — %s %s (%d칸)' % (tag, grade, d['ratioSeg']),
               d['ratioSeg'] >= 1 and d['ratio']['w'] >= R['w'] * 0.8 and inside(d['ratio']), d['ratio'])
            ck('MAX COMBO 큰 카드(글자 %.0fpx) — %s %s' % (d['comboFont'], tag, grade),
               d['comboFont'] >= 24 and d['combo']['w'] >= R['w'] * 0.8 and d['texts']['combo'].replace(',', '').isdigit()
               and inside(d['combo']), {'f': d['comboFont'], 'box': d['combo'], 'txt': d['texts']['combo']})
            ck('다시 하기·곡 선택 큰 버튼(높이 %.0f·글자 %.0fpx) — %s %s' % (d['btns'][1]['h'], d['btnFont'], tag, grade),
               d['btns'][0]['h'] >= 38 and d['btns'][1]['h'] >= 38 and d['btnFont'] >= 12.5
               and d['btns'][0]['w'] >= R['w'] * 0.36 and d['btns'][1]['w'] >= R['w'] * 0.36
               and d['btns'][0]['r'] <= d['btns'][1]['l'] - 1 and all(inside(b) for b in d['btns']),
               {'btn1': d['btns'][0], 'btn2': d['btns'][1], 'font': d['btnFont']})
            ck('오른편 세로 순서 겹침 없음 — %s %s' % (tag, grade),
               d['top']['b'] <= d['cards'][0]['t'] + 1 and d['cards'][0]['b'] <= d['ratio']['t'] + 1
               and d['ratio']['b'] <= d['combo']['t'] + 1 and d['combo']['b'] <= d['btns'][0]['t'] + 1,
               dict([(k, d[k]) for k in ('top', 'ratio', 'combo')] + [('cards0', d['cards'][0]), ('btn0', d['btns'][0])]))
            ck('효과(빛가루·조명)가 버튼 클릭을 가리지 않음 — %s %s' % (tag, grade),
               d['fxPointer'] == 'none' and d['fx']['w'] > 0 and d['btnHit'] == 'btnToSongs', {'fx': d['fx'], 'hit': d['btnHit']})
            ck('스크립트 오류 없음 — %s %s' % (tag, grade), len([e for e in errs if 'PAGEERROR' in e]) == 0, errs[:2])
            pg.screenshot(path=os.path.join(SHOTS, '35-결과화면-%s-%s.png' % (tag, grade.replace('+', 'p'))))
        # 결과 화면에서 곡 선택 버튼이 실제로 동작
        pg.click('#btnToSongs')
        time.sleep(0.4)
        ck('결과 화면 → 곡 선택 버튼 동작 — %s' % tag, pg.evaluate('RHYTHM_APP.screen') == 'songs', pg.evaluate('RHYTHM_APP.screen'))
        pg.context.close()


def make_tagged_mp3(out_path, src_mp3, jpg_path, title, artist, album):
    """ID3v2.3(TIT2·TPE1·TALB·APIC) 태그를 붙인 시험용 MP3 를 만든다."""
    img = open(jpg_path, 'rb').read()
    data = open(src_mp3, 'rb').read()

    def ss(n):
        return bytes([(n >> 21) & 0x7f, (n >> 14) & 0x7f, (n >> 7) & 0x7f, n & 0x7f])

    def frame(fid, payload):
        n = len(payload)
        return fid.encode() + bytes([(n >> 24) & 255, (n >> 16) & 255, (n >> 8) & 255, n & 255]) + b'\x00\x00' + payload

    def text(v):
        return b'\x03' + v.encode('utf-8')

    body = (frame('TIT2', text(title)) + frame('TPE1', text(artist)) + frame('TALB', text(album)) +
            frame('APIC', b'\x00image/jpeg\x00\x03\x00' + img))
    with open(out_path, 'wb') as f:
        f.write(b'ID3\x03\x00\x00' + ss(len(body)) + body + data)
    return out_path


def run_cover(br):
    """앨범 표지 — MP3 태그 그림, iTunes 검색, 곡 선택 화면 🖼️ 일괄 찾기, 내 사진 고정."""
    import urllib.parse
    print('\n[E2E] 내 음악 앨범 표지 — 태그 그림 · 인터넷 검색 · 일괄 찾기', flush=True)
    tmp = os.path.join(GH, '_tests', '_tmp')
    os.makedirs(tmp, exist_ok=True)
    jpg1_path = os.path.join(GH, 'rhythm', 'img', 'ep1.jpg')
    jpg2_path = os.path.join(GH, 'rhythm', 'img', 'ep2.jpg')
    tagged = make_tagged_mp3(os.path.join(tmp, 'cover_tagged.mp3'),
                             os.path.join(GH, 'rhythm', 'audio', 'dance01.mp3'),
                             jpg1_path, "I Don't Care", '2NE1', '2NE1 1st Mini Album')
    state = {'net': 'ok', 'art': open(jpg1_path, 'rb').read(), 'hits': 0, 'unknown_match': False}

    def itunes(route):
        state['hits'] += 1
        if state['net'] == 'fail':
            route.abort()
            return
        term = urllib.parse.unquote(route.request.url.split('term=')[1].split('&')[0])
        low = term.lower()
        if "don" in low or '2ne1' in low:
            track, artist, album = "I Don't Care", '2NE1', '2NE1 1st Mini Album'
        elif 'all' in low or '서인국' in term:
            track, artist, album = 'All for You', 'Seo In Guk', 'Reply 1997 OST'
        elif state.get('unknown_match'):
            track, artist, album = term, 'Unknown Artist', 'Unknown Album'
        else:
            track, artist, album = 'Nothing At All', 'Nobody', 'Some Album'
        route.fulfill(status=200, content_type='text/javascript',
                      headers={'access-control-allow-origin': '*'},
                      body=json.dumps({'resultCount': 1, 'results': [{
                          'trackName': track, 'artistName': artist, 'collectionName': album,
                          'artworkUrl100': 'https://is1-ssl.mzstatic.com/image/thumb/x/100x100bb.jpg'}]}))

    def artwork(route):
        route.fulfill(status=200, content_type='image/jpeg',
                      headers={'access-control-allow-origin': '*'}, body=state['art'])

    pg, errs = new_page(br)
    pg.route('https://itunes.apple.com/**', itunes)
    pg.route('https://is1-ssl.mzstatic.com/**', artwork)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(0.9)

    def rows():
        return pg.evaluate('RHYTHM_APP.api.coverRows()')

    def row(sid):
        for r in rows():
            if r['id'] == sid:
                return r
        return {}

    # ── 1) MP3 태그에 든 앨범 그림을 그대로 (인터넷 요청 0회) ──
    pg.evaluate("""async () => {
      const buf = await (await fetch('/_tests/_tmp/cover_tagged.mp3')).arrayBuffer();
      RHYTHM_APP.api.analyzeFile(new File([buf], '2ne1-i dont care.mp3', {type: 'audio/mpeg'}));
    }""")
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.songs().length') == 14, 90, 0.4)
    ck('표지 — 올린 MP3 분석·등록 완료', ok, pg.evaluate('RHYTHM_APP.api.songs()')[-1:] if ok else '')
    r0 = rows()[0] if rows() else {}
    ck('표지 — MP3 안의 앨범 아트(APIC)를 표지로 씀', r0.get('cover') and r0.get('source') == 'id3' and r0.get('len', 0) > 3000, r0)
    ck('표지 — 태그의 제목·가수를 곡 정보로 씀', r0.get('title') == "I Don't Care" and r0.get('artist') == '2NE1', r0)
    ck('표지 — 태그 그림이 있으면 인터넷 검색을 하지 않음', state['hits'] == 0, state['hits'])
    bg = pg.evaluate("""() => {
      const c = Array.from(document.querySelectorAll('#songStrip .scard')).pop();
      return c ? c.querySelector('.cover').style.backgroundImage.slice(0, 30) : '';
    }""")
    ck('표지 — 곡 선택 카드가 실제 표지 그림으로 바뀜', 'data:image/jpeg' in bg, bg)
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.3)

    # ── 2) 표지 없는 내 음악 3곡(예전 업로드) → 🖼️ 일괄 찾기 ──
    pg.evaluate("""async () => {
      const add = async (id, name, delay) => {
        const blob = await (await fetch('/rhythm/audio/dance03.mp3')).blob();
        await RHYTHM_STORE.saveAudio({ id: id, name: name, mime: 'audio/mpeg',
          blob: new File([blob], name, {type: 'audio/mpeg'}),
          duration: 120, bpm: 130, phase: 0, addedAt: Date.now() + delay });
      };
      await add('u_old1', 'All For You - 서인국.mp3', 1);
      await add('u_old2', '2ne1-i dont care.mp3', 2);
      await add('u_old3', '듣보잡 노래.mp3', 3);
    }""")
    pg.reload(wait_until='load')
    time.sleep(1.2)
    ck('표지 — 예전에 올린 곡은 기본 아이콘 상태로 시작', all(not r['cover'] for r in rows() if r['id'].startswith('u_old')), rows())

    pg.click('#btnPlay')
    time.sleep(0.4)
    pg.click('#btnSongsCover')
    time.sleep(0.4)
    ck('표지 — 곡 선택 화면 🖼️ 버튼으로 표지 화면이 열림', pg.evaluate("!!document.getElementById('cvList')"), '')
    ck('표지 — 내 음악이 곡마다 한 줄씩 보임', pg.evaluate("document.querySelectorAll('#cvList .cvrow').length") == 4,
       pg.evaluate("document.querySelectorAll('#cvList .cvrow').length"))
    pg.screenshot(path=os.path.join(SHOTS, '70-표지-찾기-화면.png'))

    pg.click('#cvAll')
    prog = pg.evaluate("(document.getElementById('cvStat')||{}).textContent||''")
    ck('표지 — 진행 상태가 보임(표지 찾는 중 n/n)', '찾는 중' in prog, prog)
    done = wait_for(lambda: '찾음' in (pg.evaluate("(document.getElementById('cvStat')||{}).textContent||''") or ''), 60, 0.25)
    ck('표지 — 일괄 찾기 완료(못 찾은 곡은 남김)',
       done and '2곡 찾음' in pg.evaluate("document.getElementById('cvStat').textContent") and
       '1곡 못 찾음' in pg.evaluate("document.getElementById('cvStat').textContent"),
       pg.evaluate("(document.getElementById('cvStat')||{}).textContent"))
    ck('표지 — 검색으로 찾은 표지가 곡에 붙음', row('u_old1').get('cover') and row('u_old1').get('source') == 'itunes', row('u_old1'))
    ck('표지 — 확실한 검색 결과면 곡 제목·가수도 정리(2NE1 I Don\'t Care)',
       row('u_old2').get('title') == "I Don't Care" and row('u_old2').get('artist') == '2NE1', row('u_old2'))
    ck('표지 — 어설픈 결과로 곡 이름을 바꾸지 않음(All For You - 서인국 그대로)',
       row('u_old1').get('title') == 'All For You - 서인국', row('u_old1').get('title'))
    ck('표지 — 관계없는 곡은 표지를 붙이지 않음', not row('u_old3').get('cover'), row('u_old3'))
    pg.screenshot(path=os.path.join(SHOTS, '71-표지-찾기-완료.png'))

    # ── 3) 새로고침(IndexedDB) 후에도 표지 유지 ──
    pg.reload(wait_until='load')
    time.sleep(1.2)
    ck('표지 — 새로고침 후에도 기기에 저장된 표지가 그대로', row('u_old1').get('cover') and row('u_old2').get('cover'), rows())

    # ── 4) 검색어를 고쳐 다시 찾기 ──
    pg.click('#btnPlay')
    time.sleep(0.4)
    pg.click('#btnSongsCover')
    time.sleep(0.4)
    pg.click('#cvList .cvrow[data-s="u_old3"] button[data-act="cv-find"]')
    time.sleep(0.2)
    ck('표지 — 🔎 를 누르면 검색어 입력칸이 열림',
       pg.evaluate("!document.querySelector('.cvqline[data-q=\\\"u_old3\\\"]').classList.contains('hidden')"), '')
    pg.locator('.cvqline[data-q="u_old3"] .cvq').fill('2NE1 I Don\'t Care')
    pg.click('.cvqline[data-q="u_old3"] button[data-act="cv-go"]')
    found = wait_for(lambda: bool(row('u_old3').get('cover')), 25, 0.25)
    ck('표지 — 검색어를 고쳐 찾으면 그 곡에도 표지가 붙음', found and row('u_old3').get('source') == 'itunes', row('u_old3'))

    # ── 5) 내 사진으로 바꾸면 그 뒤 일괄 찾기도 건드리지 않음 ──
    before = row('u_old3').get('len')
    with pg.expect_file_chooser() as fci:
        pg.click('#cvList .cvrow[data-s="u_old3"] button[data-act="cv-pic"]')
    fci.value.set_files(jpg2_path)
    locked = wait_for(lambda: row('u_old3').get('locked') is True, 20, 0.25)
    ck('표지 — 📷 내 사진으로 표지를 바꾸면 "내 사진"으로 고정',
       locked and row('u_old3').get('source') == 'user' and row('u_old3').get('cover'), row('u_old3'))
    pg.screenshot(path=os.path.join(SHOTS, '72-표지-내사진.png'))

    pg.evaluate("""async () => {
      const blob = await (await fetch('/rhythm/audio/dance04.mp3')).blob();
      await RHYTHM_STORE.saveAudio({ id: 'u_old4', name: '듣보잡 노래.mp3', mime: 'audio/mpeg',
        blob: new File([blob], '듣보잡 노래.mp3', {type: 'audio/mpeg'}),
        duration: 120, bpm: 120, phase: 0, addedAt: Date.now() + 9 });
    }""")
    pg.reload(wait_until='load')
    time.sleep(1.2)
    after = row('u_old3')
    ck('표지 — 고정한 내 사진은 새로고침해도 그대로', after.get('locked') is True and after.get('source') == 'user' and abs(after.get('len', 0) - before) < 20000, (before, after))

    # ── 5-1) 내 사진이어도 검색어로 직접 찾으면 그 표지로 바뀌고 고정이 풀린다 ──
    pg.evaluate("() => RHYTHM_APP.api.coverFind('u_old3', '2NE1 I Don\\'t Care')")
    switched = wait_for(lambda: row('u_old3').get('locked') is False and row('u_old3').get('source') == 'itunes', 25, 0.25)
    ck('표지 — 🔎로 직접 찾으면 내 사진 고정이 풀리고 검색 표지로 바뀜', switched, row('u_old3'))

    # ── 6) 인터넷이 안 될 때 — 오류 없이 기본 아이콘 유지 ──
    state['net'] = 'fail'
    res = pg.evaluate("() => RHYTHM_APP.api.coverFind('u_old4')")
    time.sleep(0.5)
    ck('표지 — 인터넷이 안 되면 조용히 못 찾음(오류·덮어쓰기 없음)',
       not row('u_old4').get('cover'), row('u_old4'))
    state['net'] = 'ok'
    state['unknown_match'] = True
    pg.evaluate("RHYTHM_APP.api.coverFind('u_old4')")
    got = wait_for(lambda: bool(row('u_old4').get('cover')), 25, 0.25)
    ck('표지 — 다시 연결되면 그 곡 표지도 찾음', got, row('u_old4'))

    bad = [e for e in errs if 'PAGEERROR' in e]
    ck('표지 — E2E 중 스크립트 오류 없음', len(bad) == 0, bad[:3])
    pg.context.close()


# ═══════════════════════════════════════════════════════════════════════════
#  공개곡 — 관리자가 올린 곡을 저장소에 두고 모두가 플레이
# ═══════════════════════════════════════════════════════════════════════════
def run_public(br):
    print('\n[E2E] 공개곡 — 관리자 올린 곡을 모두가 플레이', flush=True)
    tmp = os.path.join(GH, '_tests', '_tmp')
    os.makedirs(tmp, exist_ok=True)
    wav = make_click_wav(os.path.join(tmp, 'pub_t.wav'), seconds=9.0, bpm=120)
    mp3 = make_click_mp3(wav)
    if not mp3 or not os.path.exists(mp3):
        ck('공개곡 — 시험용 MP3 준비', False, 'ffmpeg 실패')
        return
    mp3_bytes = open(mp3, 'rb').read()
    notes = [{'t': round(1.0 + i * 0.5, 3), 'lane': i % 10, 'w': 2, 'type': 'tap'} for i in range(14)]
    chart = {'bpm': 120, 'offset': 0, 'phase': 0, 'duration': 9.0, 'difficulty': 'SONG', 'level': 17,
             'laneCount': 12, 'gen': {'version': 5, 'seed': 7, 'density': 1}, 'vocal': False, 'notes': notes}
    with open(os.path.join(tmp, 'pub_t_chart.json'), 'w', encoding='utf-8') as f:
        json.dump({'format': 'hanpan-rhythm-chart', 'version': 1,
                   'song': {'id': 'pub-t1', 'title': '공개 시험곡'}, 'chart': chart}, f, ensure_ascii=False)
    with open(os.path.join(tmp, 'pub_t_plain.json'), 'w', encoding='utf-8') as f:
        json.dump(chart, f, ensure_ascii=False)
    art = open(os.path.join(GH, 'rhythm', 'img', 'ep1.jpg'), 'rb').read()

    e1 = {'id': 'pub-t1', 'title': '공개 시험곡', 'artist': '시험', 'bpm': 120, 'level': 17,
          'duration': 9.0, 'audio': '../_tests/_tmp/pub_t.mp3', 'cover': 'img/ep1.jpg',
          'chart': '../_tests/_tmp/pub_t_chart.json', 'addedAt': '2026-12-14'}
    e2 = {'id': 'pub-t2', 'title': '채보 없는 공개곡', 'artist': '시험', 'bpm': 120, 'level': 12,
          'duration': 9.0, 'audio': '../_tests/_tmp/pub_t.mp3', 'cover': '',
          'chart': '../_tests/_tmp/nope_chart.json', 'addedAt': '2026-12-14'}

    # ── 1) 목록을 읽어 곡 목록에 붙이고 카드에 🌐 공개 배지 ──
    pg, errs = new_page(br, public=[e1, e2])
    pg.goto(BASE + '/rhythm/', wait_until='load')
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.songs().length') == 15, 15, 0.2)
    ck('공개곡 — public-songs.json 을 읽어 곡 목록에 붙임(수록 13 + 공개 2)', ok,
       pg.evaluate('RHYTHM_APP.api.songs().map(function(s){return s.id;})'))
    pg.click('#btnPlay')
    time.sleep(0.8)
    ck('공개곡 — 곡 선택 카드 15장', pg.eval_on_selector_all('.scard', 'e => e.length') == 15,
       pg.eval_on_selector_all('.scard', 'e => e.length'))
    badges = pg.evaluate("""() => Array.from(document.querySelectorAll('.scard')).map(e => {
      const c = e.querySelector('.srcc');
      return c ? (c.className.replace('srcc ', '') + '|' + c.textContent) : '';
    })""")
    ck('공개곡 — 공개곡 카드에만 🌐 공개 배지(수록곡은 배지 없음)',
       badges.count('pub|🌐 공개') == 2 and badges.count('') == 13, badges)
    pg.evaluate("RHYTHM_APP.api.select('pub-t1')")
    time.sleep(0.5)
    st_txt = pg.inner_text('#songStat')
    ck('공개곡 — 곡 정보에 공개곡 표시·LV·BPM', '공개곡' in st_txt and 'LV' in st_txt and 'BPM' in st_txt, st_txt)
    ck('공개곡 — 카드 표지가 저장소 그림 주소', 'img/ep1.jpg' in pg.evaluate(
        "() => document.querySelector('.scard.on .cover').style.backgroundImage"),
        pg.evaluate("() => document.querySelector('.scard.on .cover').style.backgroundImage"))
    pg.screenshot(path=os.path.join(SHOTS, '90-공개곡-곡선택.png'))

    # ── 2) 원격 채보를 받아 캐시 / 없는 채보는 오디오 분석으로 폴백 ──
    loaded = wait_for(lambda: (pg.evaluate('RHYTHM_APP.api.publicState()')[0] or {}).get('chart'), 20, 0.3)
    ps = pg.evaluate('RHYTHM_APP.api.publicState()')
    ck('공개곡 — 원격 차트 파일을 받아 채보로 씀', loaded and ps[0]['notes'] == len(notes), ps)
    cached = pg.evaluate("async () => { const r = await RHYTHM_STORE.getChart('pub-t1', 'SONG'); return r ? r.chart.notes.length : 0; }")
    ck('공개곡 — 받은 채보를 기기(IndexedDB)에 캐시', cached == len(notes), cached)
    fb = wait_for(lambda: (pg.evaluate('RHYTHM_APP.api.publicState()')[1] or {}).get('chart'), 90, 0.4)
    ps2 = pg.evaluate('RHYTHM_APP.api.publicState()')
    ck('공개곡 — 채보 파일이 없으면 오디오 분석으로 폴백(재생 가능)', fb and ps2[1]['notes'] > 3, ps2)

    # ── 3) 원격 음원 재생 ──
    pg.evaluate("RHYTHM_APP.api.start('pub-t1', {autoplay: true})")
    okp = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 10)
    time.sleep(1.0)
    a = pg.evaluate("() => { const P = RHYTHM_APP.P; return { src: P && P.audio ? P.audio.src : '', dur: P && P.audio ? P.audio.duration : 0, title: (document.getElementById('hudTitle')||{}).textContent || '' }; }")
    ck('공개곡 — 저장소 음원 주소로 재생(스트리밍)', okp and a['src'].startswith('http') and '/_tests/_tmp/pub_t.mp3' in a['src'], a)
    ck('공개곡 — 음원 길이를 읽고 플레이 화면 제목 표시', a['dur'] > 5 and a['title'] == '공개 시험곡', a)
    time.sleep(4.0)
    stt = pg.evaluate('RHYTHM_APP.api.state()')
    ck('공개곡 — 자동 연주로 노트 판정 발생', stt['score'] > 0, {k: stt[k] for k in ('score', 'time', 'counts')})
    pg.screenshot(path=os.path.join(SHOTS, '90b-공개곡-플레이.png'))
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)

    # ── 4) 공개곡은 읽기 전용 · 내 음악 관리 목록에 섞이지 않음 ──
    rows = pg.evaluate('RHYTHM_APP.api.coverRows().map(r => r.id)')
    ck('공개곡 — 내 음악 표지 목록에 섞이지 않음', not any(str(r).startswith('pub-') for r in rows), rows)
    ck('공개곡 — 공개곡에는 공개 등록 버튼이 없음',
       pg.evaluate("() => document.querySelectorAll('[data-act=\"mine-pub\"]').length") == 0)
    mod = pg.evaluate("""() => {
      const s = RHYTHM_APP.songs.filter(x => x.pub)[0];
      return { charts: Object.keys(s.charts), editable: !!s.blob };
    }""")
    ck('공개곡 — 채보는 읽기 전용(기기 파일 blob 없음 · 다운로드 스트리밍)',
       mod['charts'] == ['SONG'] and mod['editable'] is False, mod)
    bad = [e for e in errs if 'PAGEERROR' in e]
    ck('공개곡 — 재생·캐시 중 스크립트 오류 없음', len(bad) == 0, bad[:3])
    pg.context.close()

    # ── 5) 빈 목록·깨진 JSON 은 조용히 무시(수록곡 그대로) ──
    for label, public in (('빈 목록', []), ('깨진 JSON', '{oops')):
        pgb, errsb = new_page(br, public=public)
        pgb.goto(BASE + '/rhythm/', wait_until='load')
        time.sleep(1.0)
        n = pgb.evaluate('RHYTHM_APP.api.songs().length')
        ck('공개곡 — %s 이면 수록곡 13곡 그대로 열림' % label, n == 13, n)
        ck('공개곡 — %s 에서 스크립트 오류 없음' % label, len([e for e in errsb if 'PAGEERROR' in e]) == 0, errsb[:2])
        pgb.context.close()

    # ── 6) 공개 등록 파일(번들) 만들기 ──
    print('\n[E2E] 공개 등록 파일 · 공개 취소 파일', flush=True)
    e4 = dict(e1, id='pub-pubtest', title='공개된 내 곡', chart='../_tests/_tmp/pub_t_plain.json')
    pg4, errs4 = new_page(br, public=[e1, e4])
    pg4.goto(BASE + '/rhythm/', wait_until='load')
    wait_for(lambda: pg4.evaluate('RHYTHM_APP.api.songs().length') == 15, 15, 0.2)
    plain = wait_for(lambda: (pg4.evaluate('RHYTHM_APP.api.publicState()')[1] or {}).get('chart'), 20, 0.3)
    ck('공개곡 — 차트 파일이 채보만 있는 형식이어도 읽음', plain,
       pg4.evaluate('RHYTHM_APP.api.publicState()'))
    pg4.evaluate("""async (arg) => {
      const buf = await (await fetch(arg.mp3)).arrayBuffer();
      const blob = new Blob([buf], {type: 'audio/mpeg'});
      const cvb = await (await fetch('img/ep1.jpg')).blob();
      const cover = await new Promise(r => { const fr = new FileReader(); fr.onload = () => r(String(fr.result)); fr.readAsDataURL(cvb); });
      await RHYTHM_STORE.saveAudio({ id: 'u_pubtest', name: '공개 시험곡.mp3', mime: 'audio/mpeg', blob: blob,
        duration: 9.0, bpm: 120, phase: 0, title: '공개 시험곡', artist: '시험', album: '',
        cover: cover, coverSource: 'user', coverLocked: true, addedAt: Date.now() - 5000 });
      await RHYTHM_STORE.saveChart('u_pubtest', 'SONG', arg.chart);
      return true;
    }""", {'mp3': '../_tests/_tmp/pub_t.mp3', 'chart': chart})
    pg4.reload(wait_until='load')
    ok4 = wait_for(lambda: pg4.evaluate('RHYTHM_APP.api.songs().length') == 16, 15, 0.25)
    ck('공개 등록 — 기기의 내 음악이 목록에 함께 있음', ok4,
       pg4.evaluate('RHYTHM_APP.api.songs().map(function(s){return s.id;})'))
    meta = pg4.evaluate("RHYTHM_APP.api.publicBuild('u_pubtest')")
    ck('공개 등록 파일 — 이름·형식·버전', str(meta['name']).startswith('공개곡_') and meta['format'] == 'hanpan-rhythm-public-song'
       and meta['version'] == 1 and meta['id'] == 'pub-pubtest', meta)
    ck('공개 등록 파일 — 곡 정보(제목·가수·BPM·LV)', meta['song']['title'] == '공개 시험곡'
       and meta['song']['level'] == 17 and meta['song']['bpm'] == 120, meta['song'])
    js = pg4.evaluate("RHYTHM_APP.api.publicBuildJson('u_pubtest')")
    obj = json.loads(js)
    ck('공개 등록 파일 — MP3 base64 왕복 일치', base64.b64decode(obj['audio']['base64']) == mp3_bytes,
       (len(obj['audio']['base64']), len(mp3_bytes)))
    ck('공개 등록 파일 — 음원 MIME', obj['audio']['mime'] == 'audio/mpeg', obj['audio']['mime'])
    ck('공개 등록 파일 — 표지 base64 왕복 일치', base64.b64decode(obj['cover']['base64']) == art,
       (obj['cover']['mime'], len(obj['cover']['base64']), len(art)))
    ck('공개 등록 파일 — 채보 노트·LV 그대로', len(obj['chart']['notes']) == len(notes) and obj['chart']['level'] == 17,
       (len(obj['chart']['notes']), obj['chart']['level']))
    ck('공개 등록 파일 — 크기 보고가 실제 JSON 바이트와 일치', meta['size'] == len(js.encode('utf-8')),
       (meta['size'], len(js.encode('utf-8'))))
    ck('공개 등록 파일 — 20MB 미만이면 경고 없음', meta['tooBig'] is False, meta['size'])

    # 만든 파일의 채보를 그대로 저장소에 올린 상황 — 다른 사용자 화면에서 읽히는지
    with open(os.path.join(tmp, 'pub_from_bundle.json'), 'w', encoding='utf-8') as f:
        json.dump(obj['chart'], f, ensure_ascii=False)
    pg5, errs5 = new_page(br, public=[{'id': 'pub-frombundle', 'title': '묶음에서 올린 곡', 'artist': '시험',
                                      'bpm': 120, 'level': 17, 'duration': 9.0,
                                      'audio': '../_tests/_tmp/pub_t.mp3', 'cover': '',
                                      'chart': '../_tests/_tmp/pub_from_bundle.json', 'addedAt': '2026-12-14'}])
    pg5.goto(BASE + '/rhythm/', wait_until='load')
    okb = wait_for(lambda: bool(pg5.evaluate('RHYTHM_APP.api.publicState()') and
                                pg5.evaluate('RHYTHM_APP.api.publicState()')[0]['notes'] > 3), 25, 0.3)
    ck('공개 등록 파일 — 번들의 채보가 그대로 다른 화면에서 플레이됨', okb,
       pg5.evaluate('RHYTHM_APP.api.publicState()'))
    ck('공개 등록 파일 — 올린 쪽 오류 없음', len([e for e in errs5 if 'PAGEERROR' in e]) == 0, errs5[:2])
    pg5.context.close()

    # 20MB 초과 — 경고만 하고 그래도 만든다
    pg4.evaluate("""async () => {
      await RHYTHM_STORE.saveAudio({ id: 'u_big', name: '큰 파일.mp3', mime: 'audio/mpeg',
        blob: new Blob([new Uint8Array(21 * 1024 * 1024)], {type: 'audio/mpeg'}),
        duration: 20, bpm: 120, phase: 0, title: '큰 파일', artist: '시험', addedAt: Date.now() - 1000 });
      await RHYTHM_STORE.saveChart('u_big', 'SONG',
        { bpm: 120, duration: 20, level: 10, notes: [{t: 1, lane: 1, w: 2, type: 'tap'}] });
      return true;
    }""")
    pg4.reload(wait_until='load')
    wait_for(lambda: pg4.evaluate('RHYTHM_APP.api.songs().length') == 17, 15, 0.25)
    bigb = pg4.evaluate("RHYTHM_APP.api.publicBuild('u_big')")
    ck('공개 등록 — 20MB 를 넘으면 경고(tooBig) 표시하고 그래도 만든다',
       bigb['tooBig'] is True and bigb['size'] > 20 * 1024 * 1024, {k: bigb[k] for k in ('size', 'tooBig')})

    # 공개 취소 파일
    rt = pg4.evaluate("RHYTHM_APP.api.publicRetract('u_pubtest')")
    ck('공개 취소 파일 — 형식·버전·id', rt == {'format': 'hanpan-rhythm-public-song-retract', 'version': 1,
                                                'id': 'pub-pubtest'}, rt)

    # ── 7) 관리자 화면 — 공개 등록/공개됨 · 공개곡 목록(읽기 전용) ──
    ck('공개 등록 버튼 — 관리자가 아니면 화면에 없음',
       pg4.evaluate("() => document.querySelectorAll('[data-act=\"mine-pub\"]').length") == 0)
    pg4.click('#btnAdmin')
    time.sleep(0.6)
    pg4.fill('#adNick', '석호')
    pg4.fill('#adPw', ADMIN_PW)
    pg4.click('#btnAdminLogin')
    time.sleep(1.0)
    pg4.click('#adminTabs .tab[data-tab="mine"]')
    time.sleep(0.5)
    ck('내 음악 — 🌐 공개 등록 버튼(관리자)',
       pg4.evaluate("() => document.querySelectorAll('[data-act=\"mine-pub\"][data-s=\"u_big\"]').length") == 1)
    ck('내 음악 — 이미 공개된 곡은 🌐 공개됨 + 공개 취소 파일',
       '공개됨' in pg4.inner_text('#panelMine') and
       pg4.evaluate("() => document.querySelectorAll('[data-act=\"mine-retract\"][data-s=\"u_pubtest\"]').length") == 1)
    ck('내 음악 — 공개곡 목록을 읽기 전용으로 보여 줌',
       pg4.evaluate("() => { const b = document.getElementById('pubList'); return !!b && b.textContent.indexOf('공개 시험곡') >= 0; }"))
    ck('채보 관리 — 공개곡은 에디터·자동 생성 버튼이 없음(읽기 전용)',
       pg4.evaluate("() => { const c = document.querySelector('#panelCharts .card2[data-pub=\"1\"]'); return !!c && c.querySelectorAll('button[data-act=\"edit\"],button[data-act=\"auto\"]').length === 0; }"))
    pg4.screenshot(path=os.path.join(SHOTS, '90c-관리자-내음악-공개등록.png'))

    pg4.click('#panelMine button[data-act="mine-pub"][data-s="u_big"]')
    okm = wait_for(lambda: pg4.is_visible('#modal') and '아르미' in pg4.inner_text('#modalCard'), 12, 0.3)
    ck('공개 등록 — 파일을 만든 뒤 아르미에게 보내라는 안내', okm,
       pg4.inner_text('#modalCard')[:160] if pg4.is_visible('#modal') else '')
    if okm:
        ck('공개 등록 — 20MB 경고 문구가 안내에 보임', '20MB' in pg4.inner_text('#modalCard'), pg4.inner_text('#modalCard')[:200])
        ck('공개 등록 — 파일 다시 받기 버튼', pg4.is_visible('#pubAgain'))
        pg4.screenshot(path=os.path.join(SHOTS, '90d-공개등록-안내.png'))
        pg4.click('#modalClose')
        time.sleep(0.3)
    ck('공개 등록 — 진행 중 스크립트 오류 없음', len([e for e in errs4 if 'PAGEERROR' in e]) == 0,
       [e for e in errs4 if 'PAGEERROR' in e][:3])
    pg4.context.close()

    # ── 8) 라이브 저장소의 public-songs.json — 실제 파일이 규격에 맞고 카드로 뜨는가 ──
    real_path = os.path.join(GH, 'rhythm', 'public-songs.json')
    real = json.load(open(real_path, encoding='utf-8'))
    ck('저장소 public-songs.json — 형식·버전', real.get('format') == 'hanpan-rhythm-public-songs'
       and real.get('version') == 1 and isinstance(real.get('songs'), list), list(real)[:4])
    pg6, errs6 = new_page(br, public='real')
    pg6.goto(BASE + '/rhythm/', wait_until='load')
    n6 = 13 + len(real['songs'])
    ok6 = wait_for(lambda: pg6.evaluate('RHYTHM_APP.api.songs().length') == n6, 20, 0.25)
    ck('라이브 공개곡 목록 — 실제 파일대로 곡 목록에 붙음(%d곡)' % n6, ok6,
       pg6.evaluate('RHYTHM_APP.api.publicState()'))
    if real['songs']:
        okc = wait_for(lambda: all(r['chart'] for r in pg6.evaluate('RHYTHM_APP.api.publicState()')), 30, 0.3)
        ck('라이브 공개곡 — 채보·음원이 실제로 열림', okc, pg6.evaluate('RHYTHM_APP.api.publicState()'))
        pg6.click('#btnPlay')
        time.sleep(0.6)
        ck('라이브 공개곡 — 곡 카드에 🌐 공개 배지',
           pg6.evaluate("() => document.querySelectorAll('.srcc.pub').length") == len(real['songs']))
        pg6.evaluate("RHYTHM_APP.api.select('%s')" % real['songs'][0]['id'])
        time.sleep(0.4)
        pg6.screenshot(path=os.path.join(SHOTS, '90e-라이브-공개곡-곡선택.png'))
    ck('라이브 공개곡 — 오류 없음', len([e for e in errs6 if 'PAGEERROR' in e]) == 0, errs6[:2])
    pg6.context.close()


# ═══════════════════════════════════════════════════════════════════════════
#  곡 기록의 플레이어 닉네임 — 포털 닉네임을 기록·표시에 함께
# ═══════════════════════════════════════════════════════════════════════════
PROFILE_JS = "(p) => localStorage.setItem('gamezone.profile.v1', JSON.stringify(p))"


def run_nick(br):
    print('\n[E2E] 곡 기록 — 플레이어 닉네임(포털) 표시', flush=True)
    pg, errs = new_page(br, 892, 412, mobile=True)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.2)
    ck('닉네임 — 포털 로그인이 없으면 게스트', pg.evaluate('RHYTHM_APP.api.playerNick()') == '게스트',
       pg.evaluate('RHYTHM_APP.api.playerNick()'))
    ck('닉네임 — 기록이 없을 때 곡 기록 줄은 기록 없음',
       '기록 없음' in pg.inner_text('#songRecs') and
       pg.evaluate("() => document.querySelectorAll('#songRecs .rn').length") == 0,
       pg.inner_text('#songRecs'))

    # 포털 프로필(닉네임)을심어 두고 다시 연다 — 옛 기록에는 nick 이 없다(예전 기록)
    pg.evaluate(PROFILE_JS, {'uid': 'u_test_1', 'nick': '리듬왕'})
    pg.evaluate("(o) => localStorage.setItem('rhythm.best.v1', JSON.stringify(o))",
                {'ep1': {'score': 797122, 'acc': 0.845, 'rank': 'C', 'combo': 312,
                         'counts': {'perfect': 0, 'great': 0, 'good': 0, 'bad': 0, 'miss': 0},
                         'date': int(time.time() * 1000) - 86400000}})
    pg.reload(wait_until='load')
    time.sleep(1.5)
    ck('닉네임 — 포털 닉네임을 읽어 옴', pg.evaluate('RHYTHM_APP.api.playerNick()') == '리듬왕',
       pg.evaluate('RHYTHM_APP.api.playerNick()'))
    pg.click('#btnPlay')
    time.sleep(0.8)
    pg.evaluate("RHYTHM_APP.api.select('ep1')")
    time.sleep(0.5)
    rec = pg.evaluate("""() => { const r = document.querySelector('#songRecs .rec');
      const n = r && r.querySelector('.rn');
      return { txt: r ? r.innerText.replace(/\\n/g, ' ') : '', nick: n ? n.textContent : '',
               rank: r && r.querySelector('.rr') ? r.querySelector('.rr').textContent : '',
               score: r && r.querySelector('.rs') ? r.querySelector('.rs').textContent : '',
               acc: r && r.querySelector('.ra') ? r.querySelector('.ra').textContent : '' }; }""")
    ck('곡 기록 줄 — 옛 기록(nick 없음)은 지금 닉네임으로 보임', rec['nick'] == '리듬왕', rec)
    ck('곡 기록 줄 — 닉네임·등급·점수·정확도 함께',
       rec['rank'] == 'C' and rec['score'].replace(',', '') == '797122' and rec['acc'] == '84.5%', rec)
    hero = pg.evaluate("() => { const e = document.querySelector('.sh-best'); return e ? e.innerText.replace(/\\n/g,' ') : ''; }")
    ck('좌하 곡 카드 최고 기록에도 닉네임', '리듬왕' in hero and '797,122' in hero, hero)
    pg.screenshot(path=os.path.join(SHOTS, '91-곡기록-닉네임.png'))

    # 좁은 화면 — 닉네임은 말줄임, 줄이 넘치지 않음
    pg.set_viewport_size({'width': 640, 'height': 320})
    time.sleep(0.6)
    pg.evaluate(PROFILE_JS, {'uid': 'u_test_1', 'nick': 'WWWWWWWWWWWW'})
    pg.reload(wait_until='load')
    time.sleep(1.4)
    pg.click('#btnPlay')
    time.sleep(0.7)
    pg.evaluate("RHYTHM_APP.api.select('ep1')")
    time.sleep(0.4)
    nar = pg.evaluate("""() => { const r = document.querySelector('#songRecs .rec'); const n = r.querySelector('.rn');
      const e = document.querySelector('.sh-best'); const sn = e ? e.querySelector('.sb-nick') : null;
      return { rowW: r.clientWidth, rowS: r.scrollWidth, nW: n.clientWidth, nS: n.scrollWidth,
               sbW: sn ? sn.clientWidth : 0, sbS: sn ? sn.scrollWidth : 0, nick: n.textContent }; }""")
    ck('좁은 화면 — 닉네임이 말줄임(…)으로 잘리지 않게', nar['nS'] > nar['nW'] and nar['nick'] == 'WWWWWWWWWWWW', nar)
    ck('좁은 화면 — 곡 기록 줄이 화면 밖으로 넘치지 않음', nar['rowS'] <= nar['rowW'] + 1, nar)
    if nar['sbS']:
        ck('좁은 화면 — 최고 기록 닉네임도 말줄임', nar['sbS'] >= nar['sbW'], nar)
    pg.screenshot(path=os.path.join(SHOTS, '91b-곡기록-닉네임-말줄임.png'))

    # 포털에서 닉네임을 바꾸면(gz-nick) 기록 표시도 바로 바뀐다
    pg.evaluate("() => window.dispatchEvent(new CustomEvent('gz-nick', {detail: {uid: 'u_test_1', nick: '새닉네임'}}))")
    time.sleep(0.4)
    now_nick = pg.evaluate("() => { const n = document.querySelector('#songRecs .rn'); return n ? n.textContent : ''; }")
    ck('닉네임 — 포털에서 바꾸면 곡 기록에 바로 반영', now_nick == '새닉네임', now_nick)

    # 실제 플레이 → 기록 저장 시 나의 닉네임이 함께 남는다
    tiny = {'bpm': 120, 'duration': 3.6, 'phase': 0,
            'notes': [{'t': 1.0, 'lane': 2, 'w': 2, 'type': 'tap'},
                      {'t': 1.8, 'lane': 6, 'w': 2, 'type': 'tap'},
                      {'t': 2.6, 'lane': 9, 'w': 2, 'type': 'tap'}]}
    pg.evaluate("""(c) => RHYTHM_APP.api.start('ep2', {chart: c, autoplay: true})""", tiny)
    okr = wait_for(lambda: pg.is_visible('#scr-result'), 25)
    ck('닉네임 — 자동 연주로 결과 화면까지', okr, pg.evaluate('RHYTHM_APP.api.state()'))
    saved = pg.evaluate("""() => { const b = RHYTHM_APP.best['ep2'] || {};
      let ls = null; try { ls = JSON.parse(localStorage.getItem('rhythm.best.v1') || '{}')['ep2'] || null; } catch(e) {}
      return { app: b.nick || '', ls: ls ? ls.nick || '' : '', score: b.score || 0 }; }""")
    ck('닉네임 — 새 기록에 그때의 닉네임을 같이 저장', saved['app'] == '새닉네임' and saved['ls'] == '새닉네임' and saved['score'] > 0, saved)
    pg.click('#btnToSongs')
    time.sleep(0.5)
    pg.evaluate("RHYTHM_APP.api.select('ep2')")
    time.sleep(0.4)
    rec2 = pg.evaluate("() => { const n = document.querySelector('#songRecs .rn'); return n ? n.textContent : ''; }")
    ck('닉네임 — 저장된 기록의 닉네임이 곡 기록에 보임', rec2 == '새닉네임', rec2)
    ck('닉네임 — 곡 카드 최고 기록에도 그 닉네임',
       '새닉네임' in pg.evaluate("() => { const e = document.querySelector('.sh-best'); return e ? e.innerText.replace(/\\n/g,' ') : ''; }"))
    pg.evaluate("RHYTHM_APP.api.select('ep1')")
    time.sleep(0.4)
    pg.screenshot(path=os.path.join(SHOTS, '91c-곡기록-닉네임-저장.png'))
    ck('닉네임 — 검사 중 스크립트 오류 없음', len([e for e in errs if 'PAGEERROR' in e]) == 0,
       [e for e in errs if 'PAGEERROR' in e][:3])
    pg.context.close()


def run_thumb(br):
    """홈에서 고르는 화면 모드 — 🖥️ 가로모드 / 👍 엄지 세로모드.
    · 홈에서 고르고 localStorage 에 저장, 다시 열어도 그 모드
    · 기기를 돌려도(orientationchange·resize) 모드가 저절로 바뀌지 않는다
    · 엄지 세로모드 — 90도 회전 없이 실제 세로 화면(393×851), 홈·곡 선택·플레이·에디터·결과가 세로에 맞게
    · 판정선 아래 터치 패드·12레인 역투영 정확, 결과는 세로 1단(위아래) 풀사이즈
    """
    print('\n[화면] 엄지 세로모드 — 홈 선택·고정·세로 플레이·세로 결과', flush=True)
    pg, errs = new_page(br, 393, 851, mobile=True)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.3)

    MEAS = r"""() => {
      var loc = function (el) { if (!el) return null; var r = el.getBoundingClientRect();
        return { t:+r.top.toFixed(1), b:+r.bottom.toFixed(1), l:+r.left.toFixed(1), r:+r.right.toFixed(1), w:+r.width.toFixed(1), h:+r.height.toFixed(1) }; };
      var app = document.getElementById('app');
      var ar = app.getBoundingClientRect();
      var wrap = document.querySelector('#scr-home .wrap');
      var strip = document.getElementById('songStrip');
      return {
        L: RHYTHM_LAND.state(), mode: RHYTHM_APP.api.mode(), screen: RHYTHM_APP.screen,
        vw: innerWidth, vh: innerHeight,
        app: { l:+ar.left.toFixed(1), t:+ar.top.toFixed(1), w:+ar.width.toFixed(1), h:+ar.height.toFixed(1),
               tf: getComputedStyle(app).transform, cw: getComputedStyle(app).getPropertyValue('--cw').trim(),
               ch: getComputedStyle(app).getPropertyValue('--ch').trim() },
        home: { hero: loc(document.querySelector('#scr-home .hero')), actions: loc(document.querySelector('#scr-home .home-actions')),
                modeSel: loc(document.getElementById('modeSel')), play: loc(document.getElementById('btnPlay')),
                layout: { playTop: document.getElementById('btnPlay').offsetTop,
                          modeTop: document.getElementById('modeSel').offsetTop,
                          modeW: document.getElementById('modeSel').offsetWidth,
                          actW: document.querySelector('#scr-home .home-actions').offsetWidth,
                          btns: document.querySelectorAll('.home-actions > .btn').length },
                scroll: wrap ? [wrap.scrollHeight, wrap.clientHeight] : [0, 0] },
        songs: { start: loc(document.getElementById('btnStart')), colL: loc(document.querySelector('#scr-songs .colL')),
                 colR: loc(document.querySelector('#scr-songs .colR')), strip: loc(strip), cards: document.querySelectorAll('.scard').length,
                 help: loc(document.getElementById('songHelp')), body: loc(document.querySelector('#scr-songs .body')),
                 scroll: strip ? [strip.scrollWidth, strip.clientWidth] : [0, 0] },
        play: { cv: loc(document.getElementById('playCv')), geom: RHYTHM_APP.renderer.geom() },
        ed: { cv: loc(document.getElementById('edCv')), bar: loc(document.querySelector('.ed-bar')),
              top: loc(document.querySelector('.ed-top')) }
      };
    }"""

    def overflow():
        return pg.evaluate(r"""() => {
          var W = innerWidth, bad = [];
          document.querySelectorAll('#app *').forEach(function (el) {
            var r = el.getBoundingClientRect();
            if (r.width > 0 && (r.right > W + 1.5 || r.left < -1.5)) {
              var st = getComputedStyle(el);
              if (st.position === 'fixed' || st.display === 'none') return;
              for (var p = el.parentElement; p; p = p.parentElement) {
                var ox = getComputedStyle(p).overflowX;
                if (ox === 'auto' || ox === 'scroll') return;
              }
              bad.push((el.id || el.className || el.tagName) + ':' + Math.round(r.right));
            }
          });
          return bad.slice(0, 8);
        }""")

    # ── 1) 기본은 가로모드, 홈에 모드 단추 두 개 ─────────────────────
    d = pg.evaluate(MEAS)
    ck('기본 모드 = 🖥️ 가로모드 — 세로로 들면 90도 회전', d['mode'] == 'land' and d['L']['rotated'] is True
       and d['L']['W'] == 851 and d['L']['H'] == 393, d['L'])
    ck('홈에 화면 모드 단추 두 개(가로/엄지 세로)', pg.is_visible('#modeLand') and pg.is_visible('#modeThumb'))
    ck('지금 모드(가로)에 선택 표시', pg.evaluate("() => document.getElementById('modeLand').classList.contains('on')")
       and not pg.evaluate("() => document.getElementById('modeThumb').classList.contains('on')"))
    ck('홈 2×2 버튼 균형 유지 — 플레이 아래 모드 줄(가로 폭 꽉), 나머지 4단추 그대로',
       d['home']['layout']['playTop'] < d['home']['layout']['modeTop']
       and abs(d['home']['layout']['modeW'] - d['home']['layout']['actW']) <= 1
       and d['home']['layout']['btns'] == 5, d['home']['layout'])

    # ── 2) 👍 엄지 세로모드로 바꾸기 ─────────────────────────────
    pg.click('#modeThumb')
    time.sleep(1.0)
    d = pg.evaluate(MEAS)
    ck('👍 엄지 세로모드 — 90도 회전을 끄고 실제 세로 화면(393×851)',
       d['mode'] == 'thumb' and d['L']['rotated'] is False and d['L']['W'] == 393 and d['L']['H'] == 851, d['L'])
    ck('#app 이 세로 화면 그대로 — 393×851, 회전 transform 없음',
       abs(d['app']['w'] - 393) <= 1 and abs(d['app']['h'] - 851) <= 1 and d['app']['tf'] in ('none', ''), d['app'])
    ck('선택한 모드를 localStorage 에 저장', pg.evaluate("() => localStorage.getItem('rhythm.screenmode.v1')") == 'thumb',
       pg.evaluate("() => localStorage.getItem('rhythm.screenmode.v1')"))
    ck('버튼에 지금 모드 표시(엄지 켜짐·가로 꺼짐)',
       pg.evaluate("() => document.getElementById('modeThumb').classList.contains('on')")
       and not pg.evaluate("() => document.getElementById('modeLand').classList.contains('on')"))
    ck('홈 — 히어로 위·버튼 아래(세로 한 단, 스크롤 없이)',
       d['home']['layout']['playTop'] > 0 and d['home']['hero']['b'] <= d['home']['actions']['t'] + 2
       and d['home']['scroll'][0] <= d['home']['scroll'][1] + 1, d['home'])
    pg.screenshot(path=os.path.join(SHOTS, '71-세로모드-홈.png'))

    # 다시 열어도 그 모드
    pg.reload(wait_until='load')
    time.sleep(1.4)
    d = pg.evaluate(MEAS)
    ck('다시 열어도 👍 엄지 세로모드 유지(저장된 모드)',
       d['mode'] == 'thumb' and d['L']['rotated'] is False and d['L']['W'] == 393, d['L'])

    # ── 3) 기기를 돌려도 모드가 저절로 바뀌지 않는다 ──────────────
    pg.set_viewport_size({'width': 851, 'height': 393})
    time.sleep(0.9)
    d = pg.evaluate(MEAS)
    ck('기기를 눕혀도 모드가 저절로 바뀌지 않음(93→가로 전환 없음)',
       d['mode'] == 'thumb' and d['L']['rotated'] is False, d['L'])
    ck('가로로 넓은 화면에서도 세로 프레임(세로>가로)을 화면 안 가운데 둠',
       d['app']['h'] > d['app']['w'] and d['app']['w'] <= 851 and d['app']['h'] <= 393 + 1
       and abs((d['app']['l'] + d['app']['w'] / 2) - 851 / 2) <= 2, d['app'])
    pg.screenshot(path=os.path.join(SHOTS, '72-세로모드-눕혀도-유지.png'))
    pg.evaluate("() => window.dispatchEvent(new Event('orientationchange'))")
    time.sleep(0.6)
    ck('orientationchange·resize 가 와도 세로모드 그대로',
       pg.evaluate('RHYTHM_APP.api.mode()') == 'thumb'
       and pg.evaluate('RHYTHM_APP.api.landscape()')['rotated'] is False)
    pg.set_viewport_size({'width': 393, 'height': 851})
    time.sleep(0.9)
    d = pg.evaluate(MEAS)
    ck('다시 세로로 세워도 세로 화면 그대로(393×851)',
       d['mode'] == 'thumb' and abs(d['app']['w'] - 393) <= 1 and abs(d['app']['h'] - 851) <= 1, d['app'])

    # ── 4) 곡 선택 — 세로 1단 ───────────────────────────────────
    pg.click('#btnPlay')
    time.sleep(0.9)
    d = pg.evaluate(MEAS)
    ck('곡 선택 — START ▶ 가 화면 안(잘림 없음)',
       d['songs']['start']['t'] >= 0 and d['songs']['start']['b'] <= 851 - 4, d['songs']['start'])
    ck('곡 선택 — 곡 카드 13장, 가로 넘김 줄이 화면 안',
       d['songs']['cards'] == 13 and d['songs']['strip']['w'] > 0, {'cards': d['songs']['cards'], 'strip': d['songs']['strip']})
    ck('곡 선택 — 세로 1단(곡 목록 위 / 설정·기록·도움말 아래)',
       d['songs']['colL']['b'] <= d['songs']['colR']['t'] + 1
       and d['songs']['colR']['l'] <= d['songs']['colL']['l'] + 1, {'L': d['songs']['colL'], 'R': d['songs']['colR']})
    ck('곡 선택 — 도움말 카드가 아래 영역에 있고 화면 밖으로 안 넘침',
       d['songs']['help'] is not None and d['songs']['help']['t'] >= d['songs']['colR']['t'] - 1
       and d['songs']['help']['l'] >= -0.5, d['songs']['help'])
    ov = overflow()
    ck('곡 선택 — 가로 넘침 없음', len(ov) == 0, ov)
    pg.screenshot(path=os.path.join(SHOTS, '73-세로모드-곡선택.png'))

    # ── 5) 플레이 — 세로 트랙·엄지 패드·역투영 ───────────────────
    pg.evaluate("RHYTHM_APP.api.select('ep1')")
    pg.evaluate("RHYTHM_APP.api.start('ep1')")
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 10)
    time.sleep(1.8)
    d = pg.evaluate(MEAS)
    g = d['play']['geom']
    ck('세로모드 플레이 시작', ok and d['play']['cv']['w'] > 0)
    # 2026-12-23 — 왼쪽 아래 관전 알약과 하단 안내 문구가 겹치지 않게 안내를 알약 위로 올렸다
    ovl = pg.evaluate("""() => {
      const p = document.getElementById('watchPill'); p.classList.remove('hidden');
      p.textContent = '📡 관전 코드 TGZ3 · 👀 0명';
      const a = p.getBoundingClientRect(), b = document.getElementById('playHint').getBoundingClientRect();
      const over = !(a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top);
      const r = { over: over, pill: [Math.round(a.left), Math.round(a.top), Math.round(a.right), Math.round(a.bottom)],
                  hint: [Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)] };
      p.classList.add('hidden'); p.textContent = ''; return r;
    }""")
    ck('엄지 세로 — 왼쪽 아래 관전 알약과 하단 안내 문구가 겹치지 않는다', ovl['over'] is False and ovl['hint'][1] < ovl['pill'][1], ovl)
    ck('플레이 캔버스가 세로 화면(393×851)',
       abs(d['play']['cv']['w'] - 393) <= 1 and abs(d['play']['cv']['h'] - 851) <= 1, d['play']['cv'])
    ck('세로 판정선이 화면 위 76~84%%(엄지가 닿는 높이)', 0.76 <= g['hitRatio'] <= 0.84, g)
    ck('판정선 아래 엄지 터치 패드 120px 이상', g['yB'] - g['yN'] >= 120, {'pad': round(g['yB'] - g['yN'], 1), 'yN': g['yN']})
    ck('세로 — 트랙 바닥 폭이 화면의 92~100%%',
       0.92 <= (g['halfB'] * 2) / g['W'] <= 1.0, round(g['halfB'] * 2 / g['W'], 3))
    # 2026-12-23 — 엄지 세로 판정선(게임존) 폭을 화면 좌우 끝까지(97%)·판정 바 슬림(0.036H)
    ck('엄지 세로 — 판정선 트랙 폭이 화면의 96~98.5%(양옆 1~2% 여백만, 꽉 참)',
       0.96 <= g['barW'] / g['W'] <= 0.985,
       {'barW': round(g['barW'], 1), 'W': g['W'], 'pct': round(g['barW'] / g['W'], 3)})
    ck('엄지 세로 — 판정선 폭 = 12레인 폭 합 = 노트 2칸의 6배(새 폭에 레인·노트 일치)',
       abs(g['laneW'] - g['barW'] / 12) < 0.01 and abs(2 * g['laneW'] - g['barW'] / 6) < 0.02,
       {'laneW': round(g['laneW'], 2), 'barW': round(g['barW'], 1)})
    old_ph = min(84.0, max(30.0, g['H'] * 0.078))
    ck('엄지 세로 — 판정 바 높이 슬림(기존 0.078H → 0.036H, 40~55%)',
       0.030 <= g['barH'] / g['H'] <= 0.042 and 0.40 <= g['barH'] / old_ph <= 0.55,
       {'barH': round(g['barH'], 2), 'old': round(old_ph, 2), 'ratio': round(g['barH'] / old_ph, 3), 'H': g['H']})
    ck('엄지 세로 — 판정 바 가운데 = 판정선(yN) (판정 싱크 그대로)',
       abs((g['barTop'] + g['barBottom']) / 2 - g['yN']) < 0.6,
       {'mid': round((g['barTop'] + g['barBottom']) / 2, 2), 'yN': round(g['yN'], 2)})
    rows = pg.evaluate(r"""() => {
      var R = RHYTHM_APP.renderer, g = R.geom(), out = {};
      [g.yN, (g.yN + g.yB) / 2, g.yB - 6].forEach(function (y) {
        var good = 0;
        for (var l = 0; l < 12; l++) if (R.laneAt(R.laneX(l, y), y) === l) good++;
        out[Math.round(y)] = good;
      });
      return { rows: out, laneW: g.laneW, yN: g.yN, yB: g.yB };
    }""")
    ck('세로 — 판정선·패드 어느 높이든 12레인 역투영 정확',
       all(v == 12 for v in rows['rows'].values()), rows)
    st = pg.evaluate('RHYTHM_APP.api.state()')
    ck('세로 — 노트·시간 진행(실제 플레이)', st['notes'] > 500 and st['time'] > 0.5, {k: st[k] for k in ('notes', 'time')})
    pg.screenshot(path=os.path.join(SHOTS, '74-세로모드-플레이.png'))
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)

    # 세로모드 — 판정선 아래 패드를 눌러도 그 레인 노트가 맞는다
    tiny = {'bpm': 120, 'duration': 6.0, 'phase': 0,
            'notes': [{'t': 1.2, 'lane': 4, 'w': 2, 'type': 'tap'},
                      {'t': 2.4, 'lane': 9, 'w': 2, 'type': 'tap'}]}
    pg.evaluate("""(c) => RHYTHM_APP.api.start('ep1','EASY',{chart:c, preview:true, autoplay:false})""", tiny)
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 10)
    scr = pg.evaluate(r"""() => {
      var R = RHYTHM_APP.renderer, g = R.geom();
      var lx = R.laneX(5, g.yB - 60), ly = g.yB - 60;      /* 노트(4~6레인) 안쪽, 판정선 아래 패드 */
      var p = RHYTHM_APP.api.toScreen(lx, ly);
      return { lx: lx, ly: ly, sx: p.x, sy: p.y };
    }""")
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['time'] >= 1.14, 6, 0.01)
    pg.touchscreen.tap(scr['sx'], scr['sy'])
    time.sleep(0.4)
    stt = pg.evaluate('RHYTHM_APP.api.state()')
    hits = stt['counts']['perfect'] + stt['counts']['great'] + stt['counts']['good']
    ck('세로모드 — 판정선 아래 패드를 눌러도 그 레인 노트 판정', hits >= 1, {'counts': stt['counts'], 'touch': scr})
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.4)

    # ── 6) 결과 — 세로 1단(위아래) 풀사이즈 ─────────────────────
    RM = r"""() => {
      var loc = function (el) { if (!el) return null; var r = el.getBoundingClientRect();
        return { t:+r.top.toFixed(1), b:+r.bottom.toFixed(1), l:+r.left.toFixed(1), r:+r.right.toFixed(1), w:+r.width.toFixed(1), h:+r.height.toFixed(1) }; };
      var q = function (s) { return document.querySelector(s); };
      var br3 = document.getElementById('btnToSongs').getBoundingClientRect();
      var hit = document.elementFromPoint(br3.left + br3.width / 2, br3.top + br3.height / 2);
      return {
        W: RHYTHM_LAND.state().W, H: RHYTHM_LAND.state().H, screen: RHYTHM_APP.screen,
        shown: !document.getElementById('scr-result').classList.contains('hidden'),
        grade: document.getElementById('scr-result').getAttribute('data-grade'),
        panels: [loc(q('.res-left')), loc(q('.res-right'))],
        leftScroll: [q('.res-left').scrollHeight, q('.res-left').clientHeight],
        rightScroll: [q('.res-right').scrollHeight, q('.res-right').clientHeight],
        jacket: loc(document.getElementById('resJacket')), song: loc(document.getElementById('resSong')),
        rankBox: loc(q('.res-rankbox')), rank: loc(document.getElementById('resRank')),
        score: loc(document.getElementById('resScore')), acc: loc(q('.res-accwrap')), badges: loc(document.getElementById('resBadges')),
        cards: Array.prototype.map.call(document.querySelectorAll('#resCounts .rcard'), loc),
        ratio: loc(document.getElementById('resRatio')), combo: loc(q('.res-combo')), next: loc(q('.cm-next')),
        btns: [loc(document.getElementById('btnRetry')), loc(document.getElementById('btnToSongs'))],
        fx: loc(document.getElementById('resFx')), fxPointer: getComputedStyle(q('.res-stage')).pointerEvents,
        btnHit: hit ? (hit.id || hit.className || hit.tagName) : '',
        texts: { rank: document.getElementById('resRank').innerText.trim(),
                 score: document.getElementById('resScore').innerText.trim(),
                 acc: document.getElementById('resAcc').innerText.trim(),
                 counts: document.getElementById('resCounts').innerText.replace(/\s+/g, ' ') }
      };
    }"""
    DEMO_S = {'rank': 'S+', 'score': 998420, 'maxCombo': 540, 'isNew': True, 'fullCombo': True,
              'counts': {'perfect': 512, 'great': 22, 'good': 4, 'bad': 1, 'miss': 1}}
    DEMO_F = {'rank': 'F', 'score': 0, 'acc': 0, 'maxCombo': 0, 'failed': True,
              'counts': {'perfect': 0, 'great': 0, 'good': 0, 'bad': 0, 'miss': 19}}
    for grade, demo in (('S+', DEMO_S), ('F', DEMO_F)):
        pg.evaluate("(o) => RHYTHM_APP.api.resultDemo(o)", demo)
        time.sleep(0.8)
        m = pg.evaluate(RM)
        W, H = m['W'], m['H']

        def inside(e):
            return e is not None and e['t'] >= -0.6 and e['b'] <= H + 0.6 and e['l'] >= -0.6 and e['r'] <= W + 0.6

        Lf, Rt = m['panels']
        ck('세로 결과 표시·등급 — %s' % grade,
           m['shown'] and m['screen'] == 'result' and m['grade'] == grade and m['texts']['rank'] == grade, m['texts'])
        ck('세로 결과 — 위(곡·등급·점수) / 아래(판정·콤보·버튼) 1단 — %s' % grade,
           Lf['b'] <= Rt['t'] + 1 and Lf['l'] <= 12 and Lf['r'] >= W - 12 and Rt['r'] >= W - 12, {'L': Lf, 'R': Rt})
        ck('세로 결과 — 두 단이 화면을 꽉 채움(폭 %.0f%% · 높이 %.0f%%) — %s' % (
            (Lf['r'] - Lf['l']) / W * 100, (Rt['b'] - Lf['t']) / H * 100, grade),
           (Lf['r'] - Lf['l']) >= W * 0.92 and (Rt['b'] - Lf['t']) >= H * 0.94 and Lf['t'] <= 12 and Rt['b'] >= H - 12,
           {'L': Lf, 'R': Rt})
        ck('세로 결과 — 표지·제목·등급 링·점수·정확도가 화면 안 — %s' % grade,
           all(inside(m[k]) for k in ('jacket', 'song', 'rankBox', 'score', 'acc')),
           {k: m[k] for k in ('jacket', 'song', 'rankBox', 'score', 'acc')})
        ck('세로 결과 — 등급이 초대형·점수 큰 숫자·정확도 %% — %s' % grade,
           m['rank']['h'] >= H * 0.055 and m['texts']['acc'].endswith('%') and m['texts']['score'].replace(',', '').isdigit(),
           {'rank': m['rank'], 'score': m['texts']['score'], 'acc': m['texts']['acc']})
        ck('세로 결과 — 왼편 위아래 순서 겹침 없음 — %s' % grade,
           m['song']['b'] <= m['rankBox']['t'] + 1 and m['rankBox']['b'] <= m['score']['t'] + 1
           and m['score']['b'] <= m['acc']['t'] + 1 and m['acc']['b'] <= m['badges']['t'] + 2,
           {k: m[k] for k in ('song', 'rankBox', 'score', 'acc', 'badges')})
        ck('세로 결과 — 판정 5장 한 줄·겹침 없음·화면 안 — %s' % grade,
           len(m['cards']) == 5 and all(inside(c) for c in m['cards'])
           and all(m['cards'][i]['r'] <= m['cards'][i + 1]['l'] + 0.6 for i in range(4))
           and all(t in m['texts']['counts'] for t in ('PERFECT', 'GREAT', 'GOOD', 'BAD', 'MISS')), m['cards'])
        ck('세로 결과 — 비율 바·MAX COMBO·다음 등급 화면 안·겹침 없음 — %s' % grade,
           inside(m['ratio']) and inside(m['combo']) and m['ratio']['b'] <= m['combo']['t'] + 1
           and m['combo']['b'] <= m['btns'][0]['t'] + 1 and m['next']['b'] <= m['combo']['b'] + 0.6,
           {'ratio': m['ratio'], 'combo': m['combo'], 'next': m['next']})
        ck('세로 결과 — 다시 하기·곡 선택 버튼 화면 안·겹침 없음 — %s' % grade,
           all(inside(b) for b in m['btns']) and m['btns'][0]['r'] <= m['btns'][1]['l'] - 1
           and m['btns'][1]['b'] <= H - 4, m['btns'])
        ck('세로 결과 — 패널 안에서 잘리지 않음(스크롤 없음) — %s' % grade,
           m['leftScroll'][0] <= m['leftScroll'][1] + 1 and m['rightScroll'][0] <= m['rightScroll'][1] + 1, m['leftScroll'] + m['rightScroll'])
        ck('세로 결과 — 빛가루·조명이 버튼 클릭을 가리지 않음 — %s' % grade,
           m['fxPointer'] == 'none' and m['fx']['w'] > 0 and m['btnHit'] == 'btnToSongs', {'fx': m['fx'], 'hit': m['btnHit']})
        ck('세로 결과 — 스크립트 오류 없음 — %s' % grade,
           len([e for e in errs if 'PAGEERROR' in e]) == 0, [e for e in errs if 'PAGEERROR' in e][:2])
        pg.screenshot(path=os.path.join(SHOTS, '75-세로모드-결과-%s.png' % grade.replace('+', 'p')))

    pg.click('#btnToSongs')
    time.sleep(0.4)
    ck('세로 결과 → 곡 선택 버튼 동작', pg.evaluate('RHYTHM_APP.screen') == 'songs', pg.evaluate('RHYTHM_APP.screen'))

    # 실제 플레이가 끝나면 세로 결과로 자동 전환
    pg.evaluate("""(c) => RHYTHM_APP.api.start('ep1', {chart: c, autoplay: true})""",
                {'bpm': 120, 'duration': 3.6, 'phase': 0,
                 'notes': [{'t': 1.0, 'lane': 2, 'w': 2, 'type': 'tap'},
                           {'t': 1.8, 'lane': 6, 'w': 2, 'type': 'tap'},
                           {'t': 2.6, 'lane': 9, 'w': 2, 'type': 'tap'}]})
    shown = wait_for(lambda: pg.is_visible('#scr-result'), 25)
    m = pg.evaluate(RM) if shown else {}
    ck('세로모드 — 실제 플레이가 끝나면 세로 결과 화면으로 자동 전환',
       shown and m.get('panels') and m['panels'][0]['b'] <= m['panels'][1]['t'] + 1,
       {'shown': shown, 'state': pg.evaluate('RHYTHM_APP.api.state()')})
    pg.screenshot(path=os.path.join(SHOTS, '76-세로모드-결과-자동전환.png'))
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.3)

    # ── 7) 에디터·관리자도 세로에서 잘리지 않는다 ────────────────
    pg.evaluate("() => { var s = RHYTHM_APP.songs.filter(function(x){return x.id==='ep1';})[0]; RHYTHM_EDITOR.open(s, 'SONG', s.charts.SONG); }")
    time.sleep(0.9)
    d = pg.evaluate(MEAS)
    ck('에디터 — 세로 화면에 캔버스·도구 막대가 화면 안',
       d['ed']['top']['t'] >= 0 and d['ed']['bar']['b'] <= 852 and d['ed']['cv']['h'] > 200, d['ed'])
    pg.screenshot(path=os.path.join(SHOTS, '77-세로모드-에디터.png'))
    pg.evaluate('RHYTHM_EDITOR.close()')
    time.sleep(0.4)
    pg.evaluate('RHYTHM_APP.api.adminOpen()')
    time.sleep(0.5)
    ad = pg.evaluate(r"""() => { var q=function(s){return document.querySelector(s);};
      var loc=function(e){ if(!e) return null; var r=e.getBoundingClientRect(); return {l:+r.left.toFixed(1),t:+r.top.toFixed(1),r:+r.right.toFixed(1),b:+r.bottom.toFixed(1)}; };
      return { screen: RHYTHM_APP.screen, gate: loc(q('#adminGate')), top: loc(q('#scr-admin .topbar')) }; }""")
    ck('관리자 — 세로 화면에서 인증 카드가 화면 안',
       ad['screen'] == 'admin' and ad['gate'] and ad['gate']['l'] >= -0.5 and ad['gate']['r'] <= 393.5, ad)
    pg.screenshot(path=os.path.join(SHOTS, '78-세로모드-관리자.png'))
    pg.click('#btnAdminBack')
    time.sleep(0.4)

    # ── 8) 가로모드로 되돌리면 다시 90도 회전 ─────────────────
    ck('홈으로 돌아옴', pg.evaluate('RHYTHM_APP.screen') == 'home', pg.evaluate('RHYTHM_APP.screen'))
    pg.click('#modeLand')
    time.sleep(1.0)
    d = pg.evaluate(MEAS)
    ck('🖥️ 가로모드로 되돌리면 세로 기기에서 다시 90도 회전(851×393)',
       d['mode'] == 'land' and d['L']['rotated'] is True and d['L']['W'] == 851 and d['L']['H'] == 393, d['L'])
    ck('가로모드 선택도 저장', pg.evaluate("() => localStorage.getItem('rhythm.screenmode.v1')") == 'land')
    pg.screenshot(path=os.path.join(SHOTS, '79-가로모드-되돌림.png'))
    pg.reload(wait_until='load')
    time.sleep(1.3)
    ck('다시 열어도 🖥️ 가로모드 유지',
       pg.evaluate('RHYTHM_APP.api.mode()') == 'land'
       and pg.evaluate('RHYTHM_APP.api.landscape()')['rotated'] is True)
    pg.context.close()

    # 가로 화면(폰을 눕힘)에서도 세로모드는 세로 프레임으로 고정
    pg2, errs2 = new_page(br, 851, 393, mobile=True)
    pg2.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.1)
    pg2.evaluate("RHYTHM_APP.api.setMode('thumb')")
    time.sleep(0.8)
    st2 = pg2.evaluate('RHYTHM_APP.api.landscape()')
    box2 = pg2.evaluate("() => { var r=document.getElementById('app').getBoundingClientRect(); return {l:r.left,t:r.top,w:r.width,h:r.height}; }")
    ck('가로 화면 + 엄지 세로모드 — 회전 없이 세로 프레임(430×900)을 줄여 가운데',
       st2['mode'] == 'thumb' and st2['rotated'] is False and st2['W'] == 430 and st2['H'] == 900
       and box2['h'] > box2['w'] and box2['h'] <= 394, {'state': st2, 'box': box2})
    pg2.screenshot(path=os.path.join(SHOTS, '80-가로화면-세로모드-프레임.png'))
    pg2.evaluate("RHYTHM_APP.api.setMode('land')")
    time.sleep(0.6)
    ck('가로 화면 + 가로모드 — 회전 없이 그대로 가로(851×393)',
       pg2.evaluate('RHYTHM_APP.api.landscape()')['rotated'] is False
       and pg2.evaluate('RHYTHM_APP.api.landscape()')['W'] == 851)
    pg2.context.close()


def run_touchline(br):
    """판정 바(터치선) — 어두운 바탕 + 빛나는 테두리 + 스킬 연출 (2026-12-15~16).
    · 판정 바 — 가운데(yN)가 판정 기준 그대로(가로 82%·세로 80%), 두께만 대폭 두껍게
    · 2026-12-16: 바 안쪽은 어두운 네이비/블랙, 위·아래 테두리와 12칸 세로 경계선만 빛난다
    · 누른 칸·막 친 칸이 환하게 빛난다(픽셀 밝기 비교)
    · 타격 불꽃 — 판정선 위에서 크게 터진다(밝은 픽셀 수 비교)
    · 스킬 — 콤보 구간에서 컷인·오로라가 뜨고, 배너는 노트 통로(yF 위)를 가리지 않는다
    · 스킬은 점수·판정 규칙을 바꾸지 않는다(scoreSum 그대로)
    """
    print('\n[화면] 판정 바(터치선) 크기·네온 격자 + 스킬 연출', flush=True)
    pg, errs = new_page(br, 892, 412, mobile=True)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.3)
    # 판정 바 픽셀을 재려면 바 위에 노트가 없어야 한다 — 첫 노트를 6초 뒤로 둔 채보로 시작
    pg.evaluate("""() => RHYTHM_APP.api.start('ep1', 'SONG', {
      autoplay: true,
      chart: { notes: [{ t: 6.0, lane: 5, w: 2, type: 'tap' }], bpm: 120, phase: 0, duration: 20, level: 5 }
    })""")
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['time'] > 2.4, 20, 0.2)
    ck('판정 바 검사 — 플레이 시작', ok, pg.evaluate('RHYTHM_APP.api.state()'))

    PX = r"""() => {
      const R = RHYTHM_APP.renderer, cv = document.getElementById('playCv');
      const c2 = cv.getContext('2d'), d = R.dpr;
      const g = R.geom(), b = R.bar();
      const px = (x, y) => { const im = c2.getImageData(Math.round(x * d), Math.round(y * d), 1, 1).data;
        return { r: im[0], g: im[1], b: im[2], a: im[3] }; };
      const lum = p => 0.2126 * p.r + 0.7152 * p.g + 0.0722 * p.b;
      const midY = b.cy;
      const cell = (i) => px(b.x + (i + 0.5) * b.laneW, midY);
      const div = (i) => px(b.x + i * b.laneW, midY);
      const cells = [], divs = [];
      for (let i = 0; i < 12; i++) cells.push(lum(cell(i)));
      for (let i = 1; i < 12; i++) divs.push(lum(div(i)));
      const topL = lum(px(b.x + b.w * 0.5, b.y + 1));
      const botL = lum(px(b.x + b.w * 0.5, b.y + b.h - 1));
      return { g: { barH: g.barH, barTop: g.barTop, barBottom: g.barBottom, yN: g.yN, hitRatio: g.hitRatio,
                    barW: g.barW, W: g.W, H: g.H, yF: g.yF, cutIn: g.cutIn },
               bar: b, dpr: d,
               cellColor: cell(6), cellLum: cells, divLum: divs,
               topLum: topL, botLum: botL,
               bg: px(b.x - 40, midY) };
    }"""
    m = pg.evaluate(PX)
    g = m['g']
    ck('판정 바 두께 — 화면 높이의 7% 이상(얇은 선 아님)',
       g['barH'] >= g['H'] * 0.07, {'barH': round(g['barH'], 1), 'H': g['H']})
    # 2026-12-23 정정 — "가로는 지금이 적당했음": 가로 판정 바 높이는 6d8a586 그대로(0.092H)
    ck('가로 판정 바 높이 — 이전(0.092H, 30~72px) 그대로 유지',
       abs(g['barH'] - min(72.0, max(30.0, g['H'] * 0.092))) < 0.02 and abs(g['barH'] - 37.904) < 0.05,
       {'barH': round(g['barH'], 3), 'expect': round(min(72.0, max(30.0, g['H'] * 0.092)), 3), 'H': g['H']})
    ck('판정 바 가운데 = 판정선(위 82%) — 판정 시각 그대로',
       abs((g['barTop'] + g['barBottom']) / 2 - g['yN']) < 0.6 and 0.80 <= g['hitRatio'] <= 0.84,
       {'mid': round((g['barTop'] + g['barBottom']) / 2, 2), 'yN': round(g['yN'], 2), 'ratio': g['hitRatio']})
    ck('판정 바 폭 = 트랙 폭(화면의 70% 이상)', g['barW'] >= g['W'] * 0.70,
       {'barW': round(g['barW'], 1), 'W': g['W']})
    cc = m['cellColor']
    lum_of = lambda p: 0.2126 * p['r'] + 0.7152 * p['g'] + 0.0722 * p['b']
    # 2026-12-16 — 분홍 네온 띠가 눈에 튄다는 요청으로 바 안쪽을 어둡게 바꿨다
    ck('판정 바 안쪽 — 어두운 네이비/블랙(눈부심 없음, 밝기 70 미만)',
       lum_of(cc) < 70 and max(cc['r'], cc['g'], cc['b']) < 90
       and max(round(x) for x in m['cellLum']) < 70, {'cell': cc, 'cells': [round(x) for x in m['cellLum']]})
    ck('12칸 세로 경계선 — 칸보다 밝게 은은히 빛난다(네온 테두리)',
       all(x > 45 for x in m['divLum'])
       and min(m['divLum'][i] - m['cellLum'][i] for i in range(len(m['divLum']))) > 10,
       {'div': [round(x) for x in m['divLum']], 'cell': round(m['cellLum'][0])})
    ck('위·아래 테두리선 — 바에서 가장 밝게 빛난다', m['topLum'] > 60 and m['botLum'] > 90,
       {'top': round(m['topLum']), 'bottom': round(m['botLum'])})
    ck('판정 바 바깥은 어둡다(띠가 도드라짐)', lum_of(m['bg']) < 30, {'bg': m['bg']})

    # ── 누른 칸 피드백 ──
    PRE = r"""() => {
      const R = RHYTHM_APP.renderer, b = R.bar();
      const cv = document.getElementById('playCv'), c2 = cv.getContext('2d'), d = R.dpr;
      const px = (x, y) => { const im = c2.getImageData(Math.round(x * d), Math.round(y * d), 1, 1).data;
        return 0.2126 * im[0] + 0.7152 * im[1] + 0.0722 * im[2]; };
      return [px(b.x + 2.5 * b.laneW, b.cy), px(b.x + 8.5 * b.laneW, b.cy)];
    }"""
    before = pg.evaluate(PRE)
    pg.evaluate("() => { RHYTHM_APP.P.pressed[777] = { lane: 2 }; }")
    time.sleep(0.35)
    after = pg.evaluate(PRE)
    pg.screenshot(path=os.path.join(SHOTS, '90-판정바-누른칸.png'))
    ck('누른 레인 칸이 환하게 빛난다', after[0] > before[0] + 12,
       {'before': round(before[0]), 'after': round(after[0])})
    ck('누르지 않은 칸은 그대로', abs(after[1] - before[1]) < 25,
       {'before': round(before[1]), 'after': round(after[1])})
    pg.evaluate("() => { delete RHYTHM_APP.P.pressed[777]; }")

    # ── 타격 불꽃 ──
    HIT = r"""() => {
      const R = RHYTHM_APP.renderer, b = R.bar();
      const cv = document.getElementById('playCv'), c2 = cv.getContext('2d'), d = R.dpr;
      const x0 = Math.round((b.x + 4 * b.laneW) * d), y0 = Math.round((b.y - b.h * 2) * d);
      const w = Math.round(b.laneW * d), h = Math.round(b.h * 3.2 * d);
      const im = c2.getImageData(x0, y0, w, h).data;
      let n = 0;
      for (let i = 0; i < im.length; i += 4) if (im[i] + im[i + 1] + im[i + 2] > 660) n++;
      return n;
    }"""
    base_bright = pg.evaluate(HIT)
    pg.evaluate("() => { RHYTHM_APP.renderer.addHit(4, 1, 'perfect'); }")
    time.sleep(0.08)
    fx_bright = pg.evaluate(HIT)
    pg.screenshot(path=os.path.join(SHOTS, '91-판정바-타격불꽃.png'))
    ck('타격 불꽃 — 판정선 위에 크게 터진다(밝은 픽셀 급증)',
       fx_bright > base_bright + 200, {'before': base_bright, 'after': fx_bright})

    # ── 스킬 ──
    SK = r"""() => {
      const R = RHYTHM_APP.renderer, g = R.geom(), c = g.cutIn;
      const cv = document.getElementById('playCv'), c2 = cv.getContext('2d'), d = R.dpr;
      const im = c2.getImageData(Math.round((c.x + 4) * d), Math.round((c.y + 4) * d),
                                 Math.round((c.w - 8) * d), Math.round((c.h - 8) * d)).data;
      let n = 0, white = 0;
      for (let i = 0; i < im.length; i += 4) {
        if (im[i] + im[i + 1] + im[i + 2] > 420) n++;
        if (im[i] > 200 && im[i + 1] > 200 && im[i + 2] > 200) white++;
      }
      return { bright: n, white: white, total: im.length / 4, cutIn: c, yF: g.yF };
    }"""
    sk0 = pg.evaluate(SK)
    pg.evaluate("() => RHYTHM_APP.api.fireSkill({id:'highlight', label:'하이라이트!', sub:'터치선 네온 강화', color:'#ff3ea5', icon:'✨', at:30, dur:2.8})")
    time.sleep(0.55)
    sk1 = pg.evaluate(SK)
    ck('스킬 컷인 — 배너가 실제로 그려진다(밝은 픽셀·흰 글자)',
       sk1['bright'] > sk0['bright'] + 1500 and sk1['white'] > 200, {'before': sk0['bright'], 'after': sk1['bright']})
    ck('스킬 컷인 — 노트 통로(트랙 꼭대기 yF) 위에만 있다',
       sk1['cutIn']['y'] + sk1['cutIn']['h'] <= sk1['yF'] + 1,
       {'cutInBottom': round(sk1['cutIn']['y'] + sk1['cutIn']['h'], 1), 'yF': round(sk1['yF'], 1)})
    ck('스킬 컷인 — SCORE(HUD) 를 가리지 않는다', sk1['cutIn']['y'] >= 36,
       {'y': round(sk1['cutIn']['y'], 1)})
    st_skill = pg.evaluate('RHYTHM_APP.api.skill()')
    ck('스킬 상태 — 이름·색·지속 시간', bool(st_skill) and st_skill['label'] == '하이라이트!'
       and st_skill['color'] == '#ff3ea5' and 2 <= st_skill['dur'] <= 4, st_skill)
    pg.screenshot(path=os.path.join(SHOTS, '92-스킬-컷인.png'))
    time.sleep(2.6)
    ck('스킬 컷인 — 지속 시간이 지나면 스스로 사라진다',
       pg.evaluate('RHYTHM_APP.api.skill()') is None, pg.evaluate('RHYTHM_APP.api.skill()'))

    # ── 콤보 구간에서 저절로 터진다 ──
    trg = pg.evaluate("""() => {
      const P = RHYTHM_APP.P, R = RHYTHM_APP.renderer;
      R.clearSkill(); P.skillFired = {}; P.run.combo = 30;
      return true;
    }""")
    time.sleep(0.5)
    st2 = pg.evaluate('RHYTHM_APP.api.skill()')
    ck('콤보 30 — 스킬이 저절로 발동한다', bool(st2) and st2['at'] == 30, st2)
    pg.screenshot(path=os.path.join(SHOTS, '93-스킬-30콤보-자동발동.png'))

    # ── 스킬이 점수 규칙을 바꾸지 않는다 ──
    pg.evaluate('() => RHYTHM_APP.api.pause()')
    time.sleep(0.3)
    s0 = pg.evaluate('() => RHYTHM_APP.P.run.scoreSum')
    pg.evaluate("() => RHYTHM_APP.api.fireSkill({id:'x', label:'테스트', color:'#57e6ff', dur:1.0})")
    time.sleep(0.7)
    s1 = pg.evaluate('() => RHYTHM_APP.P.run.scoreSum')
    ck('스킬은 점수(sum)를 건드리지 않는다 — 기록·등급 그대로', abs((s1 or 0) - (s0 or 0)) < 1e-6,
       {'before': s0, 'after': s1})
    pg.evaluate('() => RHYTHM_APP.api.quit()')
    errs_land = [e for e in errs if 'PAGEERROR' in e]
    pg.context.close()          # 두 화면을 동시에 띄우지 않는다(검사 환경 자원)

    # ── 엄지 세로모드에서도 굵은 판정 바 ──
    pg2, errs2 = new_page(br, 393, 851, mobile=True)
    pg2.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.1)
    pg2.evaluate("() => RHYTHM_APP.api.setMode('thumb')")
    time.sleep(0.5)
    pg2.evaluate("() => RHYTHM_APP.api.start('ep1', 'SONG', {autoplay: true})")
    wait_for(lambda: pg2.evaluate('RHYTHM_APP.api.state()')['time'] > 2.0, 20, 0.2)
    gm = pg2.evaluate("""() => {
      const g = RHYTHM_APP.renderer.geom(), b = RHYTHM_APP.renderer.bar();
      const cv = document.getElementById('playCv'), c2 = cv.getContext('2d'), d = RHYTHM_APP.renderer.dpr;
      const im = c2.getImageData(Math.round((b.x + 5.5 * b.laneW) * d), Math.round(b.cy * d), 1, 1).data;
      const lum = (x, y) => { const q = c2.getImageData(Math.round(x * d), Math.round(y * d), 1, 1).data;
        return 0.2126 * q[0] + 0.7152 * q[1] + 0.0722 * q[2]; };
      return { barH: g.barH, H: g.H, W: g.W, ratio: g.hitRatio, pad: g.yB - (g.yN + g.barH / 2),
        barW: g.barW, barTop: g.barTop, barBottom: g.barBottom, yN: g.yN,
        c: { r: im[0], g: im[1], b: im[2] },
        top: lum(b.x + b.w * 0.5, b.y + 1), bot: lum(b.x + b.w * 0.5, b.y + b.h - 1) };
    }""")
    old_barH = min(84.0, max(30.0, gm['H'] * 0.078))      # 6d8a586 엄지 세로 두께(0.078H)
    ck('엄지 세로모드 — 판정 바 슬림화(기존 0.078H의 40~55%, 0.036H)',
       0.40 <= gm['barH'] / old_barH <= 0.55
       and abs(gm['barH'] - min(40.0, max(16.0, gm['H'] * 0.036))) < 0.05,
       {'barH': round(gm['barH'], 2), 'old': round(old_barH, 2), 'ratio': round(gm['barH'] / old_barH, 3), 'H': gm['H']})
    ck('엄지 세로모드 — 판정 바 폭이 화면의 96~98.5%(좌우 끝까지 꽉 참)',
       0.96 <= gm['barW'] / gm['W'] <= 0.985,
       {'barW': round(gm['barW'], 1), 'W': gm['W'], 'pct': round(gm['barW'] / gm['W'], 3)})
    ck('엄지 세로모드 — 판정 바 가운데 = 판정선(yN) 좌표 일치(판정 시각 그대로)',
       abs((gm['barTop'] + gm['barBottom']) / 2 - gm['yN']) < 0.6,
       {'mid': round((gm['barTop'] + gm['barBottom']) / 2, 2), 'yN': round(gm['yN'], 2)})
    ck('엄지 세로모드 — 판정선 80%·아래 터치 패드 남음',
       0.78 <= gm['ratio'] <= 0.82 and gm['pad'] >= 110, {'ratio': gm['ratio'], 'pad': round(gm['pad'], 1)})
    ck('엄지 세로모드 — 판정 바도 어두운 바탕 + 빛나는 테두리',
       (0.2126 * gm['c']['r'] + 0.7152 * gm['c']['g'] + 0.0722 * gm['c']['b']) < 70
       and gm['top'] > 60 and gm['bot'] > 90,
       {'cell': gm['c'], 'top': round(gm['top']), 'bottom': round(gm['bot'])})
    pg2.screenshot(path=os.path.join(SHOTS, '94-판정바-세로모드.png'))
    pg2.context.close()
    ck('판정 바·스킬 검사 중 스크립트 오류 없음', len(errs_land) == 0, (errs_land or errs2)[:3])


def run_climax(br):
    """클라이맥스 두 손 동시치기(2노트) + 단일 타격음 (2026-12-16).
    · 수록 13곡 — 곡마다 클라이맥스 구간이 있고, 그 안에 왼손·오른손 동시치기가 있다
    · 규칙 — 정확히 2노트(3개 이상 금지) · 서로 반대 손 · 사이 2칸 이상 · 롱 노트는 짝 없음
    · 엔진 — 정리(sanitize)를 다시 돌려도 쌍이 유지되고 위반 0, 노트 수 그대로
    · 타격음 — 판정·종류와 무관하게 같은 높이(단일음) 하나, MISS 만 낮은 소리
    · 실제 두 손가락 동시 터치(pointerdown 두 개)가 두 노트를 각각 판정
    · 동시치기가 있어도 만점(1,000,000) 구조는 그대로(노트마다 1단위)
    """
    print('\n[단위] 클라이맥스 두 손 동시치기 · 단일 타격음', flush=True)
    pg, errs = new_page(br, 892, 412, mobile=True)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.3)

    # ── 1) 수록 13곡 채보 ──
    rows = pg.evaluate("""() => {
      const E = RHYTHM_ENGINE, out = [];
      window.RHYTHM_CHARTS.songs.forEach(song => {
        const c = song.charts.SONG;
        const raw = c.notes.length;
        const nd = E.normalizeChart(JSON.parse(JSON.stringify(c)));
        const pl = E.pairList(nd.notes), bad = [];
        let minGap = 99;
        pl.forEach(p => {
          const aL = p.a.lane + p.a.w, bL = p.b.lane;
          const leftFirst = p.a.lane < p.b.lane;
          const gap = leftFirst ? (p.b.lane - aL) : (p.a.lane - (p.b.lane + p.b.w));
          minGap = Math.min(minGap, gap);
          if (!((aL <= 6 && p.b.lane >= 6) || (bL <= 6 && p.a.lane >= 6))) bad.push('같은 손');
          if (Math.abs(p.a.t - p.b.t) > 1e-6) bad.push('시각 다름');
          if (p.a.type === 'long' || p.b.type === 'long') bad.push('롱 노트 쌍');
          if (gap < 2) bad.push('간격 ' + gap);
        });
        out.push({ id: song.id, raw: raw, norm: nd.notes.length, pairs: pl.length,
          viol: E.simulViolations(nd.notes), overlap: E.findOverlaps(nd.notes).length,
          valid: E.validateChart(nd).ok, bad: bad, minGap: minGap,
          clim: c.gen.climax || null, level: c.level,
          again: E.pairList(E.sanitizeNotes(nd.notes)).length });
      });
      return out;
    }""")
    ck('수록 13곡 모두 채보 정상(겹침 0·규칙 위반 0·유효)', all(
        not r['viol'] and not r['overlap'] and r['valid'] and not r['bad'] for r in rows),
       [r['id'] for r in rows if r['viol'] or r['overlap'] or r['bad']][:3])
    ck('13곡 모두 정리해도 노트 수 그대로(동시치기 쌍 유지)', all(
        r['norm'] == r['raw'] and r['again'] == r['pairs'] for r in rows),
       [(r['id'], r['raw'], r['norm'], r['pairs'], r['again']) for r in rows if r['norm'] != r['raw']][:3])
    ck('13곡 모두 클라이맥스 구간 + 두 손 동시치기 있음', all(
        r['clim'] and r['clim']['t1'] > r['clim']['t0'] and r['pairs'] >= 1 for r in rows),
       [(r['id'], r['pairs']) for r in rows if r['pairs'] < 1][:3])
    ck('동시치기는 정확히 2노트 · 반대 손 · 사이 2칸 이상', all(r['minGap'] >= 2 for r in rows),
       {r['id']: r['pairs'] for r in rows})
    ck('동시치기가 곡 안에서 몇 번뿐(1~8회) — 남발하지 않는다',
       all(1 <= r['pairs'] <= 8 for r in rows), {r['id']: r['pairs'] for r in rows})
    print('   13곡 동시치기:', json.dumps({r['id']: r['pairs'] for r in rows}, ensure_ascii=False), flush=True)
    print('   13곡 클라이맥스:', json.dumps({r['id']: [r['clim']['t0'], r['clim']['t1']] for r in rows if r['clim']},
                                            ensure_ascii=False), flush=True)
    pg.screenshot(path=os.path.join(SHOTS, 'A7-곡선택.png'))

    # ── 2) 엔진 규칙 ──
    rule = pg.evaluate("""() => {
      const E = RHYTHM_ENGINE;
      const mk = (notes, dur) => E.normalizeChart({ bpm: 120, duration: dur || 10, notes: notes });
      /* 3개 이상 동시 시작 → 쌍 하나만 남고 나머지는 버려진다 */
      const three = mk([
        { t: 1, lane: 1, w: 2, type: 'tap', pair: 1 },
        { t: 1, lane: 7, w: 2, type: 'tap', pair: 1 },
        { t: 1, lane: 4, w: 2, type: 'tap', pair: 1 }]);
      /* 같은 손 두 개는 쌍으로 인정하지 않는다(다른 손으로 옮기거나 버린다) */
      const sameHand = mk([
        { t: 2, lane: 1, w: 2, type: 'tap', pair: 2 },
        { t: 2, lane: 3, w: 2, type: 'tap', pair: 2 }]);
      /* 롱 노트는 동시치기 짝이 될 수 없다 */
      const longPair = mk([
        { t: 3, lane: 1, w: 2, type: 'long', to: 3.8, pair: 3 },
        { t: 3, lane: 9, w: 2, type: 'tap', pair: 3 }]);
      /* 짝 없는 pair 표시는 지워진다 */
      const orphan = mk([{ t: 4, lane: 2, w: 2, type: 'tap', pair: 4 }]);
      return {
        three: { n: three.notes.length, pair: three.notes.filter(n => n.pair != null).length,
                 viol: E.simulViolations(three.notes) },
        sameHand: { n: sameHand.notes.length, pairs: E.pairList(sameHand.notes).length,
                    viol: E.simulViolations(sameHand.notes) },
        longPair: { n: longPair.notes.length, pairs: E.pairList(longPair.notes).length,
                    viol: E.simulViolations(longPair.notes) },
        orphan: { n: orphan.notes.length, pair: orphan.notes.filter(n => n.pair != null).length }
      };
    }""")
    ck('3개 이상 동시 시작 금지 — 정확히 2노트만 남는다',
       rule['three']['n'] == 2 and rule['three']['pair'] == 2 and not rule['three']['viol'], rule['three'])
    ck('같은 손 두 개는 동시치기가 아니다 — 다른 손으로 고치거나 버린다',
       rule['sameHand']['pairs'] == 0 or (rule['sameHand']['pairs'] == 1 and not rule['sameHand']['viol']),
       rule['sameHand'])
    ck('롱 노트는 동시치기 짝이 되지 않는다', rule['longPair']['pairs'] == 0, rule['longPair'])
    ck('짝 없는 pair 표시는 지워진다', rule['orphan']['pair'] == 0, rule['orphan'])

    # ── 3) 판정별 타격음 (2026-12-22 — PERFECT 가 가장 밝은 소리) ──
    se = pg.evaluate("""() => {
      const api = RHYTHM_APP.api;
      const pl = k => api.sePlan(k[0], k[1]);
      const fs = p => p.filter(x => x.f && !x.noise).map(x => x.f);
      const nz = p => { const n = p.filter(x => x.noise); return n.length ? n[0].f2 : 0; };
      const pick = k => fs(pl(k));
      return {
        p: pick(['perfect', 'tap']), g: pick(['great', 'tap']), gd: pick(['good', 'tap']),
        b: pick(['bad', 'tap']), m: pick(['miss', 'tap']), e: pick(['empty', '']),
        crit: pick(['perfect', 'critical']), flickP: pick(['perfect', 'flick']),
        greatFlick: fs(pl(['great', 'flick'])), greatTap: fs(pl(['great', 'tap'])),
        nzP: nz(pl(['perfect', 'tap'])), nzCrit: nz(pl(['perfect', 'critical'])), nzFlick: nz(pl(['perfect', 'flick'])),
        missWave: pl(['miss', 'tap'])[0].w,
        shapes: [['perfect', 'tap'], ['great', 'tap'], ['good', 'tap'], ['bad', 'tap'], ['miss', 'tap'], ['empty', '']]
          .map(k => JSON.stringify(pl(k).map(x => x.noise ? 'n' + x.f2 : x.f + '/' + x.w)))
      };
    }""")
    ck('판정별 타격음 — 가장 높은 음이 PERFECT > GREAT > GOOD > BAD > MISS(120Hz)',
       se['p'][0] > se['g'][0] > se['gd'][0] > se['b'][0] > se['m'][0] == 120, se)
    ck('PERFECT 가 가장 밝다 — 1760Hz + 2637Hz + 3520Hz 반짝임 + 6.5kHz 노이즈',
       se['p'][0] == 1760 and 2637 in se['p'] and max(se['p']) >= 3500 and se['nzP'] >= 6000, se['p'])
    ck('크리티컬 PERFECT 는 4186Hz 반짝임까지 더해 더 화사 · 플릭 PERFECT 도 같은 밝은 계열',
       max(se['crit']) >= 4186 and se['nzCrit'] >= 7000 and se['flickP'][:3] == se['p'][:3] and se['nzFlick'] >= 7000,
       (se['crit'], se['flickP'], se['nzCrit'], se['nzFlick']))
    ck('GREAT 는 플릭이어도 GREAT 소리 · MISS 는 120Hz 톱니파 · 판정 5종+빈 레인 소리가 모두 다르다',
       se['greatFlick'] == se['greatTap'] and se['m'] == [120] and se['missWave'] == 'sawtooth'
       and len(set(se['shapes'])) == len(se['shapes']) and max(se['e']) < max(se['gd']), (se['shapes'], se['e']))

    # ── 4) 두 손가락 동시 터치 판정 ──
    pg.evaluate("""() => {
      const notes = [
        { t: 1.2, lane: 2, w: 2, type: 'tap', pair: 1 },
        { t: 1.2, lane: 8, w: 2, type: 'tap', pair: 1 },
        { t: 2.4, lane: 4, w: 2, type: 'tap' },
        { t: 3.4, lane: 3, w: 2, type: 'tap', pair: 2 },
        { t: 3.4, lane: 9, w: 2, type: 'tap', pair: 2 }
      ];
      RHYTHM_APP.api.start('ep1', 'SONG', { chart: { notes: notes, bpm: 120, phase: 0, duration: 8, level: 3 } });
    }""")
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['time'] >= 1.14, 16, 0.02)
    ck('동시치기 검사 — 첫 쌍 직전까지 재생', ok, pg.evaluate('RHYTHM_APP.api.state()'))
    TAP2 = """async (o) => {
      const R = RHYTHM_APP.renderer, g = R.geom();
      const cv = document.getElementById('playCv');
      const y = (g.yN + g.yB) / 2;
      const p1 = RHYTHM_APP.api.toScreen(R.laneX(o.a + 0.5, y), y);
      const p2 = RHYTHM_APP.api.toScreen(R.laneX(o.b + 0.5, y), y);
      const ev = (id, p) => cv.dispatchEvent(new PointerEvent('pointerdown', {
        pointerId: id, clientX: p.x, clientY: p.y, bubbles: true, cancelable: true,
        pointerType: 'touch', isPrimary: id === 11 }));
      ev(11, p1); ev(12, p2);
      await new Promise(r => setTimeout(r, 30));
      cv.dispatchEvent(new PointerEvent('pointerup', { pointerId: 11, clientX: p1.x, clientY: p1.y, bubbles: true }));
      cv.dispatchEvent(new PointerEvent('pointerup', { pointerId: 12, clientX: p2.x, clientY: p2.y, bubbles: true }));
      return true;
    }"""
    pg.evaluate(TAP2, {'a': 2, 'b': 8})
    time.sleep(0.4)
    st = pg.evaluate('() => RHYTHM_APP.api.state()')
    ck('두 손가락 동시 터치 — 두 노트가 각각 판정된다(콤보 2)',
       st['counts']['perfect'] == 2 and st['combo'] == 2, {'counts': st['counts'], 'combo': st['combo']})
    pg.screenshot(path=os.path.join(SHOTS, 'A8-두손-동시터치.png'))
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['time'] >= 3.34, 12, 0.02)
    pg.evaluate(TAP2, {'a': 3, 'b': 9})
    time.sleep(0.4)
    st2 = pg.evaluate('() => RHYTHM_APP.api.state()')
    ck('두 번째 쌍도 두 손으로 각각 판정(합계 PERFECT 4)',
       st2['counts']['perfect'] == 4, {'counts': st2['counts'], 'combo': st2['combo']})
    ck('동시치기 쌍 정보가 플레이 중에도 읽힌다', len(pg.evaluate('() => RHYTHM_APP.api.pairs()')) == 2,
       pg.evaluate('() => RHYTHM_APP.api.pairs().length'))

    # ── 5) 점수 구조 — 동시치기도 노트 하나당 1단위(만점 그대로) ──
    units = pg.evaluate("""() => {
      const E = RHYTHM_ENGINE;
      const notes = [{ t: 1, lane: 2, w: 2, type: 'tap', pair: 1 },
                     { t: 1, lane: 8, w: 2, type: 'tap', pair: 1 },
                     { t: 2, lane: 4, w: 2, type: 'tap' }];
      const run = E.createRun({ bpm: 120, duration: 6, notes: notes });
      return { total: run.total, unit: run.unitSum, max: run.maxScoreSum > 0 };
    }""")
    ck('동시치기 채보도 노트마다 1단위 — 만점 1,000,000 구조 그대로',
       units['total'] == 3 and abs(units['unit'] - 3) < 1e-9 and units['max'], units)
    errs_play = [e for e in errs if 'PAGEERROR' in e]
    pg.evaluate('() => RHYTHM_APP.api.quit()')
    pg.context.close()
    ck('클라이맥스·타격음 검사 중 스크립트 오류 없음', len(errs_play) == 0, errs_play[:3])



def run_flickfx(br):
    """플릭 노트 디자인 + 터치 액션 이펙트 (2026-12-22).
    · 플릭 노트 — 흰빛 3중 셰브론이 방향(좌/우)을 한눈에 보이게 빛난다(픽셀의 흰 부분 무게중심)
    · 터치 순간 — 레인 라이트 빔·수평 플래시·충격파 링·크리스탈 파편 (밝은 픽셀 급증)
    · 플릭 터치 — 입력 방향으로 길게 뻗는 네온 슬래시(검기) — 진행 방향 쪽 픽셀이 더 밝다
    · 크리티컬 — 골드·화이트 십자 플레어가 일반 PERFECT 보다 화려하다
    · 롱 노트 홀드 — 판정선 접촉점에 초록 에너지 오라·불꽃이 피어오른다
    · 효과 수 상한(120) — 연타가 몰려도 부담이 커지지 않는다 · 스크립트 오류 0
    """
    print('\n[화면] 플릭 노트 디자인 · 터치 액션 이펙트 검사', flush=True)
    pg, errs = new_page(br, 892, 412, mobile=True)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.3)

    # ── 1) 플릭 노트 — 흰 셰브론 + 방향 ──
    # 플릭 최소 간격 0.75초(2026-12-22) 때문에 왼·오른 플릭을 0.8초 떨어뜨려 놓고,
    # 느린 속도(look 3초)로 두 화살표가 한 화면에 크게 보이게 한다.
    pg.evaluate("() => RHYTHM_APP.api.setSetting('speed', 1.2)")
    pg.evaluate("""() => RHYTHM_APP.api.start('ep1', 'SONG', {
      autoplay: false,
      chart: { notes: [{ t: 3.0, lane: 2, w: 2, type: 'flick', dir: 'left' },
                       { t: 3.8, lane: 8, w: 2, type: 'flick', dir: 'right' }],
               bpm: 120, phase: 0, duration: 12, level: 5 }
    })""")
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['time'] > 2.9, 20, 0.02)
    pg.evaluate('() => RHYTHM_APP.api.pause()')
    time.sleep(0.15)
    FL = r"""() => {
      const R = RHYTHM_APP.renderer, P = RHYTHM_APP.P;
      const cv = document.getElementById('playCv'), c2 = cv.getContext('2d'), d = R.dpr;
      const look = P.lookAhead, now = P.time;
      const lin = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
      const lum = (r, g, b) => 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
      const out = [];
      for (const n of P.chart.notes) {
        const q = Math.max(0, (n.t - now) / look);
        if (q > 0.95) continue;
        const b = R.noteBox(n, q);
        const pad = Math.max(1.3, Math.min(4, b.w * 0.07)), bw = b.w - pad * 2, bh = b.h;
        /* 2026-12-23 — 캡슐 위 별도 화살표는 걷어내고, 캡슐 안쪽 전체의 순백 화살표를 잰다 */
        const rx = Math.max(0, Math.round((b.x + pad) * d)), rw = Math.max(1, Math.min(cv.width - rx, Math.round(bw * d)));
        const ry = Math.max(0, Math.round((b.cy - bh * 0.5) * d)), rh = Math.max(1, Math.min(cv.height - ry, Math.round(bh * d)));
        const im = c2.getImageData(rx, ry, rw, rh).data;
        let white = 0, sx = 0, sy = 0, wminx = 1e9, wmaxx = -1, wminy = 1e9, wmaxy = -1, whiteL = 0;
        let bgN = 0, bgL = 0, outline = 0;
        const colCnt = new Array(rw).fill(0);
        for (let yy = 0; yy < rh; yy++) for (let xx = 0; xx < rw; xx++) {
          const i = (yy * rw + xx) * 4, r = im[i], g = im[i + 1], bl = im[i + 2];
          if (r > 245 && g > 245 && bl > 245) {
            white++; sx += xx; sy += yy; colCnt[xx]++; whiteL += lum(r, g, bl);
            if (xx < wminx) wminx = xx; if (xx > wmaxx) wmaxx = xx;
            if (yy < wminy) wminy = yy; if (yy > wmaxy) wmaxy = yy;
          }
        }
        for (let yy = 0; yy < rh; yy++) for (let xx = 0; xx < rw; xx++) {
          const i = (yy * rw + xx) * 4, r = im[i], g = im[i + 1], bl = im[i + 2];
          /* 딥 로즈베리 몸통(배경)만 — 네온 림·글로우와 흰 화살표는 뺀다 */
          if (r > 70 && r < 235 && g < 100 && bl > 20 && bl < 150) { bgN++; bgL += lum(r, g, bl); }
          /* 진한 어두운 테두리(outline) 픽셀 */
          if (r < 70 && g < 40 && bl < 55) outline++;
        }
        let pMax = 0, pMaxX = -1;
        for (let xx = 0; xx < rw; xx++) if (colCnt[xx] > pMax) { pMax = colCnt[xx]; pMaxX = xx; }
        /* 캡슐 위 띠 — 별도 화살표가 떠 있지 않아야 한다(밝은 픽셀 0) */
        const ax0 = Math.max(0, Math.round((b.x - b.w * 0.18) * d));
        const ax1 = Math.min(cv.width, Math.round((b.x + b.w * 1.18) * d));
        const ay0 = Math.max(0, Math.round((b.cy - b.h * 0.5 - b.h * 1.70) * d));
        const ay1 = Math.max(ay0 + 1, Math.round((b.cy - b.h * 0.5 - b.h * 0.10) * d));
        const aim = c2.getImageData(ax0, ay0, ax1 - ax0, ay1 - ay0).data;
        let above = 0;
        for (let i = 0; i < aim.length; i += 4) if (aim[i] > 200 && aim[i + 1] > 150 && aim[i + 2] > 190) above++;
        const bgAvg = bgN ? bgL / bgN : 0;
        const wL = white ? whiteL / white : 0;
        out.push({ type: n.type, dir: n.dir, q: Math.round(q * 100) / 100,
                   bw: Math.round(bw * 10) / 10, bh: Math.round(bh * 10) / 10,
                   white: Math.round(white / (d * d)),
                   cx: white ? Math.round(sx / white / rw * 1000) / 1000 : -1,
                   cy: white ? Math.round(sy / white / rh * 1000) / 1000 : -1,
                   wFrac: white ? Math.round((wmaxx - wminx + 1) / rw * 1000) / 1000 : 0,
                   hFrac: white ? Math.round((wmaxy - wminy + 1) / rh * 1000) / 1000 : 0,
                   peakX: pMaxX < 0 ? -1 : Math.round(pMaxX / rw * 1000) / 1000,
                   contrast: Math.round((wL + 0.05) / (bgAvg + 0.05) * 10) / 10,
                   outline: Math.round(outline / (d * d)),
                   above: Math.round(above / (d * d)),
                   laneW: b.laneW, noteW: n.w, boxW: b.w });
      }
      return out;
    }"""
    fl = pg.evaluate(FL)
    pg.evaluate("() => { const el = document.getElementById('pause'); if (el) el.classList.add('hidden'); }")
    time.sleep(0.05)
    pg.screenshot(path=os.path.join(SHOTS, 'F1-플릭노트-캡슐안화살표.png'))
    left = [x for x in fl if x['dir'] == 'left' and x['type'] == 'flick']
    right = [x for x in fl if x['dir'] == 'right' and x['type'] == 'flick']
    nearL = [x for x in left if x['q'] < 0.4]
    nearR = [x for x in right if x['q'] < 0.4]
    ck('플릭 — 캡슐 위에 따로 띄운 화살표가 없다(캡슐 위 띠 밝은 픽셀 0)', bool(fl) and all(x['above'] == 0 for x in fl),
       [(x['dir'], x['q'], x['above']) for x in fl])
    ck('플릭 — 캡슐 안 순백 화살표가 크게 채워진다(가까운 노트 흰 픽셀 150px² 이상)',
       bool(nearL and nearR) and nearL[0]['white'] >= 150 and nearR[0]['white'] >= 150,
       [(x['dir'], x['q'], x['white']) for x in fl])
    ck('플릭 — 캡슐 안 화살표 크기: 가로 70~80% · 세로 72~82%',
       bool(nearL and nearR) and 0.68 <= nearL[0]['wFrac'] <= 0.84 and 0.68 <= nearR[0]['wFrac'] <= 0.84
       and 0.68 <= nearL[0]['hFrac'] <= 0.85 and 0.68 <= nearR[0]['hFrac'] <= 0.85,
       [(x['dir'], x['q'], x['wFrac'], x['hFrac']) for x in fl])
    ck('플릭 — 캡슐 안 화살표 대비: 흰 화살표 vs 딥 로즈베리 몸통 4.5:1 이상 · 어두운 테두리 있음',
       bool(fl) and min(x['contrast'] for x in fl) >= 4.5 and all(x['outline'] >= x['white'] * 0.2 for x in fl if x['white'] > 0),
       [(x['dir'], x['q'], x['contrast'], x['outline'], x['white']) for x in fl])
    ck('플릭 — 캡슐 안 화살표 흰 픽셀 무게중심이 좌·우 서로 반대(왼쪽 ≥ 0.53 · 오른쪽 ≤ 0.47)',
       bool(left and right) and left[0]['cx'] >= 0.53 and right[0]['cx'] <= 0.47,
       [(x['dir'], x['q'], x['cx']) for x in fl])
    ck('플릭 — 캡슐 안 화살표 머리 밑변(가장 두꺼운 열)이 좌·우 반대로 치우쳐 실루엣이 갈린다(왼쪽 ≥ 0.58 · 오른쪽 ≤ 0.42)',
       bool(left and right) and left[0]['peakX'] >= 0.58 and right[0]['peakX'] <= 0.42,
       [(x['dir'], x['q'], x['peakX']) for x in fl])
    ck('플릭 노트 검사 시작', ok, pg.evaluate('RHYTHM_APP.api.state()'))
    ck('2칸 고정 노트 — 플릭 노트 상자 폭 = 2 × 레인 폭 (2칸 노트 그대로)',
       bool(left) and bool(right) and abs(left[0]['boxW'] - left[0]['laneW'] * 2) < 0.5
       and abs(right[0]['boxW'] - right[0]['laneW'] * 2) < 0.5
       and left[0]['noteW'] == 2 and right[0]['noteW'] == 2, (left[:1], right[:1]))
    pg.evaluate('() => RHYTHM_APP.api.quit()')
    pg.evaluate("() => RHYTHM_APP.api.setSetting('speed', 4)")

    # ── 2) 터치 이펙트 — 빔·플래시·링·파편 + 방향성 슬래시 ──
    pg.evaluate("""() => RHYTHM_APP.api.start('ep1', 'SONG', {
      autoplay: false,
      chart: { notes: [{ t: 12.0, lane: 6, w: 2, type: 'tap' }], bpm: 120, phase: 0, duration: 20, level: 5 }
    })""")
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['time'] > 1.2, 20, 0.1)
    SIDE = r"""(side) => {
      const R = RHYTHM_APP.renderer, b = R.bar(), cv = document.getElementById('playCv');
      const c2 = cv.getContext('2d'), d = R.dpr;
      /* lane 6(0부터) 2칸 노트(6~8칸)의 가운데에서 오른쪽(또는 왼쪽) 레인 2칸 폭 · 판정선 위아래 */
      const xc = b.x + 7 * b.laneW;
      const x0 = Math.round((side > 0 ? xc + b.laneW * 0.25 : xc - b.laneW * 2.25) * d);
      const y0 = Math.round((b.cy - b.h * 1.6) * d);
      const w = Math.round(b.laneW * 2 * d), h = Math.round(b.h * 3.2 * d);
      const im = c2.getImageData(Math.max(0, x0), Math.max(0, y0), w, h).data;
      let n = 0;
      for (let i = 0; i < im.length; i += 4) if (im[i] + im[i + 1] + im[i + 2] > 600) n++;
      return n / (d * d);
    }"""
    NEAR = r"""() => {
      const R = RHYTHM_APP.renderer, b = R.bar(), cv = document.getElementById('playCv');
      const c2 = cv.getContext('2d'), d = R.dpr;
      const x0 = Math.round((b.x + 6 * b.laneW) * d), y0 = Math.round((b.cy - b.h * 2.4) * d);
      const w = Math.round(b.laneW * 2 * d), h = Math.round(b.h * 4.8 * d);
      const im = c2.getImageData(x0, y0, w, h).data;
      let n = 0;
      for (let i = 0; i < im.length; i += 4) if (im[i] + im[i + 1] + im[i + 2] > 600) n++;
      return n / (d * d);
    }"""
    base_near = pg.evaluate(NEAR)
    pg.evaluate("() => RHYTHM_APP.renderer.addHit(6, 2, 'perfect', {type:'flick', dir:'right'})")
    time.sleep(0.06)
    r_near = pg.evaluate(NEAR); r_right = pg.evaluate(SIDE, 1); r_left0 = pg.evaluate(SIDE, -1)
    pg.screenshot(path=os.path.join(SHOTS, 'F2-플릭-오른쪽-슬래시.png'))
    ck('터치 순간 — 레인 위로 빔·플래시·링이 크게 터진다(밝은 픽셀 급증)',
       r_near > base_near + 600, {'before': base_near, 'after': r_near})
    ck('플릭 터치 — 오른쪽 화살표는 오른쪽으로 길게 뻗는 슬래시(오른쪽이 왼쪽보다 밝다)',
       r_right > r_left0 + 250, {'right': r_right, 'left': r_left0})
    time.sleep(0.75)
    pg.evaluate("() => RHYTHM_APP.renderer.addHit(6, 2, 'perfect', {type:'flick', dir:'left'})")
    time.sleep(0.06)
    l_left = pg.evaluate(SIDE, -1); l_right = pg.evaluate(SIDE, 1)
    pg.screenshot(path=os.path.join(SHOTS, 'F3-플릭-왼쪽-슬래시.png'))
    ck('플릭 터치 — 왼쪽 화살표는 왼쪽으로 길게 뻗는 슬래시(왼쪽이 오른쪽보다 밝다)',
       l_left > l_right + 250, {'left': l_left, 'right': l_right})
    time.sleep(0.75)

    # ── 3) 크리티컬 십자 플레어 vs 일반 PERFECT ──
    FULL = r"""() => {
      const R = RHYTHM_APP.renderer, b = R.bar(), cv = document.getElementById('playCv');
      const c2 = cv.getContext('2d'), d = R.dpr;
      const x0 = Math.round((b.x + 3 * b.laneW) * d), y0 = Math.round((b.cy - b.h * 4) * d);
      const w = Math.round(b.laneW * 8 * d), h = Math.round(b.h * 8 * d);
      const im = c2.getImageData(x0, y0, w, h).data;
      let n = 0;
      for (let i = 0; i < im.length; i += 4) if (im[i] + im[i + 1] + im[i + 2] > 600) n++;
      return n / (d * d);
    }"""
    pg.evaluate("() => RHYTHM_APP.renderer.addHit(6, 2, 'perfect', {type:'tap'})")
    time.sleep(0.07)
    tap_b = pg.evaluate(FULL)
    time.sleep(0.75)
    pg.evaluate("() => RHYTHM_APP.renderer.addHit(6, 2, 'perfect', {type:'critical'})")
    time.sleep(0.07)
    crit_b = pg.evaluate(FULL)
    pg.screenshot(path=os.path.join(SHOTS, 'F4-크리티컬-십자-플레어.png'))
    ck('크리티컬 — 일반 PERFECT 보다 십자 플레어가 더 화려하다(밝은 픽셀 1.15배 이상)',
       crit_b > tap_b * 1.15, {'tap': tap_b, 'critical': crit_b})
    time.sleep(0.75)

    # ── 4) 효과 수 상한 ──
    cap = pg.evaluate("""() => {
      const R = RHYTHM_APP.renderer;
      for (let i = 0; i < 200; i++) R.addHit(i % 11, 2, 'perfect', {type: 'flick', dir: i % 2 ? 'left' : 'right'});
      const n = R.effects.length; R.clearFx(); return n;
    }""")
    ck('효과 상한 — 연타를 몰아도 120개를 넘지 않는다', 0 < cap <= 120, cap)
    pg.evaluate('() => RHYTHM_APP.api.quit()')

    # ── 5) 롱 노트 홀드 — 접촉점 에너지 오라·불꽃 ──
    pg.evaluate("""() => RHYTHM_APP.api.start('ep2', 'SONG', {
      autoplay: true,
      chart: { notes: [{ t: 1.6, lane: 5, w: 2, type: 'long', to: 3.4 }], bpm: 120, phase: 0, duration: 10, level: 5 }
    })""")
    held = wait_for(lambda: pg.evaluate("""() => {
      const P = RHYTHM_APP.P; return !!P && P.time > 2.2 && P.run.state[0] === 1;
    }"""), 20, 0.03)
    HOLD = r"""() => {
      const R = RHYTHM_APP.renderer, b = R.bar(), cv = document.getElementById('playCv');
      const c2 = cv.getContext('2d'), d = R.dpr;
      const x0 = Math.round((b.x + 5 * b.laneW) * d), y0 = Math.round((b.cy - b.h * 2.4) * d);
      const w = Math.round(b.laneW * 2 * d), h = Math.round(b.h * 1.5 * d);
      const im = c2.getImageData(x0, y0, w, h).data;
      let green = 0;
      for (let i = 0; i < im.length; i += 4) if (im[i + 1] > 170 && im[i + 1] > im[i] + 25) green++;
      return green / (d * d);
    }"""
    hold_g = pg.evaluate(HOLD) if held else 0
    pg.screenshot(path=os.path.join(SHOTS, 'F5-롱홀드-에너지-오라.png'))
    ck('롱 노트 홀드 — 판정선 접촉점에 에너지 오라·불꽃이 피어오른다(초록 밝은 픽셀)',
       held and hold_g >= 60, {'held': held, 'green': hold_g})
    pg.evaluate('() => RHYTHM_APP.api.quit()')

    errs_fx = [e for e in errs if 'PAGEERROR' in e]
    ck('플릭·이펙트 검사 중 스크립트 오류 없음', len(errs_fx) == 0, errs_fx[:3])
    pg.context.close()

    # ── 6) 엄지 세로모드 — 꽉 찬 판정선·슬림 바·캡슐 위 대형 플릭 화살표 (2026-12-23) ──
    pg2, errs2 = new_page(br, 393, 851, mobile=True)
    pg2.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.1)
    pg2.evaluate("() => RHYTHM_APP.api.setMode('thumb')")
    time.sleep(0.5)
    pg2.evaluate("() => RHYTHM_APP.api.setSetting('speed', 1.2)")
    pg2.evaluate("""() => RHYTHM_APP.api.start('ep1', 'SONG', {
      autoplay: false,
      chart: { notes: [{ t: 3.0, lane: 1, w: 2, type: 'flick', dir: 'left' },
                       { t: 3.8, lane: 6, w: 2, type: 'flick', dir: 'right' },
                       { t: 4.6, lane: 8, w: 2, type: 'flick', dir: 'left' }],
               bpm: 120, phase: 0, duration: 12, level: 5 }
    })""")
    okp = wait_for(lambda: pg2.evaluate('RHYTHM_APP.api.state()')['time'] > 2.9, 20, 0.02)
    pg2.evaluate('() => RHYTHM_APP.api.pause()')
    time.sleep(0.15)
    pg2.evaluate("() => { const el = document.getElementById('pause'); if (el) el.classList.add('hidden'); }")
    time.sleep(0.05)
    flp = pg2.evaluate(FL)
    pg2.screenshot(path=os.path.join(SHOTS, 'F1b-플릭노트-엄지세로-캡슐안화살표.png'))
    gtp = pg2.evaluate('RHYTHM_APP.renderer.geom()')
    pl = [x for x in flp if x['type'] == 'flick' and x['dir'] == 'left']
    pr = [x for x in flp if x['type'] == 'flick' and x['dir'] == 'right']
    npl = [x for x in pl if x['q'] < 0.4]
    npr = [x for x in pr if x['q'] < 0.4]
    ck('엄지 세로 플릭 — 판정선 폭 96~98.5% 꽉 참 · 슬림 판정 바(0.030~0.042H)',
       okp and 0.96 <= gtp['barW'] / gtp['W'] <= 0.985 and 0.030 <= gtp['barH'] / gtp['H'] <= 0.042,
       {'barW': round(gtp['barW'], 1), 'W': gtp['W'], 'barH': round(gtp['barH'], 2), 'H': gtp['H'], 'ok': okp})
    ck('엄지 세로 플릭 — 캡슐 위에 따로 띄운 화살표가 없다(캡슐 위 띠 밝은 픽셀 0)', bool(flp) and all(x['above'] == 0 for x in flp),
       [(x['dir'], x['q'], x['above']) for x in flp])
    ck('엄지 세로 플릭 — 캡슐 안 순백 화살표가 좌·우 실루엣으로 갈린다(흰 픽셀 60px² 이상 · 무게중심 왼쪽 ≥ 0.53·오른쪽 ≤ 0.47 · 머리 열 왼쪽 ≥ 0.58·오른쪽 ≤ 0.42)',
       bool(npl and npr) and min(x['white'] for x in npl + npr) >= 60
       and all(x['cx'] >= 0.53 and x['peakX'] >= 0.58 for x in npl)
       and all(x['cx'] <= 0.47 and x['peakX'] <= 0.42 for x in npr),
       [(x['dir'], x['q'], x['white'], x['cx'], x['peakX']) for x in flp])
    ck('엄지 세로 플릭 — 캡슐 안 화살표 크기 가로 70~80% · 세로 72~82% · 대비 4.5:1 이상',
       bool(npl and npr) and all(0.66 <= x['wFrac'] <= 0.84 and 0.66 <= x['hFrac'] <= 0.85 for x in npl + npr)
       and min(x['contrast'] for x in flp) >= 4.5,
       [(x['dir'], x['q'], x['wFrac'], x['hFrac'], x['contrast']) for x in flp])
    ck('엄지 세로 플릭 — 먼 쪽(트랙 중·상단) 플릭도 캡슐 안에 화살표가 그려진다(흰 픽셀 > 0)',
       all(x['white'] > 0 for x in flp),
       [(x['q'], x['white'], x['contrast']) for x in flp])
    errs2b = [e for e in errs2 if 'PAGEERROR' in e]
    ck('엄지 세로 플릭 검사 중 스크립트 오류 없음', len(errs2b) == 0, errs2b[:3])
    pg2.context.close()


# 나눠 돌리기 — 실행 환경이 한 번에 오래 도는 프로세스를 끊는 경우가 있어

def run_flickbalance(br):
    """좌우 균형 재분배 + 플릭 방향 판정 (2026-12-22 정석호 님 지시).
    · 기존 13곡·공개 예시곡: w=2·레인 0~10·겹침 0·클라이맥스 63쌍 유지,
      좌우 비율 45~55%, 연속 같은 쪽 ≤4, 12노트 창 한쪽 ≤8
    · 자동 생성기(analyze→generate): 좌우 45~55%·연속 ≤4·12노트 창 ≤8·겹침 0
    · 플릭: 정방향+PERFECT 타이밍 → PERFECT(네온 슬래시), 반대 방향 → MISS(방향 안내),
      그냥 탭 → GOOD(PERFECT 불가, 방향 안내), 한 노트는 정확히 1회 판정
    · 자동 연주·키보드 ←/→ 도 플릭 방향대로 PERFECT
    """
    print('\n[균형·플릭] 좌우 균형 재분배 + 플릭 방향 판정 검사', flush=True)
    pg, errs = new_page(br, 892, 412, mobile=True)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.4)

    # ── 1) 13곡 좌우 균형·구조 ──
    M = r"""() => {
      function metrics(notes) {
        const n = notes.length; let L = 0, cur = 0, prev = null, mx = 0, worst = 0;
        for (let i = 0; i < n; i++) {
          const side = notes[i].lane + 1 < 6;
          if (side) L++;
          const s = side ? 'L' : 'R';
          cur = (s === prev) ? cur + 1 : 1; prev = s; if (cur > mx) mx = cur;
          if (i >= 11) { let l = 0; for (let j = i - 11; j <= i; j++) if (notes[j].lane + 1 < 6) l++; worst = Math.max(worst, l, 12 - l); }
        }
        return { total: n, leftPct: Math.round(L * 1000 / Math.max(1, n)) / 10, maxStreak: mx, worst12: worst };
      }
      const E = RHYTHM_ENGINE, out = { songs: [], pairs: 0, overlaps: 0, bad: [] };
      for (const s of RHYTHM_CHARTS.songs) {
        const notes = s.charts.SONG.notes;
        const m = metrics(notes); m.id = s.id;
        out.songs.push(m);
        const ov = E.findOverlaps(notes).length; out.overlaps += ov;
        out.pairs += E.pairList(notes).length;
        const badW = notes.filter(x => x.w !== 2 || !Number.isInteger(x.lane) || x.lane < 0 || x.lane > 10).length;
        const badLong = notes.filter(x => x.type === 'long' && !(x.endLane === x.lane + Math.round(x.curve || 0) && x.endLane >= 0 && x.endLane <= 10)).length;
        const v = E.validateChart(s.charts.SONG);
        if (ov || badW || badLong || !v.ok || E.simulViolations(notes).length) out.bad.push([s.id, ov, badW, badLong, v.errors.slice(0, 2)]);
      }
      out.metrics = metrics;
      return out;
    }"""
    mb = pg.evaluate(M)
    ck('13곡 — 모두 w=2 · 레인 0~10 · 롱 끝 레인 유효 · 검증 통과', len(mb['bad']) == 0, mb['bad'][:2])
    ck('13곡 — 겹침 0건', mb['overlaps'] == 0, mb['overlaps'])
    ck('13곡 — 클라이맥스 동시치기 63쌍 유지', mb['pairs'] == 63, mb['pairs'])
    lefts = [s['leftPct'] for s in mb['songs']]
    ck('13곡 — 곡마다 좌우 비율 45~55%', all(45.0 <= x <= 55.0 for x in lefts), [(s['id'], s['leftPct']) for s in mb['songs']])
    ck('13곡 — 연속 같은 쪽 최대 4노트 이하', all(s['maxStreak'] <= 4 for s in mb['songs']), [(s['id'], s['maxStreak']) for s in mb['songs']])
    ck('13곡 — 12노트 창 한쪽 쏠림 최대 8 이하', all(s['worst12'] <= 8 for s in mb['songs']), [(s['id'], s['worst12']) for s in mb['songs']])

    # ── 2) 공개 예시곡 ──
    pub = pg.evaluate("""async () => {
      function metrics(notes) {
        const n = notes.length; let L = 0, cur = 0, prev = null, mx = 0, worst = 0;
        for (let i = 0; i < n; i++) {
          const side = notes[i].lane + 1 < 6; if (side) L++;
          const s = side ? 'L' : 'R'; cur = (s === prev) ? cur + 1 : 1; prev = s; if (cur > mx) mx = cur;
          if (i >= 11) { let l = 0; for (let j = i - 11; j <= i; j++) if (notes[j].lane + 1 < 6) l++; worst = Math.max(worst, l, 12 - l); }
        }
        return { total: n, leftPct: Math.round(L * 1000 / Math.max(1, n)) / 10, maxStreak: mx, worst12: worst };
      }
      const d = await (await fetch('charts/public/pub-dance03.json')).json();
      const notes = d.chart.notes, E = RHYTHM_ENGINE;
      return Object.assign(metrics(notes), { overlaps: E.findOverlaps(notes).length, badW: notes.filter(x => x.w !== 2 || x.lane < 0 || x.lane > 10).length });
    }""")
    ck('공개 예시곡 — 겹침 0 · w=2 · 좌우 45~55% · 연속 ≤4 · 12창 ≤8',
       pub['overlaps'] == 0 and pub['badW'] == 0 and 45 <= pub['leftPct'] <= 55 and pub['maxStreak'] <= 4 and pub['worst12'] <= 8, pub)

    # ── 3) 자동 생성기(업로드 MP3·관리자 자동 생성과 같은 경로) — 좌우 균형 ──
    gen = pg.evaluate("""() => {
      const A = RHYTHM_ANALYZER, E = RHYTHM_ENGINE, out = [];
      function synth(dur, bpm) {
        const sr = 22050, n = Math.floor(dur * sr), pcm = new Float32Array(n), beat = 60 / bpm;
        for (let k = 0; k * beat < dur; k++) {
          const t0 = Math.floor(k * beat * sr);
          for (let j = 0; j < 900 && t0 + j < n; j++) { const env = Math.exp(-j / 180); pcm[t0 + j] += 0.8 * env * Math.sin(2 * Math.PI * 60 * j / sr) + 0.25 * env * (Math.random() * 2 - 1); }
        }
        let v = 0;
        while (v * 0.28 + 0.2 < dur) {
          const tt = v * 0.28 + 0.05 + (v % 3) * 0.07; if (tt + 0.2 > dur) break;
          const s0 = Math.floor(tt * sr), len = Math.floor(0.18 * sr), f0 = 220 * Math.pow(2, ((v * 7) % 12) / 12);
          for (let q = 0; q < len && s0 + q < n; q++) { const en = Math.min(1, q / (0.01 * sr)) * Math.min(1, (len - q) / (0.03 * sr)); const ph = 2 * Math.PI * f0 * q / sr; pcm[s0 + q] += en * (0.30 * Math.sin(ph) + 0.18 * Math.sin(2 * ph) + 0.10 * Math.sin(3 * ph)); }
          v++;
        }
        return pcm;
      }
      for (const [bpm, seed] of [[125, 7403], [150, 33]]) {
        const Aa = A.analyze(synth(32, bpm), 22050, {});
        const c = A.generate(Aa, 'SONG', { seed: seed });
        const notes = c.notes, nc = E.normalizeChart(c);
        let L = 0, cur = 0, prev = null, mx = 0, worst = 0;
        for (let i = 0; i < notes.length; i++) {
          const side = notes[i].lane + 1 < 6; if (side) L++;
          const s = side ? 'L' : 'R'; cur = (s === prev) ? cur + 1 : 1; prev = s; if (cur > mx) mx = cur;
          if (i >= 11) { let l = 0; for (let j = i - 11; j <= i; j++) if (notes[j].lane + 1 < 6) l++; worst = Math.max(worst, l, 12 - l); }
        }
        out.push({ bpm: bpm, notes: notes.length, leftPct: Math.round(L * 1000 / notes.length) / 10, maxStreak: mx, worst12: worst,
          overlaps: E.findOverlaps(nc.notes).length, badW: notes.filter(x => x.w !== 2 || x.lane < 0 || x.lane > 10).length });
      }
      return out;
    }""")
    ck('자동 생성기 — 합성 곡 2개 모두 좌우 45~55% · 연속 ≤4 · 12창 ≤8 · 겹침 0',
       all(45 <= g['leftPct'] <= 55 and g['maxStreak'] <= 4 and g['worst12'] <= 8 and g['overlaps'] == 0 and g['badW'] == 0 for g in gen), gen)

    # ── 4) 엔진 단위 — 플릭 방향 판정 규칙 ──
    unit = pg.evaluate("""() => {
      const E = RHYTHM_ENGINE, out = {};
      function one(opt, deltaMs) {
        const run = E.createRun({ bpm: 120, duration: 6, notes: [{ t: 2, lane: 3, w: 2, type: 'flick', dir: 'left' }] });
        const r = E.hit(run, 3, 2 + (deltaMs || 0) / 1000, opt || {});
        const ev = run.events.slice(); run.events.length = 0;
        return { j: r.judge, flick: r.flick, needDir: r.needDir, state: run.state[0], ev: ev.filter(x => x.kind === 'judge').map(x => ({ j: x.judge, flick: x.flick, needDir: x.needDir })) };
      }
      out.okP = one({ flicked: true, flickDir: 'left' }, 0);
      out.okG = one({ flicked: true, flickDir: 'left' }, 85);
      out.okGood = one({ flicked: true, flickDir: 'left' }, 140);
      out.tapP = one({}, 0);
      out.tapG = one({}, 85);
      out.wrongP = one({ flicked: true, flickDir: 'right' }, 0);
      out.wrongG = one({ flicked: true, flickDir: 'right' }, 85);
      out.wrongGood = one({ flicked: true, flickDir: 'right' }, 140);
      out.tapNeg = one({ flicked: true }, 0);
      /* 한 노트는 1회만 — 오방향 MISS 뒤 다시 만져도 추가 판정 없음 */
      const run2 = E.createRun({ bpm: 120, duration: 6, notes: [{ t: 2, lane: 3, w: 2, type: 'flick', dir: 'left' }] });
      E.hit(run2, 3, 2.0, { flicked: true, flickDir: 'right' });
      run2.events.length = 0;
      const again = E.hit(run2, 3, 2.01, { flicked: true, flickDir: 'left' });
      out.again = { hit: again.hit, miss: run2.counts.miss, perfect: run2.counts.perfect };
      E.update(run2, 6); out.again.total = run2.counts.miss + run2.counts.perfect + run2.counts.good + run2.counts.great + run2.counts.bad;
      /* 자동 연주 — 플릭도 방향대로 PERFECT */
      const ra = E.createRun({ bpm: 120, duration: 6, notes: [{ t: 1, lane: 2, w: 2, type: 'flick', dir: 'left' }, { t: 2, lane: 6, w: 2, type: 'flick', dir: 'right' }, { t: 3, lane: 4, w: 2, type: 'tap' }] }, { autoplay: true });
      for (let t = 0; t <= 3.5; t += 0.01) E.update(ra, t);
      out.autoplay = E.finish(ra).counts;
      /* 키보드 ←/→ */
      const rk = E.createRun({ bpm: 120, duration: 6, notes: [{ t: 2, lane: 4, w: 2, type: 'flick', dir: 'left' }] });
      out.keyOk = E.hitFlick(rk, 2.0, 'left').judge;
      const rk2 = E.createRun({ bpm: 120, duration: 6, notes: [{ t: 2, lane: 4, w: 2, type: 'flick', dir: 'left' }] });
      out.keyWrong = E.hitFlick(rk2, 2.0, 'right').judge;
      /* peek — 판정 전에 플릭 노트를 알아본다 */
      const rp = E.createRun({ bpm: 120, duration: 6, notes: [{ t: 2, lane: 3, w: 2, type: 'flick', dir: 'left' }] });
      out.peek = E.peekHitAt(rp, 3.5, 2.0, { fuzzy: 1 });
      out.peekState = rp.state[0];
      /* 일반 탭 노트에는 flick 표시가 없다 */
      const rt = E.createRun({ bpm: 120, duration: 6, notes: [{ t: 2, lane: 3, w: 2, type: 'tap' }] });
      const rr = E.hit(rt, 3, 2.0, {});
      out.tapNote = { j: rr.judge, flick: rr.flick };
      return out;
    }""")
    ck('플릭 정방향 + PERFECT 타이밍 → PERFECT', unit['okP']['j'] == 'perfect' and unit['okP']['flick'] == 'ok' and unit['okP']['ev'][0]['needDir'] == 'left', unit['okP'])
    ck('플릭 정방향 + GREAT/GOOD 타이밍 → 각각 GREAT/GOOD', unit['okG']['j'] == 'great' and unit['okGood']['j'] == 'good', (unit['okG'], unit['okGood']))
    ck('플릭을 그냥 탭하면 PERFECT 불가 — GOOD 상한(perfect/great 둘 다 GOOD)', unit['tapP']['j'] == 'good' and unit['tapG']['j'] == 'good' and unit['tapP']['flick'] == 'tap', (unit['tapP'], unit['tapG']))
    ck('플릭 오방향(반대) → MISS (타이밍이 PERFECT/GREAT/GOOD 여도 모두 MISS)', unit['wrongP']['j'] == 'miss' and unit['wrongG']['j'] == 'miss' and unit['wrongGood']['j'] == 'miss' and unit['wrongP']['flick'] == 'wrong', (unit['wrongP'], unit['wrongG'], unit['wrongGood']))
    ck('플릭 방향 없는 입력도 탭과 같다 — GOOD 상한', unit['tapNeg']['j'] == 'good', unit['tapNeg'])
    ck('한 노트는 정확히 1회 판정 — 오방향 MISS 뒤 다시 만져도 추가 판정 없음', unit['again']['hit'] is False and unit['again']['miss'] == 1 and unit['again']['perfect'] == 0 and unit['again']['total'] == 1, unit['again'])
    ck('자동 연주 — 플릭 노트도 방향대로 밀어 PERFECT', unit['autoplay']['perfect'] == 3 and unit['autoplay']['miss'] == 0, unit['autoplay'])
    ck('키보드 ←/→ — 정방향 PERFECT · 오방향 MISS', unit['keyOk'] == 'perfect' and unit['keyWrong'] == 'miss', (unit['keyOk'], unit['keyWrong']))
    ck('누르기 전에 플릭 노트를 알아본다(peek) — 아직 판정 전(state 0)', unit['peek']['hit'] and unit['peek']['type'] == 'flick' and unit['peek']['dir'] == 'left' and unit['peekState'] == 0, unit['peek'])
    ck('일반 탭 노트 판정에는 flick 표시가 없다', unit['tapNote']['j'] == 'perfect' and unit['tapNote']['flick'] is None, unit['tapNote'])

    # ── 5) 실브라우저 터치 — 정방향 PERFECT · 오방향 MISS · 탭 GOOD ──
    pg.click('#btnPlay')          # 사용자 클릭(오디오 컨텍스트 활성 · 타격음 검사용)
    time.sleep(0.5)
    notes = [
        {'t': 1.2, 'lane': 2, 'w': 2, 'type': 'flick', 'dir': 'left'},
        {'t': 2.0, 'lane': 7, 'w': 2, 'type': 'flick', 'dir': 'right'},
        {'t': 2.8, 'lane': 3, 'w': 2, 'type': 'flick', 'dir': 'left'},
        {'t': 3.6, 'lane': 6, 'w': 2, 'type': 'flick', 'dir': 'right'},
        {'t': 4.4, 'lane': 2, 'w': 2, 'type': 'flick', 'dir': 'left'},
    ]
    pg.evaluate("""(chart) => RHYTHM_APP.api.start('ep1', 'SONG', { chart: { notes: chart, bpm: 120, phase: 0, duration: 6.5, level: 3 }, preview: true, autoplay: false })""", notes)
    ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 10)
    ck('플릭 검사 플레이 시작', ok, pg.evaluate('RHYTHM_APP.api.state()'))
    ck('타이머 시작', ok, pg.evaluate('RHYTHM_APP.api.state()'))
    print('  (플릭 검사 플레이 시작)', flush=True)
    SWIPE = r"""async (o) => {
      const R = RHYTHM_APP.renderer, g = R.geom();
      const cv = document.getElementById('playCv');
      const y = (g.yN + g.yB) / 2;
      const lx = R.laneX(o.lane + 1, y);
      const p0 = RHYTHM_APP.api.toScreen(lx, y);
      const p1 = RHYTHM_APP.api.toScreen(lx + o.dx, y);
      const ev = (type, p) => cv.dispatchEvent(new PointerEvent(type, {
        pointerId: 31, clientX: p.x, clientY: p.y, bubbles: true, cancelable: true,
        pointerType: 'touch', isPrimary: true }));
      await new Promise(res => { const iv = setInterval(() => { const st = RHYTHM_APP.api.state(); if (st.playing && st.time >= o.t - 0.02) { clearInterval(iv); res(); } }, 1); });
      ev('pointerdown', p0);
      if (o.mode === 'drag') {
        await new Promise(r => setTimeout(r, 12));
        ev('pointermove', p1);
        await new Promise(r => setTimeout(r, 30));
        ev('pointermove', p1);                  /* 손을 떼기 전 계속 밀어도 중복 판정 없음 */
      } else {
        await new Promise(r => setTimeout(r, 28));
      }
      cv.dispatchEvent(new PointerEvent('pointerup', { pointerId: 31, clientX: (o.mode === 'drag' ? p1 : p0).x, clientY: p0.y, bubbles: true }));
      return true;
    }"""

    def do_swipe(note_t, lane, dx, mode, shot=None):
        pg.evaluate(SWIPE, {'t': note_t, 'lane': lane, 'dx': dx, 'mode': mode})
        time.sleep(0.07)
        hud = pg.inner_text('#hudJudge')
        st = pg.evaluate('() => RHYTHM_APP.api.state()')
        if shot:
            pg.screenshot(path=os.path.join(SHOTS, shot))
        return hud, st

    # ① 오방향(왼쪽 화살표 노트를 오른쪽으로) → MISS + ← 밀기
    hud, st = do_swipe(1.2, 2, 40, 'drag', 'B3-플릭-오방향-MISS.png')
    ck('실터치 — 오방향 플릭 → MISS · 콤보 0 · HUD "MISS ← 밀기"',
       st['counts']['miss'] == 1 and st['counts']['perfect'] == 0 and 'MISS' in hud and '← 밀기' in hud,
       (hud, st['counts']))
    ck('오방향 MISS — MISS 타격음(120Hz)', pg.evaluate("() => { const l = RHYTHM_APP.api.seLast(); return l && l.kind === 'miss'; }") is True)

    # ② 정방향(오른쪽 화살표 노트를 오른쪽으로) → PERFECT + 슬래시
    hud, st = do_swipe(2.0, 7, 40, 'drag', 'B2-플릭-정방향-PERFECT.png')
    fx = pg.evaluate("() => { const e = RHYTHM_APP.renderer.effects.filter(x => x.kind === 'hit').pop(); return e ? { type: e.ntype, judge: e.judge, dir: e.dir, flickOk: e.flickOk } : null; }")
    ck('실터치 — 정방향 플릭 → PERFECT · HUD PERFECT(방향 안내 없음)',
       st['counts']['perfect'] == 1 and 'PERFECT' in hud and '밀기' not in hud, (hud, st['counts']))
    ck('정방향 PERFECT — 플릭 네온 슬래시 효과(flickOk · 오른쪽 방향)', bool(fx) and fx['type'] == 'flick' and fx['judge'] == 'perfect' and fx['flickOk'] is True and fx['dir'] == 1, fx)

    # ③ 그냥 탭(왼쪽 화살표 노트를 누르기만) → GOOD + ← 밀기
    hud, st = do_swipe(2.8, 3, 0, 'tap', 'B4-플릭-탭-GOOD.png')
    fx = pg.evaluate("() => { const e = RHYTHM_APP.renderer.effects.filter(x => x.kind === 'hit').pop(); return e ? { type: e.ntype, judge: e.judge, flickOk: e.flickOk } : null; }")
    ck('실터치 — 플릭을 그냥 탭 → GOOD (PERFECT 아님) · HUD "GOOD ← 밀기"',
       st['counts']['good'] == 1 and st['counts']['perfect'] == 1 and 'GOOD' in hud and '← 밀기' in hud, (hud, st['counts']))
    ck('탭으로 낮춘 플릭은 방향 슬래시 없음(flickOk false)', bool(fx) and fx['judge'] == 'good' and fx['flickOk'] is False, fx)

    # ④ 정방향(오른쪽) → PERFECT · ⑤ 정방향(왼쪽) → PERFECT
    hud, st = do_swipe(3.6, 6, 40, 'drag')
    ck('실터치 — 오른쪽 플릭 정방향 → PERFECT 2', st['counts']['perfect'] == 2, (hud, st['counts']))
    hud, st = do_swipe(4.4, 2, -40, 'drag')
    ck('실터치 — 왼쪽 플릭 정방향 → PERFECT 3', st['counts']['perfect'] == 3, (hud, st['counts']))
    time.sleep(0.4)
    st_end = pg.evaluate('() => RHYTHM_APP.api.state()')
    c = st_end['counts']
    ck('플릭 5노트 — 정확히 5회 판정(PERFECT 3·GOOD 1·MISS 1, 중복·추가 MISS 0)',
       sum(c.values()) == 5 and c['perfect'] == 3 and c['good'] == 1 and c['miss'] == 1, c)
    pg.evaluate('() => RHYTHM_APP.api.quit()')
    time.sleep(0.3)

    # ── 6) 키보드 ←/→ E2E + 자동 연주 결과(플릭 포함 S+) ──
    pg.evaluate("""() => RHYTHM_APP.api.start('ep1', 'SONG', { chart: { notes: [{ t: 1.0, lane: 4, w: 2, type: 'flick', dir: 'right' }], bpm: 120, phase: 0, duration: 3.5, level: 2 }, preview: true, autoplay: false })""")
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 8)
    pg.evaluate("""async () => {
      await new Promise(res => { const iv = setInterval(() => { const st = RHYTHM_APP.api.state(); if (st.playing && st.time >= 0.985) { clearInterval(iv); res(); } }, 1); });
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }));
      window.dispatchEvent(new KeyboardEvent('keyup', { key: 'ArrowRight' }));
    }""")
    time.sleep(0.15)
    kst = pg.evaluate('() => RHYTHM_APP.api.state()')
    ck('PC 키보드 → 키 — 플릭 정방향 PERFECT', kst['counts']['perfect'] == 1, kst['counts'])
    pg.evaluate('() => RHYTHM_APP.api.quit()')
    time.sleep(0.3)

    pg.evaluate("""() => RHYTHM_APP.api.start('ep1', 'SONG', { chart: { notes: [
        { t: 1.0, lane: 2, w: 2, type: 'flick', dir: 'left' },
        { t: 1.8, lane: 7, w: 2, type: 'flick', dir: 'right' },
        { t: 2.6, lane: 4, w: 2, type: 'tap' },
        { t: 3.4, lane: 6, w: 2, type: 'flick', dir: 'right' }], bpm: 120, phase: 0, duration: 4.5, level: 2 }, preview: true, autoplay: true })""")
    okr = wait_for(lambda: pg.is_visible('#scr-result'), 16)
    if okr:
        res = pg.evaluate("() => RHYTHM_APP.api.state().result")
        ck('자동 연주(미리보기) — 플릭 포함 곡도 S+ · 1,000,000 · ALL PERFECT',
           res and res['rank'] == 'S+' and res['score'] == 1000000 and res['counts']['perfect'] == 4, res and res['counts'])
    else:
        ck('자동 연주(미리보기) — 결과 화면 표시', False)
    pg.click('#btnToSongs')
    time.sleep(0.4)

    # ── 7) 좌우 균형 배치 화면 스크린샷 ──
    pg.evaluate("() => RHYTHM_APP.api.start('dance03', 'SONG', { preview: true, autoplay: true })")
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 10)
    T = pg.evaluate("""() => {
      const P = RHYTHM_APP.P, la = P.lookAhead * 0.9;
      let bestT = -1;
      for (let T = 1.5; T <= 40; T += 0.1) {
        let l = 0, r = 0;
        for (const n of P.chart.notes) { if (n.t < T || n.t > T + la) continue; if (n.lane + 1 < 6) l++; else r++; }
        if (l >= 3 && r >= 3) { bestT = T; break; }
      }
      return bestT;
    }""")
    ok_bal = T > 0 and wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['time'] >= T, 48, 0.05)
    v = pg.evaluate("""() => {
      const P = RHYTHM_APP.P;
      let l = 0, r = 0;
      for (const n of P.chart.notes) { const q = (n.t - P.time) / P.lookAhead; if (q < 0 || q > 0.92) continue; if (n.lane + 1 < 6) l++; else r++; }
      return { l: l, r: r, t: Math.round(P.time * 100) / 100 };
    }""")
    pg.screenshot(path=os.path.join(SHOTS, 'B1-좌우균형-플레이.png'))
    ck('좌우 균형 배치 화면 — 왼쪽·오른쪽 노트가 함께 보인다', ok_bal and v['l'] >= 3 and v['r'] >= 3, (T, v))
    pg.evaluate('() => RHYTHM_APP.api.quit()')
    errs2 = [e for e in errs if 'PAGEERROR' in e]
    ck('균형·플릭 검사 중 스크립트 오류 없음', len(errs2) == 0, errs2[:3])
    pg.context.close()


def run_sfxflick(br):
    """판정별 타격음 차별화 + 플릭 최소 간격 (2026-12-22 정석호 님 지시).
    · 판정별 타격음: PERFECT(가장 밝고 높은 차임) > GREAT > GOOD > BAD > MISS(120Hz) 가
      주파수·파형·구성으로 뚜렷하게 다르고, 크리티컬·플릭 PERFECT 도 같은 밝은 계열
    · 기존 13곡 + 공개 예시곡: 이웃 플릭 간격 ≥ 0.75초 · 위반 0 · 노트 4963·플릭 480/
      w=2·좌우 균형·연속 ≤4·12노트 창 ≤8·겹침 0·클라이맥스 63쌍 유지
    · 엔진 sanitizeNotes/normalizeChart: 앞 플릭과 0.75초 미만인 뒤 플릭을 탭으로
      (노트 수·자리·시각·쌍 유지, 방향 지움, 두 번 돌려도 그대로)
    · 자동 생성기(analyze→generate): 새 곡도 플릭 간격 ≥ 0.75초
    · 실브라우저 Web Audio: 실제 재생 경로(sfx)가 판정마다 그 주파수로 울리고,
      타격음 끔(se=0)이면 올리지 않는다
    """
    print('\n[타격음·플릭간격] 판정별 타격음 차별화 + 플릭 최소 간격 검사', flush=True)
    pg, errs = new_page(br, 892, 412, mobile=True)
    pg.add_init_script(r"""
      (function(){
        window.__osc = [];
        var AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return;
        var orig = AC.prototype.createOscillator;
        AC.prototype.createOscillator = function() {
          var o = orig.call(this);
          var rec = { f: [], type: '' };
          window.__osc.push(rec);
          try {
            var origSet = o.frequency.setValueAtTime.bind(o.frequency);
            o.frequency.setValueAtTime = function(v, t) { rec.f.push(Math.round(v * 10) / 10); return origSet(v, t); };
            Object.defineProperty(o, 'type', { configurable: true,
              get: function(){ return rec.type || 'sine'; }, set: function(v){ rec.type = v; } });
          } catch (e) {}
          return o;
        };
      })();
    """)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.4)

    # ── 1) sePlan 단위 — 판정별 주파수·파형·구성 ──
    sp = pg.evaluate("""() => {
      const api = RHYTHM_APP.api;
      const pl = (k, t) => api.sePlan(k, t);
      const fs = p => p.filter(x => x.f && !x.noise).map(x => x.f);
      const nz = p => { const n = p.filter(x => x.noise); return n.length ? n[0].f2 : 0; };
      const kinds = ['perfect', 'great', 'good', 'bad', 'miss'];
      const main = {}; kinds.forEach(k => { main[k] = fs(pl(k, 'tap'))[0]; });
      const plans = { perf: pl('perfect', 'tap'), crit: pl('perfect', 'critical'), flick: pl('perfect', 'flick'),
        great: pl('great', 'tap'), good: pl('good', 'tap'), bad: pl('bad', 'tap'), miss: pl('miss', 'tap'), empty: pl('empty', '') };
      const sumG = p => p.reduce((a, x) => a + (x.g || 0), 0);
      const a = pl('perfect', 'tap'); a[0].f = 1;
      const fresh = pl('perfect', 'tap')[0].f === 1760;
      return {
        main: main, waves: Object.fromEntries(kinds.map(k => [k, pl(k, 'tap').map(x => x.w || ('n' + x.f2))])),
        maxf: Object.fromEntries(Object.keys(plans).map(k => [k, Math.max.apply(null, fs(plans[k]))])),
        nz: { perf: nz(plans.perf), crit: nz(plans.crit), flick: nz(plans.flick), great: nz(plans.great) },
        crit: fs(plans.crit), flick: fs(plans.flick), perf: fs(plans.perf),
        miss: fs(plans.miss), greatFlick: fs(pl('great', 'flick')), greatTap: fs(plans.great),
        sumG: Object.fromEntries(Object.keys(plans).map(k => [k, Math.round(sumG(plans[k]) * 1000) / 1000])),
        maxDur: Math.max.apply(null, Object.values(plans).flat().map(x => x.d)),
        fresh: fresh, emptyMax: Math.max.apply(null, fs(plans.empty)),
        shapes: [['perfect', 'tap'], ['great', 'tap'], ['good', 'tap'], ['bad', 'tap'], ['miss', 'tap'], ['empty', '']]
          .map(k => JSON.stringify(pl(k[0], k[1]).map(x => x.noise ? 'n' + x.f2 : x.f + '/' + x.w)))
      };
    }""")
    ck('판정별 주파수 — PERFECT(1760Hz) > GREAT(1318.5) > GOOD(880) > BAD(415.3) > MISS(120)',
       sp['main']['perfect'] == 1760 and sp['main']['great'] == 1318.5 and sp['main']['good'] == 880
       and sp['main']['bad'] == 415.3 and sp['main']['miss'] == 120, sp['main'])
    ck('PERFECT 가 가장 밝다 — 최고음 3520Hz + 6.5kHz 반짝임 · GREAT/GOOD/BAD 는 그보다 낮고 단순',
       sp['maxf']['perf'] >= 3500 and sp['nz']['perf'] >= 6500 and sp['maxf']['great'] < 2500
       and sp['maxf']['good'] < 1000 and sp['maxf']['bad'] < 500 and sp['nz']['great'] == 0, sp['maxf'])
    ck('크리티컬 PERFECT 는 4186Hz 반짝임 추가 · 플릭 PERFECT 도 같은 밝은 계열(1760+2637+3520)',
       max(sp['crit']) >= 4186 and sp['nz']['crit'] >= 7000 and sp['flick'][:3] == sp['perf'][:3]
       and sp['nz']['flick'] >= 7000, (sp['crit'], sp['flick'], sp['nz']))
    ck('파형 — PERFECT/GREAT/GOOD 트라이앵글 · BAD 사각파 · MISS 톱니파 · 판정 4종+빈 레인 모두 다른 소리',
       sp['waves']['perfect'][0] == 'triangle' and sp['waves']['great'][0] == 'triangle'
       and sp['waves']['good'][0] == 'triangle' and sp['waves']['bad'][0] == 'square'
       and sp['waves']['miss'][0] == 'sawtooth' and sp['emptyMax'] < 880
       and len(set(sp['shapes'])) == 6, (sp['waves'], sp['shapes']))
    ck('GREAT 판정은 플릭이어도 GREAT 소리 · sePlan 은 매번 새 복사본 · 합산 gain ≤ 0.6 · 길이 ≤ 0.2초',
       sp['greatFlick'] == sp['greatTap'] and sp['fresh'] and all(v <= 0.6 for v in sp['sumG'].values())
       and sp['maxDur'] <= 0.2, (sp['greatFlick'], sp['fresh'], sp['sumG'], sp['maxDur']))

    # ── 2) 기존 13곡 + 공개 예시곡 — 플릭 최소 간격과 불변식 ──
    charts = pg.evaluate("""() => {
      const E = RHYTHM_ENGINE;
      function metrics(notes) {
        const n = notes.length; let L = 0, cur = 0, prev = null, mx = 0, worst = 0;
        for (let i = 0; i < n; i++) {
          const side = notes[i].lane + 1 < 6; if (side) L++;
          const s = side ? 'L' : 'R'; cur = (s === prev) ? cur + 1 : 1; prev = s; if (cur > mx) mx = cur;
          if (i >= 11) { let l = 0; for (let j = i - 11; j <= i; j++) if (notes[j].lane + 1 < 6) l++; worst = Math.max(worst, l, 12 - l); }
        }
        return { leftPct: Math.round(L * 1000 / Math.max(1, n)) / 10, maxStreak: mx, worst12: worst };
      }
      return RHYTHM_CHARTS.songs.map(s => {
        const notes = s.charts.SONG.notes, m = metrics(notes);
        return Object.assign({ id: s.id, notes: notes.length, flicks: notes.filter(x => x.type === 'flick').length,
          minGap: E.minFlickGap(notes), viol: E.flickViolations(notes).length,
          overlaps: E.findOverlaps(notes).length, pairs: E.pairList(notes).length,
          badW: notes.filter(x => x.w !== 2).length, badDir: notes.filter(x => x.type === 'flick' && !x.dir).length }, m);
      });
    }""")
    print('   13곡 플릭 최소 간격:', json.dumps({c['id']: c['minGap'] for c in charts}, ensure_ascii=False), flush=True)
    print('   13곡 플릭 수(→탭 변환 후):', json.dumps({c['id']: c['flicks'] for c in charts}, ensure_ascii=False), flush=True)
    ck('13곡 — 모든 곡 플릭 위반 0 · 이웃 플릭 최소 간격 ≥ 0.75초',
       all(c['viol'] == 0 and c['minGap'] >= 0.75 - 1e-9 for c in charts),
       [(c['id'], c['minGap'], c['viol']) for c in charts if c['viol'] or c['minGap'] < 0.75 - 1e-9])
    ck('13곡 — 노트 4963·플릭 480 (flick→tap 변환·클라이맥스 X쌍 전환 반영) · w=2 · 방향 있는 플릭만',
       sum(c['notes'] for c in charts) == 4963 and sum(c['flicks'] for c in charts) == 480
       and all(c['badW'] == 0 and c['badDir'] == 0 for c in charts),
       (sum(c['notes'] for c in charts), sum(c['flicks'] for c in charts)))
    ck('13곡 — 겹침 0 · 클라이맥스 63쌍 · 좌우 45~55% · 연속 ≤4 · 12창 ≤8 유지',
       all(c['overlaps'] == 0 and 45 <= c['leftPct'] <= 55 and c['maxStreak'] <= 4 and c['worst12'] <= 8 for c in charts)
       and sum(c['pairs'] for c in charts) == 63,
       [(c['id'], c['overlaps'], c['leftPct'], c['maxStreak'], c['worst12']) for c in charts if c['overlaps'] or not 45 <= c['leftPct'] <= 55][:3])

    pub = pg.evaluate("""async () => {
      const E = RHYTHM_ENGINE;
      const d = await (await fetch('charts/public/pub-dance03.json')).json();
      const notes = d.chart.notes;
      return { notes: notes.length, flicks: notes.filter(x => x.type === 'flick').length,
        minGap: E.minFlickGap(notes), viol: E.flickViolations(notes).length,
        overlaps: E.findOverlaps(notes).length, badW: notes.filter(x => x.w !== 2).length };
    }""")
    ck('공개 예시곡 — 플릭 37 · 위반 0 · 최소 간격 ≥ 0.75초 · 노트 334·겹침 0·w=2',
       pub['notes'] == 334 and pub['flicks'] == 37 and pub['viol'] == 0 and pub['minGap'] >= 0.75 - 1e-9
       and pub['overlaps'] == 0 and pub['badW'] == 0, pub)

    # ── 3) 엔진 sanitizeNotes / normalizeChart — 가까운 플릭을 탭으로 ──
    eng = pg.evaluate("""() => {
      const E = RHYTHM_ENGINE;
      const raw = [
        { t: 1.0, lane: 2, w: 2, type: 'flick', dir: 'left' },
        { t: 1.4, lane: 6, w: 2, type: 'flick', dir: 'right' },
        { t: 2.2, lane: 3, w: 2, type: 'flick', dir: 'left' },
        { t: 2.9, lane: 8, w: 2, type: 'flick', dir: 'right' },
        { t: 4.0, lane: 1, w: 2, type: 'flick', dir: 'left', pair: 1 },
        { t: 4.0, lane: 7, w: 2, type: 'flick', dir: 'right', pair: 1 }
      ];
      const snapshot = JSON.stringify(raw);
      const violBefore = E.flickViolations(raw).length;
      const out = E.sanitizeNotes(raw);
      const again = E.sanitizeNotes(out);
      const norm = E.normalizeChart({ bpm: 120, duration: 6, notes: JSON.parse(snapshot) });
      return {
        unchanged: JSON.stringify(raw) === snapshot,
        n: out.length, types: out.map(x => x.type), dirs: out.map(x => x.dir || ''),
        flickToTap: out.flickToTap, againConv: again.flickToTap || 0,
        same: JSON.stringify(Array.from(out)) === JSON.stringify(Array.from(again)),
        minGap: E.minFlickGap(out), viol: E.flickViolations(out).length, violBefore: violBefore,
        pairs: E.pairList(out).length, dropped: out.dropped || 0, moved: out.moved || 0,
        normTypes: norm.notes.map(x => x.type), normN: norm.notes.length, valid: E.validateChart(norm).ok,
        noDirOnTap: out.every(x => x.type !== 'tap' || x.dir == null)
      };
    }""")
    ck('엔진 — 0.75초 미만 뒤 플릭을 탭으로(1.4s·2.9s·동시쌍 두 번째) · 노트 6개·자리·시각 그대로',
       eng['types'] == ['flick', 'tap', 'flick', 'tap', 'flick', 'tap'] and eng['n'] == 6 and eng['flickToTap'] == 3
       and eng['dropped'] == 0 and eng['moved'] == 0 and eng['unchanged'], (eng['types'], eng['flickToTap']))
    ck('엔진 — 탭으로 바뀐 노트는 방향 표시 제거 · 동시쌍 유지 · 플릭 위반 0 · 최소 간격 ≥ 0.75',
       eng['noDirOnTap'] and eng['pairs'] == 1 and eng['viol'] == 0 and eng['minGap'] >= 0.75 - 1e-9
       and eng['violBefore'] >= 3, eng)
    ck('엔진 — 두 번 정리해도 그대로(멱등) · normalizeChart 도 같은 규칙(6노트·유효)',
       eng['same'] and eng['againConv'] == 0 and eng['normN'] == 6 and eng['normTypes'] == eng['types'] and eng['valid'],
       (eng['againConv'], eng['normTypes']))

    # ── 4) 자동 생성기 — 새로 만든 곡도 빠른 플릭 연속 없음 ──
    gen = pg.evaluate("""() => {
      const A = RHYTHM_ANALYZER, E = RHYTHM_ENGINE, out = [];
      function synth(dur, bpm) {
        const sr = 22050, n = Math.floor(dur * sr), pcm = new Float32Array(n), beat = 60 / bpm;
        for (let k = 0; k * beat < dur; k++) {
          const t0 = Math.floor(k * beat * sr);
          for (let j = 0; j < 900 && t0 + j < n; j++) { const env = Math.exp(-j / 180); pcm[t0 + j] += 0.8 * env * Math.sin(2 * Math.PI * 60 * j / sr) + 0.25 * env * (Math.random() * 2 - 1); }
        }
        let v = 0;
        while (v * 0.28 + 0.2 < dur) {
          const tt = v * 0.28 + 0.05 + (v % 3) * 0.07; if (tt + 0.2 > dur) break;
          const s0 = Math.floor(tt * sr), len = Math.floor(0.18 * sr), f0 = 220 * Math.pow(2, ((v * 7) % 12) / 12);
          for (let q = 0; q < len && s0 + q < n; q++) { const en = Math.min(1, q / (0.01 * sr)) * Math.min(1, (len - q) / (0.03 * sr)); const ph = 2 * Math.PI * f0 * q / sr; pcm[s0 + q] += en * (0.30 * Math.sin(ph) + 0.18 * Math.sin(2 * ph) + 0.10 * Math.sin(3 * ph)); }
          v++;
        }
        return pcm;
      }
      for (const [bpm, seed] of [[125, 7403], [150, 33], [160, 91]]) {
        const Aa = A.analyze(synth(32, bpm), 22050, {});
        const c = A.generate(Aa, 'SONG', { seed: seed });
        const nc = E.normalizeChart(c);
        out.push({ bpm: bpm, seed: seed, notes: c.notes.length, flicks: c.notes.filter(x => x.type === 'flick').length,
          minGap: E.minFlickGap(c.notes), viol: E.flickViolations(c.notes).length,
          violN: E.flickViolations(nc.notes).length, overlaps: E.findOverlaps(nc.notes).length });
      }
      return out;
    }""")
    print('   생성기 합성곡 플릭 간격:', json.dumps([(g['bpm'], g['flicks'], g['minGap'], g['viol']) for g in gen], ensure_ascii=False), flush=True)
    ck('자동 생성기 — 합성곡 3개 모두 플릭 위반 0 · 간격 ≥ 0.75초 · 플릭 있음 · 겹침 0',
       all(g['viol'] == 0 and g['violN'] == 0 and g['flicks'] >= 1 and g['minGap'] >= 0.75 - 1e-9 and g['overlaps'] == 0 for g in gen), gen)

    # ── 5) 실브라우저 Web Audio — 실제 재생 경로가 판정별 주파수로 울린다 ──
    pg.click('#btnPlay')
    time.sleep(0.5)
    pg.evaluate("() => RHYTHM_APP.api.quit()")
    time.sleep(0.3)
    se_state = pg.evaluate("() => RHYTHM_APP.api.se()")
    ck('오디오 컨텍스트 실행 중(running) — 실제 타격음 재생 가능', se_state.get('ctx') == 'running', se_state.get('ctx'))

    base_counts = pg.evaluate('() => RHYTHM_APP.api.seCounts()')
    pg.evaluate("() => { window.__osc.length = 0; }")
    pg.evaluate("""() => RHYTHM_APP.api.start('ep1', 'SONG', { chart: { notes: [
        { t: 1.0, lane: 2, w: 2, type: 'tap' },
        { t: 1.8, lane: 8, w: 2, type: 'critical' },
        { t: 2.6, lane: 3, w: 2, type: 'flick', dir: 'left' },
        { t: 3.4, lane: 6, w: 2, type: 'long', to: 3.9, curve: 0, endLane: 6 },
        { t: 4.6, lane: 1, w: 2, type: 'tap' }],
        bpm: 120, phase: 0, duration: 6.0, level: 2 }, preview: true, autoplay: true })""")
    okr = wait_for(lambda: pg.is_visible('#scr-result'), 16)
    osc = pg.evaluate('() => window.__osc.map(x => ({ f: x.f, type: x.type }))')
    counts = pg.evaluate('() => RHYTHM_APP.api.seCounts()')
    delta = {k: counts.get(k, 0) - base_counts.get(k, 0) for k in counts}
    allf = [x['f'][0] for x in osc if x['f']]
    tri1760 = [x for x in osc if x['f'] and x['f'][0] == 1760 and x['type'] == 'triangle']
    ck('자동 연주 실제 재생 — PERFECT(1760) · 크리티컬(4186) · 플릭(3520) 주파수가 실제로 울림',
       okr and 1760 in allf and 2637 in allf and 3520 in allf and 4186 in allf and 1318.5 not in allf and 120 not in allf,
       (okr, sorted(set(allf))))
    ck('실제 재생 — 판정별로 소리가 갈린다(perfect 4 = 탭2·롱 머리·롱 꼬리 · critical 1 · flick 1 · 다른 판정 소리 없음)',
       delta.get('perfect') == 4 and delta.get('critical') == 1 and delta.get('flick') == 1
       and delta.get('great', 0) == 0 and delta.get('good', 0) == 0 and delta.get('bad', 0) == 0 and delta.get('miss', 0) == 0,
       delta)
    ck('실제 재생 — PERFECT 주인공 소리는 트라이앵글 파형', len(tri1760) >= 1, osc[:3])
    pg.click('#btnToSongs')
    time.sleep(0.4)

    # 판정별 수동 타격(great/good/bad/perfect) — 실제로 난 판정과 오실레이터 주파수가 그 판정의 sePlan 과 일치
    HIT_JS = r"""async (o) => {
      RHYTHM_APP.api.start('ep1', 'SONG', { chart: { notes: [{ t: 1.2, lane: 3, w: 2, type: 'tap' }],
        bpm: 120, phase: 0, duration: 3.0, level: 2 }, preview: true, autoplay: false });
      await new Promise(res => { const iv = setInterval(() => { const st = RHYTHM_APP.api.state();
        if (st.playing && st.time >= 1.2 + o.off) { clearInterval(iv); res(); } }, 1); });
      window.__osc.length = 0;
      const r = RHYTHM_APP.api.hitAt(4, 0.6);
      await new Promise(r2 => setTimeout(r2, 40));
      return { r: r, last: RHYTHM_APP.api.seLast(), osc: window.__osc.map(x => x.f) };
    }"""
    achieved = {}
    for kind, off in [('perfect', 0.0), ('great', 0.082), ('good', 0.128), ('bad', 0.185)]:
        got = pg.evaluate(HIT_JS, {'off': off})
        time.sleep(0.1)
        pg.evaluate("() => RHYTHM_APP.api.quit()")
        time.sleep(0.25)
        plans = pg.evaluate("(o) => RHYTHM_APP.api.sePlan(o.kind, 'tap').filter(x => x.f).map(x => x.f)", {'kind': got['last']['kind'] if got['last'] else 'good'})
        oscf = [f[0] for f in got['osc'] if f]
        achieved[kind] = {'judge': got['last']['kind'] if got['last'] else None, 'osc': oscf, 'plan': plans}
    ck('실제 타격 — PERFECT·GREAT·GOOD·BAD 각각 그 판정의 주파수(1760 / 1318.5 / 880 / 415.3)로 울림',
       all(achieved[k]['judge'] == k and achieved[k]['osc'] == achieved[k]['plan'] and achieved[k]['osc'][0] == f for k, f in
           [('perfect', 1760), ('great', 1318.5), ('good', 880), ('bad', 415.3)]), achieved)

    # MISS — 놓친 노트는 120Hz 톱니파
    miss = pg.evaluate(r"""async () => {
      RHYTHM_APP.api.start('ep1', 'SONG', { chart: { notes: [{ t: 1.2, lane: 3, w: 2, type: 'tap' }],
        bpm: 120, phase: 0, duration: 3.0, level: 2 }, preview: true, autoplay: false });
      window.__osc.length = 0;
      await new Promise(res => { const iv = setInterval(() => { const st = RHYTHM_APP.api.state();
        if (st.playing && st.time >= 1.5) { clearInterval(iv); res(); } }, 1); });
      await new Promise(r2 => setTimeout(r2, 60));
      return { last: RHYTHM_APP.api.seLast(), osc: window.__osc.map(x => ({ f: x.f, type: x.type })) };
    }""")
    pg.evaluate("() => RHYTHM_APP.api.quit()")
    time.sleep(0.25)
    ck('실제 놓침 — MISS 120Hz 톱니파로 울림', miss['last'] and miss['last']['kind'] == 'miss'
       and any(x['f'] and x['f'][0] == 120 and x['type'] == 'sawtooth' for x in miss['osc']), miss)

    # 타격음 끄기(se=0) — 소리도 올리지 않고 횟수도 세지 않는다
    pg.evaluate("() => RHYTHM_APP.api.setSetting('se', 0)")
    before = pg.evaluate('() => RHYTHM_APP.api.seCounts()')
    got = pg.evaluate(HIT_JS, {'off': 0.0})
    time.sleep(0.1)
    pg.evaluate("() => RHYTHM_APP.api.quit()")
    time.sleep(0.25)
    after = pg.evaluate('() => RHYTHM_APP.api.seCounts()')
    pg.evaluate("() => RHYTHM_APP.api.setSetting('se', 0.7)")
    osc_off = [f for f in got['osc'] if f]
    ck('타격음 끔(se=0) — 오실레이터 0개 · 판정은 정상(PERFECT) · seCounts 그대로',
       got['r'] and got['r']['judge'] == 'perfect' and len(osc_off) == 0 and before == after, (got['r'], osc_off, before, after))

    errs2 = [e for e in errs if 'PAGEERROR' in e]
    ck('타격음·플릭 간격 검사 중 스크립트 오류 없음', len(errs2) == 0, errs2[:3])
    pg.context.close()


def run_xlongs(br):
    """클라이맥스 X자 쌍 롱노트 · 롱노트 물결 확대 · 노트 막대 디자인 (2026-12-22 3~5번 지시).
    · 물결 — 짧은 3~4칸 · 중간 5~7칸 · 긴 것(≥0.60초) 0↔10 끝에서 끝까지 (13곡+공개곡+생성기), [0,10] 클램프
    · X자 쌍 롱노트 — 0→10 / 10→0 같은 pair·같은 시각·클라이맥스 안, 13곡+공개곡 각 1쌍, 생성기 자동 삽입
    · 불변식 — 단발 동시치기 63쌍·플릭 간격 0.75초·겹침 0(X쌍 중앙 교차만 예외)·좌우 48~50%·연속 ≤4·12창 ≤8
    · 엔진 — sanitize 가 X쌍을 안 버림, 곡선 ±10 클램프 보존, 움직이는 롱노트 히트박스가 곡선 레인을 따라감
    · 멀티터치 — pointerId 2개로 X자 두 롱노트를 동시에 잡고 교차하며 끝까지 → 각자 독립 PERFECT,
      한 손 먼저 놓으면 그 노트만 실패하고 다른 롱노트는 계속 진행
    · 관전 중계 — 롱노트 endLane 이 실려 X쌍 두 리본이 관전에서도 같은 곡선으로 그려짐
    · 스크린샷 X1~X6 (가로 막대 디자인·끝→끝 롱노트·엄지 세로·플릭 간격·X자 쌍·교차 추적)
    """
    print('\n[롱노트 물결·X자] 막대 디자인 · 물결 끝→끝 · 클라이맥스 X쌍 · 멀티터치 교차 추적', flush=True)
    pg, errs = new_page(br, 892, 412, mobile=True)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.4)

    # ── 1) 13곡 데이터 — X자 쌍·물결 폭·불변식 ──
    M = r"""() => {
      const E = RHYTHM_ENGINE;
      function metrics(notes) {
        const n = notes.length; let L = 0, cur = 0, prev = null, mx = 0, worst = 0;
        for (let i = 0; i < n; i++) {
          const side = notes[i].lane + 1 < 6; if (side) L++;
          const s = side ? 'L' : 'R'; cur = (s === prev) ? cur + 1 : 1; prev = s; if (cur > mx) mx = cur;
          if (i >= 11) { let l = 0; for (let j = i - 11; j <= i; j++) if (notes[j].lane + 1 < 6) l++; worst = Math.max(worst, l, 12 - l); }
        }
        return { leftPct: Math.round(L * 1000 / Math.max(1, n)) / 10, maxStreak: mx, worst12: worst };
      }
      const songs = RHYTHM_CHARTS.songs.map(s => {
        const c = s.charts.SONG, notes = c.notes, cw = (c.gen || {}).climax || {};
        const xp = E.crossPairList(notes);
        const badWave = [];
        let nShort = 0, nMed = 0, nLong = 0, nEnd2End = 0;
        notes.forEach(n => {
          if (n.type !== 'long' || n.pair != null) return;
          const dd = n.to - n.t, dist = Math.abs(n.endLane - n.lane);
          const ok = dd < 0.45 ? (nShort++, dist >= 3 && dist <= 4)
            : (dd < 0.60 ? (nMed++, dist >= 5 && dist <= 7) : (nLong++, dist === 10 && (n.lane === 0 || n.lane === 10)));
          if (dd >= 0.60 && dist === 10) nEnd2End++;
          if (!ok || n.endLane < 0 || n.endLane > 10 || n.endLane !== n.lane + Math.round(n.curve || 0)) badWave.push([n.t, dd, n.lane, n.endLane]);
        });
        let rawCol = 0;
        for (let i = 0; i < notes.length; i++) for (let j = i + 1; j < notes.length; j++) if (E.collide(notes[i], notes[j])) rawCol++;
        const m = metrics(notes);
        const v = E.validateChart(c);
        const x0 = xp[0] || null;
        return { id: s.id, notes: notes.length, flicks: notes.filter(x => x.type === 'flick').length,
          singles: E.pairList(notes).length, xp: xp.length,
          xOk: !!x0 && x0.a.lane === 0 && x0.a.endLane === 10 && x0.b.lane === 10 && x0.b.endLane === 0
            && Math.abs(x0.a.t - x0.b.t) < 1e-6 && Math.abs(x0.a.to - x0.b.to) < 1e-6,
          xInClim: !!x0 && !!cw && cw.t0 - 0.01 <= x0.t && x0.to <= cw.t1 + 0.45,
          xT: x0 ? x0.t : 0, xTo: x0 ? x0.to : 0,
          badWave, nShort, nMed, nLong, nEnd2End, rawCol,
          ov: E.findOverlaps(notes).length, viol: E.simulViolations(notes).length,
          valid: v.ok, badW: notes.filter(x => x.w !== 2 || x.lane < 0 || x.lane > 10).length,
          badLong: notes.filter(x => x.type === 'long' && !(x.endLane >= 0 && x.endLane <= 10 && x.endLane === x.lane + Math.round(x.curve || 0))).length,
          flickViol: E.flickViolations(notes).length, minGap: E.minFlickGap(notes), ...m };
      });
      return { songs, total: songs.reduce((a, x) => a + x.notes, 0), flick: songs.reduce((a, x) => a + x.flicks, 0),
        singles: songs.reduce((a, x) => a + x.singles, 0), xp: songs.reduce((a, x) => a + x.xp, 0) };
    }"""
    mb = pg.evaluate(M)
    print('   13곡 X자 쌍 롱노트:', json.dumps({s['id']: [round(s['xT'], 2), round(s['xTo'], 2)] for s in mb['songs']}, ensure_ascii=False), flush=True)
    print('   13곡 롱노트 물결 (짧/중/긴·끝→끝):', json.dumps({s['id']: [s['nShort'], s['nMed'], s['nLong'], s['nEnd2End']] for s in mb['songs']}, ensure_ascii=False), flush=True)
    ck('13곡 — 클라이맥스마다 X자 쌍 롱노트 1쌍(0→10 · 10→0 · 같은 시각 · 클라이맥스 안)',
       mb['xp'] == 13 and all(s['xp'] == 1 and s['xOk'] and s['xInClim'] for s in mb['songs']),
       [(s['id'], s['xp'], s['xOk'], s['xInClim']) for s in mb['songs'] if not (s['xp'] == 1 and s['xOk'] and s['xInClim'])])
    ck('13곡 — 롱노트 물결: 짧은 3~4칸 · 중간 5~7칸 · 긴 것(≥0.60초)은 모두 0↔10 끝에서 끝까지',
       all(not s['badWave'] for s in mb['songs']) and all(s['nEnd2End'] >= 1 for s in mb['songs']),
       [(s['id'], s['badWave'][:2], s['nEnd2End']) for s in mb['songs'] if s['badWave'] or s['nEnd2End'] < 1])
    ck('13곡 — 노트 4963·플릭 480·단발 동시치기 63쌍 유지 · w=2 · 방향 있는 플릭 · 플릭 간격 ≥0.75초',
       mb['total'] == 4963 and mb['flick'] == 480 and mb['singles'] == 63
       and all(s['badW'] == 0 and s['flickViol'] == 0 for s in mb['songs']), (mb['total'], mb['flick'], mb['singles']))
    ck('13곡 — 겹침 0 (원시 collide 는 X쌍 13건만 의도된 교차) · 규칙 위반 0 · 유효 · 롱 끝레인 0~10',
       all(s['ov'] == 0 and s['viol'] == 0 and s['valid'] and s['badLong'] == 0 and s['rawCol'] == 1 for s in mb['songs']),
       [(s['id'], s['ov'], s['viol'], s['valid'], s['rawCol'], s['badLong']) for s in mb['songs'] if not (s['ov'] == 0 and s['viol'] == 0 and s['valid'] and s['rawCol'] == 1 and s['badLong'] == 0)])
    ck('13곡 — 좌우 균형 48~50.2% · 연속 같은 쪽 ≤4 · 12노트 창 ≤8 유지',
       all(48.0 <= s['leftPct'] <= 50.2 and s['maxStreak'] <= 4 and s['worst12'] <= 8 for s in mb['songs']),
       [(s['id'], s['leftPct'], s['maxStreak'], s['worst12']) for s in mb['songs'] if not (48.0 <= s['leftPct'] <= 50.2 and s['maxStreak'] <= 4 and s['worst12'] <= 8)])

    # ── 2) 공개 예시곡 ──
    pub = pg.evaluate("""async () => {
      const E = RHYTHM_ENGINE;
      const d = await (await fetch('charts/public/pub-dance03.json')).json();
      const notes = d.chart.notes, xp = E.crossPairList(notes), cw = (d.chart.gen || {}).climax || {};
      const badWave = [];
      let end2 = 0;
      notes.forEach(n => {
        if (n.type !== 'long' || n.pair != null) return;
        const dd = n.to - n.t, dist = Math.abs(n.endLane - n.lane);
        const ok = dd < 0.45 ? (dist >= 3 && dist <= 4) : (dd < 0.60 ? (dist >= 5 && dist <= 7) : (dist === 10));
        if (dd >= 0.60 && dist === 10) end2++;
        if (!ok) badWave.push([n.t, dd, n.lane, n.endLane]);
      });
      const x0 = xp[0] || null;
      return { notes: notes.length, flicks: notes.filter(x => x.type === 'flick').length, xp: xp.length,
        xOk: !!x0 && x0.a.lane === 0 && x0.a.endLane === 10 && x0.b.lane === 10 && x0.b.endLane === 0
          && Math.abs(x0.a.t - x0.b.t) < 1e-6 && Math.abs(x0.a.to - x0.b.to) < 1e-6,
        xInClim: !!x0 && !!cw.t0 && cw.t0 - 0.01 <= x0.t && x0.to <= cw.t1 + 0.45,
        badWave, end2, ov: E.findOverlaps(notes).length, viol: E.simulViolations(notes).length,
        flickViol: E.flickViolations(notes).length, minGap: E.minFlickGap(notes) };
    }""")
    ck('공개 예시곡 — X자 쌍 1쌍(클라이맥스 안) · 물결 규칙 위반 0 · 끝→끝 롱노트 · 겹침 0 · 플릭 37·간격 ≥0.75',
       pub['notes'] == 334 and pub['flicks'] == 37 and pub['xp'] == 1 and pub['xOk'] and pub['xInClim']
       and not pub['badWave'] and pub['end2'] >= 1 and pub['ov'] == 0 and pub['viol'] == 0
       and pub['flickViol'] == 0 and pub['minGap'] >= 0.75 - 1e-9, pub)

    # ── 3) 엔진 단위 — X쌍 예외 · sanitize 보존 · 곡선 ±10 · 움직이는 롱노트 히트박스 ──
    eng = pg.evaluate("""() => {
      const E = RHYTHM_ENGINE;
      const xa = { t: 1.0, lane: 0, w: 2, type: 'long', to: 1.7, curve: 10, endLane: 10, pair: 1 };
      const xb = { t: 1.0, lane: 10, w: 2, type: 'long', to: 1.7, curve: -10, endLane: 0, pair: 1 };
      const raw = JSON.stringify([xa, xb]);
      const out = E.sanitizeNotes([JSON.parse(JSON.stringify(xa)), JSON.parse(JSON.stringify(xb))]);
      const again = E.sanitizeNotes(out);
      const tapIn = E.sanitizeNotes([JSON.parse(JSON.stringify(xa)), JSON.parse(JSON.stringify(xb)), { t: 1.4, lane: 5, w: 2, type: 'tap' }]);
      const notX = E.sanitizeNotes([
        { t: 2.0, lane: 0, w: 2, type: 'long', to: 2.6, curve: 5, endLane: 5, pair: 2 },
        { t: 2.0, lane: 1, w: 2, type: 'long', to: 2.6, curve: 1, endLane: 2, pair: 2 }]);
      const nc = E.normalizeChart({ bpm: 120, duration: 4, notes: JSON.parse(raw) });
      const runM = E.createRun({ bpm: 120, duration: 4, notes: [JSON.parse(JSON.stringify(xa)), JSON.parse(JSON.stringify(xb))] });
      const hm = E.hitAt(runM, 3.8, 1.2, { fuzzy: 0.6 });   /* 1.20초(+200ms 창 안): 곡선 레인 ≈2.86~4.86 */
      return {
        n: out.length, xp: E.crossPairList(out).length, sp: E.pairList(out).length,
        ov: E.findOverlaps(out).length, viol: E.simulViolations(out).length, collideX: E.collide(out[0], out[1]),
        same: JSON.stringify(Array.from(out)) === JSON.stringify(Array.from(again)), conv2: again.flickToTap || 0,
        tapInN: tapIn.length, tapInDrop: tapIn.dropped || 0,
        notXLen: notX.length, notXXp: E.crossPairList(notX).length, notXPair: notX.filter(x => x.pair != null).length,
        ncN: nc.notes.length, ncEnds: nc.notes.map(x => x.endLane).sort((a, b) => a - b), ncCurves: nc.notes.map(x => x.curve).sort((a, b) => a - b),
        valid: E.validateChart(nc).ok,
        hitMoving: hm.hit && hm.idx === 0 && hm.type === 'long',
        laneMid: Math.round(E.longLaneAt(xa, 1.2) * 100) / 100, laneEnd: E.longLaneAt(xa, 2.0), laneClamp: E.longLaneAt({ type: 'long', lane: 8, to: 2, endLane: 12, t: 1 }, 3)
      };
    }""")
    ck('엔진 — X자 쌍은 sanitize 에서 살아남고(2노트·pair 유지) 정리 두 번도 그대로 · crossPairList 1',
       eng['n'] == 2 and eng['xp'] == 1 and eng['sp'] == 0 and eng['same'] and eng['conv2'] == 0, eng)
    ck('엔진 — X쌍 둘의 중앙 교차는 collide 참이지만 의도된 예외(겹침 0·동시치기 위반 0)',
       eng['collideX'] is True and eng['ov'] == 0 and eng['viol'] == 0, eng)
    ck('엔진 — X쌍 진행 중 다른 노트가 레인 안에 들어오면 sanitize 가 버린다(1개 드롭)',
       eng['tapInN'] == 2 and eng['tapInDrop'] == 1, eng)
    ck('엔진 — X자 모양이 아닌 롱노트 pair 는 쌍으로 안 인정(하나만 남음 · pair 지움)',
       eng['notXLen'] == 1 and eng['notXXp'] == 0 and eng['notXPair'] == 0, eng)
    ck('엔진 — normalizeChart 가 롱노트 곡선 ±10 을 보존(endLane 0·10, curve ±10) · 채보 유효',
       eng['ncN'] == 2 and eng['ncEnds'] == [0, 10] and eng['ncCurves'] == [-10, 10] and eng['valid'], eng)
    ck('엔진 — 움직이는 롱노트 히트박스: 머리 창 안에서 지금 곡선 레인(1.20초 → 2.86)을 누르면 잡힌다 · [0,10] 클램프',
       eng['hitMoving'] and eng['laneMid'] == 2.86 and eng['laneEnd'] == 10 and eng['laneClamp'] == 10, eng)

    # ── 4) 자동 생성기 — 물결 확대 + 클라이맥스 X자 쌍 + 플릭 간격 ──
    gen = pg.evaluate("""() => {
      const A = RHYTHM_ANALYZER, E = RHYTHM_ENGINE, out = [];
      function synth(dur, bpm) {
        const sr = 22050, n = Math.floor(dur * sr), pcm = new Float32Array(n), beat = 60 / bpm;
        for (let k = 0; k * beat < dur; k++) {
          const t0 = Math.floor(k * beat * sr);
          for (let j = 0; j < 900 && t0 + j < n; j++) { const env = Math.exp(-j / 180); pcm[t0 + j] += 0.8 * env * Math.sin(2 * Math.PI * 60 * j / sr) + 0.25 * env * (Math.random() * 2 - 1); }
        }
        let v = 0;
        while (v * 0.28 + 0.2 < dur) {
          const tt = v * 0.28 + 0.05 + (v % 3) * 0.07; if (tt + 0.2 > dur) break;
          const s0 = Math.floor(tt * sr), len = Math.floor(0.18 * sr), f0 = 220 * Math.pow(2, ((v * 7) % 12) / 12);
          for (let q = 0; q < len && s0 + q < n; q++) { const en = Math.min(1, q / (0.01 * sr)) * Math.min(1, (len - q) / (0.03 * sr)); const ph = 2 * Math.PI * f0 * q / sr; pcm[s0 + q] += en * (0.30 * Math.sin(ph) + 0.18 * Math.sin(2 * ph) + 0.10 * Math.sin(3 * ph)); }
          v++;
        }
        return pcm;
      }
      for (const [bpm, seed] of [[125, 7403], [150, 33], [160, 91]]) {
        const Aa = A.analyze(synth(32, bpm), 22050, {});
        const c = A.generate(Aa, 'SONG', { seed: seed });
        const nc = E.normalizeChart(c);
        const notes = c.notes, xp = E.crossPairList(notes), xpN = E.crossPairList(nc.notes);
        const badWave = [];
        notes.forEach(n => {
          if (n.type !== 'long' || n.pair != null) return;
          const dd = n.to - n.t, dist = Math.abs(n.endLane - n.lane);
          const ok = dd < 0.45 ? (dist >= 3 && dist <= 4) : (dd < 0.60 ? (dist >= 5 && dist <= 7) : (dist === 10));
          if (!ok) badWave.push([n.t, dd, n.lane, n.endLane]);
        });
        let L = 0, cur = 0, prev = null, mx = 0, worst = 0;
        for (let i = 0; i < notes.length; i++) { const s = notes[i].lane + 1 < 6 ? 'L' : 'R'; if (s === 'L') L++;
          cur = (s === prev) ? cur + 1 : 1; prev = s; mx = Math.max(mx, cur);
          if (i >= 11) { let l = 0; for (let j = i - 11; j <= i; j++) if (notes[j].lane + 1 < 6) l++; worst = Math.max(worst, l, 12 - l); } }
        const x0 = xp[0] || null;
        out.push({ bpm, notes: notes.length, leftPct: Math.round(L * 1000 / notes.length) / 10, mx, worst,
          badWave, xp: xp.length, xpN: xpN.length,
          xOk: !!x0 && x0.a.lane === 0 && x0.a.endLane === 10 && x0.b.lane === 10 && x0.b.endLane === 0 && Math.abs(x0.a.t - x0.b.t) < 1e-6,
          flicks: notes.filter(x => x.type === 'flick').length, flickViol: E.flickViolations(notes).length,
          ov: E.findOverlaps(nc.notes).length, viol: E.simulViolations(nc.notes).length, valid: E.validateChart(nc).ok });
      }
      return out;
    }""")
    print('   생성기 X쌍·물결:', json.dumps([(g['bpm'], g['xp'], g['xpN'], len(g['badWave']), g['leftPct'], g['mx'], g['worst']) for g in gen], ensure_ascii=False), flush=True)
    ck('생성기 — 합성곡 3개 모두 클라이맥스 X자 쌍 롱노트 + 물결 폭 규칙 + 겹침 0·위반 0·균형 45~55%·연속 ≤4·12창 ≤8·플릭 간격',
       all(g['xp'] == 1 and g['xpN'] == 1 and g['xOk'] and not g['badWave'] and g['ov'] == 0 and g['viol'] == 0
           and g['valid'] and 45 <= g['leftPct'] <= 55 and g['mx'] <= 4 and g['worst'] <= 8 and g['flickViol'] == 0 for g in gen), gen)

    # ── 5) 관전 중계 데이터 — 롱노트 endLane 까지 실려 두 X 리본이 보존 ──
    rl = pg.evaluate("""() => {
      const A = RHYTHM_APP.api, E = RHYTHM_ENGINE;
      const notes = RHYTHM_CHARTS.songs.filter(s => s.id === 'dance05')[0].charts.SONG.notes;
      const arr = A.relayArr(notes), back = A.relayNotes(arr);
      const longs = notes.filter(n => n.type === 'long'), bl = back.filter(n => n.type === 'long');
      const okAll = back.length === notes.length && bl.length === longs.length
        && longs.every((n, i) => bl[i].endLane === n.endLane && Math.abs(bl[i].to - n.to) <= 0.011);
      const xa = back.filter(n => n.type === 'long' && n.lane === 0 && n.endLane === 10).length;
      const xb = back.filter(n => n.type === 'long' && n.lane === 10 && n.endLane === 0).length;
      const xpBack = back.filter(n => n.xp === 1).length;
      return { n: notes.length, bn: back.length, longs: longs.length, bl: bl.length, okAll, xa, xb, xpBack,
        sample: arr.filter(a => a[3] === 1 && a[6] === 1).slice(0, 2) };
    }""")
    ck('관전 중계 — 모든 롱노트가 to·endLane 까지 그대로 전달(X쌍 0→10·10→0 두 리본 유지)',
       rl['bn'] == rl['n'] and rl['bl'] == rl['longs'] and rl['okAll'] and rl['xa'] >= 1 and rl['xb'] >= 1
       and rl['xpBack'] == 2 and len(rl['sample']) == 2 and all(len(s) == 7 and s[5] in (0, 10) for s in rl['sample']), rl)

    # ── 6) 멀티터치 — 두 손가락으로 X자 쌍 롱노트를 동시에 잡고 교차하며 완주 ──
    XC = [
        {'t': 1.2, 'lane': 0, 'w': 2, 'type': 'long', 'to': 2.0, 'curve': 10, 'endLane': 10, 'pair': 1},
        {'t': 1.2, 'lane': 10, 'w': 2, 'type': 'long', 'to': 2.0, 'curve': -10, 'endLane': 0, 'pair': 1},
    ]
    MT_JS = r"""(notes) => {
      window.__mt = { down: null, cross: null, done: null, minGap: 99, log: [] };
      RHYTHM_APP.api.start('ep1', 'SONG', { chart: { notes: notes, bpm: 120, phase: 0, duration: 3.4, level: 3 }, preview: true, autoplay: false });
      const R = RHYTHM_APP.renderer, cv = document.getElementById('playCv');
      const E = RHYTHM_ENGINE;
      const g = R.geom(); const y = (g.yN + g.yB) / 2;
      const pt = (laneF) => RHYTHM_APP.api.toScreen(R.laneX(laneF, y), y);
      const ev = (type, id, p) => cv.dispatchEvent(new PointerEvent(type, { pointerId: id, clientX: p.x, clientY: p.y, bubbles: true, cancelable: true, pointerType: 'touch', isPrimary: id === 41 }));
      const snap = () => {
        const P = RHYTHM_APP.P, st = RHYTHM_APP.api.state();
        return { state: Array.from(P.run.state), holds: Object.keys(P.holds || {}).sort().map(k => [Number(k), P.holds[k].idx]),
          counts: Object.assign({}, st.counts), time: Math.round(P.time * 100) / 100 };
      };
      const waitT = (tt) => new Promise(res => { const iv = setInterval(() => { const st = RHYTHM_APP.api.state(); if (st.playing && st.time >= tt) { clearInterval(iv); res(); } }, 1); });
      (async () => {
        await waitT(1.19);
        ev('pointerdown', 41, pt(1));      /* 왼쪽(0→10) 롱노트 */
        ev('pointerdown', 42, pt(11));     /* 오른쪽(10→0) 롱노트 */
        window.__mt.down = snap();
        const iv = setInterval(() => {
          const P = RHYTHM_APP.P, st = RHYTHM_APP.api.state();
          if (!P || st.time >= 2.03) {
            clearInterval(iv);
            window.__mt.done = snap();
            ev('pointerup', 41, pt(11)); ev('pointerup', 42, pt(1));
            return;
          }
          const n0 = P.chart.notes[0], n1 = P.chart.notes[1];
          const l0 = E.longLaneAt(n0, P.time), l1 = E.longLaneAt(n1, P.time);
          const gap = Math.abs((l0 + 1) - (l1 + 1));
          if (gap < window.__mt.minGap) window.__mt.minGap = gap;
          /* 두 손가락이 서로를 지나쳐 레인이 역전(l0 > l1)된 뒤 첫 순간을 교차 순간으로 잡는다 */
          if (!window.__mt.cross && l0 > l1 && gap <= 1.5) {
            window.__mt.cross = snap();
            window.__mt.gap = Math.round(gap * 100) / 100;
            window.__mt.lanes = [Math.round(l0 * 100) / 100, Math.round(l1 * 100) / 100];
            window.__mt.crossed = true;
          }
          ev('pointermove', 41, pt(l0 + 1)); ev('pointermove', 42, pt(l1 + 1));
        }, 16);
      })();
      return true;
    }"""
    pg.evaluate(MT_JS, XC)
    okd = wait_for(lambda: pg.evaluate('() => !!window.__mt && !!window.__mt.down'), 10, 0.02)
    down = pg.evaluate('() => window.__mt.down')
    okc = wait_for(lambda: pg.evaluate('() => !!window.__mt && !!window.__mt.cross'), 5, 0.02)
    pg.screenshot(path=os.path.join(SHOTS, 'X6-X자-두손가락-교차중.png'))
    okf = wait_for(lambda: pg.evaluate('() => !!window.__mt && !!window.__mt.done'), 8, 0.02)
    mt = pg.evaluate('() => ({ down: window.__mt.down, cross: window.__mt.cross, done: window.__mt.done, gap: window.__mt.gap, lanes: window.__mt.lanes, crossed: window.__mt.crossed, minGap: window.__mt.minGap })')
    time.sleep(0.25)
    st_end = pg.evaluate('() => RHYTHM_APP.api.state()')
    pg.evaluate('() => RHYTHM_APP.api.quit()')
    time.sleep(0.25)
    ck('멀티터치 — 두 손가락이 X쌍 두 롱노트를 각각 잡는다(상태 [1,1] · holds 41→0, 42→1)',
       okd and down and down['state'] == [1, 1] and down['holds'] == [[41, 0], [42, 1]] and sum(down['counts'].values()) == 2
       and down['counts'].get('miss', 0) == 0, (okd, down))
    ck('멀티터치 — 레인이 역전되는 교차 순간에도 pointerId 가 처음 잡은 노트를 유지(41→0, 42→1 · 상태 [1,1])',
       okc and mt['cross'] and mt['crossed'] is True and mt['cross']['holds'] == [[41, 0], [42, 1]]
       and mt['cross']['state'] == [1, 1] and mt['gap'] <= 1.5, mt)
    ck('멀티터치 — 교차하며 끝까지 밀면 두 롱노트 모두 정확히 완료(상태 [2,2] · PERFECT 2 · MISS 0)',
       okf and mt['done'] and mt['done']['state'] == [2, 2] and mt['done']['counts'].get('perfect', 0) == 2
       and mt['done']['counts'].get('miss', 0) == 0 and sum(st_end['counts'].values()) == 2, (okf, mt['done'], st_end['counts']))

    # 한 손을 먼저 놓으면 그 롱노트만 실패, 다른 손 롱노트는 계속 진행해 완주
    EARLY_JS = r"""(notes) => {
      window.__mt2 = {};
      RHYTHM_APP.api.start('ep1', 'SONG', { chart: { notes: notes, bpm: 120, phase: 0, duration: 3.4, level: 3 }, preview: true, autoplay: false });
      const R = RHYTHM_APP.renderer, cv = document.getElementById('playCv');
      const g = R.geom(); const y = (g.yN + g.yB) / 2;
      const pt = (laneF) => RHYTHM_APP.api.toScreen(R.laneX(laneF, y), y);
      const ev = (type, id, p) => cv.dispatchEvent(new PointerEvent(type, { pointerId: id, clientX: p.x, clientY: p.y, bubbles: true, cancelable: true, pointerType: 'touch', isPrimary: id === 51 }));
      const snap = () => { const P = RHYTHM_APP.P, st = RHYTHM_APP.api.state();
        return { state: Array.from(P.run.state), holds: Object.keys(P.holds || {}).sort().map(k => [Number(k), P.holds[k].idx]),
          counts: Object.assign({}, st.counts), breaks: P.run.breaks, combo: P.run.combo }; };
      const waitT = (tt) => new Promise(res => { const iv = setInterval(() => { const st = RHYTHM_APP.api.state(); if (st.playing && st.time >= tt) { clearInterval(iv); res(); } }, 1); });
      (async () => {
        await waitT(1.19);
        ev('pointerdown', 51, pt(1)); ev('pointerdown', 52, pt(11));
        window.__mt2.both = snap();
        await new Promise(r => setTimeout(r, 260));
        ev('pointerup', 51, pt(4));        /* 왼쪽(0→10)만 먼저 손을 뗀다 — 끝보다 0.5초 이상 빠름 */
        await new Promise(r => setTimeout(r, 40));
        window.__mt2.afterUp = snap();
        await waitT(2.05);
        window.__mt2.final = snap();
        ev('pointerup', 52, pt(11));
      })();
      return true;
    }"""
    pg.evaluate(EARLY_JS, XC)
    oke = wait_for(lambda: pg.evaluate('() => !!window.__mt2 && !!window.__mt2.final'), 10, 0.02)
    mt2 = pg.evaluate('() => window.__mt2')
    pg.evaluate('() => RHYTHM_APP.api.quit()')
    time.sleep(0.25)
    ck('멀티터치 — 한 손 먼저 놓기: 그 롱노트(51→0)만 꼬리 MISS(콤보 끊김), 다른 롱노트(52→1)는 계속 진행해 완주',
       oke and mt2['both']['holds'] == [[51, 0], [52, 1]] and mt2['both']['state'] == [1, 1]
       and mt2['afterUp']['state'] == [2, 1] and mt2['afterUp']['breaks'] == 1 and mt2['afterUp']['combo'] == 0
       and mt2['afterUp']['holds'] == [[52, 1]]
       and mt2['final']['state'] == [2, 2] and mt2['final']['breaks'] == 1
       and mt2['final']['counts'].get('perfect', 0) == 2 and mt2['final']['counts'].get('miss', 0) == 0, (oke, mt2))

    # ── 7) 스크린샷 — 가로 막대 디자인 · 플릭 간격 · X자 쌍 · 엄지 세로 · 끝→끝 롱노트 ──
    def freeze_shot(name, T_js, chart, speed=None):
        if speed:
            pg.evaluate("(v) => RHYTHM_APP.api.setSetting('speed', v)", speed)
        pg.evaluate("""(c) => RHYTHM_APP.api.start('ep1', 'SONG', { chart: { notes: c, bpm: 120, phase: 0, duration: 4.2, level: 3 }, preview: true, autoplay: false })""", chart)
        wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 10, 0.05)
        T = pg.evaluate(T_js)
        ok = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['time'] >= T, 12, 0.02)
        pg.evaluate('() => RHYTHM_APP.api.pause()')
        time.sleep(0.12)
        pg.evaluate("() => { const el = document.getElementById('pause'); if (el) el.classList.add('hidden'); }")
        time.sleep(0.05)
        pg.screenshot(path=os.path.join(SHOTS, name))
        pg.evaluate('() => RHYTHM_APP.api.quit()')
        if speed:
            pg.evaluate("() => RHYTHM_APP.api.setSetting('speed', 4)")
        time.sleep(0.25)
        return ok

    design = [
        {'t': 1.10, 'lane': 1, 'w': 2, 'type': 'tap'},
        {'t': 1.30, 'lane': 7, 'w': 2, 'type': 'critical'},
        {'t': 1.50, 'lane': 4, 'w': 2, 'type': 'flick', 'dir': 'left'},
        {'t': 1.72, 'lane': 9, 'w': 2, 'type': 'tap'},
        {'t': 1.90, 'lane': 2, 'w': 2, 'type': 'long', 'to': 2.32, 'curve': 7, 'endLane': 9},
    ]
    ok1 = freeze_shot('X1-막대디자인-가로.png', "() => { const P = RHYTHM_APP.P; return 1.10 - 0.08 * P.lookAhead; }", design)
    ck('스크린샷 X1 — 가로모드 막대 디자인(탭·크리티컬·플릭·롱)', ok1, ok1)

    flickchart = [
        {'t': 1.5, 'lane': 2, 'w': 2, 'type': 'flick', 'dir': 'left'},
        {'t': 1.9, 'lane': 9, 'w': 2, 'type': 'tap'},
        {'t': 2.3, 'lane': 7, 'w': 2, 'type': 'flick', 'dir': 'right'},
        {'t': 2.7, 'lane': 5, 'w': 2, 'type': 'tap'},
        {'t': 3.1, 'lane': 3, 'w': 2, 'type': 'flick', 'dir': 'left'},
    ]
    ok4 = freeze_shot('X4-플릭간격-디자인.png', "() => { const P = RHYTHM_APP.P; return 1.5 - 0.02 * P.lookAhead; }", flickchart, speed=1.5)
    ck('스크린샷 X4 — 플릭 화살표 간격(0.8초 이상)·디자인', ok4, ok4)

    xchart = [
        {'t': 1.9, 'lane': 0, 'w': 2, 'type': 'long', 'to': 2.7, 'curve': 10, 'endLane': 10, 'pair': 1},
        {'t': 1.9, 'lane': 10, 'w': 2, 'type': 'long', 'to': 2.7, 'curve': -10, 'endLane': 0, 'pair': 1},
        {'t': 3.3, 'lane': 6, 'w': 2, 'type': 'tap'},
    ]
    ok5 = freeze_shot('X5-클라이맥스-X자쌍롱노트.png', "() => { const P = RHYTHM_APP.P; return 1.9 - 0.20 * P.lookAhead; }", xchart)
    ck('스크린샷 X5 — 클라이맥스 X자 쌍 롱노트(시안 0→10 · 마젠타 10→0)', ok5, ok5)

    # 끝→끝 롱노트 실곡 화면 — dance07 번개처럼 고백 (35.70초 10→0, 0.70초) 자동 연주
    # (직전 노트와 0.81초 간격 — 타격 이펙트가 사라진 깨끗한 순간에 찍는다)
    pg.evaluate("() => RHYTHM_APP.api.start('dance07', 'SONG', { preview: true, autoplay: true })")
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()')['playing'], 10, 0.05)
    LT = pg.evaluate("""() => {
      const P = RHYTHM_APP.P, ns = P.chart.notes;
      const l = ns.filter(n => n.type === 'long' && n.pair == null && Math.abs(n.endLane - n.lane) === 10 && n.t > 20).sort((a, b) => a.t - b.t)[0];
      window.__lt = l;
      const T = l.t - 0.05;   /* 판정선에 닿기 직전 — 직전 노트 이펙트도 사라진 뒤 */
      const iv = setInterval(() => { const st = RHYTHM_APP.api.state(); if (st.playing && st.time >= T) { clearInterval(iv); RHYTHM_APP.api.pause(); } }, 4);
      return T;
    }""")
    ok2 = wait_for(lambda: pg.evaluate('() => { const P = RHYTHM_APP.P; return !!P && P.paused; }'), 50, 0.02)
    time.sleep(0.1)
    pg.evaluate("() => { const el = document.getElementById('pause'); if (el) el.classList.add('hidden'); }")
    time.sleep(0.05)
    pg.screenshot(path=os.path.join(SHOTS, 'X2-긴롱노트-끝에서끝까지.png'))
    pg.evaluate('() => RHYTHM_APP.api.quit()')
    time.sleep(0.3)
    lnote = pg.evaluate('() => window.__lt')
    ck('스크린샷 X2 — 실곡(dance07)에서 긴 롱노트가 끝에서 끝까지(0↔10) 물결치는 모습', ok2 and lnote and abs(abs(lnote['endLane'] - lnote['lane']) - 10) < 1e-6, (ok2, lnote))
    pg.context.close()

    # 엄지 세로모드 스크린샷 (393×851)
    pg2, errs2 = new_page(br, 393, 851, mobile=True)
    pg2.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.2)
    pg2.evaluate("() => RHYTHM_APP.api.setMode('thumb')")
    time.sleep(0.4)
    pg2.evaluate("""(c) => RHYTHM_APP.api.start('ep1', 'SONG', { chart: { notes: c, bpm: 120, phase: 0, duration: 4.2, level: 3 }, preview: true, autoplay: false })""", design)
    wait_for(lambda: pg2.evaluate('RHYTHM_APP.api.state()')['playing'], 10, 0.05)
    T3 = pg2.evaluate("() => { const P = RHYTHM_APP.P; return 1.10 - 0.08 * P.lookAhead; }")
    ok3 = wait_for(lambda: pg2.evaluate('RHYTHM_APP.api.state()')['time'] >= T3, 12, 0.02)
    pg2.evaluate('() => RHYTHM_APP.api.pause()')
    time.sleep(0.12)
    pg2.evaluate("() => { const el = document.getElementById('pause'); if (el) el.classList.add('hidden'); }")
    time.sleep(0.05)
    pg2.screenshot(path=os.path.join(SHOTS, 'X3-엄지세로-막대디자인.png'))
    pg2.evaluate('() => RHYTHM_APP.api.quit()')
    ck('스크린샷 X3 — 엄지 세로모드 막대 디자인', ok3, ok3)
    pg2.context.close()

    errs2 = [e for e in errs if 'PAGEERROR' in e]
    ck('물결·X자·멀티터치 검사 중 스크립트 오류 없음', len(errs2) == 0, errs2[:3])


def run_chart_modes(br):
    """🎤 보컬 · 🎹 건반 · 🥁 큰북 채보 모드 3종 + 없는 채보 자동 생성→캐시→즉시 플레이."""
    print('\n[모드] 채보 모드 3종 — 🎤 보컬 · 🎹 건반 · 🥁 큰북', flush=True)
    pg, errs = new_page(br, 892, 412, mobile=False)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.2)

    # ── 1) 수록 13곡의 세 모드 채보 불변식 ──
    res = pg.evaluate(r"""() => {
      const E = RHYTHM_ENGINE;
      function met(c) {
        c = c || { notes: [] };
        const notes = c.notes || [];
        let L = 0, cur = 0, prev = null, ms = 0, w12 = 0;
        for (let i = 0; i < notes.length; i++) {
          const s = (notes[i].lane + 1 < 6) ? 'L' : 'R'; if (s === 'L') L++;
          cur = (s === prev) ? cur + 1 : 1; prev = s; if (cur > ms) ms = cur;
          if (i >= 11) { let l = 0; for (let j = i - 11; j <= i; j++) if (notes[j].lane + 1 < 6) l++; w12 = Math.max(w12, l, 12 - l); }
        }
        const kinds = { tap: 0, long: 0, flick: 0, critical: 0 };
        notes.forEach(n => { kinds[n.type] = (kinds[n.type] || 0) + 1; });
        const g = {}; notes.forEach(n => { const k = Math.round(n.t * 1000); g[k] = (g[k] || 0) + 1; });
        const rawPairs = {}; notes.forEach(n => { if (n.pair != null) (rawPairs[n.pair] = rawPairs[n.pair] || []).push(n); });
        const pv = E.validateChart(c);
        return { n: notes.length, badW: notes.filter(n => n.w !== 2 || !Number.isInteger(n.lane) || n.lane < 0 || n.lane > 10).length,
          sorted: notes.every((n, i) => i === 0 || notes[i - 1].t <= n.t + 1e-9),
          overlaps: E.findOverlaps(notes).length, valid: pv.ok, errors: pv.errors.slice(0, 2),
          leftPct: Math.round(L * 1000 / Math.max(1, notes.length)) / 10, streak: ms, w12: w12,
          pairs: E.pairList(notes).length, rawPairs: Object.keys(rawPairs).length,
          kinds: kinds, lanes: new Set(notes.map(n => n.lane)).size,
          flickViol: E.flickViolations(notes).length, minFlickGap: E.minFlickGap(notes),
          triple: Math.max(0, ...Object.values(g)) > 2,
          level: c.level, dur: c.duration, gen: c.gen || {} };
      }
      return RHYTHM_CHARTS.songs.map(s => ({ id: s.id, keys: Object.keys(s.charts),
        SONG: met(s.charts.SONG), PIANO: met(s.charts.PIANO), DRUM: met(s.charts.DRUM) }));
    }""")
    ck('수록 13곡 — 보컬(SONG)·건반(PIANO)·큰북(DRUM) 채보 3종', len(res) == 13 and all(r['keys'] == ['SONG', 'PIANO', 'DRUM'] for r in res),
       [(r['id'], r['keys']) for r in res[:3]])
    for mk in ('PIANO', 'DRUM'):
        rows = [(r['id'], r[mk]) for r in res]
        ck(f'{mk} — 모든 노트 w=2 · 레인 0~10 · 시간 순 · 3개 동시 0',
           all(m['badW'] == 0 and m['sorted'] and not m['triple'] for _, m in rows),
           [(i, m['badW']) for i, m in rows if m['badW'] or not m['sorted'] or m['triple']][:2])
        ck(f'{mk} — 겹침 0건 · E.validateChart 통과', all(m['overlaps'] == 0 and m['valid'] for _, m in rows),
           [(i, m['overlaps'], m['errors']) for i, m in rows if m['overlaps'] or not m['valid']][:2])
        ck(f'{mk} — 좌우 균형 45~55% · 연속 ≤4 · 12노트 창 ≤8',
           all(45 <= m['leftPct'] <= 55 and m['streak'] <= 4 and m['w12'] <= 8 for _, m in rows),
           [(i, m['leftPct'], m['streak'], m['w12']) for i, m in rows if not (45 <= m['leftPct'] <= 55 and m['streak'] <= 4 and m['w12'] <= 8)][:2])
        ck(f'{mk} — 동시치기 쌍 모두 유효(원시 쌍 = 유효 쌍)', all(m['pairs'] == m['rawPairs'] for _, m in rows),
           [(i, m['pairs'], m['rawPairs']) for i, m in rows if m['pairs'] != m['rawPairs']][:2])
        ck(f'{mk} — 노트 280개 이상 · LV 1~40 · gen.mode',
           all(m['n'] >= 280 and 1 <= m['level'] <= 40 for _, m in rows)
           and all(m['gen'].get('mode') == ('piano' if mk == 'PIANO' else 'drum') for _, m in rows),
           [(i, m['n'], m['level'], m['gen']) for i, m in rows][:2])
    ck('PIANO — 코드 쌍 존재(13곡 합 80쌍+) · 넓은 레인(8칸+) · 플릭 간격 ≥0.75 · 롱 노트 존재',
       sum(r['PIANO']['pairs'] for r in res) >= 80 and all(r['PIANO']['lanes'] >= 8 for r in res)
       and all(r['PIANO']['flickViol'] == 0 and r['PIANO']['minFlickGap'] >= 0.75 - 1e-9 for r in res)
       and all(r['PIANO']['kinds']['long'] >= 1 for r in res),
       (sum(r['PIANO']['pairs'] for r in res), [r['PIANO']['minFlickGap'] for r in res][:3]))
    ck('DRUM — 큰북 비트(롱·플릭 0 · 크리티컬 · 쌍 · 1초 1.8~3.7타)',
       all(r['DRUM']['kinds']['long'] == 0 and r['DRUM']['kinds']['flick'] == 0 for r in res)
       and all(r['DRUM']['kinds']['critical'] >= 10 for r in res)
       and sum(r['DRUM']['pairs'] for r in res) >= 50
       and all(1.8 <= r['DRUM']['n'] / r['DRUM']['dur'] <= 3.7 for r in res),
       [(r['id'], r['DRUM']['pairs'], r['DRUM']['kinds'], round(r['DRUM']['n'] / r['DRUM']['dur'], 2)) for r in res][:3])

    # ── 2) 곡 선택 화면 — 3버튼 세그먼트 스위치(가로 892×412) ──
    pg.click('#btnPlay')
    time.sleep(0.6)
    geo = pg.evaluate("""() => {
      const btns = Array.from(document.querySelectorAll('#chartMode .cmbtn')).map(b => {
        const r = b.getBoundingClientRect();
        return { t: Math.round(r.top), b: Math.round(r.bottom), l: Math.round(r.left), r: Math.round(r.right),
                 w: Math.round(r.width), h: Math.round(r.height), txt: b.textContent.trim() };
      });
      const box = document.getElementById('chartMode').getBoundingClientRect();
      const tb = document.querySelector('#scr-songs .topbar').getBoundingClientRect();
      const ls = document.querySelector('#scr-songs .lscroll').getBoundingClientRect();
      const body = document.querySelector('#scr-songs .body').getBoundingClientRect();
      return { btns: btns, box: { t: Math.round(box.top), b: Math.round(box.bottom), l: Math.round(box.left), r: Math.round(box.right) },
               tbB: Math.round(tb.bottom), lsT: Math.round(ls.top), bodyT: Math.round(body.top),
               vw: innerWidth, vh: innerHeight, scW: document.documentElement.scrollWidth };
    }""")
    bt = geo['btns']
    ck('가로모드 — 🎤 보컬 | 🎹 건반 | 🥁 큰북 세그먼트 버튼 3개가 한 줄',
       len(bt) == 3 and len(set(b['t'] for b in bt)) == 1 and [b['txt'] for b in bt] == ['🎤보컬', '🎹건반', '🥁큰북']
       and all(b['w'] >= 56 and b['h'] >= 20 for b in bt), bt)
    ck('가로모드 892×412 — 스위치가 화면 안·안 잘림·상단바/곡 목록과 안 겹침',
       all(b['l'] >= 0 and b['r'] <= geo['vw'] and b['t'] >= geo['tbB'] - 1 for b in bt)
       and geo['box']['t'] >= geo['tbB'] - 1 and geo['box']['b'] <= geo['lsT'] + 1
       and geo['box']['l'] >= 0 and geo['box']['r'] <= geo['vw'] and geo['scW'] <= geo['vw'] + 1, geo)
    pg.screenshot(path=os.path.join(SHOTS, 'M1-가로-892x412-채보모드스위치.png'))

    pg.click('#chartMode .cmbtn[data-cmode="piano"]')
    time.sleep(0.45)
    stm = pg.evaluate("""() => ({ mode: RHYTHM_APP.api.chartMode(), ls: localStorage.getItem('rhythm.chartmode.v1'),
      pressed: Array.from(document.querySelectorAll('#chartMode .cmbtn')).map(b => b.getAttribute('data-cmode') + ':' + b.getAttribute('aria-pressed')) })""")
    ck('🎹 건반 클릭 → 모드 piano · localStorage 저장 · aria-pressed 전환',
       stm['mode'] == 'piano' and '"piano"' in (stm['ls'] or '') and 'piano:true' in stm['pressed'] and 'vocal:false' in stm['pressed'], stm)
    stat = pg.inner_text('#songStat')
    ck('곡 정보 — 🎹 건반 · 건반 채보 LV·노트 수 표시', '🎹' in stat and '건반' in stat and 'LV' in stat and '노트' in stat, stat)
    ck('기록 줄 — 🎹 건반 기록으로 표시', '🎹' in pg.inner_text('#songRecs') and '건반' in pg.inner_text('#songRecs'), pg.inner_text('#songRecs'))

    pg.reload(wait_until='load')
    time.sleep(1.1)
    ck('새로고침 후에도 🎹 건반 모드 유지(저장됨)',
       pg.evaluate('RHYTHM_APP.api.chartMode()') == 'piano'
       and pg.evaluate("() => document.querySelector('#chartMode .cmbtn.on').getAttribute('data-cmode')") == 'piano')
    pg.click('#btnPlay')
    time.sleep(0.7)

    # ── 3) 내장곡 사전 생성본 — 기다림 없이 바로 플레이 ──
    pg.evaluate("() => RHYTHM_APP.api.select('ep2')")
    time.sleep(0.25)
    cg0 = pg.evaluate('RHYTHM_APP.api.chartGen()')
    t0 = time.time()
    pg.click('#btnStart')
    okp = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()').get('playing'), 8, 0.05)
    dt = time.time() - t0
    st = pg.evaluate('RHYTHM_APP.api.state()')
    cg1 = pg.evaluate('RHYTHM_APP.api.chartGen()')
    exp = pg.evaluate("() => RHYTHM_APP.api.chartFor('ep2', 'piano')")
    hd = pg.inner_text('#hudDiff')
    ck('내장곡 🎹 건반 — 사전 생성본으로 기다림 없이 바로 플레이',
       okp and st.get('mode') == 'piano' and st.get('diff') == 'PIANO' and st.get('notes') == exp['notes']
       and cg1['count'] == cg0['count'] == 0 and not cg1['overlay'] and dt < 3.0, (round(dt, 2), st, cg1))
    ck('플레이 HUD — LV·🎹 건반 배지(data-mode=piano)', 'LV' in hd and '🎹' in hd and '건반' in hd
       and pg.get_attribute('#hudDiff', 'data-mode') == 'piano', hd)
    pg.evaluate('RHYTHM_APP.api.quit()')
    time.sleep(0.3)

    # ── 4) 결과 화면 모드 배지 · 기록 키 분리(보컬 기록 호환) ──
    pg.evaluate("() => RHYTHM_APP.api.setSetting('fail', false)")
    pg.evaluate("""() => RHYTHM_APP.api.start('ep1', {mode: 'piano', autoplay: true,
      chart: {duration: 4.2, bpm: 120, phase: 0, level: 12, notes: [{t: 0.8, lane: 2, w: 2, type: 'tap'}, {t: 1.6, lane: 6, w: 2, type: 'tap'}]}})""")
    shown = wait_for(lambda: pg.is_visible('#scr-result'), 15, 0.2)
    pill = pg.inner_text('#resModePill') if shown else ''
    ck('🎹 건반 결과 화면 — "🎹 건반 채보" 배지', shown and '🎹' in pill and '건반' in pill, pill)
    ck('기록 키 분리 — 🎹 건반 기록은 ep1@piano, 보컬 기록(ep1)은 안 건드림',
       pg.evaluate("RHYTHM_APP.api.bestOf('ep1', 'piano')") is not None
       and pg.evaluate("RHYTHM_APP.api.bestOf('ep1', 'vocal')") is None,
       pg.evaluate("() => Object.keys(JSON.parse(localStorage.getItem('rhythm.best.v1') || '{}'))"))
    pg.evaluate('() => RHYTHM_APP.api.quit()')
    time.sleep(0.3)
    pg.evaluate("() => RHYTHM_APP.api.setChartMode('vocal')")
    time.sleep(0.2)
    pg.evaluate("""() => RHYTHM_APP.api.start('ep1', {autoplay: true,
      chart: {duration: 4.2, bpm: 120, phase: 0, level: 12, notes: [{t: 0.8, lane: 2, w: 2, type: 'tap'}]}})""")
    shown2 = wait_for(lambda: pg.is_visible('#scr-result'), 15, 0.2)
    bkeys = pg.evaluate("() => Object.keys(JSON.parse(localStorage.getItem('rhythm.best.v1') || '{}'))")
    pill2 = pg.inner_text('#resModePill') if shown2 else ''
    ck('보컬 기록은 기존 키(ep1) 그대로 저장 · 🎹 건반 기록(ep1@piano)과 공존 · "🎤 보컬 채보"',
       shown2 and 'ep1' in bkeys and 'ep1@piano' in bkeys and '🎤' in pill2 and '보컬' in pill2, (bkeys, pill2))
    errs8 = [e for e in errs if 'PAGEERROR' in e]
    ck('모드 전환·플레이 중 스크립트 오류 없음', len(errs8) == 0, errs8[:2])
    pg.context.close()

    # ── 5) 엄지 세로모드 393×851 — 스위치 한 줄·비겹침 ──
    pgt, errst = new_page(br, 393, 851, mobile=True)
    pgt.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.2)
    pgt.evaluate("() => RHYTHM_APP.api.setMode('thumb')")
    time.sleep(0.5)
    pgt.click('#btnPlay')
    time.sleep(0.6)
    gt = pgt.evaluate("""() => {
      const btns = Array.from(document.querySelectorAll('#chartMode .cmbtn')).map(b => {
        const r = b.getBoundingClientRect();
        return { t: Math.round(r.top), b: Math.round(r.bottom), l: Math.round(r.left), r: Math.round(r.right),
                 w: Math.round(r.width), h: Math.round(r.height), txt: b.textContent.trim() };
      });
      const box = document.getElementById('chartMode').getBoundingClientRect();
      const tb = document.querySelector('#scr-songs .topbar').getBoundingClientRect();
      const ls = document.querySelector('#scr-songs .lscroll').getBoundingClientRect();
      return { btns: btns, box: { t: Math.round(box.top), b: Math.round(box.bottom), l: Math.round(box.left), r: Math.round(box.right) },
               tbB: Math.round(tb.bottom), lsT: Math.round(ls.top), vw: innerWidth, vh: innerHeight,
               scW: document.documentElement.scrollWidth, mode: RHYTHM_APP.api.mode() };
    }""")
    bt2 = gt['btns']
    ck('엄지 세로모드 393×851 — 🎤·🎹·🥁 3버튼 한 줄(줄바꿈 없음)',
       gt['mode'] == 'thumb' and gt['vw'] == 393 and len(bt2) == 3 and len(set(b['t'] for b in bt2)) == 1
       and all(b['w'] >= 56 and b['h'] >= 24 for b in bt2), (gt['mode'], bt2))
    ck('엄지 세로모드 — 스위치가 화면 안·안 잘림·상단바/곡 목록과 안 겹침',
       all(b['l'] >= 0 and b['r'] <= gt['vw'] and b['t'] >= gt['tbB'] - 1 for b in bt2)
       and gt['box']['t'] >= gt['tbB'] - 1 and gt['box']['b'] <= gt['lsT'] + 1
       and gt['box']['l'] >= 0 and gt['box']['r'] <= gt['vw'] and gt['scW'] <= gt['vw'] + 1, gt)
    pgt.screenshot(path=os.path.join(SHOTS, 'M2-엄지세로-393x851-채보모드스위치.png'))
    pgt.click('#chartMode .cmbtn[data-cmode="drum"]')
    time.sleep(0.3)
    pgt.click('#btnStart')
    okd = wait_for(lambda: pgt.evaluate('RHYTHM_APP.api.state()').get('playing'), 8, 0.05)
    std = pgt.evaluate('RHYTHM_APP.api.state()')
    ck('엄지 세로모드 — 🥁 큰북 선택 후 START → 바로 플레이', okd and std.get('mode') == 'drum' and std.get('notes', 0) > 300, std)
    pgt.evaluate('() => RHYTHM_APP.api.quit()')
    pgt.context.close()

    # ── 6) 공개곡 — 선택한 모드 채보가 없으면 바로 생성 → 캐시 → 즉시 플레이 ──
    pgp, errsp = new_page(br, 892, 412, mobile=False, public='real')
    pgp.goto(BASE + '/rhythm/', wait_until='load')
    okpub = wait_for(lambda: pgp.evaluate('RHYTHM_APP.api.songs().length') >= 14, 15, 0.2)
    pubids = pgp.evaluate("() => RHYTHM_APP.api.songs().filter(s => s.pub).map(s => s.id)")
    ck('공개곡 목록 로드(실제 public-songs.json)', okpub and 'pub-dance03' in pubids, pubids)
    wait_for(lambda: (pgp.evaluate('RHYTHM_APP.api.publicState()')[0] or {}).get('chart'), 15, 0.2)
    pgp.evaluate("() => RHYTHM_APP.api.setChartMode('drum')")
    time.sleep(0.25)
    pgp.evaluate("() => RHYTHM_APP.api.select('pub-dance03')")
    time.sleep(0.2)
    seen_over = {'text': ''}
    t0 = time.time()
    pgp.evaluate("() => RHYTHM_APP.api.start('pub-dance03', {mode: 'drum'})")
    okp = False
    while time.time() - t0 < 30:
        g = pgp.evaluate('RHYTHM_APP.api.chartGen()')
        if g['overlay'] and not seen_over['text']:
            seen_over['text'] = g['text']
            try:
                pgp.screenshot(path=os.path.join(SHOTS, 'M5-공개곡-큰북-자동생성-진행표시.png'))
            except Exception:
                pass
        st = pgp.evaluate('RHYTHM_APP.api.state()')
        if st.get('playing') and st.get('mode') == 'drum':
            okp = True
            break
        time.sleep(0.02)
    st = pgp.evaluate('RHYTHM_APP.api.state()')
    cg = pgp.evaluate('RHYTHM_APP.api.chartGen()')
    cf = pgp.evaluate("() => RHYTHM_APP.api.chartFor('pub-dance03', 'drum')")
    rec = pgp.evaluate("async () => { const r = await RHYTHM_STORE.getChart('pub-dance03', 'DRUM'); return r && r.chart ? r.chart.notes.length : 0; }")
    ck('공개곡 🥁 큰북 — 채보 없음 → "🥁 큰북 채보 생성 중..." 표시 후 바로 플레이',
       okp and st.get('notes', 0) > 0 and seen_over['text'] == '🥁 큰북 채보 생성 중...', (seen_over, st))
    ck('자동 생성 큰북 — 기기(IndexedDB)에 DRUM 캐시 저장 · count 1', cf and cf['notes'] > 0 and rec == cf['notes'] and cg['count'] == 1,
       (cf, rec, cg))
    pgp.evaluate('() => RHYTHM_APP.api.quit()')
    time.sleep(0.35)
    gsum = {'overlay': False, 'text': ''}
    t0 = time.time()
    pgp.evaluate("() => RHYTHM_APP.api.start('pub-dance03', {mode: 'drum'})")
    okp2 = False
    while time.time() - t0 < 8:
        g = pgp.evaluate('RHYTHM_APP.api.chartGen()')
        if g['overlay']:
            gsum['overlay'] = True; gsum['text'] = g['text']
        st2 = pgp.evaluate('RHYTHM_APP.api.state()')
        if st2.get('playing') and st2.get('mode') == 'drum':
            okp2 = True
            break
        time.sleep(0.02)
    dt = time.time() - t0
    cg2 = pgp.evaluate('RHYTHM_APP.api.chartGen()')
    ck('같은 공개곡·같은 모드 두 번째 — 캐시로 재생성 없이 즉시 플레이',
       okp2 and cg2['count'] == 1 and not gsum['overlay'] and dt < 2.5, (round(dt, 2), cg2, gsum))
    errs9 = [e for e in errsp if 'PAGEERROR' in e]
    ck('공개곡 채보 자동 생성 중 스크립트 오류 없음', len(errs9) == 0, errs9[:2])
    pgp.evaluate('() => RHYTHM_APP.api.quit()')
    pgp.context.close()

    # ── 7) 기기 MP3(보컬만 저장) → 🥁/🎹 선택 시 즉시 생성 → 캐시 → 플레이 ──
    pgu, errsu = new_page(br, 892, 412, mobile=False)
    pgu.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.0)
    wav = make_click_wav(os.path.join(GH, '_tests', '_tmp', '모드시험.wav'), 9.0)
    mp3 = make_click_mp3(wav)
    src = mp3 or wav
    mime = 'audio/mpeg' if mp3 else 'audio/wav'
    b64 = base64.b64encode(open(src, 'rb').read()).decode()
    pgu.evaluate("""async (o) => {
      const bin = atob(o.b64), u8 = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
      RHYTHM_APP.api.analyzeFile(new File([u8], o.name, {type: o.mime}));
    }""", {'b64': b64, 'name': os.path.basename(src), 'mime': mime})
    oku = wait_for(lambda: pgu.evaluate('RHYTHM_APP.api.songs().length') > 13, 90, 0.3)
    wait_for(lambda: pgu.evaluate('RHYTHM_APP.api.state()').get('playing'), 20, 0.2)
    uid = pgu.evaluate('RHYTHM_APP.api.songs().slice(-1)[0].id') if oku else ''
    keys0 = pgu.evaluate("(id) => { const s = RHYTHM_APP.songs.filter(x => x.id === id)[0]; return s ? Object.keys(s.charts) : []; }", uid) if uid else []
    ck('기기 MP3 업로드(보컬 모드) — 보컬 채보만 저장', oku and keys0 == ['SONG'], (oku, keys0))
    pgu.evaluate('() => RHYTHM_APP.api.quit()')
    time.sleep(0.4)

    def gen_and_play(mode, want_text):
        gs = {'text': ''}
        pgu.evaluate("(m) => RHYTHM_APP.api.setChartMode(m)", mode)
        time.sleep(0.25)
        t0 = time.time()
        pgu.evaluate("(o) => RHYTHM_APP.api.start(o.id, {mode: o.mode})", {'id': uid, 'mode': mode})
        ok = False
        while time.time() - t0 < 30:
            g = pgu.evaluate('RHYTHM_APP.api.chartGen()')
            if g['overlay'] and not gs['text']:
                gs['text'] = g['text']
                try:
                    pgu.screenshot(path=os.path.join(SHOTS, 'M6-기기MP3-%s-자동생성-진행표시.png' % mode))
                except Exception:
                    pass
            stx = pgu.evaluate('RHYTHM_APP.api.state()')
            if stx.get('playing') and stx.get('mode') == mode:
                ok = True
                break
            time.sleep(0.02)
        return ok, gs, pgu.evaluate('RHYTHM_APP.api.state()'), pgu.evaluate('RHYTHM_APP.api.chartGen()')

    ok1, gs1, st1, cg1 = gen_and_play('drum', '🥁 큰북 채보 생성 중...')
    cf1 = pgu.evaluate("(id) => RHYTHM_APP.api.chartFor(id, 'drum')", uid) if uid else None
    rec1 = pgu.evaluate("async (id) => { const r = await RHYTHM_STORE.getChart(id, 'DRUM'); return r && r.chart ? r.chart.notes.length : 0; }", uid) if uid else 0
    ck('기기 MP3(보컬만 저장) 🥁 큰북 — "🥁 큰북 채보 생성 중..." → 바로 플레이 → DRUM 캐시 저장',
       ok1 and gs1['text'] == '🥁 큰북 채보 생성 중...' and st1.get('notes', 0) > 0 and cf1 and cf1['notes'] > 0 and rec1 == cf1['notes'] and cg1['count'] == 1,
       (gs1, st1, cf1, rec1, cg1))
    pgu.evaluate('() => RHYTHM_APP.api.quit()')
    time.sleep(0.35)

    ok2, gs2, st2, cg2 = gen_and_play('piano', '🎹 건반 채보 생성 중...')
    cf2 = pgu.evaluate("(id) => RHYTHM_APP.api.chartFor(id, 'piano')", uid) if uid else None
    rec2 = pgu.evaluate("async (id) => { const r = await RHYTHM_STORE.getChart(id, 'PIANO'); return r && r.chart ? r.chart.notes.length : 0; }", uid) if uid else 0
    ck('같은 기기 MP3 🎹 건반 — "🎹 건반 채보 생성 중..." → 바로 플레이 → PIANO 캐시 저장',
       ok2 and gs2['text'] == '🎹 건반 채보 생성 중...' and st2.get('notes', 0) > 0 and cf2 and cf2['notes'] > 0 and rec2 == cf2['notes'] and cg2['count'] == 2,
       (gs2, st2, cf2, rec2, cg2))
    keys3 = pgu.evaluate("(id) => { const s = RHYTHM_APP.songs.filter(x => x.id === id)[0]; return s ? Object.keys(s.charts).sort() : []; }", uid) if uid else []
    ck('세 모드 채보 공존(PIANO·DRUM·SONG) — 기존 보컬 채보 그대로 남음', keys3 == ['DRUM', 'PIANO', 'SONG'], keys3)
    pgu.evaluate('() => RHYTHM_APP.api.quit()')
    time.sleep(0.35)

    oks, gss, sts, cgs = gen_and_play('drum', '')
    dt = 0
    ck('두 번째 큰북 — 다시 만들지 않고 캐시로 즉시 플레이(count 2 유지)',
       oks and cgs['count'] == 2 and not gss['text'] and sts.get('mode') == 'drum', (gss, cgs, sts))
    errs10 = [e for e in errsu if 'PAGEERROR' in e]
    ck('기기 MP3 자동 생성 중 스크립트 오류 없음', len(errs10) == 0, errs10[:2])
    pgu.evaluate('() => RHYTHM_APP.api.quit()')
    pgu.context.close()

    # ── 8) 관전 — 메타의 모드(md)로 관전자 채보 전환 ──
    pgw, errsw = new_page(br, 892, 412, mobile=False)
    pgw.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.2)
    expw = pgw.evaluate("""() => { const s = RHYTHM_CHARTS.songs.filter(x => x.id === 'dance01')[0];
      return { p: s.charts.PIANO.notes.length, d: s.charts.DRUM.notes.length, v: s.charts.SONG.notes.length,
               plv: s.charts.PIANO.level, dlv: s.charts.DRUM.level }; }""")
    pgw.evaluate("() => RHYTHM_APP.api.enterWatch('ZZZZ')")
    time.sleep(0.4)
    pgw.evaluate("""(m) => RHYTHM_APP.api.watchInject({ t: 'meta', v: 1, id: 'dance01', kind: 'builtin', title: '네온 밤거리',
      level: m.plv, bpm: 139.99, phase: 0, duration: 103.6, notes: m.p, md: 'piano', n: '석호' })""", expw)
    time.sleep(0.4)
    w1 = pgw.evaluate('RHYTHM_APP.api.watch()')
    hd1 = pgw.inner_text('#hudDiff')
    ck('관전 — 메타 md=piano → 관전자 기기의 🎹 건반 채보 사용 · HUD "🎹 건반"',
       w1['meta'] and w1['meta'].get('md') == 'piano' and w1['local'] and w1['notes'] == expw['p']
       and '🎹' in hd1 and '건반' in hd1 and '관전' in hd1, (w1.get('notes'), expw, hd1))
    pgw.evaluate("""(m) => RHYTHM_APP.api.watchInject({ t: 'meta', v: 1, id: 'dance01', kind: 'builtin', title: '네온 밤거리',
      level: m.dlv, bpm: 139.99, phase: 0, duration: 103.6, notes: m.d, md: 'drum', n: '석호' })""", expw)
    time.sleep(0.4)
    w2 = pgw.evaluate('RHYTHM_APP.api.watch()')
    hd2 = pgw.inner_text('#hudDiff')
    ck('관전 — 같은 곡이라도 md=drum 으로 바뀌면 🥁 큰북 채보로 전환',
       w2['notes'] == expw['d'] and '🥁' in hd2 and '큰북' in hd2, (w2.get('notes'), expw, hd2))
    errs11 = [e for e in errsw if 'PAGEERROR' in e]
    ck('관전 모드 전환 중 스크립트 오류 없음', len(errs11) == 0, errs11[:2])
    pgw.evaluate("() => { try { RHYTHM_APP.api.leaveWatch(); } catch (e) {} }")
    pgw.context.close()


OSC_HOOK_PIANO = r"""
  (function(){
    window.__osc = []; window.__filt = [];
    var AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    var origO = AC.prototype.createOscillator;
    AC.prototype.createOscillator = function() {
      var o = origO.call(this); var rec = { f: [], type: '', t0: 0, t1: 0 };
      window.__osc.push(rec);
      try {
        var s = o.frequency.setValueAtTime.bind(o.frequency);
        o.frequency.setValueAtTime = function(v, t) { rec.f.push(Math.round(v * 100) / 100); return s(v, t); };
        Object.defineProperty(o, 'type', { configurable: true,
          get: function(){ return rec.type || 'sine'; }, set: function(v){ rec.type = v; } });
        var st = o.start.bind(o), sp = o.stop.bind(o);
        o.start = function(t){ rec.t0 = +t || 0; return st(t); };
        o.stop = function(t){ rec.t1 = +t || 0; return sp(t); };
      } catch (e) {}
      return o;
    };
    var origF = AC.prototype.createBiquadFilter;
    if (origF) AC.prototype.createBiquadFilter = function() {
      var fl = origF.call(this); var rec = { type: '', f: 0 };
      window.__filt.push(rec);
      try {
        var sf = fl.frequency.setValueAtTime.bind(fl.frequency);
        fl.frequency.setValueAtTime = function(v, t) { rec.f = Math.round(v * 10) / 10; return sf(v, t); };
        Object.defineProperty(fl, 'type', { configurable: true,
          get: function(){ return rec.type || 'lowpass'; }, set: function(v){ rec.type = v; } });
      } catch (e) {}
      return fl;
    };
  })();
"""


def run_pianokey(br):
    """🎹 건반 — 곡 조성(키) 보정 피아노음 (2026-12-25 정석호 님 선택: '곡 조성(키) 보정 피아노음').

    · 수록 13곡 PIANO — 조성 key{root,mode,name} (Krumhansl-Schmuckler) · pianoVer 2 ·
      모든 노트 정수 m(MIDI, C4=60~C6=84) · 전부 조성 음계 안(비음계 0건) · 코드 쌍 화성 간격
    · SONG(보컬)·DRUM(큰북)은 손대지 않음 — m·key·pianoVer 없음 · 노트 4963 / 4877 그대로
    · 엔진 sanitizeNotes/normalizeChart — m·key·pianoVer 보존 · pianoChartCurrent 판정
    · 조성 추정 단위 — C major/A minor/F major/G major · snapMidiToKey · keyChordMidi · pianoFreq
    · Web Audio 피아노 합성음 — 440·2^((m−69)/12) · 트라이앵글 기본음 + 약한 2·3배음(사인) ·
      로우패스 · PERFECT>GREAT>GOOD>BAD (게인·밝기·커트오프) · 크리티컬 PERFECT 옥타브 하모닉 ·
      롱노트 머리 서스테인 연장 · 코드 쌍 두 음 화음 · MISS 는 120Hz 미스음만(피아노음 없음)
    · PIANO 모드 자동 연주 실제 재생 — 노트 m 의 실제 주파수로 울리고 고정 차임(1760 등) 없음 ·
      코드 쌍 두 음 · 피아노음 끔이면 기존 판정음 폴백 · 관전 중계 noteArr 로 m 왕복 · 관전 피아노음
    · 🎤 보컬·🥁 큰북 모드는 기존 판정음(1760 등) 그대로 — 회귀 0
    """
    print('\n[건반 피아노음] 조성(키) 보정 피아노음 · Web Audio 합성 · 모드 회귀 검사', flush=True)
    pg, errs = new_page(br, 892, 412, mobile=True)
    pg.add_init_script(OSC_HOOK_PIANO)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.4)

    # ── 1) 수록 13곡 PIANO — 조성(키)·pianoVer·음계 안 m(MIDI) ──
    data = pg.evaluate("""() => {
      const A = RHYTHM_ANALYZER;
      function inScale(m, k) { return A.keyScale(k).indexOf(((m % 12) + 12) % 12) >= 0; }
      return RHYTHM_CHARTS.songs.map(s => {
        const p = s.charts.PIANO, k = p.key || null;
        const ms = p.notes.map(n => n.m);
        const ints = ms.filter(m => Number.isInteger(m));
        const nonscale = k ? p.notes.filter(n => !(Number.isInteger(n.m) && inScale(n.m, k))).length : p.notes.length;
        const byP = {}; p.notes.forEach(n => { if (n.pair != null) (byP[n.pair] = byP[n.pair] || []).push(n); });
        const pl = Object.values(byP).filter(g => g.length === 2);
        const badChord = pl.filter(g => { const d = Math.abs(g[0].m - g[1].m); return [2,3,4,5,7,8,9].indexOf(d) < 0; }).length;
        return { id: s.id, title: s.title, key: k, pv: p.pianoVer, n: p.notes.length, intM: ints.length,
          lo: Math.min(...ints), hi: Math.max(...ints), nonscale: nonscale, pairs: pl.length, badChord: badChord,
          keyOk: !!(k && Number.isInteger(k.root) && k.root >= 0 && k.root < 12 &&
            (k.mode === 'major' || k.mode === 'minor') && k.name === A.keyNameOf(k.root, k.mode)),
          scaleN: k ? A.keyScale(k).length : 0, current: RHYTHM_APP.api.pianoChartCurrent(p),
          songM: s.charts.SONG.notes.filter(n => n.m != null).length,
          drumM: s.charts.DRUM.notes.filter(n => n.m != null).length,
          songPV: s.charts.SONG.pianoVer || 0, drumPV: s.charts.DRUM.pianoVer || 0,
          songKey: !!s.charts.SONG.key, drumKey: !!s.charts.DRUM.key,
          songN: s.charts.SONG.notes.length, drumN: s.charts.DRUM.notes.length };
      });
    }""")
    print('   곡별 추정 조성(Key) —', flush=True)
    for d in data:
        print('    %-8s %-16s %-8s | PIANO %3d노트 · m %d~%d · 코드 %2d쌍' %
              (d['id'], d['title'], d['key']['name'] if d['key'] else '?', d['n'], d['lo'], d['hi'], d['pairs']), flush=True)
    ck('수록 13곡 PIANO — 조성 key{root,mode,name} 추정 · pianoVer 2 · pianoChartCurrent 통과',
       len(data) == 13 and all(d['keyOk'] and d['pv'] == 2 and d['scaleN'] == 7 and d['current'] for d in data),
       [(d['id'], d['key'], d['pv'], d['scaleN'], d['current']) for d in data if not (d['keyOk'] and d['pv'] == 2)][:3])
    ck('수록 13곡 PIANO — 전 노트가 정수 m(MIDI) · 중음역 C4(60)~C6(84) 안 · 비음계(불협화음) 0건',
       all(d['intM'] == d['n'] and d['lo'] >= 60 and d['hi'] <= 84 and d['nonscale'] == 0 for d in data),
       [(d['id'], d['intM'], d['n'], d['lo'], d['hi'], d['nonscale']) for d in data if d['nonscale'] or d['intM'] != d['n']][:3])
    ck('PIANO 코드 쌍 102쌍 — 두 음이 같은 조성 음계 안의 협화 간격(3·4·5도 등, 삼온음 0)',
       sum(d['pairs'] for d in data) == 102 and all(d['badChord'] == 0 for d in data),
       (sum(d['pairs'] for d in data), [(d['id'], d['badChord']) for d in data if d['badChord']][:3]))
    ck('PIANO 노트 총 4,892 — 기존 건반 채보 그대로(음높이 m 만 더함)', sum(d['n'] for d in data) == 4892,
       sum(d['n'] for d in data))
    ck('SONG(보컬)·DRUM(큰북)은 손대지 않음 — m·key·pianoVer 0건 · 노트 4963 / 4877 그대로',
       all(d['songM'] == 0 and d['drumM'] == 0 and d['songPV'] == 0 and d['drumPV'] == 0
           and not d['songKey'] and not d['drumKey'] for d in data)
       and sum(d['songN'] for d in data) == 4963 and sum(d['drumN'] for d in data) == 4877,
       (sum(d['songN'] for d in data), sum(d['drumN'] for d in data)))

    # ── 2) 엔진 — sanitizeNotes·normalizeChart 가 m·key·pianoVer 보존 · pianoChartCurrent ──
    eng = pg.evaluate("""() => {
      const E = RHYTHM_ENGINE;
      const raw = [
        { t: 1.0, lane: 2, w: 2, type: 'tap', m: 60 },
        { t: 1.05, lane: 2, w: 2, type: 'tap', m: 64 },
        { t: 3.0, lane: 5, w: 2, type: 'long', to: 3.6, curve: 0, endLane: 5, m: 67 },
        { t: 4.0, lane: 3, w: 2, type: 'tap', m: 72, pair: 1 },
        { t: 4.0, lane: 8, w: 2, type: 'tap', m: 76, pair: 1 },
        { t: 5.0, lane: 1, w: 2, type: 'flick', dir: 'left', m: 69 }
      ];
      const out = E.sanitizeNotes(raw);
      const norm = E.normalizeChart({ bpm: 120, duration: 8, key: { root: 0, mode: 'major', name: 'C major' }, pianoVer: 2, notes: raw });
      const plain = E.normalizeChart({ bpm: 120, duration: 8, notes: [{ t: 1, lane: 2, w: 2, type: 'tap' }] });
      return { m: out.map(n => n.m), moved: out.moved || 0, n: out.length,
        normM: norm.notes.map(n => n.m), normKey: norm.key, normPV: norm.pianoVer,
        plainNoKey: plain.key === undefined && plain.pianoVer === undefined,
        curTrue: RHYTHM_APP.api.pianoChartCurrent(norm),
        curNoPV: RHYTHM_APP.api.pianoChartCurrent({ key: norm.key, notes: norm.notes.map(n => ({ t: n.t, lane: n.lane, w: 2, type: n.type, m: n.m })) }),
        curNoKey: RHYTHM_APP.api.pianoChartCurrent({ pianoVer: 2, notes: norm.notes }),
        curNoM: RHYTHM_APP.api.pianoChartCurrent({ pianoVer: 2, key: norm.key, notes: norm.notes.map(n => ({ t: n.t, lane: n.lane, w: 2, type: n.type })) }),
        curBadM: RHYTHM_APP.api.pianoChartCurrent({ pianoVer: 2, key: norm.key, notes: [{ t: 1, lane: 2, w: 2, type: 'tap', m: 61 }] })
      };
    }""")
    ck('sanitizeNotes — 겹침으로 레인을 옮겨도 m 전부 보존(6노트) · normalizeChart 가 key·pianoVer·m 보존',
       eng['m'] == [60, 64, 67, 72, 76, 69] and eng['n'] == 6 and eng['moved'] >= 1
       and eng['normM'] == eng['m'] and eng['normKey'] == {'root': 0, 'mode': 'major', 'name': 'C major'}
       and eng['normPV'] == 2, eng)
    ck('pianoChartCurrent — 정상만 true · pianoVer 없음/m 없음/비음계 m(MIDI 61 in C major)는 false · 일반 채보엔 key·pianoVer 없음',
       eng['curTrue'] and not eng['curNoPV'] and not eng['curNoKey'] and not eng['curNoM']
       and not eng['curBadM'] and eng['plainNoKey'], eng)

    # ── 3) 조성 추정 단위 · 스냅 · 주파수 ──
    est = pg.evaluate("""() => {
      const A = RHYTHM_ANALYZER;
      function tri(root, ints) { const c = new Array(12).fill(0); ints.forEach(i => c[(root + i) % 12] += 1); return c; }
      const cscale = new Array(12).fill(0); [0,2,4,5,7,9,11].forEach((pc, i) => cscale[pc] += (i === 0 ? 3 : 1));
      const C = { root: 0, mode: 'major' };
      return {
        cmaj: A.estimateKey(tri(0, [0, 4, 7])), amin: A.estimateKey(tri(9, [0, 3, 7])),
        fmaj: A.estimateKey(tri(5, [0, 4, 7])), cscale: A.estimateKey(cscale),
        fakeRoot: A.estimateKey([0,0,0,0,0,0,0,0,0,0,0,0]),
        scaleMajor: A.keyScale(C), scaleMinor: A.keyScale({ root: 9, mode: 'minor' }),
        names: [A.keyNameOf(0, 'major'), A.keyNameOf(9, 'minor'), A.keyNameOf(5, 'major'), A.keyNameOf(11, 'major')],
        snap: [A.snapMidiToKey(61, C), A.snapMidiToKey(66, C), A.snapMidiToKey(96, C), A.snapMidiToKey(50, C),
               A.snapMidiToKey(null, { root: 9, mode: 'minor' }, 1)],
        chord: [A.keyChordMidi(60, C, 2), A.keyChordMidi(60, C, 4), A.keyChordMidi(84, { root: 5, mode: 'major' }, 4)],
        freq: [Math.round(RHYTHM_APP.api.pianoFreq(69) * 100) / 100, Math.round(RHYTHM_APP.api.pianoFreq(60) * 100) / 100,
               Math.round(RHYTHM_APP.api.pianoFreq(81) * 100) / 100]
      };
    }""")
    ck('조성 추정(Krumhansl-Schmuckler) — C major·A minor·F major·C 장음계 → 그 조성',
       est['cmaj']['name'] == 'C major' and est['amin']['name'] == 'A minor' and est['fmaj']['name'] == 'F major'
       and est['cscale']['name'] == 'C major' and all(est['cmaj'].get('confidence', 0) > 0.3 for _ in [0])
       and est['cmaj']['confidence'] >= 0 and est['fakeRoot']['name'] == 'C major', est)
    ck('음계 7음 — C major {0,2,4,5,7,9,11} · A minor {9,11,0,2,4,5,7} · 조성 이름',
       est['scaleMajor'] == [0, 2, 4, 5, 7, 9, 11] and est['scaleMinor'] == [9, 11, 0, 2, 4, 5, 7]
       and est['names'] == ['C major', 'A minor', 'F major', 'B major'], est['names'])
    ck('snapMidiToKey — 음계 밖 음은 가까운 음계 음으로 · C4~C6 범위 유지 · pc 폴백',
       est['snap'] == [60, 65, 84, 62, 60], est['snap'])
    ck('keyChordMidi — 조성 음계 안 화성음(3도 64 · 5도 67 · 꼭대기는 반대 3도 81)', est['chord'] == [64, 67, 81], est['chord'])
    ck('pianoFreq — 440·2^((m−69)/12): A4=440 · C4=261.63 · A5=880', est['freq'] == [440, 261.63, 880], est['freq'])

    # ── 4) 피아노 합성 설계 — 판정별 강약·밝기·하모닉·롱 서스테인 ──
    plan = pg.evaluate("""() => {
      const api = RHYTHM_APP.api, ks = ['perfect', 'great', 'good', 'bad'];
      const pl = {}; ks.forEach(k => { pl[k] = api.pianoPlan(k, false, false); });
      const v = { perfect: api.pianoVoices('perfect', 'tap'), crit: api.pianoVoices('perfect', 'critical'),
        good: api.pianoVoices('good', 'tap'), bad: api.pianoVoices('bad', 'tap'), great: api.pianoVoices('great', 'tap') };
      const hg = a => a.reduce((s, x) => s + x.g, 0);
      const hgb = a => a.filter(x => x.ratio > 1).reduce((s, x) => s + x.g, 0);
      return { pl, long: api.pianoPlan('perfect', true, false), tail: api.pianoPlan('perfect', false, true),
        ratios: Object.fromEntries(Object.keys(v).map(k => [k, v[k].map(x => x.ratio)])),
        types: v.perfect.map(x => x.type), vg: Object.fromEntries(Object.keys(v).map(k => [k, Math.round(hg(v[k]) * 1000) / 1000])),
        vh: Object.fromEntries(Object.keys(v).map(k => [k, Math.round(hgb(v[k]) * 1000) / 1000])) };
    }""")
    pk = plan['pl']
    ck('판정별 피아노음 — 게인 PERFECT>GREAT>GOOD>BAD · 밝기(bright) 도 같은 순서',
       pk['perfect']['abs'] > pk['great']['abs'] > pk['good']['abs'] > pk['bad']['abs']
       and pk['perfect']['bright'] > pk['great']['bright'] > pk['good']['bright'] > pk['bad']['bright'], pk)
    ck('판정별 피아노음 — 감쇠 길이 PERFECT>GREAT>GOOD>BAD · 서스테인 도 같은 순서',
       pk['perfect']['dur'] > pk['great']['dur'] > pk['good']['dur'] > pk['bad']['dur']
       and pk['perfect']['sustain'] > pk['bad']['sustain'], [pk[k]['dur'] for k in ('perfect', 'great', 'good', 'bad')])
    ck('배음 구성 — PERFECT 기본 트라이앵글 + 2·3배음 사인 · 밝기 순 서열 PERFECT>GREAT>GOOD>BAD',
       plan['types'] == ['triangle', 'sine', 'sine'] and plan['ratios']['perfect'] == [1, 2, 3]
       and plan['vh']['perfect'] > plan['vh']['great'] > plan['vh']['good'] > plan['vh']['bad'], (plan['types'], plan['vh']))
    ck('크리티컬 PERFECT — 옥타브 하모닉 살짝 추가(2·4배음 · 배음 5개) · 일반 PERFECT 는 3개',
       len(plan['ratios']['crit']) == 5 and plan['ratios']['crit'][:3] == [1, 2, 3] and 4 in plan['ratios']['crit']
       and plan['vg']['crit'] > plan['vg']['perfect'] and len(plan['ratios']['perfect']) == 3, (plan['ratios'], plan['vg']))
    ck('롱노트 머리 — 서스테인·감쇠 길게 유지 · 꼬리는 짧고 여리게',
       plan['long']['dur'] > pk['perfect']['dur'] * 1.3 and plan['long']['sustain'] > pk['perfect']['sustain']
       and plan['tail']['dur'] < pk['perfect']['dur'] and plan['tail']['abs'] < pk['perfect']['abs'],
       (plan['long']['dur'], pk['perfect']['dur'], plan['tail']['dur']))

    # ── 5) 실브라우저 Web Audio — playPianoNote 실제 재생 ──
    pg.click('#btnPlay'); time.sleep(0.5)
    pg.evaluate("() => RHYTHM_APP.api.quit()"); time.sleep(0.3)
    se_state = pg.evaluate("() => RHYTHM_APP.api.se()")
    ck('오디오 컨텍스트 실행 중(running) — 피아노 합성음 재생 가능', se_state.get('ctx') == 'running', se_state.get('ctx'))

    got = pg.evaluate("""() => {
      const api = RHYTHM_APP.api;
      const take = () => window.__osc.map(x => ({ f: x.f, type: x.type, ms: Math.round((x.t1 - x.t0) * 1000) / 1000 }));
      window.__osc.length = 0; window.__filt.length = 0;
      const a = api.playPianoNote(69, 'perfect', false, 'tap');
      const perf = take(), filtPerf = window.__filt.map(x => ({ type: x.type, f: x.f }));
      window.__osc.length = 0; window.__filt.length = 0;
      const b = api.playPianoNote(60, 'good', false, 'tap');
      const good = take(), filtGood = window.__filt.map(x => x.f);
      window.__osc.length = 0; window.__filt.length = 0;
      api.playPianoNote(72, 'perfect', true, 'long');
      const lng = take();
      window.__osc.length = 0; window.__filt.length = 0;
      RHYTHM_APP._pianoPrev = null;
      const chBase = api.pianoCounts().chords;
      api.playPianoNote(67, 'perfect', false, 'tap');
      api.playPianoNote(72, 'perfect', false, 'tap');
      const chord = take();
      const chordNotes = api.pianoCounts().chords - chBase;
      window.__osc.length = 0; window.__filt.length = 0;
      const nBefore = api.pianoCounts().notes;
      const missRet = api.playPianoNote(69, 'miss', false, 'tap');
      const miss = take(), missLast = api.seLast(), nAfter = api.pianoCounts().notes;
      return { a, b, perf, good, filtPerf, filtGood, lng, chord, chordNotes, missRet, miss, missLast, nBefore, nAfter };
    }""")
    perf_f = [o['f'][0] for o in got['perf'] if o['f']]
    ck('playPianoNote(69, PERFECT) — 440Hz 주파수 · 트라이앵글 기본음 + 880/1320 2·3배음 사인 · 로우패스 3080Hz',
       got['a'] and perf_f == [440, 880, 1320] and [o['type'] for o in got['perf']] == ['triangle', 'sine', 'sine']
       and got['filtPerf'] and got['filtPerf'][0]['type'] == 'lowpass' and got['filtPerf'][0]['f'] == 3080, got['perf'])
    ck('playPianoNote(60 C4, GOOD) — 261.63Hz · 배음 523.25/784.88 · GOOD 은 더 어둡게(커트오프 994Hz)',
       got['b'] and [o['f'][0] for o in got['good']] == [261.63, 523.25, 784.88]
       and got['filtGood'] and got['filtGood'][0] == 994.2 and got['filtGood'][0] < got['filtPerf'][0]['f'], got['good'])
    ck('롱노트 피아노음 — 시작음이 살짝 길게 유지(서스테인 · 오실레이터 정지 시각 PERFECT 일반보다 1.3배 이상 길다)',
       got['lng'] and got['lng'][0]['ms'] > got['perf'][0]['ms'] * 1.3, (got['lng'][0]['ms'], got['perf'][0]['ms']))
    ck('코드 쌍 — 두 음(392Hz G4 · 523.25Hz C5)이 함께 울림(오실레이터 6개) · chord 카운트 +1',
       [o['f'][0] for o in got['chord']] == [392, 783.99, 1175.99, 523.25, 1046.5, 1569.75] and got['chordNotes'] == 1,
       (got['chord'], got['chordNotes']))
    ck('MISS — 피아노음 없음(오실레이터 261/440 없음) · 기존 120Hz 톱니파 미스음 · pianoCounts 그대로',
       got['missRet'] is False and len(got['miss']) == 1 and got['miss'][0]['f'] == [120]
       and got['miss'][0]['type'] == 'sawtooth' and got['missLast'] and got['missLast']['kind'] == 'miss'
       and got['nAfter'] == got['nBefore'], (got['missRet'], got['miss'], got['nBefore'], got['nAfter']))

    # ── 6) PIANO 모드 자동 연주 E2E — 노트 m 의 실제 주파수로 울린다 ──
    pg.evaluate("""() => { RHYTHM_APP.pianoCounts = { notes: 0, long: 0, tail: 0, chords: 0, lastMidi: null, lastJudge: '' };
      RHYTHM_APP._pianoPrev = null; window.__osc.length = 0; window.__filt.length = 0; }""")
    pg.evaluate("""() => RHYTHM_APP.api.start('ep1', { mode: 'piano', preview: true, autoplay: true,
      chart: { key: { root: 0, mode: 'major', name: 'C major' }, pianoVer: 2, bpm: 120, phase: 0, duration: 5.6, level: 5, notes: [
        { t: 1.0, lane: 2, w: 2, type: 'tap', m: 60 },
        { t: 1.8, lane: 8, w: 2, type: 'critical', m: 64 },
        { t: 2.4, lane: 3, w: 2, type: 'tap', m: 67, pair: 1 },
        { t: 2.4, lane: 9, w: 2, type: 'tap', m: 72, pair: 1 },
        { t: 3.4, lane: 6, w: 2, type: 'long', to: 3.9, curve: 0, endLane: 6, m: 72 },
        { t: 4.3, lane: 1, w: 2, type: 'tap', m: 60 } ] } })""")
    okr = wait_for(lambda: pg.is_visible('#scr-result'), 18)
    osc = pg.evaluate('() => window.__osc.map(x => ({ f: x.f, type: x.type }))')
    pc = pg.evaluate('() => RHYTHM_APP.api.pianoCounts()')
    allf = [x['f'][0] for x in osc if x['f']]
    from collections import Counter
    cnt = Counter(allf)
    ck('PIANO 자동 연주 — 노트 m 그대로 실제 주파수(261.63·329.63·392·523.25Hz)로 울림',
       okr and 261.63 in cnt and 329.63 in cnt and 392 in cnt and 523.25 in cnt, (okr, sorted(cnt)))
    ck('PIANO 자동 연주 — 고정 차임(1760·2637·3520Hz) 없음 · 피아노음 7회(노트 6 + 롱 꼬리 1) · 롱 1 · 꼬리 1 · 코드 1',
       not any(f in cnt for f in (1760, 2637, 3520)) and pc['notes'] == 7 and pc['long'] == 1
       and pc['tail'] == 1 and pc['chords'] == 1, (sorted(cnt), pc))
    ck('PIANO 자동 연주 — 코드 쌍 두 음(392·523.25) 동시 · 크리티컬 PERFECT 는 옥타브 하모닉(1318.51Hz) 추가',
       cnt[392] == 1 and cnt[523.25] == 5 and cnt[1318.51] == 1 and cnt[659.26] == 2,
       (cnt.get(392), cnt.get(523.25), cnt.get(1318.51), cnt.get(659.26)))
    ck('PIANO 자동 연주 — 기본음은 트라이앵글 · 2·3배음은 사인',
       sum(1 for x in osc if x['type'] == 'triangle') == 7 and sum(1 for x in osc if x['type'] == 'sine') >= 14,
       (sum(1 for x in osc if x['type'] == 'triangle'), sum(1 for x in osc if x['type'] == 'sine')))
    pg.click('#btnToSongs'); time.sleep(0.4)

    # ── 7) 피아노음 끔 → 기존 판정음 폴백 · 보컬·큰북 모드는 기존 판정음 그대로 ──
    SMALL = """() => RHYTHM_APP.api.start('ep1', { mode: %s, preview: true, autoplay: true,
      chart: { key: { root: 0, mode: 'major', name: 'C major' }, pianoVer: 2, bpm: 120, phase: 0, duration: 2.6, level: 2, notes: [
        { t: 1.0, lane: 2, w: 2, type: 'tap', m: 60 }] } })"""
    def run_small(mode):
        pg.evaluate("() => { window.__osc.length = 0; }")
        pg.evaluate(SMALL % ("'" + mode + "'"))
        ok = wait_for(lambda: pg.is_visible('#scr-result'), 12)
        o = pg.evaluate('() => window.__osc.map(x => ({ f: x.f, type: x.type }))')
        try:
            pg.click('#btnToSongs')
        except Exception:
            pass
        time.sleep(0.3)
        return ok, [x['f'][0] for x in o if x['f']]

    pg.evaluate("() => RHYTHM_APP.api.setSetting('pianoSfx', false)")
    ok_off, f_off = run_small('piano')
    pg.evaluate("() => RHYTHM_APP.api.setSetting('pianoSfx', true)")
    ok_v, f_v = run_small('vocal')
    ok_d, f_d = run_small('drum')
    ck('피아노음 끔(설정) — PIANO 모드도 고정 차임(1760Hz) 폴백 · 피아노음(261.63) 없음',
       ok_off and 1760 in f_off and 261.63 not in f_off, f_off[:8])
    ck('🎤 보컬 모드 — 기존 판정음(1760Hz 차임) 그대로 · 피아노음 없음(회귀 0)',
       ok_v and 1760 in f_v and 261.63 not in f_v, f_v[:8])
    ck('🥁 큰북 모드 — 기존 판정음(1760Hz 차임) 그대로 · 피아노음 없음(회귀 0)',
       ok_d and 1760 in f_d and 261.63 not in f_d, f_d[:8])

    # ── 8) 관전 중계 — noteArr/notesFromArr 가 m 을 싣고 되돌린다 (보컬·큰북 관전은 m 없음) ──
    relay = pg.evaluate("""() => {
      const api = RHYTHM_APP.api;
      const notes = [
        { t: 1, lane: 2, w: 2, type: 'tap', m: 60 },
        { t: 2, lane: 3, w: 2, type: 'critical', m: 64 },
        { t: 3, lane: 4, w: 2, type: 'flick', dir: 'left', m: 67 },
        { t: 4, lane: 5, w: 2, type: 'long', to: 4.8, curve: 2, endLane: 7, m: 72 },
        { t: 5, lane: 6, w: 2, type: 'tap' }
      ];
      const arr = api.relayArr(notes);
      const back = api.relayNotes(arr);
      const plain = api.relayNotes(api.relayArr([{ t: 1, lane: 2, w: 2, type: 'tap' }, { t: 2, lane: 3, w: 2, type: 'long', to: 2.6, curve: 0 }]));
      return { arr, m: back.map(n => n.m === undefined ? null : n.m), types: back.map(n => n.type),
        dirs: back.map(n => n.dir || ''), to: back[3].to, plainM: plain.map(n => n.m === undefined ? null : n.m) };
    }""")
    ck('관전 노트 중계 — 피아노음 m 왕복(탭·크리티컬·플릭·롱) · m 없는 노트는 그대로 없음',
       relay['m'] == [60, 64, 67, 72, None] and relay['types'] == ['tap', 'critical', 'flick', 'long', 'tap']
       and relay['dirs'][2] == 'left' and abs(relay['to'] - 4.8) < 1e-6 and relay['plainM'] == [None, None], relay)

    # ── 9) 관전 피아노음 — 관전자가 같은 피아노음(m)을 들는다 ──
    pg.evaluate("""() => { window.__osc.length = 0; RHYTHM_APP._pianoPrev = null;
      RHYTHM_APP.pianoCounts = { notes: 0, long: 0, tail: 0, chords: 0, lastMidi: null, lastJudge: '' };
      RHYTHM_APP.api.enterWatch('ZZZZ'); }""")
    time.sleep(0.4)
    wnotes = pg.evaluate("""() => { const s = RHYTHM_CHARTS.songs.filter(x => x.id === 'ep1')[0]; const c = s.charts.PIANO;
      const n = c.notes.filter(x => x.type === 'tap' && x.m != null)[0];
      return { n: n, total: c.notes.length, lv: c.level, dur: c.duration, bpm: s.bpm, phase: s.phase }; }""")
    pg.evaluate("""(m) => RHYTHM_APP.api.watchInject({ t: 'meta', v: 1, id: 'ep1', kind: 'builtin', title: '해가 지는 자리',
      level: m.lv, bpm: m.bpm, phase: m.phase, duration: m.dur, notes: m.total, md: 'piano', n: '석호' })""", wnotes)
    time.sleep(0.5)
    wid = pg.evaluate("() => RHYTHM_APP.api.watch().notes")
    pg.evaluate("""(o) => RHYTHM_APP.api.watchInject({ t: 'f', tm: o.t, sc: 1000, cb: 1, lf: 100, pz: 0,
      ev: [[o.lane, 2, 'P', 0, 0]], wc: 0 })""", wnotes['n'])
    okw = wait_for(lambda: pg.evaluate('() => RHYTHM_APP.api.pianoCounts().notes') > 0 or
                   any(x['f'] and abs(x['f'][0] - round(440 * 2 ** ((wnotes['n']['m'] - 69) / 12), 2)) < 0.1
                       for x in pg.evaluate('() => window.__osc.map(x => ({ f: x.f }))')), 6, 0.1)
    wosc = pg.evaluate('() => window.__osc.map(x => ({ f: x.f, type: x.type }))')
    wf = round(440 * 2 ** ((wnotes['n']['m'] - 69) / 12), 2)
    ck('관전 피아노음 — 관전자도 노트의 m 으로 같은 피아노음(%.2fHz)이 울린다' % wf,
       wid == wnotes['total'] and okw and any(x['f'] and abs(x['f'][0] - wf) < 0.1 for x in wosc), (wid, wnotes['n']['m'], wosc[:6]))
    pg.evaluate("() => { try { RHYTHM_APP.api.leaveWatch(); } catch (e) {} }")

    errs2 = [e for e in errs if 'PAGEERROR' in e]
    ck('건반 피아노음 검사 중 스크립트 오류 없음', len(errs2) == 0, errs2[:3])
    pg.context.close()


def run_pianomigrate(br):
    """🎹 건반 채보 1회 새로 생성 (2026-12-25 17:35 정석호 님 추가 지시).
    "건반체보 선택시 1회에 한해서 새로생성" · "기존체보도 이번만 무시 다음부턴 있으면 바로플레이"

    · 수록곡 — IndexedDB 에 m/key/pianoVer 없는 옛 PIANO 캐시 → 이번 1회 무시 → 새 내장
      charts.js PIANO(조성·피아노음 m)로 교체·저장 → 다음부터 재생성 없이 즉시 플레이
    · 내 음악(MP3) — 옛 PIANO 캐시 → 이번 1회 무시(삭제) → 건반 선택 때 "🎹 건반 채보 생성 중..."
      → 새 분석(PIANO pianoVer 2 · key · m) → 덮어쓰기 저장 → 다음부터 즉시 플레이
    · 공개곡 — 같은 규칙(관전·수록곡 외)
    · 🎤 보컬(SONG)·🥁 큰북(DRUM) 캐시는 내용·저장시각 그대로 — 절대 건드리지 않는다
    """
    print('\n[건반 1회 재생성] 옛 PIANO 캐시 이번 1회 무시·교체 → 다음부터 바로 플레이', flush=True)
    # ══════════ A) 수록곡 — 옛 PIANO 캐시를 새 내장 charts.js 채보로 교체 ══════════
    pg, errs = new_page(br, 892, 412, mobile=False)
    pg.goto(BASE + '/rhythm/', wait_until='load')
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.songs().length') >= 13, 15, 0.2)
    time.sleep(0.8)
    stale = pg.evaluate("""async () => {
      const s = RHYTHM_APP.songs.filter(x => x.id === 'ep1')[0];
      const song = JSON.parse(JSON.stringify(s.charts.SONG)); song.notes = song.notes.slice(0, 50);
      song.gen = Object.assign({}, song.gen, { sentinel: 'song' });
      const drum = JSON.parse(JSON.stringify(s.charts.DRUM)); drum.notes = drum.notes.slice(0, 40);
      drum.gen = Object.assign({}, drum.gen, { sentinel: 'drum' });
      const oldPiano = { bpm: s.bpm, phase: s.phase, duration: s.duration, difficulty: 'PIANO', level: 31,
        notes: s.charts.PIANO.notes.slice(0, 30).map(n => { const o = Object.assign({}, n); delete o.m; return o; }) };
      await RHYTHM_STORE.saveChart('ep1', 'SONG', song);
      await RHYTHM_STORE.saveChart('ep1', 'DRUM', drum);
      await RHYTHM_STORE.saveChart('ep1', 'PIANO', oldPiano);
      return { oldPiano: (await RHYTHM_STORE.getChart('ep1', 'PIANO')).chart.notes.length,
        songAt: (await RHYTHM_STORE.getChart('ep1', 'SONG')).savedAt,
        drumAt: (await RHYTHM_STORE.getChart('ep1', 'DRUM')).savedAt };
    }""")
    ck('준비 — 수록곡 ep1: 옛 PIANO 캐시(m·key·pianoVer 없음, 30노트) + SONG·DRUM 센티널 저장',
       stale['oldPiano'] == 30 and stale['songAt'] > 0 and stale['drumAt'] > 0, stale)
    pg.reload(wait_until='load')
    wait_for(lambda: pg.evaluate('RHYTHM_APP.api.songs().length') >= 13, 15, 0.2)
    ok_rep = wait_for(lambda: pg.evaluate("""async () => { const r = await RHYTHM_STORE.getChart('ep1', 'PIANO');
      const c = r && r.chart; return !!(c && c.pianoVer >= 2 && c.key && c.notes && c.notes.length === 547); }"""), 10, 0.2)
    after = pg.evaluate("""async () => {
      const r = await RHYTHM_STORE.getChart('ep1', 'PIANO');
      const so = await RHYTHM_STORE.getChart('ep1', 'SONG'); const dr = await RHYTHM_STORE.getChart('ep1', 'DRUM');
      const c = r && r.chart; const s = RHYTHM_APP.songs.filter(x => x.id === 'ep1')[0];
      return { storePV: c && c.pianoVer, storeKey: c && c.key, storeN: c && c.notes.length,
        storeM: c ? c.notes.filter(n => Number.isInteger(n.m)).length : 0,
        songSent: so && so.chart.gen && so.chart.gen.sentinel, songN: so && so.chart.notes.length, songAt: so && so.savedAt,
        drumSent: dr && dr.chart.gen && dr.chart.gen.sentinel, drumN: dr && dr.chart.notes.length, drumAt: dr && dr.savedAt,
        cf: RHYTHM_APP.api.chartFor('ep1', 'piano'),
        memSongN: s.charts.SONG.notes.length, memDrumN: s.charts.DRUM.notes.length,
        memSongSent: s.charts.SONG.gen && s.charts.SONG.gen.sentinel, memDrumSent: s.charts.DRUM.gen && s.charts.DRUM.gen.sentinel,
        memPianoN: s.charts.PIANO.notes.length };
    }""")
    ck('수록곡 — 옛 PIANO 캐시 무시 → 새 내장 charts.js PIANO(pianoVer 2 · A minor · m 547)로 교체·저장',
       ok_rep and after['storePV'] == 2 and after['storeKey'] and after['storeKey']['name'] == 'A minor'
       and after['storeN'] == 547 and after['storeM'] == 547 and after['memPianoN'] == 547
       and after['cf'] and after['cf']['pianoCurrent'] and after['cf']['musicKey']['root'] == 9
       and after['cf']['musicKey']['mode'] == 'minor', after)
    ck('수록곡 — SONG·DRUM 캐시는 그대로(센티널 · 저장 시각 불변 · 메모리 채보도 그대로)',
       after['songSent'] == 'song' and after['songN'] == 50 and after['songAt'] == stale['songAt']
       and after['drumSent'] == 'drum' and after['drumN'] == 40 and after['drumAt'] == stale['drumAt']
       and after['memSongN'] == 50 and after['memDrumN'] == 40
       and after['memSongSent'] == 'song' and after['memDrumSent'] == 'drum', after)
    pg.evaluate("() => RHYTHM_APP.api.setSetting('fail', false)")
    cg0 = pg.evaluate('RHYTHM_APP.api.chartGen()')
    t0 = time.time()
    pg.evaluate("() => RHYTHM_APP.api.start('ep1', {mode: 'piano'})")
    okp = wait_for(lambda: pg.evaluate('RHYTHM_APP.api.state()').get('playing'), 8, 0.05)
    dt = time.time() - t0
    st = pg.evaluate('RHYTHM_APP.api.state()'); cg1 = pg.evaluate('RHYTHM_APP.api.chartGen()')
    ck('수록곡 다음 선택 — 재생성 없이 즉시 플레이(진행 표시 없음 · 차트 생성 카운트 그대로)',
       okp and st.get('mode') == 'piano' and st.get('notes') == 547 and cg1['count'] == cg0['count']
       and not cg1['overlay'] and dt < 3.0, (round(dt, 2), st, cg1))
    pg.evaluate("() => RHYTHM_APP.api.quit()")
    time.sleep(0.3)
    errsA = [e for e in errs if 'PAGEERROR' in e]
    ck('수록곡 1회 재생성 중 스크립트 오류 없음', len(errsA) == 0, errsA[:2])
    pg.context.close()

    # ══════════ B) 내 음악(MP3) — 옛 PIANO 캐시 무시 → 1회 자동 생성 → 다음부터 바로 플레이 ══════════
    pgu, errsu = new_page(br, 892, 412, mobile=False)
    pgu.goto(BASE + '/rhythm/', wait_until='load')
    time.sleep(1.0)
    wav = make_click_wav(os.path.join(GH, '_tests', '_tmp', '건반재생성시험.wav'), 9.0)
    mp3 = make_click_mp3(wav)
    src = mp3 or wav
    mime = 'audio/mpeg' if mp3 else 'audio/wav'
    b64 = base64.b64encode(open(src, 'rb').read()).decode()
    pgu.evaluate("""async (o) => {
      const bin = atob(o.b64), u8 = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
      RHYTHM_APP.api.analyzeFile(new File([u8], o.name, {type: o.mime}));
    }""", {'b64': b64, 'name': os.path.basename(src), 'mime': mime})
    oku = wait_for(lambda: pgu.evaluate('RHYTHM_APP.api.songs().length') > 13, 90, 0.3)
    wait_for(lambda: pgu.evaluate('RHYTHM_APP.api.state()').get('playing'), 20, 0.2)
    uid = pgu.evaluate('RHYTHM_APP.api.songs().slice(-1)[0].id') if oku else ''
    pgu.evaluate('() => RHYTHM_APP.api.quit()')
    time.sleep(0.4)
    ustale = pgu.evaluate("""async (id) => {
      const s = RHYTHM_APP.songs.filter(x => x.id === id)[0];
      const so = await RHYTHM_STORE.getChart(id, 'SONG');
      const drum = JSON.parse(JSON.stringify({ bpm: s.bpm, phase: s.phase, duration: s.duration, difficulty: 'DRUM',
        level: 12, gen: { sentinel: 'drum' }, notes: s.charts.SONG.notes.slice(0, 12) }));
      const oldPiano = { bpm: s.bpm, phase: s.phase, duration: s.duration, difficulty: 'PIANO', level: 12,
        notes: s.charts.SONG.notes.slice(0, 20) };
      await RHYTHM_STORE.saveChart(id, 'DRUM', drum);
      await RHYTHM_STORE.saveChart(id, 'PIANO', oldPiano);
      return { keys: Object.keys(s.charts), songAt: so && so.savedAt, songN: so && so.chart.notes.length,
        oldP: (await RHYTHM_STORE.getChart(id, 'PIANO')).chart.notes.length };
    }""", uid)
    ck('준비 — 기기 MP3: 보컬만 저장 → 옛 PIANO 캐시(단축 노트, m·key 없음) + DRUM 센티널 주입',
       bool(uid) and ustale['keys'] == ['SONG'] and ustale['oldP'] == min(20, ustale['songN'])
       and ustale['oldP'] > 0 and ustale['songAt'] > 0, (uid, ustale))
    pgu.reload(wait_until='load')
    wait_for(lambda: pgu.evaluate('RHYTHM_APP.api.songs().length') > 13, 20, 0.2)
    wait_for(lambda: pgu.evaluate("""async (id) => { const r = await RHYTHM_STORE.getChart(id, 'PIANO'); return !(r && r.chart); }""", uid), 10, 0.2)
    uafter = pgu.evaluate("""async (id) => {
      const r = await RHYTHM_STORE.getChart(id, 'PIANO');
      const so = await RHYTHM_STORE.getChart(id, 'SONG'); const dr = await RHYTHM_STORE.getChart(id, 'DRUM');
      const s = RHYTHM_APP.songs.filter(x => x.id === id)[0];
      return { pianoStore: !!(r && r.chart), stale: RHYTHM_APP._pianoStale || 0, cf: RHYTHM_APP.api.chartFor(id, 'piano'),
        songAt: so && so.savedAt, songN: so && so.chart.notes.length,
        drumSent: dr && dr.chart.gen && dr.chart.gen.sentinel, drumAt: dr && dr.savedAt,
        memKeys: s ? Object.keys(s.charts).sort() : [] };
    }""", uid)
    ck('기기 MP3 — 옛 PIANO 캐시 무시·삭제(다음 건반 선택 때 새로 생성 대기) · SONG·DRUM 캐시 그대로',
       not uafter['pianoStore'] and uafter['cf'] is None
       and uafter['songAt'] == ustale['songAt'] and uafter['songN'] == ustale['songN']
       and uafter['drumSent'] == 'drum' and uafter['drumAt'] > 0
       and uafter['memKeys'] == ['DRUM', 'SONG'], uafter)
    # 1회 생성 — "🎹 건반 채보 생성 중..." → 완료 뒤 저장 → 플레이
    seen = {'text': ''}
    cg0 = pgu.evaluate('RHYTHM_APP.api.chartGen()')
    t0 = time.time()
    pgu.evaluate("(id) => RHYTHM_APP.api.start(id, {mode: 'piano'})", uid)
    okp = False
    while time.time() - t0 < 40:
        g = pgu.evaluate('RHYTHM_APP.api.chartGen()')
        if g['overlay'] and not seen['text']:
            seen['text'] = g['text']
        st = pgu.evaluate('RHYTHM_APP.api.state()')
        if st.get('playing') and st.get('mode') == 'piano':
            okp = True
            break
        time.sleep(0.02)
    dt1 = time.time() - t0
    cg1 = pgu.evaluate('RHYTHM_APP.api.chartGen()')
    gen1 = pgu.evaluate("""async (id) => {
      const r = await RHYTHM_STORE.getChart(id, 'PIANO'); const c = r && r.chart;
      const cf = RHYTHM_APP.api.chartFor(id, 'piano');
      const so = await RHYTHM_STORE.getChart(id, 'SONG');
      return { pv: c && c.pianoVer, key: c && c.key, n: c && c.notes.length,
        mN: c ? c.notes.filter(n => Number.isInteger(n.m)).length : 0,
        inScale: c && c.key ? c.notes.filter(n => RHYTHM_ANALYZER.keyScale(c.key).indexOf(((n.m % 12) + 12) % 12) >= 0).length : 0,
        cf: cf, songAt: so && so.savedAt };
    }""", uid)
    ck('기기 MP3 🎹 건반 1회 — "🎹 건반 채보 생성 중..." → 조성·피아노음 m 포함 새 채보(pianoVer 2) → IndexedDB 덮어쓰기',
       okp and seen['text'] == '🎹 건반 채보 생성 중...' and gen1['pv'] == 2 and gen1['key']
       and gen1['n'] > 0 and gen1['mN'] == gen1['n'] and gen1['inScale'] == gen1['n']
       and gen1['cf'] and gen1['cf']['pianoCurrent'] and cg1['count'] == cg0['count'] + 1
       and gen1['songAt'] == ustale['songAt'], (seen, gen1, cg1, round(dt1, 1)))
    pgu.evaluate('() => RHYTHM_APP.api.quit()')
    time.sleep(0.4)
    # 두 번째 — 재생성 없이 즉시 플레이
    seen2 = {'text': '', 'overlay': False}
    cg1b = pgu.evaluate('RHYTHM_APP.api.chartGen()')
    t0 = time.time()
    pgu.evaluate("(id) => RHYTHM_APP.api.start(id, {mode: 'piano'})", uid)
    okp2 = False
    while time.time() - t0 < 8:
        g = pgu.evaluate('RHYTHM_APP.api.chartGen()')
        if g['overlay']:
            seen2['overlay'] = True; seen2['text'] = g['text']
        st2 = pgu.evaluate('RHYTHM_APP.api.state()')
        if st2.get('playing') and st2.get('mode') == 'piano':
            okp2 = True
            break
        time.sleep(0.02)
    dt2 = time.time() - t0
    cg2 = pgu.evaluate('RHYTHM_APP.api.chartGen()')
    st2 = pgu.evaluate('RHYTHM_APP.api.state()')
    ck('기기 MP3 🎹 건반 두 번째 — 재생성 없이 캐시로 즉시 플레이(진행 표시 없음 · 카운트 그대로 · 3초 이내)',
       okp2 and not seen2['overlay'] and cg2['count'] == cg1b['count'] and st2.get('notes') == gen1['n'] and dt2 < 3.0,
       (round(dt2, 2), seen2, cg2, st2.get('notes')))
    uend = pgu.evaluate("""async (id) => {
      const dr = await RHYTHM_STORE.getChart(id, 'DRUM'); const so = await RHYTHM_STORE.getChart(id, 'SONG');
      return { drumSent: dr && dr.chart.gen && dr.chart.gen.sentinel, drumN: dr && dr.chart.notes.length,
               songAt: so && so.savedAt, songN: so && so.chart.notes.length };
    }""", uid)
    ck('기기 MP3 — 생성 뒤에도 SONG·DRUM 캐시 내용 그대로(건반 작업이 보컬·큰북을 안 건드림)',
       uend['drumSent'] == 'drum' and uend['drumN'] == 12 and uend['songAt'] == ustale['songAt']
       and uend['songN'] == ustale['songN'], (uend, ustale))
    pgu.evaluate('() => RHYTHM_APP.api.quit()')
    errsB = [e for e in errsu if 'PAGEERROR' in e]
    ck('기기 MP3 1회 재생성 중 스크립트 오류 없음', len(errsB) == 0, errsB[:2])
    pgu.context.close()

    # ══════════ C) 공개곡 — 옛 PIANO 캐시 무시 → 1회 자동 생성 → 다음부터 바로 플레이 ══════════
    pgp, errsp = new_page(br, 892, 412, mobile=False, public='real')
    pgp.goto(BASE + '/rhythm/', wait_until='load')
    okpub = wait_for(lambda: pgp.evaluate('RHYTHM_APP.api.songs().length') >= 14, 15, 0.2)
    wait_for(lambda: (pgp.evaluate('RHYTHM_APP.api.publicState()')[0] or {}).get('chart'), 15, 0.2)
    pstale = pgp.evaluate("""async () => {
      const id = 'pub-dance03';
      const s = RHYTHM_APP.songs.filter(x => x.id === id)[0];
      const so = await RHYTHM_STORE.getChart(id, 'SONG');
      const oldPiano = { bpm: s.bpm, phase: 0, duration: s.duration, difficulty: 'PIANO', level: 12,
        notes: (s.charts.SONG.notes || []).slice(0, 20) };
      await RHYTHM_STORE.saveChart(id, 'PIANO', oldPiano);
      return { songN: so && so.chart.notes.length, songAt: so && so.savedAt, oldP: 20 };
    }""")
    ck('준비 — 공개곡 pub-dance03: 옛 PIANO 캐시(20노트, m·key 없음) 주입 · SONG 저장 확인',
       okpub and pstale['songN'] and pstale['songAt'] > 0, (okpub, pstale))
    pgp.reload(wait_until='load')
    wait_for(lambda: pgp.evaluate('RHYTHM_APP.api.songs().length') >= 14, 15, 0.2)
    wait_for(lambda: pgp.evaluate("async () => { const r = await RHYTHM_STORE.getChart('pub-dance03', 'PIANO'); return !(r && r.chart); }"), 10, 0.2)
    pafter = pgp.evaluate("""async () => {
      const r = await RHYTHM_STORE.getChart('pub-dance03', 'PIANO'); const so = await RHYTHM_STORE.getChart('pub-dance03', 'SONG');
      return { pianoStore: !!(r && r.chart), cf: RHYTHM_APP.api.chartFor('pub-dance03', 'piano'), stale: RHYTHM_APP._pianoStale || 0,
               songAt: so && so.savedAt, songN: so && so.chart.notes.length };
    }""")
    ck('공개곡 — 옛 PIANO 캐시 무시·삭제 · SONG 캐시 그대로',
       not pafter['pianoStore'] and pafter['cf'] is None and pafter['songAt'] == pstale['songAt']
       and pafter['songN'] == pstale['songN'], pafter)
    seenp = {'text': ''}
    cgp0 = pgp.evaluate('RHYTHM_APP.api.chartGen()')
    t0 = time.time()
    pgp.evaluate("() => RHYTHM_APP.api.start('pub-dance03', {mode: 'piano'})")
    okp = False
    while time.time() - t0 < 45:
        g = pgp.evaluate('RHYTHM_APP.api.chartGen()')
        if g['overlay'] and not seenp['text']:
            seenp['text'] = g['text']
        st = pgp.evaluate('RHYTHM_APP.api.state()')
        if st.get('playing') and st.get('mode') == 'piano':
            okp = True
            break
        time.sleep(0.02)
    cgp1 = pgp.evaluate('RHYTHM_APP.api.chartGen()')
    pgen = pgp.evaluate("""async () => {
      const r = await RHYTHM_STORE.getChart('pub-dance03', 'PIANO'); const c = r && r.chart;
      const cf = RHYTHM_APP.api.chartFor('pub-dance03', 'piano');
      return { pv: c && c.pianoVer, key: c && c.key, n: c && c.notes.length,
        mN: c ? c.notes.filter(n => Number.isInteger(n.m)).length : 0, cf: cf };
    }""")
    ck('공개곡 🎹 건반 1회 — "🎹 건반 채보 생성 중..." → pianoVer 2 · 조성 · m 포함 새 채보 덮어쓰기',
       okp and seenp['text'] == '🎹 건반 채보 생성 중...' and pgen['pv'] == 2 and pgen['key']
       and pgen['n'] > 0 and pgen['mN'] == pgen['n'] and pgen['cf'] and pgen['cf']['pianoCurrent']
       and cgp1['count'] == cgp0['count'] + 1, (seenp, pgen, cgp1))
    pgp.evaluate('() => RHYTHM_APP.api.quit()')
    time.sleep(0.4)
    cgp1b = pgp.evaluate('RHYTHM_APP.api.chartGen()')
    seen2 = {'overlay': False}
    t0 = time.time()
    pgp.evaluate("() => RHYTHM_APP.api.start('pub-dance03', {mode: 'piano'})")
    okp2 = False
    while time.time() - t0 < 8:
        g = pgp.evaluate('RHYTHM_APP.api.chartGen()')
        if g['overlay']:
            seen2['overlay'] = True
        st2 = pgp.evaluate('RHYTHM_APP.api.state()')
        if st2.get('playing') and st2.get('mode') == 'piano':
            okp2 = True
            break
        time.sleep(0.02)
    dt2 = time.time() - t0
    cgp2 = pgp.evaluate('RHYTHM_APP.api.chartGen()')
    ck('공개곡 🎹 건반 두 번째 — 재생성 없이 캐시로 즉시 플레이(진행 표시 없음 · 카운트 그대로)',
       okp2 and not seen2['overlay'] and cgp2['count'] == cgp1b['count'] and dt2 < 3.0, (round(dt2, 2), seen2, cgp2))
    pgp.evaluate('() => RHYTHM_APP.api.quit()')
    errsC = [e for e in errsp if 'PAGEERROR' in e]
    ck('공개곡 1회 재생성 중 스크립트 오류 없음', len(errsC) == 0, errsC[:2])
    pgp.context.close()


# RH_TEST_PART=1/2/3/4/5/6 로 나눠 돌리고 결과를 합친다(전체는 나머지 없이 그대로 실행).
PARTS = {
    '1': [('unit', None), ('e2e', 'E2E 실행')],
    '2': [('saved', '저장된 채보 겹침 정리 검사'), ('song_end', '곡 끝 → 결과 화면 검사'),
          ('cover', '앨범 표지 · 일괄 찾기 검사')],
    '3': [('legacy', '옛 4단계 → v5 1채보 업그레이드'), ('forced', '무조건 가로모드 검사'),
          ('landscape', '가로 화면 검사'), ('start', 'START 버튼 비잘림 검사'),
          ('result_fit', '결과 화면 풀사이즈 비잘림 검사')],
    '4': [('rotate', '기기 회전 검사'), ('portal', '포털 카드 검사')],
    '5': [('public', '공개곡 검사')],
    '6': [('nick', '닉네임 검사')],
    '7': [('thumb', '엄지 세로모드 검사')],
    '8': [('touchline', '판정 바·스킬 검사')],
    '9': [('climax', '클라이맥스 동시치기·판정별 타격음 검사')],
    '10': [('flickfx', '플릭 노트 디자인·터치 이펙트 검사')],
    '11': [('flickbalance', '좌우 균형 재분배·플릭 방향 판정 검사')],
    '12': [('sfxflick', '판정별 타격음·플릭 최소 간격 검사')],
    '13': [('xlongs', '롱노트 물결·클라이맥스 X자 쌍·멀티터치 교차 추적 검사')],
    '14': [('chartmodes', '채보 모드 3종 · 자동 생성→캐시→즉시 플레이 검사')],
    '15': [('pianokey', '🎹 건반 조성(키) 보정 피아노음 검사')],
    '16': [('pianomigrate', '🎹 건반 1회 재생성 (옛 PIANO 캐시 무시·교체) 검사')],
}
FN = {
    'unit': None, 'e2e': run_e2e, 'saved': run_saved_chart, 'song_end': run_song_end, 'cover': run_cover,
    'legacy': run_legacy_upgrade, 'forced': run_forced_landscape, 'landscape': run_landscape,
    'start': run_start_fit, 'result_fit': run_result_fit, 'rotate': run_rotate, 'portal': run_portal_card,
    'public': run_public,
    'nick': run_nick,
    'thumb': run_thumb,
    'touchline': run_touchline,
    'climax': run_climax,
    'flickfx': run_flickfx,
    'flickbalance': run_flickbalance,
    'sfxflick': run_sfxflick,
    'xlongs': run_xlongs,
    'chartmodes': run_chart_modes,
    'pianokey': run_pianokey,
    'pianomigrate': run_pianomigrate,
}


def main():
    os.makedirs(SHOTS, exist_ok=True)
    serve()
    part = os.environ.get('RH_TEST_PART', '').strip()
    plan = PARTS[part] if part in PARTS else [('unit', None), ('e2e', 'E2E 실행'),
                                              ('saved', '저장된 채보 겹침 정리 검사'),
                                              ('song_end', '곡 끝 → 결과 화면 검사'),
                                              ('cover', '앨범 표지 · 일괄 찾기 검사'),
                                              ('legacy', '옛 4단계 → v5 1채보 업그레이드'),
                                              ('forced', '무조건 가로모드 검사'),
                                              ('landscape', '가로 화면 검사'),
                                              ('start', 'START 버튼 비잘림 검사'),
                                              ('result_fit', '결과 화면 풀사이즈 비잘림 검사'),
                                              ('rotate', '기기 회전 검사'),
                                              ('portal', '포털 카드 검사'),
                                              ('public', '공개곡 검사'),
                                              ('nick', '닉네임 검사'),
                                              ('touchline', '판정 바·스킬 검사'),
                                              ('climax', '클라이맥스 동시치기·판정별 타격음 검사'),
                                              ('thumb', '엄지 세로모드 검사'),
                                              ('flickfx', '플릭 노트 디자인·터치 이펙트 검사'),
                                              ('flickbalance', '좌우 균형 재분배·플릭 방향 판정 검사'),
                                              ('sfxflick', '판정별 타격음·플릭 최소 간격 검사'),
                                              ('xlongs', '롱노트 물결·클라이맥스 X자 쌍·멀티터치 교차 추적 검사'),
                                              ('chartmodes', '채보 모드 3종 · 자동 생성→캐시→즉시 플레이 검사'),
                                              ('pianokey', '🎹 건반 조성(키) 보정 피아노음 검사'),
                                              ('pianomigrate', '🎹 건반 1회 재생성 (옛 PIANO 캐시 무시·교체) 검사')]
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--autoplay-policy=no-user-gesture-required',
                                     '--disable-features=AudioServiceOutOfProcess'])
        for key, label in plan:
            if key == 'unit':
                try:
                    pg, errs = new_page(br)
                    pg.goto(BASE + '/rhythm/', wait_until='load')
                    time.sleep(0.9)
                    run_unit(pg)
                    run_cover_unit(pg, os.path.join(GH, 'rhythm', 'img', 'ep1.jpg'))
                    pg.context.close()
                except Exception:
                    traceback.print_exc()
                    ck('단위 검사 실행', False)
                continue
            try:
                FN[key](br)
            except Exception:
                traceback.print_exc()
                ck(label or key, False)
        br.close()

    ok = sum(1 for c in CHECKS if c['pass'])
    bad = [c for c in CHECKS if not c['pass']]
    print('\n════════════════════════════════════', flush=True)
    print('한판 리듬 검사: %d/%d 통과 · 실패 %d (%.0fs)' % (ok, len(CHECKS), len(bad), time.time() - T0), flush=True)
    for c in bad:
        print('  ✗', c['name'], '—', c['detail'][:220], flush=True)
    out = os.path.join(GH, '_tests', '_tmp', ('rhythm_result_%s.json' % part) if part else 'rhythm_result.json')
    with open(out, 'w', encoding='utf-8') as f:
        json.dump({'checks': CHECKS, 'pass': ok, 'total': len(CHECKS), 'part': part}, f, ensure_ascii=False, indent=1)
    sys.exit(0 if not bad else 1)


if __name__ == '__main__':
    main()
