import os, sys, json, threading, functools, http.server, socketserver
os.environ.setdefault("LD_LIBRARY_PATH","/workspace/work/debs/root/usr/lib/x86_64-linux-gnu:/workspace/work/debs/root/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright
ROOT='/workspace/work/cc1825-chinese'
CHROME='/workspace/.cache/chromeh/chrome-headless-shell-linux64/chrome-headless-shell'
TAG=sys.argv[1] if len(sys.argv)>1 else 'local'
URL=sys.argv[2] if len(sys.argv)>2 else 'http://127.0.0.1:8767/index.html'
expect=json.load(open(os.path.join(ROOT,'tools','split_expect.json'),encoding='utf-8'))
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
srv=None
if TAG=='local':
    handler=functools.partial(Q,directory=ROOT)
    socketserver.TCPServer.allow_reuse_address=True
    srv=socketserver.TCPServer(('127.0.0.1',8767),handler)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
res=[]
def check(name,ok,detail=''):
    res.append((name,bool(ok),str(detail))); 
    if not ok: print('FAIL',name,'::',detail)
def overflow(pg):
    return pg.evaluate('()=>[document.documentElement.scrollWidth, window.innerWidth]')

with sync_playwright() as p:
    b=p.chromium.launch(executable_path=CHROME,args=['--no-sandbox'])
    errs=[]
    ctx=b.new_context(viewport={'width':390,'height':844})
    pg=ctx.new_page()
    pg.on('console',lambda m: errs.append(m.type+': '+m.text) if m.type in ('error','warning') else None)
    pg.on('pageerror',lambda e: errs.append('pageerror: '+str(e)))
    pg.goto(URL,wait_until='networkidle'); pg.wait_for_timeout(500)
    pg.evaluate("()=>{try{localStorage.clear()}catch(e){}}")
    pg.reload(wait_until='networkidle'); pg.wait_for_timeout(700)

    # ---- 4a ch1 deep check ----
    pg.locator('.chcard[data-id="1"]').click(); pg.wait_for_timeout(1800)
    exp=expect['4a|1']
    check('4a ch1 .line count', pg.locator('#sec-text .line').count()==exp['lines'], (pg.locator('#sec-text .line').count(),exp['lines']))
    check('4a ch1 .line.grp', pg.locator('#sec-text .line.grp').count()==exp['grp'], (pg.locator('#sec-text .line.grp').count(),exp['grp']))
    check('4a ch1 .line.cont', pg.locator('#sec-text .line.cont').count()==exp['cont'], (pg.locator('#sec-text .line.cont').count(),exp['cont']))
    check('4a ch1 .sent', pg.locator('#sec-text .line.grp .sent').count()==exp['sents']-(exp['lines']-exp['grp']), pg.locator('#sec-text .line.grp .sent').count())
    check('4a ch1 5 audio players', pg.locator('#sec-text .hskau').count()==5, pg.locator('#sec-text .hskau').count())
    check('no 교재 본문 입력', pg.locator('#sec-text').get_by_text('교재 본문 입력').count()==0)
    # every single line: 1 sentence, 1 뜻, 1 ▶, non-empty py, 1 sp
    info=pg.evaluate('''()=>{
      var out={badSingle:[],badGrp:[],noPy:0,noSp:0,noPeek:0,noSay:0,grpNoPeek:0,grpNoSentSay:0};
      document.querySelectorAll('#sec-text .line').forEach(function(L){
        var z=L.querySelector(':scope > .z');
        if(L.classList.contains('grp')){
          if(!L.querySelector('.lacts [data-act="peek"]'))out.grpNoPeek++;
          var sents=L.querySelectorAll('.sent');
          if(!sents.length)out.badGrp.push('nosent');
          sents.forEach(function(S){ if(!S.querySelector('.z[data-zh]')||!S.querySelector('.py')||!S.querySelector('[data-act="say"]')) out.badGrp.push(S.innerText.slice(0,30)); });
          return;
        }
        var zh=z?z.getAttribute('data-zh'):'';
        var n=zhSents(zh).length;
        if(n!==1)out.badSingle.push(zh.slice(0,30)+' ('+n+')');
        if(!L.querySelector('.py')||!L.querySelector('.py').textContent.trim())out.noPy++;
        var isCont=L.classList.contains('cont'); var spn=L.querySelector('.sp');
        if(!isCont && (!spn || !spn.textContent.trim()))out.noSp++;
        if(isCont && spn && spn.textContent.trim())out.noSp++;
        if(!L.querySelector('.lacts [data-act="peek"]'))out.noPeek++;
        if(!L.querySelector('.lacts [data-act="say"]'))out.noSay++;
      });
      return out;}''')
    check('single lines all 1 sentence', not info['badSingle'], info['badSingle'][:3])
    check('group .sent structure', not info['badGrp'], info['badGrp'][:3])
    check('all lines pinyin non-empty', info['noPy']==0, info['noPy'])
    check('all single lines have speaker or cont', info['noSp']==0, info['noSp'])
    check('all lines have 뜻 button', info['noPeek']==0 and info['grpNoPeek']==0, (info['noPeek'],info['grpNoPeek']))
    check('all single lines have ▶', info['noSay']==0, info['noSay'])

    # continuation speaker/hierarchy: cont lines have empty .sp and 1:1 Korean split lines exist
    cont=pg.evaluate('''()=>{var bad=0,sp=0;document.querySelectorAll('#sec-text .line.cont').forEach(function(L){
        if(!L.classList.contains('grp')){var s=L.querySelector('.sp'); if(s&&s.textContent.trim())bad++;}
        var prev=L.previousElementSibling; if(!prev||!prev.classList.contains('line'))sp++;
      });return {bad:bad,orphan:sp}}''')
    check('cont lines have blank speaker', cont['bad']==0, cont)
    # 4a ch1 课文5: split 1:1 lines (2 sentences) -> two .line where second is cont with own ko
    t5=pg.evaluate('''()=>{var cards=document.querySelectorAll('#sec-text .card');var c=cards[5];var L=c.querySelectorAll('.line');return Array.from(L).map(function(x){return {sp:x.querySelector('.sp')?x.querySelector('.sp').textContent:'',zh:x.querySelector('.z')?x.querySelector('.z').getAttribute('data-zh').slice(0,18):'',k:x.querySelector('.k')?x.querySelector('.k').textContent.slice(0,22):'',cont:x.classList.contains('cont'),grp:x.classList.contains('grp')}})}''')
    print('课文5 lines:', json.dumps(t5,ensure_ascii=False)[:600])
    check('课文5 has 1:1 split with ko per sentence', any(x['cont'] and not x['grp'] and x['k'] for x in t5), t5)

    # ---- toggles / interactions ----
    # 병음 toggle
    pg.locator('#swPy').click(); pg.wait_for_timeout(150)
    check('병음 toggle hides py', pg.evaluate('()=>getComputedStyle(document.querySelector("#sec-text .line .py")).display')=='none')
    pg.locator('#swPy').click(); pg.wait_for_timeout(150)
    check('병음 toggle restores py', pg.evaluate('()=>getComputedStyle(document.querySelector("#sec-text .line .py")).display')!='none')
    # 뜻 전체 보기
    pg.locator('#swKo').click(); pg.wait_for_timeout(200)
    koVis=pg.evaluate('()=>{var ks=document.querySelectorAll("#sec-text .line .k");var v=0;ks.forEach(function(k){if(getComputedStyle(k).display!=="none"&&k.textContent.trim())v++});return v}')
    check('뜻 전체 보기 shows Korean', koVis>0, koVis)
    pg.locator('#swKo').click(); pg.wait_for_timeout(150)
    # individual peek on a single line
    line=pg.locator('#sec-text .line:not(.grp)').first
    check('peek hidden initially', not line.evaluate('(L)=>getComputedStyle(L.querySelector(".k")).display!=="none" && L.querySelector(".k").textContent.trim()!==""'))
    line.locator('[data-act="peek"]').click(); pg.wait_for_timeout(100)
    check('peek toggles Korean on single line', line.evaluate('(L)=>L.classList.contains("peek") && getComputedStyle(L.querySelector(".k")).display==="block" && L.querySelector(".k").textContent.trim().length>0'))
    line.locator('[data-act="peek"]').click(); pg.wait_for_timeout(100)
    # grp lines fully removed (4상·4하~6하 0건)
    check('4a ch1 .line.grp 0건', pg.locator('#sec-text .line.grp').count()==0, pg.locator('#sec-text .line.grp').count())
    # word popup + 단어장 toggle on a sentence
    sentz=pg.locator('#sec-text .line:not(.grp) .z').nth(1)
    w=sentz.locator('.w').first
    w.click(); pg.wait_for_timeout(300)
    check('word popup opens', pg.locator('.pop').count()>0)
    if pg.locator('.pop [data-act="w-save"]').count()>0:
        pg.locator('.pop [data-act="w-save"]').first.click(); pg.wait_for_timeout(150)
        t1=pg.locator('.pop [data-act="w-save"]').first.inner_text()
        pg.locator('.pop [data-act="w-save"]').first.click(); pg.wait_for_timeout(150)
        t2=pg.locator('.pop [data-act="w-save"]').first.inner_text()
        check('＋ 단어장 toggle on/off', ('✓' in t1 or '저장' in t1) and ('＋' in t2 or '+' in t2), (t1,t2))
    pg.locator('.pop-close').first.click() if pg.locator('.pop-close').count()>0 else pg.keyboard.press('Escape')
    pg.wait_for_timeout(150)
    # ▶ 문장 원음(타임스탬프 구간 재생): TTS 대신 본문 MP3 구간을 잡는다 (TTS 호출 0)
    pg.evaluate("()=>{window.__spoken=[];window.__origSpeak=window.speak;window.speak=function(t){window.__spoken.push(t)}}")
    firstSingle=pg.locator('#sec-text .line:not(.grp)').first
    firstSingle.locator('[data-act="say"]').click(); pg.wait_for_timeout(100)
    s1=pg.evaluate('()=>({on:SEG.on,kind:SEG.kind,start:SEG.start,spoken:window.__spoken.length})')
    check('▶ single line uses native segment (no TTS)', s1['on'] and s1['kind']=='sent' and s1['start']>1 and s1['spoken']==0, s1)
    pg.locator('#sec-text .line:not(.grp) [data-act="say"]').nth(1).click(); pg.wait_for_timeout(100)
    s2=pg.evaluate('()=>({on:SEG.on,kind:SEG.kind,start:SEG.start,spoken:window.__spoken.length})')
    check('▶ second sentence uses its own native segment (no TTS)', s2['on'] and s2['kind']=='sent' and abs(s2['start']-s1['start'])>1 and s2['spoken']==0, s2)
    # textbook audio untouched
    check('libre audio play button present', pg.locator('#sec-text .hskau [data-act="hsk-play"]').count()>=1)
    check('no 생단어 in #view', '생단어' not in pg.locator('#view').inner_text())

    # horizontal overflow mobile
    ov=overflow(pg); check('mobile no horizontal overflow (ch1)', ov[0]<=ov[1], ov)

    # ---- full sweep over 96 chapters ----
    pg.locator('#hdr [data-act="tab"][data-t="hsk4"]').click(); pg.wait_for_timeout(400)
    books=[('4a',10),('4b',10),('5a',18),('5b',18),('6a',20),('6b',20)]
    total_ch=0; sweep_bad=[]
    for bk,n in books:
        if bk!='4a':
            pg.locator('.bookchip[data-b="%s"]'%bk).click(); pg.wait_for_timeout(2500)
        cards=pg.locator('#booklist .chcard')
        if cards.count()!=n: sweep_bad.append((bk,'cards',cards.count(),n))
        ids=pg.evaluate("()=>Array.from(document.querySelectorAll('#booklist .chcard')).map(c=>c.getAttribute('data-id'))")
        for cid in ids:
            pg.locator('#booklist .chcard[data-id="%s"]'%cid).click()
            pg.wait_for_selector('#sec-text .line',timeout=15000)
            got=pg.evaluate('''()=>{var L=document.querySelectorAll('#sec-text .line');var g=document.querySelectorAll('#sec-text .line.grp');var c=document.querySelectorAll('#sec-text .line.cont');var s=document.querySelectorAll('#sec-text .line.grp .sent');var bad=[];var emptyPy=0;
              L.forEach(function(x){ if(!x.classList.contains('grp') && zhSents(x.querySelector(':scope > .z').getAttribute('data-zh')).length!==1) bad.push(x.innerText.slice(0,20)); });
              document.querySelectorAll('#sec-text .py').forEach(function(p){if(!p.textContent.trim())emptyPy++});
              return {lines:L.length,grp:g.length,cont:c.length,sent:s.length,bad:bad.length,emptyPy:emptyPy};}''')
            e=expect.get(bk+'|'+cid)
            if e is None: print('MISSING',bk,repr(cid),ids[:5]); sweep_bad.append((bk,'nokey',cid)); pg.locator('#hdr [data-act="tab"][data-t="hsk4"]').click(); pg.wait_for_timeout(120); continue
            ok=(got['lines']==e['lines'] and got['grp']==e['grp'] and got['cont']==e['cont'] and got['sent']==e['sents']-(e['lines']-e['grp']) and got['bad']==0 and got['emptyPy']==0)
            if not ok: sweep_bad.append((bk,cid,got,e))
            total_ch+=1
            pg.locator('#hdr [data-act="tab"][data-t="hsk4"]').click(); pg.wait_for_timeout(120)
        # after returning to list, book stays selected
    check('all 96 chapters rendered sentence-split', total_ch==96 and not sweep_bad, (total_ch,sweep_bad[:4]))
    # mobile overflow after sweep on last book etc. desktop check below

    # ---- screenshots ----
    pg.goto(URL,wait_until='networkidle'); pg.wait_for_timeout(600)
    pg.evaluate("()=>{try{localStorage.clear()}catch(e){}}"); pg.reload(wait_until='networkidle'); pg.wait_for_timeout(600)
    pg.locator('.chcard[data-id="1"]').click(); pg.wait_for_timeout(1500)
    # 4a ch1 课文 4 group header + sentences
    pg.evaluate('''()=>{var c=document.querySelectorAll('#sec-text .card')[4];var y=c.getBoundingClientRect().top+window.scrollY-70;window.scrollTo(0,y-85)}''')
    pg.wait_for_timeout(400)
    pg.screenshot(path='/workspace/downloads/chinese_split_4a1.png')
    # 5a representative
    pg.locator('#hdr [data-act="tab"][data-t="hsk4"]').click(); pg.wait_for_timeout(300)
    pg.locator('.bookchip[data-b="5a"]').click(); pg.wait_for_timeout(2500)
    pg.locator('#booklist .chcard[data-id="5-1"]').click(); pg.wait_for_timeout(1800)
    vtxt=pg.locator('#sec-vocab').inner_text()
    check('새 단어 원음 label present (5a ch1)', ('새 단어 원음' in vtxt and '새 단어 원어민 녹음' in vtxt and '생단어' not in vtxt), vtxt[:160].replace('\n',' | '))
    pg.evaluate('''()=>{var c=document.querySelector('#sec-text .card');var y=c.getBoundingClientRect().top+window.scrollY-70;window.scrollTo(0,y-85)}''')
    pg.wait_for_timeout(400)
    pg.screenshot(path='/workspace/downloads/chinese_split_5a.png')
    # ---- desktop viewport ----
    ctx2=b.new_context(viewport={'width':1280,'height':800})
    pd=ctx2.new_page(); derr=[]
    pd.on('console',lambda m: derr.append(m.type+': '+m.text) if m.type in ('error','warning') else None)
    pd.on('pageerror',lambda e: derr.append('pageerror: '+str(e)))
    pd.goto('https://cc1825.github.io/chinese/' if TAG=='live' else URL,wait_until='networkidle'); pd.wait_for_timeout(500)
    pd.evaluate("()=>{try{localStorage.clear()}catch(e){}}"); pd.reload(wait_until='networkidle'); pd.wait_for_timeout(500)
    pd.locator('.chcard[data-id="1"]').click(); pd.wait_for_timeout(1500)
    check('desktop 4a ch1 .line count', pd.locator('#sec-text .line').count()==expect['4a|1']['lines'])
    ovd=overflow(pd); check('desktop no horizontal overflow', ovd[0]<=ovd[1], ovd)
    pd.locator('.bookchip[data-b="6a"]').count()
    pd.locator('#hdr [data-act="tab"][data-t="hsk4"]').click(); pd.wait_for_timeout(300)
    pd.locator('.bookchip[data-b="6a"]').click(); pd.wait_for_timeout(2500)
    pd.locator('#booklist .chcard[data-id="6a-1"]').click(); pd.wait_for_timeout(1800)
    check('desktop 6a ch1 .line count', pd.locator('#sec-text .line').count()==expect['6a|6a-1']['lines'], (pd.locator('#sec-text .line').count(),expect['6a|6a-1']['lines']))
    ovd2=overflow(pd); check('desktop no horizontal overflow (6a)', ovd2[0]<=ovd2[1], ovd2)
    print('console errors mobile',len(errs),errs[:6])
    print('console errors desktop',len(derr),derr[:6])
    check('no console errors mobile', len(errs)==0, errs[:3])
    check('no console errors desktop', len(derr)==0, derr[:3])
    print('--- SUMMARY: %d checks, %d failed' % (len(res), sum(1 for r in res if not r[1])))
    for r in res:
        if not r[1]: print('  FAILED:', r[0], r[2][:200])
    b.close()
if srv: srv.shutdown()
