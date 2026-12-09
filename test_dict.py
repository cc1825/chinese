"""로컬 병음·단어 사전 검증 (로컬/라이브 공용).
사용: python3 test_dict.py local   또는   python3 test_dict.py live

검사:
 A. 96과 본문·문법 예문·말하기 + 쉐도잉 3편: 한자가 모두 단어 카드로 덮이는지(구멍 0)
 B. 件·大部分·大企业·同事·听说 인식
 C. 다중음자·중립성조 표본 병음
 D. 문맥 보조사(地·得·个·了)·一/不 변조
 E. 팝업·단어장 회귀, 사전에 뜻이 없는 단어 처리
 F. 문법 해설: 저장된 옛 병음 대신 로컬 계산 병음 표시, AI 병음 무시
 G. 콘솔·페이지 오류 0, 병음 라이브러리·사전 지연 로딩 시간
"""
import json, os, sys, threading, functools, http.server, socketserver, time

os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/work/debs/root/usr/lib/x86_64-linux-gnu:/workspace/work/debs/root/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright

CHROME = "/workspace/.cache/chromeh/chrome-headless-shell-linux64/chrome-headless-shell"
ROOT = "/workspace/work/cc1825-chinese"
MODE = sys.argv[1] if len(sys.argv) > 1 else "local"

results = []
def check(name, ok, detail=""):
    results.append((name, ok, detail))
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)) if detail else ""))

def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d/index.html" % httpd.server_address[1]

httpd = None
if MODE == "local":
    httpd, URL = serve()
