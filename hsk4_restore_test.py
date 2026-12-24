"""빠진 HSK 4급 원음 4트랙(03-4, 11-3, 11-5, 15-3) 복원 + .line.cont 정렬 검증 (로컬/라이브, 모바일 390·데스크톱 1280)."""
import json, os, sys, threading, functools, time, urllib.request
os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/work/debs/root/usr/lib/x86_64-linux-gnu:/workspace/work/debs/root/lib/x86_64-linux-gnu")
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright

CHROME = "/workspace/.cache/chromeh/chrome-headless-shell-linux64/chrome-headless-shell"
ROOT = "/workspace/work/cc1825-chinese"
DL = "/workspace/downloads"
OUT = "/workspace/work/cc1825-chinese/shots_hsk4_restore"
os.makedirs(OUT, exist_ok=True); os.makedirs(DL, exist_ok=True)
PORT = 8767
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
        rng = self.headers.get("Range"); path = self.translate_path(self.path)
        if rng and os.path.isfile(path):
            m = _re.match(r"bytes=(\d*)-(\d*)", rng); size = os.path.getsize(path)
            if m:
                a = int(m.group(1)) if m.group(1) else 0
                b = int(m.group(2)) if m.group(2) else size - 1
                b = min(b, size - 1)
                if a <= b < size:
                    self.send_response(206); self.send_header("Content-Type", "audio/mpeg")
                    self.send_header("Content-Range", f"bytes {a}-{b}/{size}"); self.send_header("Content-Length", str(b - a + 1))
                    self.end_headers()
                    with open(path, "rb") as f: f.seek(a); self.wfile.write(f.read(b - a + 1))
                    return
        return super().do_GET()

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)) if detail else ""), flush=True)

FILES = [
    ("audio/hsk/hsk4a/03-4.mp3", 320624, 64.023),
    ("audio/hsk/hsk4b/11-3.mp3", 393164, 78.532),
    ("audio/hsk/hsk4b/11-5.mp3", 428444, 85.581),
    ("audio/hsk/hsk4b/15-3.mp3", 530324, 105.977),
    ("audio/hsk/hsk4a/03-voc.mp3", 413144, 82.620),
    ("audio/hsk/hsk4b/11-voc.mp3", 341504, 68.292),
    ("audio/hsk/hsk4b/15-voc.mp3", 314144, 62.820),
]

