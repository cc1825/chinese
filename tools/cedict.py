import gzip, re, os
TMP='/workspace/tmp'
TONE={'a':['ā','á','ǎ','à'],'e':['ē','é','ě','è'],'i':['ī','í','ǐ','ì'],'o':['ō','ó','ǒ','ò'],'u':['ū','ú','ǔ','ù'],'ü':['ǖ','ǘ','ǚ','ǜ']}
def num2marks(syl):
    m=re.match(r'^([A-Za-züÜ:]+?)([1-5])$', syl)
    if not m: return syl.lower() if not m else syl
    base, tone = m.group(1), int(m.group(2))
    if tone==5: return base.lower()
    base=base.replace('u:','ü').replace('v','ü')
    low=base.lower()
    # a or e takes the mark; else ou takes o; else last vowel
    idx=-1
    if 'a' in low: idx=low.index('a')
    elif 'e' in low: idx=low.index('e')
    elif 'ou' in low: idx=low.index('o')
    else:
        for i,c in enumerate(low):
            if c in 'aeiouü': idx=i
    if idx<0: return low
    v=low[idx]
    marked=TONE[v][tone-1]
    return low[:idx]+marked+low[idx+1:]
def pinyin_marks(numstr):
    out=[]
    for tok in numstr.split():
        if re.match(r'^[A-Za-zü:]+[1-5]$', tok): out.append(num2marks(tok))
    return ''.join(out)
def load_cedict():
    d={}
    with gzip.open(os.path.join(TMP,'cedict.gz'),'rt',encoding='utf-8') as f:
        for line in f:
            if line.startswith('#') or not line.strip(): continue
            m=re.match(r'^(\S+)\s+(\S+)\s+\[([^\]]+)\]\s+/(.*)/\s*$', line.rstrip('\n'))
            if not m: continue
            trad, simp, py, defs = m.groups()
            if simp in d: continue
            d[simp]={'t':trad,'p':pinyin_marks(py),'e':defs}
    return d
if __name__=='__main__':
    d=load_cedict()
    print(len(d))
    for w in ['件','大部分','大企业','同事','听说','但','天','后','成','可','将','或','见','睡','第','面','句','怎样','此','手','受','其','该','跑','网','银行','快乐','长大','音乐','得','地','了解']:
        print(w, d.get(w))
