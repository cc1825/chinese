import json, os, threading, functools, http.server, socketserver
os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/work/debs/root/usr/lib/x86_64-linux-gnu:/workspace/work/debs/root/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright
ROOT = "/workspace/work/cc1825-chinese"
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
url = "http://127.0.0.1:%d/index.html" % httpd.server_address[1]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/workspace/.cache/chromeh/chrome-headless-shell-linux64/chrome-headless-shell", args=["--no-sandbox"], headless=True)
    page = b.new_page()
    page.goto(url, wait_until="load")
    page.wait_for_timeout(800)
    data = page.evaluate("()=>JSON.stringify(CHAPTERS)")
    b.close()
out = json.loads(data)
json.dump({"book":"4上","chapters":out}, open(os.path.join(ROOT,"tools/hsk4a.json"),"w"), ensure_ascii=False)
print("chapters", len(out), "keys", list(out[0].keys()))
