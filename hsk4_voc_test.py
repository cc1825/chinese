"""HSK 4급 새 단어 원음(4상 1~10과, 4하 11~20과) 연결 검증 (로컬/라이브, 모바일 390 + 데스크톱 1280)."""
import json, os, sys, threading, functools, time
os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/work/debs/root/usr/lib/x86_64-linux-gnu:/workspace/work/debs/root/lib/x86_64-linux-gnu")
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright

CHROME = "/workspace/.cache/chromeh/chrome-headless-shell-linux64/chrome-headless-shell"
ROOT = "/workspace/work/cc1825-chinese"
OUT = "/workspace/work/cc1825-chinese/shots_hsk4_voc"
DL = "/workspace/downloads"
os.makedirs(OUT, exist_ok=True); os.makedirs(DL, exist_ok=True)
PORT = 8766
BASE = f"http://127.0.0.1:{PORT}"
MODE = sys.argv[1] if len(sys.argv) > 1 else "local"
if MODE == "live":
    BASE = "https://cc1825.github.io/chinese"

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()
    def do_GET(self):
        import re as _re
        rng = self.headers.get("Range")
        path = self.translate_path(self.path)
        if rng and os.path.isfile(path):
            m = _re.match(r"bytes=(\d*)-(\d*)", rng)
            size = os.path.getsize(path)
            if m:
                a = int(m.group(1)) if m.group(1) else 0
                b = int(m.group(2)) if m.group(2) else size - 1
                b = min(b, size - 1)
                if a <= b < size:
                    self.send_response(206)
                    self.send_header("Content-Type", "audio/mpeg")
                    self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
                    self.send_header("Content-Length", str(b - a + 1))
                    self.end_headers()
                    with open(path, "rb") as f:
                        f.seek(a); self.wfile.write(f.read(b - a + 1))
                    return
        return super().do_GET()

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)) if detail else ""))

def vocab_info(page):
    return page.evaluate("""()=>{
      var v=document.getElementById('sec-vocab');
      var au=v?v.querySelectorAll('.hskau'):[];
      var e=au[0];
      return {ch:ch&&ch.id, au:au.length,
              title:e?e.parentNode.querySelector('h2').textContent:'',
              cap:e?(e.querySelector('[data-hsk-cap]')||{}).textContent:'',
              capHid:e&&e.querySelector('[data-hsk-cap]')?e.querySelector('[data-hsk-cap]').hidden:null,
              gapBtn:e&&e.querySelector('[data-act="hsk-gap"]')?e.querySelector('[data-act="hsk-gap"]').textContent:'',
              dur:e?(e.querySelector('[data-hsk-dur]')||{}).textContent:'',
              i:e?e.getAttribute('data-hsk-i'):null,
              src:e?e.querySelector('[data-act="hsk-play"]')?e.querySelector('[data-act="hsk-play"]').getAttribute('data-i'):null:null,
              btn:e?e.querySelector('[data-act="hsk-play"]').textContent:'',
              skMax:e?e.querySelector('.hsk-seek').max:'',
              skDis:e?e.querySelector('.hsk-seek').disabled:null,
              old:(v?v.textContent.indexOf('생단어'):-1),
              sw:document.documentElement.scrollWidth, iw:window.innerWidth};
    }""")

def wait(page, js, timeout=5000, step=100):
    end = time.time() + timeout / 1000.0
    last = None
    while time.time() < end:
        last = page.evaluate(js)
        if last:
            return last
        page.wait_for_timeout(step)
    return last

def play_vocab(page):
    page.locator('#sec-vocab .hskau [data-act="hsk-play"]').click()
    page.wait_for_timeout(1600)
    return page.evaluate("""()=>{var a=HSKP.aud;return {src:a&&a.getAttribute('data-src'), paused:a&&a.paused,
        ct:a&&a.currentTime, dur:a&&a.duration, rs:a&&a.readyState, err:a&&a.error&&a.error.code, idx:HSKP.idx}}""")

