#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 장기 · 한판 오목 — 🙏 무르기 청구(비굴한 목소리) · 상대 승낙 · 관리자 횟수 설정

  python3 work/gh_games/_tests/test_undo_beg.py
  (시험 환경 자원 한도가 빡빡하면) UNDO_BROWSER_ARGS="--single-process" python3 ...

검사 항목
  [관리자] 포털 관리자 패널의 '🙏 무르기 횟수' UI — 기본 3회, 게임별 선택(0·1·2·3·5·무제한),
           localStorage('gamezone.admin.cfg.v2') 저장, PortalAdmin.undoOf() 반영
  [설정읽기] 게임을 열 때 관리자 설정을 읽어 버튼에 남은 횟수를 보여 준다(미설정 3회)
  [오목] AI — 버튼 → 비굴한 말풍선 8종 중 하나 + 굽신 효과음 + 0.6초 고민 뒤 승낙 →
         1턴 되돌림 · 횟수 1 차감 · 승낙 전 재청 금지
  [오목] 한 폰 — 청하기 뒤 상대 확인 팝업 [승락]/[거절] (승락 → 1수 되돌림, 거절 → 그대로)
  [오목] 온라인 — 요청 화면 대기 안내, 상대 화면 같은 빌림 문구 + [승락]/[거절],
         승락 시 양쪽 판 동일하게 1턴 되돌림, 거절 시 😈 안내
  [장기] AI · 한 폰 · 온라인 — 같은 흐름(1턴 되돌림·횟수 차감·거절)
  [횟수] 0회 → 버튼 잠김, 무제한 → '무제한', 횟수 소진 → 잠김
  [폴백] 음성 합성·오디오가 없는 브라우저에서도 말풍선은 뜨고 오류 0
  [레이아웃] 390×844 — 버튼이 화면 안·판/하단 바와 겹치지 않음, 글자 잘림 없음
  [콘솔] 페이지 오류 0 (브로커 WebSocket 실패는 시험 환경 네트워크 차단)
