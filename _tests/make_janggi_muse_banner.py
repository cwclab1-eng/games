#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""한판 장기 — 위·아래 공백용 미소녀 일러스트 배너(투명 WebP) 만들기.

  python3 work/gh_games/_tests/make_janggi_muse_banner.py

원본: documents/한판-장기-미소녀-확인/원본/src_top.png(아래를 내려다보며 턱 괴고 고민),
      documents/한판-장기-미소녀-확인/원본/src_bot.png(올려다보며 턱 괴고 고민)
결과: work/gh_games/janggi/assets/janggi-muse-top.webp / janggi-muse-bot.webp
      (1080×192, 투명 배경 위에 타원형 카메오 마스크 · 네이비 글로우 · 금빛 보케)
"""
import os, random
from PIL import Image, ImageDraw, ImageFilter
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.abspath(os.path.join(HERE, '..', 'janggi', 'assets'))
DOCS = '/workspace/documents/한판-장기-미소녀-확인'
SRCDIR = os.path.join(DOCS, '원본')
W, H = 1080, 192


def soft_ellipse(xx, yy, cx, cy, rx, ry, feather):
    d = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
    return np.clip((1.0 - d) / feather, 0, 1)


def subject_layer(src, box, masks, th, fade_bot, fade_side):
    im = Image.open(src).convert('RGB').crop(box)
    x0, y0, x1, y1 = box
    orig_w, orig_h = im.size
    tw = round(orig_w * th / orig_h)
    sub = im.resize((tw, th), Image.LANCZOS).convert('RGBA')
    xs = np.linspace(x0, x1, tw, dtype=np.float32)[None, :]
    ys = np.linspace(y0, y1, th, dtype=np.float32)[:, None]
    a = np.zeros((th, tw), dtype=np.float32)
    for (cx, cy, rx, ry, fe) in masks:
        a = np.maximum(a, soft_ellipse(xs, ys, cx, cy, rx, ry, fe))
    yy = np.linspace(0, 1, th, dtype=np.float32)[:, None]
    xx = np.linspace(0, 1, tw, dtype=np.float32)[None, :]
    a *= np.clip((1 - yy) / fade_bot, 0, 1)
    a *= np.clip(xx / fade_side, 0, 1) * np.clip((1 - xx) / fade_side, 0, 1)
    print('   edge max alpha: top %.3f bottom %.3f left %.3f right %.3f' %
          (a[0].max(), a[-1].max(), a[:, 0].max(), a[:, -1].max()))
    arr = np.array(sub)
    arr[..., 3] = np.clip(a * 255, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, 'RGBA')


def backdrop(seed):
    base = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    glow = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(glow)
    d.ellipse([W * 0.5 - 340, -60, W * 0.5 + 340, H + 60], fill=(22, 36, 64, 170))
    glow = glow.filter(ImageFilter.GaussianBlur(46))
    base = Image.alpha_composite(base, glow)
    g2 = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(g2)
    d2.ellipse([W * 0.5 - 175, -30, W * 0.5 + 175, H + 30], fill=(96, 66, 34, 60))
    g2 = g2.filter(ImageFilter.GaussianBlur(38))
    base = Image.alpha_composite(base, g2)
    rnd = random.Random(seed)
    dots = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d3 = ImageDraw.Draw(dots)
    for _ in range(40):
        x = rnd.gauss(W * 0.5, 260)
        y = rnd.uniform(10, H - 10)
        if x < 12 or x > W - 12:
            continue
        r = rnd.choice([1.2, 1.6, 2.0, 2.6, 3.2])
        al = rnd.randint(30, 120)
        col = rnd.choice([(255, 205, 120), (255, 226, 170), (232, 176, 96), (255, 240, 200)])
        d3.ellipse([x - r, y - r, x + r, y + r], fill=col + (al,))
    dots = dots.filter(ImageFilter.GaussianBlur(0.9))
    base = Image.alpha_composite(base, dots)
    return base


def build(src, box, masks, out, seed, preview=None):
    th = int(H * 0.90)
    bg = backdrop(seed)
    sub = subject_layer(src, box, masks, th, fade_bot=0.30, fade_side=0.10)
    bg.alpha_composite(sub, ((W - sub.width) // 2, H - th))
    bg.save(out, 'WEBP', quality=84, method=6)
    print('  ->', out, bg.size, 'bytes', os.path.getsize(out))
    if preview:
        p = Image.new('RGBA', (780, 138), (14, 16, 20, 255))
        p.alpha_composite(bg.resize((780, 138), Image.LANCZOS))
        p.save(preview)


def main():
    top = os.path.join(SRCDIR, 'src_top.png')
    bot = os.path.join(SRCDIR, 'src_bot.png')
    # 위: 위에서 아래(장기판)를 내려다보며 턱 괴고 고민 — 머리·턱 괴는 손·어깨 윗부분
    build(top, (204, 96, 654, 704),
          [(425, 350, 200, 235, 0.44), (430, 650, 210, 150, 0.50)],
          os.path.join(ASSETS, 'janggi-muse-top.webp'), 11,
          os.path.join(DOCS, '00-배너-미리보기-위.png'))
    # 아래: 살짝 올려다보며 턱 괴고 고민 — 머리·턱 괴는 손·어깨 윗부분
    build(bot, (206, 96, 668, 705),
          [(445, 362, 190, 240, 0.44), (445, 660, 210, 150, 0.50)],
          os.path.join(ASSETS, 'janggi-muse-bot.webp'), 23,
          os.path.join(DOCS, '00-배너-미리보기-아래.png'))


if __name__ == '__main__':
    main()
