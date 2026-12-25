#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 상하이 — 단독 실행본(파일 하나) 만들기.

  python3 work/gh_games/_tests/build_shanghai_standalone.py

work/gh_games/shanghai/index.html 의 바깥 스크립트(portal_fullscreen.js · layouts.js ·
engine.js · scenes.js · renderer.js · audio.js · app.js)를 모두 안에 넣어
documents/한판_상하이.html 파일 하나로 만든다. 구글 드라이브에 올려 폰에서 바로 열 수 있는 판본
(포털 접속표시·관리자 스크립트는 넣지 않는다 — 성인용 배경 세트는 포털의 관리자 게이트에서만 쓴다).
"""
import os, re, sys, hashlib

SRC = '/workspace/work/gh_games/shanghai'
ROOT = '/workspace/work/gh_games'
OUT = '/workspace/documents/한판_상하이.html'


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def main():
    html = read(os.path.join(SRC, 'index.html'))

    def inline(script_src, path, tag):
        nonlocal html
        old = '<script src="%s"></script>' % script_src
        if old not in html:
            print('  !! 없음:', old); sys.exit(1)
        safe = read(path).replace('</script>', '<\\/script>')
        html = html.replace(old, '<script>\n/* ── %s (안에 넣음) ── */\n%s\n</script>' % (tag, safe))

    inline('../portal_fullscreen.js', os.path.join(ROOT, 'portal_fullscreen.js'), 'portal_fullscreen.js')
    inline('layouts.js', os.path.join(SRC, 'layouts.js'), 'layouts.js')
    inline('engine.js', os.path.join(SRC, 'engine.js'), 'engine.js')
    inline('scenes.js', os.path.join(SRC, 'scenes.js'), 'scenes.js')
    inline('renderer.js', os.path.join(SRC, 'renderer.js'), 'renderer.js')
    inline('audio.js', os.path.join(SRC, 'audio.js'), 'audio.js')
    inline('app.js', os.path.join(SRC, 'app.js'), 'app.js')

    portal_block = ('<script>window.GZ_CFG = Object.assign(window.GZ_CFG || {}, { game: \'shanghai\', quiet: 1 });</script>\n'
                    '<script src="../portal_presence.js"></script>\n'
                    '<script src="../portal_monitor.js"></script>\n'
                    '<script src="../portal_admin.js"></script>')
    if portal_block not in html:
        print('  !! portal 스크립트 블록을 찾지 못함'); sys.exit(1)
    html = html.replace(portal_block, '')

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(html)
    size = os.path.getsize(OUT)
    md5 = hashlib.md5(open(OUT, 'rb').read()).hexdigest()
    left = re.findall(r'<script src="([^"]+)"', html)
    print('  단독본:', OUT, '(%.1f KB)' % (size / 1024.0))
    print('  MD5:', md5)
    print('  바깥 스크립트 참조:', left if left else '없음(모두 안에 넣음)')
    print('  portal 스크립트 제거:', ('portal_presence.js' not in html and 'portal_admin.js' not in html))
    if left or 'portal_presence.js' in html or 'portal_admin.js' in html:
        sys.exit(1)


if __name__ == '__main__':
    main()
