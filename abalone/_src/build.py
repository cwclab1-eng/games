#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""임금님 전복 판매 페이지 빌드

  - index.html                  : GitHub Pages 배포본 (사진은 images/*.jpg 상대 경로)
  - documents/임금님_전복_판매.html : 단독 실행본 (사진을 base64 로 박아 넣어 file:// 에서도 보임)
"""
import pathlib, re, base64

base = pathlib.Path(__file__).resolve().parent            # .../abalone/_src
app = base.parent                                          # .../abalone
ws = app.parents[2]                                        # /workspace
parts = ['00_head.html', '10_header.html', '20_content.html',
         '30_modals.html', '35_photos.js', '40_app.js']

out = ''.join((base / p).read_text(encoding='utf-8') for p in parts)
target = app / 'index.html'
target.write_text(out, encoding='utf-8')

# 간단한 짝 검사
opens = len(re.findall(r'<div\b', out)); closes = out.count('</div>')
print('built', target, len(out), 'bytes')
print('div', opens, '/', closes, 'OK' if opens == closes else 'MISMATCH')
print('script', out.count('<script'), out.count('</script>'))

# ---- 단독 실행본: images/xxx.jpg → data:image/jpeg;base64,... ----
#  HTML 의 src="images/..." 는 빈 GIF 로 바꿔 둔다(10장을 두 번 들고 다니지 않도록).
#  사진은 35_photos.js 의 기본값 맵에서 한 번만 인라인되고, 화면은 renderPhotos() 가 채운다.
IMG_RE = re.compile(r'images/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)')
BLANK = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'
used = []

standalone = re.sub(r'src="images/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)"', 'src="' + BLANK + '"', out)

def repl(m):
    rel = m.group(0)
    f = app / rel
    if not f.exists():
        print('  ! 없음:', rel)
        return rel
    used.append(f)
    return 'data:image/jpeg;base64,' + base64.b64encode(f.read_bytes()).decode('ascii')

standalone = IMG_RE.sub(repl, standalone)
doc_dir = ws / 'documents'
if doc_dir.is_dir():
    sp = doc_dir / '임금님_전복_판매.html'
    sp.write_text(standalone, encoding='utf-8')
    total = sum(f.stat().st_size for f in used)
    print('standalone', sp, len(standalone), 'bytes  (사진 %d장/%.0fKB 인라인, 지금 남은 images 참조 %d)'
          % (len(used), total / 1024, len(IMG_RE.findall(standalone))))
else:
    print('documents 폴더가 없어 단독 실행본은 만들지 않았습니다:', doc_dir)
