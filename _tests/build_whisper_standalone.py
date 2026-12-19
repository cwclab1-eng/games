#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""🎧 이어폰 AI 비서(실시간 양방향 통역) — 단독 실행본(파일 하나) 만들기.

  python3 work/gh_games/_tests/build_whisper_standalone.py

work/gh_games/whisper/index.html 은 CSS·JS 가 모두 안에 들어 있어 바깥 의존성이 없다.
그대로 documents/실시간_AI_귓속말_코치.html 로 복사해 구글 드라이브에 올려 폰에서 바로 열 수 있게 한다.
(외부 그림·글꼴·스크립트 링크가 없는지 확인한 뒤 저장)
"""
import os, re, sys

SRC = '/workspace/work/gh_games/whisper/index.html'
OUT = '/workspace/documents/실시간_AI_귓속말_코치.html'


def main():
    html = open(SRC, encoding='utf-8').read()
    ext = re.findall(r'<(?:script|link|img)[^>]+(?:src|href)\s*=\s*["\'](https?:)?//', html, re.I)
    if ext:
        print('바깥 의존성 발견:', ext[:3]); sys.exit(1)
    if 'viewport' not in html or '이어폰 AI 비서' not in html:
        print('본문 확인 실패'); sys.exit(1)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(html)
    print('저장:', OUT, len(html), 'bytes')


if __name__ == '__main__':
    main()
