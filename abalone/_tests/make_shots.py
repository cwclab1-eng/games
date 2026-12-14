#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""임금님 전복 — 검수용 스크린샷 생성 (깨끗한 기본 상태 + 예시 주문 3건)"""
import os, threading, functools, http.server, socketserver, pathlib, json, time, glob
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

ROOT = '/workspace/work/gh_games/abalone'
OUT = pathlib.Path('/workspace/documents/임금님전복-확인')
OUT.mkdir(parents=True, exist_ok=True)
for f in OUT.glob('_quick_*'):
    f.unlink()
for f in OUT.glob('_업로드용_샘플*'):
    f.unlink()
for f in OUT.glob('[0-9][0-9]_*.png'):
    f.unlink()
for f in OUT.glob('*_관리자_사진설정.png'):
    f.unlink()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
srv = Server(('127.0.0.1', 0), handler)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = 'http://127.0.0.1:%d/index.html' % port

DEMO = [
    {
        'no': 'JW261213-0002', 'at': '2026-12-13T15:20:00+09:00',
        'buyerName': '김영희', 'buyerPhone': '010-9876-5432',
        'recvName': '김영희', 'recvPhone': '010-9876-5432',
        'recvAddr': '경기 부천시 소사구 경인로 100', 'recvAddr2': '2층 201호',
        'recvMemo': '부재 시 경비실에 맡겨 주세요', 'productId': 'p89', 'spec': '8~9미', 'kg': 2,
        'unitPrice': 49000, 'productTotal': 98000, 'gift': True, 'giftFee': 3000, 'brush': True,
        'shipFee': 0, 'total': 101000, 'wantDate': '2026-12-15', 'pay': 'bank',
        'status': '입금완료', 'courier': '우체국택배', 'tracking': '', 'memo': ''
    },
    {
        'no': 'JW261213-0003', 'at': '2026-12-13T18:05:00+09:00',
        'buyerName': '이철수', 'buyerPhone': '010-2222-3333',
        'recvName': '박선영', 'recvPhone': '010-4444-5555',
        'recvAddr': '서울 구로구 천왕로 12', 'recvAddr2': '3층',
        'recvMemo': '선물입니다. 카드에 "생일 축하해요"라고 적어 주세요', 'productId': 'p67', 'spec': '6~7미', 'kg': 1,
        'unitPrice': 58000, 'productTotal': 58000, 'gift': True, 'giftFee': 3000, 'brush': False,
        'shipFee': 0, 'total': 61000, 'wantDate': '2026-12-16', 'pay': 'bank',
        'status': '발송완료', 'courier': '우체국택배', 'tracking': '6521-1234-5678', 'memo': ''
    },
]


def shot(page, name, full=False):
    page.screenshot(path=str(OUT / name), full_page=full)
    print('  saved', name)


def preload(page):
    """lazy 사진까지 모두 그려지도록 페이지를 끝까지 훑고 맨 위로 돌아온다."""
    h = page.evaluate('document.body.scrollHeight')
    y = 0
    while y < h:
        page.evaluate('window.scrollTo(0, %d)' % y)
        page.wait_for_timeout(70)
        y += 700
        h = page.evaluate('document.body.scrollHeight')
    page.evaluate('window.scrollTo(0,0)')
    page.wait_for_timeout(900)


