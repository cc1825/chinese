"""사전·병음 변경 화면 캡처 → shots_nx/"""
import os, sys, threading, functools, http.server, socketserver
os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/work/debs/root/usr/lib/x86_64-linux-gnu:/workspace/work/debs/root/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright

ROOT = "/workspace/work/cc1825-chinese"
OUT = os.path.join(ROOT, "shots_nx")
MODE = sys.argv[1] if len(sys.argv) > 1 else "local"
CHROME = "/workspace/.cache/chromeh/chrome-headless-shell-linux64/chrome-headless-shell"

if MODE == "local":
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", 0), h)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    URL = "http://127.0.0.1:%d/index.html" % httpd.server_address[1]
else:
    URL = "https://cc1825.github.io/chinese/"

def shot(page, name):
    p = os.path.join(OUT, name + ".png")
    page.screenshot(path=p)
    print("saved", p)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"], headless=True)
    for label, vp, scale in (("m", {"width": 390, "height": 844}, 2), ("d", {"width": 1280, "height": 900}, 1)):
        ctx = b.new_context(viewport=vp, device_scale_factor=scale)
        page = ctx.new_page()
        page.goto(URL, wait_until="load")
        page.evaluate("()=>{localStorage.clear()}"); page.reload(wait_until="load")
        page.wait_for_timeout(300)
        page.evaluate("()=>{openChapter('1');renderChapter();window.scrollTo(0,0)}")
        page.wait_for_function("()=>DICT.ready===1", timeout=20000)
        page.wait_for_timeout(300)
        shot(page, "dict_%s_ch1_text" % label)

        # 件 단어 팝업
        page.evaluate("async()=>{for(const bk of BOOKS){if(bk.file)await new Promise(ok=>loadBook(bk.key,()=>ok()))}}")
        cid = page.evaluate("""()=>{for(const c of CHAPTERS){for(const t of (c.TEXTS||[])){for(const l of (t.lines||[])){if(!l||!l[1])continue;
          if(tokText(l[1]).map(x=>x.t).indexOf('件')>=0)return c.id}}}return null}""")
        page.evaluate("(id)=>{openChapter(id);renderChapter();window.scrollTo(0,0)}", cid)
        page.wait_for_timeout(400)
        el = page.locator('.line .z span.w[data-w="件"]').first
        el.scroll_into_view_if_needed()
        el.click()
        page.wait_for_timeout(300)
        el.scroll_into_view_if_needed()
        shot(page, "dict_%s_jian_pop" % label)
        page.evaluate("()=>closePop()")

        # 6하 과 (고급 어휘)
        page.evaluate("""async()=>{
          await new Promise(ok=>loadBook('6b',ok));
          const c=BOOKCH['6b'][0];
          openChapter(c.id);renderChapter();window.scrollTo(0,0);
        }""")
        page.wait_for_timeout(600)
        shot(page, "dict_%s_ch6b" % label)

        # 문법 해설 (저장 예시 + 로컬 병음)
        page.evaluate("""()=>{
          GR=[{id:'gs1',zh:'我去银行取钱，然后听音乐。',py:'',ko:'나는 은행에 가서 돈을 찾은 뒤 음악을 듣는다.',gr:'',st:'주어+동사+목적어가 이어지는 문장이에요.',
               gp:[{pat:'然后',ex:'앞의 동작이 끝난 뒤 다음 동작이 이어짐을 나타내요.',eg:{zh:'他长大了想当音乐老师。',py:'',ko:'그는 자라서 음악 선생님이 되고 싶어 한다.'}}],
               words:[{zh:'取钱',py:'',ko:'돈을 찾다'},{zh:'音乐',py:'',ko:'음악'}]}];
          saveGR();setTab('gram');
          const d=document.querySelector('.grrow');if(d)d.open=true;
        }""")
        page.wait_for_timeout(500)
        shot(page, "dict_%s_gram" % label)

        # 단어장
        page.evaluate("""()=>{U={'件':['jiàn','(옷·일을 세는 단위) 벌, 건'],'大企业':['dàqǐyè','대기업'],'大部分':['dàbùfèn','대부분']};saveU();setTab('words')}""")
        page.wait_for_timeout(300)
        shot(page, "dict_%s_words" % label)
        ctx.close()
    b.close()
