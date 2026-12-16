#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 장기 — 단독 실행본(파일 하나) 만들기.

  python3 work/gh_games/_tests/build_janggi_standalone.py

work/gh_games/janggi/index.html 의 바깥 스크립트(portal_fullscreen.js · engine.js · net.js)를
모두 안으로 넣어 documents/한판_장기.html 파일 하나로 만든다.
구글 드라이브에 올려 폰에서 바로 열 수 있는 판본이다(포털 접속표시는 넣지 않는다).
"""
import base64, os, re, sys

SRC = '/workspace/work/gh_games/janggi'
OUT = '/workspace/documents/한판_장기.html'


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def main():
    html = read(os.path.join(SRC, 'index.html'))
    pfs = read('/workspace/work/gh_games/portal_fullscreen.js')
    eng = read(os.path.join(SRC, 'engine.js'))
    net = read(os.path.join(SRC, 'net.js'))
    ub = read('/workspace/work/gh_games/undo_beg.js')
    gc = read('/workspace/work/gh_games/portal_gamecfg.js')

    def inline(script_src, body, tag):
        nonlocal html
        old = '<script src="%s"></script>' % script_src
        if old not in html:
            print('  !! 없음:', old)
            sys.exit(1)
        html = html.replace(old, '<script>\n/* ── %s (안에 넣음) ── */\n%s\n</script>' % (tag, body))

    inline('../portal_fullscreen.js', pfs, 'portal_fullscreen.js')
    inline('engine.js', eng, 'engine.js')
    inline('net.js', net, 'net.js')
    inline('../undo_beg.js', ub, 'undo_beg.js')
    inline('../portal_gamecfg.js', gc, 'portal_gamecfg.js')

    # 대국 화면 위·아래 미소녀 일러스트 — 단독본은 파일 하나로 열리므로 WebP 를 base64 data URI 로 안에 넣는다
    for asset in ('janggi-muse-top.webp', 'janggi-muse-bot.webp'):
        ap = os.path.join(SRC, 'assets', asset)
        with open(ap, 'rb') as f:
            uri = 'data:image/webp;base64,' + base64.b64encode(f.read()).decode('ascii')
        rel = 'assets/' + asset
        if rel not in html:
            print('  !! 없음:', rel)
            sys.exit(1)
        html = html.replace(rel, uri)

    # 포털 접속표시는 단독본에서 쓰지 않는다
    html = html.replace('<script>window.GZ_CFG = { game: \'janggi\' };</script>\n<script src="../portal_presence.js"></script>', '')
    # 포털 전용 안내(접속 표시) 자리표시 정리
    html = html.replace('data-pfs-own', 'data-pfs-own')

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(html)
    size = os.path.getsize(OUT)
    # 남은 바깥 참조 확인
    left = re.findall(r'<script src="([^"]+)"', html)
    print('  단독본:', OUT, '(%.0f KB)' % (size / 1024.0))
    print('  바깥 스크립트 참조:', left if left else '없음(모두 안에 넣음)')
    left_img = re.findall(r'src="(assets/[^"]+)"', html)
    print('  남은 assets 참조:', left_img if left_img else '없음(이미지 모두 data URI 로 넣음)')
    if left:
        sys.exit(1)


if __name__ == '__main__':
    main()
