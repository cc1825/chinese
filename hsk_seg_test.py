"""HSK 문장·단어 구간 원음 + 쉐도잉 모드 검증 (로컬/라이브, 모바일 390 + 데스크톱 1280)."""
import json, os, re, sys, threading, functools, time
os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/work/debs/root/usr/lib/x86_64-linux-gnu:/workspace/work/debs/root/lib/x86_64-linux-gnu")
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright

CHROME = "/workspace/.cache/chromeh/chrome-headless-shell-linux64/chrome-headless-shell"
ROOT = "/workspace/work/cc1825-chinese"
DL = "/workspace/downloads"
os.makedirs(DL, exist_ok=True)
PORT = 8768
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
        rng = self.headers.get("Range")
        path = self.translate_path(self.path)
        if rng and os.path.isfile(path):
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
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
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)) if detail else ""), flush=True)


SPY = """
window.__tts = [];
try {
  window.speechSynthesis.speak = function(u){ window.__tts.push(u.text); };
  window.speechSynthesis.cancel = function(){};
} catch(e) {}
"""

STATE = """(()=>{var a=SEG.aud;return {
  on:SEG.on, playing:SEG.playing, kind:SEG.kind, key:SEG.key, start:SEG.start, end:SEG.end,
  src:a&&a.getAttribute('data-seg-src'), ct:a&&(a.currentTime||0), paused:a&&a.paused, rate:a&&a.playbackRate,
  tts:window.__tts.length, lastTts:window.__tts.slice(-1)[0]||'',
  snd:document.querySelectorAll('#sec-text .snd').length,
  shcur:document.querySelectorAll('.shcur').length, shgap:document.querySelectorAll('.shgap').length,
  shadOn:SHAD.on, phase:SHAD.phase, cur:SHAD.cur, stat:(document.getElementById('shadStat')||{}).textContent||'',
  hskPaused:(window.HSKP&&HSKP.aud)?HSKP.aud.paused:null
}})()"""


def wait(pg, js, timeout=6000, step=100):
    end = time.time() + timeout / 1000.0
    last = None
    while time.time() < end:
        last = pg.evaluate(js)
        if last:
            return last
        pg.wait_for_timeout(step)
    return last


def overflow(pg):
    return pg.evaluate("()=>[document.documentElement.scrollWidth, window.innerWidth]")