else:
    URL = "https://cc1825.github.io/chinese/"

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"], headless=True)
    for label, vp in (("mobile", {"width": 390, "height": 844}), ("desk", {"width": 1280, "height": 900})):
        ctx = b.new_context(viewport=vp, device_scale_factor=2)
        page = ctx.new_page()
        errs, cons = [], []
        page.on("console", lambda m: cons.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errs.append("pageerror: %s" % e))
        r = page.goto(URL, wait_until="load")
        check("응답 200 (%s)" % label, r is not None and r.status == 200, r.status if r else None)
        page.evaluate("()=>{localStorage.clear();sessionStorage.clear()}")
        page.reload(wait_until="load")
        page.wait_for_timeout(300)
        t0 = time.time()
        page.evaluate("()=>{openChapter('1');renderChapter()}")
        page.wait_for_function("()=>DICT.ready===1", timeout=20000)
        load_ms = int((time.time() - t0) * 1000)
        check("단어 사전 로드 (%s)" % label, page.evaluate("()=>DICT.ready===1"), "%d ms" % load_ms)
        check("병음 라이브러리는 첫 화면에서 받지 않음 (%s)" % label, page.evaluate("()=>!window.pinyinPro"), "lazy")

        # A. 96과 + 쉐도잉 구멍 0
        cov = page.evaluate("""async()=>{
          for(const b of BOOKS){ if(b.file){ await new Promise((ok,bad)=>loadBook(b.key,(e)=>e?bad(e):ok())); } }
          const unk={}; let chars=0,tokens=0;
          const scan=(z)=>{
            for(const t of tokText(z)){
              if(!t.h)continue; tokens++; chars+=t.t.length;
              if(!t.k) unk[t.t]=(unk[t.t]||0)+1;
            }
          };
          for(const c of CHAPTERS){
            (c.TEXTS||[]).forEach(t=>(t.lines||[]).forEach(l=>{if(l&&l[1])scan(l[1])}));
            (c.G||[]).forEach(g=>(g.ex||[]).forEach(e=>{if(e&&e[0])scan(e[0])}));
            (c.SPEAK||[]).forEach(s=>{if(s&&s[1])scan(s[1])});
          }
          let podUnk={},podChars=0;
          for(const id of ['ep115','ep122','ep128']){
            const d=await new Promise(ok=>podLoad(id,ok));
            for(const l of d.lines) for(const t of tokText(l.zh)){ if(!t.h)continue; podChars+=t.t.length; if(!t.k)podUnk[t.t]=(podUnk[t.t]||0)+1 }
          }
          return {chapters:CHAPTERS.length,tokens,chars,unk,podChars,podUnk};
        }""")
        check("96과 로드 (%s)" % label, cov["chapters"] == 96, cov["chapters"])
        check("96과 본문·예문 덮임: 구멍 0 (%s)" % label, sum(cov["unk"].values()) == 0,
              "%d자 / %d토큰, 미인식 %s" % (cov["chars"], cov["tokens"], sorted(cov["unk"].items(), key=lambda x: -x[1])[:8]))
        check("쉐도잉 3편 덮임: 구멍 0 (%s)" % label, sum(cov["podUnk"].values()) == 0,
              "%d자, 미인식 %s" % (cov["podChars"], sorted(cov["podUnk"].items(), key=lambda x: -x[1])[:8]))

        # B. 지정 단어 인식
        words = page.evaluate("""()=>['件','大部分','大企业','同事','听说'].map(w=>({w:w,
          has:!!dictGet(w), py:wordPy(w), ko:(lookup(w)||['',''])[1],
          tok:tokText('这件衣服大部分同事都听说过大企业的事')[0].length}))""")
        check("지정 단어 사전 인식 (%s)" % label, all(x["has"] and x["py"] and x["ko"] for x in words),
              [(x["w"], x["py"], x["ko"]) for x in words])

        # C. 다중음자·중립성조
        poly = page.evaluate("""()=>['银行','快乐','长大','音乐','觉得','了解','差不多','地方','行业','着急','便宜','朋友','清楚','厉害','意思','休息'].map(w=>[w,wordPy(w)])""")
        want = {"银行": "yínháng", "快乐": "kuàilè", "长大": "zhǎngdà", "音乐": "yīnyuè", "觉得": "juéde",
                "了解": "liǎojiě", "差不多": "chàbuduō", "地方": "dìfang", "行业": "hángyè", "着急": "zháojí",
                "便宜": "piányi", "朋友": "péngyou", "清楚": "qīngchu", "厉害": "lìhai", "意思": "yìsi", "休息": "xiūxi"}
        bad = [(w, py, want[w]) for w, py in poly if want.get(w) and py != want[w]]
        check("다중음자·중립성조 병음 (%s)" % label, not bad, bad or dict(poly))

        # D. 문맥 보조사·변조
        ctxs = page.evaluate("""()=>['他高兴地走了','他跑得很快','汉语就说得这么流利','我买了一个苹果','他一点儿也不着急','我不去了','天很热'].map(s=>[s,pySen(s)])""")
        cw = {"他高兴地走了": "gāoxìng de zǒu", "他跑得很快": "pǎo de hěn kuài", "汉语就说得这么流利": "shuō de zhème",
              "我买了一个苹果": "yí ge píngguǒ", "他一点儿也不着急": "bù zháojí"}
        badc = [(s, py) for s, py in ctxs if cw.get(s) and cw[s] not in py]
        check("문맥 보조사·一/不 변조 (%s)" % label, not badc, badc or dict(ctxs))

        # E. 팝업·단어장
        page.evaluate("()=>{openChapter('1');renderChapter();window.scrollTo(0,0)}")
        page.wait_for_timeout(300)
        cid = page.evaluate("""()=>{for(const c of CHAPTERS){for(const t of (c.TEXTS||[])){for(const l of (t.lines||[])){if(!l||!l[1])continue;
          if(tokText(l[1]).map(x=>x.t).indexOf('件')>=0)return c.id}}}return null}""")
        page.evaluate("(id)=>{openChapter(id);renderChapter();window.scrollTo(0,0)}", cid)
        page.wait_for_timeout(300)
        el = page.locator('.line .z span.w[data-w="件"]').first
        el.scroll_into_view_if_needed()
        el.click()
        page.wait_for_timeout(200)
        pop = page.locator(".pop")
        poptxt = pop.inner_text() if pop.count() else ""
        check("件 팝업 병음·뜻 (%s)" % label, pop.count() == 1 and "jiàn" in poptxt and "벌" in poptxt, poptxt.replace("\n", " | "))
        page.locator('.pop .btn[data-act=w-save]').first.click()
        page.wait_for_timeout(200)
        u = page.evaluate("()=>JSON.parse(localStorage.getItem('hsk4a-udict-v1')||'{}')")
        check("단어장 저장 항목 (%s)" % label, u.get("件") and u["件"][0] == "jiàn", u.get("件"))
        page.evaluate("()=>{setTab('words')}")
        page.wait_for_timeout(200)
        wtext = page.locator("#view").inner_text()
        check("단어장 표시 (%s)" % label, "件" in wtext and "jiàn" in wtext and "벌" in wtext, wtext.replace("\n", " | ")[:80])

        # F. 문법 해설 병음 로컬 계산 (저장된 옛 병음 무시)
        page.evaluate("""()=>{
          GR=[{id:'gt1',zh:'我去银行取钱，然后听音乐。',py:'WǑ QÙ YÍN HÁNG QǓ QIÁN, RÁN HÒU TĪNG YĪN LÈ.',
               ko:'나는 은행에 가서 돈을 찾은 뒤 음악을 듣는다.',gr:'',st:'',gp:[{pat:'测试',ex:'',eg:{zh:'她长大了想当音乐老师。',py:'TĀ ZHǍNG DÀ LE XIǍNG DĀNG YĪN LÈ LǍO SHĪ.',ko:''}}],
               words:[{zh:'银行',py:'yín háng',ko:'은행'},{zh:'取钱',py:'qǔ qián',ko:'돈을 찾다'}]}];
          saveGR();setTab('gram');
        }""")
        page.wait_for_timeout(300)
        page.wait_for_function("()=>!!window.pinyinPro", timeout=15000)
        check("문법 해설에서 병음 라이브러리 로드 (%s)" % label, page.evaluate("()=>!!window.pinyinPro"), "ok")
        gt = page.evaluate("()=>{const pys=[...document.querySelectorAll('#an-ai .grrow .py')].map(e=>e.textContent);return pys.join(' | ')}")
        check("문법 해설 병음 로컬 재계산 (%s)" % label,
              "yínháng" in gt.replace(" ", "") and "yīnyuè" in gt.replace(" ", "") and "YĪN LÈ" not in gt,
              gt[:160])
        # 단어 탭 → 팝업 병음도 사전 값
        page.locator('.grsum .zh span.w[data-w="银行"]').first.click()
        page.wait_for_timeout(200)
        gpop = page.locator(".pop").inner_text() if page.locator(".pop").count() else ""
        check("문법 해설 단어 팝업 병음 (%s)" % label, "yínháng" in gpop.replace(" ", ""), gpop.replace("\n", " | ")[:80])
        page.evaluate("()=>closePop()")

        # G. AI 응답에 병음이 없어도 로컬로 채우는지
        page.evaluate("""()=>{
          AIFN={json:async function(pr,o){
            const n=(pr.match(/^\\d+\\. /gm)||[]).length||1;
            const arr=[];for(let i=0;i<n;i++)arr.push({ko:'테스트 해석',st:'주어+술어',words:[{zh:'银行',ko:'은행'},{zh:'音乐',ko:'음악'}],
              gp:[{pat:'把',ex:'설명',eg:{zh:'他把书放在桌子上。',ko:'그는 책을 탁자 위에 놓았다.'}}]});
            return arr;
          }};
          AIVIA='test';
          localStorage.setItem('hsk4a-gram-v1','[]');GR=[];
          setTab('gram');
          const ta=document.getElementById('an-in');ta.value='我去银行取钱，然后听音乐。';
          document.querySelector('[data-act=an-run]').click();
        }""")
        page.wait_for_function("()=>GR.length>0&&!AN.busy", timeout=15000)
        ai = page.evaluate("()=>GR[0]")
        check("AI 병음 없이 저장 (%s)" % label, ai and ai["py"] and "yínháng" in ai["py"].replace(" ", ""), ai.get("py") if ai else None)
        check("AI 단어 뜻 + 사전 병음 (%s)" % label,
              ai and ai["words"] and ai["words"][0]["ko"] == "은행" and ai["words"][0]["py"] in ("", None),
              ai["words"] if ai else None)
        gt2 = page.evaluate("()=>[...document.querySelectorAll('#an-ai .rule .py')].map(e=>e.textContent).join(' | ')")
        check("AI 예문 병음도 로컬 (%s)" % label, "tā bǎ shū" in gt2.lower(), gt2[:120])

        check("콘솔 오류 0 (%s)" % label, not cons, cons[:3])
        check("페이지 오류 0 (%s)" % label, not errs, errs[:3])
        ctx.close()

    b.close()

fails = [r for r in results if not r[1]]
print("\n%d checks, %d failed" % (len(results), len(fails)))
sys.exit(1 if fails else 0)
