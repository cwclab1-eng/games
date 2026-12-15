#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 맞고 · 한판 7포커 — 단독 실행본(파일 하나) 만들기.

  python3 work/gh_games/_tests/build_matgo_poker7_standalone.py

두 게임은 그림·소리·스크립트가 이미 index.html 안에 들어 있어서, 포털 접속표시·관리자
스크립트(바깥 파일 두 개)만 떼면 파일 하나로 그대로 돈다.
결과: documents/한판_맞고.html · documents/한판_7포커.html
"""
import os, re, sys

GH = '/workspace/work/gh_games'
DOCS = '/workspace/documents'

TARGETS = [
    ('matgo', '한판_맞고.html'),
    ('poker7', '한판_7포커.html'),
]


def main():
    for game, out in TARGETS:
        src = os.path.join(GH, game, 'index.html')
        with open(src, encoding='utf-8') as f:
            html = f.read()
        before = html
        # 포털 접속표시·관리자(바깥 스크립트)만 뺀다 — 게임 코드는 그대로
        html = re.sub(r'<script>window\.GZ_CFG[^\n]*</script>\n?', '', html)
        html = html.replace('<script src="../portal_presence.js"></script>\n', '')
        html = html.replace('<script src="../portal_admin.js"></script>\n', '')
        if html == before:
            print('  !! 바뀐 것이 없습니다(구조 확인 필요):', src)
            sys.exit(1)
        left = re.findall(r'<script src="([^"]+)"', html)
        if left:
            print('  !! 바깥 스크립트가 남아 있습니다:', left)
            sys.exit(1)
        dst = os.path.join(DOCS, out)
        with open(dst, 'w', encoding='utf-8') as f:
            f.write(html)
        print('  단독본:', dst, '(%.0f KB)' % (os.path.getsize(dst) / 1024.0))


if __name__ == '__main__':
    main()
