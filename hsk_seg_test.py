"""HSK 문장·단어 구간 원음 + 통합 전체 듣기/따라 말하기(텀)/문장 반복(↻) 검증 (로컬/라이브, 모바일 390 + 데스크톱 1280).
새 UI: 한 줄 슬림 [뜻][▶][↻], 상단 컴팩트 통합 카드(일시정지·재개·슬라이더 시크·텀/속도 순환 토글·전체 반복),
단어 탭 새 단어 원음 일시정지/재개 + 슬라이더 시크."""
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
  window.speechSynthesis.pause = function(){};
  window.speechSynthesis.resume = function(){};
} catch(e) {}
"""

STATE = """(()=>{var a=SEG.aud,h=HSKP.aud,sk=document.getElementById('audSeek');return {
  on:SEG.on, playing:SEG.playing, kind:SEG.kind, key:SEG.key, start:SEG.start, end:SEG.end,
  src:a&&a.getAttribute('data-seg-src'), ct:a&&(a.currentTime||0), paused:a&&a.paused, rate:a&&a.playbackRate,
  tts:window.__tts.length, lastTts:window.__tts.slice(-1)[0]||'',
  snd:document.querySelectorAll('#sec-text .snd').length,
  sndSel:[].slice.call(document.querySelectorAll('#sec-text .snd')).map(function(e){return e.getAttribute('data-sel')}).join(','),
  shcur:document.querySelectorAll('.shcur').length, shgap:document.querySelectorAll('.shgap').length,
  shadOn:SHAD.on, shadPaused:SHAD.paused, phase:SHAD.phase, cur:SHAD.cur, cont:SHAD.cont, gap:SHAD.gap, shRate:SHAD.rate,
  stat:(function(){var e=document.getElementById('audStat');return e&&!e.hidden?e.textContent:''})(),
  statHidden:(document.getElementById('audStat')||{}).hidden,
  vsh:{on:VSH.on,cur:VSH.cur,phase:VSH.phase,paused:VSH.paused,stat:VSH.stat,len:VSH.list?VSH.list.length:0},
  vbtn:(document.querySelector('#sec-vocab .hskau [data-act="hsk-play"]')||{}).textContent||'',
  vstat:(function(){var e=document.getElementById('vocStat');return e&&!e.hidden?e.textContent:''})(),
  vstatHidden:(document.getElementById('vocStat')||{}).hidden,
  vgap:(document.querySelector('#sec-vocab .hskau [data-act="hsk-gap"]')||{}).textContent||'',
  btn:(document.querySelector('[data-act="hsk-all"]')||{}).textContent||'',
  sloop:{on:SLOOP.on, key:SLOOP.key, idx:SLOOP.idx, phase:SLOOP.phase, stat:SLOOP.stat},
  lp:[].slice.call(document.querySelectorAll('#sec-text [data-act="sloop"][aria-pressed="true"]')).map(function(b){return b.getAttribute('data-ss')}).join(','),
  hskPaused:h?h.paused:null, hskIdx:HSKP.idx, hskQ:HSKP.queue,
  hskRate:h?h.playbackRate:null, hskCt:h?(h.currentTime||0):0, hskSrc:h&&h.getAttribute('data-src'),
  audTime:(document.getElementById('audTime')||{}).textContent||'',
  audVal:sk?sk.value:'', audMax:sk?sk.max:'',
  gapBtn:(document.querySelector('#hskTop [data-act="aud-gap"]')||{}).textContent||'',
  rateBtn:(document.querySelector('#hskTop [data-act="aud-rate"]')||{}).textContent||'',
  loopP:(document.querySelector('#hskTop [data-act="aud-loop"]')||{}).getAttribute?document.querySelector('#hskTop [data-act="aud-loop"]').getAttribute('aria-pressed'):'',
  rep:SHAD.rep
}})()"""

RESET_JS = "()=>{try{if(window.SHAD&&SHAD.on)shadStop()}catch(e){};try{if(window.SEG&&SEG.on)segStop()}catch(e){};try{if(window.SLOOP&&SLOOP.on)sloopStop()}catch(e){};try{hskStop()}catch(e){};try{hskPaint()}catch(e){}}"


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


def reset_audio(pg):
    pg.evaluate(RESET_JS)
    pg.wait_for_timeout(120)


def ensure_gap(pg, target):
    for _ in range(5):
        if pg.evaluate("()=>SHAD.gap") == target:
            return
        pg.locator('#hskTop [data-act="aud-gap"]').click()
        pg.wait_for_timeout(120)


def ensure_rate(pg, target):
    for _ in range(4):
        if abs(pg.evaluate("()=>SHAD.rate") - target) < 1e-6:
            return
        pg.locator('#hskTop [data-act="aud-rate"]').click()
        pg.wait_for_timeout(120)


def ensure_loop(pg, on):
    cur = pg.evaluate("()=>!!SHAD.rep")
    if cur != bool(on):
        pg.locator('#hskTop [data-act="aud-loop"]').click()
        pg.wait_for_timeout(120)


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
      var gap=document.querySelectorAll('#hskTop [data-act="aud-gap"]');
      var rate=document.querySelectorAll('#hskTop [data-act="aud-rate"]');
      var loop=document.querySelectorAll('#hskTop [data-act="aud-loop"]');
      var say=document.querySelectorAll('#sec-text [data-act="say"][data-ss]').length;
      var lp=document.querySelectorAll('#sec-text [data-act="sloop"]').length;
      var stE=document.getElementById('audStat');
      var st=stE&&!stE.hidden?stE.textContent:'';
      var tm=(document.getElementById('audTime')||{}).textContent||'';
      var sk=document.getElementById('audSeek');
      return {lines:document.querySelectorAll('#sec-text .line').length, sbtns:say, lbtns:lp, card:!!top, shadbar:!!document.getElementById('shadbar'),
              btn:b?b.textContent:'', stat:st, statHid:stE?stE.hidden:null, meta:(document.getElementById('audMeta')||{}).textContent||'', metaHid:(document.getElementById('audMeta')||{}).hidden, gapN:gap.length, gapT:gap[0]?gap[0].textContent:'', rateN:rate.length, rateT:rate[0]?rate[0].textContent:'',
              loopN:loop.length, loopT:loop[0]?loop[0].textContent:'', loopP:loop[0]?loop[0].getAttribute('aria-pressed'):'',
              chipRows:document.querySelectorAll('#hskTop .shadrow').length, ctlBtns:document.querySelectorAll('#hskTop .hskctl .btn').length,
              tm:tm, skMax:sk?sk.max:'', skDisabled:sk?sk.disabled:null,
              title:(top?top.querySelector('h2').textContent:''), sw:document.documentElement.scrollWidth, iw:innerWidth};
    }""")
    check("4상1과: 상단 교재 원음 듣기 카드 1개 + 기존 #shadbar 제거 (%s)" % label, info["card"] and not info["shadbar"] and info["title"] == "교재 원음 듣기", info)
    check("4상1과: 문장 ▶ 36개 + 문장 ↻ 36개 (%s)" % label, info["sbtns"] == 36 and info["lbtns"] == 36, info)
    check("통합 카드: '▶ 이 과 전체 듣기' + 문장 수 캡션 숨김(메타 '5개 · 약 6분') + 시간 '0:00 / 6:12' + 슬라이더 max 3724 (%s)" % label,
          info["btn"] == "▶ 이 과 전체 듣기" and info["stat"] == "" and info["statHid"] is True and info["meta"] == "5개 · 약 6분" and info["metaHid"] is False
          and info["tm"] == "0:00 / 6:12" and info["skMax"] == "3724" and info["skDisabled"] is False, info)
    check("컴팩트 카드: 기존 칩줄 제거 + 토글 3개(텀 없음 / 속도 1x / ↻ 전체 반복 off) (%s)" % label,
          info["chipRows"] == 0 and info["ctlBtns"] == 3 and info["gapN"] == 1 and info["rateN"] == 1 and info["loopN"] == 1
          and info["gapT"] == "텀 없음" and info["rateT"] == "속도 1x" and info["loopT"] == "↻ 전체 반복" and info["loopP"] == "false", info)
    ov = overflow(pg)
    check("4상1과 가로 넘침 0 (%s)" % label, ov[0] <= ov[1], ov)

    # ---- 본문 단어 밑줄 색: 뜻 있는 단어 = 파란 점선, 뜻 없는 단어 = 회색 점선 ----
    wcol = pg.evaluate("""()=>{
      var ws=[].slice.call(document.querySelectorAll('#sec-text .line .w'));
      var k=ws.filter(function(e){return !e.classList.contains('unk')});
      var u=ws.filter(function(e){return e.classList.contains('unk')});
      var kc=k[0]?getComputedStyle(k[0]).borderBottomColor:'';
      var ks=k[0]?getComputedStyle(k[0]).borderBottomStyle:'';
      var tmp=document.createElement('span');tmp.className='w unk';tmp.textContent='龘';
      var host=document.querySelector('#sec-text .line .z');if(host)host.appendChild(tmp);
      var uc=getComputedStyle(tmp).borderBottomColor, us=getComputedStyle(tmp).borderBottomStyle;
      if(tmp.parentNode)tmp.parentNode.removeChild(tmp);
      var gray=ws.filter(function(e){return getComputedStyle(e).borderBottomColor===uc});
      return {n:ws.length,known:k.length,unk:u.length,kc:kc,ks:ks,uc:uc,us:us,grayNow:gray.length};
    }""")
    check("본문 단어 밑줄: 뜻 있는 단어 파란 점선(rgb(37, 99, 235)) · 뜻 없는 단어 회색 점선 (%s)" % label,
          wcol["n"] == 423 and wcol["known"] == wcol["n"] and wcol["unk"] == 0 and wcol["kc"] == "rgb(37, 99, 235)" and wcol["ks"] == "dotted"
          and wcol["uc"] == "rgb(154, 163, 181)" and wcol["us"] == "dashed" and wcol["grayNow"] == 0, wcol)

    # ---- B안 문장 레이아웃: 중국어·병음 전폭 + 문장 아래 좌우 분리 버튼 줄([뜻] 왼쪽 · [▶][↻] 오른쪽) ----
    align = pg.evaluate("""()=>{
      var sels=[].slice.call(document.querySelectorAll('#sec-text .tlines [data-sel]'));
      var say={}, lp={}, peekL={}, sizes={}, sameRow=0, contN=0, contCol=0;
      function rr(el){var r=el.getBoundingClientRect();return {l:r.left,r:r.right,t:r.top,b:r.bottom,w:r.width,h:r.height}}
      var zl={}, aL={};
      sels.forEach(function(el){
        var a=el.querySelector('[data-act="say"][data-ss]'), l=el.querySelector('[data-act="sloop"]'), p=el.querySelector('.lacts [data-act="peek"]');
        var z=el.querySelector('.z'), py=el.querySelector('.py'), acts=el.querySelector('.lacts');
        var ar=rr(a), lr=rr(l), pr=p?rr(p):null, zr=rr(z), pyr=rr(py), acr=rr(acts);
        say[Math.round(ar.r)]=1; lp[Math.round(lr.r)]=1;
        if(pr)peekL[Math.round(pr.l)]=1;
        [ar,lr].concat(pr?[pr]:[]).forEach(function(r){sizes[Math.round(r.w)+'x'+Math.round(r.h)]=1});
        var topMin=Math.min(ar.t,lr.t,pr?pr.t:ar.t), topMax=Math.max(ar.t,lr.t,pr?pr.t:ar.t);
        if(topMax-topMin<=1 && Math.abs(ar.t-lr.t)<=1 && (!pr||Math.abs(pr.t-ar.t)<=1))sameRow++;
        zl[Math.round(zr.l)]=1; aL[Math.round(acr.l)+'-'+Math.round(acr.r)]=1;
        if(el.classList.contains('cont')){
          contN++;
          if(!el.querySelector('.lsp') && !el.querySelector('.sp')) contCol++;
        }
      });
      var zs=sels.map(function(el){return Math.round(el.querySelector('.z').getBoundingClientRect().width)});
      var lr=[].slice.call(document.querySelectorAll('#sec-text .tlines [data-sel] [data-act="sloop"]')).map(function(x){return Math.round(x.getBoundingClientRect().right)});
      var contL=[].slice.call(document.querySelectorAll('#sec-text .tlines .line.cont .z')).map(function(x){return Math.round(x.getBoundingClientRect().left)});
      var nonCont=[].slice.call(document.querySelectorAll('#sec-text .tlines .line:not(.cont)'));
      var spkOk=0;
      nonCont.forEach(function(el){var s=el.querySelector('.lsp .sp'), z=el.querySelector('.z'); if(s && s.getBoundingClientRect().bottom-0.5<=z.getBoundingClientRect().top && Math.round(s.getBoundingClientRect().left)===Math.round(z.getBoundingClientRect().left))spkOk++;});
      var acTopOk=0; sels.forEach(function(el){var ac=el.querySelector('.lacts').getBoundingClientRect(), py=el.querySelector('.py').getBoundingClientRect(); if(ac.top>=py.bottom-0.5)acTopOk++});
      var pk = sels[0]?sels[0].querySelector('.lacts [data-act="peek"]').getBoundingClientRect():null;
      var ar0 = sels[0]?sels[0].querySelector('[data-act="say"]').getBoundingClientRect():null;
      var z0 = sels[0]?sels[0].querySelector('.z').getBoundingClientRect():null;
      var py0 = sels[0]?sels[0].querySelector('.py').getBoundingClientRect():null;
      var zR = z0?Math.round(z0.right):null, pyR = py0?Math.round(py0.right):null;
      return {n:sels.length, say:Object.keys(say), lp:Object.keys(lp), peekL:Object.keys(peekL), sizes:Object.keys(sizes), sameRow:sameRow,
              contN:contN, contCol:contCol, zmin:Math.min.apply(null,zs), zmax:Math.max.apply(null,zs), lpMin:Math.min.apply(null,lr), lpMax:Math.max.apply(null,lr),
              zLs:Object.keys(zl), pyR:pyR, zR:zR, acts:Object.keys(aL), spkOk:spkOk, nonCont:nonCont.length, acTopOk:acTopOk,
              peekLeft: pk?Math.round(pk.left):null, peekRight: pk?Math.round(pk.right):null, sayLeft: ar0?Math.round(ar0.left):null,
              contLeftMin:Math.min.apply(null,contL), contLeftMax:Math.max.apply(null,contL)};
    }""")
    check("문장 [뜻][▶][↻] 같은 크기(30×30)·한 줄 배치 + 우측 끝(↻) 전 줄 일직선 (%s)" % label,
          align["n"] == 36 and align["sizes"] == ["30x30"] and align["sameRow"] == align["n"]
          and len(align["say"]) == 1 and len(align["lp"]) == 1 and len(align["peekL"]) == 1
          and align["contN"] > 0 and align["lpMax"] - align["lpMin"] <= 1, align)
    check("B안 좌우 분리 버튼 줄: [뜻] 왼쪽 끝(중국어 왼쪽선 일치) + [▶][↻] 오른쪽 끝 · 병음 바로 아래 (%s)" % label,
          align["peekLeft"] == int(align["zLs"][0]) and len(align["zLs"]) == 1 and align["peekRight"] < align["sayLeft"]
          and align["lpMax"] == align["zR"] and align["acts"] == ["%d-%d" % (align["peekLeft"], align["zR"])]
          and align["acTopOk"] == align["n"], align)
    check("B안 중국어·병음 전폭(390: 324±8px / 데스크톱: 600px↑), 좌우 끝 일치 (%s)" % label,
          align["zmin"] >= (316 if vp["width"] < 500 else 600) and align["zmin"] == align["zmax"]
          and align["pyR"] == align["zR"], align)
    check("화자 있는 줄만 위에 .sp 표시 + .line.cont는 빈 화자 없이 문장부터 왼쪽 일직선 (%s)" % label,
          align["spkOk"] == align["nonCont"] and align["contCol"] == align["contN"]
          and align["contLeftMin"] == align["contLeftMax"] == int(align["zLs"][0]), align)

    if shots:
        pg.evaluate("()=>{var c=document.getElementById('hskTop');window.scrollTo(0,Math.max(0,c.getBoundingClientRect().top+scrollY-100));}")
        pg.wait_for_timeout(300)
        pg.screenshot(path=os.path.join(DL, "chinese_slim_btns_4a1.png"))

    # ---- 상단 카드 하단 옵션 버튼 오른쪽 정렬 ----
    topalign = pg.evaluate("""()=>{
      var ctl=document.querySelector('#hskTop .hskctl');
      var r=ctl.getBoundingClientRect(), btns=[].slice.call(ctl.querySelectorAll('.btn'));
      var card=document.getElementById('hskTopCard').getBoundingClientRect();
      var bs=btns.map(function(b){var q=b.getBoundingClientRect();return {l:Math.round(q.left),r:Math.round(q.right),t:Math.round(q.top)}});
      var cs=getComputedStyle(ctl);
      return {jc:cs.justifyContent, r:Math.round(r.right), l:Math.round(r.left), bs:bs, cardR:Math.round(card.right), cardL:Math.round(card.left), n:btns.length};
    }""")
    check("상단 교재 원음 듣기 카드: 하단 옵션 버튼 3개 오른쪽 정렬(justify-content:flex-end) + 한 줄 + 오른쪽 끝 일치 (%s)" % label,
          topalign["jc"] == "flex-end" and topalign["n"] == 3
          and abs(topalign["bs"][-1]["r"] - topalign["r"]) <= 1
          and topalign["bs"][0]["t"] == topalign["bs"][1]["t"] == topalign["bs"][2]["t"]
          and topalign["bs"][2]["r"] - topalign["bs"][0]["l"] < topalign["r"] - topalign["l"], topalign)

    # ---- 각 课文 카드: 텀 토글 버튼 + 오른쪽 정렬 한 줄 ----
    strip = pg.evaluate("""()=>{
      var cs=[].slice.call(document.querySelectorAll('#sec-text .hskau[data-hsk-i]'));
      return cs.map(function(c){
        var g=c.querySelector('[data-act="hsk-gap"]'), btns=[].slice.call(c.querySelectorAll('.hskfoot .hskctl2 .btn'));
        var ctl=c.querySelector('.hskfoot .hskctl2'), cr=ctl?ctl.getBoundingClientRect():null;
        return {i:c.getAttribute('data-hsk-i'), gap:g?g.textContent:null, n:btns.length,
                bs:btns.map(function(b){return {t:Math.round(b.getBoundingClientRect().top), r:Math.round(b.getBoundingClientRect().right), l:Math.round(b.getBoundingClientRect().left)}}),
                ctlR:cr?Math.round(cr.right):null};
      });
    }""")
    check("각 课文 카드에 텀 토글(텀 없음) + 속도 + ↻ 반복 3버튼, 오른쪽 정렬 한 줄 (%s)" % label,
          len(strip) == 5 and all(x["gap"] == "텀 없음" and x["n"] == 3 for x in strip)
          and all(len(set(b["t"] for b in x["bs"])) == 1 and abs(x["bs"][-1]["r"] - x["ctlR"]) <= 1 for x in strip), strip)
    gseq = []
    for _ in range(4):
        pg.locator('#sec-text .hskau[data-hsk-i] [data-act="hsk-gap"]').first.click(); pg.wait_for_timeout(120)
        gseq.append(pg.evaluate("()=>({g:SHAD.gap, s:document.querySelector('#sec-text .hskau [data-act=\\\"hsk-gap\\\"]').textContent, t:document.querySelector('#hskTop [data-act=\\\"aud-gap\\\"]').textContent, p:document.querySelector('#sec-text .hskau [data-act=\\\"hsk-gap\\\"]').getAttribute('aria-pressed')})"))
    check("课文 텀 토글 순환: 없음→1×→1.5×→2×→없음 + 상단 텀 버튼 동기화 (%s)" % label,
          [x["g"] for x in gseq] == [1, 1.5, 2, 0] and [x["s"] for x in gseq] == ["텀 1×", "텀 1.5×", "텀 2×", "텀 없음"]
          and [x["t"] for x in gseq] == ["텀 1×", "텀 1.5×", "텀 2×", "텀 없음"]
          and [x["p"] for x in gseq] == ["true", "true", "true", "false"], gseq)

    # ---- 课文 텀 1× + 그 课文 ▶ 전체 듣기 → 그 课文 문장만 따라 말하기 / 텀 없음 → 연속 원음 ----
    pg.locator('#sec-text .hskau[data-hsk-i] [data-act="hsk-gap"]').first.click(); pg.wait_for_timeout(120)  # 0 -> 1
    n_ti0 = pg.evaluate("()=>hskSentListTi(0).length")
    pg.locator('#sec-text .hskau[data-hsk-i="0"] [data-act="hsk-play"]').click()
    st = wait(pg, "()=>(SHAD.on&&SEG.on&&SEG.kind==='shadow'&&SEG.playing&&SEG.aud.currentTime>=SEG.start+0.05)?%s:null" % STATE, 6000)
    sti = pg.evaluate("()=>({ti:SHAD.ti, len:SHAD.list?SHAD.list.length:0, allLen:hskSentList().length, btn:document.querySelector('#sec-text .hskau[data-hsk-i=\\\"0\\\"] [data-act=\\\"hsk-play\\\"]').textContent, ti1btn:document.querySelector('#sec-text .hskau[data-hsk-i=\\\"1\\\"] [data-act=\\\"hsk-play\\\"]').textContent, shcur:document.querySelectorAll('.shcur').length, shsel:(document.querySelector('.shcur')||{getAttribute:function(){return ''}}).getAttribute('data-sel')})")
    check("课文 카드 텀 1× ▶ 전체 듣기: 그 课文 문장만(0-1..) 따라 말하기 시작 (%s)" % label,
          bool(st) and sti["ti"] == 0 and sti["len"] == n_ti0 and sti["len"] < sti["allLen"] and sti["shcur"] == 1 and sti["shsel"].startswith("0-")
          and st["stat"] == "1 / %d · 재생 중" % n_ti0 and sti["btn"] == "⏸ 일시정지" and sti["ti1btn"] == "▶ 전체 듣기"
          and "hsk4a/01-1.mp3" in (st["src"] or ""), (st, sti, n_ti0))
    pg.locator('#sec-text .hskau[data-hsk-i="0"] [data-act="hsk-play"]').click()
    stp = wait(pg, "()=>SHAD.paused?%s:null" % STATE, 3000)
    check("课文 텀 따라 말하기 일시정지: 상단 버튼 '▶ 이 과 전체 듣기' + 상태 '일시정지 · 1 / %d' (%s)" % (n_ti0, label),
          bool(stp) and stp["shadOn"] and stp["btn"] == "▶ 이 과 전체 듣기" and ("일시정지" in stp["stat"])
          and pg.locator('#sec-text .hskau[data-hsk-i="0"] [data-act="hsk-play"]').text_content() == "▶ 전체 듣기", stp)
    pg.locator('#sec-text .hskau[data-hsk-i="0"] [data-act="hsk-play"]').click()
    str_ = wait(pg, "()=>(SHAD.on&&!SHAD.paused&&SEG.on&&SEG.kind==='shadow'&&SEG.playing)?%s:null" % STATE, 5000)
    check("课文 텀 따라 말하기 다시 누르면 이어 재생 (%s)" % label,
          bool(str_) and str_["shadOn"] and str_["stat"].endswith("/ %d · 재생 중" % n_ti0)
          and pg.locator('#sec-text .hskau[data-hsk-i="0"] [data-act="hsk-play"]').text_content() == "⏸ 일시정지", str_)
    reset_audio(pg)
    pg.locator('#sec-text .hskau[data-hsk-i] [data-act="hsk-gap"]').first.click(); pg.wait_for_timeout(120)  # 1 -> 1.5
    pg.locator('#sec-text .hskau[data-hsk-i] [data-act="hsk-gap"]').first.click(); pg.wait_for_timeout(120)  # 1.5 -> 2
    pg.locator('#sec-text .hskau[data-hsk-i] [data-act="hsk-gap"]').first.click(); pg.wait_for_timeout(120)  # 2 -> 0
    pg.locator('#sec-text .hskau[data-hsk-i="0"] [data-act="hsk-play"]').click()
    stc = wait(pg, "()=>(HSKP.aud&&!HSKP.aud.paused&&HSKP.idx===0&&HSKP.aud.currentTime>0.2)?%s:null" % STATE, 5000)
    check("텀 없음 + 课文 ▶ 전체 듣기: 기존 연속 원음 재생(쉘도잉 아님) (%s)" % label,
          bool(stc) and stc["hskQ"] is False and stc["shadOn"] is False and "hsk4a/01-1.mp3" in (stc["hskSrc"] or ""), stc)
    reset_audio(pg); ensure_gap(pg, 0); ensure_rate(pg, 1); ensure_loop(pg, False)

    # ---- 텀 없음: 전체 듣기 → 일시정지 → 이어 재생 + 속도 순환·동기화 ----
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(HSKP.aud&&!HSKP.aud.paused&&HSKP.aud.currentTime>0.15)?%s:null" % STATE, 5000)
    check("텀 없음 전체 듣기: 01-1.mp3 연속 재생 시작 + '⏸ 일시정지' (%s)" % label,
          bool(st) and st["hskQ"] is True and st["hskIdx"] == 0 and "hsk4a/01-1.mp3" in (st["hskSrc"] or "") and st["btn"] == "⏸ 일시정지"
          and st["stat"] == "재생 중 · 1 / 5" and st["hskRate"] == 1 and st["shadOn"] is False and st["sloop"]["on"] is False
          and st["audMax"] == "3724" and st["audTime"].endswith("/ 6:12") and int(st["audVal"]) > 0, st)
    pg.locator('#hskTop [data-act="aud-rate"]').click()  # 1x -> 1.2x
    pg.wait_for_timeout(200)
    st = pg.evaluate(STATE)
    rl = pg.evaluate("()=>({strip:[].slice.call(document.querySelectorAll('#sec-text .hskau [data-act=\\\"hsk-rate\\\"]')).map(function(b){return b.textContent}).join(',')})")
    check("속도 토글 1x→1.2x: 버튼 '속도 1.2x' + 재생 playbackRate + 课文 버튼 동기화 (%s)" % label,
          st["shRate"] == 1.2 and st["hskRate"] == 1.2 and st["rateBtn"] == "속도 1.2x" and rl["strip"] == "속도 1.2x,속도 1.2x,속도 1.2x,속도 1.2x,속도 1.2x", (st, rl))
    pg.locator('#sec-text .hskau [data-act="hsk-rate"]').first.click()  # 1.2x -> 0.85x
    pg.wait_for_timeout(200)
    st = pg.evaluate(STATE)
    check("课文 속도 버튼 → 상단 속도 토글 0.85x 공유 (%s)" % label, st["shRate"] == 0.85 and st["hskRate"] == 0.85 and st["rateBtn"] == "속도 0.85x", st)
    pg.locator('#hskTop [data-act="aud-rate"]').click()  # 0.85x -> 1x
    pg.wait_for_timeout(200)
    st = pg.evaluate(STATE)
    check("속도 토글 0.85x→1x 순환 복귀 (%s)" % label, st["shRate"] == 1 and st["hskRate"] == 1 and st["rateBtn"] == "속도 1x", st)
    # 일시정지
    pg.locator('[data-act="hsk-all"]').click()
    pg.wait_for_timeout(250)
    st = pg.evaluate(STATE)
    pct = st["hskCt"] or 0
    check("일시정지: 버튼 '▶ 이 과 전체 듣기' + 상태 '일시정지' + 트랙·위치 유지 (%s)" % label,
          st["hskPaused"] is True and st["hskQ"] is True and st["hskIdx"] == 0 and st["btn"] == "▶ 이 과 전체 듣기" and st["stat"] == "일시정지", st)
    pg.wait_for_timeout(500)
    st2 = pg.evaluate(STATE)
    check("일시정지 중 재생 위치 고정 (%s)" % label, abs((st2["hskCt"] or 0) - pct) < 0.05, (pct, st2["hskCt"]))
    # 이어서 재생
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(HSKP.aud&&!HSKP.aud.paused&&HSKP.aud.currentTime>%.3f)?%s:null" % (pct + 0.15, STATE), 4000)
    check("다시 누르면 일시정지 지점부터 이어 재생 (%s)" % label,
          bool(st) and st["hskQ"] is True and st["btn"] == "⏸ 일시정지" and st["stat"].startswith("재생 중") and st["hskCt"] > pct + 0.1, (pct, st))

    # ---- 슬라이더 시크 (텀 없음 · 시간 기준 mm:ss / mm:ss) ----
    pg.evaluate("()=>{var sk=document.getElementById('audSeek');sk.value='2000';sk.dispatchEvent(new Event('input',{bubbles:true}));sk.dispatchEvent(new Event('change',{bubbles:true}))}")
    st = wait(pg, "()=>(HSKP.idx===2&&HSKP.aud&&!HSKP.aud.paused&&HSKP.aud.currentTime>44)?%s:null" % STATE, 5000)
    check("시간 슬라이더 시크(200초): 01-3.mp3 해당 시점부터 재생 + 시간 '3:2x / 6:12' (%s)" % label,
          bool(st) and st["hskQ"] is True and "hsk4a/01-3.mp3" in (st["hskSrc"] or "") and abs(st["hskCt"] - 44.1) < 2.0
          and st["stat"] == "재생 중 · 3 / 5" and st["btn"] == "⏸ 일시정지" and (st["audTime"].startswith("3:2") or st["audTime"].startswith("3:20")) and st["audTime"].endswith("/ 6:12"), st)
    if shots:
        pg.evaluate("()=>{var c=document.getElementById('hskTop');window.scrollTo(0,Math.max(0,c.getBoundingClientRect().top+scrollY-100));}")
        pg.wait_for_timeout(250)
        pg.screenshot(path=os.path.join(DL, "chinese_unified_paused_4a1.png"))
    reset_audio(pg)
    # 실제 포인터 드래그 (슬라이더 25% → 75%, 처음 상태에서): 드래그 미리보기 + 놓으면 그 지점부터 재생
    box = pg.locator('#audSeek').bounding_box()
    if box:
        x0 = box["x"] + box["width"] * 0.25; x1 = box["x"] + box["width"] * 0.75; y = box["y"] + box["height"] / 2
        pg.mouse.move(x0, y); pg.mouse.down(); pg.wait_for_timeout(80)
        pg.mouse.move(x1, y, steps=8); pg.wait_for_timeout(100)
        drag = pg.evaluate("()=>({drag:AUDSEEK.drag,tm:document.getElementById('audTime').textContent,val:document.getElementById('audSeek').value})")
        pg.mouse.up()
        st = wait(pg, "()=>(HSKP.idx===3&&HSKP.aud&&!HSKP.aud.paused&&HSKP.aud.currentTime>0.2)?%s:null" % STATE, 6000)
    else:
        drag = {}; st = None
    check("포인터 드래그로 시간 시크: 드래그 미리보기 + 놓으면 그 시점(4번째 트랙)부터 재생 (%s)" % label,
          bool(box) and drag.get("drag") is True and (drag.get("tm") or "").endswith("/ 6:12") and int(drag.get("val") or 0) > 2000
          and bool(st) and "hsk4a/01-4.mp3" in (st["hskSrc"] or "") and st["stat"] == "재생 중 · 4 / 5" and st["btn"] == "⏸ 일시정지"
          and (st["audTime"].startswith("4:") or st["audTime"].startswith("5:")), (box, drag, st))
    reset_audio(pg)

    # ---- ↻ 전체 반복 토글 + 텀 없음 끝→처음 ----
    ensure_gap(pg, 0); ensure_rate(pg, 1); ensure_loop(pg, True)
    st = pg.evaluate(STATE)
    check("↻ 전체 반복 토글 켜짐 (%s)" % label, st["rep"] is True and st["loopP"] == "true", st)
    pg.locator('[data-act="hsk-all"]').click()
    wait(pg, "()=>(HSKP.aud&&!HSKP.aud.paused&&HSKP.aud.currentTime>0.1)?%s:null" % STATE, 5000)
    pg.evaluate("()=>{var sk=document.getElementById('audSeek');sk.value='3715';sk.dispatchEvent(new Event('input',{bubbles:true}));sk.dispatchEvent(new Event('change',{bubbles:true}))}")
    st = wait(pg, "()=>(HSKP.idx===4&&HSKP.aud&&!HSKP.aud.paused)?%s:null" % STATE, 5000)
    check("전체 반복: 마지막 트랙(01-5) 끝 직전으로 시크 (%s)" % label, bool(st) and st["hskIdx"] == 4 and "hsk4a/01-5.mp3" in (st["hskSrc"] or ""), st)
    st = wait(pg, "()=>(HSKP.idx===0&&HSKP.aud&&!HSKP.aud.paused&&HSKP.aud.currentTime>0.1&&HSKP.queue)?%s:null" % STATE, 6000)
    check("전체 반복: 끝나면 처음부터 다시 재생(1/5, 설정 유지) (%s)" % label,
          bool(st) and st["stat"] == "재생 중 · 1 / 5" and st["btn"] == "⏸ 일시정지" and st["rep"] is True, st)
    reset_audio(pg)

    # ---- 텀 토글 순환 + 텀 1×/1.5×/2× ----
    gaps = []
    for _ in range(4):
        pg.locator('#hskTop [data-act="aud-gap"]').click(); pg.wait_for_timeout(120)
        gaps.append(pg.evaluate("()=>({t:document.querySelector('#hskTop [data-act=\"aud-gap\"]').textContent,g:SHAD.gap,tm:(document.getElementById('audTime')||{}).textContent,skMax:(document.getElementById('audSeek')||{}).max})"))
    check("텀 토글 순환: 없음→1×→1.5×→2×→없음 (%s)" % label,
          [x["g"] for x in gaps] == [1, 1.5, 2, 0] and [x["t"] for x in gaps] == ["텀 1×", "텀 1.5×", "텀 2×", "텀 없음"], gaps)
    check("텀 모드 슬라이더: 문장 진행률(0 / 36, max 35) (%s)" % label,
          all(x["tm"] == "0 / 36" and x["skMax"] == "35" for x in gaps[:3]), gaps)
    pg.locator('#hskTop [data-act="aud-gap"]').click(); pg.wait_for_timeout(120)  # 0 -> 1
    st = pg.evaluate(STATE)
    check("텀 1× 선택: 버튼 '텀 1×' + 진행률 '0 / 36' (%s)" % label, st["gap"] == 1 and st["gapBtn"] == "텀 1×" and st["audTime"] == "0 / 36" and st["audMax"] == "35", st)

    # ---- 텀 1×: 따라 말하기 + 일시정지 → 이어 재생 ----
    pg.locator('#hskTop [data-act="aud-rate"]').click()  # 1x -> 1.2x
    pg.wait_for_timeout(150)
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(SHAD.on&&SEG.on&&SEG.kind==='shadow'&&SEG.playing&&SEG.aud.currentTime>SEG.start+0.1)?%s:null" % STATE, 6000)
    in_view = pg.evaluate("()=>{var e=document.querySelector('.shcur');if(!e)return false;var r=e.getBoundingClientRect();return r.top>=-2&&r.bottom<=innerHeight+2}")
    check("텀 1× 전체 듣기: 1번 문장 원음 재생 + 상태 '1 / 36 · 재생 중' + '⏸ 일시정지' (%s)" % label,
          bool(st) and st["shadOn"] and st["shadPaused"] is False and st["cont"] is False and st["cur"] == 0 and st["stat"] == "1 / 36 · 재생 중"
          and st["btn"] == "⏸ 일시정지" and st["shcur"] == 1 and st["shgap"] == 0 and abs(st["rate"] - 1.2) < 0.01
          and st["audTime"] == "1 / 36" and st["audMax"] == "35", st)
    check("따라 말하기: 진행 문장 화면 안으로 스크롤 (%s)" % label, in_view is True, in_view)
    # 일시정지 (문장 재생 중)
    pct1 = st["ct"]
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>SHAD.paused?%s:null" % STATE, 3000)
    check("텀 1× 일시정지: 버튼 '▶ 이 과 전체 듣기' + 상태 '일시정지 · 1 / 36' (%s)" % label,
          bool(st) and st["shadOn"] and st["on"] is False and st["btn"] == "▶ 이 과 전체 듣기" and st["stat"] == "일시정지 · 1 / 36" and st["cur"] == 0, st)
    pause_ct = st["ct"]
    pg.wait_for_timeout(450)
    st2 = pg.evaluate(STATE)
    check("텀 1× 일시정지 중 위치 고정 (%s)" % label, abs((st2["ct"] or 0) - pause_ct) < 0.08 and st2["shadPaused"] is True, (pause_ct, st2["ct"]))
    # 이어 재생
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(SHAD.on&&!SHAD.paused&&SEG.on&&SEG.kind==='shadow'&&SEG.playing&&SEG.aud.currentTime>=SEG.start+0.05)?%s:null" % STATE, 5000)
    check("텀 1× 다시 누르면 일시정지 지점부터 이어 재생 (%s)" % label,
          bool(st) and abs(st["start"] - pause_ct) < 0.4 and st["ct"] > pause_ct + 0.03 and st["stat"] == "1 / 36 · 재생 중" and st["btn"] == "⏸ 일시정지", (pause_ct, st))
    pg.evaluate("()=>{SEG.aud.currentTime=SEG.end-0.2}")
    st = wait(pg, "()=>SHAD.phase==='gap'?%s:null" % STATE, 4000)
    check("따라 말하기: 무음 텀 + 카운트다운 '따라 말하기… 1 / 36 · k초' (%s)" % label,
          bool(st) and "따라 말하기… 1 / 36 ·" in st["stat"] and "초" in st["stat"] and st["shgap"] == 1 and st["shcur"] == 1 and st["on"] is False and st["btn"] == "⏸ 일시정지", st)
    # 무음 텀 중 일시정지 → 이어 재생
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>SHAD.paused?%s:null" % STATE, 2500)
    check("따라 말하기 텀 중 일시정지 (%s)" % label, bool(st) and st["stat"] == "일시정지 · 1 / 36" and st["phase"] == "gap" and st["btn"] == "▶ 이 과 전체 듣기", st)
    pg.wait_for_timeout(1200)
    st_g = pg.evaluate(STATE)
    check("텀 카운트다운 일시정지 중 진행 멈춤 (%s)" % label, st_g["shadPaused"] is True and st_g["cur"] == 0 and st_g["stat"] == "일시정지 · 1 / 36", st_g)
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(SHAD.on&&!SHAD.paused&&SHAD.phase==='gap'&&SHAD.cur===0)?%s:null" % STATE, 2500)
    check("텀 이어 재생: 남은 텀 카운트다운 재개 (%s)" % label,
          bool(st) and st["stat"].startswith("따라 말하기… 1 / 36 ·") and st["btn"] == "⏸ 일시정지" and st["shgap"] == 1, st)
    nxt = wait(pg, "()=>(SHAD.on&&SHAD.phase==='play'&&SHAD.cur===1&&SEG.kind==='shadow'&&SEG.playing)?%s:null" % STATE, 12000)
    check("텀 뒤 다음 문장(2 / 36)으로 자동 진행 (%s)" % label, bool(nxt) and nxt["cur"] == 1 and nxt["stat"] == "2 / 36 · 재생 중" and nxt["shcur"] == 1 and nxt["audTime"] == "2 / 36", nxt)
    # 문장 진행률 슬라이더 점프 (11번째 문장 = index 10)
    pg.evaluate("()=>{var sk=document.getElementById('audSeek');sk.value='10';sk.dispatchEvent(new Event('input',{bubbles:true}));sk.dispatchEvent(new Event('change',{bubbles:true}))}")
    st = wait(pg, "()=>(SHAD.on&&!SHAD.paused&&SHAD.cur===10&&SEG.on&&SEG.kind==='shadow'&&SEG.playing)?%s:null" % STATE, 5000)
    check("문장 진행률 슬라이더 점프(11번째): 그 문장부터 이어 진행 (%s)" % label,
          bool(st) and st["stat"] == "11 / 36 · 재생 중" and st["audTime"] == "11 / 36" and st["audVal"] == "10" and st["shcur"] == 1 and st["btn"] == "⏸ 일시정지", st)
    # 문장 슬라이더 실제 포인터 탭 (가운데 → 15~21번째 문장으로 점프해 이어 진행)
    pg.wait_for_timeout(900)  # 앞선 문장 따라 말하기 smooth scroll이 끝날 때까지 대기 (라이브 지연 대비)
    pg.evaluate("()=>{var c=document.getElementById('hskTop');window.scrollTo(0,Math.max(0,c.getBoundingClientRect().top+scrollY-100))}")
    pg.wait_for_timeout(300)
    pg.evaluate("()=>{var c=document.getElementById('hskTop');window.scrollTo(0,Math.max(0,c.getBoundingClientRect().top+scrollY-100))}")
    pg.wait_for_timeout(250)
    sbox2 = pg.locator('#audSeek').bounding_box()
    if sbox2:
        pg.mouse.click(sbox2["x"] + sbox2["width"] * 0.5, sbox2["y"] + sbox2["height"] / 2)
        st = wait(pg, "()=>(SHAD.on&&!SHAD.paused&&SEG.on&&SEG.kind==='shadow'&&SEG.playing&&SHAD.cur!==10&&SHAD.cur>=14&&SHAD.cur<=21)?%s:null" % STATE, 5000)
    else:
        st = None
    check("문장 진행률 슬라이더 포인터 탭 점프: 그 문장부터 이어 진행 (%s)" % label,
          bool(sbox2) and bool(st) and st["stat"] == str(st["cur"] + 1) + " / 36 · 재생 중" and st["audVal"] == str(st["cur"]) and st["shcur"] == 1, (sbox2, st))
    # 전체 반복: 마지막 문장(36) → 1번 문장으로 되돌아감
    pg.evaluate("()=>{var sk=document.getElementById('audSeek');sk.value='35';sk.dispatchEvent(new Event('input',{bubbles:true}));sk.dispatchEvent(new Event('change',{bubbles:true}))}")
    st = wait(pg, "()=>(SHAD.on&&!SHAD.paused&&SHAD.cur===35&&SEG.on&&SEG.playing)?%s:null" % STATE, 5000)
    check("마지막 문장(36 / 36)으로 점프 (%s)" % label, bool(st) and st["stat"] == "36 / 36 · 재생 중", st)
    pg.evaluate("()=>{SEG.aud.currentTime=SEG.end-0.2}")
    wrapped = wait(pg, "()=>(SHAD.on&&!SHAD.paused&&SHAD.cur===0&&SEG.on&&SEG.kind==='shadow'&&SEG.playing)?%s:null" % STATE, 18000)
    check("따라 말하기 전체 반복: 마지막 문장 뒤 1번 문장부터 다시 (%s)" % label,
          bool(wrapped) and wrapped["stat"] == "1 / 36 · 재생 중" and wrapped["rep"] is True and wrapped["gap"] == 1 and abs(wrapped["rate"] - 1.2) < 0.01, wrapped)
    reset_audio(pg)
    ensure_loop(pg, False); ensure_rate(pg, 1); ensure_gap(pg, 0)

    # ---- 문장별 ↻ 반복 버튼 ----
    lp_btn = pg.locator('#sec-text [data-act="sloop"][data-ss="0-2"]')
    lp_btn.click()
    st = wait(pg, "()=>(SLOOP.on&&SEG.on&&SEG.kind==='loop'&&SEG.playing&&SEG.aud.currentTime>SEG.start+0.05)?%s:null" % STATE, 5000)
    check("문장 ↻: 0-2 반복 재생 시작 (kind=loop) (%s)" % label,
          bool(st) and st["sloop"]["key"] == "0-2" and st["sloop"]["idx"] == 2 and st["src"] and "hsk4a/01-1.mp3" in st["src"]
          and st["stat"] == "↻ 문장 반복 중 · 3 / 36" and st["btn"] == "▶ 이 과 전체 듣기", st)
    check("문장 ↻ 활성: .snd 1개(0-2) + ↻ 파란 활성(aria-pressed) + ▶ 버튼 유지 (%s)" % label,
          st and st["snd"] == 1 and st["sndSel"] == "0-2" and st["lp"] == "0-2" and st["tts"] == 0 and pg.locator('#sec-text [data-act="say"][data-ss="0-2"]').text_content() == "▶", st)
    lpc = pg.evaluate("()=>{var b=document.querySelector('#sec-text [data-act=\\\"sloop\\\"][data-ss=\\\"0-2\\\"]');var c=getComputedStyle(b);return {color:c.color,bg:c.backgroundColor}}")
    check("문장 ↻ 활성 버튼 색: 파란 강조색 (%s)" % label, lpc["bg"] not in ("rgba(0, 0, 0, 0)", "rgb(255, 255, 255)") and lpc["color"] != lpc["bg"], lpc)
    if shots:
        pg.evaluate("()=>{var e=document.querySelector('.snd');if(e)window.scrollTo(0,Math.max(0,e.getBoundingClientRect().top+window.scrollY-(innerHeight/2-e.getBoundingClientRect().height/2)));}")
        pg.wait_for_timeout(350)
        pg.screenshot(path=os.path.join(DL, "chinese_sent_loop_4a1.png"))
    pg.evaluate("()=>{SEG.aud.currentTime=SEG.end-0.15}")
    rep = wait(pg, "()=>{var a=SEG.aud;if(SLOOP.on&&SLOOP.phase==='play'&&SEG.kind==='loop'&&SEG.playing&&a.currentTime>=SEG.start&&a.currentTime<SEG.start+1.2)return %s;return null}" % STATE, 4000)
    check("텀 없음 문장 ↻: 짧은 간격(~0.4초) 뒤 같은 문장 반복 재생 (%s)" % label, bool(rep) and rep["sloop"]["key"] == "0-2" and rep["sndSel"] == "0-2" and rep["lp"] == "0-2" and rep["stat"].startswith("↻ 문장 반복 중 · 3 / 36"), rep)
    lp_btn.click()
    pg.wait_for_timeout(250)
    st = pg.evaluate(STATE)
    check("문장 ↻ 재클릭 즉시 정지 + 활성 해제 (%s)" % label,
          st["sloop"]["on"] is False and st["on"] is False and st["paused"] is True and st["snd"] == 0 and st["lp"] == "" and st["btn"] == "▶ 이 과 전체 듣기" and st["stat"] == "" and st["statHidden"] is True and lp_btn.get_attribute("aria-pressed") == "false", st)
    # 텀 1× 문장 ↻
    pg.locator('#hskTop [data-act="aud-gap"]').click(); pg.wait_for_timeout(120)
    lp_btn.click()
    wait(pg, "()=>(SLOOP.on&&SEG.on&&SEG.kind==='loop'&&SEG.playing)?%s:null" % STATE, 5000)
    pg.evaluate("()=>{SEG.aud.currentTime=SEG.end-0.15}")
    st = wait(pg, "()=>SLOOP.phase==='gap'?%s:null" % STATE, 4000)
    check("텀 1× 문장 ↻: 따라 말하기 텀 + .snd·↻ 활성 유지 (%s)" % label, bool(st) and "따라 말하기… 3 / 36 ·" in st["stat"] and st["snd"] == 1 and st["sndSel"] == "0-2" and st["lp"] == "0-2" and st["on"] is False, st)
    lp_btn.click()
    pg.wait_for_timeout(200)
    st = pg.evaluate(STATE)
    check("텀 중 ↻ 재클릭 정지 (%s)" % label, st["sloop"]["on"] is False and st["snd"] == 0 and st["lp"] == "" and st["stat"] == "", st)
    ensure_gap(pg, 0); ensure_rate(pg, 1); ensure_loop(pg, False); reset_audio(pg)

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
    wword = pg.evaluate("()=>{var el=document.querySelector('#sec-text .line[data-sel=\\\"0-0\\\"] .w');return el?el.textContent:null}")
    pg.locator("#sec-text .line[data-sel='0-0'] .w").first.click()
    pg.wait_for_timeout(200)
    pop = pg.evaluate("""()=>{var line=document.querySelector('#sec-text .line[data-sel="0-0"]');var p=line.parentNode.querySelector('.pop');return {pop:!!p, inLine:!!line.querySelector('.pop'), txt:p?p.textContent.slice(0,40):'', after:!!(line.nextElementSibling&&line.nextElementSibling.classList.contains('pop'))}}""")
    check("문장 속 단어 탭 → 문장 바로 아래 인라인 단어 카드 (%s)" % label, pop["pop"] and wword and wword in pop["txt"], (wword, pop))
    pg.locator("#sec-text .pop [data-act='pop-close']").first.click()
    pg.wait_for_timeout(150)
    pg.evaluate("()=>{document.getElementById('tx').classList.remove('show-ko')}")

    # ---- 전체 듣기 ↔ 문장 ▶ ↔ 문장 ↻ ↔ 따라 말하기 mutex ----
    reset_audio(pg); ensure_gap(pg, 0); ensure_rate(pg, 1)
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(HSKP.aud&&!HSKP.aud.paused&&HSKP.aud.currentTime>0.1)?%s:null" % STATE, 5000)
    whole_ct = st["hskCt"] if st else 0
    btn.click()
    st = wait(pg, "()=>(SEG.on&&SEG.playing&&SEG.kind==='sent'&&SEG.aud.currentTime>SEG.start+0.1)?%s:null" % STATE, 4000)
    check("전체 듣기 중 문장 ▶ → 전체 듣기 일시정지 (%s)" % label, bool(st) and st["hskPaused"] is True, st)
    pg.locator('[data-act="hsk-all"]').click()
    st2 = wait(pg, "()=>(!SEG.on&&HSKP.aud&&!HSKP.aud.paused&&HSKP.aud.currentTime>%.3f)?%s:null" % (whole_ct + 0.05, STATE), 4000)
    check("문장 재생 중 전체 듣기 → 문장 정지 + 일시정지 지점부터 이어서 전체 듣기 (%s)" % label,
          bool(st2) and st2["hskQ"] is True and st2["btn"] == "⏸ 일시정지" and st2["hskCt"] >= whole_ct, (whole_ct, st2))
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
    reset_audio(pg)
    # ↻ 중 텀 1× 전체 듣기 → ↻ 정지하고 따라 말하기 시작
    pg.locator('#sec-text [data-act="sloop"][data-ss="0-3"]').click()
    wait(pg, "()=>SLOOP.on&&SEG.kind==='loop'&&SEG.playing", 4000)
    pg.locator('#hskTop [data-act="aud-gap"]').click(); pg.wait_for_timeout(120)  # gap 1 (stops nothing for sloop)
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(SHAD.on&&!SHAD.paused&&SEG.on&&SEG.kind==='shadow'&&SEG.playing)?%s:null" % STATE, 5000)
    check("문장 ↻ 중 전체 듣기 → ↻ 정지하고 텀 1× 따라 말하기 시작 (%s)" % label,
          bool(st) and st["sloop"]["on"] is False and st["lp"] == "" and st["snd"] == 0 and st["shcur"] == 1 and st["stat"] == "1 / 36 · 재생 중" and st["btn"] == "⏸ 일시정지", st)
    reset_audio(pg); ensure_gap(pg, 0); ensure_rate(pg, 1); ensure_loop(pg, False)

    # ---- 설정 localStorage 유지 ----
    pg.locator('#hskTop [data-act="aud-gap"]').click(); pg.wait_for_timeout(100)  # 0 -> 1
    pg.locator('#hskTop [data-act="aud-rate"]').click(); pg.wait_for_timeout(80)  # 1 -> 1.2
    pg.locator('#hskTop [data-act="aud-rate"]').click(); pg.wait_for_timeout(100) # 1.2 -> 0.85
    pg.locator('#hskTop [data-act="aud-loop"]').click(); pg.wait_for_timeout(100) # rep on
    pg.reload(wait_until="load")
    pg.wait_for_timeout(500)
    pg.evaluate("gotoChapter('1')")
    pg.wait_for_timeout(900)
    saved = pg.evaluate("()=>({gap:SHAD.gap, rate:SHAD.rate, rep:SHAD.rep, gapT:document.querySelector('#hskTop [data-act=\"aud-gap\"]').textContent, rateT:document.querySelector('#hskTop [data-act=\"aud-rate\"]').textContent, loopP:document.querySelector('#hskTop [data-act=\"aud-loop\"]').getAttribute('aria-pressed'), strip:document.querySelector('#sec-text .hskau [data-act=\"hsk-rate\"]').textContent, stat:(function(){var e=document.getElementById('audStat');return e&&!e.hidden?e.textContent:''})(), statHid:(document.getElementById('audStat')||{}).hidden, tm:(document.getElementById('audTime')||{}).textContent, skMax:(document.getElementById('audSeek')||{}).max})")
    check("텀·속도·전체 반복 설정 새로고침 후 유지 (%s)" % label,
          saved["gap"] == 1 and saved["rate"] == 0.85 and saved["rep"] is True and saved["gapT"] == "텀 1×" and saved["rateT"] == "속도 0.85x"
          and saved["loopP"] == "true" and saved["strip"] == "속도 0.85x" and saved["stat"] == "" and saved["statHid"] is True and saved["tm"] == "0 / 36" and saved["skMax"] == "35", saved)
    pg.locator('#hskTop [data-act="aud-loop"]').click(); pg.wait_for_timeout(100)  # rep off
    ensure_gap(pg, 0); ensure_rate(pg, 1)
    wait(pg, "()=>!!(TSMEM.sent&&TSMEM.vocab)", 5000)

    nav = pg.evaluate("()=>[].slice.call(document.querySelectorAll('#secnav button')).map(function(b){return b.textContent}).join(',')")
    check("섹션 내비 라벨 유지(문장 ▶ 라벨과 충돌 없음) (%s)" % label, nav == "단어,본문,문법,연습,말하기,문화,복습", nav)

    # ---- 단어별 원음 + 새 단어 원음 일시정지/재개 + 슬라이더 시크 ----
    pg.evaluate("document.getElementById('sec-vocab').scrollIntoView()")
    pg.wait_for_timeout(250)
    vinfo = pg.evaluate("()=>({btn:document.querySelector('#sec-vocab [data-act=\"hsk-play\"]').textContent, dur:document.querySelector('#sec-vocab [data-hsk-dur]').textContent, skMax:document.querySelector('#sec-vocab .hsk-seek').max, skDis:document.querySelector('#sec-vocab .hsk-seek').disabled, cap:(document.querySelector('#sec-vocab [data-hsk-cap]')||{}).textContent||'', capHid:(document.querySelector('#sec-vocab [data-hsk-cap]')||{}).hidden})")
    check("단어 탭 '새 단어 원음' 초기 상태: ▶ 전체 듣기, 1:39, 슬라이더 활성(max 985) + 캡션 숨김 (%s)" % label,
          vinfo["btn"] == "▶ 전체 듣기" and vinfo["dur"] == "1:39" and vinfo["skMax"] == "985" and vinfo["skDis"] is False and vinfo["cap"] == "" and vinfo["capHid"] is True, vinfo)
    w0 = pg.locator("#sec-vocab .row [data-voc]").first
    word0 = w0.get_attribute("data-t")
    vseg = pg.evaluate("(w)=>hskVocSeg(w)", word0)
    padinfo = pg.evaluate("""()=>{
      var m=TSMEM.vocab['4a']['1'][1];
      var its=Object.keys(m).map(function(k){return {w:k,start:m[k][0],end:m[k][1]}}).filter(function(x){return x.end>x.start}).sort(function(a,b){return a.start-b.start});
      var a=its[0], b=its[1], sa=hskVocSeg(a.w), sb=hskVocSeg(b.w);
      var l0=hskVocList().filter(function(x){return x.w===a.w})[0]||{};
      return {wa:a.w, wb:b.w, rawA:a.start, rawAe:a.end, sa:sa.start, sae:sa.end, rawB:b.start, sb:sb.start, l0s:l0.start, l0e:l0.end};
    }""")
    check("단어 구간 앞뒤 여유 패딩: 法律 start -0.15·end +0.12, 다음 단어 start -0.15(+이전 끝+0.02 침범 없음), VSH 목록도 동일 (%s)" % label,
          abs(padinfo["sa"] - (padinfo["rawA"] - 0.15)) < 0.011 and abs(padinfo["sae"] - (padinfo["rawAe"] + 0.12)) < 0.011
          and abs(padinfo["sb"] - (padinfo["rawB"] - 0.15)) < 0.011 and padinfo["sb"] >= padinfo["rawAe"] + 0.02 - 1e-6
          and abs(padinfo["l0s"] - padinfo["sa"]) < 0.001 and abs(padinfo["l0e"] - padinfo["sae"]) < 0.001, padinfo)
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
    pg.evaluate("()=>segStop()")
    pg.wait_for_timeout(150)
    # 새 단어 원음: 재생 → 일시정지 → 이어 재생
    vbtn = pg.locator('#sec-vocab [data-act="hsk-play"]').first
    vsk = pg.locator('#sec-vocab .hsk-seek').first
    vbtn.click()
    st = wait(pg, "()=>(HSKP.aud&&!HSKP.aud.paused&&HSKP.idx===-1&&HSKP.aud.currentTime>0.25)?%s:null" % STATE, 5000)
    vbtn_txt = pg.locator('#sec-vocab [data-act="hsk-play"]').text_content()
    vsk_val = int(pg.locator('#sec-vocab .hsk-seek').first.input_value())
    check("새 단어 원음 재생: 01-voc.mp3 + '⏸ 일시정지' + 슬라이더 이동 (%s)" % label,
          bool(st) and "hsk4a/01-voc.mp3" in (st["hskSrc"] or "") and vbtn_txt == "⏸ 일시정지" and vsk_val > 0, (st, vbtn_txt, vsk_val))
    vinfo2 = pg.evaluate("()=>({btn:document.querySelector('#sec-vocab [data-act=\"hsk-play\"]').textContent, dis:document.querySelector('#sec-vocab .hsk-seek').disabled})")
    check("새 단어 원음 버튼·슬라이더 활성 (%s)" % label, vinfo2["btn"] == "⏸ 일시정지" and vinfo2["dis"] is False, vinfo2)
    vbtn.click()
    pg.wait_for_timeout(250)
    vp_state = pg.evaluate("()=>({paused:HSKP.aud.paused,btn:document.querySelector('#sec-vocab [data-act=\"hsk-play\"]').textContent,ct:HSKP.aud.currentTime})")
    vct = vp_state["ct"]
    check("새 단어 원음 일시정지: 버튼 '▶ 전체 듣기' (%s)" % label, vp_state["paused"] is True and vp_state["btn"] == "▶ 전체 듣기", vp_state)
    pg.wait_for_timeout(450)
    vp2 = pg.evaluate("()=>({paused:HSKP.aud.paused,ct:HSKP.aud.currentTime})")
    check("새 단어 원음 일시정지 위치 고정 (%s)" % label, vp2["paused"] is True and abs(vp2["ct"] - vct) < 0.05, (vct, vp2))
    vbtn.click()
    st = wait(pg, "()=>(HSKP.aud&&!HSKP.aud.paused&&HSKP.idx===-1&&HSKP.aud.currentTime>%.3f)?%s:null" % (vct + 0.12, STATE), 4000)
    vbtn_txt = pg.locator('#sec-vocab [data-act="hsk-play"]').text_content()
    check("새 단어 원음 다시 누르면 일시정지 지점부터 이어 재생 (%s)" % label,
          bool(st) and vbtn_txt == "⏸ 일시정지" and st["hskIdx"] == -1 and st["hskCt"] > vct + 0.1, (vct, st, vbtn_txt))
    # 슬라이더 시크 (프로그램): 50초
    pg.evaluate("()=>{var sk=document.querySelector('#sec-vocab .hsk-seek');sk.value='500';sk.dispatchEvent(new Event('input',{bubbles:true}));sk.dispatchEvent(new Event('change',{bubbles:true}))}")
    st = wait(pg, "()=>(HSKP.aud&&!HSKP.aud.paused&&HSKP.idx===-1&&HSKP.aud.currentTime>49.7&&HSKP.aud.currentTime<52)?%s:null" % STATE, 4000)
    vbtn_txt = pg.locator('#sec-vocab [data-act="hsk-play"]').text_content()
    check("새 단어 원음 슬라이더 시크(50초): 해당 지점부터 재생 (%s)" % label,
          bool(st) and vbtn_txt == "⏸ 일시정지" and 49.7 < st["hskCt"] < 52.2, (st, vbtn_txt))
    # 슬라이더 실제 포인터 탭 (약 20% → 18~22초)
    vbox = vsk.bounding_box()
    if vbox:
        pg.mouse.click(vbox["x"] + vbox["width"] * 0.2, vbox["y"] + vbox["height"] / 2)
        st = wait(pg, "()=>(HSKP.aud&&!HSKP.aud.paused&&HSKP.idx===-1&&HSKP.aud.currentTime>15&&HSKP.aud.currentTime<27)?%s:null" % STATE, 4000)
    else:
        st = None
    vbtn_txt = pg.locator('#sec-vocab [data-act="hsk-play"]').text_content() if vbox else ''
    check("새 단어 원음 슬라이더 포인터 탭 시크(약 20%% 지점) (%s)" % label,
          bool(vbox) and bool(st) and st["hskIdx"] == -1 and vbtn_txt == "⏸ 일시정지" and 15 < st["hskCt"] < 27, (vbox, st, vbtn_txt))
    if shots:
        pg.evaluate("()=>{var c=document.querySelector('#sec-vocab .hskau');if(c)window.scrollTo(0,Math.max(0,c.getBoundingClientRect().top+scrollY-190));}")
        pg.wait_for_timeout(250)
        pg.screenshot(path=os.path.join(DL, "chinese_vocab_pause_slider_4a1.png"))
    # 단어 원음 mutex (단어 ▶ ↔ 새 단어 원음 전체)
    pg.evaluate("()=>hskStop()")
    pg.wait_for_timeout(150)
    w0.click()
    wait(pg, "()=>(SEG.on&&SEG.playing&&SEG.kind==='vocab')?%s:null" % STATE, 4000)
    pg.locator('#sec-vocab [data-act="hsk-play"]').click()
    pg.wait_for_timeout(700)
    st = pg.evaluate(STATE)
    hskv = pg.evaluate("()=>({paused:HSKP.aud&&HSKP.aud.paused,idx:HSKP.idx,ct:HSKP.aud&&HSKP.aud.currentTime})")
    check("단어 재생 중 새 단어 원음 전체 듣기 → 단어 정지 (%s)" % label, st["on"] is False and hskv["paused"] is False and hskv["idx"] == -1, (st, hskv))
    w0.click()
    st = wait(pg, "()=>(SEG.on&&SEG.playing)?%s:null" % STATE, 4000)
    check("새 단어 원음 전체 듣기 중 단어 ▶ → 전체 듣기 일시정지 (%s)" % label, bool(st) and st["hskPaused"] is True, st)
    pg.evaluate("()=>{try{hskStop();hskPaint();segStop()}catch(e){}}")
    pg.wait_for_timeout(200)

    # ---- 안내 캡션 줄 제거 (본문 课文 카드) ----
    capinfo = pg.evaluate("""()=>{
      var sec=document.getElementById('sec-text');
      var caps=[].slice.call(sec.querySelectorAll('[data-hsk-cap]'));
      var vis=caps.filter(function(e){return !e.hidden&&e.textContent.trim()});
      return {n:caps.length, vis:vis.length, old:sec.textContent.indexOf('교재 원어민 녹음'), dam:sec.textContent.indexOf('HSK 标准教程')};
    }""")
    check("본문 课文 카드 캡션 줄('교재 원어민 녹음 · HSK 标准教程') 제거 (%s)" % label,
          capinfo["n"] == 5 and capinfo["vis"] == 0 and capinfo["old"] == -1 and capinfo["dam"] == -1, capinfo)

    # ---- 단어 탭 새 단어 원음 카드: 캡션·서브 안내 줄 제거 + 텀·속도·반복 3버튼 오른쪽 정렬 ----
    vcard = pg.evaluate("""()=>{
      var c=document.querySelector('#sec-vocab .hskau[data-hsk-i="-1"]');
      var btns=[].slice.call(c.querySelectorAll('.hskfoot .hskctl2 .btn'));
      var ctl=c.querySelector('.hskfoot .hskctl2'), cr=ctl.getBoundingClientRect();
      var cap=c.querySelector('[data-hsk-cap]');
      var sec=document.getElementById('sec-vocab');
      return {n:btns.length, labels:btns.map(function(b){return b.textContent}),
              ts:btns.map(function(b){return Math.round(b.getBoundingClientRect().top)}),
              lastR:Math.round(btns[btns.length-1].getBoundingClientRect().right), ctlR:Math.round(cr.right),
              cap:cap?cap.textContent:'', capHid:cap?cap.hidden:null,
              oldSub:sec.textContent.indexOf('교재 生词 낭독'), oldCap:sec.textContent.indexOf('새 단어 원어민 녹음'),
              sw:document.documentElement.scrollWidth, iw:innerWidth};
    }""")
    check("단어 탭 새 단어 원음: 캡션·서브 안내 줄 제거 + 텀·속도·반복 3버튼 오른쪽 정렬 한 줄 (%s)" % label,
          vcard["n"] == 3 and vcard["labels"] == ["텀 없음", "속도 1x", "↻ 반복"] and len(set(vcard["ts"])) == 1
          and abs(vcard["lastR"] - vcard["ctlR"]) <= 1 and vcard["cap"] == "" and vcard["capHid"] is True
          and vcard["oldSub"] == -1 and vcard["oldCap"] == -1 and vcard["sw"] <= vcard["iw"], vcard)

    # ---- 새 단어 원음 텀 토글 순환 (+ 상단 버튼 동기화) ----
    vseq = []
    for _ in range(4):
        pg.locator('#sec-vocab .hskau [data-act="hsk-gap"]').click(); pg.wait_for_timeout(120)
        vseq.append(pg.evaluate("()=>({g:SHAD.gap, s:document.querySelector('#sec-vocab .hskau [data-act=\\\"hsk-gap\\\"]').textContent, t:document.querySelector('#hskTop [data-act=\\\"aud-gap\\\"]').textContent, p:document.querySelector('#sec-vocab .hskau [data-act=\\\"hsk-gap\\\"]').getAttribute('aria-pressed')})"))
    check("새 단어 원음 텀 토글 순환: 없음→1×→1.5×→2×→없음 + 상단 텀 버튼 동기화 (%s)" % label,
          [x["g"] for x in vseq] == [1, 1.5, 2, 0] and [x["s"] for x in vseq] == ["텀 1×", "텀 1.5×", "텀 2×", "텀 없음"]
          and [x["t"] for x in vseq] == ["텀 1×", "텀 1.5×", "텀 2×", "텀 없음"]
          and [x["p"] for x in vseq] == ["true", "true", "true", "false"], vseq)

    # ---- 텀 1× + 새 단어 원음 ▶: 단어 타임스탬프 순으로 따라 말하기 ----
    pg.locator('#sec-vocab .hskau [data-act="hsk-gap"]').click(); pg.wait_for_timeout(120)  # 0 -> 1
    vlist0 = pg.evaluate("()=>({len:hskVocList().length,first:hskVocList()[0],second:hskVocList()[1],last:hskVocList()[hskVocList().length-1]})")
    pg.locator('#sec-vocab .hskau [data-act="hsk-play"]').click()
    st = wait(pg, "()=>(VSH.on&&VSH.cur===0&&SEG.on&&SEG.kind==='vshadow'&&SEG.playing&&SEG.aud.currentTime>=SEG.start+0.08)?%s:null" % STATE, 6000)
    check("새 단어 원음 텀 1× 재생: 첫 단어(法律) 구간부터 따라 말하기 시작 (%s)" % label,
          bool(st) and st["vsh"]["on"] and st["vsh"]["len"] == 32 == vlist0["len"] and st["vsh"]["cur"] == 0
          and st["kind"] == "vshadow" and "hsk4a/01-voc.mp3" in (st["src"] or "")
          and abs(st["start"] - vlist0["first"]["start"]) < 0.01 and abs(st["end"] - vlist0["first"]["end"]) < 0.01
          and st["vsh"]["stat"] == "1 / 32 · 재생 중" and st["vstat"] == "1 / 32 · 재생 중" and st["vstatHidden"] is False
          and st["vbtn"] == "⏸ 일시정지" and st["vgap"] == "텀 1×", (st, vlist0))
    # 일시정지 → 위치 고정 → 이어 재생
    pg.locator('#sec-vocab .hskau [data-act="hsk-play"]').click()
    st = wait(pg, "()=>(VSH.on&&VSH.paused)?%s:null" % STATE, 3000)
    check("새 단어 원음 따라 말하기 일시정지: 버튼 '▶ 전체 듣기' + 상태 '일시정지 · 1 / 32' (%s)" % label,
          bool(st) and st["on"] is False and st["vbtn"] == "▶ 전체 듣기" and st["vsh"]["stat"] == "일시정지 · 1 / 32"
          and st["vstat"] == "일시정지 · 1 / 32" and st["vstatHidden"] is False, st)
    pct = pg.evaluate("()=>({t:vshCurTime()})")
    pg.wait_for_timeout(450)
    pct2 = pg.evaluate("()=>({t:vshCurTime(),paused:VSH.paused,cur:VSH.cur,seg:SEG.on})")
    check("새 단어 원음 일시정지 중 위치 고정 (%s)" % label,
          pct2["paused"] is True and pct2["cur"] == 0 and pct2["seg"] is False and abs(pct2["t"] - pct["t"]) < 0.01, (pct, pct2))
    pg.locator('#sec-vocab .hskau [data-act="hsk-play"]').click()
    st = wait(pg, "()=>(VSH.on&&!VSH.paused&&SEG.on&&SEG.kind==='vshadow'&&SEG.playing&&SEG.aud.currentTime>=%.3f)?%s:null" % (pct["t"] + 0.05, STATE), 4000)
    check("새 단어 원음 다시 누르면 일시정지 지점부터 이어 재생 (%s)" % label,
          bool(st) and abs(st["start"] - pct["t"]) < 0.35 and st["ct"] > pct["t"] + 0.03 and st["vsh"]["cur"] == 0
          and st["vsh"]["stat"] == "1 / 32 · 재생 중" and st["vbtn"] == "⏸ 일시정지", (pct, st))
    # 단어 끝 → 무음 텀 + 카운트다운 → 다음 단어
    pg.evaluate("()=>{SEG.aud.currentTime=SEG.end-0.15}")
    st = wait(pg, "()=>(VSH.phase==='gap')?%s:null" % STATE, 4000)
    check("새 단어 원음 따라 말하기: 단어 뒤 무음 텀 + '따라 말하기… 1 / 32 · k초' (%s)" % label,
          bool(st) and st["vsh"]["phase"] == "gap" and st["vsh"]["stat"].startswith("따라 말하기… 1 / 32 ·") and "초" in st["vsh"]["stat"]
          and st["vstat"] == st["vsh"]["stat"] and st["vbtn"] == "⏸ 일시정지" and st["on"] is False, st)
    nxt = wait(pg, "()=>(VSH.on&&VSH.cur===1&&VSH.phase==='play'&&SEG.on&&SEG.kind==='vshadow'&&SEG.playing&&SEG.aud.currentTime>=%.3f)?%s:null" % (vlist0["second"]["start"] - 0.02, STATE), 6000)
    check("텀 뒤 다음 단어(2 / 32)로 자동 진행 (%s)" % label,
          bool(nxt) and nxt["vsh"]["cur"] == 1 and nxt["vsh"]["stat"] == "2 / 32 · 재생 중" and nxt["vstat"] == "2 / 32 · 재생 중"
          and abs(nxt["start"] - vlist0["second"]["start"]) < 0.01, nxt)
    # 텀 중 일시정지 → 이어 재생
    pg.evaluate("()=>{SEG.aud.currentTime=SEG.end-0.12}")
    wait(pg, "()=>VSH.phase==='gap'?1:null", 4000)
    pg.locator('#sec-vocab .hskau [data-act="hsk-play"]').click()
    st = wait(pg, "()=>(VSH.paused&&VSH.phase==='gap')?%s:null" % STATE, 2500)
    check("새 단어 원음 텀 중 일시정지 (%s)" % label,
          bool(st) and st["vsh"]["stat"] == "일시정지 · 2 / 32" and st["vbtn"] == "▶ 전체 듣기" and st["vstat"] == "일시정지 · 2 / 32", st)
    pg.wait_for_timeout(1200)
    stg = pg.evaluate(STATE)
    check("새 단어 원음 텀 카운트다운 일시정지 중 진행 멈춤 (%s)" % label,
          stg["vsh"]["paused"] is True and stg["vsh"]["cur"] == 1 and stg["vsh"]["stat"] == "일시정지 · 2 / 32", stg)
    pg.locator('#sec-vocab .hskau [data-act="hsk-play"]').click()
    st = wait(pg, "()=>(VSH.on&&!VSH.paused&&VSH.phase==='gap'&&VSH.cur===1)?%s:null" % STATE, 2500)
    check("새 단어 원음 텀 이어 재생: 남은 텀 카운트다운 재개 (%s)" % label,
          bool(st) and st["vsh"]["stat"].startswith("따라 말하기… 2 / 32 ·") and st["vbtn"] == "⏸ 일시정지", st)
    w3 = wait(pg, "()=>(VSH.on&&VSH.phase==='play'&&VSH.cur===2&&SEG.on&&SEG.kind==='vshadow'&&SEG.playing)?%s:null" % STATE, 5000)
    check("새 단어 원음 텀 뒤 다음 단어(3 / 32)로 진행 (%s)" % label,
          bool(w3) and w3["vsh"]["cur"] == 2 and w3["vsh"]["stat"] == "3 / 32 · 재생 중", w3)
    # 속도 토글 (vshadow 에도 즉시 반영)
    pg.locator('#sec-vocab .hskau [data-act="hsk-rate"]').click(); pg.wait_for_timeout(200)
    st = pg.evaluate(STATE)
    check("새 단어 원음 따라 말하기 중 속도 1x→1.2x 반영 (%s)" % label,
          abs(st["rate"] - 1.2) < 0.01 and abs(st["shRate"] - 1.2) < 0.01 and pg.locator('#sec-vocab .hskau [data-act="hsk-rate"]').text_content() == "속도 1.2x", st)
    pg.locator('#sec-vocab .hskau [data-act="hsk-rate"]').click(); pg.wait_for_timeout(100)  # 1.2 -> 0.85
    pg.locator('#sec-vocab .hskau [data-act="hsk-rate"]').click(); pg.wait_for_timeout(150)  # 0.85 -> 1
    st = pg.evaluate(STATE)
    check("새 단어 원음 속도 0.85x→1x 순환 복귀 (%s)" % label, abs(st["rate"] - 1) < 0.01 and abs(st["shRate"] - 1) < 0.01, st)
    # 슬라이더 시크 → 11번째 단어부터 이어 진행
    w10 = pg.evaluate("()=>hskVocList()[10]")
    pg.evaluate("()=>{var sk=document.querySelector('#sec-vocab .hsk-seek');sk.value='%d';sk.dispatchEvent(new Event('input',{bubbles:true}));sk.dispatchEvent(new Event('change',{bubbles:true}))}" % int(w10["start"] * 10 + 5))
    st = wait(pg, "()=>(VSH.on&&VSH.cur===10&&VSH.phase==='play'&&SEG.on&&SEG.kind==='vshadow'&&SEG.playing)?%s:null" % STATE, 5000)
    check("새 단어 원음 슬라이더 시크: 11번째 단어 구간부터 이어 진행 (%s)" % label,
          bool(st) and st["vsh"]["cur"] == 10 and st["vsh"]["stat"] == "11 / 32 · 재생 중" and st["vstat"] == "11 / 32 · 재생 중"
          and abs(st["start"] - w10["start"]) < 0.01, (w10, st))
    # ↻ 반복: 마지막 단어 뒤 첫 단어로
    pg.locator('#sec-vocab .hskau [data-act="hsk-loop"]').click(); pg.wait_for_timeout(120)
    lpchk = pg.evaluate("()=>({loop:HSKP.loop,p:document.querySelector('#sec-vocab .hskau [data-act=\\\"hsk-loop\\\"]').getAttribute('aria-pressed'),t:document.querySelector('#sec-vocab .hskau [data-act=\\\"hsk-loop\\\"]').textContent})")
    check("새 단어 원음 ↻ 반복 켜짐 (%s)" % label, lpchk["loop"] is True and lpchk["p"] == "true" and "켜짐" in lpchk["t"], lpchk)
    pg.evaluate("()=>{var sk=document.querySelector('#sec-vocab .hsk-seek');sk.value='%d';sk.dispatchEvent(new Event('input',{bubbles:true}));sk.dispatchEvent(new Event('change',{bubbles:true}))}" % int(vlist0["last"]["start"] * 10 + 3))
    st = wait(pg, "()=>(VSH.on&&VSH.cur===31&&VSH.phase==='play'&&SEG.on&&SEG.kind==='vshadow'&&SEG.playing)?%s:null" % STATE, 5000)
    check("슬라이더 시크: 마지막 단어(32 / 32)로 점프 (%s)" % label, bool(st) and st["vsh"]["stat"] == "32 / 32 · 재생 중", st)
    pg.evaluate("()=>{SEG.aud.currentTime=SEG.end-0.12}")
    wrapped = wait(pg, "()=>(VSH.on&&VSH.cur===0&&VSH.phase==='play'&&SEG.on&&SEG.kind==='vshadow'&&SEG.playing)?%s:null" % STATE, 8000)
    check("새 단어 원음 ↻ 반복: 마지막 단어 뒤 첫 단어(1 / 32)부터 다시 (%s)" % label,
          bool(wrapped) and wrapped["vsh"]["cur"] == 0 and wrapped["vsh"]["stat"] == "1 / 32 · 재생 중", wrapped)
    pg.locator('#sec-vocab .hskau [data-act="hsk-loop"]').click(); pg.wait_for_timeout(120)
    # mutex: VSH ↔ 课文 따라 말하기 ↔ 단어 ▶
    pg.locator('#sec-text .hskau[data-hsk-i="0"] [data-act="hsk-play"]').click()
    st = wait(pg, "()=>(SHAD.on&&SEG.on&&SEG.kind==='shadow'&&SEG.playing&&!VSH.on)?%s:null" % STATE, 6000)
    check("새 단어 원음 따라 말하기 중 课文 ▶ → 새 단어 정지 + 课文 따라 말하기 (%s)" % label,
          bool(st) and st["vsh"]["on"] is False and st["shadOn"] is True and st["vbtn"] == "▶ 전체 듣기" and st["vstatHidden"] is True, st)
    pg.locator('#sec-vocab .hskau [data-act="hsk-play"]').click()
    st = wait(pg, "()=>(VSH.on&&SEG.on&&SEG.kind==='vshadow'&&!SHAD.on&&SEG.playing)?%s:null" % STATE, 6000)
    check("课文 따라 말하기 중 새 단어 원음 ▶ → 课文 정지 + 새 단어 따라 말하기 (%s)" % label,
          bool(st) and st["vsh"]["on"] is True and st["shadOn"] is False and st["btn"] == "▶ 이 과 전체 듣기" and st["vsh"]["cur"] == 0, st)
    w0.click()
    st = wait(pg, "()=>(!VSH.on&&SEG.on&&SEG.playing&&SEG.kind==='vocab'&&SEG.key==='" + word0 + "')?%s:null" % STATE, 4000)
    check("새 단어 원음 따라 말하기 중 단어 ▶ → 새 단어 정지 + 단어 원음 재생 (%s)" % label,
          bool(st) and st["vsh"]["on"] is False and st["vbtn"] == "▶ 전체 듣기" and st["vstatHidden"] is True, (word0, st))
    pg.evaluate("()=>segStop()"); pg.wait_for_timeout(150)
    # 텀 없음 순환 → 새 단어 원음 ▶ 는 기존 연속 MP3 재생
    for _ in range(3):
        pg.locator('#sec-vocab .hskau [data-act="hsk-gap"]').click(); pg.wait_for_timeout(100)  # 1 -> 1.5 -> 2 -> 0
    pg.locator('#sec-vocab .hskau [data-act="hsk-play"]').click()
    st = wait(pg, "()=>(!VSH.on&&HSKP.aud&&!HSKP.aud.paused&&HSKP.idx===-1&&HSKP.aud.currentTime>0.2)?%s:null" % STATE, 5000)
    check("텀 없음 + 새 단어 원음 ▶: 기존 연속 MP3 재생 (vshadow 아님) (%s)" % label,
          bool(st) and st["vsh"]["on"] is False and "hsk4a/01-voc.mp3" in (st["hskSrc"] or "") and st["vsh"]["stat"] == "", st)
    reset_audio(pg); ensure_gap(pg, 0); ensure_rate(pg, 1); ensure_loop(pg, False)
    if pg.evaluate("()=>!!HSKP.loop"):
        pg.locator('#sec-vocab .hskau [data-act="hsk-loop"]').click(); pg.wait_for_timeout(100)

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

    # ---- 단어 타임스탬프가 없는 경우(로드 실패 폴백): 텀 1× 에서도 새 단어 원음 ▶ 는 연속 재생 ----
    pg.evaluate("()=>{window.__tvsave={v:TSMEM.vocab,s:TSST.vocab};TSMEM.vocab=null;TSST.vocab=3}")
    pg.locator('#sec-vocab .hskau [data-act="hsk-gap"]').click(); pg.wait_for_timeout(120)  # 0 -> 1
    pg.locator('#sec-vocab .hskau [data-act="hsk-play"]').click()
    st = wait(pg, "()=>(!VSH.on&&HSKP.aud&&!HSKP.aud.paused&&HSKP.idx===-1&&HSKP.aud.currentTime>0.2)?%s:null" % STATE, 6000)
    check("단어 타임스탬프 없음(폴백) + 텀 1× 새 단어 원음 ▶ → 기존 연속 재생 (%s)" % label,
          bool(st) and "hsk5a/01-2.mp3" in (st["hskSrc"] or "") and st["vsh"]["on"] is False and st["vsh"]["len"] == 0, st)
    reset_audio(pg); ensure_gap(pg, 0)
    pg.evaluate("()=>{TSMEM.vocab=window.__tvsave.v;TSST.vocab=window.__tvsave.s}")
    pg.wait_for_timeout(150)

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
    ensure_gap(pg, 0); ensure_rate(pg, 1); ensure_loop(pg, False)
    t30 = pg.evaluate("""()=>({card:!!document.getElementById('hskTop'), meta:(document.querySelector('#hskTop .small.muted')||{}).textContent||'', stat:(function(){var e=document.getElementById('audStat');return e&&!e.hidden?e.textContent:''})(), na:document.querySelectorAll('#sec-text .hskna').length, lp:document.querySelectorAll('#sec-text [data-act="sloop"]').length, n:hskSentList().length, tm:(document.getElementById('audTime')||{}).textContent||'', skMax:(document.getElementById('audSeek')||{}).max})""")
    check("5하 30과(본문 원음 없음): 통합 카드 유지 + TTS 안내 + 문장 ↻ + 진행률 0 / n (%s)" % label,
          t30["card"] and "TTS" in t30["meta"] and t30["lp"] == t30["n"] and t30["na"] > 0 and t30["stat"] == ""
          and t30["tm"] == "0 / " + str(t30["n"]) and t30["skMax"] == str(t30["n"] - 1), t30)
    pg.evaluate("()=>{window.__tts=[]}")
    pg.locator("#sec-text [data-act='say'][data-ss]").first.click()
    pg.wait_for_timeout(300)
    st = pg.evaluate(STATE)
    check("5하 30과 문장 ▶ → TTS 폴백 (%s)" % label, st["on"] is False and st["tts"] == 1 and len(st["lastTts"]) > 2, st)
    # 텀 없음 + 전체 듣기 → 문장 TTS 연속 재생 (+ 일시정지/재개)
    pg.evaluate("()=>{window.__tts=[]}")
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(SHAD.on&&SHAD.cont&&window.__tts.length>0)?%s:null" % STATE, 4000)
    check("5하 30과 텀 없음 전체 듣기 → 문장 TTS 연속 재생(cont) (%s)" % label, bool(st) and st["stat"] == "1 / " + str(t30["n"]) + " · 재생 중" and st["btn"] == "⏸ 일시정지" and st["shcur"] == 1 and st["tts"] == 1, st)
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>SHAD.paused?%s:null" % STATE, 2500)
    check("5하 30과 TTS 전체 듣기 일시정지 (%s)" % label, bool(st) and st["stat"] == "일시정지 · 1 / " + str(t30["n"]) and st["btn"] == "▶ 이 과 전체 듣기", st)
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(SHAD.on&&!SHAD.paused&&window.__tts.length>1)?%s:null" % STATE, 4000)
    check("5하 30과 TTS 전체 듣기 이어 재생 (%s)" % label, bool(st) and st["btn"] == "⏸ 일시정지" and st["tts"] >= 2, st)
    reset_audio(pg)
    # 텀 1× + 전체 듣기 → TTS 따라 말하기
    pg.locator('#hskTop [data-act="aud-gap"]').click(); pg.wait_for_timeout(120)
    pg.evaluate("()=>{window.__tts=[]}")
    pg.locator('[data-act="hsk-all"]').click()
    st = wait(pg, "()=>(SHAD.on&&!SHAD.cont&&window.__tts.length>0)?%s:null" % STATE, 4000)
    check("5하 30과 텀 1× 전체 듣기 → TTS 따라 말하기 시작 (%s)" % label, bool(st) and st["stat"] == "1 / " + str(t30["n"]) + " · 재생 중" and st["btn"] == "⏸ 일시정지", st)
    reset_audio(pg)
    ensure_gap(pg, 0)
    # 문장 ↻ TTS 반복
    pg.evaluate("()=>{window.__tts=[]}")
    lp30 = pg.locator("#sec-text [data-act='sloop']").first
    lp30.click()
    st = wait(pg, "()=>(SLOOP.on&&window.__tts.length>0)?%s:null" % STATE, 4000)
    check("5하 30과 문장 ↻ → TTS 반복 재생 + 활성 표시 (%s)" % label, bool(st) and st["snd"] == 1 and st["lp"] != "" and st["stat"].startswith("↻ 문장 반복 중 · 1 / ") and st["btn"] == "▶ 이 과 전체 듣기", st)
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