def http_checks():
    for path, size, dur in FILES:
        url = BASE + "/" + path + ("?v=" + str(int(time.time())) if MODE == "live" else "")
        try:
            req = urllib.request.Request(url, headers={"Range": "bytes=0-179", "Cache-Control": "no-cache", "User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                st = r.status; body = r.read(); ct = r.headers.get("Content-Type", ""); cr = r.headers.get("Content-Range", "")
            ok = st in (200, 206) and len(body) in (180, size) and ("audio/mpeg" in ct or "audio/mp3" in ct)
            check("HTTP %s %s (%s)" % (st, path, MODE), ok, (st, len(body), ct, cr))
        except Exception as e:
            check("HTTP %s (%s)" % (path, MODE), False, str(e))

def probe_lines(page):
    return page.evaluate("""()=>{
      function textLeft(el){ if(!el) return null; const r=document.createRange(); r.selectNodeContents(el); const b=r.getBoundingClientRect(); return Math.round(b.left*10)/10; }
      const lines=[...document.querySelectorAll('#sec-text .line')];
      const out={cont:0, bad:[], lefts:[]};
      lines.forEach((el,i)=>{
        const isCont=el.classList.contains('cont'); if(isCont) out.cont++;
        const z=textLeft(el.querySelector('.z')), py=textLeft(el.querySelector('.py')), k=textLeft(el.querySelector('.k'));
        out.lefts.push([z,py,k]);
        if(z!==null && out.baseZ===undefined) out.baseZ=z;
        if(z!==out.baseZ || (py!==null&&py!==out.baseZ) || (k!==null&&k!==out.baseZ)) out.bad.push({i, cls:el.className, z, py, k, padL:getComputedStyle(el.querySelector('.z')).paddingLeft});
      });
      out.baseZ=out.baseZ;
      return out;
    }""")

def run():
    srv = None
    if MODE == "local":
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=ROOT))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    http_checks()
    url = BASE + "/?v=" + str(int(time.time()))
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"], headless=True)
        for label, vp in (("mobile", {"width": 390, "height": 844}), ("desk", {"width": 1280, "height": 900})):
            print("\n=== " + label, flush=True)
            ctx = b.new_context(viewport=vp, device_scale_factor=2)
            page = ctx.new_page()
            errs, cons, resps = [], [], []
            page.on("console", lambda m: cons.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errs.append("pageerror: %s" % e))
            page.on("response", lambda r: resps.append((r.status, r.headers.get("content-type", ""), r.url)) if ".mp3" in r.url else None)
            r = page.goto(url, wait_until="load")
            check("page 200 (%s)" % label, r.status == 200, r.status)
            page.wait_for_timeout(600)

            # --- 4상 3과: 5트랙 모두 플레이어
            page.evaluate("gotoChapter('3')"); page.wait_for_timeout(500)
            i3 = page.evaluate("""()=>{
              const au=[...document.querySelectorAll('#sec-text .hskau')];
              return {au:au.length, na:document.querySelectorAll('#sec-text .hskna').length,
                      dur:au.map(e=>e.querySelector('[data-hsk-dur]').textContent),
                      audible:hskAudible(), vocdur:(document.querySelector('#sec-vocab [data-hsk-dur]')||{}).textContent,
                      sw:document.documentElement.scrollWidth, iw:innerWidth};
            }""")
            print("4a3", i3)
            check("4상3과 본문 원음 5개, 누락 0 (%s)" % label, i3["au"] == 5 and i3["na"] == 0 and i3["audible"] == [0,1,2,3,4], i3)
            check("4상3과 본문 길이 03-4 = 1:04 (%s)" % label, i3["dur"][3] == "1:04", i3["dur"])
            check("4상3과 새 단어 원음 1:23 (%s)" % label, i3["vocdur"] == "1:23", i3["vocdur"])
            check("가로 넘침 없음 4상3과 (%s)" % label, i3["sw"] <= i3["iw"], (i3["sw"], i3["iw"]))
            # play 03-4 (idx 3)
            page.locator('#sec-text .hskau').nth(3).locator('[data-act="hsk-play"]').click()
            page.wait_for_timeout(1800)
            s4 = page.evaluate("()=>{var a=HSKP.aud;return {src:a.getAttribute('data-src'), paused:a.paused, ct:a.currentTime, dur:a.duration, err:a&&a.error&&a.error.code, idx:HSKP.idx}}")
            print("play 03-4", s4)
            check("03-4 재생 (src 03-4.mp3, paused False, ct>0.5) (%s)" % label,
                  "hsk4a/03-4.mp3" in (s4["src"] or "") and s4["paused"] is False and (s4["ct"] or 0) > 0.3 and s4["err"] is None and s4["idx"] == 3, s4)
            got = [x for x in resps if "hsk4a/03-4.mp3" in x[2]]
            check("03-4 MP3 응답 200/206 audio/mpeg (%s)" % label, len(got) > 0 and got[-1][0] in (200, 206) and ("audio/mpeg" in got[-1][1] or "audio/mp3" in got[-1][1]), got[-1] if got else None)
            page.evaluate("HSKP.aud.pause()")

            # --- 4하 11과: 5트랙
            page.evaluate("renderHsk4()"); page.wait_for_timeout(200)
            page.evaluate("selectBook('4b')"); page.wait_for_timeout(1100)
            page.evaluate("gotoChapter('11')"); page.wait_for_timeout(700)
            i11 = page.evaluate("""()=>{
              const au=[...document.querySelectorAll('#sec-text .hskau')];
              return {ch:ch&&ch.id, au:au.length, na:document.querySelectorAll('#sec-text .hskna').length,
                      dur:au.map(e=>e.querySelector('[data-hsk-dur]').textContent), audible:hskAudible(),
                      vocdur:(document.querySelector('#sec-vocab [data-hsk-dur]')||{}).textContent,
                      sw:document.documentElement.scrollWidth, iw:innerWidth};
            }""")
            print("4b11", i11)
            check("4하11과 본문 원음 5개, 누락 0 (%s)" % label, i11["ch"] == "11" and i11["au"] == 5 and i11["na"] == 0 and i11["audible"] == [0,1,2,3,4], i11)
            check("4하11과 길이 11-3=1:19, 11-5=1:26 (%s)" % label, i11["dur"][2] == "1:19" and i11["dur"][4] == "1:26", i11["dur"])
            check("4하11과 새 단어 원음 1:08 (%s)" % label, i11["vocdur"] == "1:08", i11["vocdur"])
            for idx, fn in ((2, "11-3.mp3"), (4, "11-5.mp3")):
                page.locator('#sec-text .hskau').nth(idx).locator('[data-act="hsk-play"]').click()
                page.wait_for_timeout(1800)
                st = page.evaluate("()=>{var a=HSKP.aud;return {src:a.getAttribute('data-src'), paused:a.paused, ct:a.currentTime, dur:a.duration, err:a&&a.error&&a.error.code, idx:HSKP.idx}}")
                check("%s 재생 (%s)" % (fn, label), "hsk4b/" + fn in (st["src"] or "") and st["paused"] is False and (st["ct"] or 0) > 0.3 and st["err"] is None and st["idx"] == idx, st)
                got = [x for x in resps if "hsk4b/" + fn in x[2]]
                check("%s MP3 200/206 (%s)" % (fn, label), len(got) > 0 and got[-1][0] in (200, 206) and ("audio/mpeg" in got[-1][1] or "audio/mp3" in got[-1][1]), got[-1] if got else None)
                page.evaluate("HSKP.aud.pause()")
            # voc 11
            page.locator('#sec-vocab .hskau [data-act="hsk-play"]').click(); page.wait_for_timeout(1400)
            v11 = page.evaluate("()=>{var a=HSKP.aud;return {src:a.getAttribute('data-src'), paused:a.paused, ct:a.currentTime, dur:a.duration, idx:HSKP.idx}}")
            check("4하11과 새 단어 원음 재생 (dur 68.3) (%s)" % label, "hsk4b/11-voc.mp3" in (v11["src"] or "") and v11["paused"] is False and abs((v11["dur"] or 0) - 68.29) < 0.3 and v11["idx"] == -1, v11)
            page.evaluate("HSKP.aud.pause()")

            # --- 4하 15과: 5트랙
            page.evaluate("renderHsk4()"); page.wait_for_timeout(200)
            page.evaluate("gotoChapter('15')"); page.wait_for_timeout(700)
            i15 = page.evaluate("""()=>{
              const au=[...document.querySelectorAll('#sec-text .hskau')];
              return {ch:ch&&ch.id, au:au.length, na:document.querySelectorAll('#sec-text .hskna').length,
                      dur:au.map(e=>e.querySelector('[data-hsk-dur]').textContent), audible:hskAudible(),
                      vocdur:(document.querySelector('#sec-vocab [data-hsk-dur]')||{}).textContent,
                      sw:document.documentElement.scrollWidth, iw:innerWidth};
            }""")
            print("4b15", i15)
            check("4하15과 본문 원음 5개, 누락 0 (%s)" % label, i15["ch"] == "15" and i15["au"] == 5 and i15["na"] == 0 and i15["audible"] == [0,1,2,3,4], i15)
            check("4하15과 길이 15-3=1:46 (%s)" % label, i15["dur"][2] == "1:46", i15["dur"])
            check("4하15과 새 단어 원음 1:03 (%s)" % label, i15["vocdur"] == "1:03", i15["vocdur"])
            page.locator('#sec-text .hskau').nth(2).locator('[data-act="hsk-play"]').click()
            page.wait_for_timeout(1800)
            st15 = page.evaluate("()=>{var a=HSKP.aud;return {src:a.getAttribute('data-src'), paused:a.paused, ct:a.currentTime, dur:a.duration, err:a&&a.error&&a.error.code, idx:HSKP.idx}}")
            check("15-3 재생 (%s)" % label, "hsk4b/15-3.mp3" in (st15["src"] or "") and st15["paused"] is False and (st15["ct"] or 0) > 0.3 and st15["err"] is None and st15["idx"] == 2, st15)
            got = [x for x in resps if "hsk4b/15-3.mp3" in x[2]]
            check("15-3 MP3 200/206 (%s)" % label, len(got) > 0 and got[-1][0] in (200, 206) and ("audio/mpeg" in got[-1][1] or "audio/mp3" in got[-1][1]), got[-1] if got else None)
            page.evaluate("HSKP.aud.pause()")
            page.locator('#sec-vocab .hskau [data-act="hsk-play"]').click(); page.wait_for_timeout(1400)
            v15 = page.evaluate("()=>{var a=HSKP.aud;return {src:a.getAttribute('data-src'), paused:a.paused, ct:a.currentTime, dur:a.duration, idx:HSKP.idx}}")
            check("4하15과 새 단어 원음 재생 (dur 62.8) (%s)" % label, "hsk4b/15-voc.mp3" in (v15["src"] or "") and v15["paused"] is False and abs((v15["dur"] or 0) - 62.82) < 0.3 and v15["idx"] == -1, v15)
            page.evaluate("HSKP.aud.pause()")

            # --- 4하 11과 전체 듣기 자동 진행 순서 (11-3 → 11-4 → 11-5, 누락 없이)
            page.evaluate("renderHsk4()"); page.wait_for_timeout(200)
            page.evaluate("gotoChapter('11')"); page.wait_for_timeout(600)
            ad = page.evaluate("""()=>{
              HSKP.queue=true; hskLoad(2,false);
              const out=[];
              const snap=()=>out.push({idx:HSKP.idx, src:HSKP.aud.getAttribute('data-src')});
              snap(); hskEnded(); snap(); hskEnded(); snap(); hskEnded(); snap();
              try{HSKP.aud.pause()}catch(e){}; hskStop();
              return out;
            }""")
            check("4하11과 전체 듣기 순서: 11-3→11-4→11-5→종료 (%s)" % label,
                  ad[0]["idx"] == 2 and "11-3.mp3" in (ad[0]["src"] or "") and ad[1]["idx"] == 3 and "11-4.mp3" in (ad[1]["src"] or "")
                  and ad[2]["idx"] == 4 and "11-5.mp3" in (ad[2]["src"] or "") and ad[3]["idx"] == 4, ad)
            page.evaluate("renderHsk4()"); page.wait_for_timeout(200)

            # --- .line.cont 정렬 (4상 1과)
            page.evaluate("selectBook('4a')"); page.wait_for_timeout(500)
            page.evaluate("gotoChapter('1')"); page.wait_for_timeout(600)
            page.evaluate("()=>{document.body.classList.add('show-ko')}"); page.wait_for_timeout(200)
            pl = probe_lines(page)
            print("cont align", {k: pl[k] for k in ("cont", "baseZ", "bad")})
            check(".line.cont 존재 (%s)" % label, pl["cont"] >= 2, pl["cont"])
            check(".line.cont 중국어·병음·해석 왼쪽 x좌표 = 일반 줄과 일치, bad 0 (%s)" % label, len(pl["bad"]) == 0, pl["bad"][:3])
            sw = page.evaluate("()=>({sw:document.documentElement.scrollWidth, iw:innerWidth})")
            check("가로 넘침 없음 4상1과 (%s)" % label, sw["sw"] <= sw["iw"], sw)
            # scroll first cont line into view for screenshot
            page.evaluate("""()=>{const ls=[...document.querySelectorAll('#sec-text .line.cont')]; const el=ls[0]; window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - 220);}""")
            page.wait_for_timeout(300)
            sp = os.path.join(OUT, f"{MODE}_{label}_cont_align.png")
            page.screenshot(path=sp)
            if label == "mobile":
                page.screenshot(path=os.path.join(DL, "chinese_cont_align_fix.png"))
            check("콘솔 에러 0건 (%s)" % label, len(cons) == 0, cons[:3])
            check("페이지 에러 0건 (%s)" % label, len(errs) == 0, errs[:3])
            ctx.close()
        b.close()
    if srv: srv.shutdown()
    fails = [r for r in results if not r[1]]
    print("\n%d checks, %d failed" % (len(results), len(fails)))
    for f in fails: print("FAILED:", f)
    return 0 if not fails else 1

if __name__ == "__main__":
    sys.exit(run())
