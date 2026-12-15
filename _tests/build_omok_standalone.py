#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 오목 — 단독 실행본(파일 하나) 만들기.

  python3 work/gh_games/_tests/build_omok_standalone.py

work/gh_games/omok/index.html 의 바깥 스크립트(engine.js · undo_beg.js · portal_gamecfg.js)를
모두 안으로 넣고, 배경 그림(img/bg.jpg)도 data URI 로 바꿔 documents/한판_오목.html 하나로 만든다.
구글 드라이브에 올려 폰에서 바로 열 수 있는 판본이다(포털 접속표시는 넣지 않는다).
"""
import os, re, sys, base64

SRC = '/workspace/work/gh_games/omok'
OUT = '/workspace/documents/한판_오목.html'
ROOT = '/workspace/work/gh_games'


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def main():
    html = read(os.path.join(SRC, 'index.html'))
    eng = read(os.path.join(SRC, 'engine.js'))
    ub = read(os.path.join(ROOT, 'undo_beg.js'))
    gc = read(os.path.join(ROOT, 'portal_gamecfg.js'))

    def inline(script_src, body, tag):
        nonlocal html
        old = '<script src="%s"></script>' % script_src
        if old not in html:
            print('  !! 없음:', old)
            sys.exit(1)
        html = html.replace(old, '<script>\n/* ── %s (안에 넣음) ── */\n%s\n</script>' % (tag, body))

    inline('engine.js', eng, 'engine.js')
    inline('../undo_beg.js', ub, 'undo_beg.js')
    inline('../portal_gamecfg.js', gc, 'portal_gamecfg.js')

    # 배경 그림 — 단독본에는 주소로 둘 수 없으니 data URI 로 넣는다
    bg = os.path.join(SRC, 'img', 'bg.jpg')
    if os.path.exists(bg):
        b64 = base64.b64encode(open(bg, 'rb').read()).decode('ascii')
        html = html.replace('url("img/bg.jpg")', 'url("data:image/jpeg;base64,%s")' % b64)
    else:
        print('  !! 배경 없음:', bg)

    # 포털 접속표시는 단독본에서 쓰지 않는다
    html = html.replace("<script>window.GZ_CFG = { game: 'omok' };</script>\n<script src=\"../portal_presence.js\"></script>", '')

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(html)
    size = os.path.getsize(OUT)
    left = re.findall(r'<script src="([^"]+)"', html)
    print('  단독본:', OUT, '(%.0f KB)' % (size / 1024.0))
    print('  바깥 스크립트 참조:', left if left else '없음(모두 안에 넣음)')
    print('  배경 data URI:', 'ok' if 'img/bg.jpg' not in html else '남아 있음')
    if left or 'img/bg.jpg' in html:
        sys.exit(1)


if __name__ == '__main__':
    main()
