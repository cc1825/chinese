"""HSK 문장·단어 구간 원음 + 통합 전체 듣기/따라 말하기(텀)/문장 반복(↻) 검증 (로컬/라이브, 모바일 390 + 데스크톱 1280)."""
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
  sndSel:[].slice.call(document.querySelectorAll('#sec-text .snd')).map(function(e){return e.getAttribute('data-sel')}).join(','),
  shcur:document.querySelectorAll('.shcur').length, shgap:document.querySelectorAll('.shgap').length,
  shadOn:SHAD.on, phase:SHAD.phase, cur:SHAD.cur, cont:SHAD.cont, gap:SHAD.gap, shRate:SHAD.rate, stat:(document.getElementById('audStat')||{}).textContent||'',
  btn:(document.querySelector('[data-act="hsk-all"]')||{}).textContent||'',
  sloop:{on:SLOOP.on, key:SLOOP.key, idx:SLOOP.idx, phase:SLOOP.phase, stat:SLOOP.stat},
  lp:[].slice.call(document.querySelectorAll('#sec-text [data-act="sloop"][aria-pressed="true"]')).map(function(b){return b.getAttribute('data-ss')}).join(','),
  hskPaused:(window.HSKP&&HSKP.aud)?HSKP.aud.paused:null, hskIdx:HSKP.idx, hskQ:HSKP.queue,
  hskRate:(HSKP.aud)?HSKP.aud.playbackRate:null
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


