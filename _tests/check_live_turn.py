#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""라이브 확인 — 한판 장기·오목 (2026-12-16 수정: 특수기호 발음 제거·착수음·차례 표시).

  python3 work/gh_games/_tests/check_live_turn.py

https://cwclab1-eng.github.io/games/janggi/ · /omok/ 를 실제로 열어
  · UndoBeg v2(cleanSpeech) 가 실렸는지
  · 차례 배지·카드 [지금 차례] 가 맞게 바뀌는지
  · 콘솔·페이지 오류 0건인지
를 확인하고 라이브 스크린샷을 documents/한판-턴표시-확인/ 에 저장한다.
"""
import os, sys
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

SHOT = '/workspace/documents/한판-턴표시-확인'
JURL = 'https://cwclab1-eng.github.io/games/janggi/'
OURL = 'https://cwclab1-eng.github.io/games/omok/'
RES = []


def mark(name, ok, extra=''):
    RES.append((name, bool(ok)))
    print(('  OK   ' if ok else '  FAIL ') + name + (('  << ' + str(extra)[:200]) if (extra and not ok) else ''), flush=True)


def main():
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox', '--disable-dev-shm-usage'] +
                               os.environ.get('LIVE_BROWSER_ARGS', '').split())
        ctx = br.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2)
        ctx.add_init_script(
            "try{localStorage.setItem('gamezone.profile.v1',JSON.stringify({uid:'uLIVE01',nick:'석호',since:Date.now()}))}catch(e){}")
        errs = []

        def page():
            pg = ctx.new_page()
            pg.on('pageerror', lambda e: errs.append(str(e)))
            return pg

        print('== 라이브 : 한판 장기 ==', flush=True)
        pg = page()
        pg.goto(JURL, wait_until='load')
        pg.wait_for_timeout(1500)
        mark('장기 — 라이브 엔진·UndoBeg v2', pg.evaluate('() => !!window.JANGGI_ENGINE && window.UndoBeg && window.UndoBeg.version === 2'))
        mark('장기 — 특수기호 정제', pg.evaluate('() => window.UndoBeg.cleanSpeech("형님~ 제발! (딱 한 번만)")') == '형님 제발 딱 한 번만')
        pg.click('#btnAI')
        pg.wait_for_timeout(350)
        pg.click('#btnScOk')
        pg.wait_for_timeout(700)
        ui = pg.evaluate('() => window.JANGGI_TEST.turnUi()')
        mark('장기 — 내 차례 (초) · 초 카드 [지금 차례]', ui['chip'] == '내 차례 (초)' and 'turn-on' in ui['cardL'] and ui['nowL'] != 'none', ui)
        pg.screenshot(path=SHOT + '/10-라이브-장기-AI-내차례-초.png')
        u2 = pg.evaluate('() => { window.JANGGI_TEST.move(4, 3, 4, 4); return window.JANGGI_TEST.turnUi(); }')
        mark('장기 — 내 수 직후 상대 차례 (한) · 한 카드 [지금 차례]', u2['chip'] == '상대 차례 (한)' and 'turn-on' in u2['cardR'] and u2['nowR'] != 'none', u2)
        pg.wait_for_timeout(1400)
        u3 = pg.evaluate('() => window.JANGGI_TEST.turnUi()')
        mark('장기 — AI 응수 뒤 다시 내 차례 (초)', u3['chip'] == '내 차례 (초)' and 'turn-on' in u3['cardL'], u3)
        pg.close()

        print('== 라이브 : 한판 오목 ==', flush=True)
        pg = page()
        pg.goto(OURL, wait_until='load')
        pg.wait_for_timeout(1500)
        mark('오목 — 라이브 엔진·UndoBeg v2', pg.evaluate('() => !!window.OMOK_ENGINE && window.UndoBeg && window.UndoBeg.version === 2'))
        pg.click('#btnStart')
        pg.wait_for_timeout(180)
        pg.click('#btnGo')
        pg.wait_for_timeout(3300)
        t1 = pg.evaluate('() => window.OMOK_TEST.turnUi()')
        mark('오목 — 위 배지·상태 "내 차례 (흑 ●)" · 내 카드 [지금 차례]',
             t1['badgeMain'] == '내 차례' and t1['badgeSub'] == '흑 ●' and t1['status'] == '내 차례 (흑 ●)'
             and 'on' in t1['chipMe'].split() and 'on' in t1['cntMe'].split(), t1)
        pg.screenshot(path=SHOT + '/11-라이브-오목-AI-내차례-흑.png')
        t2 = pg.evaluate('() => { window.OMOK_TEST.play(7, 7); return window.OMOK_TEST.turnUi(); }')
        mark('오목 — 내 수 직후 "상대 차례 (백 ○)" · 상대 카드 [지금 차례]',
             t2['badgeMain'] == '상대 차례' and t2['badgeSub'] == '백 ○' and t2['status'] == '상대 차례 (백 ○)'
             and 'on' in t2['chipOp'].split() and 'on' in t2['cntOp'].split(), t2)
        pg.wait_for_timeout(1400)
        t3 = pg.evaluate('() => window.OMOK_TEST.turnUi()')
        mark('오목 — AI 응수 뒤 다시 "내 차례 (흑 ●)"', t3['status'] == '내 차례 (흑 ●)' and 'on' in t3['chipMe'].split(), t3)
        pg.close()

        print('== 콘솔 오류 ==', flush=True)
        mark('페이지 오류 0건', len(errs) == 0, errs[:4])
        br.close()
    fails = [r for r in RES if not r[1]]
    print('\n라이브 확인 %d건 — 통과 %d, 실패 %d' % (len(RES), len(RES) - len(fails), len(fails)), flush=True)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