def run():
    srv = None
    if MODE == "local":
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=ROOT))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = BASE + "/?v=" + str(int(time.time()))
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"], headless=True)
        for label, vp in (("mobile", {"width": 390, "height": 844}), ("desk", {"width": 1280, "height": 900})):
            print("\n=== " + label)
            ctx = b.new_context(viewport=vp, device_scale_factor=2)
            page = ctx.new_page()
            errs, cons, resps = [], [], []
            page.on("console", lambda m: cons.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errs.append("pageerror: %s" % e))
            page.on("response", lambda r: resps.append((r.status, r.headers.get("content-type", ""), r.url)) if "-voc.mp3" in r.url else None)
            r = page.goto(url, wait_until="load")
            check("page 200 (%s)" % label, r.status == 200, r.status)
            page.wait_for_timeout(500)

            # ---- 4상 1과
            page.evaluate("gotoChapter('1')")
            page.wait_for_timeout(500)
            v1 = vocab_info(page)
            print("4a1", v1)
            check("4상1과 단어 탭 '새 단어 원음' 카드: 캡션 숨김 + 텀 토글 (%s)" % label,
                  v1["au"] == 1 and v1["title"] == "새 단어 원음" and v1["cap"] == "" and v1["capHid"] is True and v1["gapBtn"] == "텀 없음" and v1["i"] == "-1" and v1["src"] == "-1", v1)
            check("4상1과 길이 표시 1:39 (%s)" % label, v1["dur"] == "1:39", v1["dur"])
            check("4상1과 '생단어' 표기 없음 (%s)" % label, v1["old"] == -1)
            check("4상1과 새 단어 원음 초기: '▶ 전체 듣기' + 슬라이더 활성(max 985) (%s)" % label,
                  v1["btn"] == "▶ 전체 듣기" and v1["skDis"] is False and v1["skMax"] == "985", v1)
            check("가로 넘침 없음 4상1과 (%s)" % label, v1["sw"] <= v1["iw"], (v1["sw"], v1["iw"]))
            s1 = play_vocab(page)
            print("play", s1)
            got = [x for x in resps if "hsk4a/01-voc.mp3" in x[2]]
            check("4상1과 새 단어 원음 로드 200 (%s)" % label, len(got) > 0 and got[-1][0] in (200, 206) and ("audio/mpeg" in got[-1][1] or "audio/mp3" in got[-1][1]), got[-1] if got else None)
            check("4상1과 새 단어 원음 재생 (duration>0, currentTime>0.5) (%s)" % label,
                  "hsk4a/01-voc.mp3" in (s1["src"] or "") and s1["paused"] is False and (s1["ct"] or 0) > 0.5 and (s1["dur"] or 0) > 90 and s1["err"] is None and s1["idx"] == -1, s1)
            page.evaluate("document.getElementById('sec-vocab').scrollIntoView()")
            page.wait_for_timeout(250)
            sp = os.path.join(OUT, f"{MODE}_{label}_4a1_voc.png")
            page.screenshot(path=sp)
            if label == "mobile":
                page.screenshot(path=os.path.join(DL, "chinese_hsk4_voc_4a1.png"))
            # ---- 새 단어 원음: ⏸ 일시정지 → ▶ 이어 재생 + 슬라이더 포인터 시크 ----
            btxt = page.locator('#sec-vocab .hskau [data-act="hsk-play"]').text_content()
            check("새 단어 원음 재생 중 버튼 '⏸ 일시정지' (%s)" % label, btxt == "⏸ 일시정지", btxt)
            page.locator('#sec-vocab .hskau [data-act="hsk-play"]').click(); page.wait_for_timeout(250)
            p1 = page.evaluate("()=>({paused:HSKP.aud.paused, ct:HSKP.aud.currentTime, btn:document.querySelector('#sec-vocab .hskau [data-act=\"hsk-play\"]').textContent})")
            check("새 단어 원음 일시정지: 버튼 '▶ 전체 듣기' (%s)" % label, p1["paused"] is True and p1["btn"] == "▶ 전체 듣기", p1)
            page.wait_for_timeout(350)
            p1b = page.evaluate("()=>({paused:HSKP.aud.paused, ct:HSKP.aud.currentTime})")
            check("새 단어 원음 일시정지 위치 고정 (%s)" % label, p1b["paused"] is True and abs(p1b["ct"] - p1["ct"]) < 0.05, (p1["ct"], p1b["ct"]))
            page.locator('#sec-vocab .hskau [data-act="hsk-play"]').click()
            p2 = wait(page, "()=>{var a=HSKP.aud;return (a&&!a.paused&&a.currentTime>%.3f)?{paused:a.paused,ct:a.currentTime,btn:document.querySelector('#sec-vocab .hskau [data-act=\"hsk-play\"]').textContent}:null}" % (p1["ct"] + 0.12), 4000)
            check("새 단어 원음 다시 누르면 일시정지 지점부터 이어 재생 (%s)" % label,
                  bool(p2) and p2["paused"] is False and p2["ct"] > p1["ct"] + 0.1 and p2["btn"] == "⏸ 일시정지", (p1["ct"], p2))
            # 슬라이더 포인터 탭 (약 20% 지점 → 15~25초)
            vsk = page.locator('#sec-vocab .hskau .hsk-seek').first
            vbox = vsk.bounding_box()
            if vbox:
                page.mouse.click(vbox["x"] + vbox["width"] * 0.2, vbox["y"] + vbox["height"] / 2)
                p3 = wait(page, "()=>{var a=HSKP.aud;return (a&&!a.paused&&a.currentTime>12&&a.currentTime<30)?{ct:a.currentTime,btn:document.querySelector('#sec-vocab .hskau [data-act=\"hsk-play\"]').textContent,idx:HSKP.idx}:null}", 4000)
            else:
                p3 = None
            check("새 단어 원음 슬라이더 포인터 탭 시크 (%s)" % label,
                  bool(vbox) and bool(p3) and p3["idx"] == -1 and p3["btn"] == "⏸ 일시정지" and 12 < p3["ct"] < 30, (vbox, p3))
            page.evaluate("()=>hskStop()"); page.wait_for_timeout(150)

            # ---- 4상 3과 (11과처럼 일부 트랙만 합본)
            page.evaluate("gotoChapter('3')")
            page.wait_for_timeout(500)
            v3 = vocab_info(page)
            page.locator('#sec-vocab .hskau [data-act="hsk-play"]').click(); page.wait_for_timeout(1200)
            s3 = page.evaluate("()=>{var a=HSKP.aud;return {src:a.getAttribute('data-src'), paused:a.paused, ct:a.currentTime, dur:a.duration}}")
            check("4상3과 새 단어 원음 (03-voc.mp3) (%s)" % label,
                  v3["au"] == 1 and v3["dur"] == "1:23" and "hsk4a/03-voc.mp3" in (s3["src"] or "") and s3["paused"] is False and s3["dur"] > 60, (v3, s3))
            page.evaluate("HSKP.aud.pause()")

            # ---- 4하 11과
            page.evaluate("renderHsk4()"); page.wait_for_timeout(200)
            page.evaluate("selectBook('4b')")
            page.wait_for_timeout(1000)
            page.evaluate("gotoChapter('11')")
            page.wait_for_timeout(700)
            v11 = vocab_info(page)
            print("4b11", v11)
            check("4하11과 단어 탭 '새 단어 원음' 카드 (%s)" % label,
                  v11["ch"] == "11" and v11["au"] == 1 and v11["title"] == "새 단어 원음" and v11["cap"] == "" and v11["capHid"] is True and v11["gapBtn"] == "텀 없음" and v11["dur"] == "1:08", v11)
            check("가로 넘침 없음 4하11과 (%s)" % label, v11["sw"] <= v11["iw"], (v11["sw"], v11["iw"]))
            s11 = play_vocab(page)
            print("play", s11)
            got = [x for x in resps if "hsk4b/11-voc.mp3" in x[2]]
            check("4하11과 새 단어 원음 로드 200 (%s)" % label, len(got) > 0 and got[-1][0] in (200, 206) and ("audio/mpeg" in got[-1][1] or "audio/mp3" in got[-1][1]), got[-1] if got else None)
            check("4하11과 새 단어 원음 재생 (duration>0, currentTime>0.5) (%s)" % label,
                  "hsk4b/11-voc.mp3" in (s11["src"] or "") and s11["paused"] is False and (s11["ct"] or 0) > 0.5 and (s11["dur"] or 0) > 35 and s11["err"] is None, s11)
            page.evaluate("document.getElementById('sec-vocab').scrollIntoView()")
            page.wait_for_timeout(250)
            page.screenshot(path=os.path.join(OUT, f"{MODE}_{label}_4b11_voc.png"))
            if label == "mobile":
                page.screenshot(path=os.path.join(DL, "chinese_hsk4_voc_4b11.png"))
            page.locator('#sec-vocab .hskau [data-act="hsk-play"]').click(); page.wait_for_timeout(200)

            # ---- 4하 20과 + 855ec19 문장 분리 회귀 (4하 11·20과 본문 .sent)
            sent11 = page.evaluate("()=>({sent:document.querySelectorAll('#sec-text .sent').length, grp:document.querySelectorAll('#sec-text .line.grp').length, lines:document.querySelectorAll('#sec-text .line').length, one:document.querySelectorAll('#sec-text .line .lacts [data-act=\"peek\"]').length, say:document.querySelectorAll('#sec-text .line .lacts [data-act=\"say\"][data-ss]').length, au:document.querySelectorAll('#sec-text .hskau').length})")
            check("855ec19 문장 분리 회귀: 4하11과 1:1 문장 줄(묶음 0) (%s)" % label, sent11["sent"] == 0 and sent11["grp"] == 0 and sent11["lines"] >= 20 and sent11["one"] == sent11["lines"] and sent11["say"] == sent11["lines"] and sent11["au"] == 5, sent11)
            page.evaluate("gotoChapter('20')")
            page.wait_for_timeout(700)
            v20 = vocab_info(page)
            sent20 = page.evaluate("()=>({sent:document.querySelectorAll('#sec-text .sent').length, grp:document.querySelectorAll('#sec-text .line.grp').length, lines:document.querySelectorAll('#sec-text .line').length})")
            page.locator('#sec-vocab .hskau [data-act="hsk-play"]').click(); page.wait_for_timeout(1300)
            s20 = page.evaluate("()=>{var a=HSKP.aud;return {src:a.getAttribute('data-src'), paused:a.paused, ct:a.currentTime, dur:a.duration}}")
            check("4하20과 새 단어 원음 (20-voc.mp3) + 문장 분리 (%s)" % label,
                  v20["au"] == 1 and v20["dur"] == "1:09" and "hsk4b/20-voc.mp3" in (s20["src"] or "") and s20["paused"] is False and s20["dur"] > 60 and sent20["sent"] == 0 and sent20["grp"] == 0 and sent20["lines"] >= 20, (v20, s20, sent20))
            page.evaluate("HSKP.aud.pause()")
            page.evaluate("renderHsk4()"); page.wait_for_timeout(200)

            # ---- 5상 1과 회귀
            page.evaluate("selectBook('5a')")
            page.wait_for_timeout(1000)
            page.evaluate("gotoChapter('5-1')")
            page.wait_for_timeout(700)
            v5 = vocab_info(page)
            check("5상1과 새 단어 원음 카드 회귀 (%s)" % label,
                  v5["au"] == 1 and v5["title"] == "새 단어 원음" and v5["cap"] == "" and v5["capHid"] is True and v5["gapBtn"] == "텀 없음" and v5["dur"] == "1:17", v5)
            s5 = play_vocab(page)
            check("5상1과 새 단어 원음 재생 회귀 (01-2.mp3) (%s)" % label,
                  "hsk5a/01-2.mp3" in (s5["src"] or "") and s5["paused"] is False and (s5["ct"] or 0) > 0.5 and s5["err"] is None, s5)
            t5 = page.evaluate("()=>{var v=document.querySelectorAll('#sec-text .hskau').length; return {au:v, sent:document.querySelectorAll('#sec-text .sent').length, sw:document.documentElement.scrollWidth, iw:innerWidth}}")
            check("5상1과 본문 원음 회귀 1개 + 넘침 없음 (%s)" % label, t5["au"] == 1 and t5["sw"] <= t5["iw"], t5)
            page.evaluate("HSKP.aud.pause()")

            # ---- 6상 1과 새 단어 원음도 그대로
            page.evaluate("renderHsk4()"); page.wait_for_timeout(200)
            page.evaluate("selectBook('6a')")
            page.wait_for_timeout(1500)
            page.evaluate("gotoChapter('6a-1')")
            page.wait_for_timeout(700)
            v6 = vocab_info(page)
            check("6상1과 새 단어 원음 회귀 (%s)" % label, v6["au"] == 1 and v6["dur"] == "1:29", v6)

            # ---- 다른 탭 동작 + 콘솔
            page.evaluate("renderHsk4()"); page.wait_for_timeout(200)
            page.locator('#tabs [data-t="pod"]').click(); page.wait_for_timeout(500)
            pod = page.evaluate("()=>({cards:document.querySelectorAll('.epcard').length, sw:document.documentElement.scrollWidth, iw:innerWidth})")
            check("쉐도잉 탭 정상 (%s)" % label, pod["cards"] == 3 and pod["sw"] <= pod["iw"], pod)
            page.locator('#tabs [data-t="words"]').click(); page.wait_for_timeout(300)
            page.locator('#tabs [data-t="gram"]').click(); page.wait_for_timeout(300)
            page.locator('#tabs [data-t="hsk4"]').click(); page.wait_for_timeout(300)
            check("콘솔 에러 0건 (%s)" % label, len(cons) == 0, cons[:3])
            check("페이지 에러 0건 (%s)" % label, len(errs) == 0, errs[:3])
            ctx.close()
        b.close()
    if srv: srv.shutdown()
    fails = [r for r in results if not r[1]]
    print("\n%d checks, %d failed" % (len(results), len(fails)))
    return 0 if not fails else 1

if __name__ == "__main__":
    sys.exit(run())
