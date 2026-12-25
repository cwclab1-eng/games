#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 땅따먹기 — 단독 실행본(파일 하나) 만들기.

  python3 work/gh_games/_tests/build_land_standalone.py

work/gh_games/land/index.html 의 바깥 스크립트(portal_fullscreen.js · engine.js · art.js ·
audio.js · renderer.js · custom_bg.js · app.js)를 모두 안으로 넣어
documents/한판_땅따먹기.html 파일 하나로 만든다.
포털 접속표시·포털 관리자(portal_presence/monitor/admin)는 단독본에서 쓰지 않는다.
구글 드라이브에 올려 폰에서 바로 열 수 있는 판본이다.
"""
import os, re, sys

SRC = '/workspace/work/gh_games/land'
ROOT = '/workspace/work/gh_games'
OUT = '/workspace/documents/한판_땅따먹기.html'


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def main():
    html = read(os.path.join(SRC, 'index.html'))

    def inline(script_src, body, tag):
        nonlocal html
        old = '<script src="%s"></script>' % script_src
        if old not in html:
            print('  !! 없음:', old); sys.exit(1)
        safe = body.replace('</script>', '<\\/script>')
        html = html.replace(old, '<script>\n/* ── %s (안에 넣음) ── */\n%s\n</script>' % (tag, safe))

    inline('../portal_fullscreen.js', read(os.path.join(ROOT, 'portal_fullscreen.js')), 'portal_fullscreen.js')
    inline('engine.js', read(os.path.join(SRC, 'engine.js')), 'engine.js')
    inline('art.js', read(os.path.join(SRC, 'art.js')), 'art.js')
    inline('audio.js', read(os.path.join(SRC, 'audio.js')), 'audio.js')
    inline('renderer.js', read(os.path.join(SRC, 'renderer.js')), 'renderer.js')
    inline('custom_bg.js', read(os.path.join(SRC, 'custom_bg.js')), 'custom_bg.js')
    inline('app.js', read(os.path.join(SRC, 'app.js')), 'app.js')

    # 포털 접속표시·포털 관리자 블록은 단독본에서 뺀다(외부 MQTT 연결 시도·관리자 패널 제거)
    m = re.search(r"<script>window\.GZ_CFG = Object\.assign\(window\.GZ_CFG \|\| \{\}, \{ game: 'land', quiet: 1 \}\);</script>\s*"
                  r"<script src=\"\.\./portal_presence\.js\"></script>\s*"
                  r"<script src=\"\.\./portal_monitor\.js\"></script>\s*"
                  r"<script src=\"\.\./portal_admin\.js\"></script>\s*"
                  r"<script>.*?</script>\s*(?=</body>)", html, re.S)
    if not m:
        print('  !! 포털 관리자 블록을 찾지 못함'); sys.exit(1)
    html = html[:m.start()] + html[m.end():]

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(html)
    size = os.path.getsize(OUT)
    left = re.findall(r'<script src="([^"]+)"', html)
    portal_left = ('src="../portal' in html) or ('window.GZ_CFG' in html)
    print('  단독본:', OUT, '(%.0f KB)' % (size / 1024.0))
    print('  바깥 스크립트 참조:', left if left else '없음(모두 안에 넣음)')
    print('  포털 접속표시·관리자 블록 제거:', not portal_left)
    if left or portal_left:
        sys.exit(1)


if __name__ == '__main__':
    main()