with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={'width': 393, 'height': 851}, device_scale_factor=2,
                              is_mobile=True, has_touch=True, locale='ko-KR', timezone_id='Asia/Seoul')
    page = ctx.new_page()
    page.goto(URL, wait_until='networkidle')
    page.wait_for_timeout(500)

    shot(page, '01_모바일_히어로.png')
    preload(page)
    page.evaluate("document.getElementById('mobileCta').style.display='none'")
    shot(page, '02_모바일_전체.png', full=True)
    page.evaluate("document.getElementById('mobileCta').style.display=''")

    page.evaluate("document.getElementById('products').scrollIntoView()")
    page.wait_for_timeout(450)
    shot(page, '03_모바일_상품.png')

    page.evaluate("document.getElementById('cooking').scrollIntoView()")
    page.wait_for_timeout(450)
    shot(page, '04_모바일_요리.png')

    page.evaluate("document.getElementById('shipping').scrollIntoView()")
    page.wait_for_timeout(450)
    shot(page, '05_모바일_포장배송.png')

    page.evaluate("document.getElementById('lookup').scrollIntoView()")
    page.wait_for_timeout(450)
    shot(page, '06_모바일_주문조회.png')

    # 요리 모달
    page.evaluate("document.getElementById('cooking').scrollIntoView()")
    page.wait_for_timeout(300)
    page.locator('#recipeGrid .rcard').nth(1).click()
    page.wait_for_selector('#recipeMask.open')
    page.wait_for_timeout(300)
    shot(page, '07_모바일_요리상세.png')
    page.locator('#recipeMask .sheet-close').click()
    page.wait_for_timeout(200)

    # 주문서
    page.evaluate("document.getElementById('products').scrollIntoView()")
    page.wait_for_timeout(300)
    page.locator('#productGrid .pcard').nth(1).locator('[data-order]').click()
    page.wait_for_selector('#orderMask.open')
    page.fill('#recvName', '홍길동')
    page.fill('#recvPhone', '010-1234-5678')
    page.fill('#recvAddr', '서울 구로구 천왕로 12')
    page.fill('#recvAddr2', '3층')
    page.fill('#recvMemo', '문 앞에 두고 문자 주세요')
    page.fill('#wantDate', '2026-12-16')
    page.locator('#optGift').check()
    page.wait_for_timeout(250)
    shot(page, '08_모바일_주문서.png')
    page.locator('#orderMask .sheet-body').evaluate("el => el.parentElement.parentElement.scrollTop = 900")
    page.wait_for_timeout(350)
    shot(page, '09_모바일_주문서_결제.png')

    # 주문 완료
    page.locator('#agree').check()
    page.locator('#orderSubmit').click()
    page.wait_for_selector('#doneMask.open')
    page.wait_for_timeout(400)
    shot(page, '10_모바일_주문완료.png')
    page.locator('#doneMask .sheet-close').click()

    # 주문 조회
    page.evaluate("document.getElementById('lookup').scrollIntoView()")
    page.wait_for_timeout(300)
    page.fill('#lookupNo', page.evaluate("JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')).orders[0].no"))
    page.locator('#lookupNoForm button[type=submit]').click()
    page.wait_for_timeout(300)
    shot(page, '11_모바일_주문조회_결과.png')

    # 예시 주문 2건 주입
    page.evaluate("""(demo) => {
        const k = 'imgeumnim_abalone_v1';
        const s = JSON.parse(localStorage.getItem(k));
        s.orders = s.orders.concat(demo);
        s.orders.sort((a,b) => new Date(b.at) - new Date(a.at));
        s.seq = 3;
        localStorage.setItem(k, JSON.stringify(s));
    }""", DEMO)
    page.reload(wait_until='networkidle')

    # 관리자 로그인 화면
    page.locator('#topAdminBtn').click()
    page.wait_for_selector('#adminMask.open')
    page.wait_for_timeout(250)
    shot(page, '12_모바일_관리자_로그인.png')
    page.fill('#adminPw', '1234')
    page.locator('#adminLoginForm button[type=submit]').click()
    page.wait_for_selector('#adminPanel.open')
    page.wait_for_timeout(450)
    shot(page, '13_관리자_현황.png')
    page.screenshot(path=str(OUT / '14_관리자_현황_전체.png'), full_page=True)

    page.locator('#adminTabs button[data-tab=orders]').click()
    page.wait_for_timeout(350)
    shot(page, '15_관리자_주문관리.png')

    page.locator('#adminTabs button[data-tab=seller]').click()
    page.wait_for_timeout(300)
    shot(page, '16_관리자_판매자설정.png')

    page.locator('#adminTabs button[data-tab=products]').click()
    page.wait_for_timeout(350)
    shot(page, '17_관리자_상품설정.png')

    page.locator('#adminTabs button[data-tab=photos]').click()
    page.wait_for_timeout(450)
    shot(page, '17a_관리자_사진설정.png')
    page.locator('#adminPanel').evaluate("el => el.scrollTop = 620")
    page.wait_for_timeout(300)
    shot(page, '17b_관리자_사진설정_아래.png')

    page.locator('#adminTabs button[data-tab=pay]').click()
    page.wait_for_timeout(300)
    shot(page, '18_관리자_결제설정.png')

    page.locator('#adminTabs button[data-tab=returns]').click()
    page.wait_for_timeout(300)
    shot(page, '19_관리자_반품교환.png')
    page.locator('#adminPanel').evaluate("el => el.scrollTop = el.scrollHeight")
    page.wait_for_timeout(300)
    shot(page, '19b_관리자_반품교환_아래.png')

    # 데스크톱
    ctx2 = browser.new_context(viewport={'width': 1280, 'height': 900}, locale='ko-KR', timezone_id='Asia/Seoul')
    d = ctx2.new_page()
    d.goto(URL, wait_until='networkidle')
    d.wait_for_timeout(500)
    shot(d, '20_데스크톱_히어로.png')
    preload(d)
    shot(d, '21_데스크톱_전체.png', full=True)
    d.evaluate("document.getElementById('products').scrollIntoView()")
    d.wait_for_timeout(400)
    shot(d, '22_데스크톱_상품.png')
    d.evaluate("document.getElementById('shipping').scrollIntoView()")
    d.wait_for_timeout(400)
    shot(d, '23_데스크톱_포장배송.png')
    d.evaluate("window.scrollTo(0,0)")
    d.wait_for_timeout(200)
    d.locator('#productGrid .pcard').nth(1).locator('[data-order]').click()
    d.wait_for_selector('#orderMask.open')
    d.wait_for_timeout(350)
    shot(d, '24_데스크톱_주문서.png')
    d.locator('#orderMask .sheet-close').click()
    d.locator('#navAdmin').click()
    d.wait_for_selector('#adminMask.open')
    d.fill('#adminPw', '1234')
    d.locator('#adminLoginForm button[type=submit]').click()
    d.wait_for_selector('#adminPanel.open')
    d.wait_for_timeout(400)
    shot(d, '25_데스크톱_관리자.png')
    ctx2.close()

    browser.close()

srv.shutdown()
print('완료')
