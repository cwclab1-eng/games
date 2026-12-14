#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""임금님 전복 판매 페이지 빌드 — _src 조각을 index.html 하나로 합친다."""
import pathlib, re, sys

base = pathlib.Path(__file__).resolve().parent
parts = ['00_head.html', '10_header.html', '20_content.html', '30_modals.html', '40_app.js']
out = ''.join((base / p).read_text(encoding='utf-8') for p in parts)
target = base.parent / 'index.html'
target.write_text(out, encoding='utf-8')

# 간단한 짝 검사
opens = len(re.findall(r'<div\b', out)); closes = out.count('</div>')
print('built', target, len(out), 'bytes')
print('div', opens, '/', closes, 'OK' if opens == closes else 'MISMATCH')
print('script', out.count('<script'), out.count('</script>'))
