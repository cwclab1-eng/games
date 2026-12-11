#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""게임 포털 최적화 전/후 비교 — 같은 게임을 같은 조건으로 30초 방치하며
   강제 레이아웃(LayoutCount)·스타일 재계산(RecalcStyleCount)·노드·힙을 잰다.

  python3 work/gh_games/_tests/measure_idle.py
"""
import os, sys, time, json, threading, http.server, socketserver, functools

os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.local/chromelibs/usr/lib/x86_64-linux-gnu')
from playwright.sync_api import sync_playwright

AFTER = '/workspace/work/gh_games'
BEFORE = '/workspace/tmp/gh_before'
PORTS = [{'dir': BEFORE, 'port': 8851, 'tag': 'BEFORE'}, {'dir': AFTER, 'port': 8852, 'tag': 'AFTER'}]
GAMES = (os.environ.get('GAMES') or 'match3-swap,matgo,strike1945,slot777,poker7').split(',')
IDLE = float(os.environ.get('IDLE_S', '30'))


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class S(socketserver.TCPServer):
    allow_reuse_address = True


def serve(d, port):
    httpd = S(('127.0.0.1', port), functools.partial(H, directory=d))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()


def m(cdp):
    return {x['name']: x['value'] for x in cdp.send('Performance.getMetrics')['metrics']}


def main():
    for s in PORTS:
        serve(s['dir'], s['port'])
    out = {}
    with sync_playwright() as p:
        br = p.chromium.launch(args=['--no-sandbox'])
        for g in GAMES:
            for s in PORTS:
                ctx = br.new_context(viewport={'width': 412, 'height': 892})
                pg = ctx.new_page()
                cdp = ctx.new_cdp_session(pg)
                cdp.send('Performance.enable')
                errs = []
                pg.on('pageerror', lambda e: errs.append(str(e)))
                pg.goto(f"http://127.0.0.1:{s['port']}/{g}/index.html", wait_until='load', timeout=90000)
                pg.wait_for_timeout(3000)
                cdp.send('HeapProfiler.collectGarbage')
                pg.wait_for_timeout(400)
                a = m(cdp)
                pg.wait_for_timeout(int(IDLE * 1000))
                b = m(cdp)
                d = {
                    'layout': round(b.get('LayoutCount', 0) - a.get('LayoutCount', 0), 1),
                    'style': round(b.get('RecalcStyleCount', 0) - a.get('RecalcStyleCount', 0), 1),
                    'script_ms': round((b.get('ScriptDuration', 0) - a.get('ScriptDuration', 0)) * 1000, 1),
                    'task_ms': round((b.get('TaskDuration', 0) - a.get('TaskDuration', 0)) * 1000, 1),
                    'nodes': b.get('Nodes'), 'heap_mb': round(b.get('JSHeapUsedSize', 0) / 1048576, 2),
                    'err': errs[:2],
                }
                out.setdefault(g, {})[s['tag']] = d
                print(f"{g:12s} {s['tag']:6s} layout {d['layout']:7.0f}  style {d['style']:7.0f}  "
                      f"script {d['script_ms']:6.0f}ms  task {d['task_ms']:7.0f}ms  heap {d['heap_mb']:5.2f}MB"
                      + (f"  ERR {d['err']}" if d['err'] else ''), flush=True)
                ctx.close()
        br.close()
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
