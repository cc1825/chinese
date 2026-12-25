"""Local Playwright test for HSK native audio integration (mobile 390 + desktop 1280)."""
import json, os, sys, threading, functools, time
os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/work/debs/root/usr/lib/x86_64-linux-gnu:/workspace/work/debs/root/lib/x86_64-linux-gnu")
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright

CHROME = "/workspace/.cache/chromeh/chrome-headless-shell-linux64/chrome-headless-shell"
ROOT = "/workspace/work/cc1825-chinese"
OUT = "/workspace/work/cc1825-chinese/shots_hsk_audio"
os.makedirs(OUT, exist_ok=True)
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"
MODE = sys.argv[1] if len(sys.argv) > 1 else "local"
if MODE == "live":
    BASE = "https://cc1825.github.io/chinese"
    TS = str(int(time.time()))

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
                        f.seek(a)
                        self.wfile.write(f.read(b - a + 1))
                    return
        return super().do_GET()

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)) if detail else ""))

def run():
    srv = None
    if MODE == "local":
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=ROOT))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = BASE + ("/?v=" + str(int(time.time())) if MODE == "local" else "/?v=" + str(int(time.time())))
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"], headless=True)
        for label, vp in (("mobile", {"width": 390, "height": 844}), ("desk", {"width": 1280, "height": 900})):
            print("\n=== " + label)
            ctx = b.new_context(viewport=vp, device_scale_factor=2)
            page = ctx.new_page()
            errs, cons, resps = [], [], []
            page.on("console", lambda m: cons.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errs.append("pageerror: %s" % e))
            page.on("response", lambda r: resps.append((r.status, r.headers.get("content-type", ""), r.url)) if ".mp3" in r.url else None)
            r = page.goto(url, wait_until="load")
            check("page 200 (%s)" % label, r.status == 200, r.status)
            page.wait_for_timeout(400)
            # open 4상 3과
            page.evaluate("gotoChapter('3')")
            page.wait_for_timeout(500)
            info = page.evaluate("""()=>{
              var au=[].slice.call(document.querySelectorAll('#sec-text .hskau'));
              var na=[].slice.call(document.querySelectorAll('#sec-text .hskna'));
              var all=document.querySelector('[data-act="hsk-all"]');
              var sk0=au[0]?au[0].querySelector('.hsk-seek'):null;
              return {ch: ch&&ch.id, au: au.length, na: na.length, all: !!all,
                      srcs: au.map(function(e){return e.querySelector('[data-hsk-i]')?e.getAttribute('data-hsk-i'):null}),
                      dur: au.map(function(e){return e.querySelector('[data-hsk-dur]').textContent}),
                      skDis: sk0?sk0.disabled:null, skMax: sk0?sk0.max:'',
                      b0: au[0]?au[0].querySelector('[data-act=\"hsk-play\"]').textContent:'',
                      sw: document.documentElement.scrollWidth, iw: window.innerWidth};
            }""")
            print(info)
            check("4상3과: 원음 플레이어 5개 + 원음없음 0개 (%s)" % label, info["au"] == 5 and info["na"] == 0 and info["all"], info)
            check("4상3과 课文 플레이어 초기: '▶ 전체 듣기' + 슬라이더 활성(max 777) (%s)" % label,
                  info["b0"] == "▶ 전체 듣기" and info["skDis"] is False and info["skMax"] == "777", info)
            check("가로 넘침 없음 (4상3과, %s)" % label, info["sw"] <= info["iw"], (info["sw"], info["iw"]))
            page.screenshot(path=os.path.join(OUT, f"{MODE}_{label}_4a3_text.png"), full_page=False)
            # scroll to text section top for screenshot
            page.evaluate("document.getElementById('sec-text').scrollIntoView()")
            page.wait_for_timeout(200)
            page.screenshot(path=os.path.join(OUT, f"{MODE}_{label}_4a3_player.png"))
            # play first track
            btn = page.locator('#sec-text .hskau [data-act="hsk-play"]').first
            btn.click()
            page.wait_for_timeout(1800)
            st = page.evaluate("""()=>{
              var a=HSKP.aud;
              return {paused:a&&a.paused, ct:a&&a.currentTime, dur:a&&a.duration, rs:a&&a.readyState, err:a&&a.error&&a.error.code,
                      key:HSKP.key, idx:HSKP.idx, src:a&&a.getAttribute('data-src'),
                      btext:document.querySelector('#sec-text .hskau [data-act="hsk-play"]').textContent,
                      seek:document.querySelector('#sec-text .hskau .hsk-seek').value,
                      seekDis:document.querySelector('#sec-text .hskau .hsk-seek').disabled,
                      cur:document.querySelector('#sec-text .hskau [data-hsk-cur]').textContent};
            }""")
            print("play state", st)
            check("원음 재생 시작 (paused=False, currentTime>0.5) (%s)" % label, st["paused"] is False and (st["ct"] or 0) > 0.5 and st["err"] is None, st)
            check("재생 버튼 '일시정지'로 전환 (%s)" % label, "일시정지" in (st["btext"] or ""), st["btext"])
            check("진행 슬라이더 활성·이동 (%s)" % label, st["seekDis"] is False and int(st["seek"]) > 0, st["seek"])
            mp3 = [x for x in resps if "03-1.mp3" in x[2]]
            check("MP3 응답 200/206 audio/mpeg|mp3 (%s)" % label, len(mp3) > 0 and mp3[-1][0] in (200, 206) and ("audio/mpeg" in mp3[-1][1] or "audio/mp3" in mp3[-1][1]), mp3[-1] if mp3 else None)
            # pause → 위치 고정 → 이어서 재생
            btn.click(); page.wait_for_timeout(250)
            p2 = page.evaluate("()=>{var a=HSKP.aud;return {paused:a.paused, ct:a.currentTime, btext:document.querySelector('#sec-text .hskau [data-act=\"hsk-play\"]').textContent}}")
            check("일시정지 동작 (%s)" % label, p2["paused"] is True and "전체 듣기" in p2["btext"] and p2["btext"].startswith("▶"), p2)
            page.wait_for_timeout(350)
            p2b = page.evaluate("()=>{var a=HSKP.aud;return {paused:a.paused, ct:a.currentTime}}")
            check("일시정지 중 재생 위치 고정 (%s)" % label, p2b["paused"] is True and abs(p2b["ct"] - p2["ct"]) < 0.05, (p2["ct"], p2b["ct"]))
            btn.click(); page.wait_for_timeout(450)
            p2r = page.evaluate("()=>{var a=HSKP.aud;return {paused:a.paused, ct:a.currentTime, btext:document.querySelector('#sec-text .hskau [data-act=\"hsk-play\"]').textContent}}")
            check("다시 누르면 일시정지 지점부터 이어 재생 (%s)" % label,
                  p2r["paused"] is False and p2r["ct"] > p2["ct"] + 0.1 and p2r["btext"].startswith("⏸ 일시정지"), (p2["ct"], p2r))
            btn.click(); page.wait_for_timeout(200)   # 다시 일시정지 (아래 배속·반복·시크 검사용)
            # rate cycle
            rb = page.locator('#sec-text .hskau [data-act="hsk-rate"]').first
            r0 = rb.text_content()
            rb.click(); page.wait_for_timeout(150)
            r1 = rb.text_content()
            rate = page.evaluate("()=>HSKP.aud.playbackRate")
            check("배속 변경 (%s)" % label, r0 != r1 and abs(rate - float(r1.replace("속도 ", "").replace("x", ""))) < 0.01, (r0, r1, rate))
            rb.click(); page.wait_for_timeout(100)
            # loop toggle
            lb = page.locator('#sec-text .hskau [data-act="hsk-loop"]').first
            lb.click(); page.wait_for_timeout(120)
            lp = page.evaluate("()=>({p:document.querySelector('#sec-text .hskau [data-act=\"hsk-loop\"]').getAttribute('aria-pressed'), t:document.querySelector('#sec-text .hskau [data-act=\"hsk-loop\"]').textContent, l:HSKP.loop})")
            check("반복 토글 (%s)" % label, lp["p"] == "true" and lp["l"] is True, lp)
            lb.click(); page.wait_for_timeout(100)
            # seek via input event
            page.evaluate("""()=>{var sk=document.querySelector('#sec-text .hskau .hsk-seek'); sk.value='200'; sk.dispatchEvent(new Event('input',{bubbles:true})); sk.dispatchEvent(new Event('change',{bubbles:true}));}""")
            page.wait_for_timeout(200)
            ct = page.evaluate("()=>HSKP.aud.currentTime")
            seekst = page.evaluate("()=>({paused:HSKP.aud.paused, btn:document.querySelector('#sec-text .hskau [data-act=\"hsk-play\"]').textContent})")
            check("진행 바 시크 (20초) + 시크 뒤 재생 (%s)" % label, abs(ct - 20.0) < 1.0 and seekst["paused"] is False and seekst["btn"].startswith("⏸ 일시정지"), (ct, seekst))
            # 슬라이더 실제 포인터 탭 (약 15% → 4~12초)
            sbox = page.locator('#sec-text .hskau .hsk-seek').first.bounding_box()
            if sbox:
                page.mouse.click(sbox["x"] + sbox["width"] * 0.15, sbox["y"] + sbox["height"] / 2)
                page.wait_for_timeout(450)
                ptap = page.evaluate("()=>({ct:HSKP.aud.currentTime, paused:HSKP.aud.paused, btn:document.querySelector('#sec-text .hskau [data-act=\"hsk-play\"]').textContent, idx:HSKP.idx})")
            else:
                ptap = None
            check("课文 슬라이더 포인터 탭 시크 (%s)" % label,
                  bool(sbox) and bool(ptap) and ptap["idx"] == 0 and ptap["paused"] is False and 4 < ptap["ct"] < 14 and ptap["btn"].startswith("⏸ 일시정지"), (sbox, ptap))
            # queue: play all, then jump near end of track 1 -> should advance to idx 1
            page.locator('[data-act="hsk-all"]').click()
            page.wait_for_timeout(700)
            q1 = page.evaluate("()=>{var a=HSKP.aud;return {paused:a.paused, idx:HSKP.idx, q:HSKP.queue, t:document.querySelector('[data-act=\"hsk-all\"]').textContent}}")
            check("이 과 전체 듣기 시작 (%s)" % label, q1["paused"] is False and q1["q"] is True and q1["idx"] == 0, q1)
            page.evaluate("()=>{var a=HSKP.aud; a.currentTime=Math.max(0,a.duration-0.3);}")
            page.wait_for_timeout(1500)
            q2 = page.evaluate("()=>{var a=HSKP.aud;return {idx:HSKP.idx, src:a.getAttribute('data-src'), paused:a.paused, q:HSKP.queue, ct:a.currentTime}}")
            check("전체 듣기 자동 다음 원음 (%s)" % label, q2["idx"] == 1 and "03-2.mp3" in (q2["src"] or ""), q2)
            # stop via all button
            page.locator('[data-act="hsk-all"]').click()
            page.wait_for_timeout(200)
            # back to list stops audio
            page.evaluate("renderHsk4()")
            page.wait_for_timeout(200)
            st2 = page.evaluate("()=>({paused:HSKP.aud?HSKP.aud.paused:true, idx:HSKP.idx, q:HSKP.queue})")
            check("목록으로 나가면 정지 (%s)" % label, st2["paused"] is True and st2["idx"] == -1, st2)
            # 4상3과 단어 섹션: 새 단어 원음 트랙 (03-voc.mp3)
            page.evaluate("gotoChapter('3')")
            page.wait_for_timeout(400)
            v3 = page.evaluate("()=>({n:document.querySelectorAll('#sec-vocab .hskau').length, dur:(document.querySelector('#sec-vocab [data-hsk-dur]')||{}).textContent})")
            check("4상3과: 새 단어 원음 플레이어 1개 (%s)" % label, v3["n"] == 1 and v3["dur"] == "1:23", v3)
            page.evaluate("renderHsk4()")
            page.wait_for_timeout(200)
            # 4상 1과: 교재 원음 5개 + 문장 TTS 버튼 유지
            page.evaluate("gotoChapter('1')")
            page.wait_for_timeout(400)
            f1 = page.evaluate("()=>({au:document.querySelectorAll('#sec-text .hskau').length, na:document.querySelectorAll('#sec-text .hskna').length, all:!!document.querySelector('[data-act=\"hsk-all\"]'), say:document.querySelectorAll('#sec-text [data-act=\"say\"]').length, sw:document.documentElement.scrollWidth, iw:innerWidth})")
            check("4상1과: 원음 5개 + 문장 TTS 버튼 유지 (%s)" % label, f1["au"] == 5 and f1["all"] and f1["say"] > 0, f1)
            # 5상 1과
            page.evaluate("selectBook('5a')")
            page.wait_for_timeout(900)
            page.evaluate("gotoChapter('5-1')")
            page.wait_for_timeout(600)
            f5 = page.evaluate("()=>({au:document.querySelectorAll('#sec-text .hskau').length, src:(document.querySelector('#sec-text .hskau')||{}).getAttribute&&document.querySelector('#sec-text .hskau').getAttribute('data-hsk-i'), dur:(document.querySelector('#sec-text .hsk-dur, #sec-text [data-hsk-dur]')||{}).textContent, sw:document.documentElement.scrollWidth, iw:innerWidth})")
            check("5상1과: 원음 플레이어 1개 (%s)" % label, f5["au"] == 1, f5)
            page.locator('#sec-text .hskau [data-act="hsk-play"]').click()
            page.wait_for_timeout(1500)
            a5 = page.evaluate("()=>{var a=HSKP.aud;return {src:a.getAttribute('data-src'), paused:a.paused, ct:a.currentTime}}")
            check("5상1과 원음 재생 (%s)" % label, "hsk5a/01-1.mp3" in (a5["src"] or "") and a5["paused"] is False and a5["ct"] > 0.3, a5)
            page.evaluate("document.getElementById('sec-text').scrollIntoView()")
            page.wait_for_timeout(200)
            page.screenshot(path=os.path.join(OUT, f"{MODE}_{label}_5a1_player.png"))
            # 5상1과 단어 섹션: 생단어 원음 트랙
            vh = page.evaluate("()=>({n:document.querySelectorAll('#sec-vocab .hskau').length, cap:(document.querySelector('#sec-vocab [data-hsk-cap]')||{}).textContent||''})")
            check("5상1과 단어 섹션: 생단어 원음 플레이어 (%s)" % label, vh["n"] == 1, vh)
            if vh["n"] == 1:
                page.locator('#sec-vocab .hskau [data-act="hsk-play"]').click()
                page.wait_for_timeout(1200)
                av = page.evaluate("()=>{var a=HSKP.aud;return {src:a.getAttribute('data-src'), paused:a.paused, ct:a.currentTime, idx:HSKP.idx}}")
                check("5상1과 생단어 원음 재생 (%s)" % label, "hsk5a/01-2.mp3" in (av["src"] or "") and av["paused"] is False and av["idx"] == -1, av)
                page.evaluate("document.getElementById('sec-vocab').scrollIntoView()")
                page.wait_for_timeout(150)
                page.screenshot(path=os.path.join(OUT, f"{MODE}_{label}_5a1_vocab.png"))
            # 5상 7과 (2 texts)
            page.evaluate("gotoChapter('5-7')")
            page.wait_for_timeout(500)
            f7 = page.evaluate("()=>[].slice.call(document.querySelectorAll('#sec-text .hskau')).map(function(e){return e.getAttribute('data-hsk-i')})")
            check("5상7과: 원음 2개 (07-1, 07-3) (%s)" % label, len(f7) == 2, f7)
            # 6상 1과
            page.evaluate("selectBook('6a')")
            page.wait_for_timeout(1400)
            page.evaluate("gotoChapter('6a-1')")
            page.wait_for_timeout(500)
            f6 = page.evaluate("()=>({au:document.querySelectorAll('#sec-text .hskau').length, dur:(document.querySelector('#sec-text [data-hsk-dur]')||{}).textContent})")
            page.locator('#sec-text .hskau [data-act="hsk-play"]').click()
            page.wait_for_timeout(1500)
            a6 = page.evaluate("()=>{var a=HSKP.aud;return {src:a.getAttribute('data-src'), paused:a.paused, ct:a.currentTime}}")
            check("6상1과 원음 재생 (%s)" % label, f6["au"] == 1 and "hsk6a/01-1.mp3" in (a6["src"] or "") and a6["paused"] is False, (f6, a6))
            page.evaluate("document.getElementById('sec-text').scrollIntoView()")
            page.wait_for_timeout(200)
            page.screenshot(path=os.path.join(OUT, f"{MODE}_{label}_6a1_player.png"))
            # stop and other tabs still work
            page.evaluate("renderHsk4()")
            page.wait_for_timeout(200)
            page.locator('#tabs [data-t="pod"]').click()
            page.wait_for_timeout(500)
            podok = page.evaluate("()=>({cards:document.querySelectorAll('.epcard').length, sw:document.documentElement.scrollWidth, iw:innerWidth})")
            check("쉐도잉 탭 정상 (%s)" % label, podok["cards"] == 3 and podok["sw"] <= podok["iw"], podok)
            page.locator('#tabs [data-t="words"]').click()
            page.wait_for_timeout(400)
            page.locator('#tabs [data-t="gram"]').click()
            page.wait_for_timeout(400)
            page.locator('#tabs [data-t="hsk4"]').click()
            page.wait_for_timeout(400)
            check("콘솔 에러 0건 (%s)" % label, len(cons) == 0, cons[:3])
            check("페이지 에러 0건 (%s)" % label, len(errs) == 0, errs[:3])
            ctx.close()
        b.close()
    if srv: srv.shutdown()
    fails = [r for r in results if not r[1]]
    print("\nSUMMARY total %d pass %d fail %d" % (len(results), len(results) - len(fails), len(fails)))
    for f in fails: print("FAILED:", f)
    return 0 if not fails else 1

if __name__ == "__main__":
    sys.exit(run())