def goto_4a1(pg, wait_ts=True):
    url = BASE + "/?v=" + str(int(time.time() * 1000)) if MODE == "live" else BASE + "/index.html?t=" + str(int(time.time()))
    r = pg.goto(url, wait_until="load")
    pg.wait_for_timeout(500)
    pg.evaluate("()=>{try{localStorage.clear()}catch(e){}}")
    pg.reload(wait_until="load")
    pg.wait_for_timeout(500)
    pg.evaluate("gotoChapter('1')")
    pg.wait_for_timeout(900)
    if wait_ts:
        wait(pg, "()=>!!(TSMEM.sent&&TSMEM.vocab)", 8000)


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

    # ---- 통합 카드 구조 ----
    info = pg.evaluate("""()=>{
      var top=document.getElementById('hskTop'), b=document.querySelector('[data-act="hsk-all"]');
      var gs=[].slice.call(document.querySelectorAll('#hskTop [data-act="aud-gap"]')).map(function(x){return x.textContent});
      var rs=[].slice.call(document.querySelectorAll('#hskTop [data-act="aud-rate"]')).map(function(x){return x.textContent});
      var say=document.querySelectorAll('#sec-text [data-act="say"][data-ss]').length;
      var lp=document.querySelectorAll('#sec-text [data-act="sloop"]').length;
      var st=(document.getElementById('audStat')||{}).textContent;
      var press=[].slice.call(document.querySelectorAll('#hskTop [aria-pressed="true"]')).map(function(x){return x.textContent});
      return {lines:document.querySelectorAll('#sec-text .line').length, sbtns:say, lbtns:lp, card:!!top, shadbar:!!document.getElementById('shadbar'),
              btn:b?b.textContent:'', stat:st, gaps:gs.join(','), rates:rs.join(','), press:press.join(','),
              title:(top?top.querySelector('h2').textContent:''), sw:document.documentElement.scrollWidth, iw:innerWidth};
    }""")
    check("4상1과: 상단 교재 원음 듣기 카드 1개 + 기존 #shadbar 제거 (%s)" % label, info["card"] and not info["shadbar"] and info["title"] == "교재 원음 듣기", info)
    check("4상1과: 문장 ▶ 36개 + 문장 ↻ 36개 (%s)" % label, info["sbtns"] == 36 and info["lbtns"] == 36, info)
    check("통합 카드 버튼 '▶ 이 과 전체 듣기' + 상태 '36문장' (%s)" % label, info["btn"] == "▶ 이 과 전체 듣기" and info["stat"] == "36문장", info)
    check("텀 칩 없음·1×·1.5×·2× / 속도 칩 0.85x·1x·1.2x, 기본 없음·1x (%s)" % label, info["gaps"] == "없음,1×,1.5×,2×" and info["rates"] == "0.85x,1x,1.2x" and info["press"] == "없음,1x", info)
    ov = overflow(pg)
    check("4상1과 가로 넘침 0 (%s)" % label, ov[0] <= ov[1], ov)

    # ---- 문장 ▶/↻ 우측 끝 일직선 ----
    align = pg.evaluate("""()=>{
      var sels=[].slice.call(document.querySelectorAll('#sec-text .tlines [data-sel]'));
      var say={}, lp={};
      sels.forEach(function(el){
        var a=el.querySelector('[data-act="say"][data-ss]'), l=el.querySelector('[data-act="sloop"]');
        if(a)say[Math.round(a.getBoundingClientRect().right*10)/10]=1;
        if(l)lp[Math.round(l.getBoundingClientRect().right*10)/10]=1;
      });
      var zs=sels.map(function(el){return Math.round(el.querySelector('.z').getBoundingClientRect().width)});
      return {n:sels.length, say:Object.keys(say), lp:Object.keys(lp), zmin:Math.min.apply(null,zs), zmax:Math.max.apply(null,zs)};
    }""")
    check("문장 ▶·↻ 우측 끝 x좌표 전 줄 일직선 (%s)" % label, align["n"] == 36 and len(align["say"]) == 1 and len(align["lp"]) == 1 and align["say"] == align["lp"], align)

    # ---- 텀 없음: 연속 전체 듣기 + 속도 변경 ----
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(HSKP.aud&&!HSKP.aud.paused&&HSKP.aud.currentTime>0.15)?%s:null" % STATE, 5000)
    check("텀 없음 전체 듣기: 01-1.mp3 연속 재생 시작 (%s)" % label, bool(st) and st["hskQ"] is True and st["hskIdx"] == 0 and st["btn"] == "■ 중지" and st["stat"] == "재생 중 · 1 / 5" and st["hskRate"] == 1 and st["shadOn"] is False and st["sloop"]["on"] is False, st)
    pg.locator('#hskTop [data-act="aud-rate"][data-r="1.2"]').click()
    pg.wait_for_timeout(200)
    st = pg.evaluate(STATE)
    rl = pg.evaluate("()=>({chip:document.querySelector('#hskTop [data-act=\\\"aud-rate\\\"][data-r=\\\"1.2\\\"]').getAttribute('aria-pressed'), strip:[].slice.call(document.querySelectorAll('#sec-text .hskau [data-act=\\\"hsk-rate\\\"]')).map(function(b){return b.textContent}).join(',')})")
    check("속도 1.2x: 연속 재생 playbackRate + 课文 플레이어 속도 동기화 (%s)" % label, st["hskRate"] == 1.2 and st["shRate"] == 1.2 and rl["chip"] == "true" and rl["strip"] == "1.2x,1.2x,1.2x,1.2x,1.2x", (st, rl))
    # 课文 플레이어 속도 버튼에서 바꾸면 상단 칩도 따라감(공유)
    pg.locator('#sec-text .hskau [data-act="hsk-rate"]').first.click()
    pg.wait_for_timeout(200)
    rl2 = pg.evaluate("()=>({rate:SHAD.rate, chip:document.querySelector('#hskTop [data-act=\\\"aud-rate\\\"][data-r=\\\"0.85\\\"]').getAttribute('aria-pressed')})")
    check("课文 속도 버튼 → 상단 속도 칩 0.85x 공유 (%s)" % label, rl2["rate"] == 0.85 and rl2["chip"] == "true", rl2)
    pg.locator('#sec-text .hskau [data-act="hsk-rate"]').first.click()   # 1x로 복귀
    pg.wait_for_timeout(150)
    # ■ 중지
    pg.locator('[data-act="hsk-all"]').click()
    pg.wait_for_timeout(250)
    st = pg.evaluate(STATE)
    check("연속 재생 ■ 중지: 정지 + 버튼·상태 복귀 (%s)" % label, st["hskPaused"] is True and st["hskIdx"] == -1 and st["hskQ"] is False and st["btn"] == "▶ 이 과 전체 듣기" and st["stat"] == "36문장", st)

    # ---- 텀 1×: 따라 말하기(문장 단위 + 무음 텀 + 다음 문장 자동 진행) ----
    pg.locator('#hskTop [data-act="aud-gap"][data-g="1"]').click()
    pg.wait_for_timeout(150)
    pg.locator('#hskTop [data-act="aud-rate"][data-r="1.2"]').click()   # 텀 모드 속도 1.2x
    pg.wait_for_timeout(150)
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(SHAD.on&&SEG.on&&SEG.kind==='shadow'&&SEG.playing&&SEG.aud.currentTime>SEG.start+0.1)?%s:null" % STATE, 6000)
    in_view = pg.evaluate("()=>{var e=document.querySelector('.shcur');if(!e)return false;var r=e.getBoundingClientRect();return r.top>=-2&&r.bottom<=innerHeight+2}")
    check("텀 1× 전체 듣기: 1번 문장 원음 재생 + 상태 '1 / 36 · 재생 중' (%s)" % label, bool(st) and st["shadOn"] and st["cont"] is False and st["cur"] == 0 and st["stat"] == "1 / 36 · 재생 중" and st["btn"] == "■ 중지" and st["shcur"] == 1 and st["shgap"] == 0 and abs(st["rate"] - 1.2) < 0.01, st)
    check("따라 말하기: 진행 문장 화면 안으로 스크롤 (%s)" % label, in_view is True, in_view)
    pg.evaluate("()=>{SEG.aud.currentTime=SEG.end-0.2}")
    st = wait(pg, "()=>SHAD.phase==='gap'?%s:null" % STATE, 4000)
    check("따라 말하기: 무음 텀 + 카운트다운 '따라 말하기… 1 / 36 · k초' (%s)" % label, bool(st) and "따라 말하기… 1 / 36 ·" in st["stat"] and "초" in st["stat"] and st["shgap"] == 1 and st["shcur"] == 1 and st["on"] is False and st["btn"] == "■ 중지", st)
    if shots:
        pg.evaluate("()=>{var e=document.querySelector('.shcur');if(e)window.scrollTo(0,Math.max(0,e.getBoundingClientRect().top+window.scrollY-200));}")
        pg.wait_for_timeout(300)
    nxt = wait(pg, "()=>(SHAD.on&&SHAD.phase==='play'&&SHAD.cur===1&&SEG.kind==='shadow'&&SEG.playing)?%s:null" % STATE, 12000)
    check("텀 뒤 다음 문장(2 / 36)으로 자동 진행 (%s)" % label, bool(nxt) and nxt["cur"] == 1 and nxt["stat"] == "2 / 36 · 재생 중" and nxt["shcur"] == 1, nxt)
    pg.locator('[data-act="hsk-all"]').click()
    pg.wait_for_timeout(250)
    st = pg.evaluate(STATE)
    check("따라 말하기 ■ 중지 즉시 종료 (%s)" % label, st["shadOn"] is False and st["on"] is False and st["paused"] is True and st["shcur"] == 0 and st["shgap"] == 0 and st["btn"] == "▶ 이 과 전체 듣기" and st["stat"] == "36문장", st)

    # ---- 문장별 ↻ 반복 버튼 ----
    pg.locator('#hskTop [data-act="aud-gap"][data-g="0"]').click()
    pg.locator('#hskTop [data-act="aud-rate"][data-r="1"]').click()
    pg.wait_for_timeout(150)
    lp_btn = pg.locator('#sec-text [data-act="sloop"][data-ss="0-2"]')
    lp_btn.click()
    st = wait(pg, "()=>(SLOOP.on&&SEG.on&&SEG.kind==='loop'&&SEG.playing&&SEG.aud.currentTime>SEG.start+0.05)?%s:null" % STATE, 5000)
    first_ct = st["ct"] if st else -1
    check("문장 ↻: 0-2 반복 재생 시작 (kind=loop) (%s)" % label, bool(st) and st["sloop"]["key"] == "0-2" and st["sloop"]["idx"] == 2 and st["src"] and "hsk4a/01-1.mp3" in st["src"] and st["stat"] == "↻ 문장 반복 중 · 3 / 36" and st["btn"] == "■ 중지", st)
    check("문장 ↻ 활성: .snd 1개(0-2) + ↻ 파란 활성(aria-pressed) + ▶ 버튼 유지 (%s)" % label, st and st["snd"] == 1 and st["sndSel"] == "0-2" and st["lp"] == "0-2" and st["tts"] == 0 and pg.locator('#sec-text [data-act="say"][data-ss="0-2"]').text_content() == "▶", st)
    lpc = pg.evaluate("()=>{var b=document.querySelector('#sec-text [data-act=\\\"sloop\\\"][data-ss=\\\"0-2\\\"]');var c=getComputedStyle(b);return {color:c.color,bg:c.backgroundColor}}")
    check("문장 ↻ 활성 버튼 색: 파란 강조색 (%s)" % label, lpc["bg"] not in ("rgba(0, 0, 0, 0)", "rgb(255, 255, 255)") and lpc["color"] != lpc["bg"], lpc)
    if shots:
        pg.evaluate("()=>{var e=document.querySelector('.snd');if(e)window.scrollTo(0,Math.max(0,e.getBoundingClientRect().top+window.scrollY-(innerHeight/2-e.getBoundingClientRect().height/2)));}")
        pg.wait_for_timeout(350)
        pg.screenshot(path=os.path.join(DL, "chinese_sent_loop_4a1.png"))
    # 텀 없음 → ~0.4초 뒤 같은 문장 다시 재생
    pg.evaluate("()=>{SEG.aud.currentTime=SEG.end-0.15}")
    rep = wait(pg, "()=>{var a=SEG.aud;if(SLOOP.on&&SLOOP.phase==='play'&&SEG.kind==='loop'&&SEG.playing&&a.currentTime>=SEG.start&&a.currentTime<SEG.start+1.2)return %s;return null}" % STATE, 4000)
    check("텀 없음 문장 ↻: 짧은 간격(~0.4초) 뒤 같은 문장 반복 재생 (%s)" % label, bool(rep) and rep["sloop"]["key"] == "0-2" and rep["sndSel"] == "0-2" and rep["lp"] == "0-2" and rep["stat"].startswith("↻ 문장 반복 중 · 3 / 36"), rep)
    # 재클릭 정지
    lp_btn.click()
    pg.wait_for_timeout(250)
    st = pg.evaluate(STATE)
    check("문장 ↻ 재클릭 즉시 정지 + 활성 해제 (%s)" % label, st["sloop"]["on"] is False and st["on"] is False and st["paused"] is True and st["snd"] == 0 and st["lp"] == "" and st["btn"] == "▶ 이 과 전체 듣기" and st["stat"] == "36문장" and lp_btn.get_attribute("aria-pressed") == "false", st)
    # 텀 1× 문장 ↻: 문장 길이만큼 따라 말하기 텀 후 반복
    pg.locator('#hskTop [data-act="aud-gap"][data-g="1"]').click()
    pg.wait_for_timeout(100)
    lp_btn.click()
    wait(pg, "()=>(SLOOP.on&&SEG.on&&SEG.kind==='loop'&&SEG.playing)?%s:null" % STATE, 5000)
    pg.evaluate("()=>{SEG.aud.currentTime=SEG.end-0.15}")
    st = wait(pg, "()=>SLOOP.phase==='gap'?%s:null" % STATE, 4000)
    check("텀 1× 문장 ↻: 따라 말하기 텀 + .snd·↻ 활성 유지 (%s)" % label, bool(st) and "따라 말하기… 3 / 36 ·" in st["stat"] and st["snd"] == 1 and st["sndSel"] == "0-2" and st["lp"] == "0-2" and st["on"] is False, st)
    lp_btn.click()
    pg.wait_for_timeout(200)
    st = pg.evaluate(STATE)
    check("텀 중 ↻ 재클릭 정지 (%s)" % label, st["sloop"]["on"] is False and st["snd"] == 0 and st["lp"] == "" and st["stat"] == "36문장", st)

    # ---- 문장 ▶: 실제 본문 원음 구간 재생 (회귀) ----
    seg0 = pg.evaluate("()=>hskSentSeg(0,0)")
    btn = pg.locator("#sec-text [data-act='say'][data-ss='0-0']")
    btn.click()
    st = wait(pg, "()=>{var s=SEG.on&&SEG.playing&&SEG.kind==='sent'&&SEG.aud&&!SEG.aud.paused&&SEG.aud.currentTime>=SEG.start+0.15;return s?%s:null}" % STATE, 5000)
    check("4상1과 문장 ▶: hsk4a/01-1.mp3 구간 재생 (%s)" % label, bool(st) and st["src"] == seg0["url"] and "hsk4a/01-1.mp3" in st["src"] and abs(st["start"] - seg0["start"]) < 0.01 and st["ct"] >= seg0["start"] + 0.1 and st["ct"] < seg0["end"] and st["sloop"]["on"] is False, (seg0, st))
    check("문장 재생 중 강조(.snd) + ▶ 버튼 ■ (%s)" % label, st and st["snd"] == 1 and st["sndSel"] == "0-0" and st["tts"] == 0 and btn.text_content() == "■", st)
    end_st = wait(pg, "()=>{if(SEG.on)return null;var a=SEG.aud;if(!a||a.currentTime<SEG.start)return null;return %s}" % STATE, int((seg0["end"] - seg0["start"]) * 1000) + 6000)
    check("문장 끝에서 정확히 정지 (speechSynthesis 미호출) (%s)" % label, bool(end_st) and end_st["paused"] and abs(end_st["ct"] - seg0["end"]) < 0.25 and end_st["snd"] == 0 and end_st["tts"] == 0 and btn.text_content() == "▶", end_st)
    btn.click()
    wait(pg, "()=>SEG.playing&&SEG.on", 3000)
    btn.click()
    pg.wait_for_timeout(250)
    st = pg.evaluate(STATE)
    check("문장 ▶ 재클릭으로 즉시 정지 (%s)" % label, st["on"] is False and st["paused"] is True and st["snd"] == 0 and btn.text_content() == "▶", st)

    # ---- 문장 아래 인라인 단어 카드 회귀 ----
    pg.evaluate("()=>{document.getElementById('tx').classList.add('show-ko')}")
    wword = pg.evaluate("()=>{var el=document.querySelector('#sec-text .line[data-sel=\"0-0\"] .w');return el?el.textContent:null}")
    pg.locator("#sec-text .line[data-sel='0-0'] .w").first.click()
    pg.wait_for_timeout(200)
    pop = pg.evaluate("""()=>{var line=document.querySelector('#sec-text .line[data-sel="0-0"]');var p=line.parentNode.querySelector('.pop');return {pop:!!p, inLine:!!line.querySelector('.pop'), txt:p?p.textContent.slice(0,40):'', after:!!(line.nextElementSibling&&line.nextElementSibling.classList.contains('pop'))}}""")
    check("문장 속 단어 탭 → 문장 바로 아래 인라인 단어 카드 (%s)" % label, pop["pop"] and wword and wword in pop["txt"], (wword, pop))
    pg.locator("#sec-text .pop [data-act='pop-close']").first.click()
    pg.wait_for_timeout(150)
    pg.evaluate("()=>{document.getElementById('tx').classList.remove('show-ko')}")

    # ---- 전체 듣기 ↔ 문장 ▶ ↔ 문장 ↻ ↔ 따라 말하기 mutex ----
    pg.locator('#hskTop [data-act="aud-gap"][data-g="0"]').click()
    pg.wait_for_timeout(100)
    pg.locator('[data-act="hsk-all"]').click()
    wait(pg, "()=>HSKP.aud&&!HSKP.aud.paused&&HSKP.aud.currentTime>0.1", 5000)
    btn.click()
    st = wait(pg, "()=>(SEG.on&&SEG.playing&&SEG.kind==='sent'&&SEG.aud.currentTime>SEG.start+0.1)?%s:null" % STATE, 4000)
    check("전체 듣기 중 문장 ▶ → 전체 듣기 일시정지 (%s)" % label, bool(st) and st["hskPaused"] is True, st)
    pg.locator('[data-act="hsk-all"]').click()
    pg.wait_for_timeout(700)
    st2 = pg.evaluate(STATE)
    hsk_play = pg.evaluate("()=>HSKP.aud&&!HSKP.aud.paused")
    check("문장 재생 중 전체 듣기 → 문장 정지 (%s)" % label, st2["on"] is False and hsk_play is True, (st2, hsk_play))
    # 전체 듣기 중 ↻ → 전체 듣기 일시정지, ↻ 재생
    lp3 = pg.locator('#sec-text [data-act="sloop"][data-ss="1-0"]')
    lp3.click()
    st = wait(pg, "()=>(SLOOP.on&&SEG.on&&SEG.kind==='loop'&&SEG.playing)?%s:null" % STATE, 4000)
    check("전체 듣기 중 문장 ↻ → 전체 듣기 일시정지 + ↻ 재생 (%s)" % label, bool(st) and st["hskPaused"] is True and st["sloop"]["key"] == "1-0" and st["sndSel"] == "1-0", st)
    # ↻ 중 다른 문장 ▶ → ↻ 정지, ▶ 재생
    pg.locator("#sec-text [data-act='say'][data-ss='0-1']").click()
    st = wait(pg, "()=>(!SLOOP.on&&SEG.on&&SEG.playing&&SEG.kind==='sent'&&SEG.key==='0-1')?%s:null" % STATE, 4000)
    check("문장 ↻ 중 다른 문장 ▶ → ↻ 정지하고 ▶ 재생 (%s)" % label, bool(st) and st["lp"] == "" and st["sndSel"] == "0-1", st)
    # ↻ 중 课文 전체 듣기 → ↻ 정지, 课文 재생
    pg.locator('#sec-text [data-act="sloop"][data-ss="0-3"]').click()
    wait(pg, "()=>SLOOP.on&&SEG.kind==='loop'&&SEG.playing", 4000)
    pg.locator('#sec-text .hskau [data-act="hsk-play"]').first.click()
    st = wait(pg, "()=>(!SLOOP.on&&HSKP.aud&&!HSKP.aud.paused)?%s:null" % STATE, 4000)
    check("문장 ↻ 중 课文 전체 듣기 → ↻ 정지하고 课文 재생 (%s)" % label, bool(st) and st["lp"] == "" and st["snd"] == 0 and st["hskIdx"] == 0, st)
    pg.evaluate("()=>{try{hskStop();hskPaint();segStop()}catch(e){}}")
    pg.wait_for_timeout(200)
    # ↻ 중 텀 1× 전체 듣기: ■ 중지로 ↻ 정지 → 다시 전체 듣기 → 따라 말하기 시작
    wait(pg, "()=>(!SLOOP.on&&!SEG.on)", 2000)
    pg.locator('#sec-text [data-act="sloop"][data-ss="0-3"]').click()
    wait(pg, "()=>SLOOP.on&&SEG.kind==='loop'&&SEG.playing", 4000)
    pg.locator('#hskTop [data-act="aud-gap"][data-g="1"]').click()
    pg.locator('[data-act="hsk-all"]').click()   # ■ 중지 → ↻ 정지
    pg.wait_for_timeout(200)
    st0 = pg.evaluate(STATE)
    check("문장 ↻ 중 ■ 중지 → ↻ 정지 (%s)" % label, st0["sloop"]["on"] is False and st0["lp"] == "" and st0["snd"] == 0 and st0["btn"] == "▶ 이 과 전체 듣기", st0)
    pg.locator('[data-act="hsk-all"]').click()   # 이제 텀 1× 따라 말하기 시작
    st = wait(pg, "()=>(SHAD.on&&SEG.on&&SEG.kind==='shadow'&&SEG.playing)?%s:null" % STATE, 5000)
    check("이어서 텀 1× 전체 듣기 → 따라 말하기 시작 (%s)" % label, bool(st) and st["sloop"]["on"] is False and st["lp"] == "" and st["shcur"] == 1 and st["stat"] == "1 / 36 · 재생 중", st)
    pg.locator('[data-act="hsk-all"]').click()
    pg.wait_for_timeout(250)

    # ---- 설정 localStorage 유지 ----
    pg.locator('#hskTop [data-act="aud-gap"][data-g="1"]').click()
    pg.locator('#hskTop [data-act="aud-rate"][data-r="0.85"]').click()
    pg.wait_for_timeout(150)
    pg.reload(wait_until="load")
    pg.wait_for_timeout(500)
    pg.evaluate("gotoChapter('1')")
    pg.wait_for_timeout(900)
    saved = pg.evaluate("""()=>({gap:SHAD.gap, rate:SHAD.rate, g:document.querySelector('#hskTop [data-act="aud-gap"][data-g="1"]').getAttribute('aria-pressed'),
      r:document.querySelector('#hskTop [data-act="aud-rate"][data-r="0.85"]').getAttribute('aria-pressed'),
      strip:document.querySelector('#sec-text .hskau [data-act="hsk-rate"]').textContent, stat:(document.getElementById('audStat')||{}).textContent})""")
    check("텀·속도 설정 새로고침 후 유지 (%s)" % label, saved["gap"] == 1 and saved["rate"] == 0.85 and saved["g"] == "true" and saved["r"] == "true" and saved["strip"] == "0.85x" and saved["stat"] == "36문장", saved)
    pg.locator('#hskTop [data-act="aud-gap"][data-g="0"]').click()
    pg.locator('#hskTop [data-act="aud-rate"][data-r="1"]').click()
    pg.wait_for_timeout(150)
    wait(pg, "()=>!!(TSMEM.sent&&TSMEM.vocab)", 5000)

    if shots:
        pg.evaluate("()=>{var c=document.getElementById('hskTop');window.scrollTo(0,Math.max(0,c.getBoundingClientRect().top+window.scrollY-118));}")
        pg.wait_for_timeout(350)
        pg.screenshot(path=os.path.join(DL, "chinese_unified_audio_4a1.png"))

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
    if shots and st:
        pg.screenshot(path=os.path.join(DL, "chinese_vocab_native_4a1.png"))
    check("4상1과 단어 카드 ▶ 듣기: 01-voc.mp3 구간 재생 (%s)" % label, bool(st) and st["src"] == vseg["url"] and "hsk4a/01-voc.mp3" in st["src"] and abs(st["start"] - vseg["start"]) < 0.01 and st["ct"] >= vseg["start"] + 0.02 and st["tts"] == 0 and st["key"] == word0, (word0, vseg, st))
    endv = wait(pg, "()=>(!SEG.on&&SEG.aud&&SEG.aud.paused)?%s:null" % STATE, 4000)
    check("단어 구간 끝에서 정지 + 버튼 복귀 ('▶ 듣기') (%s)" % label, bool(endv) and abs(endv["ct"] - vseg["end"]) < 0.15 and endv["tts"] == 0 and w0.text_content() == "▶ 듣기", endv)
    pg.locator("#sec-vocab details summary").first.click()
    pg.wait_for_timeout(200)
    lb = pg.locator("#sec-vocab table.list [data-voc]").nth(2)
    wl = lb.get_attribute("data-t")
    vlseg = pg.evaluate("(w)=>hskVocSeg(w)", wl)
    lb.click()
    st = wait(pg, "()=>(SEG.on&&SEG.playing&&SEG.kind==='vocab'&&SEG.aud.currentTime>=SEG.start+0.03)?%s:null" % STATE, 4000)
    check("단어 전체 목록 ▶ 버튼도 원음 구간 재생 (%s)" % label, bool(st) and st["src"] == vlseg["url"] and st["key"] == wl, (wl, vlseg, st))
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
    s_btn51 = pg.locator("#sec-text [data-act='say'][data-ss]").first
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
    s_btn61 = pg.locator("#sec-text [data-act='say'][data-ss]").first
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
    t30 = pg.evaluate("""()=>({card:!!document.getElementById('hskTop'), meta:(document.querySelector('#hskTop .small.muted')||{}).textContent||'', stat:(document.getElementById('audStat')||{}).textContent||'', na:document.querySelectorAll('#sec-text .hskna').length, lp:document.querySelectorAll('#sec-text [data-act="sloop"]').length, n:hskSentList().length})""")
    check("5하 30과(본문 원음 없음): 통합 카드 유지 + TTS 안내 + 문장 ↻ (%s)" % label, t30["card"] and "TTS" in t30["meta"] and t30["lp"] == t30["n"] and t30["na"] > 0 and t30["stat"] == str(t30["n"]) + "문장", t30)
    pg.evaluate("()=>{window.__tts=[]}")
    pg.locator("#sec-text [data-act='say'][data-ss]").first.click()
    pg.wait_for_timeout(300)
    st = pg.evaluate(STATE)
    check("5하 30과 문장 ▶ → TTS 폴백 (%s)" % label, st["on"] is False and st["tts"] == 1 and len(st["lastTts"]) > 2, st)
    # 텀 없음 + 전체 듣기 → 문장 TTS 연속 재생
    pg.locator('#hskTop [data-act="aud-gap"][data-g="0"]').click()
    pg.wait_for_timeout(100)
    pg.evaluate("()=>{window.__tts=[]}")
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(SHAD.on&&SHAD.cont&&window.__tts.length>0)?%s:null" % STATE, 4000)
    check("5하 30과 텀 없음 전체 듣기 → 문장 TTS 연속 재생(cont) (%s)" % label, bool(st) and st["stat"] == "1 / " + str(t30["n"]) + " · 재생 중" and st["btn"] == "■ 중지" and st["shcur"] == 1 and st["tts"] == 1, st)
    pg.locator('[data-act="hsk-all"]').click()
    pg.wait_for_timeout(200)
    # 텀 1× + 전체 듣기 → TTS 따라 말하기
    pg.locator('#hskTop [data-act="aud-gap"][data-g="1"]').click()
    pg.wait_for_timeout(100)
    pg.evaluate("()=>{window.__tts=[]}")
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(SHAD.on&&!SHAD.cont&&window.__tts.length>0)?%s:null" % STATE, 4000)
    check("5하 30과 텀 1× 전체 듣기 → TTS 따라 말하기 시작 (%s)" % label, bool(st) and st["stat"] == "1 / " + str(t30["n"]) + " · 재생 중" and st["btn"] == "■ 중지", st)
    pg.locator('[data-act="hsk-all"]').click()
    pg.wait_for_timeout(200)
    pg.locator('#hskTop [data-act="aud-gap"][data-g="0"]').click()
    # 문장 ↻ TTS 반복
    pg.evaluate("()=>{window.__tts=[]}")
    lp30 = pg.locator("#sec-text [data-act='sloop']").first
    lp30.click()
    st = wait(pg, "()=>(SLOOP.on&&window.__tts.length>0)?%s:null" % STATE, 4000)
    check("5하 30과 문장 ↻ → TTS 반복 재생 + 활성 표시 (%s)" % label, bool(st) and st["snd"] == 1 and st["lp"] != "" and st["stat"].startswith("↻ 문장 반복 중 · 1 / ") and st["btn"] == "■ 중지", st)
    lp30.click()
    pg.wait_for_timeout(200)
    # 5하 30과는 새 단어 원음(30-2.mp3)은 있으니 단어는 원음으로 재생
    w30 = pg.evaluate("()=>{var b=document.querySelector('#sec-vocab .row [data-voc]');if(!b)return null;window.__tts=[];b.click();return b.getAttribute('data-t')}")
    st = wait(pg, "()=>(SEG.on&&SEG.playing&&SEG.kind==='vocab')?%s:null" % STATE, 4000)
    check("5하 30과 단어 ▶ 듣기: 새 단어 원음 30-2.mp3 재생 (%s)" % label, bool(st) and "hsk5b/30-2.mp3" in (st["src"] or "") and st["key"] == w30 and st["tts"] == 0, (w30, st))
    pg.evaluate("()=>segStop()")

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
        print("FAILED:", f[0], "::", str(f[2])[:300])
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(run())