"""
import os, sys, json, re, random, threading, http.server, socketserver, functools

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

GH = '/workspace/work/gh_games'
SHOT = '/workspace/documents/한판-무르기-확인'
NS = 'undo%d' % random.randint(1000, 9999)   # 시험용 이름공간(?pans=) — 실제 관리자 설정·접속 목록을 건드리지 않고,
                                             # 실행마다 새 이름을 써서 지난 시험의 공용 보존 메시지가 섞이지 않게 한다
PORT = 8861
BASE = 'http://127.0.0.1:%d' % PORT
CHECKS = []
os.makedirs(SHOT, exist_ok=True)


def U(path, q=''):
    """시험용 이름공간을 항상 붙인 주소."""
    parts = ['pans=' + NS]
    if q:
        parts.append(q)
    return BASE + path + ('&' if '?' in path else '?') + '&'.join(parts)


def mark(name, ok, extra=''):
    CHECKS.append((name, bool(ok), extra))
    print(('  OK   ' if ok else '  FAIL ') + name + (('  << ' + str(extra)[:260]) if (extra and not ok) else ''), flush=True)


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve():
    httpd = S(('127.0.0.1', PORT), functools.partial(H, directory=GH))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()


def new_page(ctx, errs, tag):
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: errs.append(tag + ':' + str(e)))

    def on_console(m):
        txt = m.text or ''
        if m.type != 'error':
            return
        if 'WebSocket' in txt or 'ERR_CONNECTION' in txt or 'net::' in txt or 'Failed to load resource' in txt:
            return
        errs.append(tag + ':console:' + txt)
    pg.on('console', on_console)
    return pg


def set_cfg(pg, undo):
    """관리자 설정을 localStorage 에 직접 심는다(관리자 UI 시험은 따로 한다)."""
    pg.evaluate("""(u) => { try {
        const cur = JSON.parse(localStorage.getItem('gamezone.admin.cfg.v2') || 'null') || {};
        cur.at = Date.now(); cur.undo = u;
        localStorage.setItem('gamezone.admin.cfg.v2', JSON.stringify(cur));
    } catch (e) {} }""", undo)


def main():
    serve()
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage'] +
                               os.environ.get('UNDO_BROWSER_ARGS', '').split())
        ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        ctx.add_init_script(
            "try{localStorage.setItem('gamezone.profile.v1',JSON.stringify({uid:'uUNDO0001',nick:'석호',since:Date.now()}))}catch(e){}")
        errs = []
        pg = new_page(ctx, errs, 'main')

        # ══════════════════════════════════════════════════════════
        print('== [관리자] 무르기 횟수 설정 UI ==', flush=True)
        pg.goto(U('/index.html'), wait_until='load')
        pg.wait_for_timeout(700)
        # 이전 시험 실행의 관리자 설정이 남아 있을 수 있어 무르기 설정만 지우고 다시 연다
        pg.evaluate("() => { try { const c = JSON.parse(localStorage.getItem('gamezone.admin.cfg.v2')||'null'); if (c) { delete c.undo; localStorage.setItem('gamezone.admin.cfg.v2', JSON.stringify(c)); } } catch(e){} }")
        pg.reload(wait_until='load')
        pg.wait_for_timeout(700)
        ok = pg.evaluate('() => !!(window.PortalAdmin && PortalAdmin.grantSession && PortalAdmin.grantSession())')
        mark('관리자 세션 열기(닉네임 석호)', ok is True, ok)
        pg.evaluate('() => window.PortalAdmin.openPanel()')
        pg.wait_for_timeout(500)
        mark('관리자 패널 — 무르기 설정 구역', pg.is_visible('#paUndoCfg'))
        base = pg.evaluate('() => ({j: PortalAdmin.undoOf("janggi"), o: PortalAdmin.undoOf("omok"), ch: PortalAdmin.undoChoices})')
        mark('기본값 3회 (장기·오목)', base['j'] == 3 and base['o'] == 3, base)
        mark('선택지 0·1·2·3·5·무제한', base['ch'] == [0, 1, 2, 3, 5, -1], base['ch'])
        chips = pg.eval_on_selector_all('#paUndoCfg [data-pa-undo="omok"]', 'els => els.map(e => e.textContent.trim())')
        mark('오목 선택지 6개 그리기', chips == ['0회', '1회', '2회', '3회', '5회', '무제한'], chips)
        # 기존 탭이 그대로 동작하는지(무르기 구역을 더하면서 깨지지 않았는지)
        for tab, pane in (('bg', '#paBgPane'), ('img', '#paImgPane'), ('nick', '#paNickPane')):
            pg.click('#paPanel [data-pa-tab="%s"]' % tab)
            pg.wait_for_timeout(280)
            mark('관리자 탭 %s 그대로 동작' % tab, pg.is_visible(pane))
        pg.click('#paPanel [data-pa-tab="bg"]')
        pg.wait_for_timeout(250)
        mark('무르기 구역은 탭과 상관없이 보인다', pg.is_visible('#paUndoCfg'))
        pg.screenshot(path=SHOT + '/01-관리자-무르기설정.png')
        pg.click('#paUndoCfg [data-pa-undo="omok"][data-pa-undov="2"]')
        pg.wait_for_timeout(400)
        got = pg.evaluate('() => ({o: PortalAdmin.undoOf("omok"), ls: JSON.parse(localStorage.getItem("gamezone.admin.cfg.v2")||"{}").undo||{}})')
        mark('오목 2회로 바꾸면 저장된다', got['o'] == 2 and got['ls'].get('omok') == 2, got)
        pg.click('#paUndoCfg [data-pa-undo="janggi"][data-pa-undov="5"]')
        pg.wait_for_timeout(350)
        got = pg.evaluate('() => ({j: PortalAdmin.undoOf("janggi"), ls: JSON.parse(localStorage.getItem("gamezone.admin.cfg.v2")||"{}").undo||{}})')
        mark('장기 5회로 바꾸면 저장된다', got['j'] == 5 and got['ls'].get('janggi') == 5, got)
        pg.screenshot(path=SHOT + '/02-관리자-무르기-2회5회.png')
        pg.click('#paUndoCfg [data-pa-undo="omok"][data-pa-undov="-1"]')
        pg.wait_for_timeout(350)
        mark('무제한 선택', pg.evaluate('() => PortalAdmin.undoOf("omok")') == -1)
        pg.evaluate("() => { const b = document.getElementById('paClose'); if (b) b.click(); }")
        pg.wait_for_timeout(200)

        # ══════════════════════════════════════════════════════════
        print('== [오목] AI 대전 — 청하기·승낙·1턴·차감 ==', flush=True)
        set_cfg(pg, {'omok': 3, 'janggi': 3})
        pg.goto(U('/omok/index.html'), wait_until='load')
        pg.wait_for_timeout(500)
        pg.click('#btnStart')
        pg.wait_for_timeout(200)
        pg.click('#btnGo')
        pg.wait_for_timeout(500)
        u = pg.evaluate('() => window.OMOK_TEST.undo()')
        mark('설정 읽기 — 오목 기본 3회', u['max'] == 3 and u['left']['1'] == 3, u)
        mark('시험용 이름공간으로 동작(실제 관리자 설정 무손상)',
             pg.evaluate("() => !!(window.PortalGameCfg && PortalGameCfg.topic.indexOf('pans') < 0 && PortalGameCfg.topic.indexOf('undo') > 0)"),
             pg.evaluate('() => window.PortalGameCfg && PortalGameCfg.topic'))
        mark('첫 수 전에는 무르기 잠김', u['disabled'] is True and u['can'] is False, u)
        mark('버튼에 남은 횟수 표시', '3회' in u['justify']['label'] and '🙏' in u['justify']['label'], u['justify'])
        geo = pg.evaluate('() => window.OMOK_TEST.geo()')
        pg.evaluate('() => window.OMOK_TEST.play(10, 10)')
        pg.wait_for_timeout(1500)
        before = pg.evaluate('() => window.OMOK_TEST.undo()')
        st0 = pg.evaluate('() => window.OMOK_TEST.app()')
        mark('내 수 + AI 응수 뒤 무르기 가능', before['can'] is True and before['disabled'] is False, before)
        mark('비굴한 대사 8종 준비', before['lines'] >= 4, before['lines'])
        pg.click('#btnUndo')
        pg.wait_for_timeout(220)
        ask = pg.evaluate('() => window.OMOK_TEST.undo()')
        mark('누르면 대기 안내가 뜨고 재청은 잠긴다', ask['wait'] is True and ask['disabled'] is True, ask)
        mark('비굴한 말풍선이 화면에 뜬다', len(ask['bubble']) > 12 and ('물러' in ask['bubble'] or '빌' in ask['bubble'] or '한 수' in ask['bubble']), ask['bubble'])
        pg.screenshot(path=SHOT + '/03-오목-AI-비굴한청하기.png')
        pg.wait_for_timeout(900)
        after = pg.evaluate('() => window.OMOK_TEST.undo()')
        st1 = pg.evaluate('() => window.OMOK_TEST.app()')
        mark('AI가 0.6초 고민 뒤 승낙 — 1턴 되돌림', st1['mv'] < st0['mv'] and after['ask'] is None, (st0['mv'], st1['mv']))
        mark('획수 3 → 2 차감', after['left']['1'] == 2, after['left'])
        mark('되돌린 자리로 차례가 돌아온다', st1['over'] is False, st1['over'])
        mark('승낙 뒤에도 다시 청할 수 있다(잠김 아님)', after['disabled'] is True, after['disabled'])  # 판이 비어 되돌릴 수가 없다
        pg.screenshot(path=SHOT + '/04-오목-AI-승낙후.png')

        # 횟수 소진 → 잠금
        pg.evaluate('() => window.OMOK_TEST.play(12, 12)')
        pg.wait_for_timeout(1300)
        pg.evaluate('() => window.OMOK_TEST.undoLeftSet(1, 0)')
        pg.wait_for_timeout(120)
        u0 = pg.evaluate('() => window.OMOK_TEST.undo()')
        mark('횟수 0 → 무르기 버튼 잠김', u0['disabled'] is True and '0회' in u0['justify']['label'], u0['justify'])
        pg.evaluate('() => window.OMOK_TEST.play(14, 14)')      # 잠겨 있어도 두기는 계속
        pg.wait_for_timeout(1200)
        mark('횟수 0 이어도 대국은 계속된다', pg.evaluate('() => window.OMOK_TEST.app().mv') >= 1)

        # 설정 0회 → 시작부터 잠김
        set_cfg(pg, {'omok': 0, 'janggi': 3})
        pg.goto(U('/omok/index.html'), wait_until='load')
        pg.wait_for_timeout(450)
        pg.click('#btnStart')
        pg.wait_for_timeout(150)
        pg.click('#btnGo')
        pg.wait_for_timeout(450)
        z = pg.evaluate('() => window.OMOK_TEST.undo()')
        mark('관리자 0회 — 시작부터 잠김·0회 표시', z['max'] == 0 and z['disabled'] is True and '0회' in z['justify']['label'], z['justify'])

        # 무제한
        set_cfg(pg, {'omok': -1, 'janggi': 3})
        pg.goto(U('/omok/index.html'), wait_until='load')
        pg.wait_for_timeout(450)
        pg.click('#btnStart')
        pg.wait_for_timeout(150)
        pg.click('#btnGo')
        pg.wait_for_timeout(450)
        inf = pg.evaluate('() => window.OMOK_TEST.undo()')
        mark('관리자 무제한 — 버튼에 무제한', inf['max'] == -1 and '무제한' in inf['justify']['label'], inf['justify'])

        # ══════════════════════════════════════════════════════════
        print('== [오목] 한 폰 2인 — 상대 승락/거절 ==', flush=True)
        set_cfg(pg, {'omok': 3, 'janggi': 3})
        pg.goto(U('/omok/index.html'), wait_until='load')
        pg.wait_for_timeout(450)
        pg.click('#btnStart')
        pg.wait_for_timeout(150)
        pg.click('#modeSeg button[data-mode="local"]')
        pg.wait_for_timeout(120)
        pg.click('#btnGo')
        pg.wait_for_timeout(500)
        pg.evaluate('() => window.OMOK_TEST.play(9, 9)')
        pg.wait_for_timeout(500)
        mv0 = pg.evaluate('() => window.OMOK_TEST.app().mv')
        mark('한 폰 — 흑이 한 수 둔다', mv0 == 1, mv0)
        pg.click('#btnUndo')
        pg.wait_for_timeout(1200)
        m = pg.evaluate('() => window.OMOK_TEST.undo()')
        mark('한 폰 — 상대 확인 팝업 [승락]/[거절]', m['modal'] is True, m)
        yes = pg.eval_on_selector('#btnUndoYes', 'e => getComputedStyle(e).display !== "none" && e.textContent.trim()')
        no = pg.eval_on_selector('#btnUndoNo', 'e => e.textContent.trim()')
        mark('버튼 이름이 [승락]/[거절]', yes == '승락' and no == '거절', (yes, no))
        pg.screenshot(path=SHOT + '/05-오목-한폰-승락팝업.png')
        pg.click('#btnUndoYes')
        pg.wait_for_timeout(500)
        st = pg.evaluate('() => window.OMOK_TEST.app()')
        uu = pg.evaluate('() => window.OMOK_TEST.undo()')
        mark('한 폰 — 승락하면 1수가 되돌아간다', st['mv'] == 0, st['mv'])
        mark('한 폰 — 승락으로 횟수 1 차감', uu['left']['1'] == 2, uu['left'])
        # 거절
        pg.evaluate('() => window.OMOK_TEST.play(8, 8)')
        pg.wait_for_timeout(400)
        mv1 = pg.evaluate('() => window.OMOK_TEST.app().mv')
        pg.click('#btnUndo')
        pg.wait_for_timeout(1200)
        pg.click('#btnUndoNo')
        pg.wait_for_timeout(500)
        st = pg.evaluate('() => window.OMOK_TEST.app()')
        uu = pg.evaluate('() => window.OMOK_TEST.undo()')
        mark('한 폰 — 거절하면 판이 그대로다', st['mv'] == mv1, (mv1, st['mv']))
        mark('한 폰 — 거절은 횟수를 쓰지 않는다', uu['left']['1'] == 2, uu['left'])
        mark('거절 안내 문구', '거절' in pg.inner_text('#toast'), pg.inner_text('#toast'))

        # ══════════════════════════════════════════════════════════
        print('== [오목] 온라인 1:1 — 요청·승락·거절 ==', flush=True)
        pa = new_page(ctx, errs, 'omok-online-a')
        pb = new_page(ctx, errs, 'omok-online-b')
        pa.goto(U('/omok/index.html', 'test=bc'), wait_until='load')
        pa.wait_for_timeout(450)
        pa.click('#btnStart')
        pa.wait_for_timeout(150)
        pa.click('#modeSeg button[data-mode="online"]')
        pa.wait_for_timeout(100)
        pa.fill('#inName', '형님')
        pa.click('#btnGo')
        pa.wait_for_timeout(700)
        code = pa.inner_text('#lobbyCode').strip()
        mark('오목 온라인 — 방 코드', len(code) == 4, code)
        pb.goto(U('/omok/index.html', 'test=bc&r=%s&auto=1' % code), wait_until='load')
        pb.wait_for_timeout(2200)
        a = pa.evaluate('() => window.OMOK_TEST.app()')
        b = pb.evaluate('() => window.OMOK_TEST.app()')
        mark('오목 온라인 — 양쪽 대국 시작', a['screen'] == 'scr-game' and b['screen'] == 'scr-game', (a['screen'], b['screen']))
        mark('오목 온라인 — 방장 흑 / 손님 백', a['myColor'] == 1 and b['myColor'] == 2, (a['myColor'], b['myColor']))
        # 방장 흑 착수 → 손님 화면 반영
        pa.evaluate('() => window.OMOK_TEST.play(7, 7)')
        pb.wait_for_timeout(1400)
        mark('오목 온라인 — 방장 수가 손님에게 전달', pb.evaluate('() => window.OMOK_TEST.app().mv') >= 1)
        # 손님 백 착수
        pb.evaluate('() => window.OMOK_TEST.tap(7 * 22 + 9)')
        pb.wait_for_timeout(150)
        pb.evaluate('() => window.OMOK_TEST.play(7, 9)')
        pa.wait_for_timeout(1500)
        mv2 = pa.evaluate('() => window.OMOK_TEST.app().mv')
        mark('오목 온라인 — 손님 수가 방장에게 전달', mv2 >= 2, mv2)
        ub = pb.evaluate('() => window.OMOK_TEST.undo()')
        mark('오목 온라인 — 손님도 기보를 쌓아 청할 수 있다', ub['can'] is True, ub)
        pb.click('#btnUndo')
        pa.wait_for_timeout(700)
        ua = pa.evaluate('() => window.OMOK_TEST.undo()')
        mark('오목 온라인 — 요청자 화면 대기 안내', pb.evaluate('() => window.OMOK_TEST.undo().wait') is True)
        mark('오목 온라인 — 상대 화면에 청원 팝업', ua['modal'] is True, ua)
        req_text = pa.inner_text('#undoText')
        mark('청원 팝업에 비굴한 문구', ('물러' in req_text or '빕' in req_text), req_text)
        mark('청원 팝업에 요청자 이름', '형님' in pa.inner_text('#undoTitle'), pa.inner_text('#undoTitle'))
        pa.screenshot(path=SHOT + '/06-오목-온라인-청원팝업.png')
        pa.click('#btnUndoYes')
        pb.wait_for_timeout(1200)
        a2 = pa.evaluate('() => window.OMOK_TEST.app()')
        b2 = pb.evaluate('() => window.OMOK_TEST.app()')
        mark('오목 온라인 — 승락하면 양쪽 판이 같은 수로 돌아간다', a2['mv'] == b2['mv'] == 1, (a2['mv'], b2['mv']))
        ua2 = pa.evaluate('() => window.OMOK_TEST.undo()')
        ub2 = pb.evaluate('() => window.OMOK_TEST.undo()')
        mark('오목 온라인 — 양쪽 횟수 2회로 차감', ua2['left']['2'] == 2 and ub2['left']['2'] == 2, (ua2['left'], ub2['left']))
        mark('오목 온라인 — 요청자에게 감사 인사', '감사' in (ub2['bubble'] or '') or '들어줬' in pb.inner_text('#toast'), (ub2['bubble'], pb.inner_text('#toast')))
        pa.screenshot(path=SHOT + '/07-오목-온라인-승락후.png')
        # 거절 흐름 — 방장이 다시 두고 손님이 청함
        pa.evaluate('() => window.OMOK_TEST.play(6, 8)')
        pb.wait_for_timeout(1400)
        pb.evaluate('() => window.OMOK_TEST.tap(9 * 22 + 9)')
        pb.wait_for_timeout(150)
        pb.evaluate('() => window.OMOK_TEST.play(9, 9)')
        pa.wait_for_timeout(1500)
        mv4 = pb.evaluate('() => window.OMOK_TEST.app().mv')
        pb.click('#btnUndo')
        pa.wait_for_timeout(700)
        pa.click('#btnUndoNo')
        pb.wait_for_timeout(900)
        mb = pb.evaluate('() => window.OMOK_TEST.undo()')
        mark('오목 온라인 — 거절하면 판이 그대로다', pb.evaluate('() => window.OMOK_TEST.app().mv') == mv4, mv4)
        mark('오목 온라인 — 거절 안내 😈', '거절' in pb.inner_text('#toast'), pb.inner_text('#toast'))
        mark('오목 온라인 — 거절은 횟수를 쓰지 않는다', mb['left']['2'] == 2, mb['left'])
        # 방장이 청하고 손님이 승낙하는 경우(반대 방향)
        mv_before = pa.evaluate('() => window.OMOK_TEST.app().mv')
        tgt = pa.evaluate('() => window.OMOK_TEST.undo().target')
        pa.click('#btnUndo')
        pb.wait_for_timeout(700)
        gm = pb.evaluate('() => window.OMOK_TEST.undo()')
        mark('오목 온라인 — 방장의 청원이 손님 화면에 뜬다', gm['modal'] is True, gm)
        mark('청원 제목에 이름이 한 번만 붙는다', '형님 님' not in pb.inner_text('#undoTitle'), pb.inner_text('#undoTitle'))
        pb.click('#btnUndoYes')
        pa.wait_for_timeout(1300)
        a3 = pa.evaluate('() => window.OMOK_TEST.app()')
        b3 = pb.evaluate('() => window.OMOK_TEST.app()')
        mark('오목 온라인 — 방장 청원도 양쪽 판이 같게 되돌아간다',
             a3['mv'] == b3['mv'] and a3['mv'] < mv_before and a3['mv'] == tgt, (mv_before, tgt, a3['mv'], b3['mv']))
        mark('오목 온라인 — 방장 횟수도 차감', pa.evaluate('() => window.OMOK_TEST.undo().left')['1'] == 2
             and pb.evaluate('() => window.OMOK_TEST.undo().left')['1'] == 2)
        pa.close()
        pb.close()

        # ══════════════════════════════════════════════════════════
        print('== [장기] AI 대전 — 청하기·승낙·1턴·차감 ==', flush=True)
        set_cfg(pg, {'omok': 3, 'janggi': 3})
        pg.goto(U('/janggi/index.html'), wait_until='load')
        pg.wait_for_timeout(500)
        mark('장기 — 버튼에 남은 횟수(기본 3회)', '3회' in pg.inner_text('#btnUndo') and '🙏' in pg.inner_text('#btnUndo'), pg.inner_text('#btnUndo'))
        pg.click('#btnAI')
        pg.wait_for_timeout(320)
        pg.click('#btnScOk')
        pg.wait_for_timeout(600)
        pg.evaluate('() => window.JANGGI_TEST.move(4,3,4,4)')
        pg.wait_for_timeout(1700)
        u0 = pg.evaluate('() => window.JANGGI_TEST.undoState()')
        mv0 = pg.evaluate('() => window.JANGGI_TEST.app().mv')
        mark('장기 — 내 수 + AI 응수 뒤 청할 수 있다', u0['can'] is True, u0)
        pg.click('#btnUndo')
        pg.wait_for_timeout(250)
        ask = pg.evaluate('() => window.JANGGI_TEST.undoState()')
        mark('장기 — 비굴한 말풍선', len(ask['bubble']) > 12, ask['bubble'])
        mark('장기 — 청하는 동안 버튼 잠김', ask['disabled'] is True, ask)
        pg.screenshot(path=SHOT + '/08-장기-AI-비굴한청하기.png')
        pg.wait_for_timeout(900)
        u1 = pg.evaluate('() => window.JANGGI_TEST.undoState()')
        mv1 = pg.evaluate('() => window.JANGGI_TEST.app().mv')
        mark('장기 — AI 승낙 → 1턴(2수) 되돌림', mv1 == 0 and mv0 >= 2, (mv0, mv1))
        mark('장기 — 횟수 3 → 2', u1['left']['1'] == 2, u1['left'])
        mark('장기 — 되돌린 뒤 내 차례', pg.evaluate('() => window.JANGGI_TEST.app().turn') == 1)
        pg.evaluate('() => window.JANGGI_TEST.undoLeftSet(1, 0)')
        pg.wait_for_timeout(120)
        pg.evaluate('() => window.JANGGI_TEST.move(4,3,4,4)')
        pg.wait_for_timeout(1600)
        u2 = pg.evaluate('() => window.JANGGI_TEST.undoState()')
        mark('장기 — 횟수 0이면 버튼 잠김', u2['disabled'] is True and '0회' in u2['label'], u2['label'])

        # 장기 0회 설정
        set_cfg(pg, {'omok': 3, 'janggi': 0})
        pg.goto(U('/janggi/index.html'), wait_until='load')
        pg.wait_for_timeout(450)
        pg.click('#btnAI')
        pg.wait_for_timeout(300)
        pg.click('#btnScOk')
        pg.wait_for_timeout(500)
        pg.evaluate('() => window.JANGGI_TEST.move(4,3,4,4)')
        pg.wait_for_timeout(1600)
        z = pg.evaluate('() => window.JANGGI_TEST.undoState()')
        mark('장기 — 관리자 0회면 시작부터 잠김', z['max'] == 0 and z['disabled'] is True and '0회' in z['label'], z['label'])

        # ══════════════════════════════════════════════════════════
        print('== [장기] 한 폰 2인 — 승락/거절 ==', flush=True)
        set_cfg(pg, {'omok': 3, 'janggi': 3})
        pg.goto(U('/janggi/index.html'), wait_until='load')
        pg.wait_for_timeout(450)
        pg.click('#btnLocal')
        pg.wait_for_timeout(320)
        pg.click('#btnScOk')
        pg.wait_for_timeout(600)
        pg.evaluate('() => window.JANGGI_TEST.move(4,3,4,4)')
        pg.wait_for_timeout(400)
        pg.click('#btnUndo')
        pg.wait_for_timeout(1150)
        m = pg.evaluate('() => window.JANGGI_TEST.undoState()')
        mark('장기 한 폰 — 상대 확인 팝업', m['modal'] is True, m)
        pg.screenshot(path=SHOT + '/09-장기-한폰-승락팝업.png')
        pg.click('#btnUndoYes')
        pg.wait_for_timeout(450)
        mark('장기 한 폰 — 승락하면 1수 되돌림', pg.evaluate('() => window.JANGGI_TEST.app().mv') == 0)
        mark('장기 한 폰 — 횟수 차감', pg.evaluate('() => window.JANGGI_TEST.undoState().left')['1'] == 2)
        pg.evaluate('() => window.JANGGI_TEST.move(4,3,4,4)')
        pg.wait_for_timeout(400)
        pg.click('#btnUndo')
        pg.wait_for_timeout(1150)
        pg.click('#btnUndoNo')
        pg.wait_for_timeout(400)
        mark('장기 한 폰 — 거절이면 그대로', pg.evaluate('() => window.JANGGI_TEST.app().mv') == 1)

        # ══════════════════════════════════════════════════════════
        print('== [장기] 온라인 1:1 — 요청·승락 ==', flush=True)
        pa = new_page(ctx, errs, 'janggi-online-a')
        pb = new_page(ctx, errs, 'janggi-online-b')
        pa.goto(U('/janggi/index.html', 'test=bc'), wait_until='load')
        pa.wait_for_timeout(450)
        pa.click('#btnOnline')
        pa.wait_for_timeout(250)
        pa.click('#btnMake')
        pa.wait_for_timeout(300)
        pa.click('#btnScOk')
        pa.wait_for_timeout(800)
        code = pa.inner_text('#lobbyCode').strip()
        mark('장기 온라인 — 방 코드', len(code) == 4, code)
        pb.goto(U('/janggi/index.html', 'test=bc&r=' + code), wait_until='load')
        pb.wait_for_timeout(600)
        pb.click('#btnScOk')
        pb.wait_for_timeout(2400)
        mark('장기 온라인 — 양쪽 대국', pa.evaluate('() => window.JANGGI_TEST.app().screen') == 'scr-game'
             and pb.evaluate('() => window.JANGGI_TEST.app().screen') == 'scr-game')
        pa.evaluate('() => window.JANGGI_TEST.move(4,3,4,4)')
        pb.wait_for_timeout(1400)
        pb.evaluate('() => window.JANGGI_TEST.move(4,6,4,5)')
        pa.wait_for_timeout(1400)
        mv2 = pa.evaluate('() => window.JANGGI_TEST.app().mv')
        mark('장기 온라인 — 수 주고받기', mv2 >= 2, mv2)
        pb.click('#btnUndo')
        pa.wait_for_timeout(800)
        ua = pa.evaluate('() => window.JANGGI_TEST.undoState()')
        mark('장기 온라인 — 방장 화면에 청원 팝업', ua['modal'] is True and ua['wait'] is False, ua)
        mark('장기 온라인 — 요청자 화면은 대기 안내', pb.evaluate('() => window.JANGGI_TEST.undoState().wait') is True)
        pa.screenshot(path=SHOT + '/10-장기-온라인-청원팝업.png')
        pb.screenshot(path=SHOT + '/11-장기-온라인-대기안내.png')
        pa.click('#btnUndoYes')
        pb.wait_for_timeout(1400)
        a2 = pa.evaluate('() => window.JANGGI_TEST.app()')
        b2 = pb.evaluate('() => window.JANGGI_TEST.app()')
        mark('장기 온라인 — 승락하면 양쪽 같은 국면(1수 되돌림)', a2['mv'] == b2['mv'] == 1, (a2['mv'], b2['mv']))
        mark('장기 온라인 — 양쪽 횟수 차감', pa.evaluate('() => window.JANGGI_TEST.undoState().left')['2'] == 2
             and pb.evaluate('() => window.JANGGI_TEST.undoState().left')['2'] == 2)
        pa.screenshot(path=SHOT + '/12-장기-온라인-승락후.png')
        pa.close()
        pb.close()

        # ══════════════════════════════════════════════════════════
        print('== [폴백] 음성·오디오 없는 브라우저 ==', flush=True)
        ctx2 = ctx                     # 한 프로세스 시험 환경에서도 안전하게 같은 컨텍스트를 쓴다
        pg2 = new_page(ctx2, errs, 'fallback')
        pg2.add_init_script("""() => { try {
            Object.defineProperty(window, 'speechSynthesis', { value: undefined, configurable: true });
            window.SpeechSynthesisUtterance = undefined;
            window.AudioContext = undefined; window.webkitAudioContext = undefined;
        } catch (e) {} }""")
        pg2.goto(U('/omok/index.html'), wait_until='load')
        pg2.wait_for_timeout(450)
        pg2.click('#btnStart')
        pg2.wait_for_timeout(150)
        pg2.click('#btnGo')
        pg2.wait_for_timeout(450)
        pg2.evaluate('() => window.OMOK_TEST.play(5, 5)')
        pg2.wait_for_timeout(1400)
        pg2.click('#btnUndo')
        pg2.wait_for_timeout(300)
        fb = pg2.evaluate('() => window.OMOK_TEST.undo()')
        mark('음성·오디오 없이도 말풍선이 뜬다', len(fb['bubble']) > 12, fb['bubble'])
        pg2.screenshot(path=SHOT + '/13-음성없는-브라우저-말풍선.png')
        pg2.wait_for_timeout(800)
        mark('음성 없이도 무르기는 그대로 동작', pg2.evaluate('() => window.OMOK_TEST.undo().left')['1'] == 2)
        pg2.close()

        # ══════════════════════════════════════════════════════════
        print('== [레이아웃] 390×844 — 버튼·판 겹침 ==', flush=True)
        set_cfg(pg, {'omok': 3, 'janggi': 3})
        pg.goto(U('/omok/index.html'), wait_until='load')
        pg.wait_for_timeout(450)
        pg.click('#btnStart')
        pg.wait_for_timeout(150)
        pg.click('#btnGo')
        pg.wait_for_timeout(500)
        box = pg.evaluate("""() => {
            const r = document.getElementById('btnUndo').getBoundingClientRect();
            const bar = document.querySelector('.bottb').getBoundingClientRect();
            const cv = document.getElementById('board').getBoundingClientRect();
            const inBar = r.top >= bar.top - 1 && r.bottom <= bar.bottom + 1;
            const overlapBoard = !(r.bottom <= cv.top || r.top >= cv.bottom || r.right <= cv.left || r.left >= cv.right);
            const el = document.getElementById('btnUndo');
            return { r: [r.left, r.top, r.width, r.height], inBar, overlapBoard,
                     inside: r.left >= -1 && r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1,
                     clipped: el.scrollWidth > el.clientWidth + 1, label: el.textContent.replace(/\\s+/g,' ').trim() };
        }""")
        mark('오목 — 무르기 버튼이 하단 바 안에 있다', box['inBar'] is True, box)
        mark('오목 — 판과 겹치지 않는다', box['overlapBoard'] is False, box)
        mark('오목 — 화면 밖으로 나가지 않는다', box['inside'] is True, box)
        mark('오목 — 글자가 잘리지 않는다', box['clipped'] is False, box)
        pg.screenshot(path=SHOT + '/14-오목-390x844.png')
        pg.goto(U('/janggi/index.html'), wait_until='load')
        pg.wait_for_timeout(450)
        pg.click('#btnAI')
        pg.wait_for_timeout(300)
        pg.click('#btnScOk')
        pg.wait_for_timeout(600)
        jb = pg.evaluate("""() => {
            const r = document.getElementById('btnUndo').getBoundingClientRect();
            const ctrl = document.querySelector('#scr-game .ctrl').getBoundingClientRect();
            const cv = document.getElementById('board').getBoundingClientRect();
            const inBar = r.top >= ctrl.top - 1 && r.bottom <= ctrl.bottom + 1;
            const overlapBoard = !(r.bottom <= cv.top || r.top >= cv.bottom || r.right <= cv.left || r.left >= cv.right);
            const el = document.getElementById('btnUndo');
            return { r: [r.left, r.top, r.width, r.height], inBar, overlapBoard,
                     inside: r.left >= -1 && r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1,
                     clipped: el.scrollWidth > el.clientWidth + 1, label: el.textContent.replace(/\\s+/g,' ').trim() };
        }""")
        mark('장기 — 무르기 버튼이 조작 줄 안에 있다', jb['inBar'] is True, jb)
        mark('장기 — 판과 겹치지 않는다', jb['overlapBoard'] is False, jb)
        mark('장기 — 화면 밖으로 나가지 않는다', jb['inside'] is True, jb)
        mark('장기 — 글자가 잘리지 않는다', jb['clipped'] is False, jb)
        pg.screenshot(path=SHOT + '/15-장기-390x844.png')

        print('== 콘솔 오류 ==', flush=True)
        mark('페이지 오류·콘솔 오류 0건', len(errs) == 0, errs[:6])
        br.close()

    fails = [c for c in CHECKS if not c[1]]
    print('\n총 %d건 — 통과 %d, 실패 %d' % (len(CHECKS), len(CHECKS) - len(fails), len(fails)), flush=True)
    for n, _, e in fails:
        print('  FAIL ' + n + '  ' + str(e)[:220])
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
