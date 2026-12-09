import json, re, os, glob
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def load_chapters():
    out=[]
    d=json.load(open(os.path.join(ROOT,'tools/hsk4a.json')))
    for c in d['chapters']: c['book']='4上'; out.append(c)
    for f in ['hsk4b','hsk5a','hsk5b','hsk6a','hsk6b']:
        d=json.load(open(os.path.join(ROOT,'data/%s.json'%f)))
        for c in d['chapters']: out.append(c)
    return out
def words_of(c):
    w=[]
    for v in c.get('V') or []:
        if v and v[0]: w.append((v[0],v[1] if len(v)>1 else '',v[2] if len(v)>2 else ''))
    for e in c.get('EXTRA') or []:
        p=str(e).split('|')
        if p and p[0]: w.append((p[0],p[1] if len(p)>1 else '',p[2] if len(p)>2 else ''))
    return w
def sentences(chs):
    out=[]
    for c in chs:
        for t in c.get('TEXTS') or []:
            for l in t.get('lines') or []:
                if l and len(l)>1 and l[1]: out.append((c.get('book'),c.get('id'),l[1]))
        for g in c.get('G') or []:
            for e in g.get('ex') or []:
                if e and e[0]: out.append((c.get('book'),c.get('id'),e[0]))
        for s in c.get('SPEAK') or []:
            if len(s)>1 and s[1]: out.append((c.get('book'),c.get('id'),s[1]))
        for s in c.get('STRUCT') or []:
            if s and s[0]: out.append((c.get('book'),c.get('id'),s[0]))
    return out
def han_only(s): return re.sub(r'[^\u4e00-\u9fff]','',s)
if __name__=='__main__':
    chs=load_chapters()
    print('chapters',len(chs), 'books', sorted(set(c['book'] for c in chs)))
    allw={}
    for c in chs:
        for w in words_of(c):
            if w[0] not in allw: allw[w[0]]=w
    print('unique vocab entries', len(allw))
    ss=sentences(chs)
    print('sentences', len(ss), 'han chars', sum(len(han_only(s[2])) for s in ss))