def run_label(b, label, vp, shots):
    print("\n=== " + label, flush=True)
    ctx = b.new_context(viewport=vp, device_scale_factor=2)
    pg = ctx.new_page()
    errs, cons, resps = [], [], []
    pg.on("console", lambda m: cons.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errs.append("pageerror: %s" % e))
    pg.on("response", lambda r: resps.append((r.status, r.url)) if (".mp3" in r.url or "hsk_sent_ts.json" in r.url or "hsk_vocab_ts.json" in r.url) else None)
    pg.add_init_script(SPY)
    url = BASE + "/?v=" + str(int(time.time() * 1000)) if MODE == "live" else BASE + "/index.html?t=" + str(int(time.time()))
    r = pg.goto(url, wait_until="load")
    check("page 200 (%s)" % label, r.status == 200, r.status)
    pg.wait_for_timeout(500)
    pg.evaluate("()=>{try{localStorage.clear()}catch(e){}}")
    pg.reload(wait_until="load")
    pg.wait_for_timeout(500)

    # 타임스탬프 경량 JSON 응답
    pg.evaluate("gotoChapter('1')")
    pg.wait_for_timeout(900)
    ok_ts = wait(pg, "()=>!!(TSMEM.sent&&TSMEM.vocab)", 8000)
    sent_res = [x for x in resps if "hsk_sent_ts.json" in x[1]]
    voc_res = [x for x in resps if "hsk_vocab_ts.json" in x[1]]
    check("경량 타임스탬프 JSON 로드 (%s)" % label, bool(ok_ts) and sent_res and voc_res and sent_res[-1][0] == 200 and voc_res[-1][0] == 200, (sent_res[-1:] or None, voc_res[-1:] or None))

    info = pg.evaluate("""()=>{
      var b=document.getElementById('shadbar');
      return {lines:document.querySelectorAll('#sec-text .line').length, sbtns:document.querySelectorAll('#sec-text [data-ss]').length,
              bar:!!b, barW:b?b.getBoundingClientRect().width:0, stat:document.getElementById('shadStat').textContent,
              goText:document.getElementById('shadGo').textContent, barText:b?b.textContent:'',
              sw:document.documentElement.scrollWidth, iw:innerWidth,
              go:document.getElementById('shadGo').hidden, stop:document.getElementById('shadStop').hidden};
    }""")
    check("4상1과: 쉐도잉 바 + 문장 ▶ 36개 (%s)" % label, info["bar"] and info["sbtns"] == 36 and info["stat"] == "36문장" and info["go"] is False and info["stop"] is True, info)
    check("4상1과: 따라 말하기 바 문구 '연속 따라 말하기' (%s)" % label, info["goText"] == "▶ 연속 따라 말하기" and "쉐도잉" not in info["barText"], (info["goText"], info["barText"]))
    ov = overflow(pg)
    check("4상1과 가로 넘침 0 (%s)" % label, ov[0] <= ov[1], ov)

    # ---- 문장 ▶: 실제 본문 원음 구간 재생 ----
    seg0 = pg.evaluate("()=>hskSentSeg(0,0)")
    btn = pg.locator("#sec-text .line:not(.grp) [data-ss]").first
    btn.click()
    st = wait(pg, "()=>{var s=SEG.on&&SEG.playing&&SEG.kind==='sent'&&SEG.aud&&!SEG.aud.paused&&SEG.aud.currentTime>=SEG.start+0.15;return s?%s:null}" % STATE, 5000)
    check("4상1과 문장 ▶: hsk4a/01-1.mp3 구간 재생 (%s)" % label, bool(st) and st["src"] == seg0["url"] and "hsk4a/01-1.mp3" in st["src"] and abs(st["start"] - seg0["start"]) < 0.01 and st["ct"] >= seg0["start"] + 0.1 and st["ct"] < seg0["end"], (seg0, st))
    check("문장 재생 중 강조(.snd) + 버튼 ■ (%s)" % label, st and st["snd"] == 1 and st["tts"] == 0 and pg.locator("#sec-text .line:not(.grp) [data-ss]").first.text_content() == "■", st)
    # end에서 정지까지 대기
    end_st = wait(pg, "()=>{if(SEG.on)return null;var a=SEG.aud;if(!a||a.currentTime<SEG.start)return null;return %s}" % STATE, int((seg0["end"] - seg0["start"]) * 1000) + 6000)
    check("문장 끝에서 정확히 정지 (speechSynthesis 미호출) (%s)" % label, bool(end_st) and end_st["paused"] and abs(end_st["ct"] - seg0["end"]) < 0.25 and end_st["snd"] == 0 and end_st["tts"] == 0 and pg.locator("#sec-text .line:not(.grp) [data-ss]").first.text_content() == "▶", end_st)
    # 재클릭 정지
    btn.click()
    wait(pg, "()=>SEG.playing&&SEG.on", 3000)
    btn.click()
    pg.wait_for_timeout(250)
    st = pg.evaluate(STATE)
    check("문장 ▶ 재클릭으로 즉시 정지 (%s)" % label, st["on"] is False and st["paused"] is True and st["snd"] == 0 and btn.text_content() == "▶", st)

    # ---- 상단 전체 듣기와 상호 정지(mutex) ----
    pg.locator('[data-act="hsk-all"]').click()
    wait(pg, "()=>HSKP.aud&&!HSKP.aud.paused&&HSKP.aud.currentTime>0.1", 4000)
    btn.click()
    st = wait(pg, "()=>(SEG.on&&SEG.playing&&SEG.aud.currentTime>SEG.start+0.1)?%s:null" % STATE, 4000)
    check("전체 듣기 중 문장 ▶ → 전체 듣기 일시정지 (%s)" % label, bool(st) and st["hskPaused"] is True, st)
    pg.locator('[data-act="hsk-all"]').click()
    pg.wait_for_timeout(700)
    st2 = pg.evaluate(STATE)
    hsk_play = pg.evaluate("()=>HSKP.aud&&!HSKP.aud.paused")
    check("문장 재생 중 전체 듣기 → 문장 정지 (%s)" % label, st2["on"] is False and hsk_play is True, (st2, hsk_play))
    pg.evaluate("()=>{try{hskStop();hskPaint()}catch(e){}}")
    pg.wait_for_timeout(200)

    # ---- 쉐도잉 모드 ----
    pg.locator("#shadGo").click()
    st = wait(pg, "()=>(SHAD.on&&SEG.on&&SEG.kind==='shadow'&&SEG.playing&&SEG.aud.currentTime>SEG.start+0.1)?%s:null" % STATE, 6000)
    in_view = pg.evaluate("()=>{var e=document.querySelector('.shcur');if(!e)return false;var r=e.getBoundingClientRect();return r.top>=-2&&r.bottom<=innerHeight+2}")
    check("쉐도잉 시작: 1번 문장 원음 재생 + 상태 표시 (%s)" % label, bool(st) and "연속 따라 말하기 중 · 1 / 36" in st["stat"] and st["cur"] == 0 and st["shcur"] == 1 and st["shgap"] == 0, st)
    check("쉐도잉: 진행 문장 화면 안으로 스크롤 (%s)" % label, in_view is True, in_view)
    check("쉐도잉 중 버튼 전환(▶숨김·■중지 표시) (%s)" % label, pg.evaluate("()=>document.getElementById('shadGo').hidden===true&&document.getElementById('shadStop').hidden===false"))
    # 문장 끝으로 이동시켜 따라 말하기 텀 진입
    pg.evaluate("()=>{SEG.aud.currentTime=SEG.end-0.2}")
    st = wait(pg, "()=>SHAD.phase==='gap'?%s:null" % STATE, 4000)
    check("쉐도잉: 따라 말하기 무음 텀 + 카운트다운 (%s)" % label, bool(st) and "따라 말하기… 1 / 36 ·" in st["stat"] and st["shgap"] == 1 and st["shcur"] == 1 and st["on"] is False, st)
    # 텀 배수·속도 선택
    pg.locator('[data-act="shad-gap"][data-g="1.5"]').click()
    pg.locator('[data-act="shad-rate"][data-r="1.2"]').click()
    pg.wait_for_timeout(150)
    cfg = pg.evaluate("()=>({gap:SHAD.gap,rate:SHAD.rate,gapAp:document.querySelector('[data-act=\"shad-gap\"][data-g=\"1.5\"]').getAttribute('aria-pressed'),rateAp:document.querySelector('[data-act=\"shad-rate\"][data-r=\"1.2\"]').getAttribute('aria-pressed')})")
    check("쉐도잉: 텀 1.5×·속도 1.2x 선택 (%s)" % label, cfg["gap"] == 1.5 and cfg["rate"] == 1.2 and cfg["gapAp"] == "true" and cfg["rateAp"] == "true", cfg)
    pg.locator('[data-act="shad-gap"][data-g="1"]').click()
    pg.locator('[data-act="shad-rate"][data-r="1"]').click()
    pg.locator("#shadLoop").click()   # 1문장 반복 켬
    lp = pg.evaluate("()=>({loop:SHAD.loop,ap:document.getElementById('shadLoop').getAttribute('aria-pressed')})")
    check("쉐도잉: 1문장 반복 토글 (%s)" % label, lp["loop"] is True and lp["ap"] == "true", lp)
    # 텀(6.55s) 후 같은 문장 다시 재생
    st = wait(pg, "()=>(SHAD.on&&SHAD.phase==='play'&&SHAD.cur===0&&SEG.kind==='shadow'&&SEG.playing&&SEG.aud.currentTime>SEG.start+0.05)?%s:null" % STATE, 11000)
    check("쉐도잉: 텀 뒤 1문장 반복 재생 (%s)" % label, bool(st) and "연속 따라 말하기 중 · 1 / 36" in st["stat"], st)
    pg.locator("#shadLoop").click()   # 반복 끔
    # 다시 텀 진입 → 스크린샷 (모바일)
    pg.evaluate("()=>{SEG.aud.currentTime=SEG.end-0.2}")
    st = wait(pg, "()=>SHAD.phase==='gap'?%s:null" % STATE, 4000)
    if shots:
        pg.evaluate("()=>{var b=document.getElementById('shadbar');if(b)window.scrollTo(0,Math.max(0,b.getBoundingClientRect().top+window.scrollY-135));}")
        pg.wait_for_timeout(350)
        pg.screenshot(path=os.path.join(DL, "chinese_shadow_4a1.png"))
    # 중지
    pg.locator("#shadStop").click()
    pg.wait_for_timeout(250)
    st = pg.evaluate(STATE)
    check("쉐도잉 ■ 중지 즉시 종료 (%s)" % label, st["shadOn"] is False and st["on"] is False and st["paused"] is True and st["shcur"] == 0 and st["shgap"] == 0 and st["stat"] == "36문장", st)
    check("쉐도잉 중지 후 버튼 복귀 (%s)" % label, pg.evaluate("()=>document.getElementById('shadGo').hidden===false&&document.getElementById('shadStop').hidden===true"))
    nav = pg.evaluate("()=>[].slice.call(document.querySelectorAll('#secnav button')).map(function(b){return b.textContent}).join(',')")
    check("섹션 내비 라벨 유지(문장 ▶ 라벨과 충돌 없음) (%s)" % label, nav == "단어,본문,문법,연습,말하기,문화,복습", nav)

    # ---- 단어별 원음 ----
    pg.evaluate("document.getElementById('sec-vocab').scrollIntoView()")
    pg.wait_for_timeout(200)
    w0 = pg.locator("#sec-vocab .row [data-voc]").first
    word0 = w0.get_attribute("data-t")
    vseg = pg.evaluate("(w)=>hskVocSeg(w)", word0)
    w0.click()
    st = wait(pg, "()=>(SEG.on&&SEG.playing&&SEG.kind==='vocab'&&SEG.aud.currentTime>=SEG.start+0.05)?%s:null" % STATE, 4000)
    shot_pending = shots
    if shots and st:
        pg.screenshot(path=os.path.join(DL, "chinese_vocab_native_4a1.png"))
        shot_pending = False
    check("4상1과 단어 카드 ▶ 듣기: 01-voc.mp3 구간 재생 (%s)" % label, bool(st) and st["src"] == vseg["url"] and "hsk4a/01-voc.mp3" in st["src"] and abs(st["start"] - vseg["start"]) < 0.01 and st["ct"] >= vseg["start"] + 0.02 and st["tts"] == 0 and st["key"] == word0, (word0, vseg, st))
    endv = wait(pg, "()=>(!SEG.on&&SEG.aud&&SEG.aud.paused)?%s:null" % STATE, 4000)
    check("단어 구간 끝에서 정지 + 버튼 복귀 ('▶ 듣기') (%s)" % label, bool(endv) and abs(endv["ct"] - vseg["end"]) < 0.15 and endv["tts"] == 0 and w0.text_content() == "▶ 듣기", endv)
    # 전체 목록 단어 듣기 버튼
    pg.locator("#sec-vocab details summary").click()
    pg.wait_for_timeout(200)
    lb = pg.locator("#sec-vocab table.list [data-voc]").nth(2)
    wl = lb.get_attribute("data-t")
    vlseg = pg.evaluate("(w)=>hskVocSeg(w)", wl)
    lb.click()
    st = wait(pg, "()=>(SEG.on&&SEG.playing&&SEG.kind==='vocab'&&SEG.aud.currentTime>=SEG.start+0.03)?%s:null" % STATE, 4000)
    check("단어 전체 목록 ▶ 버튼도 원음 구간 재생 (%s)" % label, bool(st) and st["src"] == vlseg["url"] and st["key"] == wl, (wl, vlseg, st))
    # 단어 원음 전체 듣기와 mutex
    pg.locator('#sec-vocab [data-act="hsk-play"]').click()
    pg.wait_for_timeout(700)
    st2 = pg.evaluate(STATE)
    hskv = pg.evaluate("()=>({paused:HSKP.aud&&HSKP.aud.paused,idx:HSKP.idx,ct:HSKP.aud&&HSKP.aud.currentTime})")
    check("단어 재생 중 새 단어 원음 전체 듣기 → 단어 정지 (%s)" % label, st2["on"] is False and hskv["paused"] is False and hskv["idx"] == -1, (st2, hskv))
    w0.click()
    st = wait(pg, "()=>(SEG.on&&SEG.playing)?%s:null" % STATE, 4000)
    check("새 단어 원음 전체 듣기 중 단어 ▶ → 전체 듣기 일시정지 (%s)" % label, bool(st) and st["hskPaused"] is True, st)
    pg.evaluate("()=>{try{hskStop();hskPaint();segStop()}catch(e){}}")
    pg.wait_for_timeout(200)

    # ---- 5상 1과 ----
    pg.evaluate("selectBook('5a')")
    wait(pg, "()=>BOOKLOAD['5a']===1", 8000)
    pg.evaluate("gotoChapter('5-1')")
    pg.wait_for_timeout(900)
    wait(pg, "()=>!!TSMEM.sent&&!!TSMEM.vocab", 5000)
    s_btn51 = pg.locator("#sec-text [data-ss]").first
    sid51 = s_btn51.get_attribute("data-ss")
    ti51, si51 = [int(x) for x in sid51.split("-")]
    s51 = pg.evaluate("([t,i])=>hskSentSeg(t,i)", [ti51, si51])
    s_btn51.click()
    st = wait(pg, "()=>(SEG.on&&SEG.playing&&SEG.aud.currentTime>=SEG.start+0.1)?%s:null" % STATE, 6000)
    check("5상 1과 문장 ▶: hsk5a/01-1.mp3 구간 재생 (%s)" % label, bool(st) and "hsk5a/01-1.mp3" in (st["src"] or "") and abs(st["start"] - s51["start"]) < 0.01 and st["key"] == sid51 and st["ct"] < s51["end"], (s51, st))
    s_btn51.click()
    pg.wait_for_timeout(200)
    w51 = pg.evaluate("()=>V[0][0]")
    v51 = pg.evaluate("(w)=>hskVocSeg(w)", w51)
    pg.locator("#sec-vocab .row [data-voc]").first.click()
    st = wait(pg, "()=>(SEG.on&&SEG.playing&&SEG.kind==='vocab')?%s:null" % STATE, 6000)
    check("5상 1과 단어 ▶ 듣기: hsk5a/01-2.mp3 구간 재생 (%s)" % label, bool(st) and "hsk5a/01-2.mp3" in (st["src"] or "") and abs(st["start"] - v51["start"]) < 0.01 and st["key"] == w51, (w51, v51, st))
    pg.evaluate("()=>segStop()")

    # ---- 6하 1과(21과) ----
    pg.evaluate("selectBook('6b')")
    wait(pg, "()=>BOOKLOAD['6b']===1", 8000)
    pg.evaluate("gotoChapter('6b-21')")
    pg.wait_for_timeout(900)
    wait(pg, "()=>!!TSMEM.sent&&!!TSMEM.vocab&&ch&&ch.id==='6b-21'", 5000)
    s_btn61 = pg.locator("#sec-text [data-ss]").first
    sid61 = s_btn61.get_attribute("data-ss")
    ti61, si61 = [int(x) for x in sid61.split("-")]
    s61 = pg.evaluate("([t,i])=>hskSentSeg(t,i)", [ti61, si61])
    s_btn61.click()
    st = wait(pg, "()=>(SEG.on&&SEG.playing&&SEG.aud.currentTime>=SEG.start+0.1)?%s:null" % STATE, 6000)
    check("6하 1과 문장 ▶: hsk6b/21-1.mp3 구간 재생 (%s)" % label, bool(st) and "hsk6b/21-1.mp3" in (st["src"] or "") and abs(st["start"] - s61["start"]) < 0.01 and st["key"] == sid61 and st["ct"] < s61["end"], (s61, st))
    s_btn61.click()
    pg.wait_for_timeout(200)
    w61 = pg.evaluate("()=>V[0][0]")
    v61 = pg.evaluate("(w)=>hskVocSeg(w)", w61)
    pg.locator("#sec-vocab .row [data-voc]").first.click()
    st = wait(pg, "()=>(SEG.on&&SEG.playing&&SEG.kind==='vocab')?%s:null" % STATE, 6000)
    check("6하 1과 단어 ▶ 듣기: hsk6b/21-2.mp3 구간 재생 (%s)" % label, bool(st) and "hsk6b/21-2.mp3" in (st["src"] or "") and abs(st["start"] - v61["start"]) < 0.01 and st["tts"] == 0, (w61, v61, st))
    pg.evaluate("()=>segStop()")

    # ---- 원음 없는 과(5하 30과) TTS 폴백 ----
    pg.evaluate("selectBook('5b')")
    wait(pg, "()=>BOOKLOAD['5b']===1", 8000)
    pg.evaluate("gotoChapter('5-30')")
    pg.wait_for_timeout(900)
    wait(pg, "()=>!!TSMEM.sent&&!!TSMEM.vocab&&ch&&ch.id==='5-30'", 5000)
    pg.evaluate("()=>{window.__tts=[]}")
    pg.locator("#sec-text [data-ss]").first.click()
    pg.wait_for_timeout(300)
    st = pg.evaluate(STATE)
    check("5하 30과(본문 원음 없음) 문장 ▶ → TTS 폴백 (%s)" % label, st["on"] is False and st["tts"] == 1 and len(st["lastTts"]) > 2, st)
    # 5하 30과는 새 단어 원음(30-2.mp3)은 있으니 단어는 원음으로 재생
    w30 = pg.evaluate("()=>{var b=document.querySelector('#sec-vocab .row [data-voc]');if(!b)return null;window.__tts=[];b.click();return b.getAttribute('data-t')}")
    st = wait(pg, "()=>(SEG.on&&SEG.playing&&SEG.kind==='vocab')?%s:null" % STATE, 4000)
    check("5하 30과 단어 ▶ 듣기: 새 단어 원음 30-2.mp3 재생 (%s)" % label, bool(st) and "hsk5b/30-2.mp3" in (st["src"] or "") and st["key"] == w30 and st["tts"] == 0, (w30, st))
    pg.evaluate("()=>segStop()")
    # 5하 30과 쉐도잉은 TTS로도 동작
    pg.locator("#shadGo").click()
    st = wait(pg, "()=>(SHAD.on&&SHAD.phase==='play')?%s:null" % STATE, 5000)
    check("원음 없는 과 쉐도잉 시작(상태 표시) (%s)" % label, bool(st) and "연속 따라 말하기 중 · 1 /" in st["stat"], st)
    pg.locator("#shadStop").click()
    pg.wait_for_timeout(200)

    # ---- 단어 원음 미확보 과(5상 13과) → 단어 TTS 폴백 ----
    pg.evaluate("gotoChapter('5-13')")
    pg.wait_for_timeout(900)
    pg.evaluate("()=>{window.__tts=[]}")
    pgb = pg.evaluate("()=>{var b=document.querySelector('#sec-vocab .row [data-voc]');if(!b)return null;b.click();return b.getAttribute('data-t')}")
    pg.wait_for_timeout(250)
    st = pg.evaluate(STATE)
    check("5상 13과(새 단어 원음 없음) 단어 ▶ 듣기 → TTS 폴백 (%s)" % label, pgb is not None and st["on"] is False and st["tts"] == 1, (pgb, st))

    ov = overflow(pg)
    check("최종 가로 넘침 0 (%s)" % label, ov[0] <= ov[1], ov)
    check("콘솔 에러 0건 (%s)" % label, len(cons) == 0, cons[:3])
    check("페이지 에러 0건 (%s)" % label, len(errs) == 0, errs[:3])
    ctx.close()


def run():
    srv = None
    if MODE == "local":
        ThreadingHTTPServer.allow_reuse_address = True
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=ROOT))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"], headless=True)
        run_label(b, "mobile", {"width": 390, "height": 844}, True)
        run_label(b, "desk", {"width": 1280, "height": 900}, False)
        b.close()
    if srv:
        srv.shutdown()
    fails = [r for r in results if not r[1]]
    print("\nSUMMARY total %d pass %d fail %d" % (len(results), len(results) - len(fails), len(fails)))
    for f in fails:
        print("FAILED:", f[0], "::", str(f[2])[:200])
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(run())
