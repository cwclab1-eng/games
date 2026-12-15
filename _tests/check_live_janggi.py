import os, json
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright
SHOT='/workspace/documents/한판장기-확인'
URL='https://cwclab1-eng.github.io/games/janggi/'
with sync_playwright() as p:
    br=p.chromium.launch(args=['--no-sandbox']+os.environ.get('JANGGI_BROWSER_ARGS','').split())
    ctx=br.new_context(viewport={'width':390,'height':844}, device_scale_factor=2)
    ctx.add_init_script("try{localStorage.setItem('gamezone.profile.v1',JSON.stringify({uid:'uLIVE01',nick:'석호',since:Date.now()}))}catch(e){}")
    pg=ctx.new_page()
    errs=[]; pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(URL, wait_until='load')
    pg.wait_for_timeout(1500)
    print('title', pg.title()[:50])
    print('engine loaded', pg.evaluate('() => !!window.JANGGI_ENGINE'))
    print('pfs', pg.evaluate('() => !!window.PFS'))
    print('presence', pg.evaluate('() => !!window.PortalPresence'))
    pg.screenshot(path=SHOT+'/30-라이브-홈.png')
    pg.click('#btnAI'); pg.wait_for_timeout(400); pg.click('#btnScOk'); pg.wait_for_timeout(900)
    print('screen', pg.evaluate('() => window.JANGGI_TEST.app().screen'))
    pg.evaluate('() => window.JANGGI_TEST.move(4,3,4,4)'); pg.wait_for_timeout(1800)
    a=pg.evaluate('() => window.JANGGI_TEST.app()')
    print('mv', a['mv'], 'turn', a['turn'], 'log', [m['txt'] for m in a['log']])
    pg.screenshot(path=SHOT+'/31-라이브-대국.png')
    print('errors', errs[:5])
    # 포털 카드도
    pg2=ctx.new_page(); pg2.goto('https://cwclab1-eng.github.io/games/', wait_until='load')
    pg2.wait_for_timeout(1500)
    el=pg2.query_selector('[data-gz-card="janggi"]')
    print('portal card', bool(el))
    if el:
        el.scroll_into_view_if_needed(); pg2.wait_for_timeout(500)
        pg2.screenshot(path=SHOT+'/32-라이브-포털카드.png')
    br.close()
