"""사전·병음 로딩 성능 측정 (모바일 390×844).
사용: python3 tools/measure_dict.py [local|live]
"""
import json, os, sys, threading, functools, http.server, socketserver, time
os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/work/debs/root/usr/lib/x86_64-linux-gnu:/workspace/work/debs/root/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright

ROOT = "/workspace/work/cc1825-chinese"
MODE = sys.argv[1] if len(sys.argv) > 1 else "local"
CHROME = "/workspace/.cache/chromeh/chrome-headless-shell-linux64/chrome-headless-shell"

class GzipHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)
    def end_headers(self):
        self.send_header("Content-Encoding", "gzip")
        super().end_headers()
    def do_GET(self):
        path = self.translate_path(self.path)
        if os.path.isfile(path) and path.endswith((".json", ".js", ".html", ".css")):
            import gzip
            data = gzip.compress(open(path, "rb").read(), 6)
            self.send_response(200)
            self.send_header("Content-Type", self.guess_type(path))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()

if MODE == "local":
    h = GzipHandler
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", 0), h)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    URL = "http://127.0.0.1:%d/index.html" % httpd.server_address[1]
else:
    URL = "https://cc1825.github.io/chinese/"

PROFILES = [("무제한", None),
            ("4G(10Mbps, 50ms)", {"offline": False, "latency": 50, "downloadThroughput": 10 * 1024 * 1024 / 8, "uploadThroughput": 3 * 1024 * 1024 / 8}),
            ("3G(1Mbps, 150ms)", {"offline": False, "latency": 150, "downloadThroughput": 1 * 1024 * 1024 / 8, "uploadThroughput": 512 * 1024 / 8})]

out = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"], headless=True)
    for name, prof in PROFILES:
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        page = ctx.new_page()
        cdp = ctx.new_cdp_session(page)
        if prof:
            cdp.send("Network.enable")
            cdp.send("Network.emulateNetworkConditions", prof)
        page.goto(URL, wait_until="load")
        t = page.evaluate("""()=>new Promise(ok=>{
          const t0=performance.now();
          openChapter('1');renderChapter();
          const first=document.querySelectorAll('.line .z span.w').length;
          const tick=setInterval(()=>{ if(DICT.ready===1){clearInterval(tick);ok({firstPaint:Math.round(t0*0+performance.now()-t0),first:first,words:Object.keys(DICT.w).length,timing:performance.getEntriesByName && (performance.getEntriesByType('resource')||[]).filter(r=>/dict\\.json|pinyin-pro/.test(r.name)).map(r=>({n:r.name.split('/').pop(),dur:Math.round(r.duration),size:r.transferSize}))})}},50);
        })""")
        # 첫 렌더(사전 없이)와 사전 준비 후 시간
        mem = page.evaluate("()=>performance.memory?Math.round(performance.memory.usedJSHeapSize/1048576):null")
        out[name] = {"dictReadyAfterOpen_ms": t["firstPaint"], "words": t["words"], "resources": t["timing"], "heapMB": mem}
        print(name, json.dumps(out[name], ensure_ascii=False))
        ctx.close()
    b.close()
