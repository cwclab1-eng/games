#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""배포된 GitHub Pages 사이트를 실제 브라우저로 확인"""
import os, pathlib
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

URL = 'https://cwclab1-eng.github.io/games/abalone/'
OUT = pathlib.Path('/workspace/documents/임금님전복-확인')
errs = []
with sync_playwright() as p:
    b = p.chromium.launch()
    c = b.new_context(viewport={'width': 393, 'height': 851}, device_scale_factor=2,
                      is_mobile=True, has_touch=True, locale='ko-KR', timezone_id='Asia/Seoul')
    pg = c.new_page()
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('console', lambda m: errs.append('console:' + m.text) if m.type == 'error' else None)
    pg.goto(URL, wait_until='networkidle')
    pg.wait_for_timeout(800)
    print('title:', pg.title())
    print('cards:', pg.locator('#productGrid .pcard').count())
    print('url  :', pg.url)
    pg.screenshot(path=str(OUT / '30_라이브_모바일_히어로.png'))

    # 사진이 라이브에서 실제로 실려 오는지
    pg.evaluate("document.getElementById('cooking').scrollIntoView()")
    pg.wait_for_timeout(700)
    pg.evaluate("document.getElementById('shipping').scrollIntoView()")
    pg.wait_for_timeout(700)
    imgs = pg.evaluate("[...document.querySelectorAll('#home img')].map(i=>({src:(i.currentSrc||i.src).split('/').pop(), w:i.naturalWidth}))")
    print('images:', imgs)
    bad = [i for i in imgs if i['w'] <= 0]
    print('이미지 로드:', len(imgs) - len(bad), '/', len(imgs))
    pg.evaluate("document.getElementById('products').scrollIntoView()")
    pg.wait_for_timeout(400)
    pg.screenshot(path=str(OUT / '33_라이브_상품.png'))
    pg.evaluate("document.getElementById('shipping').scrollIntoView()")
    pg.wait_for_timeout(400)
    pg.screenshot(path=str(OUT / '34_라이브_포장배송.png'))
    pg.evaluate("window.scrollTo(0,0)")
    pg.wait_for_timeout(300)
    pg.locator('#productGrid .pcard').nth(1).locator('[data-order]').click()
    pg.wait_for_selector('#orderMask.open')
    pg.fill('#recvName', '홍길동'); pg.fill('#recvPhone', '010-1234-5678'); pg.fill('#recvAddr', '서울 구로구 천왕로 12')
    pg.locator('#agree').check()
    pg.locator('#orderSubmit').click()
    pg.wait_for_selector('#doneMask.open')
    print('live order:', pg.locator('#doneNo').inner_text(), pg.locator('#doneAmount').inner_text())
    pg.screenshot(path=str(OUT / '31_라이브_주문완료.png'))
    pg.locator('#doneMask .sheet-close').click()
    pg.locator('#topAdminBtn').click()
    pg.fill('#adminPw', '1234')
    pg.locator('#adminLoginForm button[type=submit]').click()
    pg.wait_for_selector('#adminPanel.open')
    print('admin today:', pg.locator('#dToday').inner_text(), '| sales:', pg.locator('#dSales').inner_text())
    pg.screenshot(path=str(OUT / '32_라이브_관리자.png'))
    pg.locator('#adminTabs button[data-tab=photos]').click()
    pg.wait_for_timeout(600)
    print('photo slots:', pg.locator('#photoEditors .photo-item').count())
    pg.screenshot(path=str(OUT / '35_라이브_관리자_사진.png'))
    print('errors:', errs)
    b.close()
