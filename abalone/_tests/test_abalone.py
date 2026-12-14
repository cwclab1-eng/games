#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""임금님 전복 판매 페이지 e2e 검증 (Playwright)
   실행: python3 work/gh_games/abalone/_tests/test_abalone.py
"""
import os, sys, json, time, threading, http.server, socketserver, functools, pathlib, csv, io, re

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path('/workspace/work/gh_games/abalone').resolve()
SHOTS = pathlib.Path('/workspace/documents/임금님전복-확인')
SHOTS.mkdir(parents=True, exist_ok=True)
E2E = SHOTS / '_e2e'
E2E.mkdir(parents=True, exist_ok=True)
PORT = int(os.environ.get('PORT', '0'))  # 0 = 빈 포트 자동

results = []
def admin_click(page):
    """모바일에서는 상단 내비가 숨고 퀵 메뉴가 보인다."""
    if page.locator('#navAdmin').is_visible():
        page.locator('#navAdmin').click()
    else:
        page.locator('#quickAdmin').click()


def make_upload_images():
    """사진 올리기 검사용 600x400 이미지 두 장 (PIL 이 없으면 화면 캡처로 대체)"""
    try:
        from PIL import Image
        a = E2E / '_업로드_사진A.png'
        b = E2E / '_업로드_사진B.png'
        Image.new('RGB', (600, 400), (198, 52, 46)).save(a)
        Image.new('RGB', (600, 400), (38, 92, 190)).save(b)
        return a, b
    except Exception:
        return None, None


def check(name, cond, detail=''):
    results.append((name, bool(cond), detail))
    print(('PASS  ' if cond else 'FAIL  ') + name + (('  — ' + str(detail)) if detail and not cond else ''))
    return bool(cond)


class ReuseServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    httpd = ReuseServer(('127.0.0.1', PORT), handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd


def main():
    httpd = serve()
    port = httpd.server_address[1]
    url = 'http://127.0.0.1:%d/index.html' % port
    errors, page_errors = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={'width': 393, 'height': 851}, device_scale_factor=2,
                                  is_mobile=True, has_touch=True, locale='ko-KR',
                                  timezone_id='Asia/Seoul', accept_downloads=True)
        page = ctx.new_page()
        page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: page_errors.append(str(e)))
        page.goto(url, wait_until='networkidle')

        # ---------- 1. 메인 렌더 ----------
        check('메인: 제목', '임금님 전복' in page.title(), page.title())
        check('메인: 히어로 문구', page.locator('#heroTitle').inner_text().find('임금님 전복') >= 0)
        check('메인: 상품 카드 3개', page.locator('#productGrid .pcard').count() == 3,
              page.locator('#productGrid .pcard').count())
        cards = page.locator('#productGrid .pcard')
        check('메인: 규격명 6~7미/8~9미/10미 이상',
              [cards.nth(i).locator('.pcard-name').inner_text() for i in range(3)] == ['6~7미', '8~9미', '10미 이상'],
              [cards.nth(i).locator('.pcard-name').inner_text() for i in range(3)])
        check('메인: 대표 가격 표시', '58,000원' in page.locator('#productGrid').inner_text())
        check('메인: 퀵메뉴 5개', page.locator('.quicknav a').count() == 5, page.locator('.quicknav a').count())
        check('메인: 요리 카드 5개', page.locator('#recipeGrid .rcard').count() == 5)
        for sec in ['#products', '#cooking', '#shipping', '#lookup']:
            check('메인: 섹션 %s 존재' % sec, page.locator(sec).count() == 1)
        check('메인: 콘솔 오류 없음', not errors, errors[:3])
        check('메인: 페이지 오류 없음', not page_errors, page_errors[:3])
        page.screenshot(path=str(E2E / '01_모바일_메인.png'), full_page=False)
        page.screenshot(path=str(E2E / '02_모바일_메인_전체.png'), full_page=True)

        # ---------- 1b. 실사풍 사진 로드 ----------
        up_a, up_b = make_upload_images()
        if up_a is None:
            _tmp = E2E / '_업로드_샘플_임시.png'
            page.screenshot(path=str(_tmp))
            up_a = up_b = _tmp
        check('사진: 히어로 사진 로드',
              page.evaluate("(()=>{const i=document.getElementById('heroPhoto');return !!i&&i.complete&&i.naturalWidth>0})()"))
        check('사진: 히어로 사진 원본 크기(1000px 이상)',
              page.evaluate("document.getElementById('heroPhoto').naturalWidth") >= 1000,
              page.evaluate("document.getElementById('heroPhoto').naturalWidth"))
        check('사진: 히어로 사진 cover 비율',
              page.evaluate("getComputedStyle(document.getElementById('heroPhoto')).objectFit") == 'cover')
        check('사진: 히어로 사진이 화면 폭 넘지 않음',
              page.evaluate("document.getElementById('heroPhoto').getBoundingClientRect().right") <= 393,
              page.evaluate("document.getElementById('heroPhoto').getBoundingClientRect().right"))
        prod_srcs = page.evaluate("[...document.querySelectorAll('#productGrid .pcard-media img')].map(i=>i.getAttribute('src'))")
        check('사진: 상품 사진 3장 연결', len(prod_srcs) == 3 and all('images/p' in s for s in prod_srcs), prod_srcs)
        check('사진: 상품 사진 로드',
              page.evaluate("[...document.querySelectorAll('#productGrid .pcard-media img')].every(i=>i.complete&&i.naturalWidth>0)"))
        check('사진: 상품 사진 cover 비율',
              page.evaluate("getComputedStyle(document.querySelector('#productGrid .pcard-media img')).objectFit") == 'cover')
        check('사진: 상품 사진 alt 글',
              page.evaluate("[...document.querySelectorAll('#productGrid .pcard-media img')].every(i=>i.alt.indexOf('활전복')>=0)"))
        page.evaluate("document.getElementById('cooking').scrollIntoView()")
        page.wait_for_timeout(700)
        page.evaluate("document.getElementById('shipping').scrollIntoView()")
        page.wait_for_timeout(700)
        check('사진: 요리 사진 5장 로드',
              page.evaluate("[...document.querySelectorAll('#recipeGrid .rthumb img')].filter(i=>i.complete&&i.naturalWidth>0).length") == 5)
        check('사진: 포장 사진 로드',
              page.evaluate("(()=>{const i=document.getElementById('packPhoto');return !!i&&i.complete&&i.naturalWidth>0})()"))
        check('사진: 화면(판매 페이지) 모든 사진 로드',
              page.evaluate("[...document.querySelectorAll('#home img')].every(i=>i.complete&&i.naturalWidth>0)"))
        page.screenshot(path=str(E2E / '15_모바일_사진_포장.png'))

        # ---------- 2. 요리 모달 ----------
        page.locator('#recipeGrid .rcard').first.click()
        page.wait_for_selector('#recipeMask.open')
        check('요리: 전복회 모달', page.locator('#recipeTitle').inner_text() == '전복회')
        check('요리: 조리 순서 5단계', page.locator('#recipeBody ol li').count() == 5)
        page.screenshot(path=str(E2E / '03_모바일_요리.png'))
        page.locator('#recipeMask .sheet-close').click()
        page.wait_for_selector('#recipeMask', state='hidden')

        # ---------- 3. 주문서: 옵션·가격 계산 ----------
        page.locator('#productGrid .pcard').nth(1).locator('[data-order]').click()
        page.wait_for_selector('#orderMask.open')
        check('주문서: 규격 3개', page.locator('#specList .spec').count() == 3)
        check('주문서: 기본 8~9미 선택', page.locator('#specList input:checked').get_attribute('value') == 'p89')
        check('주문서: 1kg 49,000원', page.locator('#sumTotal').inner_text() == '49,000원', page.locator('#sumTotal').inner_text())

        # 6~7미로 변경 → 58,000
        page.locator('#specList .spec[data-spec=p67]').click()
        check('주문서: 6~7미 선택 시 58,000원', page.locator('#sumTotal').inner_text() == '58,000원',
              page.locator('#sumTotal').inner_text())

        # 수량 2kg
        page.locator('#qtyPlus').click()
        check('주문서: 2kg 표시', page.locator('#qtyValue').inner_text() == '2kg')
        check('주문서: 2kg 합계 116,000원', page.locator('#sumTotal').inner_text() == '116,000원',
              page.locator('#sumTotal').inner_text())

        # 선물 포장 +3,000
        page.locator('#optGift').check()
        check('주문서: 선물포장 합계 119,000원', page.locator('#sumTotal').inner_text() == '119,000원',
              page.locator('#sumTotal').inner_text())
        check('주문서: 선물포장 행 표시', page.locator('#sumGiftRow').is_visible())
        check('주문서: 계좌 표시', '농협 000-0000-0000-00' in page.locator('#orderBankAcct').inner_text())

        # 수량 상한 (10kg)
        for _ in range(12):
            page.locator('#qtyPlus').click()
        check('주문서: 최대 10kg 제한', page.locator('#qtyValue').inner_text() == '10kg', page.locator('#qtyValue').inner_text())
        # 다시 1kg까지 내렸다가 2kg
        for _ in range(9):
            page.locator('#qtyMinus').click()
        check('주문서: 1kg까지 감소', page.locator('#qtyValue').inner_text() == '1kg', page.locator('#qtyValue').inner_text())
        page.locator('#qtyMinus').click()
        check('주문서: 1kg 아래로 내려가지 않음', page.locator('#qtyValue').inner_text() == '1kg')
        page.locator('#qtyPlus').click()
        page.screenshot(path=str(E2E / '04_모바일_주문서.png'))

        # ---------- 4. 검증: 빈 제출 ----------
        page.locator('#orderSubmit').click()
        check('주문서: 빈 제출 시 오류 안내', page.locator('#orderErr').is_visible())
        check('주문서: 주문 저장 안 됨(빈 제출)',
              page.evaluate("JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')||'{}').orders?.length||0") == 0)

        # ---------- 5. 주문서 작성·완료 ----------
        page.fill('#recvName', '홍길동')
        page.fill('#recvPhone', '010-1234-5678')
        page.fill('#recvAddr', '서울 구로구 천왕로 12')
        page.fill('#recvAddr2', '110동 108호')
        page.fill('#recvMemo', '문 앞에 두고 문자 주세요')
        page.fill('#wantDate', time.strftime('%Y-%m-%d', time.localtime(time.time() + 86400 * 2)))
        page.locator('#agree').check()
        page.locator('#orderSubmit').click()
        page.wait_for_selector('#doneMask.open')
        no = page.locator('#doneNo').inner_text()
        check('완료: 주문번호 발급', re.match(r'^JW\d{6}-\d{4}$', no) is not None, no)
        check('완료: 금액 119,000원', page.locator('#doneAmount').inner_text() == '119,000원',
              page.locator('#doneAmount').inner_text())
        check('완료: 입금자명', page.locator('#doneSender').inner_text() == '홍길동')
        stored = page.evaluate("JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')).orders")
        check('완료: localStorage 저장 1건', len(stored) == 1, len(stored))
        o = stored[0]
        check('완료: 주문 데이터 옵션', o['kg'] == 2 and o['gift'] is True and o['brush'] is True and o['total'] == 119000,
              {k: o.get(k) for k in ('kg', 'gift', 'brush', 'total')})
        check('완료: 상태 입금대기', o['status'] == '입금대기')
        page.screenshot(path=str(E2E / '05_모바일_주문완료.png'))

        # 복사 버튼 (클립보드 권한)
        ctx.grant_permissions(['clipboard-read', 'clipboard-write'], origin='http://127.0.0.1:%d' % port)
        page.locator('#copyOrderBtn').click()
        page.wait_for_timeout(300)
        clip = page.evaluate("navigator.clipboard.readText()")
        check('완료: 주문 내용 복사', no in clip and '6~7미' in clip, clip[:60])
        check('완료: 토스트', page.locator('#toast.on').count() == 1)

        # ---------- 6. 주문 조회 ----------
        page.locator('#goLookupBtn').click()
        page.wait_for_timeout(600)
        check('조회: 주문번호로 결과 표시', page.locator('#lookupResult .found-card').count() == 1)
        check('조회: 주문번호 일치', no in page.locator('#lookupResult').inner_text())
        check('조회: 입금대기 표시', '입금대기' in page.locator('#lookupResult').inner_text())
        page.screenshot(path=str(E2E / '06_모바일_주문조회.png'))

        # 이름+연락처 조회
        page.locator('#segName').click()
        page.fill('#lookupName', '홍길동')
        page.fill('#lookupPhone', '5678')
        page.locator('#lookupNameForm button[type=submit]').click()
        check('조회: 이름+연락처로 결과', page.locator('#lookupResult .found-card').count() == 1)
        page.fill('#lookupPhone', '0000')
        page.locator('#lookupNameForm button[type=submit]').click()
        check('조회: 틀린 연락처는 결과 없음', page.locator('#lookupResult .found-card').count() == 0)

        # 새로고침 후 주문 유지
        page.reload(wait_until='networkidle')
        check('새로고침: 주문 유지', page.evaluate("JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')).orders.length") == 1)

        # ---------- 7. 관리자 로그인 ----------
        admin_click(page)
        page.wait_for_selector('#adminMask.open')
        check('관리자: 로그인 창', page.locator('#adminPwHint').is_visible())
        page.fill('#adminPw', '9999')
        page.locator('#adminLoginForm button[type=submit]').click()
        check('관리자: 틀린 암호 거부', page.locator('#adminLoginErr').is_visible())
        check('관리자: 패널 안 열림', not page.locator('#adminPanel.open').count())
        page.fill('#adminPw', '1234')
        page.locator('#adminLoginForm button[type=submit]').click()
        page.wait_for_selector('#adminPanel.open')
        check('관리자: 기본 암호 1234 로그인', page.locator('#adminPanel.open').count() == 1)
        check('관리자: 오늘 접수 1건', '1' in page.locator('#dToday').inner_text())
        check('관리자: 오늘 매출 119,000원', '119,000' in page.locator('#dSales').inner_text(),
              page.locator('#dSales').inner_text())
        page.screenshot(path=str(E2E / '07_관리자_현황.png'))

        # 세션 유지: 새로고침 후 관리자 바로 열림
        page.reload(wait_until='networkidle')
        admin_click(page)
        page.wait_for_timeout(400)
        check('관리자: 새로고침 후 세션 유지', page.locator('#adminPanel.open').count() == 1)

        # ---------- 8. 판매자 설정 ----------
        page.locator('#adminTabs button[data-tab=seller]').click()
        page.fill('#sfShop', '완도 임금님 전복')
        page.fill('#sfOwner', '정석호')
        page.fill('#sfPhone', '010-9876-5432')
        page.fill('#sfOrigin', '전남 완도군 노화읍 양식장')
        page.fill('#sfHours', '매일 08:00 ~ 20:00')
        page.locator('#sellerSave').click()
        page.wait_for_timeout(200)
        check('판매자 설정: 저장 토스트', page.locator('#toast.on').count() == 1)
        page.locator('#adminSiteBtn').click()
        page.wait_for_timeout(200)
        check('판매자 설정: 상호명 반영', page.locator('#brandName').inner_text() == '완도 임금님 전복',
              page.locator('#brandName').inner_text())
        check('판매자 설정: 전화번호 반영', page.locator('#topPhone').inner_text() == '010-9876-5432')
        check('판매자 설정: 생산지 반영', '노화읍 양식장' in page.locator('#brandOrigin').inner_text())
        check('판매자 설정: 푸터 반영', page.locator('#footShop').inner_text() == '완도 임금님 전복')
        admin_click(page)
        page.wait_for_selector('#adminPanel.open')

        # ---------- 9. 상품 설정 ----------
        page.locator('#adminTabs button[data-tab=products]').click()
        page.wait_for_selector('#prodEditors [data-pedit="0"]')
        ed = page.locator('#prodEditors [data-pedit="0"]')
        ed.locator('[data-f=price]').fill('70000')
        ed.locator('[data-f=sale]').fill('62000')
        ed.locator('[data-f=stock]').select_option('0')
        ed.locator('[data-f=desc]').fill('관리자에서 바꾼 설명입니다.')
        # 사진 업로드
        shot = E2E / '_업로드용_샘플.png'
        page.screenshot(path=str(shot))
        page.set_input_files('#prodEditors input[data-photo="0"]', str(shot))
        page.wait_for_timeout(500)
        check('상품 설정: 사진 미리보기', page.locator('#prodEditors [data-pedit="0"] .prev img').count() == 1)
        page.locator('#sfGiftFee').fill('5000')
        page.locator('#prodSave').click()
        page.wait_for_timeout(250)
        page.locator('#adminSiteBtn').click()
        page.wait_for_timeout(250)
        c0 = page.locator('#productGrid .pcard').nth(0)
        check('상품 설정: 새 가격 반영', '62,000원' in c0.inner_text(), c0.inner_text()[:80])
        check('상품 설정: 품절 반영', '품절' in c0.inner_text() and c0.locator('[data-order]').is_disabled())
        check('상품 설정: 설명 반영', '관리자에서 바꾼 설명입니다.' in c0.inner_text())
        check('상품 설정: 사진 반영', c0.locator('.pcard-media img').count() == 1)
        check('상품 설정: 최저가 갱신', page.locator('#heroFromPrice').inner_text() == '43,000원',
              page.locator('#heroFromPrice').inner_text())
        page.screenshot(path=str(E2E / '08_모바일_상품반영.png'))
        admin_click(page)
        page.wait_for_selector('#adminPanel.open')

        # ---------- 9b. 사진 관리(관리자) ----------
        page.locator('#adminTabs button[data-tab=photos]').click()
        page.wait_for_selector('#photoEditors .photo-item')
        check('사진 관리: 항목 10개', page.locator('#photoEditors .photo-item').count() == 10,
              page.locator('#photoEditors .photo-item').count())
        check('사진 관리: 상품 설정에서 올린 사진이 [내 사진]',
              '내 사진' in page.locator('#photoEditors [data-pkey=p67] .pi-top').inner_text())
        check('사진 관리: 나머지는 [기본 사진]',
              '기본 사진' in page.locator('#photoEditors [data-pkey=hero] .pi-top').inner_text())
        check('사진 관리: 기본 사진은 복원 버튼 잠김',
              page.locator('#photoEditors [data-pkey=hero] [data-preset]').is_disabled())
        check('사진 관리: 사진 10개 미리보기 로드',
              page.evaluate("[...document.querySelectorAll('#photoEditors .pi-prev img')].filter(i=>i.complete&&i.naturalWidth>0).length") >= 9)
        page.screenshot(path=str(E2E / '40_관리자_사진설정.png'))

        # 히어로 사진 교체
        page.set_input_files('#photoEditors input[data-pup=hero]', str(up_a))
        page.wait_for_timeout(800)
        check('사진 관리: 히어로 업로드 후 [내 사진]',
              '내 사진' in page.locator('#photoEditors [data-pkey=hero] .pi-top').inner_text())
        check('사진 관리: 히어로 사진 저장(data URL)',
              page.evaluate("((JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')).photos||{}).hero||'').startsWith('data:image/jpeg')"))
        check('사진 관리: 올린 뒤 복원 버튼 활성',
              page.locator('#photoEditors [data-pkey=hero] [data-preset]').is_enabled())
        check('사진 관리: 저장 용량 안내 표시',
              '내 사진' in page.locator('#photoUsage').inner_text(), page.locator('#photoUsage').inner_text())
        page.locator('#adminSiteBtn').click()
        page.wait_for_timeout(400)
        check('사진 관리: 히어로 사진 교체 반영',
              page.evaluate("document.getElementById('heroPhoto').src.startsWith('data:image/jpeg')"))
        check('사진 관리: 교체 사진 로드',
              page.evaluate("(()=>{const i=document.getElementById('heroPhoto');return i.complete&&i.naturalWidth>0})()"))
        page.screenshot(path=str(E2E / '41_모바일_사진교체_히어로.png'))

        # 요리 사진 교체 → 카드·레시피 모달
        admin_click(page)
        page.wait_for_selector('#adminPanel.open')
        page.locator('#adminTabs button[data-tab=photos]').click()
        page.wait_for_timeout(250)
        page.set_input_files('#photoEditors input[data-pup=soup]', str(up_b))
        page.wait_for_timeout(800)
        check('사진 관리: 요리 사진 저장',
              page.evaluate("((JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')).photos||{}).soup||'').startsWith('data:image/jpeg')"))
        page.locator('#adminSiteBtn').click()
        page.wait_for_timeout(300)
        check('사진 관리: 요리 카드 사진 반영',
              page.evaluate("document.querySelector('#recipeGrid .rcard[data-recipe=soup] .rthumb img').src.startsWith('data:image/jpeg')"))
        page.locator('#recipeGrid .rcard[data-recipe=soup]').click()
        page.wait_for_selector('#recipeMask.open')
        page.wait_for_timeout(400)
        check('사진 관리: 레시피 모달 사진 반영',
              page.evaluate("document.querySelector('#recipeIcon img').src.startsWith('data:image/jpeg')"))
        check('사진 관리: 레시피 모달 사진 로드',
              page.evaluate("(()=>{const i=document.querySelector('#recipeIcon img');return !!i&&i.complete&&i.naturalWidth>0})()"))
        page.locator('#recipeMask .sheet-close').click()
        page.wait_for_timeout(200)

        # ↺ 기본 사진 복원
        admin_click(page)
        page.wait_for_selector('#adminPanel.open')
        page.locator('#adminTabs button[data-tab=photos]').click()
        page.wait_for_timeout(250)
        page.locator('#photoEditors [data-pkey=soup] [data-preset]').click()
        page.wait_for_timeout(500)
        check('사진 관리: 기본 사진 복원 저장',
              page.evaluate("!((JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')).photos||{}).soup)"))
        check('사진 관리: 복원 후 [기본 사진] 배지',
              '기본 사진' in page.locator('#photoEditors [data-pkey=soup] .pi-top').inner_text())
        page.locator('#adminSiteBtn').click()
        page.wait_for_timeout(300)
        check('사진 관리: 복원 후 기본 사진 표시',
              'images/soup.jpg' in page.evaluate("document.querySelector('#recipeGrid .rcard[data-recipe=soup] .rthumb img').src"))

        # 상품 사진을 사진 탭에서 교체 → 상품 카드·상품 설정 미리보기 동기화
        admin_click(page)
        page.wait_for_selector('#adminPanel.open')
        page.locator('#adminTabs button[data-tab=photos]').click()
        page.wait_for_timeout(250)
        page.set_input_files('#photoEditors input[data-pup=p10]', str(up_b))
        page.wait_for_timeout(800)
        check('사진 관리: 상품 사진 저장(products[2].img)',
              page.evaluate("JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')).products.filter(p=>p.id==='p10')[0].img.startsWith('data:image/jpeg')"))
        page.locator('#adminTabs button[data-tab=products]').click()
        page.wait_for_timeout(400)
        check('사진 관리: 상품 설정 미리보기 동기화',
              page.evaluate("[...document.querySelectorAll('#prodEditors .prev img')].map(i=>i.src.startsWith('data:image/jpeg'))[2]"))
        page.locator('#adminSiteBtn').click()
        page.wait_for_timeout(300)
        check('사진 관리: 상품 카드 사진 반영',
              page.evaluate("document.querySelector('#productGrid .pcard:nth-child(3) .pcard-media img').src.startsWith('data:image/jpeg')"))
        check('사진 관리: localStorage 용량 4MB 이하',
              page.evaluate("Math.round((localStorage.getItem('imgeumnim_abalone_v1')||'').length/1024)") < 4096,
              str(page.evaluate("Math.round((localStorage.getItem('imgeumnim_abalone_v1')||'').length/1024)")) + 'KB')

        # ---------- 10. 결제 설정 ----------
        admin_click(page)
        page.wait_for_selector('#adminPanel.open')
        page.locator('#adminTabs button[data-tab=pay]').click()
        page.fill('#pfBank', '신한은행')
        page.fill('#pfAccount', '110-123-456789')
        page.fill('#pfHolder', '정석호')
        page.fill('#pfGuide', '입금 후 문자 주세요.')
        page.fill('#pfStore', 'https://smartstore.naver.com/imgeumnim')
        page.locator('#paySave').click()
        page.locator('#adminSiteBtn').click()
        page.wait_for_timeout(200)
        check('결제 설정: 푸터 계좌 반영',
              page.locator('#footBank').inner_text() == '신한은행' and page.locator('#footAccount').inner_text() == '110-123-456789')
        page.locator('#productGrid .pcard').nth(2).locator('[data-order]').click()
        page.wait_for_selector('#orderMask.open')
        check('결제 설정: 주문서 계좌 반영', '신한은행 110-123-456789' in page.locator('#orderBankAcct').inner_text(),
              page.locator('#orderBankAcct').inner_text())
        check('결제 설정: 스마트스토어 수단 표시', page.locator('#payList .spec[data-pay=store]').is_visible())
        page.locator('#payList .spec[data-pay=store]').click()
        check('결제 설정: 스마트스토어 선택 시 계좌 숨김', not page.locator('#orderBankBox').is_visible())
        page.locator('#orderMask .sheet-close').click()

        # ---------- 11. 반품 설정 ----------
        admin_click(page)
        page.wait_for_selector('#adminPanel.open')
        page.locator('#adminTabs button[data-tab=returns]').click()
        page.fill('#rfAddr', '전남 완도군 노화읍 임금님 전복 출하장')
        page.fill('#rfFee', '7000')
        page.fill('#rfPolicy', '생물 상품이라 단순 변심 반품은 어렵습니다. 파손·폐사는 24시간 내 사진으로 접수해 주세요.')
        page.fill('#rfRules', '첫째 수칙\n둘째 수칙')
        page.locator('#returnSave').click()
        page.locator('#adminSiteBtn').click()
        page.wait_for_timeout(200)
        check('반품 설정: 주소 반영', page.locator('#returnAddr').inner_text() == '전남 완도군 노화읍 임금님 전복 출하장')
        check('반품 설정: 배송비 반영', page.locator('#returnFee').inner_text() == '7,000원')
        check('반품 설정: 수칙 반영', page.locator('#returnRules li').count() == 2)

        # ---------- 12. 주문 관리 ----------
        admin_click(page)
        page.wait_for_selector('#adminPanel.open')
        page.locator('#adminTabs button[data-tab=orders]').click()
        page.wait_for_selector('#adminOrderList .admin-order')
        check('주문 관리: 1건 표시', page.locator('#adminOrderList .admin-order').count() == 1)
        card = page.locator('#adminOrderList .admin-order').first
        card.locator('select[data-act=status]').select_option('입금완료')
        card.locator('input[data-act=track]').fill('1234567890123')
        card.locator('button[data-act=save]').click()
        page.wait_for_timeout(250)
        o = page.evaluate("JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')).orders[0]")
        check('주문 관리: 상태 저장', o['status'] == '입금완료', o['status'])
        check('주문 관리: 송장 저장', o['tracking'] == '1234567890123', o['tracking'])
        check('주문 관리: 저장 후 배지 갱신', '입금완료' in card.inner_text())
        page.screenshot(path=str(E2E / '09_관리자_주문관리.png'))

        # 상태 필터
        page.locator('#orderFilters button[data-filter="발송준비"]').click()
        check('주문 관리: 필터 결과 없음', page.locator('#adminOrderList .admin-order').count() == 0)
        page.locator('#orderFilters button[data-filter="입금완료"]').click()
        check('주문 관리: 필터 결과 1건', page.locator('#adminOrderList .admin-order').count() == 1)
        page.locator('#orderFilters button[data-filter="all"]').click()

        # 검색
        page.fill('#adminSearch', '홍길동')
        check('주문 관리: 이름 검색', page.locator('#adminOrderList .admin-order').count() == 1)
        page.fill('#adminSearch', '없는사람')
        check('주문 관리: 없는 이름 검색 0건', page.locator('#adminOrderList .admin-order').count() == 0)
        page.fill('#adminSearch', '')

        # CSV 다운로드
        with page.expect_download(timeout=8000) as dl:
            page.locator('#csvBtn').click()
        path = dl.value.path()
        content = pathlib.Path(path).read_text(encoding='utf-8-sig')
        check('주문 관리: CSV 다운로드', '주문번호' in content and no in content and '입금완료' in content, content[:80])
        check('주문 관리: CSV 규격·수량', '6~7미' in content and '2' in content)
        pathlib.Path('/workspace/documents/임금님전복-확인/_검증_주문내역.csv').write_text(content, encoding='utf-8-sig')

        # 안내문 복사 (문자·카톡에 붙여 넣기)
        card.locator('button[data-act=copy-pay]').click()
        page.wait_for_timeout(250)
        paymsg = page.evaluate("navigator.clipboard.readText()")
        check('주문 관리: 입금 안내문 복사', '입금 안내' in paymsg and '110-123-456789' in paymsg and no in paymsg, paymsg[:70])
        card.locator('button[data-act=copy-ship]').click()
        page.wait_for_timeout(250)
        shipmsg = page.evaluate("navigator.clipboard.readText()")
        check('주문 관리: 발송 안내문 복사', '발송 안내' in shipmsg and '1234567890123' in shipmsg, shipmsg[:70])
        check('주문 관리: 문자 링크 대상 번호',
              page.evaluate("""() => { const o = JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')).orders[0];
                  return 'sms:' + o.recvPhone.replace(/[^0-9]/g,''); }""").endswith('01012345678'))

        # 백업·복원
        page.on('dialog', lambda d: d.accept())
        with page.expect_download(timeout=8000) as dlj:
            page.locator('#jsonBtn').click()
        bak_path = dlj.value.path()
        bak = json.loads(pathlib.Path(bak_path).read_text(encoding='utf-8'))
        check('백업: JSON 내려받기', len(bak.get('orders', [])) == 1 and bak['seller']['shopName'] == '완도 임금님 전복',
              bak.get('seller', {}).get('shopName'))
        check('백업: 올린 사진도 포함', ((bak.get('photos') or {}).get('hero') or '').startswith('data:image/jpeg'))
        check('백업: 올린 상품 사진도 포함',
              any((p.get('img') or '').startswith('data:image/jpeg') for p in bak.get('products', [])))
        page.locator('#adminTabs button[data-tab=seller]').click()
        page.fill('#sfShop', '복원 전 이름')
        page.locator('#sellerSave').click()
        check('복원 전: 이름 변경', page.locator('#brandName').inner_text() == '복원 전 이름',
              page.locator('#brandName').inner_text())
        page.locator('#adminTabs button[data-tab=dash]').click()
        with page.expect_file_chooser(timeout=8000) as fci:
            page.locator('#dashRestoreBtn').click()
        fci.value.set_files(bak_path)
        page.wait_for_timeout(700)
        check('복원: 상호명 되돌림', page.locator('#brandName').inner_text() == '완도 임금님 전복',
              page.locator('#brandName').inner_text())
        check('복원: 주문 유지', page.evaluate("JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')).orders.length") == 1)
        check('복원: 올린 사진 유지', page.evaluate("document.getElementById('heroPhoto').src.startsWith('data:image/jpeg')"))

        # 주문 조회에 상태 반영
        page.locator('#adminSiteBtn').click()
        page.locator('#lookup').scroll_into_view_if_needed()
        page.locator('#segNo').click()
        page.fill('#lookupNo', no)
        page.locator('#lookupNoForm button[type=submit]').click()
        check('조회: 관리자 변경 상태 반영', '입금완료' in page.locator('#lookupResult').inner_text())
        check('조회: 송장 표시', '1234567890123' in page.locator('#lookupResult').inner_text())

        # ---------- 12b. 사진 전체 기본값 복원 ----------
        admin_click(page)
        page.wait_for_selector('#adminPanel.open')
        page.locator('#adminTabs button[data-tab=photos]').click()
        page.wait_for_timeout(300)
        page.locator('#photoResetAll').click()
        page.wait_for_timeout(800)
        check('사진 관리: 모든 사진 기본값 복원',
              page.evaluate("Object.keys((JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')).photos||{})).length") == 0)
        check('사진 관리: 상품 사진도 기본으로',
              page.evaluate("JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')).products.every(p=>!p.img)"))
        check('사진 관리: 복원 후 모두 [기본 사진]',
              page.evaluate("[...document.querySelectorAll('#photoEditors .pi-top .badge')].every(b=>b.textContent==='기본 사진')"))
        page.locator('#adminSiteBtn').click()
        page.wait_for_timeout(400)
        check('사진 관리: 히어로 기본 사진 복귀',
              'images/hero.jpg' in page.evaluate("document.getElementById('heroPhoto').src"))

        # ---------- 13. 모바일 스크린샷 ----------
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_timeout(300)
        page.screenshot(path=str(E2E / '10_모바일_히어로.png'))
        page.evaluate("document.getElementById('products').scrollIntoView()")
        page.wait_for_timeout(400)
        page.screenshot(path=str(E2E / '11_모바일_상품.png'))
        page.evaluate("document.getElementById('shipping').scrollIntoView()")
        page.wait_for_timeout(400)
        page.screenshot(path=str(E2E / '12_모바일_배송.png'))

        # ---------- 14. 데스크톱 ----------
        ctx2 = browser.new_context(viewport={'width': 1280, 'height': 900}, locale='ko-KR', timezone_id='Asia/Seoul')
        page2 = ctx2.new_page()
        derr = []
        page2.on('pageerror', lambda e: derr.append(str(e)))
        page2.goto(url, wait_until='networkidle')
        page2.screenshot(path=str(E2E / '20_데스크톱_메인.png'))
        page2.screenshot(path=str(E2E / '21_데스크톱_전체.png'), full_page=True)
        check('데스크톱: 상단 내비 노출', page2.locator('.top-nav').is_visible())
        check('데스크톱: 상품 3열', page2.locator('#productGrid .pcard').count() == 3)
        check('데스크톱: 요리 사진 5장', page2.locator('#recipeGrid .rthumb img').count() == 5)
        page2.locator('#productGrid .pcard').nth(2).locator('[data-order]').click()
        page2.wait_for_selector('#orderMask.open')
        page2.screenshot(path=str(E2E / '22_데스크톱_주문서.png'))
        check('데스크톱: 주문서 다이얼로그', page2.locator('#orderMask.open').count() == 1)
        check('데스크톱: 페이지 오류 없음', not derr, derr[:2])
        ctx2.close()

        # ---------- 15. 단독 실행본(file://) ----------
        standalone = pathlib.Path('/workspace/documents/임금님_전복_판매.html')
        if standalone.exists():
            ctx3 = browser.new_context(viewport={'width': 393, 'height': 851}, locale='ko-KR')
            page3 = ctx3.new_page()
            ferr = []
            page3.on('pageerror', lambda e: ferr.append(str(e)))
            page3.goto('file://' + str(standalone), wait_until='load')
            page3.wait_for_timeout(500)
            check('단독본: 메인 렌더', page3.locator('#productGrid .pcard').count() == 3)
            check('단독본: 히어로 사진 인라인 로드',
                  page3.evaluate("(()=>{const i=document.getElementById('heroPhoto');return i.src.startsWith('data:image/jpeg')&&i.complete&&i.naturalWidth>0})()"))
            check('단독본: 상품 사진 인라인 로드',
                  page3.evaluate("[...document.querySelectorAll('#productGrid .pcard-media img')].every(i=>i.src.startsWith('data:image/jpeg')&&i.complete&&i.naturalWidth>0)"))
            check('단독본: 외부 images/ 경로 없음',
                  page3.evaluate("document.documentElement.innerHTML.indexOf('images/') < 0"))
            check('단독본: localStorage 저장', page3.evaluate("(()=>{try{localStorage.setItem('__t','1');const v=localStorage.getItem('__t');localStorage.removeItem('__t');return v==='1'}catch(e){return false}})()"))
            page3.locator('#productGrid .pcard').nth(2).locator('[data-order]').click()
            page3.wait_for_selector('#orderMask.open')
            page3.fill('#recvName', '테스트')
            page3.fill('#recvPhone', '010-1111-2222')
            page3.fill('#recvAddr', '서울 어딘가 1')
            page3.locator('#agree').check()
            page3.locator('#orderSubmit').click()
            page3.wait_for_selector('#doneMask.open')
            check('단독본: 주문 접수', page3.locator('#doneNo').inner_text().startswith('JW'))
            check('단독본: 주문 저장', page3.evaluate("(()=>{try{return JSON.parse(localStorage.getItem('imgeumnim_abalone_v1')).orders.length}catch(e){return -1}})()") == 1)
            page3.screenshot(path=str(E2E / '14_단독실행본.png'))
            check('단독본: 페이지 오류 없음', not ferr, ferr[:2])
            ctx3.close()

        # 모바일: 관리자 로그인 화면
        page.locator('#footAdmin').click()
        page.wait_for_timeout(300)
        if page.locator('#adminMask.open').count():
            page.screenshot(path=str(E2E / '13_모바일_관리자로그인.png'))
            page.locator('#adminMask .sheet-close').click()
        else:
            # 세션이 남아 바로 열린 경우
            page.screenshot(path=str(E2E / '13_모바일_관리자로그인.png'))

        browser.close()

    httpd.shutdown()
    ok = sum(1 for _, c, _ in results if c)
    total = len(results)
    print('\n===== 결과: %d/%d 통과, 실패 %d =====' % (ok, total, total - ok))
    for name, c, d in results:
        if not c:
            print('FAILED:', name, '|', d)
    pathlib.Path('/workspace/documents/임금님전복-확인/e2e_결과.json').write_text(
        json.dumps([{'test': n, 'ok': c, 'detail': str(d)} for n, c, d in results], ensure_ascii=False, indent=2),
        encoding='utf-8')
    return 0 if ok == total else 1


if __name__ == '__main__':
    sys.exit(main())
