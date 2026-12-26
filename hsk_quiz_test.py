"""연습(ex)·문법(gram)·복습(rev) 병음/뜻 보기 토글 + 단어 탭 팝업(본문과 같은 엔진) + 문제 문장 한국어 해석 검증.
로컬/라이브, 모바일 390×844 + 데스크톱 1280.
    python3 hsk_quiz_test.py local
    python3 hsk_quiz_test.py live
"""
import json, os, sys, threading, time, functools
os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/work/debs/root/usr/lib/x86_64-linux-gnu:/workspace/work/debs/root/lib/x86_64-linux-gnu")
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright

CHROME = "/workspace/.cache/chromeh/chrome-headless-shell-linux64/chrome-headless-shell"
ROOT = "/workspace/work/cc1825-chinese"
DL = "/workspace/downloads"
OUT = "/workspace/work/cc1825-chinese/shots_quiz"
os.makedirs(OUT, exist_ok=True)
os.makedirs(DL, exist_ok=True)
PORT = 8769
MODE = sys.argv[1] if len(sys.argv) > 1 else "local"
BASE = f"http://127.0.0.1:{PORT}" if MODE == "local" else "https://cc1825.github.io/chinese"
TS = str(int(time.time()))

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)) if detail else ""))

def overflow_check(pg):
    return pg.evaluate("""()=>{var bad=[];document.querySelectorAll('body *').forEach(function(e){
      if(e.closest('header')||e.closest('.scroll-x'))return;
      var r=e.getBoundingClientRect();
      if(r.width>0&&r.right>innerWidth+1&&getComputedStyle(e).position!=='fixed'&&getComputedStyle(e).position!=='absolute')bad.push(e.tagName+'.'+(e.className||'')+' '+Math.round(r.right));
    });return {sw:document.documentElement.scrollWidth,iw:innerWidth,bad:bad.slice(0,5)}}""")

