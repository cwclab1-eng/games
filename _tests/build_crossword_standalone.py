#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 한국사 낱말퍼즐 — 단독 실행본(파일 하나) 만들기.

  python3 work/gh_games/_tests/build_crossword_standalone.py

work/gh_games/crossword/index.html 의 바깥 스크립트(portal_fullscreen.js · data.js · engine.js · net.js)를
모두 안으로 넣어 documents/한판_한국사_낱말퍼즐.html 파일 하나로 만든다.
구글 드라이브에 올려 폰에서 바로 열 수 있는 판본이다(포털 접속표시는 넣지 않는다).
"""
import os, re, sys

SRC = '/workspace/work/gh_games/crossword'
ROOT = '/workspace/work/gh_games'
OUT = '/workspace/documents/한판_한국사_낱말퍼즐.html'


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def main():
    html = read(os.path.join(SRC, 'index.html'))
    pfs = read(os.path.join(ROOT, 'portal_fullscreen.js'))
    data = read(os.path.join(SRC, 'data.js'))
    eng = read(os.path.join(SRC, 'engine.js'))
    net = read(os.path.join(SRC, 'net.js'))

    def inline(script_src, body, tag):
        nonlocal html
        old = '<script src="%s"></script>' % script_src
        if old not in html:
            print('  !! 없음:', old); sys.exit(1)
        # </script> 가 본문에 있으면 인라인 깨짐 방지
        safe = body.replace('</script>', '<\\/script>')
        html = html.replace(old, '<script>\n/* ── %s (안에 넣음) ── */\n%s\n</script>' % (tag, safe))

    inline('../portal_fullscreen.js', pfs, 'portal_fullscreen.js')
    inline('data.js', data, 'data.js')
    inline('engine.js', eng, 'engine.js')
    inline('net.js', net, 'net.js')

    # 포털 접속표시는 단독본에서 쓰지 않는다 (외부 MQTT 연결 시도·닉네임 안내 제거)
    old_cfg = "<script>window.GZ_CFG = { game: 'crossword', quiet: true };</script>\n<script src=\"../portal_presence.js\"></script>"
    if old_cfg not in html:
        print('  !! portal_presence 블록을 찾지 못함'); sys.exit(1)
    html = html.replace(old_cfg, '')

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(html)
    size = os.path.getsize(OUT)
    left = re.findall(r'<script src="([^"]+)"', html)
    print('  단독본:', OUT, '(%.0f KB)' % (size / 1024.0))
    print('  바깥 스크립트 참조:', left if left else '없음(모두 안에 넣음)')
    print('  portal_presence 제거:', 'portal_presence.js' not in html)
    if left or 'portal_presence.js' in html:
        sys.exit(1)


if __name__ == '__main__':
    main()