def run_view(b, label, vw, vh, save_shots):
    ctx = b.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=1)
    pg = ctx.new_page()
    cons, errs = [], []
    pg.on("console", lambda m: cons.append(m.type + ": " + m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(BASE + ("/?t=" + TS if MODE == "live" else "/index.html"), wait_until="networkidle")
    pg.wait_for_timeout(400)
    pg.evaluate("()=>{try{localStorage.clear()}catch(e){}}")
    pg.reload(wait_until="networkidle"); pg.wait_for_timeout(500)
    # ---- 4상 2과 (Kayla 제보 문장: 这家店离地铁站____二百米，很近。) ----
    pg.locator('.chcard[data-id="2"]').click(); pg.wait_for_timeout(1800)
    tog = pg.evaluate("""()=>{var q=function(s){return document.querySelectorAll(s).length};
      return {gram:q('#sec-gram .qtog .chip'),ex:q('#sec-ex .qtog .chip'),rev:q('#sec-rev .qtog .chip')}}""")
    check(f"[{label}] 문법·연습·복습 모두 병음/뜻 보기 토글 2칸", tog == {"gram": 2, "ex": 2, "rev": 2}, tog)
    off = pg.evaluate("""()=>{var q=function(s){return document.querySelectorAll(s).length};
      return {qpy:q('#sec-gram .qpy')+q('#sec-ex .qpy'),qtr:q('#sec-gram .qtr')+q('#sec-ex .qtr'),qgloss:q('.qgloss')}}""")
    check(f"[{label}] 토글 OFF: 병음·해석 숨김", off == {"qpy": 0, "qtr": 0, "qgloss": 0}, off)
    w = pg.evaluate("""()=>{var q=function(s){return document.querySelectorAll(s).length};
      return {exw:q('#sec-ex .q .qt .w'),exunk:q('#sec-ex .q .qt .w.unk'),gramw:q('#sec-gram .q .qt .w'),
              gexw:q('#sec-gram .ex .z .w'),gexunk:q('#sec-gram .ex .z .w.unk'),gpw:q('#sec-gram .gp .z .w'),
              gpsw:q('#sec-gram .gp details.sample .z .w'),gex:q('#sec-gram .ex'),gp:q('#sec-gram .gp')}}""")
    check(f"[{label}] 토글 OFF여도 문제·예문·써보기 문장이 본문처럼 단어 탭 가능(.w)",
          w["exw"] > 100 and w["gramw"] > 100 and w["gexw"] > 100 and w["gpw"] > 50 and w["gpsw"] > 20 and w["gp"] == 10,
          {k: w[k] for k in ("exw", "gramw", "gexw", "gpw", "gpsw", "gp")})
    # 단어 탭 팝업: 연습 문제 문장
    exw = pg.locator('#sec-ex .q .qt .w').first
    exw.scroll_into_view_if_needed(); exw.click(); pg.wait_for_timeout(350)
    pop = pg.locator('#sec-ex .q .pop')
    popinfo = pg.evaluate("""()=>{var p=document.querySelector('#sec-ex .q .pop');if(!p)return null;
      return {visible:p.getBoundingClientRect().height>0,py:!!p.querySelector('.py'),ko:p.textContent,
              save:!!p.querySelector('[data-act="w-save"]'),say:!!p.querySelector('[data-act="say"]'),x:!!p.querySelector('[data-act="pop-close"]')}}""")
    check(f"[{label}] 연습 문제 문장 단어 탭 → 팝업(병음·뜻·＋ 단어장·▶·✕)", pop.count() == 1 and popinfo and popinfo["visible"] and popinfo["py"] and popinfo["save"] and popinfo["say"] and popinfo["x"], popinfo and popinfo["ko"][:60])
    if popinfo and popinfo["save"]:
        btn = pop.locator('[data-act="w-save"]')
        before = btn.inner_text()
        btn.click(); pg.wait_for_timeout(250)
        mid = pop.locator('[data-act="w-save"]').inner_text()
        pop.locator('[data-act="w-save"]').click(); pg.wait_for_timeout(250)
        after = pop.locator('[data-act="w-save"]').inner_text()
        check(f"[{label}] ＋ 단어장 토글(저장→취소)", "＋" in before and "✓" in mid and ("＋" in after or "단어장" in after), (before, mid, after))
    if pop.count():
        pop.locator('[data-act="pop-close"]').click(); pg.wait_for_timeout(200)
    check(f"[{label}] 팝업 닫기", pg.locator('#sec-ex .q .pop').count() == 0)
    # 단어 탭 팝업: 문법 예문
    gex = pg.locator('#sec-gram .ex .z .w').first
    gex.scroll_into_view_if_needed(); gex.click(); pg.wait_for_timeout(300)
    check(f"[{label}] 문법 예문 단어 탭 → 팝업", pg.locator('#sec-gram .gx .pop').count() == 1 and pg.locator('#sec-gram .gx .pop').first.is_visible())
    pg.locator('#sec-gram .gx .pop [data-act="pop-close"]').first.click(); pg.wait_for_timeout(150)
    # 단어 탭 팝업: 직접 써 보기 예시 답
    summ = pg.locator('#sec-gram .gp details.sample summary').first
    summ.scroll_into_view_if_needed(); summ.click(); pg.wait_for_timeout(250)
    sw = pg.locator('#sec-gram .gp details.sample .z .w').first
    sw.scroll_into_view_if_needed(); sw.click(); pg.wait_for_timeout(300)
    check(f"[{label}] 직접 써 보기 예시 답 단어 탭 → 팝업", pg.locator('#sec-gram .gp details.sample .pop').count() == 1)
    pg.locator('#sec-gram .gp details.sample .pop [data-act="pop-close"]').first.click(); pg.wait_for_timeout(150)
    # ---- 문법 탭에서 병음 ON ----
    pg.locator('#sec-gram .qtog [data-act="qpy"]').first.click(); pg.wait_for_timeout(1400)
    on = pg.evaluate("""()=>{var q=function(s){return document.querySelectorAll(s).length};
      return {gramQpy:q('#sec-gram .qpy'),gexQpy:q('#sec-gram .ex .qpy'),gpQpy:q('#sec-gram .gp .qpy'),exQpy:q('#sec-ex .qpy'),
        revQpy:q('#sec-rev .qpy'),press:Array.from(document.querySelectorAll('.qtog [data-act="qpy"]')).map(function(b){return b.getAttribute('aria-pressed')})}}""")
    check(f"[{label}] 문법 탭 병음 ON → 문제·예문·써보기 모두 병음 표시", on["gramQpy"] > 10 and on["gexQpy"] >= 15 and on["gpQpy"] >= 20, {k: on[k] for k in ("gramQpy", "gexQpy", "gpQpy")})
    check(f"[{label}] 병음 상태가 연습·복습 토글과 연동", on["exQpy"] > 10 and all(x == "true" for x in on["press"]) and len(on["press"]) == 3, on["press"])
    check(f"[{label}] 문법 예문 병음 내용", "zhè jiàn wài tào" in pg.locator('#sec-gram .ex .qpy').first.inner_text().lower() or len(pg.locator('#sec-gram .ex .qpy').first.inner_text()) > 4, pg.locator('#sec-gram .ex .qpy').first.inner_text())
    if save_shots:
        pg.evaluate("()=>{document.querySelectorAll('#sec-gram details.g').forEach(function(d){d.open=true})}")
        pg.locator('#sec-gram').scroll_into_view_if_needed(); pg.wait_for_timeout(300)
        pg.screenshot(path=os.path.join(DL, "chinese_gram_pinyin_1226.png"))
    # ---- 뜻 보기 ON ----
    pg.locator('#sec-gram .qtog [data-act="qko"]').first.click(); pg.wait_for_timeout(600)
    tro = pg.evaluate("""()=>{var q=function(s){return document.querySelectorAll(s).length};
      var ex=document.querySelectorAll('#sec-ex .q .qtr');
      return {ex_qtr:ex.length, ex_q:q('#sec-ex .q'), gram_qtr:q('#sec-gram .q .qtr'), qgloss:q('.qgloss'),
        ogl:q('#sec-ex .ogl'), hint:q('#sec-ex .qhint'), t0:ex[0]?ex[0].textContent:'',
        hasCjk:/(?=[\\s\\S]*[\\u4e00-\\u9fff])/.test(Array.from(ex).map(function(e){return e.textContent}).join(''))}}""")
    check(f"[{label}] 뜻 보기 ON → 모든 연습 문제에 문장 한국어 해석(.qtr)", tro["ex_qtr"] == tro["ex_q"] and tro["ex_q"] >= 10, (tro["ex_qtr"], tro["ex_q"]))
    check(f"[{label}] 문법 문제에도 문장 해석 표시", tro["gram_qtr"] >= 10, tro["gram_qtr"])
    check(f"[{label}] 단어 직역 나열(.qgloss) 제거됨", tro["qgloss"] == 0, tro["qgloss"])
    check(f"[{label}] 해석은 한국어 문장(중국어 섞임 없음)", not tro["hasCjk"] and any("\uac00" <= ch <= "\ud7a3" for ch in tro["t0"]), tro["t0"][:60])
    # 제보 문장 해석 정확도
    rep = pg.evaluate("""()=>{var qs=Array.from(document.querySelectorAll('#sec-gram .q'));var hit=null;
      for(var i=0;i<qs.length;i++){if(qs[i].textContent.indexOf('这家店离地铁站')>-1){hit=qs[i].querySelector('.qtr');}}
      if(!hit)return null;return {tr:hit.textContent, py:(qs[0].parentNode.querySelector('.q')?null:null)} }""")
    check(f"[{label}] 제보 문장 해석 = '이 가게는 지하철역에서 ____ 200미터 떨어져 있어서, 매우 가깝다.'",
          rep and "지하철역" in rep["tr"] and "200미터" in rep["tr"] and "가깝" in rep["tr"], rep and rep["tr"])
    check(f"[{label}] 보기 단어 뜻은 유지(.ogl)", tro["ogl"] > 10, tro["ogl"])
    if save_shots:
        pg.locator('#sec-ex').scroll_into_view_if_needed(); pg.wait_for_timeout(250)
        pg.locator('#sec-ex .q').first.locator('.qt .w').nth(1).click(); pg.wait_for_timeout(350)
        pg.evaluate("()=>{var p=document.querySelector('#sec-ex .q .pop');if(p)window.scrollBy(0,p.getBoundingClientRect().top-430)}"); pg.wait_for_timeout(250)
        pg.screenshot(path=os.path.join(DL, "chinese_ex_pinyin_popup_1226.png"))
        pg.locator('#sec-ex .q .pop [data-act="pop-close"]').first.click(); pg.wait_for_timeout(200)
    # 채점 + 복습 적재
    firstq = pg.locator('#sec-ex .q').first
    qid = firstq.get_attribute('data-qid')
    firstq.locator('.opt').nth(1).click(); pg.wait_for_timeout(500)
    done = pg.evaluate("""(id)=>{var el=document.querySelector('#sec-ex .q[data-qid="'+id+'"]');if(!el)return null;
      return {done:el.classList.contains('done'),why:getComputedStyle(el.querySelector('.why')).display!=='none',
        tr:!!el.querySelector('.qtr'),rev:!!document.querySelector('#sec-rev .q[data-qid="'+id+'"]'),
        revtr:!!document.querySelector('#sec-rev .q[data-qid="'+id+'"] .qtr')}}""", qid)
    check(f"[{label}] 빈칸 정답 선택·채점(why)·해석 유지·복습 적재", done and done["done"] and done["why"] and done["tr"] and done["rev"], done)
    check(f"[{label}] 복습 탭 오답 문제에도 해석 표시", done and done["revtr"], done)
    # 4하 (문장 해석 데이터 포함)
    pg.locator('#hdr [data-act="tab"][data-t="hsk4"]').click(); pg.wait_for_timeout(700)
    pg.locator('.bookchip[data-b="4b"]').click(); pg.wait_for_timeout(1600)
    pg.locator('.chcard[data-id="11"]').click(); pg.wait_for_timeout(1800)
    pg.locator('#sec-ex').scroll_into_view_if_needed(); pg.wait_for_timeout(200)
    pg.locator('#sec-ex .qtog [data-act="qpy"]').click(); pg.wait_for_timeout(1200)
    pg.locator('#sec-ex .qtog [data-act="qko"]').click(); pg.wait_for_timeout(500)
    b4 = pg.evaluate("""()=>{var q=function(s){return document.querySelectorAll(s).length};
      var ex=document.querySelectorAll('#sec-ex .q .qtr');
      return {ex_qtr:ex.length,ex_q:q('#sec-ex .q'),gram_qtr:q('#sec-gram .q .qtr'),ex_qpy:q('#sec-ex .qpy'),
              koStem:q('#sec-gram .q .qt.ko'),t0:ex[0]?ex[0].textContent:'',w:q('#sec-ex .q .qt .w')}}""")
    check(f"[{label}] 4하 11과: 문장 해석·병음·단어 탭 적용", b4["ex_qtr"] == b4["ex_q"] and b4["ex_q"] >= 10 and b4["gram_qtr"] >= 10 and b4["ex_qpy"] >= 10, {k: b4[k] for k in ("ex_qtr", "ex_q", "gram_qtr", "ex_qpy")})
    check(f"[{label}] 4하 11과 해석 예시", any("\uac00" <= ch <= "\ud7a3" for ch in b4["t0"]), b4["t0"][:70])
    # 4상·4하 전체 문항 해석 커버리지
    cov = pg.evaluate("""()=>{var out={};['4上','4下'].forEach(function(bk){
        CHAPTERS.filter(function(c){return c.book===bk}).forEach(function(c){
          var tot=0,has=0;Object.keys(c.Q).forEach(function(k){var q=c.Q[k];
            if(/[一-鿿]/.test(q.q)&&!/[가-힣]/.test(q.q)){tot++;if(q.tr)has++;}});
          out[bk]=out[bk]||{tot:0,has:0};out[bk].tot+=tot;out[bk].has+=has;});});return out}""")
    check(f"[{label}] 4상 문항 해석 100%", cov.get("4上") and cov["4上"]["tot"] == cov["4上"]["has"] and cov["4上"]["tot"] > 250, cov.get("4上"))
    check(f"[{label}] 4하 문항 해석 100%", cov.get("4下") and cov["4下"]["tot"] == cov["4下"]["has"] and cov["4下"]["tot"] > 250, cov.get("4下"))
    # 5상 1과: 연습·문법 문장 해석(.qtr) + 병음·뜻 보기
    pg.locator('#hdr [data-act="tab"][data-t="hsk4"]').click(); pg.wait_for_timeout(700)
    pg.locator('.bookchip[data-b="5a"]').click(); pg.wait_for_timeout(1600)
    pg.locator('.chcard[data-id="5-1"]').click(); pg.wait_for_timeout(1800)
    pg.locator('#sec-ex').scroll_into_view_if_needed(); pg.wait_for_timeout(200)
    pg.locator('#sec-ex .qtog [data-act="qpy"]').click(); pg.wait_for_timeout(1200)
    pg.locator('#sec-ex .qtog [data-act="qko"]').click(); pg.wait_for_timeout(500)
    f5 = pg.evaluate("""()=>{var q=function(s){return document.querySelectorAll(s).length};
      var ex=document.querySelectorAll('#sec-ex .q .qtr');
      return {qtr:q('#sec-ex .qtr'),ex_q:q('#sec-ex .q'),gram_qtr:q('#sec-gram .q .qtr'),qgloss:q('.qgloss'),qpy:q('#sec-ex .qpy'),
              w:q('#sec-ex .q .qt .w'),exw:q('#sec-gram .ex .z .w'),t0:ex[0]?ex[0].textContent:'',
              gt:(function(){var ge=document.querySelector('#sec-gram .q .qtr');return ge?ge.textContent:''})(),
              cjk:/(?=[\\s\\S]*[\\u4e00-\\u9fff])/.test(Array.from(ex).map(function(e){return e.textContent}).join(''))}}""")
    check(f"[{label}] 5상 1과: 연습·문법 모든 문장 해석(.qtr) 표시", f5["ex_q"] >= 12 and f5["qtr"] == f5["ex_q"] and f5["gram_qtr"] >= 6, {k: f5[k] for k in ("qtr", "ex_q", "gram_qtr")})
    check(f"[{label}] 5상 1과: 직역 나열 0, 병음·단어 탭 정상, 해석은 한국어", f5["qgloss"] == 0 and f5["qpy"] >= 10 and f5["w"] >= 30 and f5["exw"] >= 50 and not f5["cjk"] and any("\uac00" <= ch <= "\ud7a3" for ch in f5["t0"]), f5["t0"][:60])
    check(f"[{label}] 5상 1과 해석 예시(연습 w1·문법 g1a)", "작은 동물" in f5["t0"] and "____" in f5["t0"] and "회의" in f5["gt"], (f5["t0"][:60], f5["gt"][:60]))
    if save_shots:
        pg.evaluate("()=>{window.scrollBy(0,-70)}"); pg.wait_for_timeout(250)
        pg.screenshot(path=os.path.join(DL, "chinese_5a_qtr_live_1226.png"))
    # 6상 1과
    pg.locator('#hdr [data-act="tab"][data-t="hsk4"]').click(); pg.wait_for_timeout(700)
    pg.locator('.bookchip[data-b="6a"]').click(); pg.wait_for_timeout(1800)
    pg.locator('.chcard[data-id="6a-1"]').click(); pg.wait_for_timeout(1800)
    pg.locator('#sec-ex').scroll_into_view_if_needed(); pg.wait_for_timeout(200)
    pg.locator('#sec-ex .qtog [data-act="qpy"]').click(); pg.wait_for_timeout(1200)
    pg.locator('#sec-ex .qtog [data-act="qko"]').click(); pg.wait_for_timeout(500)
    f6 = pg.evaluate("""()=>{var q=function(s){return document.querySelectorAll(s).length};
      var ex=document.querySelectorAll('#sec-ex .q .qtr');
      return {qtr:q('#sec-ex .qtr'),ex_q:q('#sec-ex .q'),gram_qtr:q('#sec-gram .q .qtr'),qgloss:q('.qgloss'),qpy:q('#sec-ex .qpy'),
              w:q('#sec-ex .q .qt .w'),t0:ex[0]?ex[0].textContent:''}}""")
    check(f"[{label}] 6상 1과: 연습·문법 모든 문장 해석(.qtr) 표시", f6["ex_q"] >= 10 and f6["qtr"] == f6["ex_q"] and f6["gram_qtr"] >= 6, {k: f6[k] for k in ("qtr", "ex_q", "gram_qtr")})
    check(f"[{label}] 6상 1과: 직역 나열 0, 병음·단어 탭 정상", f6["qgloss"] == 0 and f6["qpy"] >= 10 and f6["w"] >= 30 and any("\uac00" <= ch <= "\ud7a3" for ch in f6["t0"]), f6["t0"][:60])
    if save_shots:
        pg.evaluate("()=>{window.scrollBy(0,-70)}"); pg.wait_for_timeout(250)
        pg.screenshot(path=os.path.join(DL, "chinese_6a_qtr_live_1226.png"))
    # 5하·6하도 로드한 뒤 6개 책(96과) 전체 문항 해석 커버리지
    pg.locator('#hdr [data-act="tab"][data-t="hsk4"]').click(); pg.wait_for_timeout(700)
    pg.locator('.bookchip[data-b="5b"]').click(); pg.wait_for_timeout(1800)
    pg.locator('.bookchip[data-b="6b"]').click(); pg.wait_for_timeout(1800)
    cov6 = pg.evaluate("""()=>{var out={};['4上','4下','5上','5下','6上','6下'].forEach(function(bk){
        CHAPTERS.filter(function(c){return c.book===bk}).forEach(function(c){
          var tot=0,has=0;Object.keys(c.Q).forEach(function(k){var q=c.Q[k];
            if(/[一-鿿]/.test(q.q)&&!/[가-힣]/.test(q.q)){tot++;if(q.tr)has++;}});
          out[bk]=out[bk]||{tot:0,has:0,ch:0};out[bk].tot+=tot;out[bk].has+=has;out[bk].ch++;});});return out}""")
    check(f"[{label}] 6개 책 96과 중국어 문항 해석 100% (5상 387·5하 352·6상 377·6하 372)",
          all(cov6.get(b) and cov6[b]["tot"] == cov6[b]["has"] and cov6[b]["tot"] > 250 for b in ("4上", "4下", "5上", "5下", "6上", "6下"))
          and sum(cov6[b]["tot"] for b in cov6) == 2044 and sum(cov6[b]["ch"] for b in cov6) == 96, cov6)
    ov = overflow_check(pg)
    check(f"[{label}] 가로 넘침 0", ov["sw"] <= ov["iw"] and not ov["bad"], ov)
    # 연습 탭 캡처용(모바일)은 위 뜻 보기 ON 직후(채점 전)에 저장
    check(f"[{label}] 콘솔 에러 0건", len(cons) == 0, cons[:3])
    check(f"[{label}] 페이지 에러 0건", len(errs) == 0, errs[:3])
    ctx.close()

def main():
    srv = None
    if MODE == "local":
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), Quiet)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        run_view(b, "mobile", 390, 844, True)
        run_view(b, "desktop", 1280, 900, False)
        b.close()
    if srv: srv.shutdown()
    fails = [r for r in results if not r[1]]
    print("\nSUMMARY total %d pass %d fail %d" % (len(results), len(results) - len(fails), len(fails)))
    for f in fails: print("FAILED:", f)
    return 0 if not fails else 1

if __name__ == "__main__":
    sys.exit(main())
